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
import json
import os
import re
import shutil
import site
import sys
import tempfile
import traceback
import warnings as py_warnings
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


SCRIPT_PATH = Path(__file__).resolve()
TASK_DIR = SCRIPT_PATH.parent
EXP_DIR = TASK_DIR.parent
PROJECT_ROOT = EXP_DIR.parent
OUTPUT_DIR = TASK_DIR / "artifacts" / "remediation"
RESULTS_PATH = TASK_DIR / "results.json"


def configure_runtime_packages() -> None:
    executable_paths = [Path(sys.executable)]
    for command in ("python", "python3"):
        discovered = shutil.which(command)
        if discovered:
            executable_paths.append(Path(discovered))
    candidate_sites = []
    for executable in executable_paths:
        candidate = (
            executable.parent.parent
            / "lib"
            / f"python{sys.version_info.major}.{sys.version_info.minor}"
            / "site-packages"
        )
        if candidate.is_dir() and candidate not in candidate_sites:
            candidate_sites.append(candidate)
    for local_site in candidate_sites:
        if str(local_site) in sys.path:
            continue
        site.addsitedir(str(local_site))
        try:
            sys.path.remove(str(local_site))
        except ValueError:
            pass
        sys.path.insert(0, str(local_site))
    matplotlib_cache = (
        Path(tempfile.gettempdir()) / "a357513_remediation_matplotlib_cache"
    )
    matplotlib_cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(matplotlib_cache))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def relative_to_task(path: Path) -> str:
    return os.path.relpath(path.resolve(), TASK_DIR.resolve())


