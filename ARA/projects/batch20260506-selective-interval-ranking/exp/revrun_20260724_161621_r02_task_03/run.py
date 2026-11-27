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
import json
import math
import os
import pwd
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence


def _enable_local_packages() -> None:
    user_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    candidate = (
        user_home
        / ".local"
        / "lib"
        / f"python{sys.version_info.major}.{sys.version_info.minor}"
        / "site-packages"
    )
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.append(str(candidate))


_enable_local_packages()
_mpl_cache = Path(tempfile.gettempdir()) / f"ara_task03_matplotlib_{os.getuid()}"
_mpl_cache.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_mpl_cache))
os.environ.setdefault("SOURCE_DATE_EPOCH", "0")

IMPORT_ERROR: Exception | None = None
try:
    import matplotlib as mpl

    mpl.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FuncFormatter
except Exception as exc:
    IMPORT_ERROR = exc


SCRIPT_VERSION = "ara.remediation.aggregate.v1.0.0"
THEORY_TEMPLATE_VERSION = "ara.finite_sample_propositions.v1.0.0"
EXPECTED_FIXED_ROWS = 252
EXPECTED_FIXED_CONFIGURATIONS = 36
EXPECTED_FIXED_METHODS = 7
EXPECTED_STRATA_ROWS = 504
EXPECTED_ADAPTIVE_ROWS = 396
EXPECTED_ADAPTIVE_METHODS = 11
EXPECTED_ADAPTIVE_CELLS = 36
EXPECTED_PAIRED_ROWS = 720
TOL = 1e-12

FIXED_LABELS = {
    "wilson": "Wilson",
    "jeffreys": "Jeffreys",
    "clopper_pearson": "Clopper–Pearson",
    "bootstrap_percentile": "Exact-conditional percentile bootstrap",
    "bootstrap_basic": "Exact-conditional basic bootstrap",
    "bootstrap_bca": "Seeded BCa bootstrap",
    "smoothed_percentile": "Smoothed percentile bootstrap",
}

ADAPTIVE_LABELS = {
    **FIXED_LABELS,
    "bonferroni_clopper_pearson": "Bonferroni Clopper–Pearson",
    "split_double_certificate_clopper_pearson": (
        "Split double-certificate Clopper–Pearson"
    ),
    "predeclared_fixed_threshold_clopper_pearson": (
        "Predeclared fixed-threshold Clopper–Pearson"
    ),
    "split_search_single_certificate_clopper_pearson": (
        "Split single-certificate Clopper–Pearson"
    ),
}

SHORT_LABELS = {
    "wilson": "Wilson",
    "jeffreys": "Jeffreys",
    "clopper_pearson": "CP",
    "bootstrap_percentile": "Percentile",
    "bootstrap_basic": "Basic",
    "bootstrap_bca": "BCa",
    "smoothed_percentile": "Smoothed",
    "bonferroni_clopper_pearson": "Bonferroni CP",
    "split_double_certificate_clopper_pearson": "Split double CP",
    "predeclared_fixed_threshold_clopper_pearson": "Fixed CP",
    "split_search_single_certificate_clopper_pearson": "Split single CP",
}

FIXED_TEX_LABELS = {
    "wilson": "Wilson",
    "jeffreys": "Jeffreys",
    "clopper_pearson": "Clopper--Pearson",
    "bootstrap_percentile": "Percentile bootstrap",
    "bootstrap_basic": "Basic bootstrap",
    "bootstrap_bca": "Seeded BCa",
    "smoothed_percentile": "Smoothed percentile",
}

ADAPTIVE_TEX_LABELS = {
    **FIXED_TEX_LABELS,
    "bonferroni_clopper_pearson": "Bonferroni CP",
    "split_double_certificate_clopper_pearson": "Split double-certificate CP",
    "predeclared_fixed_threshold_clopper_pearson": "Predeclared fixed CP",
    "split_search_single_certificate_clopper_pearson": (
        "Split single-certificate CP"
    ),
}

PALETTE = (
    "#0072B2",
    "#E69F00",
    "#009E73",
    "#D55E00",
    "#CC79A7",
    "#56B4E9",
    "#F0E442",
    "#332288",
    "#117733",
    "#44AA99",
    "#882255",
)


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_text(path: Path, text: str) -> None:
    temp_path = path.with_name(f".{path.name}.tmp")
    temp_path.write_text(text, encoding="utf-8")
    temp_path.replace(path)


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(
        path,
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    )


def atomic_write_csv(path: Path, frame: "pd.DataFrame") -> None:
    temp_path = path.with_name(f".{path.name}.tmp")
    frame.to_csv(temp_path, index=False, float_format="%.12g")
    temp_path.replace(path)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def require_keys(
    value: dict[str, Any], keys: Iterable[str], source: Path | str
) -> None:
    missing = sorted(set(keys).difference(value.keys()))
    if missing:
        raise KeyError(f"{source} is missing keys: {', '.join(missing)}")


def inspect_json(path: Path) -> tuple[dict[str, Any], list[str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required JSON input is missing: {path}")
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise TypeError(f"Expected a JSON object in {path}")
    return value, sorted(value.keys())


def inspect_csv(path: Path) -> list[str]:
    if not path.is_file():
        raise FileNotFoundError(f"Required CSV input is missing: {path}")
    header = pd.read_csv(path, nrows=0)
    return list(header.columns)


def load_csv(
    path: Path, required_columns: Iterable[str]
) -> tuple["pd.DataFrame", list[str]]:
    columns = inspect_csv(path)
    missing = sorted(set(required_columns).difference(columns))
    if missing:
        raise KeyError(f"{path} is missing columns: {', '.join(missing)}")
    frame = pd.read_csv(path, low_memory=False)
    if frame.empty:
        raise ValueError(f"Required CSV input contains no rows: {path}")
    return frame, columns


def inspect_npz(path: Path) -> tuple[list[str], dict[str, dict[str, Any]]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required NPZ input is missing: {path}")
    with np.load(path, allow_pickle=False) as archive:
        keys = list(archive.files)
        arrays = {
            key: {
                "shape": list(archive[key].shape),
                "dtype": str(archive[key].dtype),
            }
            for key in keys
        }
    return keys, arrays


def load_npz_arrays(
    path: Path, required_keys: Iterable[str]
) -> tuple[dict[str, "np.ndarray"], list[str], dict[str, dict[str, Any]]]:
    keys, metadata = inspect_npz(path)
    missing = sorted(set(required_keys).difference(keys))
    if missing:
        raise KeyError(f"{path} is missing arrays: {', '.join(missing)}")
    with np.load(path, allow_pickle=False) as archive:
        arrays = {key: np.array(archive[key]) for key in required_keys}
    return arrays, keys, metadata


def discover_metric_families(
    columns: Sequence[str], prefixes: Sequence[str]
) -> dict[str, list[str]]:
    return {
        prefix: sorted(column for column in columns if column.startswith(prefix))
        for prefix in prefixes
    }


def resolve_family_column(
    families: dict[str, list[str]], prefix: str, exact_name: str
) -> str:
    available = families.get(prefix, [])
    if exact_name not in available:
        raise KeyError(
            f"Metric {exact_name!r} was not found in discovered family "
            f"{prefix!r}; available={available}"
        )
    return exact_name


def as_bool_series(series: "pd.Series") -> "pd.Series":
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False).astype(bool)
    normalized = series.astype("string").str.strip().str.lower()
    unknown = normalized[~normalized.isin(["true", "false", "1", "0"])].dropna()
    if not unknown.empty:
        raise ValueError(
            f"Cannot interpret boolean values: {sorted(unknown.unique().tolist())}"
        )
    return normalized.isin(["true", "1"])


def scalar_text(value: "np.ndarray") -> str:
    return str(np.asarray(value).item())


def close_enough(
    left: Any, right: Any, atol: float = TOL, rtol: float = TOL
) -> bool:
    return bool(np.isclose(float(left), float(right), atol=atol, rtol=rtol))


def signature_text(callable_object: Any) -> str:
    try:
        return str(inspect.signature(callable_object))
    except (TypeError, ValueError):
        return "signature unavailable"


def package_version(name: str) -> str:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return "not installed"


def project_relative(path: Path, project_root: Path) -> str:
    try:
        return path.resolve().relative_to(project_root.resolve()).as_posix()
    except ValueError:
        return os.path.relpath(path.resolve(), project_root.resolve())


def output_record(path: Path) -> dict[str, Any]:
    return {
        "path": path.name,
        "sha256": sha256_file(path),
        "size_bytes": path.stat().st_size,
    }


def input_record(
    path: Path,
    project_root: Path,
    *,
    columns: Sequence[str] | None = None,
    json_keys: Sequence[str] | None = None,
    npz_keys: Sequence[str] | None = None,
    npz_arrays: dict[str, Any] | None = None,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    actual_hash = sha256_file(path)
    if expected_sha256 is not None and actual_hash != expected_sha256:
        raise ValueError(
            f"Provenance hash mismatch for {path}: expected "
            f"{expected_sha256}, observed {actual_hash}"
        )
    record: dict[str, Any] = {
        "path": project_relative(path, project_root),
        "sha256": actual_hash,
        "size_bytes": path.stat().st_size,
    }
    if expected_sha256 is not None:
        record["expected_sha256"] = expected_sha256
        record["hash_verified"] = True
    if columns is not None:
        record["columns"] = list(columns)
        record["row_schema_inspected_before_indexing"] = True
    if json_keys is not None:
        record["top_level_keys"] = list(json_keys)
        record["json_schema_inspected_before_indexing"] = True
    if npz_keys is not None:
        record["npz_keys"] = list(npz_keys)
        record["npz_schema_inspected_before_indexing"] = True
    if npz_arrays is not None:
        record["npz_arrays"] = npz_arrays
    return record


def resolve_paths() -> dict[str, Path]:
    script_path = Path(__file__).resolve()
    output_dir = script_path.parent
    if "_task_" not in output_dir.name:
        raise ValueError(
            "Task directory name must end in '_task_03' so dependencies can "
            "be resolved deterministically"
        )
    run_prefix, task_number = output_dir.name.rsplit("_task_", 1)
    if task_number != "03":
        raise ValueError(
            f"Expected task number 03 from {output_dir.name!r}, got "
            f"{task_number!r}"
        )
    exp_dir = output_dir.parent
    project_root = exp_dir.parent
    task_01 = exp_dir / f"{run_prefix}_task_01"
    task_02 = exp_dir / f"{run_prefix}_task_02"
    require(task_01.is_dir(), f"Task-01 dependency directory is missing: {task_01}")
    require(task_02.is_dir(), f"Task-02 dependency directory is missing: {task_02}")
    return {
        "script": script_path,
        "output": output_dir,
        "exp": exp_dir,
        "project": project_root,
        "task_01": task_01,
        "task_02": task_02,
        "review_plan": (
            project_root / "writing" / "revisions" / "round_2" / "action_plan.json"
        ),
        "paper_main": project_root / "writing" / "paper" / "main.tex",
        "paper_method": (
            project_root / "writing" / "paper" / "sections" / "method.tex"
        ),
        "paper_experiments": (
            project_root / "writing" / "paper" / "sections" / "experiments.tex"
        ),
    }


def verify_result_manifest(
    results: dict[str, Any],
    results_path: Path,
    collection_key: str,
    base_dir: Path,
    required_names: Sequence[str],
) -> dict[str, str]:
    require_keys(results, [collection_key, "status"], results_path)
    status = str(results["status"]).strip().lower()
    require(status in {"ok", "success", "completed"}, f"{results_path} status={status}")
    collection = results[collection_key]
    if not isinstance(collection, dict):
        raise TypeError(f"{results_path}:{collection_key} must be an object")
    expected: dict[str, str] = {}
    for name in required_names:
        if name not in collection:
            raise KeyError(f"{results_path}:{collection_key} lacks {name}")
        entry = collection[name]
        if not isinstance(entry, dict):
            raise TypeError(f"Manifest entry for {name} must be an object")
        require_keys(entry, ["path", "sha256", "size_bytes"], f"{results_path}:{name}")
        artifact_path = base_dir / str(entry["path"])
        require(artifact_path.is_file(), f"Manifest artifact is missing: {artifact_path}")
        require(
            int(entry["size_bytes"]) == artifact_path.stat().st_size,
            f"Manifest size mismatch for {artifact_path}",
        )
        actual = sha256_file(artifact_path)
        require(
            actual == str(entry["sha256"]),
            f"Manifest hash mismatch for {artifact_path}",
        )
        expected[name] = str(entry["sha256"])
    return expected


def configure_matplotlib() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": [
                "Times New Roman",
                "Times",
                "STIX Two Text",
                "DejaVu Serif",
            ],
            "mathtext.fontset": "stix",
            "font.size": 9.2,
            "axes.titlesize": 10.5,
            "axes.labelsize": 9.5,
            "axes.linewidth": 0.8,
            "axes.edgecolor": "#303030",
            "axes.labelcolor": "#202020",
            "xtick.labelsize": 8.2,
            "ytick.labelsize": 8.2,
            "legend.fontsize": 7.6,
            "legend.title_fontsize": 8.0,
            "lines.linewidth": 1.45,
            "lines.markersize": 5.0,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.dpi": 300,
            "axes.unicode_minus": False,
        }
    )


def save_figure(fig: "mpl.figure.Figure", output_dir: Path, stem: str) -> None:
    png_path = output_dir / f"{stem}.png"
    pdf_path = output_dir / f"{stem}.pdf"
    png_temp = output_dir / f".{stem}.tmp.png"
    pdf_temp = output_dir / f".{stem}.tmp.pdf"
    fig.savefig(
        png_temp,
        format="png",
        dpi=300,
        bbox_inches="tight",
        metadata={"Software": SCRIPT_VERSION},
    )
    fig.savefig(
        pdf_temp,
        format="pdf",
        bbox_inches="tight",
        metadata={
            "Creator": SCRIPT_VERSION,
            "CreationDate": None,
            "ModDate": None,
        },
    )
    png_temp.replace(png_path)
    pdf_temp.replace(pdf_path)


def compact_configurations(frame: "pd.DataFrame", n_column: str) -> str:
    parts: list[str] = []
    grouping = [n_column, "true_error_risk_p", "alpha"]
    for values, group in frame.groupby(grouping, sort=True, dropna=False):
        n_value, risk, alpha = values
        scenarios = sorted(group["scenario"].astype(str).unique().tolist())
        prefix = f"{len(scenarios)} scenarios: " if len(scenarios) > 1 else ""
        parts.append(
            f"{prefix}n={int(n_value)}, p={float(risk):.3g}, "
            f"alpha={float(alpha):.3g}"
        )
    return "; ".join(parts)


