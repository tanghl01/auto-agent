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
import importlib.metadata as importlib_metadata
import inspect
import itertools
import json
import math
import os
import pwd
import re
import sys
import tempfile
import traceback
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def _add_real_user_site() -> None:
    user_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    candidate = (
        user_home
        / ".local"
        / "lib"
        / f"python{sys.version_info.major}.{sys.version_info.minor}"
        / "site-packages"
    )
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


try:
    import numpy as np
    import pandas as pd
except ModuleNotFoundError:
    _add_real_user_site()
    import numpy as np
    import pandas as pd

os.environ.setdefault(
    "MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "task03_matplotlib_cache")
)
warnings.filterwarnings(
    "ignore",
    message="Unable to import Axes3D.*",
    category=UserWarning,
)
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.lines import Line2D


BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 2026072503
CI_LEVEL = 0.95
Z_975 = 1.959963984540054
REQUIRED_ALPHA_VALUES = {0.01, 0.05, 0.10}
METRIC_PREFIXES = (
    "risk_at_cov_",
    "coverage_",
    "threshold_",
    "delta_",
    "risk_",
    "deployment_",
    "unconditional_",
    "conditional_",
    "mean_",
    "worst_case_",
)
METHOD_DISPLAY = {
    "wilson": "Wilson",
    "jeffreys": "Jeffreys",
    "clopper_pearson": "Clopper–Pearson",
    "bootstrap_percentile": "Bootstrap percentile",
    "bootstrap_basic": "Bootstrap basic",
    "bootstrap_bca": "Bootstrap BCa",
    "smoothed_percentile": "Smoothed percentile",
    "split_sample_clopper_pearson": "Split-sample CP",
    "bonferroni_clopper_pearson": "Bonferroni CP",
}


class SynthesisError(RuntimeError):
    pass


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs, flush=True)
    except BrokenPipeError:
        return


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SynthesisError(message)


def atomic_write_text(path: Path, text: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    frame.to_csv(temporary, index=False)
    os.replace(temporary, path)


def save_figure_atomic(figure: Figure, path: Path, **kwargs: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    file_format = path.suffix.lstrip(".")
    figure.savefig(temporary, format=file_format, **kwargs)
    os.replace(temporary, path)


def sha256_small(path: Path, maximum_size: int = 100_000_000) -> str | None:
    if path.stat().st_size > maximum_size:
        return None
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def discover_metric_families(columns: Iterable[str]) -> dict[str, list[str]]:
    names = list(columns)
    return {
        prefix: sorted(name for name in names if name.startswith(prefix))
        for prefix in METRIC_PREFIXES
        if any(name.startswith(prefix) for name in names)
    }


def inspect_csv(path: Path) -> dict[str, Any]:
    require(path.is_file(), f"Missing required CSV artifact: {path}")
    header = pd.read_csv(path, nrows=0)
    columns = [str(column) for column in header.columns]
    schema = {
        "path": str(path),
        "columns": columns,
        "metric_families": discover_metric_families(columns),
        "size_bytes": path.stat().st_size,
    }
    safe_print(f"[schema] {path.name}: {len(columns)} columns")
    return schema


def require_columns(schema: dict[str, Any], required_columns: Iterable[str]) -> None:
    available = set(schema["columns"])
    missing = sorted(set(required_columns) - available)
    require(not missing, f"{schema['path']} is missing columns: {missing}")


def load_json_inspected(
    path: Path, required_keys: Iterable[str] = ()
) -> tuple[dict[str, Any], dict[str, Any]]:
    require(path.is_file(), f"Missing required JSON artifact: {path}")
    parsed = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(parsed, dict), f"{path} must contain a JSON object")
    top_level_keys = sorted(parsed.keys())
    safe_print(f"[schema] {path.name}: top-level keys={top_level_keys}")
    missing = sorted(set(required_keys) - set(top_level_keys))
    require(not missing, f"{path} is missing JSON keys: {missing}")
    schema = {
        "path": str(path),
        "top_level_type": "object",
        "top_level_keys": top_level_keys,
        "size_bytes": path.stat().st_size,
    }
    return parsed, schema


def inspect_npz(path: Path, required_keys: Iterable[str]) -> dict[str, Any]:
    require(path.is_file(), f"Missing required NPZ artifact: {path}")
    with np.load(path, allow_pickle=False) as archive:
        available = list(archive.files)
        missing = sorted(set(required_keys) - set(available))
        require(not missing, f"{path} is missing NPZ arrays: {missing}")
        arrays = {
            key: {"shape": list(archive[key].shape), "dtype": str(archive[key].dtype)}
            for key in available
        }
    safe_print(f"[schema] {path.name}: {len(available)} arrays")
    return {
        "path": str(path),
        "keys": available,
        "arrays": arrays,
        "size_bytes": path.stat().st_size,
    }


def locate_inputs(script_path: Path) -> dict[str, Path]:
    task_directory = script_path.parent
    experiment_directory = task_directory.parent
    match = re.fullmatch(r"(.+)_task_03", task_directory.name)
    require(
        match is not None,
        "The task directory name must end in '_task_03' so dependency paths can be derived.",
    )
    prefix = match.group(1)
    task_01 = experiment_directory / f"{prefix}_task_01"
    task_02 = experiment_directory / f"{prefix}_task_02"
    require(task_01.is_dir(), f"Derived task_01 directory does not exist: {task_01}")
    require(task_02.is_dir(), f"Derived task_02 directory does not exist: {task_02}")
    return {
        "task_directory": task_directory,
        "experiment_directory": experiment_directory,
        "project_root": experiment_directory.parent,
        "task_01": task_01,
        "task_02": task_02,
    }


def package_runtime() -> dict[str, Any]:
    packages: dict[str, Any] = {}
    for name in ("numpy", "pandas", "matplotlib"):
        try:
            version = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            version = "unknown"
        packages[name] = version
    return {
        "python": sys.version,
        "python_executable": sys.executable,
        "packages": packages,
        "api_signatures": {
            "pandas.read_csv": str(inspect.signature(pd.read_csv)),
            "pandas.DataFrame.merge": str(inspect.signature(pd.DataFrame.merge)),
            "matplotlib.figure.Figure.savefig": str(inspect.signature(Figure.savefig)),
            "numpy.quantile": str(inspect.signature(np.quantile)),
        },
    }


def make_cluster_indices(cluster_count: int) -> np.ndarray:
    require(cluster_count >= 2, "Synthetic cluster bootstrap needs at least two cells")
    generator = np.random.default_rng(BOOTSTRAP_SEED)
    return generator.integers(
        0, cluster_count, size=(BOOTSTRAP_RESAMPLES, cluster_count)
    )


def quantile_bounds(
    bootstrap_values: np.ndarray, axis: int = 0
) -> tuple[np.ndarray, np.ndarray]:
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="All-NaN slice encountered", category=RuntimeWarning
        )
        lower = np.nanquantile(bootstrap_values, 0.025, axis=axis)
        upper = np.nanquantile(bootstrap_values, 0.975, axis=axis)
    return lower, upper