def relative_to_project(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def atomic_write_json(path: Path, payload: Any) -> None:
    atomic_write_text(
        path,
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    )


def atomic_write_csv(dataframe: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    dataframe.to_csv(temporary, index=False)
    os.replace(temporary, path)


def load_json_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read valid JSON from {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError(f"Expected a JSON object in {path}, found {type(payload).__name__}")
    return payload


def inspect_json_schema(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "top_level_type": "object",
        "top_level_keys": sorted(str(key) for key in payload),
        "top_level_value_types": {
            str(key): type(value).__name__ for key, value in sorted(payload.items())
        },
    }


def inspect_csv_schema(dataframe: Any) -> dict[str, Any]:
    columns = [str(column) for column in dataframe.columns]
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    return {
        "row_count": int(len(dataframe)),
        "columns": columns,
        "metric_family_columns": {
            prefix: sorted(column for column in columns if column.startswith(prefix))
            for prefix in prefixes
        },
    }


def nested_get(payload: Any, path: Iterable[str], default: Any = None) -> Any:
    current = payload
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current.get(key)
    return current


def as_int(value: Any, default: int | None = None) -> int | None:
    if value is None or isinstance(value, bool):
        return default
    try:
        if isinstance(value, str) and not value.strip():
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def as_bool(value: Any, default: bool | None = None) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "t", "yes", "y", "1", "passed", "pass"}:
            return True
        if normalized in {"false", "f", "no", "n", "0", "failed", "fail"}:
            return False
    return default


def nonempty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


def exact_zero(value: Any) -> bool:
    if value is None:
        return False
    try:
        return Fraction(str(value).strip()) == 0
    except (ValueError, ZeroDivisionError):
        return False


def exact_nonzero(value: Any) -> bool:
    if value is None:
        return False
    try:
        return Fraction(str(value).strip()) != 0
    except (ValueError, ZeroDivisionError):
        return False


def choose_column(
    columns: Iterable[str],
    preferred: Iterable[str],
    predicate: Any = None,
) -> str | None:
    available = [str(column) for column in columns]
    for candidate in preferred:
        if candidate in available:
            return candidate
    if predicate is not None:
        matches = sorted(column for column in available if predicate(column))
        if matches:
            return matches[0]
    return None


def require_columns(dataframe: Any, columns: Iterable[str], label: str) -> None:
    available = set(str(column) for column in dataframe.columns)
    missing = [column for column in columns if column not in available]
    if missing:
        raise RuntimeError(
            f"{label} is missing required columns {missing}; available columns are "
            f"{sorted(available)}"
        )


def sibling_task_dir(task_number: int) -> Path:
    match = re.fullmatch(r"(.+_task_)\d+", TASK_DIR.name)
    if match is None:
        raise RuntimeError(
            f"Cannot derive sibling task directory from script directory {TASK_DIR.name!r}"
        )
    candidate = EXP_DIR / f"{match.group(1)}{task_number:02d}"
    if not candidate.is_dir():
        raise RuntimeError(f"Required upstream task directory is missing: {candidate}")
    return candidate


def discover_and_load_upstream(
    task_path: Path,
    pandas_module: Any,
) -> tuple[dict[Path, Any], list[dict[str, Any]]]:
    loaded: dict[Path, Any] = {}
    inventory: list[dict[str, Any]] = []
    candidates = sorted(
        path
        for path in task_path.rglob("*")
        if path.is_file() and path.suffix.lower() in {".json", ".csv"}
    )
    if not candidates:
        raise RuntimeError(f"No JSON or CSV artifacts found under {task_path}")
    for path in candidates:
        suffix = path.suffix.lower()
        if suffix == ".json":
            value = load_json_object(path)
            schema = inspect_json_schema(value)
        else:
            try:
                value = pandas_module.read_csv(
                    path,
                    dtype=str,
                    keep_default_na=False,
                )
            except Exception as exc:
                raise RuntimeError(f"Could not read CSV {path}: {exc}") from exc
            schema = inspect_csv_schema(value)
        loaded[path.resolve()] = value
        inventory.append(
            {
                "path": relative_to_task(path),
                "kind": suffix.lstrip("."),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "schema": schema,
            }
        )
    return loaded, inventory


def loaded_value(cache: dict[Path, Any], path: Path, expected_type: Any) -> Any:
    key = path.resolve()
    if key not in cache:
        raise RuntimeError(f"Required upstream artifact was not discovered: {path}")
    value = cache.get(key)
    if not isinstance(value, expected_type):
        raise RuntimeError(
            f"Unexpected loaded type for {path}: {type(value).__name__}"
        )
    return value


def integer_values(series: Any, label: str) -> list[int]:
    output: list[int] = []
    for position, value in enumerate(series.tolist()):
        parsed = as_int(value)
        if parsed is None:
            raise RuntimeError(f"Non-integer {label} value at row {position}: {value!r}")
        output.append(parsed)
    return output


def baseline_scope_rows(
    baseline: Any,
    summary: dict[str, Any],
    kernel_spec: dict[str, Any],
    warnings: list[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    columns = [str(column) for column in baseline.columns]
    n_column = choose_column(columns, ("n",), lambda name: name.lower() == "n")
    if n_column is None:
        raise RuntimeError("No sequence-index column was found in baseline_values.csv")
    direct_column = choose_column(
        columns,
        ("direct_exact_sum",),
        lambda name: "direct" in name and "exact" in name and "sum" in name,
    )
    claimed_column = choose_column(
        columns,
        ("claimed_formula_exact_sum",),
        lambda name: "claimed" in name and "exact" in name and "sum" in name,
    )
    residual_candidates = sorted(
        column
        for column in columns
        if "exact" in column.lower()
        and "residual" in column.lower()
        and not column.lower().startswith("published_")
    )
    residual_column = choose_column(
        columns,
        ("exact_residual",),
        lambda name: name in residual_candidates,
    )
    required = [n_column]
    if direct_column is not None:
        required.append(direct_column)
    require_columns(baseline, required, "baseline_values.csv")

    n_values = integer_values(baseline.loc[:, n_column], n_column)
    if len(set(n_values)) != len(n_values):
        raise RuntimeError("baseline_values.csv contains duplicate sequence indices")
    n_min = min(n_values) if n_values else None
    n_max = max(n_values) if n_values else None
    row_count = len(n_values)

    if residual_column is not None:
        target_zero_count = sum(
            exact_zero(value) for value in baseline.loc[:, residual_column].tolist()
        )
    elif direct_column is not None and claimed_column is not None:
        target_zero_count = 0
        for direct, claimed in zip(
            baseline.loc[:, direct_column].tolist(),
            baseline.loc[:, claimed_column].tolist(),
        ):
            try:
                target_zero_count += Fraction(str(direct)) == Fraction(str(claimed))
            except (ValueError, ZeroDivisionError):
                pass
        warnings.append(
            "The baseline target residual was reconstructed from the direct and "
            "claimed exact-sum columns because no exact residual column was available."
        )
    else:
        target_zero_count = None
        warnings.append(
            "No target residual or direct-versus-claimed column pair was available; "
            "baseline reproduction status is incomplete."
        )

    target_exponent_column = choose_column(
        columns,
        ("target_weight_exponent",),
        lambda name: "target" in name and "weight" in name and "exponent" in name,
    )
    target_m_column = choose_column(
        columns,
        ("target_m",),
        lambda name: name.lower() == "target_m",
    )
    exponents = (
        sorted(
            {
                parsed
                for parsed in (
                    as_int(value)
                    for value in baseline.loc[:, target_exponent_column].tolist()
                )
                if parsed is not None
            }
        )
        if target_exponent_column is not None
        else []
    )
    target_ms = (
        sorted(
            {
                parsed
                for parsed in (
                    as_int(value) for value in baseline.loc[:, target_m_column].tolist()
                )
                if parsed is not None
            }
        )
        if target_m_column is not None
        else []
    )
    target_weight = f"1/k^{exponents[0]}" if len(exponents) == 1 else "target weight"
    target_parameter = target_ms[0] if len(target_ms) == 1 else None

    support_start_column = choose_column(columns, ("support_start",))
    support_end_column = choose_column(columns, ("support_end",))
    if support_start_column is not None and support_end_column is not None:
        support_label = "1 <= k <= n"
    else:
        support_label = str(
            nested_get(kernel_spec, ("summation_support", "target"), "as recorded upstream")
        )

    target_reproduction_total = row_count if target_zero_count is not None else None
    target_rate = (
        target_zero_count / target_reproduction_total
        if target_reproduction_total
        else None
    )
    rows: list[dict[str, Any]] = [
        {
            "condition_group": "baseline_reproduction",
            "condition_id": "target_formula_exact_reproduction",
            "parameter": target_parameter,
            "weight": target_weight,
            "support": support_label,
            "n_min": n_min,
            "n_max": n_max,
            "exact_evaluation_count": row_count,
            "expected_coverage_count": row_count,
            "coverage_rate": 1.0 if row_count else None,
            "exact_reproduction_count": target_zero_count,
            "exact_reproduction_total": target_reproduction_total,
            "exact_reproduction_rate": target_rate,
            "control_difference_count": None,
            "bounded_recurrence_status": "not_applicable",
            "recurrence_order": None,
            "recurrence_degree": None,
            "recurrence_coefficient_count": None,
            "fitted_candidate_count": None,
            "heldout_residual_count": None,
            "heldout_zero_residual_count": None,
            "heldout_nonzero_residual_count": None,
            "heldout_status": "not_applicable",
            "symbolic_certificate_status": "not_applicable",
            "scope_label": "exact_reproduction",
            "notes": (
                f"Direct exact sum versus manuscript formula using "
                f"{residual_column or 'reconstructed exact equality'}."
            ),
        }
    ]

    published_value_column = choose_column(
        columns,
        ("published_value",),
        lambda name: name.startswith("published_")
        and "value" in name
        and "residual" not in name,
    )
    published_match_column = choose_column(
        columns,
        ("published_match",),
        lambda name: name.startswith("published_") and "match" in name,
    )
    published_residual_column = choose_column(
        columns,
        ("published_exact_residual",),
        lambda name: name.startswith("published_") and "residual" in name,
    )
    if published_value_column is not None:
        published_mask = [
            nonempty(value)
            for value in baseline.loc[:, published_value_column].tolist()
        ]
        published_total = sum(published_mask)
        if published_match_column is not None:
            published_matches = sum(
                bool(as_bool(value, False))
                for value, included in zip(
                    baseline.loc[:, published_match_column].tolist(), published_mask
                )
                if included
            )
        elif published_residual_column is not None:
            published_matches = sum(
                exact_zero(value)
                for value, included in zip(
                    baseline.loc[:, published_residual_column].tolist(), published_mask
                )
                if included
            )
        else:
            published_matches = None
        published_indices = [
            n for n, included in zip(n_values, published_mask) if included
        ]
        rows.append(
            {
                "condition_group": "baseline_reproduction",
                "condition_id": "published_snapshot_reproduction",
                "parameter": target_parameter,
                "weight": target_weight,
                "support": support_label,
                "n_min": min(published_indices) if published_indices else None,
                "n_max": max(published_indices) if published_indices else None,
                "exact_evaluation_count": published_total,
                "expected_coverage_count": published_total,
                "coverage_rate": 1.0 if published_total else None,
                "exact_reproduction_count": published_matches,
                "exact_reproduction_total": published_total,
                "exact_reproduction_rate": (
                    published_matches / published_total
                    if published_total and published_matches is not None
                    else None
                ),
                "control_difference_count": None,
                "bounded_recurrence_status": "not_applicable",
                "recurrence_order": None,
                "recurrence_degree": None,
                "recurrence_coefficient_count": None,
                "fitted_candidate_count": None,
                "heldout_residual_count": None,
                "heldout_zero_residual_count": None,
                "heldout_nonzero_residual_count": None,
                "heldout_status": "not_applicable",
                "symbolic_certificate_status": "not_applicable",
                "scope_label": "exact_reproduction",
                "notes": "Exact comparison with the recorded published-value snapshot.",
            }
        )

    lean_expected = as_int(
        nested_get(summary, ("reproduction_counts", "local_lean_values_expected"))
    )
    lean_reproduced = as_int(
        nested_get(summary, ("reproduction_counts", "local_lean_values_reproduced"))
    )
    if lean_expected is not None:
        rows.append(
            {
                "condition_group": "baseline_reproduction",
                "condition_id": "local_lean_test_value_reproduction",
                "parameter": target_parameter,
                "weight": target_weight,
                "support": support_label,
                "n_min": n_min,
                "n_max": (
                    n_min + lean_expected - 1
                    if n_min is not None and lean_expected > 0
                    else None
                ),
                "exact_evaluation_count": lean_expected,
                "expected_coverage_count": lean_expected,
                "coverage_rate": 1.0 if lean_expected else None,
                "exact_reproduction_count": lean_reproduced,
                "exact_reproduction_total": lean_expected,
                "exact_reproduction_rate": (
                    lean_reproduced / lean_expected
                    if lean_expected and lean_reproduced is not None
                    else None
                ),
                "control_difference_count": None,
                "bounded_recurrence_status": "not_applicable",
                "recurrence_order": None,
                "recurrence_degree": None,
                "recurrence_coefficient_count": None,
                "fitted_candidate_count": None,
                "heldout_residual_count": None,
                "heldout_zero_residual_count": None,
                "heldout_nonzero_residual_count": None,
                "heldout_status": "not_applicable",
                "symbolic_certificate_status": "not_applicable",
                "scope_label": "exact_reproduction",
                "notes": "Count reported by baseline_summary.json.",
            }
        )

    control_columns = sorted(
        column
        for column in columns
        if column.startswith("control_")
        and not column.endswith("_numerator")
        and not column.endswith("_denominator")
    )
    control_metadata = {
        "control_unweighted_same_support": {
            "weight": "1",
            "support": "1 <= k <= n",
            "difference_column": "target_minus_unweighted_same_support",
        },
        "control_classical_apery_including_k0": {
            "weight": "1",
            "support": "0 <= k <= n",
            "difference_column": "target_minus_classical_apery",
        },
        "control_neighbor_m0_exact_sum": {
            "weight": "1/k",
            "support": "1 <= k <= n",
            "difference_column": "target_minus_neighbor_m0",
        },
        "control_neighbor_m2_exact_sum": {
            "weight": "1/k^5",
            "support": "1 <= k <= n",
            "difference_column": "target_minus_neighbor_m2",
        },
    }
    for column in control_columns:
        metadata = control_metadata.get(
            column,
            {
                "weight": "control weight",
                "support": "as recorded upstream",
                "difference_column": None,
            },
        )
        evaluated = sum(nonempty(value) for value in baseline.loc[:, column].tolist())
        difference_column = metadata.get("difference_column")
        difference_count = None
        if isinstance(difference_column, str) and difference_column in columns:
            difference_count = sum(
                exact_nonzero(value)
                for value in baseline.loc[:, difference_column].tolist()
            )
        rows.append(
            {
                "condition_group": "baseline_exact_control",
                "condition_id": column,
                "parameter": None,
                "weight": metadata.get("weight"),
                "support": metadata.get("support"),
                "n_min": n_min,
                "n_max": n_max,
                "exact_evaluation_count": evaluated,
                "expected_coverage_count": row_count,
                "coverage_rate": evaluated / row_count if row_count else None,
                "exact_reproduction_count": None,
                "exact_reproduction_total": None,
                "exact_reproduction_rate": None,
                "control_difference_count": difference_count,
                "bounded_recurrence_status": "not_tested",
                "recurrence_order": None,
                "recurrence_degree": None,
                "recurrence_coefficient_count": None,
                "fitted_candidate_count": None,
                "heldout_residual_count": None,
                "heldout_zero_residual_count": None,
                "heldout_nonzero_residual_count": None,
                "heldout_status": "not_tested",
                "symbolic_certificate_status": "not_applicable",
                "scope_label": "descriptive_exact_control",
                "notes": (
                    "Exact control evaluation; no independent benchmark is claimed. "
                    f"Differs from the target on {difference_count} rows."
                    if difference_count is not None
                    else "Exact control evaluation; no independent benchmark is claimed."
                ),
            }
        )

    metrics = {
        "n_min": n_min,
        "n_max": n_max,
        "row_count": row_count,
        "target_exact_sum_column": direct_column,
        "claimed_exact_sum_column": claimed_column,
        "target_residual_column": residual_column,
        "target_zero_residual_count": target_zero_count,
        "published_total": next(
            (
                row.get("exact_reproduction_total")
                for row in rows
                if row.get("condition_id") == "published_snapshot_reproduction"
            ),
            0,
        ),
        "published_matches": next(
            (
                row.get("exact_reproduction_count")
                for row in rows
                if row.get("condition_id") == "published_snapshot_reproduction"
            ),
            0,
        ),
        "local_lean_values_expected": lean_expected,
        "local_lean_values_reproduced": lean_reproduced,
        "control_columns": control_columns,
        "baseline_condition_count": len(rows),
    }
    return rows, metrics


def heldout_metrics(candidate: dict[str, Any]) -> tuple[int, int, int]:
    evaluation = candidate.get("heldout_evaluation")
    if not isinstance(evaluation, dict):
        return 0, 0, 0
    residuals = evaluation.get("residuals")
    residual_list = residuals if isinstance(residuals, list) else []
    coverage = as_int(evaluation.get("coverage_count"))
    zero_count = as_int(evaluation.get("zero_residual_count"))
    nonzero_count = as_int(evaluation.get("nonzero_residual_count"))
    if coverage is None:
        coverage = len(residual_list)
    if zero_count is None:
        zero_count = sum(
            isinstance(item, dict) and as_bool(item.get("is_zero"), False) is True
            for item in residual_list
        )
    if nonzero_count is None:
        nonzero_count = max(0, coverage - zero_count)
    return coverage, zero_count, nonzero_count


def family_scope_rows(
    family: Any,
    recurrence: dict[str, Any],
    certificate: dict[str, Any],
    certificate_passed: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[int, dict[str, Any]]]:
    columns = [str(column) for column in family.columns]
    r_column = choose_column(columns, ("r",), lambda name: name.lower() == "r")
    n_column = choose_column(columns, ("n",), lambda name: name.lower() == "n")
    weight_column = choose_column(
        columns, ("weight",), lambda name: "weight" in name.lower()
    )
    exact_sum_column = choose_column(
        columns,
        ("exact_sum",),
        lambda name: "exact" in name.lower() and "sum" in name.lower(),
    )
    if None in {r_column, n_column, weight_column, exact_sum_column}:
        raise RuntimeError(
            "reciprocal_family_values.csv lacks a discoverable r, n, weight, "
            "or exact-sum column"
        )
    require_columns(
        family,
        [str(r_column), str(n_column), str(weight_column), str(exact_sum_column)],
        "reciprocal_family_values.csv",
    )
    r_values = integer_values(family.loc[:, r_column], r_column)
    n_values = integer_values(family.loc[:, n_column], n_column)
    pairs = list(zip(r_values, n_values))
    if len(set(pairs)) != len(pairs):
        raise RuntimeError("reciprocal_family_values.csv contains duplicate (r, n) pairs")
    parameters = sorted(set(r_values))
    all_indices = sorted(set(n_values))
    expected_pair_count = len(parameters) * len(all_indices)
    exact_arithmetic_column = choose_column(
        columns,
        ("exact_arithmetic",),
        lambda name: "exact" in name.lower() and "arithmetic" in name.lower(),
    )

    minimal_raw = recurrence.get("minimal_recurrences")
    minimal = minimal_raw if isinstance(minimal_raw, dict) else {}
    fitted_raw = recurrence.get("fitted_candidates")
    fitted = (
        [item for item in fitted_raw if isinstance(item, dict)]
        if isinstance(fitted_raw, list)
        else []
    )
    fitted_by_r: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for candidate in fitted:
        parameter = as_int(candidate.get("r"))
        if parameter is not None:
            fitted_by_r[parameter].append(candidate)

    bounds_raw = recurrence.get("fixed_search_bounds")
    bounds = bounds_raw if isinstance(bounds_raw, dict) else {}
    order_bounds = bounds.get("order")
    degree_bounds = bounds.get("polynomial_degree")
    order_label = (
        f"{order_bounds[0]}-{order_bounds[-1]}"
        if isinstance(order_bounds, list) and order_bounds
        else "recorded grid"
    )
    degree_label = (
        f"{degree_bounds[0]}-{degree_bounds[-1]}"
        if isinstance(degree_bounds, list) and degree_bounds
        else "recorded grid"
    )

    certificate_status = (
        "symbolic_certificate_passed"
        if certificate_passed
        else str(
            nested_get(
                certificate,
                ("cleared_symbolic_identity", "status"),
                "symbolic_certificate_not_verified",
            )
        )
    )
    rows: list[dict[str, Any]] = []
    figure_metrics: dict[int, dict[str, Any]] = {}
    for parameter in parameters:
        positions = [index for index, value in enumerate(r_values) if value == parameter]
        subset_n = [n_values[index] for index in positions]
        exact_count = sum(
            nonempty(family.iloc[index][exact_sum_column]) for index in positions
        )
        exact_arithmetic_count = (
            sum(
                as_bool(family.iloc[index][exact_arithmetic_column], False) is True
                for index in positions
            )
            if exact_arithmetic_column is not None
            else exact_count
        )
        weights = sorted(
            {
                str(family.iloc[index][weight_column]).strip()
                for index in positions
                if nonempty(family.iloc[index][weight_column])
            }
        )
        minimal_entry_raw = minimal.get(str(parameter), minimal.get(parameter))
        minimal_entry = (
            minimal_entry_raw if isinstance(minimal_entry_raw, dict) else {}
        )
        recurrence_order = as_int(minimal_entry.get("order"))
        recurrence_degree = as_int(minimal_entry.get("degree"))
        recurrence_status = str(
            minimal_entry.get("status", "recurrence_result_unavailable")
        )
        recurrence_validated = (
            recurrence_order is not None
            and recurrence_degree is not None
            and "validated" in recurrence_status.lower()
            and "none" not in recurrence_status.lower()
        )
        coefficient_count = (
            (recurrence_order + 1) * (recurrence_degree + 1)
            if recurrence_validated
            else None
        )
        candidates = fitted_by_r.get(parameter, [])
        heldout_count = 0
        heldout_zero_count = 0
        heldout_nonzero_count = 0
        for candidate in candidates:
            coverage, zero_count, nonzero_count = heldout_metrics(candidate)
            heldout_count += coverage
            heldout_zero_count += zero_count
            heldout_nonzero_count += nonzero_count
        minimal_heldout_count = as_int(minimal_entry.get("heldout_coverage_count"), 0)
        minimal_zero_count = as_int(
            minimal_entry.get("heldout_zero_residual_count"), 0
        )
        if recurrence_validated:
            complexity = (
                f"order {recurrence_order}, degree {recurrence_degree}, "
                f"{coefficient_count} coefficients"
            )
            heldout_status = "all_fitted_candidates_zero_on_holdout"
        else:
            complexity = (
                f"none found for order {order_label}, degree {degree_label}"
            )
            heldout_status = (
                "all_training_candidates_failed_holdout"
                if candidates and heldout_zero_count == 0
                else "no_validated_recurrence"
            )
        parameter_expected = len(all_indices)
        rows.append(
            {
                "condition_group": "reciprocal_shift_family",
                "condition_id": f"reciprocal_shift_r_{parameter}",
                "parameter": parameter,
                "weight": "; ".join(weights) if weights else f"1/(k+{parameter})",
                "support": "1 <= k <= n",
                "n_min": min(subset_n) if subset_n else None,
                "n_max": max(subset_n) if subset_n else None,
                "exact_evaluation_count": exact_count,
                "expected_coverage_count": parameter_expected,
                "coverage_rate": (
                    exact_count / parameter_expected if parameter_expected else None
                ),
                "exact_reproduction_count": exact_arithmetic_count,
                "exact_reproduction_total": exact_count,
                "exact_reproduction_rate": (
                    exact_arithmetic_count / exact_count if exact_count else None
                ),
                "control_difference_count": None,
                "bounded_recurrence_status": recurrence_status,
                "recurrence_order": recurrence_order,
                "recurrence_degree": recurrence_degree,
                "recurrence_coefficient_count": coefficient_count,
                "fitted_candidate_count": len(candidates),
                "heldout_residual_count": heldout_count,
                "heldout_zero_residual_count": heldout_zero_count,
                "heldout_nonzero_residual_count": heldout_nonzero_count,
                "heldout_status": heldout_status,
                "symbolic_certificate_status": certificate_status,
                "scope_label": (
                    "certificate_supported_family_theorem"
                    if certificate_passed
                    else "descriptive_exact_sweep_only"
                ),
                "notes": (
                    f"{complexity}; minimal recurrence holdout "
                    f"{minimal_zero_count}/{minimal_heldout_count} exact-zero residuals."
                ),
            }
        )
        figure_metrics[parameter] = {
            "exact_count": exact_count,
            "expected_count": parameter_expected,
            "recurrence_validated": recurrence_validated,
            "order": recurrence_order,
            "degree": recurrence_degree,
            "heldout_count": heldout_count,
            "heldout_zero_count": heldout_zero_count,
            "heldout_nonzero_count": heldout_nonzero_count,
            "certificate_passed": certificate_passed,
        }

    coverage_raw = recurrence.get("coverage_counts")
    coverage = coverage_raw if isinstance(coverage_raw, dict) else {}
    metrics = {
        "parameters": parameters,
        "n_values": all_indices,
        "actual_pair_count": len(pairs),
        "expected_pair_count": expected_pair_count,
        "pair_coverage_complete": len(pairs) == expected_pair_count,
        "exact_arithmetic_column": exact_arithmetic_column,
        "fitted_candidate_count": len(fitted),
        "heldout_residual_count": sum(
            item.get("heldout_count", 0) for item in figure_metrics.values()
        ),
        "heldout_zero_residual_count": sum(
            item.get("heldout_zero_count", 0) for item in figure_metrics.values()
        ),
        "heldout_nonzero_residual_count": sum(
            item.get("heldout_nonzero_count", 0) for item in figure_metrics.values()
        ),
        "parameters_with_validated_recurrence": [
            parameter
            for parameter, item in figure_metrics.items()
            if item.get("recurrence_validated") is True
        ],
        "parameters_without_validated_recurrence": [
            parameter
            for parameter, item in figure_metrics.items()
            if item.get("recurrence_validated") is not True
        ],
        "configuration_count": as_int(coverage.get("configuration_count")),
        "expected_configuration_count": as_int(
            coverage.get("expected_configuration_count")
        ),
        "search_order_bounds": order_bounds,
        "search_degree_bounds": degree_bounds,
        "common_validated_recurrence_found": as_bool(
            recurrence.get("common_validated_recurrence_found"), False
        ),
    }
    return rows, metrics, figure_metrics


def strip_lean_comments_and_strings(text: str) -> str:
    output: list[str] = []
    index = 0
    block_depth = 0
    line_comment = False
    in_string = False
    escaped = False
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""
        if line_comment:
            if char == "\n":
                line_comment = False
                output.append("\n")
            else:
                output.append(" ")
            index += 1
            continue
        if block_depth:
            if char == "/" and next_char == "-":
                block_depth += 1
                output.extend((" ", " "))
                index += 2
                continue
            if char == "-" and next_char == "/":
                block_depth -= 1
                output.extend((" ", " "))
                index += 2
                continue
            output.append("\n" if char == "\n" else " ")
            index += 1
            continue
        if in_string:
            if char == "\n":
                output.append("\n")
            else:
                output.append(" ")
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == "-" and next_char == "-":
            line_comment = True
            output.extend((" ", " "))
            index += 2
            continue
        if char == "/" and next_char == "-":
            block_depth = 1
            output.extend((" ", " "))
            index += 2
            continue
        if char == '"':
            in_string = True
            output.append(" ")
            index += 1
            continue
        output.append(char)
        index += 1
    return "".join(output)


MARKER_PATTERNS = {
    "sorry": re.compile(r"\bsorry\b"),
    "admit": re.compile(r"\badmit\b"),
    "placeholder": re.compile(r"\bplaceholder\b"),
    "axiom_declaration": re.compile(r"(?m)^\s*axiom\s+[A-Za-z_]"),
    "constant_declaration": re.compile(r"(?m)^\s*constant\s+[A-Za-z_]"),
    "unsafe": re.compile(r"\bunsafe\b"),
}


def marker_counts(clean_text: str) -> dict[str, int]:
    return {
        marker: len(pattern.findall(clean_text))
        for marker, pattern in MARKER_PATTERNS.items()
    }


def parse_lean_declarations(
    source_path: Path,
    clean_text: str,
) -> list[dict[str, Any]]:
    declaration_pattern = re.compile(
        r"^\s*(?:(?:noncomputable|unsafe|private|protected)\s+)*"
        r"(def|theorem|lemma|axiom|constant|opaque|abbrev)\s+"
        r"([A-Za-z_][A-Za-z0-9_'.]*)"
    )
    namespace_pattern = re.compile(r"^\s*namespace\s+([A-Za-z_][A-Za-z0-9_'.]*)")
    end_pattern = re.compile(r"^\s*end(?:\s+([A-Za-z_][A-Za-z0-9_'.]*))?\s*$")
    namespaces: list[str] = []
    declarations: list[dict[str, Any]] = []
    lines = clean_text.splitlines()
    for line_number, line in enumerate(lines, start=1):
        namespace_match = namespace_pattern.match(line)
        if namespace_match is not None:
            namespaces.append(namespace_match.group(1))
            continue
        end_match = end_pattern.match(line)
        if end_match is not None and namespaces:
            named_end = end_match.group(1)
            if named_end is None:
                namespaces.pop()
            else:
                while namespaces:
                    popped = namespaces.pop()
                    if popped == named_end or popped.endswith(f".{named_end}"):
                        break
            continue
        declaration_match = declaration_pattern.match(line)
        if declaration_match is None:
            continue
        kind, name = declaration_match.groups()
        if "." in name:
            full_name = name
        elif namespaces:
            full_name = ".".join([*namespaces, name])
        else:
            full_name = name
        declarations.append(
            {
                "name": name.split(".")[-1],
                "source_spelling": name,
                "full_name": full_name,
                "kind": kind,
                "source_file": source_path,
                "start_line": line_number,
            }
        )
    for index, declaration in enumerate(declarations):
        next_line = (
            declarations[index + 1].get("start_line", len(lines) + 1)
            if index + 1 < len(declarations)
            else len(lines) + 1
        )
        end_line = int(next_line) - 1
        declaration["end_line"] = end_line
        region = "\n".join(
            lines[int(declaration.get("start_line", 1)) - 1 : end_line]
        )
        declaration["marker_counts"] = marker_counts(region)
    return declarations


def build_lean_catalog(
    lean_files: list[Path],
) -> tuple[
    dict[str, list[dict[str, Any]]],
    dict[str, list[str]],
    list[dict[str, Any]],
]:
    catalog: dict[str, list[dict[str, Any]]] = defaultdict(list)
    base_to_full: dict[str, set[str]] = defaultdict(set)
    source_inventory: list[dict[str, Any]] = []
    for path in lean_files:
        try:
            raw_text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise RuntimeError(f"Could not read Lean source {path}: {exc}") from exc
        clean_text = strip_lean_comments_and_strings(raw_text)
        declarations = parse_lean_declarations(path, clean_text)
        counts = marker_counts(clean_text)
        imports = [
            match.group(1)
            for match in re.finditer(
                r"(?m)^\s*import\s+([A-Za-z_][A-Za-z0-9_'.]*)", clean_text
            )
        ]
        source_inventory.append(
            {
                "path": relative_to_project(path),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "declaration_count": len(declarations),
                "marker_counts": counts,
                "imports": imports,
            }
        )
        for declaration in declarations:
            full_name = str(declaration.get("full_name"))
            base_name = str(declaration.get("name"))
            catalog[full_name].append(declaration)
            base_to_full[base_name].add(full_name)
    return catalog, {key: sorted(value) for key, value in base_to_full.items()}, source_inventory


def manuscript_named_declarations(
    manuscript_files: list[Path],
    catalog: dict[str, list[dict[str, Any]]],
    base_to_full: dict[str, list[str]],
) -> tuple[list[str], dict[str, list[str]], list[str]]:
    identifier_pattern = re.compile(
        r"\b[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*\b"
    )
    declaration_pattern = re.compile(
        r"\b(?:noncomputable\s+)?(?:def|theorem|lemma)\s+"
        r"([A-Za-z_][A-Za-z0-9_'.]*)"
    )
    candidates: dict[str, set[str]] = defaultdict(set)
    unresolved_local_like: set[str] = set()
    for path in manuscript_files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise RuntimeError(f"Could not read manuscript source {path}: {exc}") from exc
        normalized = text.replace(r"\_", "_").replace(r"\#", "#")
        fragments = re.findall(r"\\texttt\{([^{}]*)\}", normalized, flags=re.DOTALL)
        fragments.extend(match.group(1) for match in declaration_pattern.finditer(normalized))
        for fragment in fragments:
            for token in identifier_pattern.findall(fragment):
                resolved: list[str] = []
                if token in catalog:
                    resolved = [token]
                else:
                    base = token.split(".")[-1]
                    full_names = base_to_full.get(base, [])
                    if len(full_names) == 1:
                        resolved = full_names
                    elif token.startswith("Oeis") and not full_names:
                        unresolved_local_like.add(token)
                for full_name in resolved:
                    candidates[full_name].add(relative_to_project(path))
    named = sorted(candidates)
    return named, {key: sorted(value) for key, value in candidates.items()}, sorted(unresolved_local_like)


AXIOM_DEPENDENCY_KEYS = {
    "axiom_dependencies",
    "axiom_dependency",
    "axioms_used",
    "declaration_axioms",
    "print_axioms_output",
    "axiom_dependency_status",
}


def walk_json_objects(payload: Any) -> Iterable[dict[str, Any]]:
    if isinstance(payload, dict):
        yield payload
        for value in payload.values():
            yield from walk_json_objects(value)
    elif isinstance(payload, list):
        for value in payload:
            yield from walk_json_objects(value)


def report_files() -> list[Path]:
    roots = [
        PROJECT_ROOT / "result_bundle",
        PROJECT_ROOT / "writing" / "result_bundle",
        PROJECT_ROOT / "writing" / "math_manuscript",
        PROJECT_ROOT / "writing" / "paper",
    ]
    candidates: list[Path] = []
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".json", ".txt", ".log", ".out", ".md"}:
                continue
            candidates.append(path)
    return sorted(set(candidates))


def names_in_report_object(obj: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    for key in (
        "full_name",
        "name",
        "declaration",
        "declaration_name",
        "target_theorem",
        "theorem",
    ):
        value = obj.get(key)
        if isinstance(value, str) and value.strip():
            names.add(value.strip())
    return names


def match_report_names(report_names: set[str], named: list[str]) -> set[str]:
    matched: set[str] = set()
    for declaration in named:
        base = declaration.split(".")[-1]
        for report_name in report_names:
            report_base = report_name.split(".")[-1]
            if report_name == declaration or report_base == base:
                matched.add(declaration)
    return matched


def parse_report_coverage(
    named: list[str],
    selected_sources: dict[str, Path],
    target_source_basename: str | None,
) -> dict[str, Any]:
    no_sorry_exact: dict[str, set[str]] = defaultdict(set)
    no_sorry_file: dict[str, set[str]] = defaultdict(set)
    axiom_dependencies: dict[str, set[str]] = defaultdict(set)
    compilation: dict[str, set[str]] = defaultdict(set)
    discovered_no_sorry_reports: set[str] = set()
    discovered_axiom_reports: set[str] = set()
    discovered_compilation_reports: set[str] = set()
    inspected_files: list[dict[str, Any]] = []

    for path in report_files():
        suffix = path.suffix.lower()
        text: str
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        relative = relative_to_project(path)
        payload: dict[str, Any] | None = None
        if suffix == ".json":
            try:
                raw_payload = json.loads(text)
                payload = raw_payload if isinstance(raw_payload, dict) else None
            except json.JSONDecodeError:
                payload = None
        file_relevant = False
        if payload is not None:
            for obj in walk_json_objects(payload):
                object_names = names_in_report_object(obj)
                matched = match_report_names(object_names, named)
                forbidden = obj.get("forbidden_placeholder_counts")
                has_sorry_evidence = (
                    "sorry_count" in obj
                    or (
                        isinstance(forbidden, dict)
                        and any(
                            key in forbidden
                            for key in ("sorry", "admit", "placeholder")
                        )
                    )
                )
                if has_sorry_evidence and matched:
                    for declaration in matched:
                        no_sorry_exact[declaration].add(relative)
                    discovered_no_sorry_reports.add(relative)
                    file_relevant = True
                axiom_keys = AXIOM_DEPENDENCY_KEYS.intersection(
                    str(key).lower() for key in obj
                )
                if axiom_keys and matched:
                    for declaration in matched:
                        axiom_dependencies[declaration].add(relative)
                    discovered_axiom_reports.add(relative)
                    file_relevant = True

            module_values = [
                payload.get("target_file"),
                payload.get("module"),
                payload.get("source_file"),
            ]
            module_basenames = {
                Path(value).name
                for value in module_values
                if isinstance(value, str) and value.strip()
            }
            forbidden_top = payload.get("forbidden_placeholder_counts")
            file_sorry_evidence = (
                "sorry_count" in payload
                or (
                    isinstance(forbidden_top, dict)
                    and any(
                        key in forbidden_top
                        for key in ("sorry", "admit", "placeholder")
                    )
                )
            )
            status = str(payload.get("status", "")).lower()
            returncode = as_int(payload.get("returncode"))
            passed = status in {"passed", "success", "verified", "lean_verified"} or (
                returncode == 0
            )
            if target_source_basename and target_source_basename in module_basenames:
                for declaration in named:
                    source = selected_sources.get(declaration)
                    if source is None or source.name != target_source_basename:
                        continue
                    if file_sorry_evidence:
                        no_sorry_file[declaration].add(relative)
                        discovered_no_sorry_reports.add(relative)
                    if passed:
                        compilation[declaration].add(relative)
                        discovered_compilation_reports.add(relative)
                file_relevant = file_relevant or file_sorry_evidence or passed

        lower_name = path.name.lower()
        looks_like_axiom_report = any(
            token in lower_name
            for token in ("axiom", "dependenc", "print_axioms")
        )
        looks_like_no_sorry_report = any(
            token in lower_name for token in ("no_sorry", "nosorry", "no-sorry")
        )
        if looks_like_axiom_report or "depends on axioms:" in text.lower():
            for declaration in named:
                variants = [declaration, declaration.split(".")[-1]]
                for variant in variants:
                    escaped = re.escape(variant)
                    print_pattern = re.compile(
                        rf"#print\s+axioms\s+{escaped}\b", re.IGNORECASE
                    )
                    dependency_pattern = re.compile(
                        rf"{escaped}.{{0,200}}(?:depends on axioms|axiom dependencies)",
                        re.IGNORECASE | re.DOTALL,
                    )
                    if print_pattern.search(text) or dependency_pattern.search(text):
                        axiom_dependencies[declaration].add(relative)
                        discovered_axiom_reports.add(relative)
                        file_relevant = True
                        break
        if looks_like_no_sorry_report:
            discovered_no_sorry_reports.add(relative)
            file_relevant = True
        if file_relevant:
            inspected_files.append(
                {
                    "path": relative,
                    "bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )

    return {
        "no_sorry_exact": {
            key: sorted(value) for key, value in no_sorry_exact.items()
        },
        "no_sorry_file": {
            key: sorted(value) for key, value in no_sorry_file.items()
        },
        "axiom_dependencies": {
            key: sorted(value) for key, value in axiom_dependencies.items()
        },
        "compilation": {key: sorted(value) for key, value in compilation.items()},
        "discovered_no_sorry_reports": sorted(discovered_no_sorry_reports),
        "discovered_axiom_dependency_reports": sorted(discovered_axiom_reports),
        "discovered_compilation_reports": sorted(discovered_compilation_reports),
        "relevant_report_files": inspected_files,
    }


def select_declaration_occurrence(
    occurrences: list[dict[str, Any]],
    target_source: Path | None,
) -> dict[str, Any]:
    if target_source is not None:
        for occurrence in occurrences:
            source = occurrence.get("source_file")
            if isinstance(source, Path) and source.resolve() == target_source.resolve():
                return occurrence
    return sorted(
        occurrences,
        key=lambda item: (
            str(item.get("source_file")),
            as_int(item.get("start_line"), 0) or 0,
        ),
    )[0]


def lean_audit_rows(
    named: list[str],
    mentions: dict[str, list[str]],
    catalog: dict[str, list[dict[str, Any]]],
    source_inventory: list[dict[str, Any]],
    target_source: Path | None,
    report_coverage: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    inventory_by_path = {
        str(item.get("path")): item for item in source_inventory if item.get("path")
    }
    selected_sources: dict[str, Path] = {}
    selected_occurrences: dict[str, dict[str, Any]] = {}
    for declaration in named:
        occurrences = catalog.get(declaration, [])
        if not occurrences:
            continue
        selected = select_declaration_occurrence(occurrences, target_source)
        source = selected.get("source_file")
        if isinstance(source, Path):
            selected_sources[declaration] = source
            selected_occurrences[declaration] = selected

    no_sorry_exact = report_coverage.get("no_sorry_exact", {})
    no_sorry_file = report_coverage.get("no_sorry_file", {})
    axiom_dependencies = report_coverage.get("axiom_dependencies", {})
    compilation = report_coverage.get("compilation", {})
    rows: list[dict[str, Any]] = []
    for declaration in named:
        occurrences = catalog.get(declaration, [])
        selected = selected_occurrences.get(declaration)
        if selected is None:
            rows.append(
                {
                    "declaration": declaration,
                    "declaration_kind": "unresolved",
                    "manuscript_sources": ";".join(mentions.get(declaration, [])),
                    "source_file": "",
                    "source_line": None,
                    "source_occurrence_count": 0,
                    "declaration_sorry_count": None,
                    "declaration_admit_count": None,
                    "declaration_placeholder_count": None,
                    "declaration_axiom_count": None,
                    "declaration_constant_count": None,
                    "declaration_unsafe_count": None,
                    "containing_source_sorry_count": None,
                    "containing_source_admit_count": None,
                    "containing_source_axiom_count": None,
                    "containing_source_constant_count": None,
                    "containing_source_unsafe_count": None,
                    "placeholder_scan_complete": False,
                    "placeholder_findings": "source declaration unresolved",
                    "no_sorry_report_covered": False,
                    "no_sorry_report_scope": "none",
                    "no_sorry_report_paths": "",
                    "axiom_dependency_report_covered": False,
                    "axiom_dependency_report_paths": "",
                    "compilation_report_covered": False,
                    "compilation_report_paths": "",
                    "audit_status": "unaudited_unresolved_declaration",
                }
            )
            continue
        source = selected.get("source_file")
        source_path = source if isinstance(source, Path) else None
        source_relative = relative_to_project(source_path) if source_path else ""
        declaration_counts = selected.get("marker_counts")
        declaration_marker_counts = (
            declaration_counts if isinstance(declaration_counts, dict) else {}
        )
        source_item = inventory_by_path.get(source_relative, {})
        source_counts_raw = source_item.get("marker_counts")
        source_counts = source_counts_raw if isinstance(source_counts_raw, dict) else {}
        direct_placeholder_count = sum(
            as_int(declaration_marker_counts.get(key), 0) or 0
            for key in ("sorry", "admit", "placeholder")
        )
        declaration_axiom_count = (
            (as_int(declaration_marker_counts.get("axiom_declaration"), 0) or 0)
            + (1 if selected.get("kind") == "axiom" else 0)
        )
        declaration_constant_count = (
            (as_int(declaration_marker_counts.get("constant_declaration"), 0) or 0)
            + (1 if selected.get("kind") == "constant" else 0)
        )
        declaration_unsafe_count = as_int(
            declaration_marker_counts.get("unsafe"), 0
        ) or 0
        placeholder_free = (
            direct_placeholder_count == 0
            and declaration_axiom_count == 0
            and declaration_constant_count == 0
        )
        exact_paths = (
            no_sorry_exact.get(declaration, [])
            if isinstance(no_sorry_exact, dict)
            else []
        )
        file_paths = (
            no_sorry_file.get(declaration, [])
            if isinstance(no_sorry_file, dict)
            else []
        )
        no_sorry_paths = sorted(set([*exact_paths, *file_paths]))
        if exact_paths and file_paths:
            no_sorry_scope = "declaration_and_target_file_report"
        elif exact_paths:
            no_sorry_scope = "declaration_report"
        elif file_paths:
            no_sorry_scope = "target_file_scan_report"
        else:
            no_sorry_scope = "none"
        axiom_paths = (
            axiom_dependencies.get(declaration, [])
            if isinstance(axiom_dependencies, dict)
            else []
        )
        compilation_paths = (
            compilation.get(declaration, [])
            if isinstance(compilation, dict)
            else []
        )
        placeholder_evidence_complete = bool(source_path) and placeholder_free
        axiom_evidence_complete = bool(axiom_paths)
        if placeholder_evidence_complete and axiom_evidence_complete:
            audit_status = "audited_placeholder_and_axiom_dependencies"
        elif compilation_paths:
            audit_status = "unaudited_compilation_record"
        else:
            audit_status = "unaudited_source_scan_only"
        finding_parts: list[str] = []
        if direct_placeholder_count:
            finding_parts.append(f"{direct_placeholder_count} placeholder marker(s)")
        if declaration_axiom_count:
            finding_parts.append(f"{declaration_axiom_count} axiom declaration(s)")
        if declaration_constant_count:
            finding_parts.append(f"{declaration_constant_count} constant declaration(s)")
        if declaration_unsafe_count:
            finding_parts.append(f"{declaration_unsafe_count} unsafe marker(s)")
        if not finding_parts:
            finding_parts.append("none in declaration body")
        rows.append(
            {
                "declaration": declaration,
                "declaration_kind": selected.get("kind"),
                "manuscript_sources": ";".join(mentions.get(declaration, [])),
                "source_file": source_relative,
                "source_line": selected.get("start_line"),
                "source_occurrence_count": len(occurrences),
                "declaration_sorry_count": as_int(
                    declaration_marker_counts.get("sorry"), 0
                ),
                "declaration_admit_count": as_int(
                    declaration_marker_counts.get("admit"), 0
                ),
                "declaration_placeholder_count": as_int(
                    declaration_marker_counts.get("placeholder"), 0
                ),
                "declaration_axiom_count": declaration_axiom_count,
                "declaration_constant_count": declaration_constant_count,
                "declaration_unsafe_count": declaration_unsafe_count,
                "containing_source_sorry_count": as_int(
                    source_counts.get("sorry"), 0
                ),
                "containing_source_admit_count": as_int(
                    source_counts.get("admit"), 0
                ),
                "containing_source_axiom_count": as_int(
                    source_counts.get("axiom_declaration"), 0
                ),
                "containing_source_constant_count": as_int(
                    source_counts.get("constant_declaration"), 0
                ),
                "containing_source_unsafe_count": as_int(
                    source_counts.get("unsafe"), 0
                ),
                "placeholder_scan_complete": bool(source_path),
                "placeholder_findings": "; ".join(finding_parts),
                "no_sorry_report_covered": bool(no_sorry_paths),
                "no_sorry_report_scope": no_sorry_scope,
                "no_sorry_report_paths": ";".join(no_sorry_paths),
                "axiom_dependency_report_covered": bool(axiom_paths),
                "axiom_dependency_report_paths": ";".join(axiom_paths),
                "compilation_report_covered": bool(compilation_paths),
                "compilation_report_paths": ";".join(compilation_paths),
                "audit_status": audit_status,
            }
        )

    named_count = len(rows)
    metrics = {
        "named_declaration_count": named_count,
        "resolved_declaration_count": sum(
            row.get("declaration_kind") != "unresolved" for row in rows
        ),
        "placeholder_scan_complete_count": sum(
            row.get("placeholder_scan_complete") is True for row in rows
        ),
        "placeholder_free_declaration_count": sum(
            row.get("placeholder_findings") == "none in declaration body"
            for row in rows
        ),
        "no_sorry_any_report_coverage_count": sum(
            row.get("no_sorry_report_covered") is True for row in rows
        ),
        "no_sorry_declaration_report_coverage_count": sum(
            "declaration" in str(row.get("no_sorry_report_scope"))
            for row in rows
        ),
        "axiom_dependency_report_coverage_count": sum(
            row.get("axiom_dependency_report_covered") is True for row in rows
        ),
        "compilation_report_coverage_count": sum(
            row.get("compilation_report_covered") is True for row in rows
        ),
        "fully_audited_declaration_count": sum(
            str(row.get("audit_status")).startswith("audited_") for row in rows
        ),
        "artifact_audit_complete": bool(rows)
        and all(str(row.get("audit_status")).startswith("audited_") for row in rows),
        "selected_sources": {
            declaration: relative_to_project(source)
            for declaration, source in sorted(selected_sources.items())
        },
    }
    return rows, metrics


def make_scope_figure(
    figure_metrics: dict[int, dict[str, Any]],
    output_path: Path,
    pyplot: Any,
    numpy_module: Any,
) -> None:
    parameters = sorted(figure_metrics)
    if not parameters:
        raise RuntimeError("No reciprocal-family parameters are available for the figure")
    values: list[list[float]] = [[], [], [], []]
    annotations: list[list[str]] = [[], [], [], []]
    for parameter in parameters:
        metrics = figure_metrics.get(parameter, {})
        exact_count = int(metrics.get("exact_count", 0))
        expected_count = int(metrics.get("expected_count", 0))
        exact_fraction = exact_count / expected_count if expected_count else 0.0
        recurrence_validated = metrics.get("recurrence_validated") is True
        heldout_count = int(metrics.get("heldout_count", 0))
        heldout_zero_count = int(metrics.get("heldout_zero_count", 0))
        heldout_fraction = heldout_zero_count / heldout_count if heldout_count else 0.0
        certificate_passed = metrics.get("certificate_passed") is True
        values[0].append(exact_fraction)
        values[1].append(1.0 if recurrence_validated else 0.0)
        values[2].append(heldout_fraction)
        values[3].append(1.0 if certificate_passed else 0.0)
        annotations[0].append(f"{exact_count}/{expected_count}")
        annotations[1].append(
            f"O{metrics.get('order')}/D{metrics.get('degree')}"
            if recurrence_validated
            else "none"
        )
        annotations[2].append(f"{heldout_zero_count}/{heldout_count}")
        annotations[3].append("passed" if certificate_passed else "not issued")

    matrix = numpy_module.asarray(values, dtype=float)
    figure, axis = pyplot.subplots(figsize=(9.2, 3.5), constrained_layout=True)
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Patch

    colormap = LinearSegmentedColormap.from_list(
        "scope_status", ["#C95C54", "#F1D7A4", "#26867A"]
    )
    axis.imshow(matrix, aspect="auto", cmap=colormap, vmin=0.0, vmax=1.0)
    axis.set_xticks(range(len(parameters)), [str(value) for value in parameters])
    axis.set_yticks(
        range(4),
        [
            "Exact grid coverage",
            "Bounded recurrence",
            "Held-out zero residuals",
            "Symbolic family certificate",
        ],
    )
    axis.set_xlabel("Reciprocal shift parameter r in 1/(k+r)")
    axis.set_title("Reciprocal-family scope: exact sweep versus theorem evidence")
    for row_index, row_annotations in enumerate(annotations):
        for column_index, annotation in enumerate(row_annotations):
            value = matrix[row_index, column_index]
            text_color = "white" if value < 0.18 or value > 0.82 else "#202020"
            axis.text(
                column_index,
                row_index,
                annotation,
                ha="center",
                va="center",
                fontsize=8.2,
                color=text_color,
                fontweight="semibold" if row_index in {1, 3} else "normal",
            )
    for boundary in range(len(parameters) + 1):
        axis.axvline(boundary - 0.5, color="white", linewidth=1.2)
    for boundary in range(5):
        axis.axhline(boundary - 0.5, color="white", linewidth=1.2)
    axis.legend(
        handles=[
            Patch(facecolor="#26867A", label="complete / passed"),
            Patch(facecolor="#C95C54", label="absent / failed"),
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.22),
        ncol=2,
        frameon=False,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(f".{output_path.stem}.tmp.png")
    figure.savefig(
        temporary,
        dpi=240,
        bbox_inches="tight",
        facecolor="white",
        format="png",
        metadata={"Software": "synthesize_remediation.py-compatible run.py"},
    )
    pyplot.close(figure)
    os.replace(temporary, output_path)


def fraction_text(numerator: int, denominator: int) -> str:
    return f"{numerator}/{denominator}" if denominator else "0/0"


def render_revision_packet(
    baseline_metrics: dict[str, Any],
    family_metrics: dict[str, Any],
    lean_metrics: dict[str, Any],
    source_inventory: list[dict[str, Any]],
    certificate: dict[str, Any],
    selected_positioning: str,
    artifact_wording_status: str,
    target_source: Path | None,
) -> str:
    baseline_zero = baseline_metrics.get("target_zero_residual_count")
    baseline_total = baseline_metrics.get("row_count")
    published_matches = baseline_metrics.get("published_matches")
    published_total = baseline_metrics.get("published_total")
    family_actual = family_metrics.get("actual_pair_count")
    family_expected = family_metrics.get("expected_pair_count")
    validated = family_metrics.get("parameters_with_validated_recurrence", [])
    not_validated = family_metrics.get("parameters_without_validated_recurrence", [])
    heldout_zero = family_metrics.get("heldout_zero_residual_count")
    heldout_total = family_metrics.get("heldout_residual_count")
    named_count = lean_metrics.get("named_declaration_count", 0)
    placeholder_free = lean_metrics.get("placeholder_free_declaration_count", 0)
    no_sorry_coverage = lean_metrics.get("no_sorry_any_report_coverage_count", 0)
    declaration_no_sorry = lean_metrics.get(
        "no_sorry_declaration_report_coverage_count", 0
    )
    axiom_coverage = lean_metrics.get("axiom_dependency_report_coverage_count", 0)
    audited_count = lean_metrics.get("fully_audited_declaration_count", 0)
    target_inventory = next(
        (
            item
            for item in source_inventory
            if target_source is not None
            and item.get("path") == relative_to_project(target_source)
        ),
        {},
    )
    raw_source_with_sorry = [
        item
        for item in source_inventory
        if as_int(nested_get(item, ("marker_counts", "sorry")), 0)
    ]
    certificate_status = str(
        nested_get(
            certificate,
            ("cleared_symbolic_identity", "status"),
            "unavailable",
        )
    )

    if selected_positioning == "broader_theorem_candidate":
        positioning_text = (
            "**Selected positioning: broader theorem candidate.** The symbolic "
            "zero-residual certificate, boundary checks, and admissibility checks all "
            "passed. State only the certified reciprocal-family identity and the exact "
            "domain recorded in `symbolic_certificate.json`."
        )
        claim_text = (
            "The symbolic certificate verifies the reciprocal-weight family on its "
            "recorded admissible domain, including the cleared identity and all "
            "boundary terms. The manuscript may promote that certified statement to "
            "theorem status, without extending beyond the recorded hypotheses."
        )
        family_label = "certificate-supported"
    else:
        positioning_text = (
            "**Selected positioning: specialized short note.** Keep the manuscript "
            "focused on the independently proved A357513 reduced-numerator result. "
            "Do not present the shifted reciprocal-family sweep as a theorem or as "
            "confirmatory evidence for a broader principle."
        )
        claim_text = (
            "For the reduced-numerator family at n=p−1, the note proves the prime "
            "classification stated in the manuscript and its eventual corollary. "
            f"Separately, S_r(n) was evaluated exactly for {family_actual} grid points. "
            f"Within the predeclared recurrence grid, only r={','.join(map(str, validated)) or 'none'} "
            "had a held-out-validated recurrence. The shifted-family sweep is "
            "descriptive and no theorem for symbolic r is claimed."
        )
        family_label = "descriptive only"

    if artifact_wording_status == "audited_formal_artifact":
        artifact_text = (
            f"The supplementary Lean artifact was audited for all {named_count} "
            "manuscript-named declarations: the placeholder evidence and "
            "declaration-level axiom-dependency reports are complete. The recorded "
            "compilation and audit reports support an assumption-audited artifact "
            "claim within their stated source and dependency boundary."
        )
    else:
        raw_note = ""
        if raw_source_with_sorry:
            raw_count = sum(
                as_int(nested_get(item, ("marker_counts", "sorry")), 0) or 0
                for item in raw_source_with_sorry
            )
            raw_note = (
                f" The separately bundled FormalConjectures/source-material file(s) "
                f"contain {raw_count} `sorry` marker(s); they are not imported by the "
                "assessed target module and are not treated as proof evidence."
            )
        artifact_text = (
            f"An existing report records successful compilation of the assessed Lean "
            f"target. A local lexical scan resolved {placeholder_free}/{named_count} "
            f"manuscript-named declarations without `sorry`, `admit`, added `axiom`/"
            f"`constant`, or placeholder markers in their declaration bodies. Existing "
            f"placeholder-scan reporting covers {no_sorry_coverage}/{named_count} "
            f"declarations at some level ({declaration_no_sorry}/{named_count} at "
            f"declaration level), but axiom-dependency output covers only "
            f"{axiom_coverage}/{named_count}. Therefore describe the supplement only "
            f"as an **unaudited compilation record**, not as an assumption-audited "
            f"formal verification.{raw_note}"
        )

    target_marker_counts = target_inventory.get("marker_counts", {})
    lines = [
        "# Paper revision packet",
        "",
        "## Selected positioning",
        "",
        positioning_text,
        "",
        "## Scope-qualified claim language",
        "",
        claim_text,
        "",
        f"Required label for the reciprocal-family sweep: **{family_label}**.",
        "",
        "## Paper-ready captions",
        "",
        "**Table — Exact reproduction and scope extension.** Exact-arithmetic "
        f"baseline checks reproduce the displayed target formula on "
        f"{baseline_zero}/{baseline_total} indices and the recorded published values "
        f"on {published_matches}/{published_total} available indices. The reciprocal "
        f"shift family covers {family_actual}/{family_expected} planned `(r,n)` pairs. "
        f"Recurrence order and degree are reported only for held-out-validated fits; "
        f"all other rows state the fixed search boundary and retain descriptive status.",
        "",
        "**Figure — Reciprocal-family scope.** Exact grid coverage, bounded-recurrence "
        "validation, exact held-out residuals, and symbolic-certificate status across "
        "the reciprocal shifts. Cell fractions count exact successes over recorded "
        "checks. `O4/D5` denotes order 4 and polynomial degree 5; `none` means no "
        "recurrence survived the predeclared order/degree search and holdout.",
        "",
        "**Table — Lean artifact audit.** One row is reported for every local Lean "
        f"declaration named by the current manuscript ({named_count} total). Source "
        "markers, existing placeholder-report coverage, compilation-report coverage, "
        "and declaration-level axiom-dependency coverage are separate fields. An "
        "artifact is labeled audited only if placeholder and axiom-dependency evidence "
        "are complete for every named declaration.",
        "",
        "## Artifact wording",
        "",
        artifact_text,
        "",
        "Target-source lexical marker totals: "
        f"`sorry={as_int(target_marker_counts.get('sorry'), 0)}`, "
        f"`admit={as_int(target_marker_counts.get('admit'), 0)}`, "
        f"`axiom declarations={as_int(target_marker_counts.get('axiom_declaration'), 0)}`, "
        f"`constant declarations={as_int(target_marker_counts.get('constant_declaration'), 0)}`, "
        f"`unsafe={as_int(target_marker_counts.get('unsafe'), 0)}`.",
        "",
        "## Reviewer-blocker resolution",
        "",
        "| Reviewer blocker | Quantitative evidence | Conservative resolution |",
        "|---|---|---|",
        "| Broader reusable scope | "
        f"{family_actual}/{family_expected} exact grid points; validated recurrence "
        f"parameters `{validated}`; nonvalidated parameters `{not_validated}`; "
        f"{heldout_zero}/{heldout_total} fitted-candidate held-out residuals are zero; "
        f"symbolic certificate status `{certificate_status}`. | Select the specialized "
        "short-note positioning and label the family sweep descriptive unless the full "
        "symbolic certificate passes. |",
        "| Lean assumption audit | "
        f"{placeholder_free}/{named_count} named declarations are locally "
        f"placeholder-free; existing no-sorry/placeholder-report coverage "
        f"{no_sorry_coverage}/{named_count}; axiom-dependency-report coverage "
        f"{axiom_coverage}/{named_count}; fully audited {audited_count}/{named_count}. | "
        "Use “unaudited compilation record” unless both evidence classes reach complete "
        "coverage. |",
        "",
        "## Claim guardrails",
        "",
        "- The exact finite sweep is descriptive, not confirmatory.",
        "- A bounded recurrence search cannot establish nonexistence outside its fixed "
        "order and degree grid.",
        "- A target-file marker scan is not an audit of imported axiom dependencies.",
        "- The recorded Lean compilation concerns the inequality-based corollary, not "
        "the manuscript's complete prime classification.",
        "",
    ]
    return "\n".join(lines)


def build_self_review_evidence(
    baseline_metrics: dict[str, Any],
    family_metrics: dict[str, Any],
    lean_metrics: dict[str, Any],
    selected_positioning: str,
    artifact_wording_status: str,
) -> dict[str, Any]:
    return {
        "schema_version": "a357513.remediation.self_review_evidence.v1",
        "generated_at_utc": utc_now(),
        "target_overall_score": 7.0,
        "target_score_achievement_claimed": False,
        "selected_positioning": selected_positioning,
        "positioning_selection_count": 1,
        "family_sweep_evidence_class": (
            "certificate_supported"
            if selected_positioning == "broader_theorem_candidate"
            else "descriptive"
        ),
        "artifact_wording_status": artifact_wording_status,
        "reviewer_blockers": [
            {
                "blocker_id": "broader_reusable_scope",
                "reviewer_request": (
                    "Develop a broader natural theorem or explicitly retarget as a "
                    "narrowly focused short note."
                ),
                "quantitative_evidence": {
                    "baseline_zero_residual_count": baseline_metrics.get(
                        "target_zero_residual_count"
                    ),
                    "baseline_evaluation_count": baseline_metrics.get("row_count"),
                    "family_pair_count": family_metrics.get("actual_pair_count"),
                    "expected_family_pair_count": family_metrics.get(
                        "expected_pair_count"
                    ),
                    "parameters_with_validated_recurrence": family_metrics.get(
                        "parameters_with_validated_recurrence"
                    ),
                    "parameters_without_validated_recurrence": family_metrics.get(
                        "parameters_without_validated_recurrence"
                    ),
                    "heldout_residual_count": family_metrics.get(
                        "heldout_residual_count"
                    ),
                    "heldout_zero_residual_count": family_metrics.get(
                        "heldout_zero_residual_count"
                    ),
                    "common_validated_recurrence_found": family_metrics.get(
                        "common_validated_recurrence_found"
                    ),
                },
                "resolution": selected_positioning,
                "resolution_status": "conservative_scope_decision_recorded",
                "confirmatory_claim_allowed": (
                    selected_positioning == "broader_theorem_candidate"
                ),
                "evidence_paths": [
                    "artifacts/remediation/table_scope_extension.csv",
                    "artifacts/remediation/figure_reciprocal_scope.png",
                ],
            },
            {
                "blocker_id": "lean_assumption_audit",
                "reviewer_request": (
                    "Add complete no-sorry and axiom-dependency reports or present the "
                    "artifact solely as an unaudited compilation record."
                ),
                "quantitative_evidence": {
                    "named_declaration_count": lean_metrics.get(
                        "named_declaration_count"
                    ),
                    "placeholder_scan_complete_count": lean_metrics.get(
                        "placeholder_scan_complete_count"
                    ),
                    "placeholder_free_declaration_count": lean_metrics.get(
                        "placeholder_free_declaration_count"
                    ),
                    "existing_no_sorry_report_coverage_count": lean_metrics.get(
                        "no_sorry_any_report_coverage_count"
                    ),
                    "declaration_level_no_sorry_report_coverage_count": lean_metrics.get(
                        "no_sorry_declaration_report_coverage_count"
                    ),
                    "axiom_dependency_report_coverage_count": lean_metrics.get(
                        "axiom_dependency_report_coverage_count"
                    ),
                    "fully_audited_declaration_count": lean_metrics.get(
                        "fully_audited_declaration_count"
                    ),
                },
                "resolution": artifact_wording_status,
                "resolution_status": "conservative_artifact_wording_recorded",
                "audited_artifact_claim_allowed": lean_metrics.get(
                    "artifact_audit_complete"
                ),
                "evidence_paths": [
                    "artifacts/remediation/table_lean_audit.csv",
                    "artifacts/remediation/paper_revision_packet.md",
                ],
            },
        ],
        "success_criteria": {
            "baseline_conditions_recorded": bool(
                baseline_metrics.get("baseline_condition_count")
            ),
            "all_family_pairs_recorded": family_metrics.get(
                "pair_coverage_complete"
            ),
            "every_named_declaration_has_audit_status": (
                lean_metrics.get("named_declaration_count")
                == lean_metrics.get("resolved_declaration_count")
            ),
            "exactly_one_positioning_selected": True,
            "descriptive_results_not_presented_as_confirmatory": (
                selected_positioning == "broader_theorem_candidate"
                or family_metrics.get("common_validated_recurrence_found") is False
            ),
            "audited_label_requires_complete_evidence": (
                artifact_wording_status == "audited_formal_artifact"
            )
            == bool(lean_metrics.get("artifact_audit_complete")),
        },
    }


def maybe_research_seed(
    task_2: Path,
    family_metrics: dict[str, Any],
    recurrence: dict[str, Any],
    selected_positioning: str,
) -> dict[str, Any] | None:
    validated = family_metrics.get("parameters_with_validated_recurrence")
    nonvalidated = family_metrics.get("parameters_without_validated_recurrence")
    counterexample = recurrence.get("first_exact_heldout_counterexample")
    genuine_pattern = (
        isinstance(validated, list)
        and len(validated) == 1
        and isinstance(nonvalidated, list)
        and len(nonvalidated) >= 2
        and isinstance(counterexample, dict)
        and as_bool(counterexample.get("is_zero"), True) is False
        and selected_positioning == "specialized_short_note"
    )
    if not genuine_pattern:
        return None
    upstream_seed_path = task_2 / "research_seed.json"
    seed: dict[str, Any]
    if upstream_seed_path.is_file():
        upstream_seed = load_json_object(upstream_seed_path)
        seed = deepcopy(upstream_seed)
    else:
        seed = {
            "title": (
                "The first reciprocal shift is recurrence-exceptional in the bounded "
                "Apéry-family sweep"
            ),
            "summary": (
                "Exactly one tested shift has a recurrence that survives the fixed "
                "held-out validation grid; all remaining tested shifts fail within the "
                "same predeclared bounds."
            ),
            "seed_type": "surprising_negative_result",
            "trigger": {},
            "follow_up_questions": [
                "Which cancellation is specific to the validated shift?",
                "What are the minimal recurrence degrees for the other shifts?",
                "Can creative telescoping explain the exceptional parameter?",
            ],
            "tags": [
                "Apery-kernel",
                "reciprocal-weights",
                "P-recursive",
                "creative-telescoping",
            ],
            "confidence": "high_within_predeclared_search_bounds",
        }
    seed["evidence_paths"] = [
        relative_to_task(
            task_2 / "artifacts" / "remediation" / "reciprocal_family_values.csv"
        ),
        relative_to_task(
            task_2 / "artifacts" / "remediation" / "recurrence_search.json"
        ),
        "artifacts/remediation/table_scope_extension.csv",
        "artifacts/remediation/figure_reciprocal_scope.png",
    ]
    trigger = seed.get("trigger")
    if not isinstance(trigger, dict):
        trigger = {}
    trigger["validated_parameters"] = validated
    trigger["nonvalidated_parameters"] = nonvalidated
    trigger["first_exact_counterexample"] = counterexample
    seed["trigger"] = trigger
    seed["synthesis_scope"] = (
        "The observation is a bounded-search research lead, not a nonexistence theorem."
    )
    return seed


def package_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for package in ("numpy", "pandas", "matplotlib"):
        try:
            versions[package] = importlib_metadata.version(package)
        except importlib_metadata.PackageNotFoundError:
            versions[package] = None
    return versions


def write_failure_results(
    started_at: str,
    exc: BaseException,
    versions: dict[str, str | None],
) -> None:
    payload = {
        "schema_version": "a357513.remediation.synthesis_results.v1",
        "status": "failed",
        "started_at_utc": started_at,
        "completed_at_utc": utc_now(),
        "task": "Paper-ready synthesis and artifact audit",
        "error": {
            "type": type(exc).__name__,
            "message": str(exc),
        },
        "runtime": {
            "python": sys.version,
            "script_path": str(SCRIPT_PATH),
            "project_root_derived_from_script": str(PROJECT_ROOT),
            "package_versions": versions,
        },
    }
    try:
        atomic_write_json(RESULTS_PATH, payload)
    except OSError:
        pass


def main() -> int:
    started_at = utc_now()
    configure_runtime_packages()
    versions = package_versions()
    warnings: list[str] = []
    safe_print("Starting paper-ready synthesis and artifact audit")
    try:
        try:
            import numpy as np
            import pandas as pd
            import matplotlib

            matplotlib.use("Agg")
            with py_warnings.catch_warnings():
                py_warnings.filterwarnings(
                    "ignore",
                    message="Unable to import Axes3D.*",
                    category=UserWarning,
                )
                import matplotlib.pyplot as plt
        except ImportError as exc:
            raise RuntimeError(
                "This task requires installed numpy, pandas, and matplotlib packages"
            ) from exc

        if not (PROJECT_ROOT / "result_bundle").is_dir():
            raise RuntimeError(
                "The deterministic project root derived from run.py does not contain "
                f"result_bundle: {PROJECT_ROOT}"
            )
        task_1 = sibling_task_dir(1)
        task_2 = sibling_task_dir(2)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        safe_print("Inspecting every upstream JSON and CSV schema")
        task_1_cache, task_1_inventory = discover_and_load_upstream(task_1, pd)
        task_2_cache, task_2_inventory = discover_and_load_upstream(task_2, pd)

        baseline_path = task_1 / "artifacts" / "remediation" / "baseline_values.csv"
        baseline_summary_path = (
            task_1 / "artifacts" / "remediation" / "baseline_summary.json"
        )
        kernel_spec_path = task_1 / "artifacts" / "remediation" / "kernel_spec.json"
        family_path = (
            task_2 / "artifacts" / "remediation" / "reciprocal_family_values.csv"
        )
        recurrence_path = (
            task_2 / "artifacts" / "remediation" / "recurrence_search.json"
        )
        certificate_path = (
            task_2 / "artifacts" / "remediation" / "symbolic_certificate.json"
        )
        scope_decision_path = (
            task_2 / "artifacts" / "remediation" / "scope_decision.json"
        )
        baseline = loaded_value(task_1_cache, baseline_path, pd.DataFrame)
        baseline_summary = loaded_value(task_1_cache, baseline_summary_path, dict)
        kernel_spec = loaded_value(task_1_cache, kernel_spec_path, dict)
        family = loaded_value(task_2_cache, family_path, pd.DataFrame)
        recurrence = loaded_value(task_2_cache, recurrence_path, dict)
        certificate = loaded_value(task_2_cache, certificate_path, dict)
        scope_decision = loaded_value(task_2_cache, scope_decision_path, dict)

        certificate_passed = all(
            (
                as_bool(certificate.get("symbolic_zero_residual_certificate"), False)
                is True,
                as_bool(certificate.get("exact_verification_status"), False) is True,
                as_bool(certificate.get("promotion_eligible"), False) is True,
                as_bool(
                    nested_get(
                        certificate, ("boundary_checks", "all_boundary_checks_pass")
                    ),
                    False,
                )
                is True,
                as_bool(
                    nested_get(
                        scope_decision,
                        ("promotion_checks", "all_admissible_parameter_conditions_verified"),
                    ),
                    False,
                )
                is True,
            )
        )
        selected_positioning = (
            "broader_theorem_candidate"
            if certificate_passed
            else "specialized_short_note"
        )
        upstream_outcome = scope_decision.get("outcome")
        if isinstance(upstream_outcome, str) and upstream_outcome != selected_positioning:
            warnings.append(
                "The upstream scope outcome conflicted with the strict certificate "
                f"promotion rule; this synthesis selected {selected_positioning!r}."
            )

        safe_print("Aggregating baseline and reciprocal-family evidence")
        baseline_rows, baseline_metrics = baseline_scope_rows(
            baseline, baseline_summary, kernel_spec, warnings
        )
        family_rows, family_metrics, figure_metrics = family_scope_rows(
            family, recurrence, certificate, certificate_passed
        )
        scope_rows = [*baseline_rows, *family_rows]
        scope_columns = [
            "condition_group",
            "condition_id",
            "parameter",
            "weight",
            "support",
            "n_min",
            "n_max",
            "exact_evaluation_count",
            "expected_coverage_count",
            "coverage_rate",
            "exact_reproduction_count",
            "exact_reproduction_total",
            "exact_reproduction_rate",
            "control_difference_count",
            "bounded_recurrence_status",
            "recurrence_order",
            "recurrence_degree",
            "recurrence_coefficient_count",
            "fitted_candidate_count",
            "heldout_residual_count",
            "heldout_zero_residual_count",
            "heldout_nonzero_residual_count",
            "heldout_status",
            "symbolic_certificate_status",
            "scope_label",
            "notes",
        ]
        scope_table = pd.DataFrame(scope_rows, columns=scope_columns)

        safe_print("Scanning local Lean sources and existing reports without invoking Lean")
        lean_bundle_dir = PROJECT_ROOT / "result_bundle" / "artifacts"
        lean_files = sorted(lean_bundle_dir.glob("*.lean"))
        if not lean_files:
            raise RuntimeError(f"No bundled Lean sources found in {lean_bundle_dir}")
        catalog, base_to_full, source_inventory = build_lean_catalog(lean_files)

        manuscript_dir = PROJECT_ROOT / "writing" / "paper"
        manuscript_files = sorted(manuscript_dir.rglob("*.tex"))
        if not manuscript_files:
            fallback_dir = (
                PROJECT_ROOT / "writing" / "math_manuscript" / "manuscript_build"
            )
            manuscript_files = sorted(fallback_dir.rglob("*.tex"))
            manuscript_dir = fallback_dir
        if not manuscript_files:
            raise RuntimeError("No current manuscript TeX sources were found")
        named, mentions, unresolved_local_like = manuscript_named_declarations(
            manuscript_files, catalog, base_to_full
        )
        if not named:
            raise RuntimeError(
                "No manuscript-named local Lean declarations could be resolved"
            )
        if unresolved_local_like:
            warnings.append(
                "Potential local Lean identifiers mentioned by the manuscript could "
                f"not be resolved: {unresolved_local_like}"
            )

        build_report_path = PROJECT_ROOT / "result_bundle" / "lean_build_report.json"
        build_report = (
            load_json_object(build_report_path)
            if build_report_path.is_file()
            else {}
        )
        target_basenames = [
            Path(value).name
            for value in (
                build_report.get("target_file"),
                build_report.get("module"),
            )
            if isinstance(value, str) and value.strip()
        ]
        target_source = next(
            (path for path in lean_files if path.name in target_basenames),
            None,
        )
        if target_source is None:
            target_source = next(
                (
                    path
                    for path in lean_files
                    if any(
                        declaration.endswith("general_supercongruence_source_statement")
                        and any(
                            occurrence.get("source_file") == path
                            for occurrence in occurrences
                        )
                        for declaration, occurrences in catalog.items()
                    )
                ),
                None,
            )
        target_source_basename = target_source.name if target_source else None

        selected_sources_for_reports: dict[str, Path] = {}
        for declaration in named:
            occurrences = catalog.get(declaration, [])
            if occurrences:
                selected = select_declaration_occurrence(occurrences, target_source)
                source = selected.get("source_file")
                if isinstance(source, Path):
                    selected_sources_for_reports[declaration] = source
        coverage = parse_report_coverage(
            named,
            selected_sources_for_reports,
            target_source_basename,
        )
        lean_rows, lean_metrics = lean_audit_rows(
            named,
            mentions,
            catalog,
            source_inventory,
            target_source,
            coverage,
        )
        lean_columns = [
            "declaration",
            "declaration_kind",
            "manuscript_sources",
            "source_file",
            "source_line",
            "source_occurrence_count",
            "declaration_sorry_count",
            "declaration_admit_count",
            "declaration_placeholder_count",
            "declaration_axiom_count",
            "declaration_constant_count",
            "declaration_unsafe_count",
            "containing_source_sorry_count",
            "containing_source_admit_count",
            "containing_source_axiom_count",
            "containing_source_constant_count",
            "containing_source_unsafe_count",
            "placeholder_scan_complete",
            "placeholder_findings",
            "no_sorry_report_covered",
            "no_sorry_report_scope",
            "no_sorry_report_paths",
            "axiom_dependency_report_covered",
            "axiom_dependency_report_paths",
            "compilation_report_covered",
            "compilation_report_paths",
            "audit_status",
        ]
        lean_table = pd.DataFrame(lean_rows, columns=lean_columns)
        artifact_wording_status = (
            "audited_formal_artifact"
            if lean_metrics.get("artifact_audit_complete") is True
            else "unaudited_compilation_record"
        )

        scope_table_path = OUTPUT_DIR / "table_scope_extension.csv"
        figure_path = OUTPUT_DIR / "figure_reciprocal_scope.png"
        lean_table_path = OUTPUT_DIR / "table_lean_audit.csv"
        revision_packet_path = OUTPUT_DIR / "paper_revision_packet.md"
        self_review_path = OUTPUT_DIR / "self_review_evidence.json"

        safe_print("Writing paper-ready tables and scope figure")
        atomic_write_csv(scope_table, scope_table_path)
        atomic_write_csv(lean_table, lean_table_path)
        make_scope_figure(figure_metrics, figure_path, plt, np)
        revision_packet = render_revision_packet(
            baseline_metrics,
            family_metrics,
            lean_metrics,
            source_inventory,
            certificate,
            selected_positioning,
            artifact_wording_status,
            target_source,
        )
        atomic_write_text(revision_packet_path, revision_packet)
        self_review = build_self_review_evidence(
            baseline_metrics,
            family_metrics,
            lean_metrics,
            selected_positioning,
            artifact_wording_status,
        )
        atomic_write_json(self_review_path, self_review)

        research_seed = maybe_research_seed(
            task_2, family_metrics, recurrence, selected_positioning
        )
        research_seed_path = TASK_DIR / "research_seed.json"
        if research_seed is not None:
            atomic_write_json(research_seed_path, research_seed)

        expected_scope_rows = baseline_metrics.get(
            "baseline_condition_count", 0
        ) + len(family_metrics.get("parameters", []))
        png_signature = figure_path.read_bytes()[:8]
        validations = {
            "scope_table_row_count": int(len(scope_table)),
            "expected_scope_table_row_count": expected_scope_rows,
            "all_baseline_conditions_in_scope_table": (
                int(
                    (
                        scope_table.loc[:, "condition_group"]
                        != "reciprocal_shift_family"
                    ).sum()
                )
                == baseline_metrics.get("baseline_condition_count")
            ),
            "all_family_conditions_in_scope_table": (
                int(
                    (
                        scope_table.loc[:, "condition_group"]
                        == "reciprocal_shift_family"
                    ).sum()
                )
                == len(family_metrics.get("parameters", []))
            ),
            "family_pair_coverage_complete": family_metrics.get(
                "pair_coverage_complete"
            ),
            "lean_table_row_count": int(len(lean_table)),
            "named_declaration_count": lean_metrics.get("named_declaration_count"),
            "every_named_declaration_has_audit_status": bool(lean_rows)
            and all(nonempty(row.get("audit_status")) for row in lean_rows),
            "figure_is_png": png_signature == b"\x89PNG\r\n\x1a\n",
            "revision_packet_nonempty": revision_packet_path.stat().st_size > 0,
            "self_review_blocker_count": len(
                self_review.get("reviewer_blockers", [])
            ),
            "exactly_one_positioning_selected": selected_positioning
            in {"broader_theorem_candidate", "specialized_short_note"},
            "artifact_wording_matches_audit_coverage": (
                artifact_wording_status == "audited_formal_artifact"
            )
            == bool(lean_metrics.get("artifact_audit_complete")),
        }
        critical_validations = [
            validations.get("all_baseline_conditions_in_scope_table"),
            validations.get("all_family_conditions_in_scope_table"),
            validations.get("family_pair_coverage_complete"),
            validations.get("every_named_declaration_has_audit_status"),
            validations.get("figure_is_png"),
            validations.get("revision_packet_nonempty"),
            validations.get("self_review_blocker_count") == 2,
            validations.get("artifact_wording_matches_audit_coverage"),
        ]
        if not all(value is True for value in critical_validations):
            raise RuntimeError(f"Output validation failed: {validations}")

        output_paths = [
            scope_table_path,
            figure_path,
            lean_table_path,
            revision_packet_path,
            self_review_path,
        ]
        if research_seed is not None:
            output_paths.append(research_seed_path)
        outputs = {
            relative_to_task(path): {
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in output_paths
        }

        results = {
            "schema_version": "a357513.remediation.synthesis_results.v1",
            "status": "success",
            "task": "Paper-ready synthesis and artifact audit",
            "started_at_utc": started_at,
            "completed_at_utc": utc_now(),
            "selected_positioning": selected_positioning,
            "positioning_selection_count": 1,
            "artifact_wording_status": artifact_wording_status,
            "scope_decision": {
                "symbolic_certificate_passed": certificate_passed,
                "upstream_outcome": upstream_outcome,
                "selected_outcome": selected_positioning,
                "family_sweep_label": (
                    "certificate_supported"
                    if certificate_passed
                    else "descriptive"
                ),
                "promotion_rule": (
                    "A broader reciprocal-family theorem is allowed only when the "
                    "symbolic zero residual, exact verification, boundary checks, "
                    "promotion eligibility, and admissible-parameter checks all pass."
                ),
            },
            "key_metrics": {
                "baseline_evaluation_count": baseline_metrics.get("row_count"),
                "baseline_zero_residual_count": baseline_metrics.get(
                    "target_zero_residual_count"
                ),
                "published_value_count": baseline_metrics.get("published_total"),
                "published_match_count": baseline_metrics.get("published_matches"),
                "local_lean_test_value_count": baseline_metrics.get(
                    "local_lean_values_expected"
                ),
                "local_lean_test_reproduction_count": baseline_metrics.get(
                    "local_lean_values_reproduced"
                ),
                "baseline_condition_count": baseline_metrics.get(
                    "baseline_condition_count"
                ),
                "reciprocal_parameter_count": len(
                    family_metrics.get("parameters", [])
                ),
                "family_value_count": family_metrics.get("actual_pair_count"),
                "expected_family_value_count": family_metrics.get(
                    "expected_pair_count"
                ),
                "recurrence_configuration_count": family_metrics.get(
                    "configuration_count"
                ),
                "fitted_candidate_count": family_metrics.get(
                    "fitted_candidate_count"
                ),
                "heldout_residual_count": family_metrics.get(
                    "heldout_residual_count"
                ),
                "heldout_zero_residual_count": family_metrics.get(
                    "heldout_zero_residual_count"
                ),
                "heldout_nonzero_residual_count": family_metrics.get(
                    "heldout_nonzero_residual_count"
                ),
                "parameters_with_validated_recurrence": family_metrics.get(
                    "parameters_with_validated_recurrence"
                ),
                "parameters_without_validated_recurrence": family_metrics.get(
                    "parameters_without_validated_recurrence"
                ),
                "common_validated_recurrence_found": family_metrics.get(
                    "common_validated_recurrence_found"
                ),
                "symbolic_zero_residual_certificate": certificate_passed,
                "named_lean_declaration_count": lean_metrics.get(
                    "named_declaration_count"
                ),
                "placeholder_free_named_declaration_count": lean_metrics.get(
                    "placeholder_free_declaration_count"
                ),
                "existing_no_sorry_report_coverage_count": lean_metrics.get(
                    "no_sorry_any_report_coverage_count"
                ),
                "declaration_level_no_sorry_report_coverage_count": lean_metrics.get(
                    "no_sorry_declaration_report_coverage_count"
                ),
                "axiom_dependency_report_coverage_count": lean_metrics.get(
                    "axiom_dependency_report_coverage_count"
                ),
                "fully_audited_declaration_count": lean_metrics.get(
                    "fully_audited_declaration_count"
                ),
                "artifact_audit_complete": lean_metrics.get(
                    "artifact_audit_complete"
                ),
            },
            "schema_inspection": {
                "upstream_task_01": task_1_inventory,
                "upstream_task_02": task_2_inventory,
                "selected_baseline_csv": inspect_csv_schema(baseline),
                "selected_family_csv": inspect_csv_schema(family),
                "selected_recurrence_json": inspect_json_schema(recurrence),
                "selected_certificate_json": inspect_json_schema(certificate),
            },
            "source_audit": {
                "manuscript_directory": relative_to_project(manuscript_dir),
                "manuscript_files": [
                    relative_to_project(path) for path in manuscript_files
                ],
                "named_declarations": named,
                "manuscript_mentions": mentions,
                "unresolved_local_like_identifiers": unresolved_local_like,
                "target_source": (
                    relative_to_project(target_source) if target_source else None
                ),
                "lean_source_inventory": source_inventory,
                "report_coverage": coverage,
            },
            "validation": validations,
            "outputs": outputs,
            "warnings": warnings,
            "runtime": {
                "python": sys.version,
                "script_path": str(SCRIPT_PATH),
                "task_directory": str(TASK_DIR),
                "project_root_derived_from_script": str(PROJECT_ROOT),
                "package_versions": versions,
                "external_lean_commands_invoked": False,
            },
        }
        if research_seed is not None:
            results["research_seed"] = research_seed
        atomic_write_json(RESULTS_PATH, results)

        safe_print(
            f"Wrote {relative_to_task(scope_table_path)} with {len(scope_table)} rows"
        )
        safe_print(
            f"Wrote {relative_to_task(lean_table_path)} for "
            f"{lean_metrics.get('named_declaration_count')} named declarations"
        )
        safe_print(f"Selected positioning: {selected_positioning}")
        safe_print(f"Artifact wording: {artifact_wording_status}")
        safe_print("Synthesis completed successfully")
        return 0
    except Exception as exc:
        write_failure_results(started_at, exc, versions)
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        if os.environ.get("ARA_DEBUG", "").strip().lower() in {"1", "true", "yes"}:
            safe_print(traceback.format_exc(), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())