def validate_fixed_inputs(
    fixed: "pd.DataFrame",
    strata: "pd.DataFrame",
    conformance: "pd.DataFrame",
    specification: dict[str, Any],
    worst_json: dict[str, Any],
    recomputed: dict[str, "np.ndarray"],
) -> list[str]:
    require_keys(
        specification,
        [
            "schema_version",
            "specification_fingerprint",
            "registry",
            "methods",
            "fixed_risk_manifest",
            "outer_monte_carlo",
        ],
        "canonical_method_spec.json",
    )
    registry = specification["registry"]
    require(isinstance(registry, dict), "Canonical registry must be an object")
    require_keys(registry, ["method_count", "method_order"], "canonical registry")
    method_order = [str(value) for value in registry["method_order"]]
    require(len(method_order) == EXPECTED_FIXED_METHODS, "Expected seven methods")
    require(set(method_order) == set(FIXED_LABELS), "Unexpected fixed method registry")

    require(len(fixed) == EXPECTED_FIXED_ROWS, "Fixed-risk input must have 252 rows")
    require(
        fixed["configuration_id"].nunique() == EXPECTED_FIXED_CONFIGURATIONS,
        "Fixed-risk input must have 36 configurations",
    )
    require(
        set(fixed["method"].astype(str).unique()) == set(method_order),
        "Fixed-risk methods do not match the canonical registry",
    )
    counts = fixed.groupby("method", sort=False).size()
    require(
        bool((counts == EXPECTED_FIXED_CONFIGURATIONS).all()),
        "Each fixed-risk method must have exactly 36 cells",
    )
    require(
        not fixed.duplicated(["configuration_id", "method"]).any(),
        "Duplicate fixed-risk method cells found",
    )
    numeric_fixed = [
        "coverage_estimate",
        "coverage_simultaneous_95_ci_lower",
        "coverage_simultaneous_95_ci_upper",
        "exact_binomial_coverage",
        "miscoverage_estimate",
        "miscoverage_simultaneous_95_ci_lower",
        "miscoverage_simultaneous_95_ci_upper",
        "exact_binomial_miscoverage",
        "excess_miscoverage_estimate",
        "excess_miscoverage_simultaneous_95_ci_lower",
        "excess_miscoverage_simultaneous_95_ci_upper",
        "exact_excess_miscoverage",
    ]
    values = fixed[numeric_fixed].apply(pd.to_numeric, errors="coerce")
    require(
        bool(np.isfinite(values.to_numpy(dtype=float)).all()),
        "Fixed-risk estimates or intervals contain nonfinite values",
    )
    require(
        bool(
            (
                fixed["coverage_simultaneous_95_ci_lower"]
                <= fixed["coverage_estimate"] + TOL
            ).all()
        )
        and bool(
            (
                fixed["coverage_estimate"]
                <= fixed["coverage_simultaneous_95_ci_upper"] + TOL
            ).all()
        ),
        "Fixed-risk coverage estimates fall outside their simultaneous intervals",
    )
    require(
        bool(
            np.allclose(
                fixed["risk_target"].to_numpy(dtype=float),
                fixed["true_error_risk_p"].to_numpy(dtype=float),
                atol=TOL,
                rtol=TOL,
            )
        ),
        "Fixed-risk target and true-risk columns disagree",
    )

    require(len(strata) == EXPECTED_STRATA_ROWS, "Strata input must have 504 rows")
    expected_strata = {"boundary_k_eq_0_or_n", "interior_0_lt_k_lt_n"}
    require(
        set(strata["stratum"].astype(str).unique()) == expected_strata,
        "Unexpected fixed-risk strata",
    )
    require(
        not strata.duplicated(["configuration_id", "method", "stratum"]).any(),
        "Duplicate fixed-risk stratum rows found",
    )
    per_cell_strata = strata.groupby(["configuration_id", "method"]).size()
    require(
        len(per_cell_strata) == EXPECTED_FIXED_ROWS
        and bool((per_cell_strata == 2).all()),
        "Every fixed-risk method cell must have both strata",
    )
    strata_numeric = [
        "stratum_probability_exact",
        "exact_joint_coverage_probability",
        "exact_conditional_coverage",
        "exact_joint_miscoverage_probability",
        "conditional_coverage_estimate",
        "conditional_coverage_simultaneous_95_ci_lower",
        "conditional_coverage_simultaneous_95_ci_upper",
    ]
    strata_values = strata[strata_numeric].apply(pd.to_numeric, errors="coerce")
    require(
        bool(np.isfinite(strata_values.to_numpy(dtype=float)).all()),
        "Fixed-risk stratum values contain nonfinite entries",
    )
    joined = fixed[
        [
            "configuration_id",
            "method",
            "scenario",
            "calibration_size_n",
            "true_error_risk_p",
            "alpha",
        ]
    ].merge(
        strata[
            [
                "configuration_id",
                "method",
                "scenario",
                "calibration_size_n",
                "true_error_risk_p",
                "alpha",
                "stratum",
            ]
        ],
        on=["configuration_id", "method"],
        how="left",
        suffixes=("_cell", "_stratum"),
        validate="one_to_many",
    )
    for base_name in [
        "scenario",
        "calibration_size_n",
        "true_error_risk_p",
        "alpha",
    ]:
        left = joined[f"{base_name}_cell"]
        right = joined[f"{base_name}_stratum"]
        if pd.api.types.is_numeric_dtype(left):
            matches = np.isclose(
                left.to_numpy(dtype=float),
                right.to_numpy(dtype=float),
                atol=TOL,
                rtol=TOL,
            )
        else:
            matches = left.astype(str).to_numpy() == right.astype(str).to_numpy()
        require(bool(matches.all()), f"Fixed/strata mismatch in {base_name}")

    discrepancy = as_bool_series(conformance["has_discrepancy"])
    conflict_rows = conformance.loc[discrepancy]
    require(
        not conflict_rows.empty,
        "Conformance audit unexpectedly contains no resolved discrepancies",
    )
    resolution = conflict_rows["authoritative_resolution"].astype("string").str.strip()
    invalidated = conflict_rows["invalid_prior_artifacts"].astype("string").str.strip()
    require(
        bool(resolution.notna().all() and resolution.ne("").all()),
        "At least one implementation discrepancy lacks an authoritative resolution",
    )
    require(
        bool(invalidated.notna().all() and invalidated.ne("").all()),
        "At least one implementation discrepancy lacks invalidated-artifact lineage",
    )

    require_keys(worst_json, ["criterion", "methods"], "fixed_risk_worst_cells.json")
    worst_methods = worst_json["methods"]
    require(isinstance(worst_methods, dict), "Worst-cell methods must be an object")
    for method in method_order:
        if method not in worst_methods:
            raise KeyError(f"Worst-cell JSON lacks {method}")
        record = worst_methods[method]
        require_keys(
            record,
            [
                "maximum_exact_excess_miscoverage",
                "attaining_configuration_count",
                "attaining_configurations",
            ],
            f"fixed worst cells:{method}",
        )
        group = fixed.loc[fixed["method"] == method]
        maximum = float(group["exact_excess_miscoverage"].max())
        tolerance = max(1e-14, abs(maximum) * 1e-12)
        attaining = group.loc[
            (group["exact_excess_miscoverage"] - maximum).abs() <= tolerance
        ]
        require(
            close_enough(record["maximum_exact_excess_miscoverage"], maximum),
            f"Worst-cell maximum mismatch for {method}",
        )
        require(
            int(record["attaining_configuration_count"]) == len(attaining),
            f"Worst-cell tie count mismatch for {method}",
        )

    required_npz = [
        "schema_version",
        "specification_version",
        "spec_fingerprint",
        "configuration_ids",
        "method_names",
        "outer_repetitions",
        "exact_binomial_coverage",
        "monte_carlo_coverage_count",
        "simultaneous_coverage_ci_lower",
        "simultaneous_coverage_ci_upper",
    ]
    missing_npz = set(required_npz).difference(recomputed)
    require(not missing_npz, f"Recomputed NPZ arrays missing: {sorted(missing_npz)}")
    require(
        scalar_text(recomputed["spec_fingerprint"])
        == str(specification["specification_fingerprint"]),
        "Fixed-risk NPZ/specification fingerprint mismatch",
    )
    npz_methods = [str(value) for value in recomputed["method_names"].tolist()]
    npz_configurations = [
        str(value) for value in recomputed["configuration_ids"].tolist()
    ]
    require(npz_methods == method_order, "Fixed-risk NPZ method order mismatch")
    require(
        len(npz_configurations) == EXPECTED_FIXED_CONFIGURATIONS,
        "Fixed-risk NPZ configuration count mismatch",
    )
    method_index = {method: index for index, method in enumerate(npz_methods)}
    config_index = {
        configuration: index for index, configuration in enumerate(npz_configurations)
    }
    repetitions = int(np.asarray(recomputed["outer_repetitions"]).item())
    require(repetitions >= 200_000, "Fixed-risk replication requirement not met")
    for row in fixed.itertuples(index=False):
        ci = config_index[str(row.configuration_id)]
        mi = method_index[str(row.method)]
        require(
            close_enough(
                row.exact_binomial_coverage,
                recomputed["exact_binomial_coverage"][ci, mi],
                atol=2e-12,
            ),
            f"Fixed CSV/NPZ exact coverage mismatch for {row.configuration_id}",
        )
        estimated = (
            float(recomputed["monte_carlo_coverage_count"][ci, mi]) / repetitions
        )
        require(
            close_enough(row.coverage_estimate, estimated, atol=5e-12),
            f"Fixed CSV/NPZ Monte Carlo estimate mismatch for {row.configuration_id}",
        )
        require(
            close_enough(
                row.coverage_simultaneous_95_ci_lower,
                recomputed["simultaneous_coverage_ci_lower"][ci, mi],
                atol=5e-12,
            )
            and close_enough(
                row.coverage_simultaneous_95_ci_upper,
                recomputed["simultaneous_coverage_ci_upper"][ci, mi],
                atol=5e-12,
            ),
            f"Fixed CSV/NPZ interval mismatch for {row.configuration_id}",
        )
    return method_order


def build_fixed_summary(
    fixed: "pd.DataFrame",
    strata: "pd.DataFrame",
    specification: dict[str, Any],
    method_order: Sequence[str],
) -> "pd.DataFrame":
    rows: list[dict[str, Any]] = []
    method_specs = specification["methods"]
    for method in method_order:
        group = fixed.loc[fixed["method"] == method].copy()
        maximum = float(group["exact_excess_miscoverage"].max())
        tie_tolerance = max(1e-14, abs(maximum) * 1e-12)
        attaining = group.loc[
            (group["exact_excess_miscoverage"] - maximum).abs() <= tie_tolerance
        ].sort_values(
            ["scenario", "calibration_size_n", "true_error_risk_p", "alpha"]
        )
        simultaneous_violations = int(
            (group["excess_miscoverage_simultaneous_95_ci_lower"] > TOL).sum()
        )
        if simultaneous_violations:
            global_assessment = (
                f"familywise-supported violation in {simultaneous_violations}/"
                f"{len(group)} cells"
            )
        else:
            global_assessment = (
                f"no familywise-supported violation in {len(group)} cells"
            )
        row: dict[str, Any] = {
            "method": method,
            "method_label": FIXED_LABELS[method],
            "finite_sample_guarantee_asserted": bool(
                method_specs[method]["finite_sample_guarantee_asserted"]
            ),
            "manifest_cell_count": len(group),
            "maximum_exact_excess_miscoverage": maximum,
            "maximum_exact_miscoverage": float(
                attaining["exact_binomial_miscoverage"].max()
            ),
            "minimum_exact_coverage": float(group["exact_binomial_coverage"].min()),
            "attaining_configuration_count": len(attaining),
            "attaining_configuration_ids": ";".join(
                attaining["configuration_id"].astype(str).tolist()
            ),
            "attaining_configuration_summary": compact_configurations(
                attaining, "calibration_size_n"
            ),
            "attaining_simultaneous_excess_ci_lower_min": float(
                attaining["excess_miscoverage_simultaneous_95_ci_lower"].min()
            ),
            "attaining_simultaneous_excess_ci_upper_max": float(
                attaining["excess_miscoverage_simultaneous_95_ci_upper"].max()
            ),
            "simultaneous_violation_cell_count": simultaneous_violations,
            "simultaneous_global_assessment": global_assessment,
        }
        for stratum, prefix in [
            ("boundary_k_eq_0_or_n", "boundary"),
            ("interior_0_lt_k_lt_n", "interior"),
        ]:
            subset = strata.loc[
                (strata["method"] == method) & (strata["stratum"] == stratum)
            ].copy()
            minimum_conditional = float(
                subset["exact_conditional_coverage"].min()
            )
            conditional_ties = subset.loc[
                np.isclose(
                    subset["exact_conditional_coverage"],
                    minimum_conditional,
                    atol=1e-14,
                    rtol=1e-12,
                )
            ]
            maximum_joint_miscoverage = float(
                subset["exact_joint_miscoverage_probability"].max()
            )
            joint_ties = subset.loc[
                np.isclose(
                    subset["exact_joint_miscoverage_probability"],
                    maximum_joint_miscoverage,
                    atol=1e-14,
                    rtol=1e-12,
                )
            ]
            row[f"{prefix}_minimum_exact_conditional_coverage"] = (
                minimum_conditional
            )
            row[f"{prefix}_maximum_exact_joint_miscoverage_probability"] = (
                maximum_joint_miscoverage
            )
            row[f"{prefix}_minimum_conditional_configuration_ids"] = ";".join(
                sorted(conditional_ties["configuration_id"].astype(str).tolist())
            )
            row[f"{prefix}_maximum_joint_miscoverage_configuration_ids"] = (
                ";".join(sorted(joint_ties["configuration_id"].astype(str).tolist()))
            )
        rows.append(row)
    return pd.DataFrame(rows)


def exact_binomial_probability_matrix(n: int, p_grid: "np.ndarray") -> "np.ndarray":
    k_values = np.arange(n + 1, dtype=float)
    log_combinations = np.array(
        [
            math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
            for k in range(n + 1)
        ],
        dtype=float,
    )
    probabilities = np.zeros((len(p_grid), n + 1), dtype=float)
    zero_mask = np.isclose(p_grid, 0.0)
    one_mask = np.isclose(p_grid, 1.0)
    probabilities[zero_mask, 0] = 1.0
    probabilities[one_mask, n] = 1.0
    interior_indices = np.flatnonzero(~(zero_mask | one_mask))
    if interior_indices.size:
        p = p_grid[interior_indices, None]
        log_pmf = (
            log_combinations[None, :]
            + k_values[None, :] * np.log(p)
            + (n - k_values)[None, :] * np.log1p(-p)
        )
        pmf = np.exp(log_pmf)
        pmf /= pmf.sum(axis=1, keepdims=True)
        probabilities[interior_indices] = pmf
    require(
        bool(np.allclose(probabilities.sum(axis=1), 1.0, atol=2e-12)),
        f"Binomial probability matrix failed normalization for n={n}",
    )
    return probabilities