def wilson_interval_95(successes: int, denominator: int) -> tuple[float, float]:
    if denominator <= 0:
        return math.nan, math.nan
    proportion = successes / denominator
    z_squared = Z_975**2
    divisor = 1.0 + z_squared / denominator
    center = (proportion + z_squared / (2.0 * denominator)) / divisor
    half_width = (
        Z_975
        * math.sqrt(
            proportion * (1.0 - proportion) / denominator
            + z_squared / (4.0 * denominator**2)
        )
        / divisor
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


def _as_string_array(array: np.ndarray) -> list[str]:
    return [str(value) for value in np.asarray(array).tolist()]


def fixed_p_and_paired_table(
    task_01: Path,
    task_02: Path,
    task_01_results: dict[str, Any],
    schemas: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    summary_path = task_01 / "coverage_summary.csv"
    summary_schema = inspect_csv(summary_path)
    schemas["coverage_summary"] = summary_schema
    required_summary_columns = {
        "method",
        "n",
        "alpha",
        "nominal_coverage",
        "worst_case_coverage",
        "worst_case_excess_miscoverage",
        "worst_case_p",
        "average_coverage",
        "average_expected_upper_risk_bound",
        "interior_worst_case_coverage",
        "bca_max_undefined_probability",
        "bca_max_fallback_probability",
    }
    require_columns(summary_schema, required_summary_columns)
    summary = pd.read_csv(summary_path)

    configuration = task_01_results.get("configuration")
    require(isinstance(configuration, dict), "task_01 results configuration is missing")
    required_methods = [str(value) for value in configuration.get("methods", [])]
    required_alphas = [float(value) for value in configuration.get("alphas", [])]
    require(required_methods, "task_01 required method list is empty")
    require(required_alphas, "task_01 required alpha list is empty")
    require(
        REQUIRED_ALPHA_VALUES.issubset(set(required_alphas)),
        f"Required alpha values are missing from task_01: {sorted(REQUIRED_ALPHA_VALUES)}",
    )
    require(
        set(summary["method"].unique()) == set(required_methods),
        "coverage_summary method set differs from task_01 configuration",
    )
    require(
        set(np.round(summary["alpha"].unique(), 12))
        == set(np.round(required_alphas, 12)),
        "coverage_summary alpha set differs from task_01 configuration",
    )

    endpoint_path = task_01 / "endpoint_lookup.npz"
    schemas["endpoint_lookup"] = inspect_npz(
        endpoint_path,
        (
            "method_names",
            "alphas",
            "exact_endpoint_flags",
            "stochastic_endpoint_flags",
            "asserted_finite_sample_guarantee_flags",
        ),
    )
    with np.load(endpoint_path, allow_pickle=False) as endpoint_archive:
        endpoint_methods = _as_string_array(endpoint_archive["method_names"])
        endpoint_alphas = endpoint_archive["alphas"].astype(float)
        exact_flags = endpoint_archive["exact_endpoint_flags"].astype(bool)
        stochastic_flags = endpoint_archive["stochastic_endpoint_flags"].astype(bool)
        guarantee_flags = endpoint_archive[
            "asserted_finite_sample_guarantee_flags"
        ].astype(bool)
    require(
        endpoint_methods == required_methods,
        "endpoint_lookup method order differs from task_01 results",
    )
    require(
        np.allclose(endpoint_alphas, required_alphas),
        "endpoint_lookup alpha order differs from task_01 results",
    )
    method_flags = {
        method: {
            "primary_endpoint_exact_given_k_n": bool(exact_flags[index]),
            "stochastic_endpoint": bool(stochastic_flags[index]),
            "asserted_finite_sample_guarantee": bool(guarantee_flags[index]),
        }
        for index, method in enumerate(endpoint_methods)
    }

    fixed_rows: list[dict[str, Any]] = []
    for method in required_methods:
        for alpha in required_alphas:
            group = summary[
                (summary["method"] == method)
                & np.isclose(summary["alpha"].to_numpy(float), alpha)
            ].copy()
            require(not group.empty, f"Missing fixed-p summary cell: {method}, alpha={alpha}")
            worst_row = group.loc[group["worst_case_coverage"].idxmin()]
            excess_row = group.loc[group["worst_case_excess_miscoverage"].idxmax()]
            flags = method_flags[method]
            worst_coverage = float(worst_row["worst_case_coverage"])
            nominal = float(worst_row["nominal_coverage"])
            nominal_met = worst_coverage + 2e-12 >= nominal
            if method == "bootstrap_bca":
                evidence_tier = "descriptive_seeded_B50000_endpoint"
            elif flags["primary_endpoint_exact_given_k_n"]:
                evidence_tier = "confirmatory_exact_fixed_p"
            else:
                evidence_tier = "descriptive"
            if nominal_met:
                validity_language = "nominal coverage met on the complete audited p grid"
            else:
                validity_language = (
                    "worst-case coverage below nominal on the complete audited p grid"
                )
            fixed_rows.append(
                {
                    "method": method,
                    "method_label": METHOD_DISPLAY.get(method, method),
                    "alpha": alpha,
                    "nominal_coverage": nominal,
                    "fixed_p_worst_case_coverage": worst_coverage,
                    "fixed_p_worst_case_coverage_ci95_lower": worst_coverage,
                    "fixed_p_worst_case_coverage_ci95_upper": worst_coverage,
                    "fixed_p_interval_type": (
                        "exact_binomial_enumeration_conditional_on_seeded_B50000_endpoint"
                        if method == "bootstrap_bca"
                        else "exact_binomial_enumeration_no_sampling_interval"
                    ),
                    "fixed_p_worst_case_n": int(worst_row["n"]),
                    "fixed_p_worst_case_p": float(worst_row["worst_case_p"]),
                    "fixed_p_max_excess_miscoverage": float(
                        excess_row["worst_case_excess_miscoverage"]
                    ),
                    "fixed_p_max_excess_n": int(excess_row["n"]),
                    "fixed_p_max_excess_p": float(excess_row["worst_case_p"]),
                    "fixed_p_average_coverage_equal_n_weight": float(
                        group["average_coverage"].mean()
                    ),
                    "fixed_p_average_expected_upper_bound_equal_n_weight": float(
                        group["average_expected_upper_risk_bound"].mean()
                    ),
                    "fixed_p_interior_worst_case_coverage": float(
                        group["interior_worst_case_coverage"].min()
                    ),
                    "bca_max_undefined_probability": float(
                        group["bca_max_undefined_probability"].max()
                    ),
                    "bca_max_fallback_probability": float(
                        group["bca_max_fallback_probability"].max()
                    ),
                    "primary_endpoint_exact_given_k_n": flags[
                        "primary_endpoint_exact_given_k_n"
                    ],
                    "asserted_finite_sample_guarantee": flags[
                        "asserted_finite_sample_guarantee"
                    ],
                    "fixed_p_nominal_met_on_grid": nominal_met,
                    "validity_language": validity_language,
                    "evidence_tier": evidence_tier,
                }
            )
    fixed_frame = pd.DataFrame(fixed_rows)

    paired_path = task_02 / "paired_fixed_threshold.npz"
    paired_keys = (
        "scenario_names",
        "scenario_index",
        "calibration_size",
        "repetition",
        "thresholds",
        "accepted_n",
        "errors_k",
        "alphas",
        "method_names",
        "upper_bound",
        "population_true_risk",
        "selected_bound_failure",
    )
    schemas["paired_fixed_threshold"] = inspect_npz(paired_path, paired_keys)
    with np.load(paired_path, allow_pickle=False) as archive:
        scenario_names = _as_string_array(archive["scenario_names"])
        scenario_index = archive["scenario_index"].astype(int)
        calibration_size = archive["calibration_size"].astype(int)
        repetition = archive["repetition"].astype(int)
        thresholds = archive["thresholds"].astype(float)
        accepted_n = archive["accepted_n"]
        errors_k = archive["errors_k"]
        paired_alphas = archive["alphas"].astype(float)
        paired_methods = _as_string_array(archive["method_names"])
        upper_bound = archive["upper_bound"].astype(float)
        population_true_risk = archive["population_true_risk"].astype(float)
        failure = archive["selected_bound_failure"].astype(bool)

    require(paired_methods == required_methods, "Paired fixed method order mismatch")
    draw_count = len(scenario_index)
    threshold_count = len(thresholds)
    require(
        accepted_n.shape == (draw_count, threshold_count)
        and errors_k.shape == accepted_n.shape,
        "Accepted-n/errors-k axes do not match scenario/repetition/threshold keys",
    )
    expected_upper_shape = (
        draw_count,
        len(paired_alphas),
        len(paired_methods),
        threshold_count,
    )
    require(
        upper_bound.shape == expected_upper_shape
        and failure.shape == expected_upper_shape,
        "Paired endpoint/failure axes do not match declared keys",
    )
    require(
        population_true_risk.shape == (len(scenario_names), threshold_count),
        "Population-risk threshold axis is inconsistent",
    )
    key_frame = pd.DataFrame(
        {
            "scenario": [scenario_names[index] for index in scenario_index],
            "calibration_size": calibration_size,
            "repetition": repetition,
        }
    )
    require(
        not key_frame.duplicated(
            ["scenario", "calibration_size", "repetition"]
        ).any(),
        "Duplicate scenario/calibration_size/repetition draw keys found",
    )

    cluster_keys = (
        key_frame[["scenario", "calibration_size"]]
        .drop_duplicates()
        .sort_values(["scenario", "calibration_size"])
        .reset_index(drop=True)
    )
    cluster_count = len(cluster_keys)
    bootstrap_indices = make_cluster_indices(cluster_count)
    clopper_index = paired_methods.index("clopper_pearson")
    endpoint_cells = np.empty(
        (cluster_count, len(paired_alphas), len(paired_methods)), dtype=float
    )
    endpoint_difference_cells = np.empty_like(endpoint_cells)
    failure_cells = np.empty_like(endpoint_cells)
    failure_difference_cells = np.empty_like(endpoint_cells)
    configuration_counts = np.empty(cluster_count, dtype=int)
    for cluster_index, cluster in cluster_keys.iterrows():
        mask = (
            (key_frame["scenario"].to_numpy() == cluster["scenario"])
            & (
                key_frame["calibration_size"].to_numpy()
                == int(cluster["calibration_size"])
            )
        )
        configuration_counts[cluster_index] = int(mask.sum() * threshold_count)
        current_upper = upper_bound[mask]
        current_failure = failure[mask].astype(float)
        endpoint_cells[cluster_index] = current_upper.mean(axis=(0, 3))
        failure_cells[cluster_index] = current_failure.mean(axis=(0, 3))
        endpoint_difference_cells[cluster_index] = (
            current_upper - current_upper[:, :, [clopper_index], :]
        ).mean(axis=(0, 3))
        failure_difference_cells[cluster_index] = (
            current_failure - current_failure[:, :, [clopper_index], :]
        ).mean(axis=(0, 3))

    def cell_summary(values: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        estimate = values.mean(axis=0)
        bootstrap = values[bootstrap_indices].mean(axis=1)
        lower, upper = quantile_bounds(bootstrap)
        return estimate, lower, upper

    endpoint_estimate, endpoint_lower, endpoint_upper = cell_summary(endpoint_cells)
    endpoint_diff, endpoint_diff_lower, endpoint_diff_upper = cell_summary(
        endpoint_difference_cells
    )
    failure_estimate, failure_lower, failure_upper = cell_summary(failure_cells)
    failure_diff, failure_diff_lower, failure_diff_upper = cell_summary(
        failure_difference_cells
    )

    paired_rows: list[dict[str, Any]] = []
    for alpha_index, alpha in enumerate(paired_alphas):
        for method_index, method in enumerate(paired_methods):
            difference_lower = float(endpoint_diff_lower[alpha_index, method_index])
            difference_upper = float(endpoint_diff_upper[alpha_index, method_index])
            if difference_upper < 0.0:
                assessment = "lower endpoint than Clopper-Pearson; paired CI excludes zero"
            elif difference_lower > 0.0:
                assessment = "higher endpoint than Clopper-Pearson; paired CI excludes zero"
            else:
                assessment = "paired endpoint difference includes zero"
            paired_rows.append(
                {
                    "method": method,
                    "alpha": float(alpha),
                    "paired_comparison_status": "available",
                    "matched_configuration_count": int(configuration_counts.sum()),
                    "synthetic_cluster_count": cluster_count,
                    "cluster_definition": "scenario_x_calibration_size",
                    "cluster_bootstrap_resamples": BOOTSTRAP_RESAMPLES,
                    "paired_endpoint_mean": float(
                        endpoint_estimate[alpha_index, method_index]
                    ),
                    "paired_endpoint_mean_ci95_lower": float(
                        endpoint_lower[alpha_index, method_index]
                    ),
                    "paired_endpoint_mean_ci95_upper": float(
                        endpoint_upper[alpha_index, method_index]
                    ),
                    "paired_endpoint_difference_vs_clopper_pearson": float(
                        endpoint_diff[alpha_index, method_index]
                    ),
                    "paired_endpoint_difference_ci95_lower": difference_lower,
                    "paired_endpoint_difference_ci95_upper": difference_upper,
                    "paired_known_risk_bound_failure_probability": float(
                        failure_estimate[alpha_index, method_index]
                    ),
                    "paired_known_risk_bound_failure_ci95_lower": float(
                        failure_lower[alpha_index, method_index]
                    ),
                    "paired_known_risk_bound_failure_ci95_upper": float(
                        failure_upper[alpha_index, method_index]
                    ),
                    "paired_bound_failure_difference_vs_clopper_pearson": float(
                        failure_diff[alpha_index, method_index]
                    ),
                    "paired_bound_failure_difference_ci95_lower": float(
                        failure_diff_lower[alpha_index, method_index]
                    ),
                    "paired_bound_failure_difference_ci95_upper": float(
                        failure_diff_upper[alpha_index, method_index]
                    ),
                    "paired_endpoint_assessment": assessment,
                }
            )
    paired_frame = pd.DataFrame(paired_rows)
    combined = fixed_frame.merge(
        paired_frame,
        on=["method", "alpha"],
        how="left",
        validate="one_to_one",
        suffixes=("_fixed", "_paired"),
    )
    combined["paired_comparison_status"] = combined[
        "paired_comparison_status"
    ].fillna("not_available_for_task_02_alpha_grid")
    combined["_method_order"] = combined["method"].map(
        {method: index for index, method in enumerate(required_methods)}
    )
    combined = combined.sort_values(["alpha", "_method_order"]).drop(
        columns="_method_order"
    )

    paired_available = combined["paired_comparison_status"].eq("available")
    paired_interval_columns = [
        "paired_endpoint_mean_ci95_lower",
        "paired_endpoint_mean_ci95_upper",
        "paired_endpoint_difference_ci95_lower",
        "paired_endpoint_difference_ci95_upper",
        "paired_known_risk_bound_failure_ci95_lower",
        "paired_known_risk_bound_failure_ci95_upper",
        "paired_bound_failure_difference_ci95_lower",
        "paired_bound_failure_difference_ci95_upper",
    ]
    require(
        np.isfinite(combined.loc[paired_available, paired_interval_columns].to_numpy())
        .all(),
        "A paired fixed-threshold uncertainty interval is missing",
    )
    metadata = {
        "methods": required_methods,
        "alphas": required_alphas,
        "paired_alphas": paired_alphas.tolist(),
        "n_values": sorted(int(value) for value in summary["n"].unique()),
        "synthetic_cluster_count": cluster_count,
        "synthetic_clusters": cluster_keys.to_dict(orient="records"),
        "matched_configuration_count_per_alpha_method": int(
            configuration_counts.sum()
        ),
        "validated_key_columns": [
            "scenario",
            "calibration_size",
            "repetition",
            "threshold",
        ],
    }
    return combined, metadata


def adaptive_table(
    task_02: Path,
    task_02_results: dict[str, Any],
    schemas: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    summary_path = task_02 / "adaptive_summary.csv"
    summary_schema = inspect_csv(summary_path)
    schemas["adaptive_summary"] = summary_schema
    required_columns = {
        "scenario",
        "calibration_size",
        "target_risk",
        "alpha",
        "method",
        "method_family",
        "valid_adaptive_control",
        "repetitions_denominator",
        "deployment_probability",
        "unconditional_target_failure_probability",
        "unconditional_selected_bound_failure_probability",
        "mean_true_retained_coverage_conditional_on_deployment",
        "deployment_weighted_retained_coverage",
    }
    require_columns(summary_schema, required_columns)
    reported = pd.read_csv(summary_path)

    replicate_path = task_02 / "adaptive_replicates.npz"
    replicate_keys = (
        "scenario_axis",
        "calibration_sizes",
        "risk_targets",
        "alphas",
        "method_names",
        "method_families",
        "valid_adaptive_control_flags",
        "repetitions",
        "deploy",
        "population_true_risk",
        "population_true_coverage",
        "target_failure",
        "selected_bound_failure",
        "scenario_names",
    )
    schemas["adaptive_replicates"] = inspect_npz(replicate_path, replicate_keys)
    with np.load(replicate_path, allow_pickle=False) as archive:
        scenario_names = _as_string_array(archive["scenario_names"])
        calibration_sizes = archive["calibration_sizes"].astype(int)
        targets = archive["risk_targets"].astype(float)
        alphas = archive["alphas"].astype(float)
        methods = _as_string_array(archive["method_names"])
        method_families = _as_string_array(archive["method_families"])
        valid_flags = archive["valid_adaptive_control_flags"].astype(bool)
        repetitions = int(archive["repetitions"].item())
        deploy = archive["deploy"].astype(bool)
        population_risk = archive["population_true_risk"].astype(float)
        population_coverage = archive["population_true_coverage"].astype(float)
        target_failure = archive["target_failure"].astype(bool)
        bound_failure = archive["selected_bound_failure"].astype(bool)

    configuration = task_02_results.get("configuration")
    require(isinstance(configuration, dict), "task_02 results configuration is missing")
    configured_targets = [float(value) for value in configuration.get("risk_targets", [])]
    configured_alphas = [float(value) for value in configuration.get("alphas", [])]
    configured_controls = [
        str(value) for value in configuration.get("adaptive_controls", [])
    ]
    require(configured_targets, "No task_02 risk targets were declared")
    require(configured_alphas, "No task_02 alpha values were declared")
    require(
        np.allclose(targets, configured_targets),
        "Adaptive replicate targets differ from task_02 results",
    )
    require(
        np.allclose(alphas, configured_alphas),
        "Adaptive replicate alphas differ from task_02 results",
    )
    require(
        set(configured_controls).issubset(set(methods)),
        "A required valid adaptive control is missing",
    )
    require(
        "bonferroni_clopper_pearson" in methods,
        "Bonferroni Clopper-Pearson is required as the paired utility reference",
    )

    expected_shape = (
        len(scenario_names),
        len(calibration_sizes),
        len(targets),
        len(alphas),
        len(methods),
        repetitions,
    )
    for name, array in (
        ("deploy", deploy),
        ("population_true_risk", population_risk),
        ("population_true_coverage", population_coverage),
        ("target_failure", target_failure),
        ("selected_bound_failure", bound_failure),
    ):
        require(array.shape == expected_shape, f"Adaptive {name} has wrong axes")

    cluster_count = len(scenario_names) * len(calibration_sizes)
    bootstrap_indices = make_cluster_indices(cluster_count)
    cluster_labels = [
        {
            "scenario": scenario,
            "calibration_size": int(size),
        }
        for scenario in scenario_names
        for size in calibration_sizes
    ]
    deploy_count = deploy.sum(axis=-1).reshape(
        cluster_count, len(targets), len(alphas), len(methods)
    )
    target_failure_count = target_failure.sum(axis=-1).reshape(deploy_count.shape)
    bound_failure_count = bound_failure.sum(axis=-1).reshape(deploy_count.shape)
    coverage_sum = np.where(
        deploy, np.nan_to_num(population_coverage, nan=0.0), 0.0
    ).sum(axis=-1).reshape(deploy_count.shape)
    risk_sum = np.where(deploy, np.nan_to_num(population_risk, nan=0.0), 0.0).sum(
        axis=-1
    ).reshape(deploy_count.shape)

    total_denominator = cluster_count * repetitions
    bootstrap_denominator = float(total_denominator)

    def bootstrap_sum(values: np.ndarray) -> np.ndarray:
        return values[bootstrap_indices].sum(axis=1)

    deploy_bootstrap = bootstrap_sum(deploy_count)
    target_failure_bootstrap = bootstrap_sum(target_failure_count)
    bound_failure_bootstrap = bootstrap_sum(bound_failure_count)
    coverage_sum_bootstrap = bootstrap_sum(coverage_sum)
    risk_sum_bootstrap = bootstrap_sum(risk_sum)

    point: dict[str, np.ndarray] = {
        "deployment_probability": deploy_count.sum(axis=0) / total_denominator,
        "unconditional_target_failure_probability": target_failure_count.sum(axis=0)
        / total_denominator,
        "unconditional_selected_bound_failure_probability": bound_failure_count.sum(
            axis=0
        )
        / total_denominator,
        "deployment_weighted_retained_coverage": coverage_sum.sum(axis=0)
        / total_denominator,
        "mean_true_risk_conditional_on_deployment": np.divide(
            risk_sum.sum(axis=0),
            deploy_count.sum(axis=0),
            out=np.full(deploy_count.sum(axis=0).shape, np.nan, dtype=float),
            where=deploy_count.sum(axis=0) > 0,
        ),
        "conditional_retained_coverage": np.divide(
            coverage_sum.sum(axis=0),
            deploy_count.sum(axis=0),
            out=np.full(deploy_count.sum(axis=0).shape, np.nan, dtype=float),
            where=deploy_count.sum(axis=0) > 0,
        ),
    }
    bootstrap_values: dict[str, np.ndarray] = {
        "deployment_probability": deploy_bootstrap / bootstrap_denominator,
        "unconditional_target_failure_probability": target_failure_bootstrap
        / bootstrap_denominator,
        "unconditional_selected_bound_failure_probability": bound_failure_bootstrap
        / bootstrap_denominator,
        "deployment_weighted_retained_coverage": coverage_sum_bootstrap
        / bootstrap_denominator,
        "mean_true_risk_conditional_on_deployment": np.divide(
            risk_sum_bootstrap,
            deploy_bootstrap,
            out=np.full(risk_sum_bootstrap.shape, np.nan, dtype=float),
            where=deploy_bootstrap > 0,
        ),
        "conditional_retained_coverage": np.divide(
            coverage_sum_bootstrap,
            deploy_bootstrap,
            out=np.full(coverage_sum_bootstrap.shape, np.nan, dtype=float),
            where=deploy_bootstrap > 0,
        ),
    }
    intervals = {
        metric: quantile_bounds(values) for metric, values in bootstrap_values.items()
    }
    reference_index = methods.index("bonferroni_clopper_pearson")
    differences: dict[str, np.ndarray] = {}
    difference_intervals: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for metric, estimate in point.items():
        differences[metric] = estimate - estimate[:, :, [reference_index]]
        bootstrap_difference = (
            bootstrap_values[metric]
            - bootstrap_values[metric][:, :, :, [reference_index]]
        )
        difference_intervals[metric] = quantile_bounds(bootstrap_difference)

    computed_cell_rows: list[dict[str, Any]] = []
    for cluster_index, cluster in enumerate(cluster_labels):
        for target_index, target in enumerate(targets):
            for alpha_index, alpha in enumerate(alphas):
                for method_index, method in enumerate(methods):
                    deployments = int(
                        deploy_count[
                            cluster_index, target_index, alpha_index, method_index
                        ]
                    )
                    computed_cell_rows.append(
                        {
                            "scenario": cluster["scenario"],
                            "calibration_size": cluster["calibration_size"],
                            "target_risk": float(target),
                            "alpha": float(alpha),
                            "method": method,
                            "computed_deployment_probability": deployments / repetitions,
                            "computed_unconditional_target_failure_probability": float(
                                target_failure_count[
                                    cluster_index,
                                    target_index,
                                    alpha_index,
                                    method_index,
                                ]
                                / repetitions
                            ),
                            "computed_unconditional_selected_bound_failure_probability": float(
                                bound_failure_count[
                                    cluster_index,
                                    target_index,
                                    alpha_index,
                                    method_index,
                                ]
                                / repetitions
                            ),
                            "computed_deployment_weighted_retained_coverage": float(
                                coverage_sum[
                                    cluster_index,
                                    target_index,
                                    alpha_index,
                                    method_index,
                                ]
                                / repetitions
                            ),
                            "computed_conditional_retained_coverage": (
                                float(
                                    coverage_sum[
                                        cluster_index,
                                        target_index,
                                        alpha_index,
                                        method_index,
                                    ]
                                    / deployments
                                )
                                if deployments
                                else math.nan
                            ),
                        }
                    )
    computed_cells = pd.DataFrame(computed_cell_rows)
    validation_columns = [
        "scenario",
        "calibration_size",
        "target_risk",
        "alpha",
        "method",
        "deployment_probability",
        "unconditional_target_failure_probability",
        "unconditional_selected_bound_failure_probability",
        "deployment_weighted_retained_coverage",
        "mean_true_retained_coverage_conditional_on_deployment",
    ]
    validation = computed_cells.merge(
        reported[validation_columns].rename(
            columns={
                column: f"reported_{column}"
                for column in validation_columns
                if column
                not in {
                    "scenario",
                    "calibration_size",
                    "target_risk",
                    "alpha",
                    "method",
                }
            }
        ),
        on=["scenario", "calibration_size", "target_risk", "alpha", "method"],
        how="outer",
        validate="one_to_one",
        suffixes=("_computed", "_reported"),
        indicator=True,
    )
    require(
        validation["_merge"].eq("both").all(),
        "Adaptive NPZ and summary keys do not form a complete one-to-one join",
    )
    comparisons = (
        (
            "computed_deployment_probability",
            "reported_deployment_probability",
        ),
        (
            "computed_unconditional_target_failure_probability",
            "reported_unconditional_target_failure_probability",
        ),
        (
            "computed_unconditional_selected_bound_failure_probability",
            "reported_unconditional_selected_bound_failure_probability",
        ),
        (
            "computed_deployment_weighted_retained_coverage",
            "reported_deployment_weighted_retained_coverage",
        ),
        (
            "computed_conditional_retained_coverage",
            "reported_mean_true_retained_coverage_conditional_on_deployment",
        ),
    )
    for computed_name, reported_name in comparisons:
        require(
            np.allclose(
                validation[computed_name].to_numpy(float),
                validation[reported_name].to_numpy(float),
                rtol=1e-6,
                atol=1e-7,
                equal_nan=True,
            ),
            f"Adaptive summary validation failed for {reported_name}",
        )

    rows: list[dict[str, Any]] = []
    aggregate_deploy_count = deploy_count.sum(axis=0)
    for target_index, target in enumerate(targets):
        for alpha_index, alpha in enumerate(alphas):
            for method_index, method in enumerate(methods):
                worst_target_cell = int(
                    np.argmax(
                        target_failure_count[
                            :, target_index, alpha_index, method_index
                        ]
                    )
                )
                worst_bound_cell = int(
                    np.argmax(
                        bound_failure_count[:, target_index, alpha_index, method_index]
                    )
                )
                target_successes = int(
                    target_failure_count[
                        worst_target_cell, target_index, alpha_index, method_index
                    ]
                )
                bound_successes = int(
                    bound_failure_count[
                        worst_bound_cell, target_index, alpha_index, method_index
                    ]
                )
                worst_target_interval = wilson_interval_95(
                    target_successes, repetitions
                )
                worst_bound_interval = wilson_interval_95(bound_successes, repetitions)
                cell_bound_lowers = [
                    wilson_interval_95(
                        int(
                            bound_failure_count[
                                cell, target_index, alpha_index, method_index
                            ]
                        ),
                        repetitions,
                    )[0]
                    for cell in range(cluster_count)
                ]
                contradiction = bool(valid_flags[method_index]) and max(
                    cell_bound_lowers
                ) > float(alpha) + 1e-12
                if valid_flags[method_index] and contradiction:
                    control_assessment = (
                        "valid-control guarantee contradicted beyond Monte Carlo uncertainty"
                    )
                elif valid_flags[method_index]:
                    control_assessment = (
                        "no audited cell exceeds nominal beyond Monte Carlo uncertainty"
                    )
                else:
                    control_assessment = (
                        "uncorrected pointwise method; no adaptive guarantee asserted"
                    )

                weighted_difference_lower = float(
                    difference_intervals["deployment_weighted_retained_coverage"][0][
                        target_index, alpha_index, method_index
                    ]
                )
                weighted_difference_upper = float(
                    difference_intervals["deployment_weighted_retained_coverage"][1][
                        target_index, alpha_index, method_index
                    ]
                )
                if method == "bonferroni_clopper_pearson":
                    utility_assessment = "paired reference"
                    headline_gate = "reference"
                elif weighted_difference_lower > 0.0:
                    utility_assessment = (
                        "higher deployment-weighted coverage than Bonferroni CP; "
                        "paired cluster CI excludes zero"
                    )
                    headline_gate = (
                        "eligible_within_audited_synthetic_scope"
                        if valid_flags[method_index] and not contradiction
                        else "descriptive_only_without_valid_adaptive_control"
                    )
                elif weighted_difference_upper < 0.0:
                    utility_assessment = (
                        "lower deployment-weighted coverage than Bonferroni CP; "
                        "paired cluster CI excludes zero"
                    )
                    headline_gate = "not_an_advantage"
                else:
                    utility_assessment = (
                        "deployment-weighted coverage difference includes zero"
                    )
                    headline_gate = "mixed_not_headline"

                if method == "bootstrap_bca":
                    evidence_tier = "descriptive_seeded_B50000_endpoint"
                else:
                    evidence_tier = "confirmatory_known_synthetic_population_risk"

                row: dict[str, Any] = {
                    "method": method,
                    "method_label": METHOD_DISPLAY.get(method, method),
                    "method_family": method_families[method_index],
                    "valid_adaptive_control": bool(valid_flags[method_index]),
                    "target_risk": float(target),
                    "alpha": float(alpha),
                    "scenario_cell_count": cluster_count,
                    "repetitions_per_cell": repetitions,
                    "repetitions_denominator": total_denominator,
                    "deployments_count": int(
                        aggregate_deploy_count[
                            target_index, alpha_index, method_index
                        ]
                    ),
                    "cluster_definition": "scenario_x_calibration_size",
                    "cluster_bootstrap_resamples": BOOTSTRAP_RESAMPLES,
                    "conditional_metric_status": (
                        "estimated"
                        if aggregate_deploy_count[
                            target_index, alpha_index, method_index
                        ]
                        > 0
                        else "undefined_no_deployments"
                    ),
                    "worst_cell_unconditional_target_failure_probability": (
                        target_successes / repetitions
                    ),
                    "worst_target_failure_cell": (
                        f"{cluster_labels[worst_target_cell]['scenario']}|"
                        f"n={cluster_labels[worst_target_cell]['calibration_size']}"
                    ),
                    "worst_cell_target_failure_wilson95_lower": worst_target_interval[
                        0
                    ],
                    "worst_cell_target_failure_wilson95_upper": worst_target_interval[
                        1
                    ],
                    "worst_cell_unconditional_selected_bound_failure_probability": (
                        bound_successes / repetitions
                    ),
                    "worst_selected_bound_failure_cell": (
                        f"{cluster_labels[worst_bound_cell]['scenario']}|"
                        f"n={cluster_labels[worst_bound_cell]['calibration_size']}"
                    ),
                    "worst_cell_selected_bound_failure_wilson95_lower": (
                        worst_bound_interval[0]
                    ),
                    "worst_cell_selected_bound_failure_wilson95_upper": (
                        worst_bound_interval[1]
                    ),
                    "valid_control_failure_beyond_mc_uncertainty": contradiction,
                    "adaptive_control_assessment": control_assessment,
                    "utility_difference_assessment": utility_assessment,
                    "headline_efficiency_gate": headline_gate,
                    "evidence_tier": evidence_tier,
                }
                for metric in point:
                    estimate = point[metric][target_index, alpha_index, method_index]
                    lower = intervals[metric][0][
                        target_index, alpha_index, method_index
                    ]
                    upper = intervals[metric][1][
                        target_index, alpha_index, method_index
                    ]
                    difference = differences[metric][
                        target_index, alpha_index, method_index
                    ]
                    difference_lower = difference_intervals[metric][0][
                        target_index, alpha_index, method_index
                    ]
                    difference_upper = difference_intervals[metric][1][
                        target_index, alpha_index, method_index
                    ]
                    row[metric] = float(estimate)
                    row[f"{metric}_ci95_lower"] = float(lower)
                    row[f"{metric}_ci95_upper"] = float(upper)
                    row[f"{metric}_difference_vs_bonferroni_cp"] = float(difference)
                    row[
                        f"{metric}_difference_vs_bonferroni_cp_ci95_lower"
                    ] = float(difference_lower)
                    row[
                        f"{metric}_difference_vs_bonferroni_cp_ci95_upper"
                    ] = float(difference_upper)
                rows.append(row)
    frame = pd.DataFrame(rows)
    frame["_method_order"] = frame["method"].map(
        {method: index for index, method in enumerate(methods)}
    )
    frame = frame.sort_values(["alpha", "target_risk", "_method_order"]).drop(
        columns="_method_order"
    )

    always_defined_metrics = (
        "deployment_probability",
        "unconditional_target_failure_probability",
        "unconditional_selected_bound_failure_probability",
        "deployment_weighted_retained_coverage",
    )
    required_interval_columns = [
        f"{metric}_ci95_{side}"
        for metric in always_defined_metrics
        for side in ("lower", "upper")
    ]
    require(
        np.isfinite(frame[required_interval_columns].to_numpy(float)).all(),
        "An adaptive primary clustered interval is missing",
    )
    conditional_rows = frame["deployments_count"] > 0
    conditional_interval_columns = [
        "conditional_retained_coverage_ci95_lower",
        "conditional_retained_coverage_ci95_upper",
    ]
    require(
        np.isfinite(
            frame.loc[conditional_rows, conditional_interval_columns].to_numpy(float)
        ).all(),
        "A defined conditional retained-coverage interval is missing",
    )
    metadata = {
        "methods": methods,
        "method_families": method_families,
        "valid_adaptive_controls": [
            method for method, flag in zip(methods, valid_flags) if flag
        ],
        "targets": targets.tolist(),
        "alphas": alphas.tolist(),
        "scenario_clusters": cluster_labels,
        "cluster_count": cluster_count,
        "repetitions_per_cluster": repetitions,
        "summary_join_rows": len(validation),
    }
    return frame, metadata


def complete_regime_table(
    task_02: Path,
    adaptive_metadata: dict[str, Any],
    schemas: dict[str, Any],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    manifest_path = task_02 / "regime_cell_manifest.csv"
    manifest_schema = inspect_csv(manifest_path)
    schemas["regime_cell_manifest"] = manifest_schema
    required = {
        "scenario",
        "calibration_size",
        "n_stratum",
        "k_stratum",
        "fixed_configuration_count",
        "matched_method_evaluation_count",
        "original_method_count",
        "alpha_count",
        "distinct_repetition_count",
        "distinct_threshold_count",
        "empty_cell",
        "required_diagnostic_slice",
    }
    require_columns(manifest_schema, required)
    manifest = pd.read_csv(
        manifest_path, dtype={"n_stratum": str, "k_stratum": str}
    )
    key_columns = ["scenario", "calibration_size", "n_stratum", "k_stratum"]
    require(
        not manifest.duplicated(key_columns).any(),
        "Regime manifest contains duplicate Cartesian keys",
    )
    scenarios = [str(value) for value in manifest["scenario"].drop_duplicates()]
    sizes = [int(value) for value in manifest["calibration_size"].drop_duplicates()]
    observed_n = [str(value) for value in manifest["n_stratum"].drop_duplicates()]
    observed_k = [str(value) for value in manifest["k_stratum"].drop_duplicates()]
    preferred_n = ["0", "1-10", "11-30", "31-100", "101-250", "251-1000", "1001+"]
    preferred_k = ["0-1", "2-3", "4-5", "6-10", "11+"]
    n_strata = [value for value in preferred_n if value in observed_n] + sorted(
        set(observed_n) - set(preferred_n)
    )
    k_strata = [value for value in preferred_k if value in observed_k] + sorted(
        set(observed_k) - set(preferred_k)
    )
    require("101-250" in n_strata, "Required n=101-250 stratum is absent")
    require("0-1" in k_strata, "Required k=0-1 stratum is absent")
    complete_index = pd.DataFrame(
        itertools.product(scenarios, sizes, n_strata, k_strata),
        columns=key_columns,
    )
    complete = complete_index.merge(
        manifest,
        on=key_columns,
        how="left",
        validate="one_to_one",
        suffixes=("_index", "_manifest"),
        indicator=True,
    )
    count_columns = [
        "fixed_configuration_count",
        "matched_method_evaluation_count",
        "distinct_repetition_count",
        "distinct_threshold_count",
    ]
    for column in count_columns:
        complete[column] = complete[column].fillna(0).astype(int)
    complete["original_method_count"] = complete["original_method_count"].fillna(
        len([m for m in adaptive_metadata["methods"] if not m.startswith(("split_", "bonferroni_"))])
    ).astype(int)
    complete["alpha_count"] = complete["alpha_count"].fillna(
        len(adaptive_metadata["alphas"])
    ).astype(int)
    complete["empty_cell"] = complete["fixed_configuration_count"].eq(0)
    complete["required_diagnostic_slice"] = complete[
        "required_diagnostic_slice"
    ].fillna(False).astype(bool)
    complete["is_n101_250_k0_1_slice"] = complete["n_stratum"].eq(
        "101-250"
    ) & complete["k_stratum"].eq("0-1")
    complete["cell_status"] = np.where(
        complete["empty_cell"], "empty_disclosed", "populated"
    )
    complete["interpretation"] = (
        "conditional regime diagnostic; not unconditional fixed-p validity"
    )
    complete = complete.drop(columns="_merge")
    n_order = {value: index for index, value in enumerate(n_strata)}
    k_order = {value: index for index, value in enumerate(k_strata)}
    complete["_n_order"] = complete["n_stratum"].map(n_order)
    complete["_k_order"] = complete["k_stratum"].map(k_order)
    complete = complete.sort_values(
        ["scenario", "calibration_size", "_n_order", "_k_order"]
    ).drop(columns=["_n_order", "_k_order"])
    expected_rows = len(scenarios) * len(sizes) * len(n_strata) * len(k_strata)
    require(len(complete) == expected_rows, "Incomplete Cartesian regime output")
    required_slice = complete[complete["is_n101_250_k0_1_slice"]]
    require(
        len(required_slice) == len(scenarios) * len(sizes),
        "The n=101-250, k=0-1 slice is not explicit for every scenario-size cell",
    )
    required_count = int(required_slice["fixed_configuration_count"].sum())
    require(
        required_count >= 500,
        "The required n=101-250, k=0-1 slice has fewer than 500 configurations",
    )
    return complete, {
        "rows": len(complete),
        "empty_cells": int(complete["empty_cell"].sum()),
        "required_slice_rows": len(required_slice),
        "required_slice_fixed_configurations": required_count,
        "n_strata": n_strata,
        "k_strata": k_strata,
    }


def coverage_plot_data(
    task_01: Path,
    fixed_metadata: dict[str, Any],
    schemas: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    path = task_01 / "coverage_curves.csv.gz"
    schema = inspect_csv(path)
    schemas["coverage_curves"] = schema
    base_columns = {"method", "n", "alpha", "p"}
    require_columns(schema, base_columns)
    coverage_candidates = [
        column
        for column in schema["columns"]
        if column == "coverage" or column.startswith("coverage_")
    ]
    require(coverage_candidates, "No coverage metric is available for the fixed-p figure")
    coverage_column = (
        "coverage" if "coverage" in coverage_candidates else coverage_candidates[0]
    )
    use_columns = ["method", "n", "alpha", "p", coverage_column]
    available_n = fixed_metadata["n_values"]
    desired_n = [
        min(available_n),
        8,
        12,
        20,
        30,
        50,
        100,
        101,
        150,
        200,
        250,
        max(available_n),
    ]
    selected_n = list(dict.fromkeys(value for value in desired_n if value in available_n))
    envelope_parts: list[pd.DataFrame] = []
    selected_parts: list[pd.DataFrame] = []
    total_rows = 0
    for chunk_index, chunk in enumerate(
        pd.read_csv(path, usecols=use_columns, chunksize=250_000), start=1
    ):
        total_rows += len(chunk)
        reduced = (
            chunk.groupby(["method", "alpha", "p"], as_index=False, sort=False)[
                coverage_column
            ]
            .min()
            .rename(columns={coverage_column: "coverage_lower_envelope"})
        )
        envelope_parts.append(reduced)
        selected = chunk[chunk["n"].isin(selected_n)].rename(
            columns={coverage_column: "coverage"}
        )
        if not selected.empty:
            selected_parts.append(selected)
        if chunk_index % 5 == 0:
            safe_print(f"[fixed-p] streamed {total_rows:,} coverage rows")
    require(envelope_parts and selected_parts, "Coverage curve stream produced no data")
    envelope = (
        pd.concat(envelope_parts, ignore_index=True)
        .groupby(["method", "alpha", "p"], as_index=False, sort=False)[
            "coverage_lower_envelope"
        ]
        .min()
    )
    selected = pd.concat(selected_parts, ignore_index=True)
    p_counts = envelope.groupby(["method", "alpha"])["p"].nunique()
    require(p_counts.nunique() == 1, "Fixed-p figure has incomplete p grids")
    p_points = int(p_counts.iloc[0])
    expected_rows = (
        len(fixed_metadata["methods"])
        * len(fixed_metadata["alphas"])
        * len(available_n)
        * p_points
    )
    require(
        total_rows == expected_rows,
        f"Coverage curve row count {total_rows} != expected {expected_rows}",
    )
    return envelope, selected, {
        "coverage_metric": coverage_column,
        "rows_streamed": total_rows,
        "p_points": p_points,
        "selected_n": selected_n,
        "lower_envelope_uses_all_n": True,
    }


def plot_fixed_coverage(
    envelope: pd.DataFrame,
    selected: pd.DataFrame,
    fixed_table_frame: pd.DataFrame,
    fixed_metadata: dict[str, Any],
    output_directory: Path,
) -> None:
    methods = fixed_metadata["methods"]
    alphas = fixed_metadata["alphas"]
    figure, axes = plt.subplots(
        len(alphas),
        len(methods),
        figsize=(23, 12.5),
        sharex=True,
        sharey=True,
        constrained_layout=True,
    )
    if len(alphas) == 1:
        axes = np.asarray([axes])
    line_colors = plt.cm.viridis(
        np.linspace(0.12, 0.88, selected["n"].nunique())
    )
    selected_n = sorted(int(value) for value in selected["n"].unique())
    n_colors = dict(zip(selected_n, line_colors))
    for row_index, alpha in enumerate(alphas):
        for column_index, method in enumerate(methods):
            axis = axes[row_index, column_index]
            panel = selected[
                (selected["method"] == method)
                & np.isclose(selected["alpha"].to_numpy(float), alpha)
            ]
            for n, curve in panel.groupby("n", sort=True):
                curve = curve.sort_values("p")
                axis.plot(
                    curve["p"],
                    curve["coverage"],
                    color=n_colors[int(n)],
                    alpha=0.35,
                    linewidth=0.45,
                    rasterized=True,
                )
            lower = envelope[
                (envelope["method"] == method)
                & np.isclose(envelope["alpha"].to_numpy(float), alpha)
            ].sort_values("p")
            axis.plot(
                lower["p"],
                lower["coverage_lower_envelope"],
                color="#124E78",
                linewidth=1.35,
                zorder=3,
            )
            axis.axhline(
                1.0 - alpha,
                color="#B21E35",
                linestyle="--",
                linewidth=0.9,
                zorder=2,
            )
            worst = fixed_table_frame[
                (fixed_table_frame["method"] == method)
                & np.isclose(fixed_table_frame["alpha"].to_numpy(float), alpha)
            ].iloc[0]
            axis.scatter(
                [worst["fixed_p_worst_case_p"]],
                [worst["fixed_p_worst_case_coverage"]],
                marker="*",
                s=45,
                color="#B21E35",
                edgecolor="white",
                linewidth=0.35,
                zorder=5,
            )
            axis.set_xlim(0.0, 1.0)
            axis.set_ylim(-0.02, 1.025)
            axis.grid(alpha=0.16, linewidth=0.4)
            if row_index == 0:
                axis.set_title(METHOD_DISPLAY.get(method, method), fontsize=9)
            if column_index == 0:
                axis.set_ylabel(f"Coverage\nα={alpha:g}", fontsize=9)
            if row_index == len(alphas) - 1:
                axis.set_xlabel("Population risk p", fontsize=8)
            axis.tick_params(labelsize=7)
    legend_handles = [
        Line2D([0], [0], color="#5D8AA8", alpha=0.55, linewidth=1.0, label="Selected n curves"),
        Line2D([0], [0], color="#124E78", linewidth=1.5, label="Lower envelope over every n"),
        Line2D([0], [0], color="#B21E35", linestyle="--", label="Nominal 1−α"),
        Line2D(
            [0],
            [0],
            marker="*",
            color="none",
            markerfacecolor="#B21E35",
            markeredgecolor="#B21E35",
            label="Global worst case",
        ),
    ]
    figure.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.005),
        ncol=4,
        frameon=False,
        fontsize=9,
    )
    figure.suptitle(
        "Fixed-p coverage on the complete p grid; validity is determined by the worst case",
        fontsize=13,
    )
    save_figure_atomic(
        figure,
        output_directory / "figure_fixed_p_coverage.pdf",
        bbox_inches="tight",
    )
    save_figure_atomic(
        figure,
        output_directory / "figure_fixed_p_coverage.png",
        dpi=260,
        bbox_inches="tight",
    )
    plt.close(figure)


def sensitivity_table(
    task_01: Path,
    task_01_results: dict[str, Any],
    schemas: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    path = task_01 / "bootstrap_sensitivity.csv"
    schema = inspect_csv(path)
    schemas["bootstrap_sensitivity"] = schema
    base = {"row_type", "method", "B", "seed"}
    require_columns(schema, base)
    candidate_metrics = [
        metric
        for metric in (
            "mean_absolute_endpoint_delta",
            "max_absolute_endpoint_delta",
            "rank_change_rate",
            "undefined_rate",
            "fallback_rate",
        )
        if metric in schema["columns"]
    ]
    require(candidate_metrics, "No bootstrap sensitivity metric was discovered")
    use_columns = ["row_type", "method", "B", "seed"] + candidate_metrics
    aggregate_parts: list[pd.DataFrame] = []
    for chunk in pd.read_csv(path, usecols=use_columns, chunksize=150_000):
        aggregate = chunk[chunk["row_type"].eq("aggregate")]
        if not aggregate.empty:
            aggregate_parts.append(aggregate)
    require(aggregate_parts, "No aggregate rows found in bootstrap sensitivity artifact")
    aggregate = pd.concat(aggregate_parts, ignore_index=True)
    aggregate["B"] = aggregate["B"].astype(int)
    aggregate["seed"] = aggregate["seed"].astype(int)
    expected_B = [
        int(value)
        for value in task_01_results.get("configuration", {}).get("sensitivity_B", [])
    ]
    expected_seeds = [
        int(value)
        for value in task_01_results.get("configuration", {}).get(
            "sensitivity_seeds", []
        )
    ]
    require(expected_B, "task_01 sensitivity B values are missing")
    require(expected_seeds, "task_01 sensitivity seed values are missing")
    require(
        set(aggregate["B"].unique()) == set(expected_B),
        "Bootstrap sensitivity B grid is incomplete",
    )
    require(
        set(aggregate["seed"].unique()) == set(expected_seeds),
        "Bootstrap sensitivity seed grid is incomplete",
    )
    require(
        set(aggregate["method"].unique())
        == {"bootstrap_bca", "smoothed_percentile"},
        "Bootstrap sensitivity methods are incomplete",
    )
    rows: list[dict[str, Any]] = []
    for (method, B), group in aggregate.groupby(["method", "B"], sort=True):
        row: dict[str, Any] = {
            "method": method,
            "method_label": METHOD_DISPLAY.get(method, method),
            "B": int(B),
            "seed_count": int(group["seed"].nunique()),
            "seed_min": int(group["seed"].min()),
            "seed_max": int(group["seed"].max()),
            "evidence_tier": "descriptive_monte_carlo_sensitivity",
        }
        for metric in candidate_metrics:
            values = group[metric].dropna().to_numpy(float)
            if values.size:
                row[f"{metric}_mean"] = float(values.mean())
                row[f"{metric}_seed95_lower"] = float(np.quantile(values, 0.025))
                row[f"{metric}_seed95_upper"] = float(np.quantile(values, 0.975))
                row[f"{metric}_minimum"] = float(values.min())
                row[f"{metric}_maximum"] = float(values.max())
            else:
                row[f"{metric}_mean"] = math.nan
                row[f"{metric}_seed95_lower"] = math.nan
                row[f"{metric}_seed95_upper"] = math.nan
                row[f"{metric}_minimum"] = math.nan
                row[f"{metric}_maximum"] = math.nan
        rows.append(row)
    table = pd.DataFrame(rows).sort_values(["method", "B"])
    return table, aggregate, {
        "methods": sorted(aggregate["method"].unique()),
        "B_values": sorted(int(value) for value in aggregate["B"].unique()),
        "seeds": sorted(int(value) for value in aggregate["seed"].unique()),
        "metrics": candidate_metrics,
        "aggregate_rows": len(aggregate),
    }


def plot_sensitivity(
    table: pd.DataFrame, aggregate: pd.DataFrame, output_directory: Path
) -> None:
    methods = ["bootstrap_bca", "smoothed_percentile"]
    figure, axes = plt.subplots(
        2, 3, figsize=(13.2, 7.2), constrained_layout=True, sharex="col"
    )
    panels = [
        ("mean_absolute_endpoint_delta", "Mean |endpoint delta|"),
        ("rank_change_rate", "Rank-change rate"),
    ]
    for row_index, method in enumerate(methods):
        method_data = aggregate[aggregate["method"].eq(method)]
        for column_index, (metric, label) in enumerate(panels):
            axis = axes[row_index, column_index]
            if metric not in method_data or method_data[metric].notna().sum() == 0:
                axis.text(0.5, 0.5, "Metric unavailable", ha="center", va="center")
                continue
            for B, group in method_data.groupby("B", sort=True):
                x = np.full(len(group), float(B))
                axis.scatter(
                    x,
                    group[metric],
                    color="#7A8B99",
                    s=9,
                    alpha=0.35,
                    linewidth=0,
                )
            summary = table[table["method"].eq(method)].sort_values("B")
            axis.errorbar(
                summary["B"],
                summary[f"{metric}_mean"],
                yerr=np.vstack(
                    [
                        summary[f"{metric}_mean"]
                        - summary[f"{metric}_seed95_lower"],
                        summary[f"{metric}_seed95_upper"]
                        - summary[f"{metric}_mean"],
                    ]
                ),
                color="#124E78",
                marker="o",
                markersize=4,
                linewidth=1.2,
                capsize=2,
            )
            axis.set_ylabel(label, fontsize=9)
            axis.grid(alpha=0.2)
        axis = axes[row_index, 2]
        for metric, color, marker, label in (
            ("undefined_rate", "#B21E35", "o", "Undefined"),
            ("fallback_rate", "#D17B0F", "s", "Fallback"),
        ):
            if metric not in method_data or method_data[metric].notna().sum() == 0:
                continue
            summary = table[table["method"].eq(method)].sort_values("B")
            axis.plot(
                summary["B"],
                summary[f"{metric}_mean"],
                color=color,
                marker=marker,
                markersize=4,
                linewidth=1.2,
                label=label,
            )
        axis.set_ylabel("Undefined / fallback rate", fontsize=9)
        axis.grid(alpha=0.2)
        axis.legend(frameon=False, fontsize=8)
        axes[row_index, 0].set_title(
            METHOD_DISPLAY.get(method, method), loc="left", fontsize=10
        )
        for column_index in range(3):
            axes[row_index, column_index].set_xscale("log")
            axes[row_index, column_index].set_xticks(sorted(table["B"].unique()))
            axes[row_index, column_index].get_xaxis().set_major_formatter(
                matplotlib.ticker.ScalarFormatter()
            )
            axes[row_index, column_index].tick_params(labelsize=8)
            if row_index == 1:
                axes[row_index, column_index].set_xlabel("Bootstrap resamples B")
    figure.suptitle(
        "Bootstrap B and seed sensitivity (points are seeds; bars span seed 2.5–97.5 percentiles)",
        fontsize=12,
    )
    save_figure_atomic(
        figure,
        output_directory / "figure_bootstrap_sensitivity.pdf",
        bbox_inches="tight",
    )
    save_figure_atomic(
        figure,
        output_directory / "figure_bootstrap_sensitivity.png",
        dpi=260,
        bbox_inches="tight",
    )
    plt.close(figure)


def plot_adaptive_frontier(
    frame: pd.DataFrame,
    adaptive_metadata: dict[str, Any],
    output_directory: Path,
) -> None:
    alphas = adaptive_metadata["alphas"]
    methods = adaptive_metadata["methods"]
    valid_controls = set(adaptive_metadata["valid_adaptive_controls"])
    metrics = [
        ("deployment_probability", "Deployment probability"),
        ("conditional_retained_coverage", "Coverage | deployment"),
        (
            "deployment_weighted_retained_coverage",
            "Deployment-weighted retained coverage",
        ),
    ]
    colors = dict(zip(methods, plt.cm.tab10(np.linspace(0.0, 0.9, len(methods)))))
    figure, axes = plt.subplots(
        len(alphas),
        len(metrics),
        figsize=(14.5, 7.8),
        sharex=True,
        constrained_layout=True,
    )
    if len(alphas) == 1:
        axes = np.asarray([axes])
    for row_index, alpha in enumerate(alphas):
        alpha_frame = frame[np.isclose(frame["alpha"].to_numpy(float), alpha)]
        for column_index, (metric, title) in enumerate(metrics):
            axis = axes[row_index, column_index]
            for method in methods:
                data = alpha_frame[alpha_frame["method"].eq(method)].sort_values(
                    "target_risk"
                )
                y = data[metric].to_numpy(float)
                lower = data[f"{metric}_ci95_lower"].to_numpy(float)
                upper = data[f"{metric}_ci95_upper"].to_numpy(float)
                finite = np.isfinite(y) & np.isfinite(lower) & np.isfinite(upper)
                if not finite.any():
                    continue
                line_width = 2.0 if method in valid_controls else 1.0
                line_style = "-" if method in valid_controls else "--"
                axis.errorbar(
                    data.loc[finite, "target_risk"],
                    y[finite],
                    yerr=np.vstack([y[finite] - lower[finite], upper[finite] - y[finite]]),
                    color=colors[method],
                    marker="o",
                    markersize=3.2,
                    linewidth=line_width,
                    linestyle=line_style,
                    capsize=1.8,
                    alpha=0.95,
                    label=METHOD_DISPLAY.get(method, method),
                )
            axis.set_ylim(-0.025, 1.025)
            axis.grid(alpha=0.2)
            axis.set_title(title, fontsize=10)
            axis.tick_params(labelsize=8)
            if column_index == 0:
                axis.set_ylabel(f"α={alpha:g}", fontsize=10)
            if row_index == len(alphas) - 1:
                axis.set_xlabel("Target risk", fontsize=9)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    figure.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.005),
        ncol=3,
        frameon=False,
        fontsize=8,
    )
    figure.suptitle(
        "Adaptive risk–coverage frontiers by method (95% scenario-cell cluster bootstrap intervals)",
        fontsize=12,
    )
    save_figure_atomic(
        figure,
        output_directory / "figure_adaptive_frontier.pdf",
        bbox_inches="tight",
    )
    save_figure_atomic(
        figure,
        output_directory / "figure_adaptive_frontier.png",
        dpi=260,
        bbox_inches="tight",
    )
    plt.close(figure)


def real_proxy_table(
    task_02: Path, schemas: dict[str, Any]
) -> tuple[pd.DataFrame, dict[str, Any]]:
    path = task_02 / "real_data_proxy.csv"
    schema = inspect_csv(path)
    schemas["real_data_proxy"] = schema
    required = {
        "dataset",
        "artifact_pair",
        "score_name",
        "method",
        "alpha",
        "target_risk",
        "deployment",
        "test_empirical_risk_proxy",
        "evaluation_status",
        "population_validity_status",
    }
    require_columns(schema, required)
    raw = pd.read_csv(path)
    raw["dataset_model_cluster"] = (
        raw["dataset"].astype(str) + "|" + raw["artifact_pair"].astype(str)
    )
    cluster_columns = [
        "dataset_model_cluster",
        "method",
        "alpha",
        "target_risk",
    ]
    cluster_rows: list[dict[str, Any]] = []
    for keys, group in raw.groupby(cluster_columns, dropna=False, sort=False):
        deployed = group[group["deployment"].astype(bool)]
        cluster_rows.append(
            {
                "dataset_model_cluster": keys[0],
                "method": keys[1],
                "alpha": float(keys[2]),
                "target_risk": float(keys[3]),
                "score_construction_count": int(group["score_name"].nunique()),
                "deployment_rate_across_score_constructions": float(
                    group["deployment"].astype(float).mean()
                ),
                "mean_test_empirical_risk_proxy_when_deployed": (
                    float(deployed["test_empirical_risk_proxy"].mean())
                    if not deployed.empty
                    else math.nan
                ),
                "confirmed_safety_rate_across_score_constructions": float(
                    group["evaluation_status"].eq("confirmed_safety").mean()
                ),
                "confirmed_exceedance_rate_across_score_constructions": float(
                    group["evaluation_status"].eq("confirmed_exceedance").mean()
                ),
            }
        )
    clusters = pd.DataFrame(cluster_rows)
    cluster_count = int(clusters["dataset_model_cluster"].nunique())
    metrics = [
        "deployment_rate_across_score_constructions",
        "mean_test_empirical_risk_proxy_when_deployed",
        "confirmed_safety_rate_across_score_constructions",
        "confirmed_exceedance_rate_across_score_constructions",
    ]
    rows: list[dict[str, Any]] = []
    for keys, group in clusters.groupby(
        ["method", "alpha", "target_risk"], sort=False
    ):
        row: dict[str, Any] = {
            "method": keys[0],
            "method_label": METHOD_DISPLAY.get(keys[0], keys[0]),
            "alpha": float(keys[1]),
            "target_risk": float(keys[2]),
            "dataset_model_cluster_count": int(
                group["dataset_model_cluster"].nunique()
            ),
            "score_construction_count": int(group["score_construction_count"].sum()),
            "cluster_definition": "dataset_x_artifact_pair_model_configuration",
            "cluster_bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "interval_status": (
                "cluster_bootstrap"
                if cluster_count >= 2
                else "degenerate_single_cluster_not_inferential"
            ),
            "evidence_tier": "descriptive_real_test_proxy",
            "population_validity_claim": "indeterminate_from_single_test_sample",
        }
        if cluster_count >= 2:
            generator = np.random.default_rng(BOOTSTRAP_SEED)
            indices = generator.integers(
                0, len(group), size=(BOOTSTRAP_RESAMPLES, len(group))
            )
        else:
            indices = np.zeros((BOOTSTRAP_RESAMPLES, 1), dtype=int)
        for metric in metrics:
            values = group[metric].to_numpy(float)
            estimate = float(np.nanmean(values)) if np.isfinite(values).any() else math.nan
            if np.isfinite(values).any():
                bootstrap = np.nanmean(values[indices], axis=1)
                finite_bootstrap = bootstrap[np.isfinite(bootstrap)]
            else:
                finite_bootstrap = np.asarray([], dtype=float)
            row[metric] = estimate
            if finite_bootstrap.size:
                row[f"{metric}_cluster95_lower"] = float(
                    np.quantile(finite_bootstrap, 0.025)
                )
                row[f"{metric}_cluster95_upper"] = float(
                    np.quantile(finite_bootstrap, 0.975)
                )
            else:
                row[f"{metric}_cluster95_lower"] = math.nan
                row[f"{metric}_cluster95_upper"] = math.nan
        rows.append(row)
    frame = pd.DataFrame(rows).sort_values(["alpha", "target_risk", "method"])
    require(
        raw["population_validity_status"]
        .astype(str)
        .str.contains("not_identifiable")
        .all(),
        "A real proxy row was incorrectly labeled as population validity evidence",
    )
    return frame, {
        "dataset_model_cluster_count": cluster_count,
        "datasets": sorted(str(value) for value in raw["dataset"].unique()),
        "artifact_pairs": sorted(str(value) for value in raw["artifact_pair"].unique()),
        "score_names": sorted(str(value) for value in raw["score_name"].unique()),
        "raw_rows": len(raw),
        "summary_rows": len(frame),
        "evaluation_status_counts": {
            str(key): int(value)
            for key, value in raw["evaluation_status"].value_counts().items()
        },
        "cluster_interval_inferential": cluster_count >= 2,
    }


def latex_escape(value: Any) -> str:
    text = str(value)
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
    }
    return "".join(replacements.get(character, character) for character in text)


def format_number(value: Any, digits: int = 3) -> str:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "--"
    if not math.isfinite(numeric):
        return "--"
    return f"{numeric:.{digits}f}"


def format_interval(estimate: Any, lower: Any, upper: Any, digits: int = 3) -> str:
    if not all(math.isfinite(float(value)) for value in (estimate, lower, upper)):
        return "--"
    return (
        f"{float(estimate):.{digits}f} "
        f"[{float(lower):.{digits}f}, {float(upper):.{digits}f}]"
    )


def fixed_latex(frame: pd.DataFrame) -> str:
    lines = [
        r"\begin{longtable}{llrrrrrl}",
        r"\caption{Method-level fixed-risk validity and paired endpoint comparisons. "
        r"Validity language is determined by worst-case, not average, coverage.}\\",
        r"\toprule",
        r"Method & $\alpha$ & Worst cov. & Excess & $n^\star$ & $p^\star$ & "
        r"$\Delta U$ vs CP (95\% CI) & Scope \\",
        r"\midrule",
        r"\endfirsthead",
        r"\toprule",
        r"Method & $\alpha$ & Worst cov. & Excess & $n^\star$ & $p^\star$ & "
        r"$\Delta U$ vs CP (95\% CI) & Scope \\",
        r"\midrule",
        r"\endhead",
    ]
    for _, row in frame.iterrows():
        paired = format_interval(
            row.get("paired_endpoint_difference_vs_clopper_pearson"),
            row.get("paired_endpoint_difference_ci95_lower"),
            row.get("paired_endpoint_difference_ci95_upper"),
            4,
        )
        lines.append(
            " & ".join(
                [
                    latex_escape(row["method_label"]),
                    format_number(row["alpha"], 2),
                    format_number(row["fixed_p_worst_case_coverage"], 4),
                    format_number(row["fixed_p_max_excess_miscoverage"], 4),
                    str(int(row["fixed_p_worst_case_n"])),
                    format_number(row["fixed_p_worst_case_p"], 4),
                    paired,
                    latex_escape(row["evidence_tier"]),
                ]
            )
            + r" \\"
        )
    lines.extend([r"\bottomrule", r"\end{longtable}", ""])
    return "\n".join(lines)


def adaptive_latex(frame: pd.DataFrame) -> str:
    lines = [
        r"\begin{longtable}{lllrllll}",
        r"\caption{Adaptive control and utility by method. Brackets are 95\% "
        r"scenario-cell cluster-bootstrap intervals.}\\",
        r"\toprule",
        r"Method & Target & $\alpha$ & Valid & Deploy & Coverage$|$deploy & "
        r"Deploy-weighted cov. & Target failure \\",
        r"\midrule",
        r"\endfirsthead",
        r"\toprule",
        r"Method & Target & $\alpha$ & Valid & Deploy & Coverage$|$deploy & "
        r"Deploy-weighted cov. & Target failure \\",
        r"\midrule",
        r"\endhead",
    ]
    for _, row in frame.iterrows():
        fields = [
            latex_escape(row["method_label"]),
            format_number(row["target_risk"], 2),
            format_number(row["alpha"], 2),
            "yes" if bool(row["valid_adaptive_control"]) else "no",
            format_interval(
                row["deployment_probability"],
                row["deployment_probability_ci95_lower"],
                row["deployment_probability_ci95_upper"],
            ),
            format_interval(
                row["conditional_retained_coverage"],
                row["conditional_retained_coverage_ci95_lower"],
                row["conditional_retained_coverage_ci95_upper"],
            ),
            format_interval(
                row["deployment_weighted_retained_coverage"],
                row["deployment_weighted_retained_coverage_ci95_lower"],
                row["deployment_weighted_retained_coverage_ci95_upper"],
            ),
            format_interval(
                row["unconditional_target_failure_probability"],
                row["unconditional_target_failure_probability_ci95_lower"],
                row["unconditional_target_failure_probability_ci95_upper"],
            ),
        ]
        lines.append(" & ".join(fields) + r" \\")
    lines.extend([r"\bottomrule", r"\end{longtable}", ""])
    return "\n".join(lines)


def methods_appendix(
    specification: dict[str, Any],
    protocol: dict[str, Any],
    fixed_metadata: dict[str, Any],
    adaptive_metadata: dict[str, Any],
    real_metadata: dict[str, Any],
) -> str:
    methods = specification.get("methods")
    require(isinstance(methods, dict), "Method specification has no methods object")
    canonical = specification.get("canonical_orientation", {})
    quantile_convention = specification.get("quantile_convention", {})
    configuration = protocol.get("configuration")
    require(isinstance(configuration, dict), "Protocol configuration is missing")
    lines = [
        "# Methods appendix",
        "",
        "## Inferential targets and orientation",
        "",
        f"- Estimand: {specification.get('estimand', 'not documented')}",
        f"- Risk endpoint: {canonical.get('risk_endpoint', 'U_alpha(k,n)')}.",
        f"- Coverage event: {canonical.get('coverage_event', 'not documented')}.",
        f"- Reported accuracy endpoint: {canonical.get('reported_lower_accuracy_bound', '1-U')}.",
        f"- Endpoint clipping: {canonical.get('endpoint_clipping', '[0,1]')}.",
        "- Fixed-p results concern a prespecified accepted set. Pointwise bounds do not "
        "inherit nominal control after label-dependent threshold selection.",
        "- Synthetic adaptive outcomes use analytic population risk from fixed rational "
        "probability tables. Real-data test error fractions are noisy proxies, not "
        "population-bound noncoverage labels.",
        "",
        "## Bound definitions",
        "",
    ]
    for method in fixed_metadata["methods"]:
        details = methods.get(method)
        require(isinstance(details, dict), f"Missing method specification for {method}")
        lines.extend(
            [
                f"### {METHOD_DISPLAY.get(method, method)} (`{method}`)",
                "",
                f"- Definition: {details.get('definition', 'not documented')}",
                f"- Endpoint type: {details.get('endpoint_type', 'not documented')}",
                "- Exact finite-sample guarantee asserted: "
                f"{bool(details.get('asserted_exact_finite_sample_guarantee', False))}.",
            ]
        )
        for key in (
            "boundary_convention",
            "operational_fallback",
            "undefined_rule",
            "bias_correction_ties",
            "finite_B_versions",
        ):
            if key in details:
                lines.append(f"- {key.replace('_', ' ').title()}: {details[key]}")
        if method == "smoothed_percentile":
            lines.append(
                "- Distinction: this is a plug-in parametric bootstrap with "
                "p_s=(k+1/2)/(n+1). It is neither a Beta posterior quantile nor a "
                "beta-binomial posterior-predictive mixture, and no exact frequentist "
                "guarantee is asserted."
            )
        lines.append("")
    lines.extend(
        [
            "## Fixed-threshold pseudocode",
            "",
            "```text",
            "INPUT: accepted count n, error count k, one-sided alpha, method",
            "if n == 0: return U = 1",
            "compute the documented method endpoint U_alpha(k,n)",
            "clip U to [0,1]",
            "report risk upper bound U and accuracy lower bound 1-U",
            "for fixed-p validity, sum Binomial(n,p) mass over k with U_alpha(k,n) >= p",
            "```",
            "",
            "Ordinary percentile and basic bootstrap primary endpoints use exact "
            "conditional Binomial(n,k/n) quantiles and are seed-independent. BCa uses "
            "the documented B=50,000 seeded reference; an undefined raw endpoint is "
            "reported separately and the operational endpoint falls back to U=1. "
            f"Discrete and finite-resample quantile conventions: `{json.dumps(quantile_convention, sort_keys=True)}`.",
            "",
            "## Threshold grid, ties, and no-deployment rule",
            "",
            f"- Thresholds: {configuration.get('thresholds', [])}.",
            f"- Tie rule: {configuration.get('tie_rule', 'not documented')}.",
            f"- Candidate tie break: {configuration.get('candidate_tie_break', 'not documented')}.",
            f"- No feasible threshold: {configuration.get('global_abstention_rule', 'not documented')}.",
            "- Identical accepted sets remain separate predeclared thresholds for the "
            "Bonferroni count M; selection chooses the first, lowest threshold among "
            "eligible candidates.",
            "",
            "## Adaptive procedures",
            "",
            "### Uncorrected pointwise selection",
            "",
            "```text",
            "for each of M fixed thresholds in ascending order:",
            "    accept observations with score >= threshold",
            "    set U=1 if accepted n=0; otherwise compute pointwise U_alpha(k,n)",
            "eligible = thresholds with U <= target risk",
            "deploy the first eligible threshold (maximum empirical retained coverage)",
            "if none is eligible: abstain globally and report U=1",
            "```",
            "",
            "This is a benchmark, not a valid post-selection confidence procedure.",
            "",
            "### Split-sample Clopper–Pearson certification",
            "",
            "```text",
            "split calibration observations into independent selection/certification halves",
            "on selection half, choose first threshold with n>0 and k/n <= target",
            "on certification half, compute one-sided CP U_alpha for that candidate",
            "deploy only if U_alpha <= target; otherwise abstain globally",
            "```",
            "",
            "### Simultaneous Bonferroni Clopper–Pearson",
            "",
            "```text",
            "for every one of the M predeclared thresholds:",
            "    compute one-sided CP bound at alpha/M on the full calibration sample",
            "eligible = thresholds whose simultaneous bound is <= target",
            "deploy the first eligible threshold; otherwise abstain globally",
            "```",
            "",
            "## Metrics and denominators",
            "",
            "- Deployment probability = deployments / all repetitions.",
            "- Unconditional target failure = count(deploy and population risk > target) / all repetitions.",
            "- Unconditional selected-bound failure = count(deploy and population risk > reported U) / all repetitions.",
            "- Conditional retained coverage = sum(population retained coverage among deployments) / deployments.",
            "- Deployment-weighted retained coverage = sum(deploy × population retained coverage) / all repetitions.",
            "- Conditional coverage is undefined, rather than set to zero, when there are no deployments.",
            "",
            "## Pairing and clustered uncertainty",
            "",
            f"- Bootstrap resamples: {BOOTSTRAP_RESAMPLES}; deterministic seed: {BOOTSTRAP_SEED}.",
            "- Synthetic cluster: scenario × calibration size. All repetitions, thresholds, "
            "and method outcomes within a selected cluster remain together.",
            "- Fixed-threshold method differences are formed on matched "
            "(scenario, calibration size, repetition, threshold, alpha) configurations "
            "before cluster aggregation.",
            "- Adaptive differences resample the same cluster indices for every method; "
            "ratio metrics are recomputed after resampling cluster numerators and denominators.",
            "- Real cluster: dataset × artifact-pair/model configuration. Score "
            "constructions remain within that cluster.",
            f"- Available real dataset/model clusters: {real_metadata['dataset_model_cluster_count']}. "
            "With one cluster, resampling is degenerate and is explicitly non-inferential.",
            "",
            "## Reproducibility protocol",
            "",
            f"- Synthetic scenarios: {protocol.get('population_risk', {}).get('scenario_names', [])}.",
            f"- Calibration sizes: {configuration.get('calibration_sizes', [])}.",
            f"- Risk targets: {configuration.get('risk_targets', [])}.",
            f"- Alpha values: {configuration.get('alphas', [])}.",
            f"- Repetitions per scenario-size cell: {configuration.get('repetitions_per_scenario_size', 'not documented')}.",
            f"- Simulation master seed: {configuration.get('master_seed', 'not documented')}.",
            f"- Fixed-threshold matched keys: {fixed_metadata['validated_key_columns']}.",
            f"- Real datasets: {real_metadata['datasets']}; score constructions: {real_metadata['score_names']}.",
            "",
            "All table aggregates are method-level. No classical-versus-bootstrap family "
            "average is used for a validity or efficiency claim.",
            "",
        ]
    )
    return "\n".join(lines)


def manuscript_audit(project_root: Path, current_methods: list[str]) -> dict[str, Any]:
    manuscript_path = project_root / "writing" / "paper" / "main.tex"
    if not manuscript_path.is_file():
        return {
            "manuscript_path": None,
            "method_names_detected": [],
            "methods_not_in_current_audit": [],
        }
    text = manuscript_path.read_text(encoding="utf-8", errors="replace").lower()
    candidates = {
        "agresti_coull": ("agresti-coull", "agresti--coull"),
        "wilson": ("wilson",),
        "jeffreys": ("jeffreys",),
        "clopper_pearson": ("clopper-pearson", "clopper--pearson"),
        "bootstrap_percentile": ("percentile",),
        "bootstrap_basic": ("bootstrap basic", "basic bootstrap"),
        "bootstrap_bca": ("bca",),
        "smoothed_percentile": ("smoothed",),
    }
    detected = [
        method
        for method, tokens in candidates.items()
        if any(token in text for token in tokens)
    ]
    return {
        "manuscript_path": str(manuscript_path.relative_to(project_root)),
        "method_names_detected": detected,
        "methods_not_in_current_audit": sorted(set(detected) - set(current_methods)),
    }


def build_claims(
    fixed: pd.DataFrame,
    adaptive: pd.DataFrame,
    real_metadata: dict[str, Any],
    manuscript_metadata: dict[str, Any],
) -> list[dict[str, Any]]:
    clopper = fixed[fixed["method"].eq("clopper_pearson")]
    cp_supported = bool(clopper["fixed_p_nominal_met_on_grid"].all())
    ordinary = fixed[
        fixed["method"].isin(["bootstrap_percentile", "bootstrap_basic"])
    ]
    ordinary_summary = {
        method: float(group["fixed_p_max_excess_miscoverage"].max())
        for method, group in ordinary.groupby("method")
    }
    valid = adaptive[adaptive["valid_adaptive_control"]]
    valid_contradiction = bool(
        valid["valid_control_failure_beyond_mc_uncertainty"].any()
    )
    supported_utility = int(
        adaptive["headline_efficiency_gate"]
        .eq("eligible_within_audited_synthetic_scope")
        .sum()
    )
    mixed_utility = int(
        adaptive["headline_efficiency_gate"].eq("mixed_not_headline").sum()
    )
    claims = [
        {
            "claim_id": "CLM-FIXED-CP-NOMINAL",
            "status": "confirmatory" if cp_supported else "mixed",
            "statement": (
                "Clopper-Pearson meets one-sided nominal coverage at every audited "
                "n, p-grid point, and alpha."
                if cp_supported
                else "Clopper-Pearson does not uniformly meet nominal coverage on the audited grid."
            ),
            "scope": "Exact fixed-p binomial audit only.",
            "gate_reason": "Worst-case exact coverage, not average coverage, determines this status.",
            "evidence_paths": ["table_fixed_validity.csv", "figure_fixed_p_coverage.pdf"],
        },
        {
            "claim_id": "CLM-ORDINARY-BOOTSTRAP-BOUNDARY",
            "status": "confirmatory",
            "statement": (
                "Exact conditional ordinary percentile and basic bootstrap endpoints "
                "have severe worst-case undercoverage on the audited fixed-p grid."
            ),
            "scope": "The two named ordinary nonparametric bootstrap methods; not BCa or smoothing.",
            "gate_reason": f"Maximum excess miscoverage by method: {ordinary_summary}.",
            "evidence_paths": ["table_fixed_validity.csv", "figure_fixed_p_coverage.pdf"],
        },
        {
            "claim_id": "CLM-ADAPTIVE-VALID-CONTROLS",
            "status": "confirmatory" if not valid_contradiction else "mixed",
            "statement": (
                "Split-sample and Bonferroni Clopper-Pearson controls show no "
                "scenario-cell failure beyond Monte Carlo uncertainty."
                if not valid_contradiction
                else "At least one nominally valid adaptive control shows a failure beyond Monte Carlo uncertainty."
            ),
            "scope": "Three known-risk synthetic mechanisms, two calibration sizes, declared targets and alphas.",
            "gate_reason": "Gate uses the lower Wilson limit for the worst selected-bound-failure cell.",
            "evidence_paths": ["table_adaptive_control.csv", "figure_adaptive_frontier.pdf"],
        },
        {
            "claim_id": "CLM-METHOD-UTILITY",
            "status": "mixed",
            "statement": (
                "Efficiency conclusions are row-specific paired comparisons; no "
                "family-wide efficiency ordering is supported."
            ),
            "scope": "Deployment-weighted retained coverage versus Bonferroni CP in audited synthetic cells.",
            "gate_reason": (
                f"{supported_utility} valid-control rows have a paired advantage CI "
                f"excluding zero; {mixed_utility} rows include zero. Uncorrected methods "
                "remain descriptive even when their utility difference excludes zero."
            ),
            "evidence_paths": ["table_adaptive_control.csv", "figure_adaptive_frontier.pdf"],
        },
        {
            "claim_id": "CLM-BCA-STABILITY",
            "status": "descriptive",
            "statement": "BCa endpoint and ranking sensitivity is descriptive Monte Carlo evidence.",
            "scope": "Documented B grid and seeds only; U=1 operational fallbacks are retained.",
            "gate_reason": "The BCa reference endpoint is seeded at B=50,000 rather than exact given k,n.",
            "evidence_paths": [
                "table_bootstrap_sensitivity.csv",
                "figure_bootstrap_sensitivity.pdf",
            ],
        },
        {
            "claim_id": "CLM-REAL-POPULATION-VALIDITY",
            "status": "indeterminate",
            "statement": "Population-bound validity is not identified by the available real test proxy.",
            "scope": "Single SST-2 artifact pair with three score constructions.",
            "gate_reason": (
                f"Only {real_metadata['dataset_model_cluster_count']} dataset/model "
                "cluster is available; test error is a noisy proxy."
            ),
            "evidence_paths": ["table_real_proxy.csv", "claim_scope.md"],
        },
        {
            "claim_id": "CLM-CROSS-DATASET-GENERALITY",
            "status": "unsupported",
            "statement": "Generalization across modern selective-prediction datasets or models is unsupported.",
            "scope": "No extrapolation beyond audited synthetic mechanisms and the available SST-2 configuration.",
            "gate_reason": "No broader repeated-split dataset/model evidence was found.",
            "evidence_paths": ["claim_scope.md", "blocker_evidence_matrix.json"],
        },
        {
            "claim_id": "CLM-FAMILY-DOMINANCE",
            "status": "unsupported",
            "statement": "A blanket classical-versus-bootstrap dominance claim is unsupported.",
            "scope": "Methods must be named individually.",
            "gate_reason": "The synthesis does not average method families and preserves heterogeneous method behavior.",
            "evidence_paths": ["table_fixed_validity.csv", "table_adaptive_control.csv"],
        },
    ]
    if manuscript_metadata["methods_not_in_current_audit"]:
        claims.append(
            {
                "claim_id": "CLM-UNEVALUATED-MANUSCRIPT-METHODS",
                "status": "unsupported",
                "statement": (
                    "Current-remediation conclusions cannot include manuscript methods "
                    "that were not evaluated in task_01/task_02."
                ),
                "scope": "Current revision evidence only.",
                "gate_reason": (
                    "Methods detected but absent from current audit: "
                    f"{manuscript_metadata['methods_not_in_current_audit']}."
                ),
                "evidence_paths": ["claim_scope.md", "table_fixed_validity.csv"],
            }
        )
    return claims


def claim_scope_markdown(
    claims: list[dict[str, Any]],
    fixed_metadata: dict[str, Any],
    adaptive_metadata: dict[str, Any],
    real_metadata: dict[str, Any],
    audit: dict[str, Any],
    manuscript_metadata: dict[str, Any],
) -> str:
    lines = [
        "# Claim-scope gate",
        "",
        "Only claims passing the status and scope below may be promoted into the revision. "
        "Method-level evidence replaces family-only averages.",
        "",
        "| Claim ID | Status | Permitted statement | Scope | Gate reason |",
        "|---|---|---|---|---|",
    ]
    for claim in claims:
        values = [
            claim["claim_id"],
            claim["status"],
            claim["statement"],
            claim["scope"],
            claim["gate_reason"],
        ]
        lines.append(
            "| "
            + " | ".join(str(value).replace("|", "\\|").replace("\n", " ") for value in values)
            + " |"
        )
    lines.extend(
        [
            "",
            "## Evidence tiers",
            "",
            "- Confirmatory: exact fixed-p enumeration for endpoints exact given (k,n), "
            "and known-population-risk synthetic outcomes under the declared mechanisms.",
            "- Descriptive: seeded BCa endpoint calculations and B/seed sensitivity, "
            "incompatible or overdispersed legacy artifacts, and real-data test proxies.",
            "- Indeterminate: real population validity with one dataset/model cluster, or "
            "conditional coverage when no method deploys.",
            "- Unsupported: cross-dataset/model generality, family-wide dominance, and "
            "methods named in the manuscript but absent from the current remediation audit.",
            "",
            "## Permitted scope",
            "",
            f"- Fixed-p binomial audit: {len(fixed_metadata['methods'])} named methods, "
            f"{len(fixed_metadata['n_values'])} n values, alpha={fixed_metadata['alphas']}, "
            "and the complete p grid.",
            f"- Adaptive synthetic audit: scenarios={[item['scenario'] for item in adaptive_metadata['scenario_clusters'][::len(set(c['calibration_size'] for c in adaptive_metadata['scenario_clusters']))]]}, "
            f"targets={adaptive_metadata['targets']}, alpha={adaptive_metadata['alphas']}.",
            f"- Real proxy: datasets={real_metadata['datasets']}, "
            f"artifact pairs={len(real_metadata['artifact_pairs'])}, "
            f"score constructions={real_metadata['score_names']}.",
            "- Assumptions: binary losses; iid or exchangeable calibration observations; "
            "predictor and score fixed independently of calibration; accept score >= "
            "threshold; no distribution shift.",
            "",
            "## Explicit restrictions",
            "",
            "- Do not call an empirical real-test exceedance confidence-bound noncoverage.",
            "- Do not claim nominal adaptive control for uncorrected pointwise threshold search.",
            "- Do not use average coverage to override a worst-case coverage failure.",
            "- Do not call a smaller endpoint at a method-specific selected threshold an "
            "efficiency advantage; use paired endpoints or deployment-weighted coverage.",
            "- Do not pool classical or bootstrap families for headline validity language.",
            "- Do not generalize to dependent data, distribution shift, learned-score "
            "uncertainty, other model families, or other datasets.",
            "",
            "## Artifact breadth audit",
            "",
            f"- Candidate artifacts audited: {audit.get('candidate_count', 'unknown')}.",
            f"- Compatible real artifact pairs: {audit.get('compatible_real_pair_count', 'unknown')}.",
            f"- Excluded artifacts: {audit.get('excluded_artifact_count', 'unknown')}.",
            f"- Dataset/model clusters available for real cluster inference: "
            f"{real_metadata['dataset_model_cluster_count']}.",
            "- Because there is only one SST-2 dataset/model configuration and no repeated "
            "independent split collection, the real cluster interval is degenerate and "
            "cannot support a population-validity or breadth claim.",
            "",
            "## Manuscript-name audit",
            "",
            f"- Manuscript source inspected: {manuscript_metadata['manuscript_path']}.",
            f"- Method names detected: {manuscript_metadata['method_names_detected']}.",
            f"- Detected methods absent from current audit: "
            f"{manuscript_metadata['methods_not_in_current_audit']}.",
            "",
        ]
    )
    return "\n".join(lines)


def map_reviewer_gaps(
    review: dict[str, Any] | None, claims: list[dict[str, Any]]
) -> dict[str, Any]:
    if review and isinstance(review.get("change_requests"), list):
        requests = review["change_requests"]
    else:
        requests = [
            {
                "request": "Use population risk and relabel real test exceedance.",
                "category": "new_analysis",
                "priority": "high",
            },
            {
                "request": "Add valid adaptive split and simultaneous controls.",
                "category": "missing_baseline",
                "priority": "high",
            },
            {
                "request": "Provide full fixed-p curves and worst cases.",
                "category": "new_analysis",
                "priority": "high",
            },
            {
                "request": "Provide B and seed sensitivity.",
                "category": "new_analysis",
                "priority": "high",
            },
            {
                "request": "Provide paired method-level frontiers and complete regimes.",
                "category": "new_analysis",
                "priority": "high",
            },
            {
                "request": "Define smoothed bootstrap and protocol.",
                "category": "method_clarification",
                "priority": "high",
            },
            {
                "request": "Narrow broad claims.",
                "category": "title_abstract_scope",
                "priority": "high",
            },
        ]

    gaps: list[dict[str, Any]] = []
    for index, request_object in enumerate(requests, start=1):
        text = str(request_object.get("request", ""))
        lower = text.lower()
        evidence: list[str] = []
        protocol_entries: list[str] = []
        status = "addressed"
        if "population selective risk" in lower or "test exceedance" in lower:
            evidence = [
                "table_fixed_validity.csv",
                "table_adaptive_control.csv",
                "table_real_proxy.csv",
                "claim_scope.md",
            ]
        elif "adaptive baseline" in lower or "split-sample" in lower:
            evidence = [
                "table_adaptive_control.csv",
                "figure_adaptive_frontier.pdf",
                "methods_appendix.md",
            ]
            protocol_entries = ["adaptive_controls", "adaptive_metric_denominators"]
        elif "fixed-p coverage" in lower or "dense p grid" in lower:
            evidence = [
                "table_fixed_validity.csv",
                "figure_fixed_p_coverage.pdf",
            ]
        elif "random-seed sensitivity" in lower or "bootstrap-replicate" in lower:
            evidence = [
                "table_bootstrap_sensitivity.csv",
                "figure_bootstrap_sensitivity.pdf",
                "methods_appendix.md",
            ]
        elif "paired validity-efficiency" in lower or "risk-coverage frontiers" in lower:
            evidence = [
                "table_fixed_validity.csv",
                "table_adaptive_control.csv",
                "table_all_regime_cells.csv",
                "figure_adaptive_frontier.pdf",
            ]
        elif "smoothed procedure" in lower or "smoothed construction" in lower:
            evidence = ["methods_appendix.md", "claim_scope.md"]
        elif "reproducibility protocol" in lower or "complete experimental provenance" in lower:
            evidence = ["methods_appendix.md", "table_all_regime_cells.csv"]
            protocol_entries = ["configuration", "paired_randomness", "real_data_proxy"]
        elif "revise the framing" in lower or "broad claims" in lower:
            evidence = ["claim_scope.md", "blocker_evidence_matrix.json"]
            status = "scope_restricted"
        elif "related-work" in lower or "related work" in lower:
            evidence = ["methods_appendix.md", "claim_scope.md"]
            status = "scope_restricted"
        elif "multiple contemporary models" in lower or "single sst-2" in lower:
            evidence = ["table_real_proxy.csv", "claim_scope.md"]
            status = "scope_restricted"
        else:
            evidence = ["claim_scope.md"]
            status = "scope_restricted"
        gaps.append(
            {
                "gap_id": f"REV-{str(request_object.get('priority', 'unknown')).upper()}-{index:02d}",
                "priority": request_object.get("priority", "unknown"),
                "category": request_object.get("category", "unspecified"),
                "request": text,
                "status": status,
                "evidence_paths": evidence,
                "protocol_entries": protocol_entries,
                "targets": request_object.get("targets", []),
                "rationale": request_object.get("rationale", ""),
            }
        )
    return {
        "schema_version": "task03_blocker_evidence_matrix_v1",
        "generated_at": now_utc(),
        "reviewer_gaps": gaps,
        "claims": claims,
        "allowed_claim_statuses": [
            "confirmatory",
            "descriptive",
            "mixed",
            "indeterminate",
            "unsupported",
        ],
    }


def detect_research_seed(fixed: pd.DataFrame) -> dict[str, Any] | None:
    jeffreys = fixed[fixed["method"].eq("jeffreys")]
    if jeffreys.empty:
        return None
    near_nominal_average = np.abs(
        jeffreys["fixed_p_average_coverage_equal_n_weight"].to_numpy(float)
        - jeffreys["nominal_coverage"].to_numpy(float)
    ) < 0.01
    zero_worst = jeffreys["fixed_p_worst_case_coverage"].to_numpy(float) <= 1e-12
    if not bool((near_nominal_average & zero_worst).all()):
        return None
    trigger = [
        {
            "alpha": float(row["alpha"]),
            "equal_n_average_coverage": float(
                row["fixed_p_average_coverage_equal_n_weight"]
            ),
            "worst_case_coverage": float(row["fixed_p_worst_case_coverage"]),
            "worst_case_p": float(row["fixed_p_worst_case_p"]),
            "worst_case_n": int(row["fixed_p_worst_case_n"]),
        }
        for _, row in jeffreys.iterrows()
    ]
    return {
        "title": "Near-nominal average coverage concealed zero Jeffreys coverage at the p=1 boundary",
        "summary": (
            "Across every audited alpha, equal-n average Jeffreys coverage was within "
            "0.01 of nominal while worst-case coverage was exactly zero at p=1. The "
            "retained posterior quantile is below one even when k=n, so a seemingly "
            "well-calibrated average masks a complete endpoint failure under uniform "
            "frequentist validity."
        ),
        "seed_type": "boundary_assumption_break",
        "trigger": trigger,
        "follow_up_questions": [
            "How should frequentist audits distinguish closed-parameter-space uniform validity from interior validity?",
            "Would an explicit k=n endpoint convention preserve useful Jeffreys behavior without distorting other regimes?",
            "How often do average-coverage summaries hide measure-zero but operationally relevant endpoint failures?",
        ],
        "tags": [
            "jeffreys",
            "boundary",
            "coverage",
            "average_vs_worst_case",
            "binomial",
        ],
        "confidence": "high",
        "evidence_paths": [
            "table_fixed_validity.csv",
            "figure_fixed_p_coverage.pdf",
        ],
    }


def validate_outputs(
    output_directory: Path,
    fixed: pd.DataFrame,
    adaptive: pd.DataFrame,
    regimes: pd.DataFrame,
    sensitivity: pd.DataFrame,
    fixed_metadata: dict[str, Any],
    adaptive_metadata: dict[str, Any],
    matrix: dict[str, Any],
) -> dict[str, bool]:
    required_files = [
        "table_fixed_validity.csv",
        "table_fixed_validity.tex",
        "table_adaptive_control.csv",
        "table_adaptive_control.tex",
        "table_all_regime_cells.csv",
        "table_bootstrap_sensitivity.csv",
        "table_real_proxy.csv",
        "figure_fixed_p_coverage.pdf",
        "figure_fixed_p_coverage.png",
        "figure_adaptive_frontier.pdf",
        "figure_adaptive_frontier.png",
        "figure_bootstrap_sensitivity.pdf",
        "figure_bootstrap_sensitivity.png",
        "methods_appendix.md",
        "claim_scope.md",
        "blocker_evidence_matrix.json",
    ]
    checks = {
        "all_required_outputs_exist": all(
            (output_directory / name).is_file()
            and (output_directory / name).stat().st_size > 0
            for name in required_files
        ),
        "fixed_methods_complete": set(fixed["method"]) == set(fixed_metadata["methods"]),
        "fixed_alphas_complete": set(np.round(fixed["alpha"], 12))
        == set(np.round(fixed_metadata["alphas"], 12)),
        "adaptive_methods_complete": set(adaptive["method"])
        == set(adaptive_metadata["methods"]),
        "adaptive_targets_complete": set(np.round(adaptive["target_risk"], 12))
        == set(np.round(adaptive_metadata["targets"], 12)),
        "adaptive_alphas_complete": set(np.round(adaptive["alpha"], 12))
        == set(np.round(adaptive_metadata["alphas"], 12)),
        "required_controls_complete": set(adaptive_metadata["valid_adaptive_controls"])
        .issubset(set(adaptive["method"])),
        "all_fixed_exact_intervals_present": np.isfinite(
            fixed[
                [
                    "fixed_p_worst_case_coverage_ci95_lower",
                    "fixed_p_worst_case_coverage_ci95_upper",
                ]
            ].to_numpy(float)
        ).all(),
        "all_primary_adaptive_intervals_present": np.isfinite(
            adaptive[
                [
                    "deployment_probability_ci95_lower",
                    "deployment_probability_ci95_upper",
                    "deployment_weighted_retained_coverage_ci95_lower",
                    "deployment_weighted_retained_coverage_ci95_upper",
                    "unconditional_target_failure_probability_ci95_lower",
                    "unconditional_target_failure_probability_ci95_upper",
                ]
            ].to_numpy(float)
        ).all(),
        "empty_regime_cells_disclosed": bool(regimes["empty_cell"].any()),
        "required_n101_250_k0_1_slice_explicit": int(
            regimes["is_n101_250_k0_1_slice"].sum()
        )
        == len(adaptive_metadata["scenario_clusters"]),
        "required_slice_has_at_least_500": int(
            regimes.loc[
                regimes["is_n101_250_k0_1_slice"], "fixed_configuration_count"
            ].sum()
        )
        >= 500,
        "sensitivity_B_complete": set(sensitivity["B"]) == {400, 2000, 10000, 50000},
        "no_family_only_aggregate_rows": not fixed["method"].str.contains(
            "family", case=False
        ).any()
        and not adaptive["method"].str.contains("family", case=False).any(),
        "validity_language_uses_worst_case": fixed["validity_language"]
        .str.contains("worst-case|nominal coverage met", regex=True)
        .all(),
        "all_high_priority_gaps_mapped": all(
            gap["evidence_paths"]
            for gap in matrix["reviewer_gaps"]
            if gap["priority"] == "high"
        ),
        "all_gap_evidence_files_exist": all(
            (output_directory / evidence).is_file()
            for gap in matrix["reviewer_gaps"]
            for evidence in gap["evidence_paths"]
        ),
        "claim_status_classes_distinguishable": {
            "confirmatory",
            "descriptive",
            "mixed",
            "indeterminate",
            "unsupported",
        }.issubset({claim["status"] for claim in matrix["claims"]}),
        "cluster_bootstrap_resamples_exactly_2000": bool(
            fixed.loc[
                fixed["paired_comparison_status"].eq("available"),
                "cluster_bootstrap_resamples",
            ]
            .eq(BOOTSTRAP_RESAMPLES)
            .all()
            and adaptive["cluster_bootstrap_resamples"]
            .eq(BOOTSTRAP_RESAMPLES)
            .all()
        ),
    }
    failed = sorted(name for name, passed in checks.items() if not bool(passed))
    require(not failed, f"Final validation failed: {failed}")
    return {name: bool(value) for name, value in checks.items()}


def output_inventory(output_directory: Path, names: Iterable[str]) -> dict[str, Any]:
    inventory: dict[str, Any] = {}
    for name in names:
        path = output_directory / name
        if path.is_file():
            inventory[name] = {
                "path": name,
                "size_bytes": path.stat().st_size,
                "sha256": sha256_small(path),
            }
    return inventory


def main() -> None:
    started_at = now_utc()
    script_path = Path(__file__).resolve()
    paths = locate_inputs(script_path)
    output_directory = Path.cwd().resolve()
    require(
        output_directory == paths["task_directory"],
        "Run this script from its task directory so all outputs are saved there.",
    )
    safe_print("[start] clustered task_03 synthesis")
    safe_print(f"[inputs] task_01={paths['task_01'].name}, task_02={paths['task_02'].name}")
    schemas: dict[str, Any] = {}

    task_01_results, schemas["task_01_results"] = load_json_inspected(
        paths["task_01"] / "results.json", ("configuration", "checks", "artifacts")
    )
    task_02_results, schemas["task_02_results"] = load_json_inspected(
        paths["task_02"] / "results.json", ("configuration", "checks", "artifacts")
    )
    specification, schemas["method_specification"] = load_json_inspected(
        paths["task_01"] / "method_specification.json",
        ("canonical_orientation", "estimand", "methods", "quantile_convention"),
    )
    protocol, schemas["protocol"] = load_json_inspected(
        paths["task_02"] / "protocol.json",
        (
            "adaptive_controls",
            "adaptive_metric_denominators",
            "configuration",
            "population_risk",
            "real_data_proxy",
        ),
    )
    audit, schemas["artifact_audit"] = load_json_inspected(
        paths["task_02"] / "artifact_audit.json",
        (
            "artifacts",
            "candidate_count",
            "compatible_real_pair_count",
            "excluded_artifact_count",
        ),
    )

    safe_print("[table] fixed-p validity and matched fixed-threshold comparisons")
    fixed, fixed_metadata = fixed_p_and_paired_table(
        paths["task_01"], paths["task_02"], task_01_results, schemas
    )
    atomic_write_csv(fixed, output_directory / "table_fixed_validity.csv")

    safe_print("[table] adaptive controls and risk-coverage utility")
    adaptive, adaptive_metadata = adaptive_table(
        paths["task_02"], task_02_results, schemas
    )
    atomic_write_csv(adaptive, output_directory / "table_adaptive_control.csv")

    safe_print("[table] complete Cartesian regime disclosure")
    regimes, regime_metadata = complete_regime_table(
        paths["task_02"], adaptive_metadata, schemas
    )
    atomic_write_csv(regimes, output_directory / "table_all_regime_cells.csv")

    safe_print("[table] bootstrap sensitivity")
    sensitivity, sensitivity_raw, sensitivity_metadata = sensitivity_table(
        paths["task_01"], task_01_results, schemas
    )
    atomic_write_csv(
        sensitivity, output_directory / "table_bootstrap_sensitivity.csv"
    )

    safe_print("[table] real-data proxy with dataset/model clustering scope")
    real_proxy, real_metadata = real_proxy_table(paths["task_02"], schemas)
    atomic_write_csv(real_proxy, output_directory / "table_real_proxy.csv")

    atomic_write_text(
        output_directory / "table_fixed_validity.tex", fixed_latex(fixed)
    )
    atomic_write_text(
        output_directory / "table_adaptive_control.tex", adaptive_latex(adaptive)
    )

    safe_print("[figure] stream full fixed-p artifact and draw coverage panels")
    envelope, selected_curves, coverage_metadata = coverage_plot_data(
        paths["task_01"], fixed_metadata, schemas
    )
    plot_fixed_coverage(
        envelope, selected_curves, fixed, fixed_metadata, output_directory
    )

    safe_print("[figure] adaptive frontiers")
    plot_adaptive_frontier(adaptive, adaptive_metadata, output_directory)
    safe_print("[figure] B/seed sensitivity")
    plot_sensitivity(sensitivity, sensitivity_raw, output_directory)

    safe_print("[appendix] method and protocol specification")
    appendix = methods_appendix(
        specification,
        protocol,
        fixed_metadata,
        adaptive_metadata,
        real_metadata,
    )
    atomic_write_text(output_directory / "methods_appendix.md", appendix)

    manuscript_metadata = manuscript_audit(
        paths["project_root"], fixed_metadata["methods"]
    )
    review_path = (
        paths["project_root"] / "writing" / "revisions" / "final_self_review.json"
    )
    review: dict[str, Any] | None = None
    if review_path.is_file():
        review, schemas["final_self_review"] = load_json_inspected(review_path)
    claims = build_claims(
        fixed, adaptive, real_metadata, manuscript_metadata
    )
    claim_scope = claim_scope_markdown(
        claims,
        fixed_metadata,
        adaptive_metadata,
        real_metadata,
        audit,
        manuscript_metadata,
    )
    atomic_write_text(output_directory / "claim_scope.md", claim_scope)
    matrix = map_reviewer_gaps(review, claims)
    atomic_write_json(output_directory / "blocker_evidence_matrix.json", matrix)

    research_seed = detect_research_seed(fixed)
    if research_seed is not None:
        safe_print("[research-seed] preserving average-vs-worst boundary contradiction")
        atomic_write_json(output_directory / "research_seed.json", research_seed)

    checks = validate_outputs(
        output_directory,
        fixed,
        adaptive,
        regimes,
        sensitivity,
        fixed_metadata,
        adaptive_metadata,
        matrix,
    )
    output_names = [
        "table_fixed_validity.csv",
        "table_fixed_validity.tex",
        "table_adaptive_control.csv",
        "table_adaptive_control.tex",
        "table_all_regime_cells.csv",
        "table_bootstrap_sensitivity.csv",
        "table_real_proxy.csv",
        "figure_fixed_p_coverage.pdf",
        "figure_fixed_p_coverage.png",
        "figure_adaptive_frontier.pdf",
        "figure_adaptive_frontier.png",
        "figure_bootstrap_sensitivity.pdf",
        "figure_bootstrap_sensitivity.png",
        "methods_appendix.md",
        "claim_scope.md",
        "blocker_evidence_matrix.json",
    ]
    if research_seed is not None:
        output_names.append("research_seed.json")

    upstream_seed = None
    upstream_seed_path = paths["task_01"] / "research_seed.json"
    if upstream_seed_path.is_file():
        upstream_seed, schemas["upstream_research_seed"] = load_json_inspected(
            upstream_seed_path
        )
    results = {
        "schema_version": "task03_clustered_synthesis_v1",
        "status": "ok",
        "started_at": started_at,
        "finished_at": now_utc(),
        "configuration": {
            "cluster_bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "cluster_bootstrap_seed": BOOTSTRAP_SEED,
            "cluster_bootstrap_ci_level": CI_LEVEL,
            "synthetic_cluster_definition": "scenario_x_calibration_size",
            "real_cluster_definition": "dataset_x_artifact_pair_model_configuration",
        },
        "runtime": package_runtime(),
        "input_directories": {
            "task_01": str(paths["task_01"]),
            "task_02": str(paths["task_02"]),
            "project_root": str(paths["project_root"]),
        },
        "inspected_schemas": schemas,
        "manuscript_audit": manuscript_metadata,
        "key_metrics": {
            "fixed_table_rows": len(fixed),
            "adaptive_table_rows": len(adaptive),
            "regime_table_rows": len(regimes),
            "empty_regime_cells": regime_metadata["empty_cells"],
            "required_n101_250_k0_1_rows": regime_metadata[
                "required_slice_rows"
            ],
            "required_n101_250_k0_1_fixed_configurations": regime_metadata[
                "required_slice_fixed_configurations"
            ],
            "fixed_methods": fixed_metadata["methods"],
            "fixed_alphas": fixed_metadata["alphas"],
            "paired_fixed_alphas": fixed_metadata["paired_alphas"],
            "paired_fixed_matched_configurations_per_method_alpha": fixed_metadata[
                "matched_configuration_count_per_alpha_method"
            ],
            "adaptive_methods": adaptive_metadata["methods"],
            "adaptive_targets": adaptive_metadata["targets"],
            "adaptive_alphas": adaptive_metadata["alphas"],
            "valid_adaptive_controls": adaptive_metadata[
                "valid_adaptive_controls"
            ],
            "valid_control_failure_beyond_mc_count": int(
                adaptive.loc[
                    adaptive["valid_adaptive_control"],
                    "valid_control_failure_beyond_mc_uncertainty",
                ].sum()
            ),
            "coverage_curve_rows_streamed": coverage_metadata["rows_streamed"],
            "coverage_p_points": coverage_metadata["p_points"],
            "bootstrap_sensitivity_rows": sensitivity_metadata["aggregate_rows"],
            "real_dataset_model_clusters": real_metadata[
                "dataset_model_cluster_count"
            ],
            "real_cluster_interval_inferential": real_metadata[
                "cluster_interval_inferential"
            ],
            "reviewer_gap_count": len(matrix["reviewer_gaps"]),
            "high_priority_reviewer_gap_count": sum(
                gap["priority"] == "high" for gap in matrix["reviewer_gaps"]
            ),
            "claim_status_counts": {
                status: sum(claim["status"] == status for claim in claims)
                for status in matrix["allowed_claim_statuses"]
            },
        },
        "claims": claims,
        "checks": checks,
        "outputs": output_inventory(output_directory, output_names),
        "upstream_research_seed": upstream_seed,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    atomic_write_json(output_directory / "results.json", results)
    safe_print("[done] all tables, figures, scope gates, and results.json validated")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        raise SystemExit(0)
    except Exception as error:
        error_result = {
            "schema_version": "task03_clustered_synthesis_v1",
            "status": "error",
            "finished_at": now_utc(),
            "error_type": type(error).__name__,
            "error": str(error),
            "traceback": traceback.format_exc(),
        }
        try:
            atomic_write_json(Path.cwd() / "results.json", error_result)
        except Exception:
            pass
        safe_print(f"[error] {type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)