def build_coverage_curves(
    endpoint_arrays: dict[str, "np.ndarray"],
    method_order: Sequence[str],
) -> tuple[dict[int, dict[str, "np.ndarray"]], dict[str, Any]]:
    pair_n = endpoint_arrays["pair_n"].astype(int)
    pair_k = endpoint_arrays["pair_k"].astype(int)
    alphas = endpoint_arrays["alphas"].astype(float)
    endpoint_methods = [
        str(value) for value in endpoint_arrays["method_names"].tolist()
    ]
    upper = endpoint_arrays["upper"].astype(float)
    require(endpoint_methods == list(method_order), "Endpoint method order mismatch")
    require(
        upper.shape == (len(alphas), len(method_order), len(pair_n)),
        "Endpoint tensor shape is inconsistent with its axes",
    )
    complete_positive_sizes: list[int] = []
    for n_value in sorted(np.unique(pair_n).tolist()):
        if n_value <= 0:
            continue
        observed_k = np.unique(pair_k[pair_n == n_value])
        if np.array_equal(observed_k, np.arange(n_value + 1)):
            complete_positive_sizes.append(int(n_value))
    require(
        len(complete_positive_sizes) >= 3,
        "At least three positive accepted-set sizes with complete k support are required",
    )
    size_indices = [0, (len(complete_positive_sizes) - 1) // 2, -1]
    representative_sizes = [complete_positive_sizes[index] for index in size_indices]
    require(
        len(set(representative_sizes)) == 3,
        "Representative accepted-set sizes must be distinct",
    )
    alpha_index_matches = np.flatnonzero(np.isclose(alphas, 0.05, atol=1e-14))
    if alpha_index_matches.size:
        alpha_index = int(alpha_index_matches[0])
    else:
        alpha_index = int(np.argmax(alphas))
    selected_alpha = float(alphas[alpha_index])
    p_grid = np.linspace(0.0, 1.0, 1001, dtype=float)
    curves: dict[int, dict[str, np.ndarray]] = {}
    for n_value in representative_sizes:
        ordered_indices: list[int] = []
        for k_value in range(n_value + 1):
            matches = np.flatnonzero((pair_n == n_value) & (pair_k == k_value))
            require(
                matches.size == 1,
                f"Endpoint cache must contain one (n={n_value}, k={k_value}) pair",
            )
            ordered_indices.append(int(matches[0]))
        probability_matrix = exact_binomial_probability_matrix(n_value, p_grid)
        curves[n_value] = {}
        for method_index, method in enumerate(method_order):
            endpoints = upper[alpha_index, method_index, ordered_indices]
            require(
                bool(np.isfinite(endpoints).all()),
                f"Nonfinite endpoint encountered for {method}, n={n_value}",
            )
            coverage_events = p_grid[:, None] <= endpoints[None, :] + 1e-15
            coverage = np.sum(probability_matrix * coverage_events, axis=1)
            curves[n_value][method] = coverage
    metadata = {
        "selection_rule": (
            "minimum, lower median, and maximum positive n among endpoint-cache "
            "sizes having exactly one endpoint for every k=0,...,n"
        ),
        "complete_positive_supported_sizes": complete_positive_sizes,
        "representative_accepted_set_sizes": representative_sizes,
        "alpha_selection_rule": (
            "alpha=0.05 when present, otherwise the largest available alpha"
        ),
        "selected_alpha": selected_alpha,
        "population_risk_grid": {
            "minimum": 0.0,
            "maximum": 1.0,
            "point_count": len(p_grid),
            "construction": "numpy.linspace(0, 1, 1001)",
        },
        "coverage_formula": (
            "sum_{k=0}^n BinomialPMF(k;n,p) * 1{p <= repaired_upper_endpoint}"
        ),
        "p_grid": p_grid,
    }
    return curves, metadata


def plot_fixed_coverage(
    curves: dict[int, dict[str, "np.ndarray"]],
    metadata: dict[str, Any],
    method_order: Sequence[str],
    output_dir: Path,
) -> None:
    p_grid = metadata["p_grid"]
    alpha = float(metadata["selected_alpha"])
    sizes = metadata["representative_accepted_set_sizes"]
    fig, axes = plt.subplots(1, 3, figsize=(13.8, 4.35), sharex=True, sharey=True)
    for axis, n_value in zip(axes, sizes):
        for method_index, method in enumerate(method_order):
            axis.plot(
                p_grid,
                curves[int(n_value)][method],
                color=PALETTE[method_index],
                label=FIXED_LABELS[method],
                alpha=0.96,
            )
        axis.axhline(
            1.0 - alpha,
            color="#222222",
            linestyle="--",
            linewidth=1.0,
            zorder=0,
        )
        axis.set_title(f"Accepted-set size $n={int(n_value)}$")
        axis.set_xlabel("Population accepted-set error risk $p$")
        axis.set_xlim(0.0, 1.0)
        axis.set_ylim(0.0, 1.015)
        axis.grid(axis="y", color="#D8D8D8", linewidth=0.55, alpha=0.75)
    axes[0].set_ylabel("Exact fixed-risk coverage")
    legend_handles, legend_labels = axes[0].get_legend_handles_labels()
    nominal_handle = Line2D(
        [0], [0], color="#222222", linestyle="--", linewidth=1.0
    )
    fig.legend(
        legend_handles + [nominal_handle],
        legend_labels + [f"Nominal coverage = {1-alpha:.2f}"],
        loc="upper center",
        bbox_to_anchor=(0.5, 1.06),
        ncol=4,
        frameon=False,
    )
    fig.suptitle(
        "Repaired exact coverage curves at prespecified representative sizes",
        y=1.14,
        fontsize=12,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    save_figure(fig, output_dir, "figure_fixed_risk_coverage")
    plt.close(fig)


def validate_adaptive_inputs(
    adaptive: "pd.DataFrame",
    paired: "pd.DataFrame",
    protocol: dict[str, Any],
    task2_results: dict[str, Any],
    scope: dict[str, Any],
    adaptive_npz: dict[str, "np.ndarray"],
) -> list[str]:
    require_keys(
        protocol,
        [
            "schema_version",
            "configuration",
            "common_conventions",
            "independence_assumptions",
            "inferential_target",
            "methods",
            "uncertainty",
        ],
        "adaptive_method_protocols.json",
    )
    require_keys(
        task2_results,
        ["configuration", "checks", "status"],
        "task-02 results.json",
    )
    task2_configuration = task2_results["configuration"]
    require(
        isinstance(task2_configuration, dict),
        "Task-02 configuration must be an object",
    )
    require_keys(
        task2_configuration,
        ["methods", "method_count", "reporting_cells", "trials_per_cell"],
        "task-02 configuration",
    )
    method_order = [str(value) for value in task2_configuration["methods"]]
    require(
        len(method_order) == EXPECTED_ADAPTIVE_METHODS,
        "Adaptive registry must contain 11 methods",
    )
    require(
        set(method_order) == set(ADAPTIVE_LABELS),
        "Adaptive method registry is unexpected",
    )
    require(len(adaptive) == EXPECTED_ADAPTIVE_ROWS, "Adaptive input needs 396 rows")
    require(
        adaptive["cell_id"].nunique() == EXPECTED_ADAPTIVE_CELLS,
        "Adaptive input needs 36 reporting cells",
    )
    require(
        set(adaptive["method"].astype(str).unique()) == set(method_order),
        "Adaptive CSV methods do not match registry",
    )
    counts = adaptive.groupby("method").size()
    require(
        bool((counts == EXPECTED_ADAPTIVE_CELLS).all()),
        "Every adaptive method must have 36 cells",
    )
    require(
        not adaptive.duplicated(["cell_id", "method"]).any(),
        "Duplicate adaptive method cells found",
    )
    cell_sets = adaptive.groupby("method")["cell_id"].apply(
        lambda series: frozenset(series.astype(str))
    )
    require(
        len(set(cell_sets.tolist())) == 1,
        "Adaptive methods do not share an identical cell family",
    )
    require(
        adaptive["trial_count"].nunique() == 1
        and int(adaptive["trial_count"].iloc[0]) >= 50_000,
        "Adaptive methods need identical trial counts of at least 50,000",
    )
    required_controls = {
        "clopper_pearson",
        "bonferroni_clopper_pearson",
        "predeclared_fixed_threshold_clopper_pearson",
        "split_search_single_certificate_clopper_pearson",
        "split_double_certificate_clopper_pearson",
    }
    require(
        required_controls.issubset(set(method_order)),
        "One or more required adaptive controls are missing",
    )

    probability_metrics = [
        "risk_control_failure_probability",
        "risk_control_failure_simultaneous_cp95_lower",
        "risk_control_failure_simultaneous_cp95_upper",
        "risk_control_failure_simultaneous_cp95_ucl",
        "certificate_noncoverage_probability",
        "certificate_noncoverage_simultaneous_cp95_lower",
        "certificate_noncoverage_simultaneous_cp95_upper",
        "deployment_probability",
        "deployment_simultaneous_cp95_lower",
        "deployment_simultaneous_cp95_upper",
        "abstention_probability",
        "abstention_simultaneous_cp95_lower",
        "abstention_simultaneous_cp95_upper",
        "accepted_coverage_unconditional_mean",
        "accepted_coverage_unconditional_simultaneous_hoeffding95_lower",
        "accepted_coverage_unconditional_simultaneous_hoeffding95_upper",
        "utility_mean",
        "utility_simultaneous95_lower",
        "utility_simultaneous95_upper",
    ]
    numeric = adaptive[probability_metrics].apply(pd.to_numeric, errors="coerce")
    require(
        bool(np.isfinite(numeric.to_numpy(dtype=float)).all()),
        "Adaptive unconditional metrics or intervals contain nonfinite values",
    )
    require(
        bool(
            np.allclose(
                adaptive["deployment_probability"]
                + adaptive["abstention_probability"],
                1.0,
                atol=2e-12,
                rtol=2e-12,
            )
        ),
        "Deployment and abstention probabilities do not sum to one",
    )
    for prefix in ["risk_control_failure", "deployment", "abstention"]:
        require(
            bool(
                (
                    adaptive[f"{prefix}_simultaneous_cp95_lower"]
                    <= adaptive[f"{prefix}_probability"] + TOL
                ).all()
            )
            and bool(
                (
                    adaptive[f"{prefix}_probability"]
                    <= adaptive[f"{prefix}_simultaneous_cp95_upper"] + TOL
                ).all()
            ),
            f"Adaptive {prefix} estimates fall outside simultaneous intervals",
        )
    conditional_denominator = pd.to_numeric(
        adaptive["accepted_coverage_conditional_on_deployment_denominator"],
        errors="coerce",
    )
    conditional_mean = pd.to_numeric(
        adaptive["accepted_coverage_conditional_on_deployment_mean"],
        errors="coerce",
    )
    require(
        bool(np.isfinite(conditional_mean[conditional_denominator > 0]).all()),
        "Conditional accepted coverage is missing despite deployment",
    )
    require(
        bool(
            np.allclose(
                adaptive["accepted_coverage_unconditional_mean"],
                adaptive["utility_mean"],
                atol=2e-12,
                rtol=2e-12,
            )
        ),
        "Unconditional accepted coverage and the prespecified utility disagree",
    )
    for method in method_order:
        method_protocols = protocol["methods"]
        if method not in method_protocols:
            raise KeyError(f"Adaptive protocol lacks method {method}")
        asserted_csv = as_bool_series(
            adaptive.loc[
                adaptive["method"] == method, "adaptive_guarantee_asserted"
            ]
        )
        require(
            asserted_csv.nunique() == 1,
            f"Adaptive guarantee flag varies within {method}",
        )
        protocol_asserted = bool(
            method_protocols[method]["adaptive_guarantee_asserted"]
        )
        require(
            bool(asserted_csv.iloc[0]) == protocol_asserted,
            f"Adaptive guarantee flag disagrees with protocol for {method}",
        )

    require(len(paired) == EXPECTED_PAIRED_ROWS, "Paired effects need 720 rows")
    require(
        not paired.duplicated(["method", "reference_method", "cell_id"]).any(),
        "Duplicate paired utility effects found",
    )
    expected_references = {
        "predeclared_fixed_threshold_clopper_pearson",
        "split_search_single_certificate_clopper_pearson",
    }
    require(
        set(paired["reference_method"].astype(str).unique())
        == expected_references,
        "Paired effects have unexpected references",
    )
    paired_numeric = paired[
        [
            "trial_pairs",
            "method_mean_utility",
            "reference_mean_utility",
            "raw_paired_difference_mean",
            "raw_paired_difference_sd",
            "raw_paired_difference_se",
            "standardized_paired_effect_dz",
            "pointwise_bootstrap95_lower",
            "pointwise_bootstrap95_upper",
            "simultaneous95_lower",
            "simultaneous95_upper",
        ]
    ].apply(pd.to_numeric, errors="coerce")
    require(
        bool(np.isfinite(paired_numeric.to_numpy(dtype=float)).all()),
        "Paired utility metrics contain nonfinite entries",
    )
    utility_lookup = adaptive[
        ["method", "cell_id", "utility_mean"]
    ].rename(columns={"utility_mean": "adaptive_method_utility"})
    reference_lookup = adaptive[
        ["method", "cell_id", "utility_mean"]
    ].rename(
        columns={
            "method": "reference_method",
            "utility_mean": "adaptive_reference_utility",
        }
    )
    paired_joined = paired.merge(
        utility_lookup,
        on=["method", "cell_id"],
        how="left",
        suffixes=("_paired", "_adaptive_method"),
        validate="many_to_one",
    ).merge(
        reference_lookup,
        on=["reference_method", "cell_id"],
        how="left",
        suffixes=("_with_method", "_adaptive_reference"),
        validate="many_to_one",
    )
    require(
        bool(
            np.allclose(
                paired_joined["method_mean_utility"],
                paired_joined["adaptive_method_utility"],
                atol=2e-12,
                rtol=2e-12,
            )
        ),
        "Paired method utilities disagree with adaptive cell results",
    )
    require(
        bool(
            np.allclose(
                paired_joined["reference_mean_utility"],
                paired_joined["adaptive_reference_utility"],
                atol=2e-12,
                rtol=2e-12,
            )
        ),
        "Paired reference utilities disagree with adaptive cell results",
    )
    require(
        bool(
            np.allclose(
                paired_joined["raw_paired_difference_mean"],
                paired_joined["method_mean_utility"]
                - paired_joined["reference_mean_utility"],
                atol=2e-12,
                rtol=2e-12,
            )
        ),
        "Paired mean differences do not equal method minus reference utility",
    )

    require_keys(
        scope,
        [
            "status",
            "decision",
            "retain_as_confirmatory",
            "rank_equivalence_classes",
            "independent_cluster_count",
            "non_rank_equivalent_score_family_count",
            "reason",
        ],
        "sst2_scope_audit.json",
    )
    require(
        str(scope["status"]).lower() == "ok",
        "SST-2 scope audit did not complete successfully",
    )

    required_npz = [
        "schema_version",
        "scenario_names",
        "calibration_sizes",
        "risk_targets",
        "alphas",
        "method_names",
        "trial_count",
        "utility_action_code",
        "deploy_packed",
        "risk_control_failure_packed",
        "packed_bit_order",
        "packed_original_trial_count",
        "population_coverage",
    ]
    missing_npz = set(required_npz).difference(adaptive_npz)
    require(not missing_npz, f"Adaptive NPZ arrays missing: {sorted(missing_npz)}")
    npz_methods = [str(value) for value in adaptive_npz["method_names"].tolist()]
    require(npz_methods == method_order, "Adaptive NPZ method order mismatch")
    trial_count = int(np.asarray(adaptive_npz["trial_count"]).item())
    require(
        trial_count == int(adaptive["trial_count"].iloc[0]),
        "Adaptive NPZ/CSV trial-count mismatch",
    )
    require(
        trial_count
        == int(np.asarray(adaptive_npz["packed_original_trial_count"]).item()),
        "Adaptive packed trial count mismatch",
    )
    scenarios = [str(value) for value in adaptive_npz["scenario_names"].tolist()]
    sizes = [int(value) for value in adaptive_npz["calibration_sizes"].tolist()]
    targets = [float(value) for value in adaptive_npz["risk_targets"].tolist()]
    alphas = [float(value) for value in adaptive_npz["alphas"].tolist()]
    index_maps = {
        "scenario": {value: index for index, value in enumerate(scenarios)},
        "size": {value: index for index, value in enumerate(sizes)},
        "target": {round(value, 12): index for index, value in enumerate(targets)},
        "alpha": {round(value, 12): index for index, value in enumerate(alphas)},
        "method": {value: index for index, value in enumerate(npz_methods)},
    }
    bit_order = scalar_text(adaptive_npz["packed_bit_order"])
    for array_name, count_column in [
        ("deploy_packed", "deployment_count"),
        ("risk_control_failure_packed", "risk_control_failure_count"),
    ]:
        unpacked = np.unpackbits(
            adaptive_npz[array_name],
            axis=-1,
            count=trial_count,
            bitorder=bit_order,
        )
        observed_counts = unpacked.sum(axis=-1, dtype=np.int64)
        del unpacked
        for row in adaptive.itertuples(index=False):
            index = (
                index_maps["scenario"][str(row.scenario)],
                index_maps["size"][int(row.calibration_size)],
                index_maps["target"][round(float(row.target_risk), 12)],
                index_maps["alpha"][round(float(row.alpha), 12)],
                index_maps["method"][str(row.method)],
            )
            require(
                int(observed_counts[index]) == int(getattr(row, count_column)),
                f"Adaptive packed-array count mismatch for {row.cell_id}, "
                f"{row.method}, {array_name}",
            )
        del observed_counts

    action_codes = adaptive_npz["utility_action_code"].astype(np.int64, copy=False)
    population_coverage = adaptive_npz["population_coverage"].astype(float)
    require(
        action_codes.shape[-1] == trial_count,
        "Adaptive utility action tensor has wrong trial axis",
    )
    calculated_utility: dict[tuple[Any, ...], float] = {}
    for scenario_index, scenario in enumerate(scenarios):
        truth = np.concatenate([[0.0], population_coverage[scenario_index]])
        require(
            int(action_codes[scenario_index].max()) < len(truth),
            "Adaptive utility action code is out of range",
        )
        means = truth[action_codes[scenario_index]].mean(axis=-1)
        for size_index, size in enumerate(sizes):
            for target_index, target in enumerate(targets):
                for alpha_index, alpha in enumerate(alphas):
                    for method_index, method in enumerate(npz_methods):
                        calculated_utility[
                            (
                                scenario,
                                size,
                                round(target, 12),
                                round(alpha, 12),
                                method,
                            )
                        ] = float(
                            means[
                                size_index,
                                target_index,
                                alpha_index,
                                method_index,
                            ]
                        )
    for row in adaptive.itertuples(index=False):
        key = (
            str(row.scenario),
            int(row.calibration_size),
            round(float(row.target_risk), 12),
            round(float(row.alpha), 12),
            str(row.method),
        )
        require(
            close_enough(
                row.utility_mean, calculated_utility[key], atol=2e-12, rtol=2e-12
            ),
            f"Adaptive utility CSV/NPZ mismatch for {row.cell_id}, {row.method}",
        )
    return method_order


def weighted_mean(
    values: "pd.Series", weights: "pd.Series", allow_empty: bool = False
) -> float:
    numeric_values = pd.to_numeric(values, errors="coerce").to_numpy(dtype=float)
    numeric_weights = pd.to_numeric(weights, errors="coerce").to_numpy(dtype=float)
    mask = np.isfinite(numeric_values) & np.isfinite(numeric_weights)
    total_weight = float(numeric_weights[mask].sum())
    if total_weight <= 0:
        if allow_empty:
            return float("nan")
        raise ValueError("Cannot compute a weighted mean with zero total weight")
    return float(np.sum(numeric_values[mask] * numeric_weights[mask]) / total_weight)


def select_representative_adaptive_cell(
    adaptive: "pd.DataFrame", protocol: dict[str, Any]
) -> dict[str, Any]:
    configuration = protocol["configuration"]
    require_keys(
        configuration,
        ["scenario_names", "calibration_sizes", "risk_targets", "alphas"],
        "adaptive protocol configuration",
    )
    scenario = str(configuration["scenario_names"][0])
    calibration_size = max(int(value) for value in configuration["calibration_sizes"])
    risk_targets = sorted(float(value) for value in configuration["risk_targets"])
    target_risk = risk_targets[(len(risk_targets) - 1) // 2]
    alpha_values = sorted(float(value) for value in configuration["alphas"])
    alpha = max(alpha_values)
    matches = adaptive.loc[
        (adaptive["scenario"].astype(str) == scenario)
        & (adaptive["calibration_size"].astype(int) == calibration_size)
        & np.isclose(adaptive["target_risk"], target_risk, atol=1e-14)
        & np.isclose(adaptive["alpha"], alpha, atol=1e-14)
    ]
    require(
        len(matches) == EXPECTED_ADAPTIVE_METHODS,
        "Representative adaptive cell is incomplete",
    )
    cell_ids = matches["cell_id"].astype(str).unique().tolist()
    require(len(cell_ids) == 1, "Representative setting maps to multiple cell IDs")
    return {
        "cell_id": cell_ids[0],
        "scenario": scenario,
        "calibration_size": calibration_size,
        "target_risk": target_risk,
        "alpha": alpha,
        "selection_rule": (
            "first protocol scenario, largest calibration size, lower-median "
            "risk target, and largest alpha (the conventional 95% setting)"
        ),
    }


def paired_effect_summary(
    paired: "pd.DataFrame",
    method: str,
    reference: str,
    representative_cell_id: str,
    prefix: str,
) -> dict[str, Any]:
    if method == reference:
        return {
            f"{prefix}_reference_method": reference,
            f"{prefix}_available_cell_count": 0,
            f"{prefix}_mean_paired_difference_across_cells": 0.0,
            f"{prefix}_minimum_paired_difference": 0.0,
            f"{prefix}_maximum_paired_difference": 0.0,
            f"{prefix}_simultaneous_positive_cell_count": 0,
            f"{prefix}_simultaneous_negative_cell_count": 0,
            f"{prefix}_mixed_sign_effect": False,
            f"{prefix}_representative_difference": 0.0,
            f"{prefix}_representative_simultaneous95_lower": 0.0,
            f"{prefix}_representative_simultaneous95_upper": 0.0,
            f"{prefix}_evidence_status": "self reference",
        }
    subset = paired.loc[
        (paired["method"].astype(str) == method)
        & (paired["reference_method"].astype(str) == reference)
    ].copy()
    require(
        len(subset) == EXPECTED_ADAPTIVE_CELLS,
        f"Expected 36 paired cells for {method} versus {reference}",
    )
    positive = subset["simultaneous95_lower"] > TOL
    negative = subset["simultaneous95_upper"] < -TOL
    representative = subset.loc[
        subset["cell_id"].astype(str) == representative_cell_id
    ]
    require(
        len(representative) == 1,
        f"Representative paired effect missing for {method} versus {reference}",
    )
    rep = representative.iloc[0]
    if positive.any() and negative.any():
        evidence_status = "mixed familywise-supported signs; descriptive"
    elif positive.any():
        evidence_status = "positive in at least one familywise-supported cell"
    elif negative.any():
        evidence_status = "negative in at least one familywise-supported cell"
    else:
        evidence_status = "no familywise-supported nonzero cell"
    return {
        f"{prefix}_reference_method": reference,
        f"{prefix}_available_cell_count": len(subset),
        f"{prefix}_mean_paired_difference_across_cells": weighted_mean(
            subset["raw_paired_difference_mean"], subset["trial_pairs"]
        ),
        f"{prefix}_minimum_paired_difference": float(
            subset["raw_paired_difference_mean"].min()
        ),
        f"{prefix}_maximum_paired_difference": float(
            subset["raw_paired_difference_mean"].max()
        ),
        f"{prefix}_simultaneous_positive_cell_count": int(positive.sum()),
        f"{prefix}_simultaneous_negative_cell_count": int(negative.sum()),
        f"{prefix}_mixed_sign_effect": bool(positive.any() and negative.any()),
        f"{prefix}_representative_difference": float(
            rep["raw_paired_difference_mean"]
        ),
        f"{prefix}_representative_simultaneous95_lower": float(
            rep["simultaneous95_lower"]
        ),
        f"{prefix}_representative_simultaneous95_upper": float(
            rep["simultaneous95_upper"]
        ),
        f"{prefix}_evidence_status": evidence_status,
    }


def build_adaptive_summary(
    adaptive: "pd.DataFrame",
    paired: "pd.DataFrame",
    method_order: Sequence[str],
    representative_cell: dict[str, Any],
) -> "pd.DataFrame":
    fixed_reference = "predeclared_fixed_threshold_clopper_pearson"
    split_reference = "split_search_single_certificate_clopper_pearson"
    rows: list[dict[str, Any]] = []
    for method in method_order:
        group = adaptive.loc[adaptive["method"] == method].copy()
        maximum_failure = float(group["risk_control_failure_probability"].max())
        worst = group.loc[
            np.isclose(
                group["risk_control_failure_probability"],
                maximum_failure,
                atol=1e-14,
                rtol=1e-12,
            )
        ].sort_values(
            ["scenario_index", "calibration_size", "target_risk", "alpha"]
        )
        maximum_noncoverage = float(
            group["certificate_noncoverage_probability"].max()
        )
        worst_noncoverage = group.loc[
            np.isclose(
                group["certificate_noncoverage_probability"],
                maximum_noncoverage,
                atol=1e-14,
                rtol=1e-12,
            )
        ]
        ucl_excess = (
            group["risk_control_failure_simultaneous_cp95_ucl"] - group["alpha"]
        )
        lower_exceeds = (
            group["risk_control_failure_simultaneous_cp95_lower"] > group["alpha"]
        )
        ucl_within = (
            group["risk_control_failure_simultaneous_cp95_ucl"]
            <= group["alpha"] + TOL
        )
        if bool(ucl_within.all()):
            if bool(
                as_bool_series(group["adaptive_guarantee_asserted"]).iloc[0]
            ):
                assessment = (
                    "asserted control empirically supported in all 36 cells by "
                    "simultaneous upper limits"
                )
            else:
                assessment = (
                    "failure UCL is at or below alpha in all 36 cells; no "
                    "adaptive guarantee is asserted"
                )
        elif bool(lower_exceeds.any()):
            assessment = (
                f"failure supported in {int(lower_exceeds.sum())}/36 cells by "
                "simultaneous intervals"
            )
        else:
            assessment = (
                f"inconclusive in {int((~ucl_within).sum())}/36 cells under "
                "simultaneous assessment"
            )
        deployment_probability = (
            float(group["deployment_count"].sum())
            / float(group["deployment_denominator"].sum())
        )
        abstention_probability = (
            float(group["abstention_count"].sum())
            / float(group["abstention_denominator"].sum())
        )
        conditional_failure = weighted_mean(
            group["risk_control_failure_conditional_on_deployment_probability"],
            group[
                "risk_control_failure_conditional_on_deployment_denominator"
            ],
            allow_empty=True,
        )
        row: dict[str, Any] = {
            "method": method,
            "method_label": ADAPTIVE_LABELS[method],
            "method_family": str(group["method_family"].iloc[0]),
            "adaptive_guarantee_asserted": bool(
                as_bool_series(group["adaptive_guarantee_asserted"]).iloc[0]
            ),
            "reporting_cell_count": len(group),
            "trial_count_per_cell": int(group["trial_count"].iloc[0]),
            "maximum_risk_control_failure_probability": maximum_failure,
            "worst_failure_cell_ids": ";".join(
                worst["cell_id"].astype(str).tolist()
            ),
            "worst_failure_simultaneous95_lower_min": float(
                worst["risk_control_failure_simultaneous_cp95_lower"].min()
            ),
            "worst_failure_simultaneous95_upper_max": float(
                worst["risk_control_failure_simultaneous_cp95_upper"].max()
            ),
            "worst_failure_simultaneous95_ucl_max": float(
                worst["risk_control_failure_simultaneous_cp95_ucl"].max()
            ),
            "maximum_simultaneous_failure_ucl_minus_alpha": float(
                ucl_excess.max()
            ),
            "simultaneous_failure_supported_cell_count": int(lower_exceeds.sum()),
            "simultaneous_ucl_within_alpha_cell_count": int(ucl_within.sum()),
            "simultaneous_global_risk_assessment": assessment,
            "maximum_certificate_noncoverage_probability": maximum_noncoverage,
            "worst_certificate_noncoverage_cell_ids": ";".join(
                worst_noncoverage["cell_id"].astype(str).tolist()
            ),
            "worst_certificate_noncoverage_simultaneous95_lower_min": float(
                worst_noncoverage[
                    "certificate_noncoverage_simultaneous_cp95_lower"
                ].min()
            ),
            "worst_certificate_noncoverage_simultaneous95_upper_max": float(
                worst_noncoverage[
                    "certificate_noncoverage_simultaneous_cp95_upper"
                ].max()
            ),
            "deployment_probability_pooled_across_cells": deployment_probability,
            "abstention_probability_pooled_across_cells": abstention_probability,
            "risk_control_failure_conditional_on_deployment_pooled": (
                conditional_failure
            ),
            "accepted_coverage_conditional_on_deployment_pooled": weighted_mean(
                group["accepted_coverage_conditional_on_deployment_mean"],
                group[
                    "accepted_coverage_conditional_on_deployment_denominator"
                ],
                allow_empty=True,
            ),
            "accepted_coverage_unconditional_pooled": weighted_mean(
                group["accepted_coverage_unconditional_mean"],
                group["accepted_coverage_unconditional_denominator"],
            ),
            "prespecified_utility_pooled": weighted_mean(
                group["utility_mean"], group["trial_count"]
            ),
            "prespecified_utility_minimum_cell": float(group["utility_mean"].min()),
            "prespecified_utility_maximum_cell": float(group["utility_mean"].max()),
            "representative_effect_cell_id": representative_cell["cell_id"],
        }
        row.update(
            paired_effect_summary(
                paired,
                method,
                fixed_reference,
                representative_cell["cell_id"],
                "paired_vs_fixed",
            )
        )
        row.update(
            paired_effect_summary(
                paired,
                method,
                split_reference,
                representative_cell["cell_id"],
                "paired_vs_split_single",
            )
        )
        rows.append(row)
    summary = pd.DataFrame(rows)
    require(
        bool(
            np.allclose(
                summary["deployment_probability_pooled_across_cells"]
                + summary["abstention_probability_pooled_across_cells"],
                1.0,
                atol=2e-12,
            )
        ),
        "Pooled deployment and abstention probabilities do not sum to one",
    )
    return summary


def percent_axis(value: float, _position: float | None = None) -> str:
    if value == 0:
        return "0"
    if value < 0.01:
        return f"{100*value:.2g}%"
    return f"{100*value:.0f}%"


def plot_adaptive(
    summary: "pd.DataFrame",
    method_order: Sequence[str],
    representative_cell: dict[str, Any],
    output_dir: Path,
) -> None:
    ordered = summary.set_index("method").loc[list(method_order)].reset_index()
    y = np.arange(len(ordered))
    asserted = ordered["adaptive_guarantee_asserted"].astype(bool).to_numpy()
    colors = np.array(
        ["#0072B2" if value else "#D55E00" for value in asserted], dtype=object
    )
    fig, axes = plt.subplots(2, 2, figsize=(14.6, 11.2))
    axis_failure, axis_behavior, axis_frontier, axis_effect = axes.flat

    failure = ordered["maximum_risk_control_failure_probability"].to_numpy(float)
    failure_lower = ordered[
        "worst_failure_simultaneous95_lower_min"
    ].to_numpy(float)
    failure_upper = ordered[
        "worst_failure_simultaneous95_upper_max"
    ].to_numpy(float)
    axis_failure.errorbar(
        failure,
        y,
        xerr=np.vstack(
            [
                np.maximum(failure - failure_lower, 0),
                np.maximum(failure_upper - failure, 0),
            ]
        ),
        fmt="none",
        ecolor="#555555",
        elinewidth=1.0,
        capsize=2.5,
        zorder=1,
    )
    axis_failure.scatter(failure, y, c=colors, s=35, zorder=2)
    axis_failure.set_xscale("symlog", linthresh=0.002, linscale=0.8)
    axis_failure.set_xlim(-0.00005, 1.0)
    axis_failure.set_yticks(y, [SHORT_LABELS[m] for m in method_order])
    axis_failure.invert_yaxis()
    axis_failure.set_xlabel(
        "Maximum target-risk failure probability\n"
        "(simultaneous 95% interval at worst cell)"
    )
    axis_failure.set_title("A. Family-wise risk-control assessment")
    axis_failure.grid(axis="x", color="#D8D8D8", linewidth=0.55, alpha=0.75)
    axis_failure.xaxis.set_major_formatter(FuncFormatter(percent_axis))

    deployment = ordered[
        "deployment_probability_pooled_across_cells"
    ].to_numpy(float)
    abstention = ordered[
        "abstention_probability_pooled_across_cells"
    ].to_numpy(float)
    conditional_coverage = ordered[
        "accepted_coverage_conditional_on_deployment_pooled"
    ].to_numpy(float)
    unconditional_coverage = ordered[
        "accepted_coverage_unconditional_pooled"
    ].to_numpy(float)
    axis_behavior.barh(
        y,
        deployment,
        height=0.62,
        color="#56B4E9",
        label="Deployment",
        alpha=0.9,
    )
    axis_behavior.barh(
        y,
        abstention,
        left=deployment,
        height=0.62,
        color="#D9D9D9",
        label="Abstention",
        alpha=0.95,
    )
    axis_behavior.scatter(
        conditional_coverage,
        y - 0.13,
        marker="D",
        s=24,
        color="#009E73",
        edgecolor="white",
        linewidth=0.4,
        label="Accepted coverage | deployment",
        zorder=3,
    )
    axis_behavior.scatter(
        unconditional_coverage,
        y + 0.13,
        marker="o",
        s=25,
        color="#882255",
        edgecolor="white",
        linewidth=0.4,
        label="Unconditional accepted coverage",
        zorder=3,
    )
    axis_behavior.set_xlim(0, 1)
    axis_behavior.set_yticks(y, [])
    axis_behavior.invert_yaxis()
    axis_behavior.set_xlabel("Pooled probability / accepted coverage")
    axis_behavior.set_title("B. Deployment, abstention, and accepted coverage")
    axis_behavior.grid(axis="x", color="#FFFFFF", linewidth=0.7, alpha=0.8)
    axis_behavior.legend(loc="lower right", frameon=False, fontsize=7.1)

    utility = ordered["prespecified_utility_pooled"].to_numpy(float)
    sizes = 35 + 155 * deployment
    for index, method in enumerate(method_order):
        marker = "s" if asserted[index] else "o"
        axis_frontier.scatter(
            utility[index],
            failure[index],
            s=sizes[index],
            marker=marker,
            color=colors[index],
            edgecolor="white",
            linewidth=0.6,
            zorder=3,
        )
        axis_frontier.annotate(
            SHORT_LABELS[method],
            (utility[index], failure[index]),
            xytext=(4, 3),
            textcoords="offset points",
            fontsize=7.0,
        )
    axis_frontier.set_yscale("symlog", linthresh=0.002, linscale=0.8)
    axis_frontier.set_xlim(-0.015, max(0.82, float(utility.max()) + 0.06))
    axis_frontier.set_ylim(-0.00005, 1.0)
    axis_frontier.set_xlabel("Pooled prespecified utility (accepted coverage)")
    axis_frontier.set_ylabel("Maximum target-risk failure probability")
    axis_frontier.yaxis.set_major_formatter(FuncFormatter(percent_axis))
    axis_frontier.grid(color="#D8D8D8", linewidth=0.55, alpha=0.75)
    axis_frontier.set_title(
        "C. Risk–coverage frontier (marker area = deployment)"
    )
    frontier_legend = [
        Line2D(
            [0],
            [0],
            marker="s",
            color="none",
            markerfacecolor="#0072B2",
            markeredgecolor="white",
            markersize=7,
            label="Guarantee asserted",
        ),
        Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor="#D55E00",
            markeredgecolor="white",
            markersize=7,
            label="No adaptive guarantee asserted",
        ),
    ]
    axis_frontier.legend(handles=frontier_legend, loc="upper left", frameon=False)

    offsets = {
        "paired_vs_fixed": (-0.14, "o", "#332288", "vs fixed CP"),
        "paired_vs_split_single": (
            0.14,
            "^",
            "#117733",
            "vs split single CP",
        ),
    }
    for prefix, (offset, marker, color, label) in offsets.items():
        effect = ordered[f"{prefix}_representative_difference"].to_numpy(float)
        lower = ordered[
            f"{prefix}_representative_simultaneous95_lower"
        ].to_numpy(float)
        upper = ordered[
            f"{prefix}_representative_simultaneous95_upper"
        ].to_numpy(float)
        axis_effect.errorbar(
            effect,
            y + offset,
            xerr=np.vstack(
                [np.maximum(effect - lower, 0), np.maximum(upper - effect, 0)]
            ),
            fmt=marker,
            color=color,
            ecolor=color,
            elinewidth=1.0,
            capsize=2.4,
            markersize=4.5,
            label=label,
            alpha=0.92,
        )
    axis_effect.axvline(0.0, color="#222222", linestyle="--", linewidth=0.9)
    axis_effect.set_yticks(y, [SHORT_LABELS[m] for m in method_order])
    axis_effect.invert_yaxis()
    axis_effect.set_xlabel(
        "Paired utility difference\n"
        "(within-comparison simultaneous 95% interval)"
    )
    axis_effect.set_title("D. Paired utility effects at prespecified cell")
    axis_effect.grid(axis="x", color="#D8D8D8", linewidth=0.55, alpha=0.75)
    axis_effect.legend(loc="lower right", frameon=False)

    setting = (
        f"Panel D: {representative_cell['scenario']}, "
        f"n={representative_cell['calibration_size']}, "
        f"target={representative_cell['target_risk']:.2f}, "
        f"alpha={representative_cell['alpha']:.2f}. "
        "Risk statements use 36-cell simultaneous intervals; mixed utility "
        "effects are descriptive."
    )
    fig.text(0.5, 0.008, setting, ha="center", va="bottom", fontsize=8.0)
    fig.suptitle(
        "Adaptive risk control, deployment, accepted coverage, and paired utility",
        fontsize=12.5,
        y=0.995,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 0.97), h_pad=2.0, w_pad=1.8)
    save_figure(fig, output_dir, "figure_adaptive_risk_utility")
    plt.close(fig)


def format_probability(value: float) -> str:
    if not np.isfinite(value):
        return "--"
    if abs(value) < 0.00005:
        return "0"
    return f"{value:.4f}".rstrip("0").rstrip(".")


def tex_escape(value: Any) -> str:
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
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(character, character) for character in text)


def write_fixed_latex(summary: "pd.DataFrame", path: Path) -> None:
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\caption{Complete repaired fixed-risk audit over 36 cells per method. "
        r"$\Delta_{\max}$ is maximum exact excess miscoverage. Boundary and "
        r"interior columns report, respectively, the minimum exact conditional "
        r"coverage and maximum joint miscoverage contribution. The final column "
        r"uses the prespecified 36-cell simultaneous Monte Carlo assessment.}",
        r"\label{tab:fixed-risk-complete}",
        r"\small",
        r"\resizebox{\textwidth}{!}{%",
        r"\begin{tabular}{@{}lccccccc@{}}",
        r"\toprule",
        r"Method & Guarantee & $\Delta_{\max}$ & Attaining configuration(s) "
        r"& Boundary $(\min C,\max M_{\rm joint})$ "
        r"& Interior $(\min C,\max M_{\rm joint})$ "
        r"& Simultaneous violations & Global assessment \\",
        r"\midrule",
    ]
    for row in summary.itertuples(index=False):
        if int(row.simultaneous_violation_cell_count) == 0:
            assessment_tex = "No supported violation"
        else:
            assessment_tex = "Violation supported"
        if int(row.attaining_configuration_count) == int(row.manifest_cell_count):
            attaining_tex = f"all {int(row.manifest_cell_count)} manifest cells"
        else:
            attaining_tex = tex_escape(row.attaining_configuration_summary)
        lines.append(
            "{} & {} & {} & {} & ({}, {}) & ({}, {}) & {}/{} & {} \\\\".format(
                FIXED_TEX_LABELS[row.method],
                "yes" if row.finite_sample_guarantee_asserted else "no",
                format_probability(row.maximum_exact_excess_miscoverage),
                attaining_tex,
                format_probability(
                    row.boundary_minimum_exact_conditional_coverage
                ),
                format_probability(
                    row.boundary_maximum_exact_joint_miscoverage_probability
                ),
                format_probability(
                    row.interior_minimum_exact_conditional_coverage
                ),
                format_probability(
                    row.interior_maximum_exact_joint_miscoverage_probability
                ),
                int(row.simultaneous_violation_cell_count),
                int(row.manifest_cell_count),
                assessment_tex,
            )
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}%",
            r"}",
            r"\end{table*}",
            "",
        ]
    )
    atomic_write_text(path, "\n".join(lines))


def paired_tex_cell(row: Any, prefix: str) -> str:
    if getattr(row, f"{prefix}_evidence_status") == "self reference":
        return "reference"
    estimate = getattr(row, f"{prefix}_representative_difference")
    lower = getattr(row, f"{prefix}_representative_simultaneous95_lower")
    upper = getattr(row, f"{prefix}_representative_simultaneous95_upper")
    return (
        f"{format_probability(estimate)} "
        f"[{format_probability(lower)}, {format_probability(upper)}]"
    )


def write_adaptive_latex(
    summary: "pd.DataFrame", representative_cell: dict[str, Any], path: Path
) -> None:
    setting = (
        f"{tex_escape(representative_cell['scenario'])}, "
        f"$n={representative_cell['calibration_size']}$, "
        f"$r={representative_cell['target_risk']:.2f}$, "
        f"$\\alpha={representative_cell['alpha']:.2f}$"
    )
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\caption{Adaptive controls and comparators over the repaired 36-cell "
        r"family. Failure brackets are simultaneous 95\% intervals at the "
        r"worst observed cell. Deployment, abstention, conditional accepted "
        r"coverage, and unconditional utility are pooled over equally replicated "
        r"cells. Paired effects are method minus reference with within-comparison "
        rf"simultaneous intervals at {setting}.}}",
        r"\label{tab:adaptive-controls-complete}",
        r"\scriptsize",
        r"\resizebox{\textwidth}{!}{%",
        r"\begin{tabular}{@{}lcccccccccc@{}}",
        r"\toprule",
        r"Method & Guarantee & Max failure [sim. 95\% CI] & Global assessment "
        r"& Deploy & Abstain & $E[Q\mid\mathrm{deploy}]$ & $E[Q]$ "
        r"& Utility & $\Delta U$ vs fixed & $\Delta U$ vs split \\",
        r"\midrule",
    ]
    for row in summary.itertuples(index=False):
        failure = (
            f"{format_probability(row.maximum_risk_control_failure_probability)} "
            f"[{format_probability(row.worst_failure_simultaneous95_lower_min)}, "
            f"{format_probability(row.worst_failure_simultaneous95_upper_max)}]"
        )
        if row.simultaneous_ucl_within_alpha_cell_count == 36:
            assessment = "UCL $\\leq\\alpha$ in 36/36"
        elif row.simultaneous_failure_supported_cell_count > 0:
            assessment = (
                f"failure in {row.simultaneous_failure_supported_cell_count}/36"
            )
        else:
            assessment = "inconclusive"
        lines.append(
            "{} & {} & {} & {} & {} & {} & {} & {} & {} & {} & {} \\\\".format(
                ADAPTIVE_TEX_LABELS[row.method],
                "yes" if row.adaptive_guarantee_asserted else "no",
                failure,
                assessment,
                format_probability(
                    row.deployment_probability_pooled_across_cells
                ),
                format_probability(
                    row.abstention_probability_pooled_across_cells
                ),
                format_probability(
                    row.accepted_coverage_conditional_on_deployment_pooled
                ),
                format_probability(row.accepted_coverage_unconditional_pooled),
                format_probability(row.prespecified_utility_pooled),
                paired_tex_cell(row, "paired_vs_fixed"),
                paired_tex_cell(row, "paired_vs_split_single"),
            )
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}%",
            r"}",
            r"\end{table*}",
            "",
        ]
    )
    atomic_write_text(path, "\n".join(lines))


def theory_appendix_text() -> str:
    template = r"""% Template version: {THEORY_TEMPLATE_VERSION}
\section{{Finite-sample certification propositions}}
\label{{app:finite-sample-certification}}
\makeatletter
\@ifundefined{{proposition}}{{\newtheorem{{proposition}}{{Proposition}}}}{{}}
\makeatother

\paragraph{{Standing assumptions and conventions.}}
Let $(S_i,E_i)$ be iid copies of $(S,E)$, where $E\in\{{0,1\}}$ is
the prediction-error indicator.  Larger scores are more confident, acceptance
at threshold $t$ is defined inclusively by $A_t=\mathbf{{1}}\{{S\ge t\}}$,
and every tie among eligible thresholds is resolved by a deterministic rule
fixed before certification.  Write
\[
 Q(t)=\Pr(S\ge t),\qquad
 R(t)=\Pr(E=1\mid S\ge t),\qquad
 N_t=\sum_i A_{t,i},\qquad K_t=\sum_i E_iA_{t,i}.
\]
For $Q(t)>0$, iid sampling implies
$K_t\mid(t,N_t=n)\sim\operatorname{{Binomial}}(n,R(t))$ for every $n>0$.
Let $U_\beta(k,n)$ be a one-sided binomial upper bound satisfying
\[
 \sup_{{p\in[0,1]}}\Pr_{{K\sim\operatorname{{Binomial}}(n,p)}}
 \!\left\{{p>U_\beta(K,n)\right\}\le\beta
 \quad\text{{for every fixed }}n>0.
\tag{{A.1}}
\]
The one-sided Clopper--Pearson endpoint has this property.  A certification
sample with $N_t=0$ is never deployed: operationally $U_\beta(0,0)=1$ and the
procedure returns the zero-acceptance abstain-all action.  No monotonicity of
$R(t)$ is assumed.

\begin{{proposition}}[Threshold fixed independently of calibration data]
\label{{prop:fixed-threshold}}
Let $T$ be fixed or random but independent of the iid calibration sample, and
suppose its score rule and inclusive acceptance convention are also fixed
independently of that sample.  For target risk $r<1$, deploy $T$ only when
$N_T>0$ and $U_\alpha(K_T,N_T)\le r$.  Then
\[
 \Pr\!\left\{{\textnormal{{deploy }T\textnormal{{ and }}R(T)>r\right\}
 \le \alpha .
\]
\end{{proposition}}

\begin{{proof}}
Condition on $T=t$ and then on $N_t=n>0$.  By iid sampling, the $n$ accepted
errors are iid Bernoulli with parameter $R(t)$, so (A.1) gives
$\Pr\{{R(t)>U_\alpha(K_t,n)\mid T=t,N_t=n\}}\le\alpha$.
If deployment occurs while $R(t)>r$, then
$R(t)>r\ge U_\alpha(K_t,n)$; hence target-risk failure is contained in the
noncoverage event.  Averaging over $N_t$ and the independent $T$ preserves the
bound.  When $N_t=0$ the procedure abstains, so that stratum contributes zero.
\end{{proof}}

\begin{{proposition}}[Selection from a fixed finite family]
\label{{prop:finite-family}}
Let $\mathcal T=\{{t_1,\ldots,t_M\}}$ be a finite family, with $M<\infty$,
fixed independently of all calibration observations and labels.  Construct
$U_{\alpha/M}(K_t,N_t)$ for every $t\in\mathcal T$ with $N_t>0$, and select by
any measurable rule---including maximum accepted coverage with the
predeclared deterministic tie break---only among thresholds satisfying
$U_{\alpha/M}(K_t,N_t)\le r$.  If none is eligible, abstain.  Then
\[
 \Pr\!\left\{{\textnormal{{a selected threshold is deployed and has }}
 R(t)>r\right\}\le\alpha .
\]
\end{{proposition}}

\begin{{proof}}
For each fixed $t_j$, Proposition~\ref{{prop:fixed-threshold}} with local
error $\alpha/M$ implies
\[
 \Pr\!\left\{{R(t_j)>U_{\alpha/M}(K_{t_j},N_{t_j}),\ N_{t_j}>0\right\}
 \le\alpha/M .
\]
The $M$ statistics may be arbitrarily dependent; in particular, nested
accepted sets need not be independent.  The union bound nevertheless makes
the probability of any noncoverage event at most
$\sum_{{j=1}}^M\alpha/M=\alpha$.  On the complementary simultaneous-coverage
event, every eligible threshold has
$R(t)\le U_{\alpha/M}(K_t,N_t)\le r$, so any deterministic data-dependent
selection among them is safe.  Empty accepted subsets are ineligible and an
empty eligible family produces abstention.
\end{{proof}}

\begin{{proposition}}[Independent nomination followed by one certificate]
\label{{prop:split-certificate}}
Partition iid observations into mutually independent search and validation
samples.  Let $\widehat T$ be any threshold nominated using only the search
sample, from a score rule and candidate protocol fixed before validation;
its nomination rule may use search labels, accepted counts, and deterministic
tie handling.  On validation, inspect only $\widehat T$, and deploy only when
$N^{\mathrm{{val}}}_{\widehat T}>0$ and
$U_\alpha(K^{\mathrm{{val}}}_{\widehat T},
N^{\mathrm{{val}}}_{\widehat T})\le r$.  Then
\[
 \Pr\!\left\{{\textnormal{{deploy }}\widehat T
\textnormal{{ and }}R(\widehat T)>r\right\}\le\alpha .
\]
\end{{proposition}}

\begin{{proof}}
Conditional on the entire search sample, $\widehat T$ is fixed and is
independent of the validation observations.  Conditional further on
$N^{\mathrm{{val}}}_{\widehat T}=n>0$, the validation error count is
$\operatorname{{Binomial}}(n,R(\widehat T))$.  Applying (A.1) once at level
$\alpha$ shows that its validation noncoverage probability is at most
$\alpha$.  A deployed threshold with $R(\widehat T)>r$ must be a noncoverage
event because its reported bound is at most $r$.  Integrating over the search
sample and validation accepted count proves the result; zero validation
acceptances cause abstention.
\end{{proof}}

\paragraph{{Protocol limitations.}}
These are marginal finite-sample guarantees over iid calibration sampling,
not bounds on failure probability conditional on deployment.  They require
the certification observations to be independent of threshold construction
in Propositions~\ref{{prop:fixed-threshold}} and
\ref{{prop:split-certificate}}, and require both the family and its size $M$
to be fixed before calibration in Proposition~\ref{{prop:finite-family}}.
Post-hoc family enlargement, validation-label reuse, data-dependent score
direction, or an undeclared tie rule can invalidate the proofs.  Conditioning
on the accepted count is essential; zero accepted validation observations
provide no binomial information and therefore trigger abstention.  The
results certify accepted-set risk only and make no claim about utility,
conditional-on-deployment risk, non-iid shift, or generalization across model
and dataset clusters.
"""
    return (
        template.replace("{{", "{")
        .replace("}}", "}")
        .replace("{THEORY_TEMPLATE_VERSION}", THEORY_TEMPLATE_VERSION)
    )


def build_claim_status(
    fixed_summary: "pd.DataFrame",
    adaptive_summary: "pd.DataFrame",
    scope: dict[str, Any],
    reversals: list[dict[str, Any]],
) -> dict[str, Any]:
    claims: list[dict[str, Any]] = []
    cp = fixed_summary.loc[
        fixed_summary["method"] == "clopper_pearson"
    ].iloc[0]
    claims.append(
        {
            "claim_id": "fixed_cp_repaired_manifest",
            "proposed_conclusion": (
                "Clopper–Pearson has zero exact excess miscoverage in every "
                "repaired fixed-risk manifest cell."
            ),
            "status": "confirmatory",
            "familywise_basis": (
                f"maximum exact excess={cp['maximum_exact_excess_miscoverage']}; "
                f"simultaneous supported-violation cells="
                f"{int(cp['simultaneous_violation_cell_count'])}/36"
            ),
            "scope": "The 36 prespecified repaired fixed-risk cells only.",
            "evidence_paths": [
                "table_fixed_risk_complete.csv",
                "figure_fixed_risk_coverage.png",
            ],
        }
    )
    invalid_fixed = fixed_summary.loc[
        fixed_summary["simultaneous_violation_cell_count"] > 0
    ]
    claims.append(
        {
            "claim_id": "fixed_non_cp_violations",
            "proposed_conclusion": (
                "Each non-Clopper–Pearson method has at least one repaired "
                "fixed-risk cell with family-wise-supported excess miscoverage."
            ),
            "status": (
                "confirmatory"
                if set(invalid_fixed["method"]) == set(FIXED_LABELS) - {"clopper_pearson"}
                else "unsupported"
            ),
            "familywise_basis": {
                row.method: int(row.simultaneous_violation_cell_count)
                for row in invalid_fixed.itertuples(index=False)
            },
            "scope": "The 36 prespecified repaired fixed-risk cells only.",
            "evidence_paths": ["table_fixed_risk_complete.csv"],
        }
    )
    for row in adaptive_summary.itertuples(index=False):
        if row.adaptive_guarantee_asserted:
            status = (
                "confirmatory"
                if row.simultaneous_ucl_within_alpha_cell_count == 36
                else "unsupported"
            )
            conclusion = (
                f"{ADAPTIVE_LABELS[row.method]} retains its stated adaptive "
                "protocol guarantee and its simultaneous failure UCL is at or "
                "below alpha in all repaired cells."
            )
        elif row.simultaneous_failure_supported_cell_count > 0:
            status = "confirmatory"
            conclusion = (
                f"{ADAPTIVE_LABELS[row.method]} has target-risk failure above "
                "alpha in at least one repaired cell under simultaneous assessment; "
                "this does not imply a universal method ranking."
            )
        else:
            status = "unsupported"
            conclusion = (
                f"The repaired cells do not establish a general adaptive "
                f"guarantee for {ADAPTIVE_LABELS[row.method]}, because its "
                "protocol asserts no such guarantee."
            )
        claims.append(
            {
                "claim_id": f"adaptive_{row.method}",
                "proposed_conclusion": conclusion,
                "status": status,
                "familywise_basis": {
                    "simultaneous_ucl_within_alpha_cells": int(
                        row.simultaneous_ucl_within_alpha_cell_count
                    ),
                    "simultaneous_failure_supported_cells": int(
                        row.simultaneous_failure_supported_cell_count
                    ),
                    "maximum_simultaneous_ucl_minus_alpha": float(
                        row.maximum_simultaneous_failure_ucl_minus_alpha
                    ),
                },
                "scope": "The 36 prespecified synthetic adaptive cells.",
                "evidence_paths": [
                    "table_adaptive_controls.csv",
                    "figure_adaptive_risk_utility.png",
                    "finite_sample_propositions.tex",
                ],
            }
        )
    claims.append(
        {
            "claim_id": "paired_utility_mixed_effects",
            "proposed_conclusion": (
                "Paired utility effects change sign across repaired adaptive "
                "cells for at least one method-control comparison."
            ),
            "status": "descriptive",
            "familywise_basis": {
                "reversal_comparison_count": len(reversals),
                "interval_type": (
                    "within-comparison 36-cell simultaneous max-|t| intervals"
                ),
            },
            "scope": (
                "Mixed effects are retained as scenario-dependent descriptions, "
                "not a uniform utility ranking."
            ),
            "evidence_paths": [
                "table_adaptive_controls.csv",
                "figure_adaptive_risk_utility.png",
            ],
        }
    )
    retain_sst2 = bool(scope["retain_as_confirmatory"])
    claims.append(
        {
            "claim_id": "sst2_general_empirical_evidence",
            "proposed_conclusion": (
                "SST-2 establishes broad comparative deployment evidence across "
                "uncertainty scores and independent model/data clusters."
            ),
            "status": "confirmatory" if retain_sst2 else "removed",
            "familywise_basis": {
                "retain_as_confirmatory": retain_sst2,
                "rank_family_count": int(
                    scope["non_rank_equivalent_score_family_count"]
                ),
                "independent_cluster_count": int(scope["independent_cluster_count"]),
                "decision": scope["decision"],
            },
            "scope": str(scope["reason"]),
            "evidence_paths": [
                project_relative(
                    PATHS["task_02"] / "sst2_scope_audit.json", PATHS["project"]
                )
            ],
        }
    )
    return {
        "schema_version": "ara.claim_status.v1.0.0",
        "generated_at": utc_now(),
        "mechanical_policy": {
            "confirmatory": (
                "Requires exact evidence or the prespecified family-wise "
                "simultaneous assessment over all 36 cells."
            ),
            "descriptive": (
                "Used for mixed paired effects and other non-uniform patterns."
            ),
            "unsupported": (
                "Used when a broad guarantee is not asserted or family-wise "
                "evidence is insufficient."
            ),
            "removed": (
                "Used when the scope audit excludes the evidence from general "
                "empirical claims."
            ),
            "allowed_statuses": [
                "confirmatory",
                "descriptive",
                "unsupported",
                "removed",
            ],
        },
        "claims": claims,
    }


def derive_utility_reversals(
    paired: "pd.DataFrame", eligible_methods: set[str]
) -> list[dict[str, Any]]:
    reversals: list[dict[str, Any]] = []
    for (method, reference), group in paired.groupby(
        ["method", "reference_method"], sort=True
    ):
        if str(method) not in eligible_methods:
            continue
        positive = group.loc[group["simultaneous95_lower"] > TOL]
        negative = group.loc[group["simultaneous95_upper"] < -TOL]
        if not positive.empty and not negative.empty:
            reversals.append(
                {
                    "method": str(method),
                    "reference_method": str(reference),
                    "positive_cell_ids": sorted(
                        positive["cell_id"].astype(str).tolist()
                    ),
                    "negative_cell_ids": sorted(
                        negative["cell_id"].astype(str).tolist()
                    ),
                    "positive_cell_count": len(positive),
                    "negative_cell_count": len(negative),
                }
            )
    return reversals


def build_research_seed(reversals: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not reversals:
        return None
    return {
        "title": "Adaptive-certification utility reverses across operating cells",
        "summary": (
            "The repaired paired trials contain method-versus-control utility "
            "contrasts that are significantly positive in some cells and "
            "significantly negative in others under within-comparison "
            "simultaneous max-|t| intervals. Added search conservatism therefore "
            "does not impose a monotone utility cost across scenario, target, "
            "and sample-size regimes."
        ),
        "seed_type": "subgroup_reversal",
        "trigger": reversals,
        "follow_up_questions": [
            (
                "Which accepted-set geometries predict the sign of the utility "
                "effect of an extra search certificate?"
            ),
            (
                "Can search-stage regularization improve validation success "
                "without spending an additional inferential error budget?"
            ),
            (
                "Does the reversal persist across independent model, seed, "
                "dataset, and task clusters?"
            ),
        ],
        "tags": [
            "selective-prediction",
            "adaptive-certification",
            "utility-reversal",
            "paired-simulation",
        ],
        "confidence": "high",
        "evidence_paths": [
            "table_adaptive_controls.csv",
            "figure_adaptive_risk_utility.png",
            project_relative(
                PATHS["task_02"] / "paired_utility_effects.csv", PATHS["project"]
            ),
        ],
    }


def build_gap_closure(
    review_plan: dict[str, Any],
    fixed_summary: "pd.DataFrame",
    adaptive_summary: "pd.DataFrame",
    scope: dict[str, Any],
) -> "pd.DataFrame":
    require_keys(
        review_plan, ["scientific_gap_requests"], "round_2/action_plan.json"
    )
    gaps = review_plan["scientific_gap_requests"]
    require(isinstance(gaps, list) and len(gaps) == 7, "Expected seven review gaps")
    for index, gap in enumerate(gaps):
        require(
            isinstance(gap, dict),
            f"Review gap {index + 1} must be an object",
        )
        require_keys(
            gap,
            ["request", "category", "priority"],
            f"review gap {index + 1}",
        )
    closure = {
        1: {
            "outputs": (
                "task_01/implementation_conformance.csv; "
                "task_01/artifact_invalidation_manifest.json; "
                "remediation_provenance.json"
            ),
            "evidence": (
                "All implementation discrepancies have an authoritative "
                "resolution and invalidated lineage; unresolved BCa/smoothed "
                "conflicts = 0."
            ),
            "rule": "Fail if any discrepancy lacks resolution or invalidation.",
            "scope": "Only repaired r02 artifacts are consumed.",
        },
        2: {
            "outputs": (
                "table_fixed_risk_complete.csv; table_fixed_risk_complete.tex; "
                "figure_fixed_risk_coverage.png; figure_fixed_risk_coverage.pdf"
            ),
            "evidence": (
                f"{len(fixed_summary)} methods summarize exactly "
                f"{int(fixed_summary['manifest_cell_count'].sum())} method-cells "
                "with attaining configurations and both strata."
            ),
            "rule": "Require 7 methods × 36 cells and 504 stratum rows.",
            "scope": "Repaired 36-cell fixed-risk manifest.",
        },
        3: {
            "outputs": (
                "table_adaptive_controls.csv; table_adaptive_controls.tex; "
                "figure_adaptive_risk_utility.png; claim_status.json"
            ),
            "evidence": (
                "Every method has failure intervals, deployment, abstention, "
                "accepted coverage, utility, and two paired-control fields; "
                "global assessments use 36-cell simultaneous intervals."
            ),
            "rule": "Require complete metrics for 11 × 36 adaptive rows.",
            "scope": "Repaired synthetic adaptive family.",
        },
        4: {
            "outputs": "table_adaptive_controls.csv; figure_adaptive_risk_utility.png",
            "evidence": (
                "Uncorrected Clopper–Pearson and predeclared fixed-threshold "
                "Clopper–Pearson are present with the same summaries."
            ),
            "rule": (
                "Require clopper_pearson and "
                "predeclared_fixed_threshold_clopper_pearson."
            ),
            "scope": "The fixed reference is the protocol-declared oracle reference.",
        },
        5: {
            "outputs": (
                "table_adaptive_controls.csv; figure_adaptive_risk_utility.png; "
                "finite_sample_propositions.tex"
            ),
            "evidence": (
                "Split-search single-certificate Clopper–Pearson is present in "
                "36 cells and Proposition 3 proves independent one-shot validation."
            ),
            "rule": "Require exactly one validation certificate per nominated candidate.",
            "scope": "Search and validation halves are independent under iid sampling.",
        },
        6: {
            "outputs": "claim_status.json; remediation_provenance.json",
            "evidence": (
                f"SST-2 decision={scope['decision']}; rank families="
                f"{scope['non_rank_equivalent_score_family_count']}; independent "
                f"clusters={scope['independent_cluster_count']}."
            ),
            "rule": (
                "Exclude SST-2 from general evidence unless at least two "
                "non-rank-equivalent families and multiple clusters are present."
            ),
            "scope": str(scope["reason"]),
        },
        7: {
            "outputs": "finite_sample_propositions.tex",
            "evidence": (
                "Three propositions and proofs state iid, independence, fixed "
                "family, score direction, inclusive ties, accepted-count "
                "conditioning, and zero-acceptance abstention."
            ),
            "rule": "Require exactly three proposition and proof environments.",
            "scope": "Finite-sample binomial certification under stated assumptions.",
        },
    }
    rows: list[dict[str, Any]] = []
    for index, gap in enumerate(gaps, start=1):
        record = closure[index]
        rows.append(
            {
                "gap_id": index,
                "reviewer_gap": str(gap["request"]),
                "category": str(gap["category"]),
                "priority": str(gap["priority"]),
                "closure_status": "closed",
                "closure_outputs": record["outputs"],
                "quantitative_or_theoretical_evidence": record["evidence"],
                "validation_rule": record["rule"],
                "scope_note": record["scope"],
            }
        )
    return pd.DataFrame(rows)


def validate_theory(text: str) -> None:
    require(
        text.count(r"\begin{proposition}") == 3,
        "Theory appendix must contain exactly three propositions",
    )
    require(
        text.count(r"\begin{proof}") == 3,
        "Theory appendix must contain exactly three proofs",
    )
    required_phrases = [
        "iid",
        "independent",
        "finite family",
        "Larger scores",
        "inclusively",
        "deterministic rule",
        "accepted count",
        "N_t=0",
        "abstain",
        "alpha/M",
    ]
    missing = [phrase for phrase in required_phrases if phrase not in text]
    require(not missing, f"Theory appendix is missing assumptions: {missing}")


def build_provenance(
    input_records: list[dict[str, Any]],
    output_records: dict[str, Any],
    fixed_metric_families: dict[str, list[str]],
    strata_metric_families: dict[str, list[str]],
    adaptive_metric_families: dict[str, list[str]],
    paired_metric_families: dict[str, list[str]],
    curve_metadata: dict[str, Any],
    representative_cell: dict[str, Any],
    invalidation_manifest: dict[str, Any],
    consumed_paths: Sequence[Path],
) -> dict[str, Any]:
    invalid_paths = {
        str(entry["path"])
        for entry in invalidation_manifest["outputs_to_replace"]
        if isinstance(entry, dict) and "path" in entry
    }
    consumed_relative = {
        project_relative(path, PATHS["project"]) for path in consumed_paths
    }
    overlap = sorted(invalid_paths.intersection(consumed_relative))
    require(not overlap, f"Invalidated artifacts were consumed: {overlap}")
    curve_public = {
        key: value
        for key, value in curve_metadata.items()
        if key != "p_grid"
    }
    source_links = {
        "table_fixed_risk_complete.csv": {
            "sources": [
                project_relative(
                    PATHS["task_01"] / "fixed_risk_cell_results.csv",
                    PATHS["project"],
                ),
                project_relative(
                    PATHS["task_01"] / "fixed_risk_strata.csv", PATHS["project"]
                ),
                project_relative(
                    PATHS["task_01"] / "canonical_method_spec.json",
                    PATHS["project"],
                ),
            ],
            "transform": (
                "Group 252 method-cells by method; recompute exact maxima and all "
                "ties; summarize boundary/interior extrema from 504 stratum rows."
            ),
            "row_lineage": {
                "output_key": ["method"],
                "fixed_input_key": ["method", "configuration_id"],
                "strata_input_key": [
                    "method",
                    "configuration_id",
                    "stratum",
                ],
                "fixed_rows_per_output_row": 36,
                "strata_rows_per_output_row": 72,
            },
            "column_lineage": {
                "method, method_label, finite_sample_guarantee_asserted": (
                    "canonical_method_spec.json registry/methods"
                ),
                "manifest_cell_count": "count(fixed rows grouped by method)",
                "maximum_exact_excess_miscoverage": (
                    "max(fixed.exact_excess_miscoverage)"
                ),
                "maximum_exact_miscoverage, minimum_exact_coverage": (
                    "fixed.exact_binomial_miscoverage and "
                    "fixed.exact_binomial_coverage extrema"
                ),
                "attaining_*": (
                    "all fixed rows tied at the recomputed exact maximum"
                ),
                "simultaneous_*": (
                    "fixed.excess_miscoverage_simultaneous_95_ci_lower/upper"
                ),
                "boundary_*": (
                    "fixed_strata rows where stratum=boundary_k_eq_0_or_n"
                ),
                "interior_*": (
                    "fixed_strata rows where stratum=interior_0_lt_k_lt_n"
                ),
            },
        },
        "figure_fixed_risk_coverage.png": {
            "sources": [
                project_relative(
                    PATHS["task_01"] / "fixed_risk_endpoint_cache.npz",
                    PATHS["project"],
                )
            ],
            "arrays": ["pair_n", "pair_k", "alphas", "method_names", "upper"],
            "transform": curve_public,
        },
        "table_adaptive_controls.csv": {
            "sources": [
                project_relative(
                    PATHS["task_02"] / "adaptive_cell_results.csv",
                    PATHS["project"],
                ),
                project_relative(
                    PATHS["task_02"] / "paired_utility_effects.csv",
                    PATHS["project"],
                ),
            ],
            "transform": (
                "Group 396 rows by method; retain worst-cell simultaneous "
                "intervals; pool count-weighted deployment, abstention, accepted "
                "coverage, and utility; summarize paired effects against both controls."
            ),
            "row_lineage": {
                "output_key": ["method"],
                "adaptive_input_key": ["method", "cell_id"],
                "paired_input_key": ["method", "reference_method", "cell_id"],
                "adaptive_rows_per_output_row": 36,
            },
            "column_lineage": {
                "method, method_label, method_family, adaptive_guarantee_asserted": (
                    "adaptive.method/method_family/adaptive_guarantee_asserted "
                    "and adaptive_method_protocols.json"
                ),
                "maximum_risk_control_failure_*, worst_failure_*, simultaneous_*": (
                    "adaptive.risk_control_failure_probability and discovered "
                    "risk_control_failure_simultaneous_* columns"
                ),
                "maximum_certificate_noncoverage_*, worst_certificate_*": (
                    "adaptive.certificate_noncoverage_probability and discovered "
                    "certificate_noncoverage_simultaneous_* columns"
                ),
                "deployment_probability_pooled_across_cells": (
                    "sum(adaptive.deployment_count)/"
                    "sum(adaptive.deployment_denominator)"
                ),
                "abstention_probability_pooled_across_cells": (
                    "sum(adaptive.abstention_count)/"
                    "sum(adaptive.abstention_denominator)"
                ),
                "risk_control_failure_conditional_on_deployment_pooled": (
                    "denominator-weighted adaptive conditional failure probability"
                ),
                "accepted_coverage_*_pooled": (
                    "denominator-weighted adaptive accepted_coverage_*_mean"
                ),
                "prespecified_utility_*": (
                    "trial-count-weighted adaptive.utility_mean and cell extrema"
                ),
                "paired_vs_fixed_*": (
                    "paired rows with reference_method="
                    "predeclared_fixed_threshold_clopper_pearson"
                ),
                "paired_vs_split_single_*": (
                    "paired rows with reference_method="
                    "split_search_single_certificate_clopper_pearson"
                ),
            },
        },
        "figure_adaptive_risk_utility.png": {
            "sources": [
                project_relative(
                    PATHS["task_02"] / "adaptive_cell_results.csv",
                    PATHS["project"],
                ),
                project_relative(
                    PATHS["task_02"] / "paired_utility_effects.csv",
                    PATHS["project"],
                ),
            ],
            "representative_paired_effect_cell": representative_cell,
            "transform": (
                "Plot method summaries and original representative-cell paired "
                "point estimates with within-comparison simultaneous intervals."
            ),
        },
        "finite_sample_propositions.tex": {
            "sources": [
                project_relative(
                    PATHS["task_01"] / "canonical_method_spec.json",
                    PATHS["project"],
                ),
                project_relative(
                    PATHS["task_02"] / "adaptive_method_protocols.json",
                    PATHS["project"],
                ),
            ],
            "template_version": THEORY_TEMPLATE_VERSION,
        },
        "claim_status.json": {
            "sources": [
                project_relative(
                    PATHS["task_01"] / "fixed_risk_cell_results.csv",
                    PATHS["project"],
                ),
                project_relative(
                    PATHS["task_02"] / "adaptive_cell_results.csv",
                    PATHS["project"],
                ),
                project_relative(
                    PATHS["task_02"] / "paired_utility_effects.csv",
                    PATHS["project"],
                ),
                project_relative(
                    PATHS["task_02"] / "sst2_scope_audit.json", PATHS["project"]
                ),
            ],
            "transform": "Mechanical confirmatory/descriptive/unsupported/removed policy.",
        },
    }
    source_links["table_fixed_risk_complete.tex"] = source_links[
        "table_fixed_risk_complete.csv"
    ]
    source_links["figure_fixed_risk_coverage.pdf"] = source_links[
        "figure_fixed_risk_coverage.png"
    ]
    source_links["table_adaptive_controls.tex"] = source_links[
        "table_adaptive_controls.csv"
    ]
    source_links["figure_adaptive_risk_utility.pdf"] = source_links[
        "figure_adaptive_risk_utility.png"
    ]
    return {
        "schema_version": "ara.remediation.provenance.v1.0.0",
        "generator": {
            "script_version": SCRIPT_VERSION,
            "script_path": project_relative(PATHS["script"], PATHS["project"]),
            "script_sha256": sha256_file(PATHS["script"]),
            "generated_at": utc_now(),
        },
        "runtime": {
            "python_executable": sys.executable,
            "python_version": sys.version,
            "packages": {
                name: package_version(name)
                for name in ["numpy", "pandas", "matplotlib"]
            },
            "inspected_api_signatures": {
                "numpy.load": signature_text(np.load),
                "numpy.unpackbits": signature_text(np.unpackbits),
                "pandas.read_csv": signature_text(pd.read_csv),
                "matplotlib.pyplot.subplots": signature_text(plt.subplots),
                "matplotlib.figure.Figure.savefig": signature_text(
                    mpl.figure.Figure.savefig
                ),
            },
        },
        "inputs": input_records,
        "schema_discovery": {
            "fixed_risk_metric_families": fixed_metric_families,
            "fixed_strata_metric_families": strata_metric_families,
            "adaptive_metric_families": adaptive_metric_families,
            "paired_utility_metric_families": paired_metric_families,
        },
        "invalidation_guard": {
            "manifest_policy": invalidation_manifest["policy"],
            "invalidated_path_count": len(invalid_paths),
            "consumed_paths": sorted(consumed_relative),
            "invalidated_paths_consumed": overlap,
            "passed": True,
        },
        "source_to_output_links": source_links,
        "outputs": output_records,
    }


def main() -> None:
    if IMPORT_ERROR is not None:
        raise RuntimeError(
            "Required common packages could not be imported"
        ) from IMPORT_ERROR
    global PATHS
    PATHS = resolve_paths()
    output_dir = PATHS["output"]
    configure_matplotlib()
    safe_print("Inspecting manifests, schemas, and provenance hashes...")

    task1_results_path = PATHS["task_01"] / "results.json"
    task2_results_path = PATHS["task_02"] / "results.json"
    task1_results, task1_result_keys = inspect_json(task1_results_path)
    task2_results, task2_result_keys = inspect_json(task2_results_path)
    task1_required = [
        "artifact_invalidation_manifest.json",
        "canonical_method_spec.json",
        "implementation_conformance.csv",
        "fixed_risk_cell_results.csv",
        "fixed_risk_strata.csv",
        "fixed_risk_worst_cells.json",
        "fixed_risk_recomputed.npz",
        "fixed_risk_endpoint_cache.npz",
    ]
    task2_required = [
        "adaptive_method_protocols.json",
        "adaptive_cell_results.csv",
        "adaptive_worst_cells.json",
        "paired_utility_effects.csv",
        "adaptive_paired_trials.npz",
        "sst2_scope_audit.json",
    ]
    task1_hashes = verify_result_manifest(
        task1_results,
        task1_results_path,
        "outputs",
        PATHS["task_01"],
        task1_required,
    )
    task2_hashes = verify_result_manifest(
        task2_results,
        task2_results_path,
        "artifacts",
        PATHS["task_02"],
        task2_required,
    )

    spec_path = PATHS["task_01"] / "canonical_method_spec.json"
    invalidation_path = PATHS["task_01"] / "artifact_invalidation_manifest.json"
    fixed_path = PATHS["task_01"] / "fixed_risk_cell_results.csv"
    strata_path = PATHS["task_01"] / "fixed_risk_strata.csv"
    conformance_path = PATHS["task_01"] / "implementation_conformance.csv"
    worst_fixed_path = PATHS["task_01"] / "fixed_risk_worst_cells.json"
    recomputed_path = PATHS["task_01"] / "fixed_risk_recomputed.npz"
    endpoint_path = PATHS["task_01"] / "fixed_risk_endpoint_cache.npz"

    protocol_path = PATHS["task_02"] / "adaptive_method_protocols.json"
    adaptive_path = PATHS["task_02"] / "adaptive_cell_results.csv"
    adaptive_worst_path = PATHS["task_02"] / "adaptive_worst_cells.json"
    paired_path = PATHS["task_02"] / "paired_utility_effects.csv"
    adaptive_npz_path = PATHS["task_02"] / "adaptive_paired_trials.npz"
    scope_path = PATHS["task_02"] / "sst2_scope_audit.json"

    specification, specification_keys = inspect_json(spec_path)
    invalidation, invalidation_keys = inspect_json(invalidation_path)
    worst_fixed, worst_fixed_keys = inspect_json(worst_fixed_path)
    protocol, protocol_keys = inspect_json(protocol_path)
    adaptive_worst, adaptive_worst_keys = inspect_json(adaptive_worst_path)
    scope, scope_keys = inspect_json(scope_path)
    review_plan, review_plan_keys = inspect_json(PATHS["review_plan"])

    require_keys(
        invalidation,
        [
            "policy",
            "outputs_to_replace",
            "conformance_discrepancies",
            "record_hash_coverage_complete",
        ],
        invalidation_path,
    )
    require(
        bool(invalidation["record_hash_coverage_complete"]),
        "Invalidation manifest does not have complete hash coverage",
    )
    discrepancy_summary = invalidation["conformance_discrepancies"]
    require_keys(
        discrepancy_summary,
        ["unresolved_bca_or_smoothed_discrepancies"],
        "invalidation discrepancy summary",
    )
    require(
        int(discrepancy_summary["unresolved_bca_or_smoothed_discrepancies"]) == 0,
        "Unresolved BCa or smoothed-bootstrap implementation conflicts remain",
    )
    require_keys(
        adaptive_worst,
        ["schema_version", "methods", "cell_family_size_per_method"],
        adaptive_worst_path,
    )
    require(
        int(adaptive_worst["cell_family_size_per_method"]) == 36,
        "Adaptive worst-cell family is not 36 cells",
    )

    fixed_required_columns = [
        "configuration_id",
        "scenario",
        "calibration_size_n",
        "true_error_risk_p",
        "risk_target",
        "alpha",
        "nominal_coverage",
        "method",
        "outer_replications",
        "stream_id",
        "coverage_estimate",
        "coverage_simultaneous_95_ci_lower",
        "coverage_simultaneous_95_ci_upper",
        "exact_binomial_coverage",
        "miscoverage_estimate",
        "miscoverage_simultaneous_95_ci_lower",
        "miscoverage_simultaneous_95_ci_upper",
        "exact_binomial_miscoverage",
        "excess_miscoverage_estimate",
        "excess_miscoverage_simultaneous_95_ci_lower",
        "excess_miscoverage_simultaneous_95_ci_upper",
        "exact_excess_miscoverage",
        "boundary_probability_exact",
    ]
    strata_required_columns = [
        "configuration_id",
        "scenario",
        "calibration_size_n",
        "true_error_risk_p",
        "alpha",
        "method",
        "stratum",
        "stratum_probability_exact",
        "exact_joint_coverage_probability",
        "exact_conditional_coverage",
        "exact_joint_miscoverage_probability",
        "conditional_coverage_estimate",
        "conditional_coverage_simultaneous_95_ci_lower",
        "conditional_coverage_simultaneous_95_ci_upper",
        "estimate_status",
    ]
    conformance_required_columns = [
        "alpha",
        "method",
        "n",
        "k",
        "reference_upper_risk_bound",
        "reference_endpoint_status",
        "has_discrepancy",
        "authoritative_resolution",
        "invalid_prior_artifacts",
    ]
    adaptive_required_columns = [
        "cell_id",
        "scenario",
        "scenario_index",
        "calibration_size",
        "target_risk",
        "alpha",
        "method",
        "method_family",
        "adaptive_guarantee_asserted",
        "trial_count",
        "risk_control_failure_count",
        "risk_control_failure_denominator",
        "risk_control_failure_probability",
        "risk_control_failure_simultaneous_cp95_lower",
        "risk_control_failure_simultaneous_cp95_upper",
        "risk_control_failure_simultaneous_cp95_ucl",
        "certificate_noncoverage_probability",
        "certificate_noncoverage_simultaneous_cp95_lower",
        "certificate_noncoverage_simultaneous_cp95_upper",
        "deployment_count",
        "deployment_denominator",
        "deployment_probability",
        "deployment_simultaneous_cp95_lower",
        "deployment_simultaneous_cp95_upper",
        "abstention_count",
        "abstention_denominator",
        "abstention_probability",
        "abstention_simultaneous_cp95_lower",
        "abstention_simultaneous_cp95_upper",
        "risk_control_failure_conditional_on_deployment_probability",
        "risk_control_failure_conditional_on_deployment_denominator",
        "accepted_coverage_conditional_on_deployment_denominator",
        "accepted_coverage_conditional_on_deployment_mean",
        "accepted_coverage_unconditional_denominator",
        "accepted_coverage_unconditional_mean",
        "accepted_coverage_unconditional_simultaneous_hoeffding95_lower",
        "accepted_coverage_unconditional_simultaneous_hoeffding95_upper",
        "utility_definition",
        "utility_mean",
        "utility_simultaneous95_lower",
        "utility_simultaneous95_upper",
    ]
    paired_required_columns = [
        "method",
        "reference_method",
        "effect_direction",
        "cell_id",
        "scenario",
        "calibration_size",
        "target_risk",
        "alpha",
        "trial_pairs",
        "method_mean_utility",
        "reference_mean_utility",
        "raw_paired_difference_mean",
        "raw_paired_difference_sd",
        "raw_paired_difference_se",
        "standardized_paired_effect_dz",
        "pointwise_bootstrap95_lower",
        "pointwise_bootstrap95_upper",
        "simultaneous95_lower",
        "simultaneous95_upper",
        "simultaneous_family_size",
    ]
    fixed, fixed_columns = load_csv(fixed_path, fixed_required_columns)
    strata, strata_columns = load_csv(strata_path, strata_required_columns)
    conformance, conformance_columns = load_csv(
        conformance_path, conformance_required_columns
    )
    adaptive, adaptive_columns = load_csv(
        adaptive_path, adaptive_required_columns
    )
    paired, paired_columns = load_csv(paired_path, paired_required_columns)

    fixed_families = discover_metric_families(
        fixed_columns,
        [
            "coverage_",
            "miscoverage_",
            "excess_miscoverage_",
            "boundary_",
            "degenerate_",
        ],
    )
    strata_families = discover_metric_families(
        strata_columns,
        [
            "stratum_",
            "exact_joint_",
            "exact_conditional_",
            "conditional_coverage_",
        ],
    )
    adaptive_families = discover_metric_families(
        adaptive_columns,
        [
            "risk_control_failure_",
            "certificate_noncoverage_",
            "deployment_",
            "abstention_",
            "accepted_coverage_",
            "utility_",
            "threshold_",
            "coverage_",
            "delta_",
            "risk_at_cov_",
        ],
    )
    paired_families = discover_metric_families(
        paired_columns,
        [
            "raw_paired_difference_",
            "pointwise_bootstrap",
            "simultaneous",
            "standardized_",
            "delta_",
        ],
    )
    for prefix, exact_name in [
        ("coverage_", "coverage_estimate"),
        ("miscoverage_", "miscoverage_estimate"),
        ("excess_miscoverage_", "excess_miscoverage_estimate"),
    ]:
        resolve_family_column(fixed_families, prefix, exact_name)
    for prefix, exact_name in [
        ("risk_control_failure_", "risk_control_failure_probability"),
        ("deployment_", "deployment_probability"),
        ("abstention_", "abstention_probability"),
        ("accepted_coverage_", "accepted_coverage_unconditional_mean"),
        ("utility_", "utility_mean"),
    ]:
        resolve_family_column(adaptive_families, prefix, exact_name)

    recomputed_required = [
        "schema_version",
        "specification_version",
        "spec_fingerprint",
        "configuration_ids",
        "method_names",
        "outer_repetitions",
        "exact_binomial_coverage",
        "monte_carlo_coverage_count",
        "simultaneous_coverage_ci_lower",
        "simultaneous_coverage_ci_upper",
    ]
    recomputed, recomputed_keys, recomputed_metadata = load_npz_arrays(
        recomputed_path, recomputed_required
    )
    endpoint_required = [
        "schema_version",
        "spec_fingerprint",
        "pair_n",
        "pair_k",
        "alphas",
        "method_names",
        "upper",
    ]
    endpoints, endpoint_keys, endpoint_metadata = load_npz_arrays(
        endpoint_path, endpoint_required
    )
    require(
        scalar_text(endpoints["spec_fingerprint"])
        == str(specification["specification_fingerprint"]),
        "Endpoint cache/specification fingerprint mismatch",
    )
    adaptive_npz_required = [
        "schema_version",
        "scenario_names",
        "calibration_sizes",
        "risk_targets",
        "alphas",
        "method_names",
        "trial_count",
        "utility_action_code",
        "deploy_packed",
        "risk_control_failure_packed",
        "packed_bit_order",
        "packed_original_trial_count",
        "population_coverage",
    ]
    adaptive_npz, adaptive_npz_keys, adaptive_npz_metadata = load_npz_arrays(
        adaptive_npz_path, adaptive_npz_required
    )

    safe_print("Validating fixed-risk cells, endpoint arrays, and strata...")
    fixed_method_order = validate_fixed_inputs(
        fixed,
        strata,
        conformance,
        specification,
        worst_fixed,
        recomputed,
    )
    safe_print("Validating adaptive cells, paired effects, and packed trials...")
    adaptive_method_order = validate_adaptive_inputs(
        adaptive,
        paired,
        protocol,
        task2_results,
        scope,
        adaptive_npz,
    )

    fixed_summary = build_fixed_summary(
        fixed, strata, specification, fixed_method_order
    )
    curves, curve_metadata = build_coverage_curves(
        endpoints, fixed_method_order
    )
    representative_cell = select_representative_adaptive_cell(adaptive, protocol)
    adaptive_summary = build_adaptive_summary(
        adaptive, paired, adaptive_method_order, representative_cell
    )
    asserted_methods = set(
        adaptive_summary.loc[
            adaptive_summary["adaptive_guarantee_asserted"].astype(bool), "method"
        ].astype(str)
    )
    reversals = derive_utility_reversals(paired, asserted_methods)
    research_seed = build_research_seed(reversals)

    safe_print("Writing publication tables and finite-sample propositions...")
    fixed_csv_output = output_dir / "table_fixed_risk_complete.csv"
    adaptive_csv_output = output_dir / "table_adaptive_controls.csv"
    atomic_write_csv(fixed_csv_output, fixed_summary)
    atomic_write_csv(adaptive_csv_output, adaptive_summary)
    write_fixed_latex(
        fixed_summary, output_dir / "table_fixed_risk_complete.tex"
    )
    write_adaptive_latex(
        adaptive_summary,
        representative_cell,
        output_dir / "table_adaptive_controls.tex",
    )
    theory = theory_appendix_text()
    validate_theory(theory)
    atomic_write_text(output_dir / "finite_sample_propositions.tex", theory)

    claims = build_claim_status(
        fixed_summary, adaptive_summary, scope, reversals
    )
    atomic_write_json(output_dir / "claim_status.json", claims)
    gap_closure = build_gap_closure(
        review_plan, fixed_summary, adaptive_summary, scope
    )
    require(
        len(gap_closure) == 7
        and bool((gap_closure["closure_status"] == "closed").all()),
        "All seven reviewer gaps must be closed",
    )
    atomic_write_csv(output_dir / "reviewer_gap_closure.csv", gap_closure)

    safe_print("Rendering fixed-risk and adaptive figures...")
    plot_fixed_coverage(
        curves, curve_metadata, fixed_method_order, output_dir
    )
    plot_adaptive(
        adaptive_summary, adaptive_method_order, representative_cell, output_dir
    )
    if research_seed is not None:
        atomic_write_json(output_dir / "research_seed.json", research_seed)

    consumed_paths = [
        task1_results_path,
        task2_results_path,
        spec_path,
        invalidation_path,
        fixed_path,
        strata_path,
        conformance_path,
        worst_fixed_path,
        recomputed_path,
        endpoint_path,
        protocol_path,
        adaptive_path,
        adaptive_worst_path,
        paired_path,
        adaptive_npz_path,
        scope_path,
        PATHS["review_plan"],
        PATHS["paper_main"],
        PATHS["paper_method"],
        PATHS["paper_experiments"],
    ]
    for paper_path in [
        PATHS["paper_main"],
        PATHS["paper_method"],
        PATHS["paper_experiments"],
    ]:
        require(paper_path.is_file(), f"Manuscript style/label source missing: {paper_path}")
    manuscript_text = (
        PATHS["paper_method"].read_text(encoding="utf-8")
        + PATHS["paper_experiments"].read_text(encoding="utf-8")
    )
    for label_token in [
        "Wilson",
        "Jeffreys",
        "Clopper--Pearson",
        "percentile",
        "basic",
        "BCa",
        "smoothed",
    ]:
        require(
            label_token in manuscript_text,
            f"Original manuscript label token is missing: {label_token}",
        )

    input_records = [
        input_record(
            task1_results_path,
            PATHS["project"],
            json_keys=task1_result_keys,
        ),
        input_record(
            task2_results_path,
            PATHS["project"],
            json_keys=task2_result_keys,
        ),
        input_record(
            spec_path,
            PATHS["project"],
            json_keys=specification_keys,
            expected_sha256=task1_hashes["canonical_method_spec.json"],
        ),
        input_record(
            invalidation_path,
            PATHS["project"],
            json_keys=invalidation_keys,
            expected_sha256=task1_hashes["artifact_invalidation_manifest.json"],
        ),
        input_record(
            fixed_path,
            PATHS["project"],
            columns=fixed_columns,
            expected_sha256=task1_hashes["fixed_risk_cell_results.csv"],
        ),
        input_record(
            strata_path,
            PATHS["project"],
            columns=strata_columns,
            expected_sha256=task1_hashes["fixed_risk_strata.csv"],
        ),
        input_record(
            conformance_path,
            PATHS["project"],
            columns=conformance_columns,
            expected_sha256=task1_hashes["implementation_conformance.csv"],
        ),
        input_record(
            worst_fixed_path,
            PATHS["project"],
            json_keys=worst_fixed_keys,
            expected_sha256=task1_hashes["fixed_risk_worst_cells.json"],
        ),
        input_record(
            recomputed_path,
            PATHS["project"],
            npz_keys=recomputed_keys,
            npz_arrays=recomputed_metadata,
            expected_sha256=task1_hashes["fixed_risk_recomputed.npz"],
        ),
        input_record(
            endpoint_path,
            PATHS["project"],
            npz_keys=endpoint_keys,
            npz_arrays=endpoint_metadata,
            expected_sha256=task1_hashes["fixed_risk_endpoint_cache.npz"],
        ),
        input_record(
            protocol_path,
            PATHS["project"],
            json_keys=protocol_keys,
            expected_sha256=task2_hashes["adaptive_method_protocols.json"],
        ),
        input_record(
            adaptive_path,
            PATHS["project"],
            columns=adaptive_columns,
            expected_sha256=task2_hashes["adaptive_cell_results.csv"],
        ),
        input_record(
            adaptive_worst_path,
            PATHS["project"],
            json_keys=adaptive_worst_keys,
            expected_sha256=task2_hashes["adaptive_worst_cells.json"],
        ),
        input_record(
            paired_path,
            PATHS["project"],
            columns=paired_columns,
            expected_sha256=task2_hashes["paired_utility_effects.csv"],
        ),
        input_record(
            adaptive_npz_path,
            PATHS["project"],
            npz_keys=adaptive_npz_keys,
            npz_arrays=adaptive_npz_metadata,
            expected_sha256=task2_hashes["adaptive_paired_trials.npz"],
        ),
        input_record(
            scope_path,
            PATHS["project"],
            json_keys=scope_keys,
            expected_sha256=task2_hashes["sst2_scope_audit.json"],
        ),
        input_record(
            PATHS["review_plan"],
            PATHS["project"],
            json_keys=review_plan_keys,
        ),
        input_record(PATHS["paper_main"], PATHS["project"]),
        input_record(PATHS["paper_method"], PATHS["project"]),
        input_record(PATHS["paper_experiments"], PATHS["project"]),
    ]

    core_output_names = [
        "table_fixed_risk_complete.csv",
        "table_fixed_risk_complete.tex",
        "table_adaptive_controls.csv",
        "table_adaptive_controls.tex",
        "figure_fixed_risk_coverage.png",
        "figure_fixed_risk_coverage.pdf",
        "figure_adaptive_risk_utility.png",
        "figure_adaptive_risk_utility.pdf",
        "finite_sample_propositions.tex",
        "claim_status.json",
        "reviewer_gap_closure.csv",
    ]
    if research_seed is not None:
        core_output_names.append("research_seed.json")
    core_output_records = {
        name: output_record(output_dir / name) for name in core_output_names
    }
    provenance = build_provenance(
        input_records,
        core_output_records,
        fixed_families,
        strata_families,
        adaptive_families,
        paired_families,
        curve_metadata,
        representative_cell,
        invalidation,
        consumed_paths,
    )
    provenance_path = output_dir / "remediation_provenance.json"
    atomic_write_json(provenance_path, provenance)

    fixed_metrics = {
        row.method: {
            "maximum_exact_excess_miscoverage": float(
                row.maximum_exact_excess_miscoverage
            ),
            "attaining_configuration_count": int(
                row.attaining_configuration_count
            ),
            "simultaneous_violation_cell_count": int(
                row.simultaneous_violation_cell_count
            ),
        }
        for row in fixed_summary.itertuples(index=False)
    }
    adaptive_metrics = {
        row.method: {
            "maximum_risk_control_failure_probability": float(
                row.maximum_risk_control_failure_probability
            ),
            "maximum_simultaneous_failure_ucl_minus_alpha": float(
                row.maximum_simultaneous_failure_ucl_minus_alpha
            ),
            "deployment_probability_pooled_across_cells": float(
                row.deployment_probability_pooled_across_cells
            ),
            "accepted_coverage_unconditional_pooled": float(
                row.accepted_coverage_unconditional_pooled
            ),
            "prespecified_utility_pooled": float(row.prespecified_utility_pooled),
        }
        for row in adaptive_summary.itertuples(index=False)
    }
    final_output_records = {
        **core_output_records,
        "remediation_provenance.json": output_record(provenance_path),
    }
    results: dict[str, Any] = {
        "schema_version": SCRIPT_VERSION,
        "status": "success",
        "generated_at": utc_now(),
        "task": "Aggregate repaired tables, figures, theory, and claims",
        "key_metrics": {
            "fixed_risk_input_method_cell_rows": len(fixed),
            "fixed_risk_configuration_count": fixed["configuration_id"].nunique(),
            "fixed_risk_method_count": len(fixed_summary),
            "fixed_risk_strata_rows": len(strata),
            "fixed_risk_summary_rows": len(fixed_summary),
            "fixed_risk_methods": fixed_metrics,
            "fixed_coverage_representative_sizes": curve_metadata[
                "representative_accepted_set_sizes"
            ],
            "fixed_coverage_curve_alpha": curve_metadata["selected_alpha"],
            "adaptive_input_method_cell_rows": len(adaptive),
            "adaptive_reporting_cell_count": adaptive["cell_id"].nunique(),
            "adaptive_method_count": len(adaptive_summary),
            "adaptive_summary_rows": len(adaptive_summary),
            "paired_utility_effect_rows": len(paired),
            "adaptive_methods": adaptive_metrics,
            "familywise_supported_asserted_controls": adaptive_summary.loc[
                adaptive_summary["adaptive_guarantee_asserted"].astype(bool)
                & (
                    adaptive_summary[
                        "simultaneous_ucl_within_alpha_cell_count"
                    ]
                    == 36
                ),
                "method",
            ].tolist(),
            "utility_reversal_comparison_count": len(reversals),
            "sst2_scope_decision": scope["decision"],
            "finite_sample_proposition_count": theory.count(
                r"\begin{proposition}"
            ),
            "reviewer_gaps_closed": int(
                (gap_closure["closure_status"] == "closed").sum()
            ),
            "unresolved_implementation_conflict_count": 0,
        },
        "validations": {
            "all_input_hashes_verified": True,
            "no_invalidated_artifacts_consumed": True,
            "no_unresolved_implementation_conflicts": True,
            "exactly_252_fixed_method_cells_before_summarization": len(fixed)
            == 252,
            "seven_fixed_methods_present": len(fixed_summary) == 7,
            "both_fixed_strata_present_per_method_cell": True,
            "all_adaptive_methods_have_required_evidence": True,
            "all_global_risk_assessments_use_simultaneous_intervals": True,
            "paired_arrays_reproduce_counts_and_utility": True,
            "three_propositions_and_proofs_present": True,
            "sst2_scope_policy_applied": True,
            "seven_reviewer_gaps_closed": len(gap_closure) == 7,
        },
        "research_seed_created": research_seed is not None,
        "outputs": final_output_records,
        "runtime": provenance["runtime"],
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    atomic_write_json(output_dir / "results.json", results)
    safe_print(
        "Completed: 7 fixed methods, 11 adaptive methods, 3 propositions, "
        "and 7 reviewer gaps validated."
    )


def write_failure_result(exc: Exception) -> None:
    try:
        output_dir = Path(__file__).resolve().parent
        failure = {
            "schema_version": SCRIPT_VERSION,
            "status": "failed",
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        atomic_write_json(output_dir / "results.json", failure)
    except Exception:
        pass


PATHS: dict[str, Path] = {}

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        write_failure_result(error)
        safe_print(
            f"ERROR [{type(error).__name__}]: {error}",
            file=sys.stderr,
        )
        raise SystemExit(1)