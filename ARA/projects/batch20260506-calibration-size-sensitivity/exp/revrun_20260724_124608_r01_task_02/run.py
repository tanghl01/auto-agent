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

import gzip
import hashlib
import importlib.util
import inspect
import json
import math
import os
import re
import subprocess
import sys
import traceback
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence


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
        if getattr(exc, "errno", None) != 32:
            raise
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def _bootstrap_compatible_python() -> None:
    required = ("numpy", "pandas", "scipy", "sklearn")
    if all(importlib.util.find_spec(name) is not None for name in required):
        return
    if os.environ.get("ARA_TASK02_REEXECUTED") == "1":
        missing = [name for name in required if importlib.util.find_spec(name) is None]
        raise SystemExit(f"Required Python packages are unavailable: {', '.join(missing)}")
    candidates: list[Path] = []
    configured = os.environ.get("ARA_COMPATIBLE_PYTHON")
    if configured:
        candidates.append(Path(configured).expanduser())
    script_path = Path(__file__).resolve()
    for ancestor in (script_path.parent, *script_path.parents):
        candidates.append(ancestor / ".venv" / "bin" / "python")
        candidates.append(ancestor / ".ara_venv" / "bin" / "python")
    candidates.append(Path.home() / ".ara_venv" / "bin" / "python")
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate)
        if key in seen or not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        seen.add(key)
        check = subprocess.run(
            [
                str(candidate),
                "-c",
                "import numpy,pandas,scipy,sklearn",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if check.returncode == 0:
            env = dict(os.environ)
            env["ARA_TASK02_REEXECUTED"] = "1"
            os.execve(
                str(candidate),
                [str(candidate), str(script_path), *sys.argv[1:]],
                env,
            )
    missing = [name for name in required if importlib.util.find_spec(name) is None]
    raise SystemExit(
        "Required packages are unavailable for this interpreter and no compatible "
        f"local interpreter was found: {', '.join(missing)}"
    )


_bootstrap_compatible_python()

import importlib.metadata as importlib_metadata

import numpy as np
import pandas as pd
import scipy
from scipy.optimize import minimize
import sklearn
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.tree import DecisionTreeClassifier


SEED = 20260724
EPS = 1e-15
PARITY_TOLERANCE = 1e-6
CROSSFIT_REPEATS = 2
MAX_CROSSFIT_FOLDS = 5
DIAGONAL_STEPS = 40
DIAGONAL_LEARNING_RATE = 0.05
DIAGONAL_L2 = 1e-4
DIAGNOSTIC_BOOTSTRAPS = 200
TEST_BOOTSTRAPS = 30
OBJECTIVE_WEIGHTS = (0.25, 0.5, 0.75)
ACTIONS = ("raw", "temperature_scaled", "diagonal_calibrated")
ACTION_RANK = {name: index for index, name in enumerate(ACTIONS)}
CALIBRATOR_TO_ACTION = {
    "raw": "raw",
    "temperature_scaling": "temperature_scaled",
    "temperature_scaled": "temperature_scaled",
    "dirichlet_calibration": "diagonal_calibrated",
    "diagonal_calibrated": "diagonal_calibrated",
}
ACTION_TO_CALIBRATOR = {
    "raw": "raw",
    "temperature_scaled": "temperature_scaling",
    "diagonal_calibrated": "dirichlet_calibration",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def stable_seed(*parts: Any) -> int:
    payload = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") % (2**32 - 1)


def jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return jsonable(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, Path):
        return str(value)
    if pd.isna(value) if not isinstance(value, (str, bytes)) else False:
        return None
    return value


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(jsonable(payload), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(temporary, path)


def atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    frame.to_csv(temporary, index=False)
    os.replace(temporary, path)


def require_columns(frame: pd.DataFrame, required: Iterable[str], source: Path) -> None:
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        raise ValueError(f"{source} is missing required columns: {missing}")


def derive_paths() -> dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    project_root: Path | None = None
    for candidate in (task_dir, *task_dir.parents):
        if (candidate / "idea" / "metadata.json").is_file() and (candidate / "exp").is_dir():
            project_root = candidate
            break
    if project_root is None:
        raise RuntimeError("Could not derive the project root from run.py")
    match = re.fullmatch(r"(.+_r\d+)_task_02", task_dir.name)
    task01_dir: Path | None = None
    if match:
        candidate = task_dir.parent / f"{match.group(1)}_task_01"
        if (candidate / "remediation" / "task_01" / "canonical_cases.csv").is_file():
            task01_dir = candidate
    if task01_dir is None:
        candidates = sorted(
            task_dir.parent.glob("revrun_*_task_01"),
            key=lambda path: path.name,
            reverse=True,
        )
        for candidate in candidates:
            if (candidate / "remediation" / "task_01" / "canonical_cases.csv").is_file():
                task01_dir = candidate
                break
    if task01_dir is None:
        raise FileNotFoundError("Could not locate the completed revision task_01 directory")
    audit_dir = task01_dir / "remediation" / "task_01"
    return {
        "task_dir": task_dir,
        "project_root": project_root,
        "task01_dir": task01_dir,
        "audit_dir": audit_dir,
        "canonical": audit_dir / "canonical_cases.csv",
        "common_grid": audit_dir / "common_grid.csv",
        "family_map": audit_dir / "dataset_family_map.csv",
        "metrics_long": audit_dir / "metrics_long.csv",
        "split_audit": audit_dir / "split_independence_audit.csv",
        "feature_table": project_root / "exp" / "task_04" / "diagnostic_feature_table.csv",
        "output_dir": task_dir / "remediation" / "task_02",
        "results": task_dir / "results.json",
        "research_seed": task_dir / "research_seed.json",
    }


def package_metadata() -> dict[str, Any]:
    versions: dict[str, str | None] = {}
    for distribution in ("numpy", "pandas", "scipy", "scikit-learn"):
        try:
            versions[distribution] = importlib_metadata.version(distribution)
        except Exception:
            versions[distribution] = None
    signatures = {}
    for name, callable_obj in {
        "scipy.optimize.minimize": minimize,
        "sklearn.model_selection.StratifiedKFold": StratifiedKFold.__init__,
        "sklearn.model_selection.GroupKFold": GroupKFold.__init__,
        "sklearn.linear_model.LogisticRegression": LogisticRegression.__init__,
        "sklearn.tree.DecisionTreeClassifier": DecisionTreeClassifier.__init__,
        "sklearn.linear_model.Ridge": Ridge.__init__,
    }.items():
        try:
            signatures[name] = str(inspect.signature(callable_obj))
        except Exception as exc:
            signatures[name] = f"unavailable: {type(exc).__name__}: {exc}"
    return {
        "python": sys.version,
        "python_executable": sys.executable,
        "versions": versions,
        "api_signatures_inspected": signatures,
    }


def supported_kwargs(callable_obj: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
    try:
        parameters = inspect.signature(callable_obj).parameters
    except Exception:
        return kwargs
    if any(param.kind == inspect.Parameter.VAR_KEYWORD for param in parameters.values()):
        return kwargs
    return {key: value for key, value in kwargs.items() if key in parameters}


def normalize_probabilities(values: Any) -> np.ndarray:
    probs = np.asarray(values, dtype=np.float64)
    if probs.ndim != 2 or probs.shape[0] == 0 or probs.shape[1] < 2:
        raise ValueError(f"Invalid probability shape: {probs.shape}")
    probs = np.where(np.isfinite(probs) & (probs >= 0.0), probs, 0.0)
    totals = probs.sum(axis=1, keepdims=True)
    uniform = np.full_like(probs, 1.0 / probs.shape[1])
    return np.divide(probs, totals, out=uniform, where=totals > 0.0)


def softmax_scores(scores: np.ndarray) -> np.ndarray:
    scores = np.asarray(scores, dtype=np.float64)
    shifted = np.clip(scores - np.max(scores, axis=1, keepdims=True), -700.0, 700.0)
    exponentiated = np.exp(shifted)
    return exponentiated / exponentiated.sum(axis=1, keepdims=True)


def apply_temperature(probs: np.ndarray, temperature: float) -> np.ndarray:
    temperature = max(float(temperature), 1e-6)
    log_probs = np.log(np.clip(probs, EPS, 1.0))
    return softmax_scores(log_probs / temperature)


def apply_diagonal(probs: np.ndarray, scales: np.ndarray, bias: np.ndarray) -> np.ndarray:
    log_probs = np.log(np.clip(probs, EPS, 1.0))
    return softmax_scores(log_probs * np.asarray(scales) + np.asarray(bias))


def nll(y_true: np.ndarray, probs: np.ndarray) -> float:
    indices = np.arange(len(y_true))
    return float(np.mean(-np.log(np.clip(probs[indices, y_true], EPS, 1.0))))


def temperature_objective_gradient(
    log_temperature: float,
    y_true: np.ndarray,
    probs: np.ndarray,
) -> tuple[float, float]:
    temperature = math.exp(float(log_temperature))
    logits = np.log(np.clip(probs, EPS, 1.0)) / temperature
    calibrated = softmax_scores(logits)
    objective = nll(y_true, calibrated)
    targets = np.zeros_like(calibrated)
    targets[np.arange(len(y_true)), y_true] = 1.0
    gradient = float(np.mean(np.sum((calibrated - targets) * (-logits), axis=1)))
    return objective, gradient


def fit_temperature_legacy(
    y_true: np.ndarray,
    probs: np.ndarray,
) -> tuple[dict[str, Any], dict[str, Any]]:
    lo = math.log(0.05)
    hi = math.log(20.0)
    phi = (1.0 + 5.0**0.5) / 2.0
    invphi = 1.0 / phi
    x1 = hi - (hi - lo) * invphi
    x2 = lo + (hi - lo) * invphi
    f1 = nll(y_true, apply_temperature(probs, math.exp(x1)))
    f2 = nll(y_true, apply_temperature(probs, math.exp(x2)))
    iterations = 0
    for _ in range(48):
        if abs(hi - lo) < 1e-4:
            break
        if f1 <= f2:
            hi = x2
            x2 = x1
            f2 = f1
            x1 = hi - (hi - lo) * invphi
            f1 = nll(y_true, apply_temperature(probs, math.exp(x1)))
        else:
            lo = x1
            x1 = x2
            f1 = f2
            x2 = lo + (hi - lo) * invphi
            f2 = nll(y_true, apply_temperature(probs, math.exp(x2)))
        iterations += 1
    log_temperature = (lo + hi) / 2.0
    temperature = math.exp(log_temperature)
    final_objective, final_gradient = temperature_objective_gradient(
        log_temperature, y_true, probs
    )
    initial_objective, _ = temperature_objective_gradient(0.0, y_true, probs)
    params = {"temperature": temperature}
    record = {
        "start_id": 0,
        "start_json": json.dumps({"legacy_bounds": [0.05, 20.0]}, sort_keys=True),
        "optimizer": "legacy_golden_section",
        "objective_initial": initial_objective,
        "objective_final": final_objective,
        "iterations": iterations,
        "gradient_norm": abs(final_gradient),
        "optimizer_success": True,
        "exit_state": "interval_tolerance_reached",
        "selected_for_predictions": True,
        "parameters_json": json.dumps(params, sort_keys=True),
    }
    return params, record


def fit_temperature_multistart(
    y_true: np.ndarray,
    probs: np.ndarray,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    legacy_params, legacy_record = fit_temperature_legacy(y_true, probs)
    records = [legacy_record]
    for start_id, start_temperature in enumerate((0.5, 2.0), start=1):
        start = np.asarray([math.log(start_temperature)], dtype=np.float64)

        def objective(x: np.ndarray) -> tuple[float, np.ndarray]:
            value, gradient = temperature_objective_gradient(float(x[0]), y_true, probs)
            return value, np.asarray([gradient], dtype=np.float64)

        kwargs = {
            "fun": objective,
            "x0": start,
            "jac": True,
            "method": "L-BFGS-B",
            "bounds": [(math.log(0.05), math.log(20.0))],
            "options": {"maxiter": 200, "ftol": 1e-13, "gtol": 1e-10},
        }
        result = minimize(**supported_kwargs(minimize, kwargs))
        fitted_log_temperature = float(np.asarray(result.x).reshape(-1)[0])
        fitted_temperature = math.exp(fitted_log_temperature)
        final_objective, final_gradient = temperature_objective_gradient(
            fitted_log_temperature, y_true, probs
        )
        initial_objective, _ = temperature_objective_gradient(float(start[0]), y_true, probs)
        params = {"temperature": fitted_temperature}
        records.append(
            {
                "start_id": start_id,
                "start_json": json.dumps(
                    {"temperature": start_temperature}, sort_keys=True
                ),
                "optimizer": "scipy_L-BFGS-B",
                "objective_initial": initial_objective,
                "objective_final": final_objective,
                "iterations": int(getattr(result, "nit", 0)),
                "gradient_norm": abs(final_gradient),
                "optimizer_success": bool(getattr(result, "success", False)),
                "exit_state": str(getattr(result, "message", "")),
                "selected_for_predictions": False,
                "parameters_json": json.dumps(params, sort_keys=True),
            }
        )
    best = min(float(record["objective_final"]) for record in records)
    for record in records:
        record["best_objective_across_starts"] = best
        record["objective_gap_from_best"] = float(record["objective_final"]) - best
    return legacy_params, records


def diagonal_objective_gradient(
    y_true: np.ndarray,
    log_probs: np.ndarray,
    scales: np.ndarray,
    bias: np.ndarray,
) -> tuple[float, np.ndarray, np.ndarray]:
    calibrated = softmax_scores(log_probs * scales + bias)
    targets = np.zeros_like(calibrated)
    targets[np.arange(len(y_true)), y_true] = 1.0
    errors = calibrated - targets
    grad_bias = errors.mean(axis=0)
    grad_scales = (errors * log_probs).mean(axis=0) + DIAGONAL_L2 * (scales - 1.0)
    objective = nll(y_true, calibrated) + 0.5 * DIAGONAL_L2 * float(
        np.sum((scales - 1.0) ** 2)
    )
    return objective, grad_scales, grad_bias


def fit_diagonal_from_start(
    y_true: np.ndarray,
    probs: np.ndarray,
    scale_start: float,
    start_id: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    n_classes = probs.shape[1]
    scales = np.full(n_classes, scale_start, dtype=np.float64)
    bias = np.zeros(n_classes, dtype=np.float64)
    log_probs = np.log(np.clip(probs, EPS, 1.0))
    initial_objective, _, _ = diagonal_objective_gradient(
        y_true, log_probs, scales, bias
    )
    for _ in range(DIAGONAL_STEPS):
        _, grad_scales, grad_bias = diagonal_objective_gradient(
            y_true, log_probs, scales, bias
        )
        bias -= DIAGONAL_LEARNING_RATE * grad_bias
        scales -= DIAGONAL_LEARNING_RATE * grad_scales
    final_objective, grad_scales, grad_bias = diagonal_objective_gradient(
        y_true, log_probs, scales, bias
    )
    params = {
        "scales": scales.tolist(),
        "bias": bias.tolist(),
        "variant": "diagonal_softmax_log_probs",
    }
    record = {
        "start_id": start_id,
        "start_json": json.dumps(
            {"scales": scale_start, "bias": 0.0}, sort_keys=True
        ),
        "optimizer": "legacy_fixed_step_gradient_descent",
        "objective_initial": initial_objective,
        "objective_final": final_objective,
        "iterations": DIAGONAL_STEPS,
        "gradient_norm": float(
            np.linalg.norm(np.concatenate([grad_scales, grad_bias]))
        ),
        "optimizer_success": bool(
            np.isfinite(final_objective)
            and np.all(np.isfinite(scales))
            and np.all(np.isfinite(bias))
        ),
        "exit_state": "fixed_iteration_budget_reached",
        "selected_for_predictions": start_id == 0,
        "parameters_json": json.dumps(params, sort_keys=True),
    }
    return params, record


def fit_diagonal_multistart(
    y_true: np.ndarray,
    probs: np.ndarray,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    legacy_params: dict[str, Any] | None = None
    for start_id, scale_start in enumerate((1.0, 0.75, 1.25)):
        params, record = fit_diagonal_from_start(
            y_true, probs, scale_start, start_id
        )
        records.append(record)
        if start_id == 0:
            legacy_params = params
    if legacy_params is None:
        raise RuntimeError("Diagonal calibrator did not produce its legacy fit")
    best = min(float(record["objective_final"]) for record in records)
    for record in records:
        record["best_objective_across_starts"] = best
        record["objective_gap_from_best"] = float(record["objective_final"]) - best
    return legacy_params, records


def load_npz_probabilities(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    with np.load(path, allow_pickle=False) as payload:
        available = set(payload.files)
        if not {"y_true", "probabilities"}.issubset(available):
            raise ValueError(
                f"{path} lacks y_true/probabilities; available arrays are {sorted(available)}"
            )
        y_true = np.asarray(payload["y_true"], dtype=np.int64)
        probabilities = normalize_probabilities(payload["probabilities"])
        row_indices = (
            np.asarray(payload["row_indices"])
            if "row_indices" in available
            else None
        )
    if len(y_true) != len(probabilities):
        raise ValueError(f"Label/probability row mismatch in {path}")
    if y_true.min(initial=0) < 0 or y_true.max(initial=0) >= probabilities.shape[1]:
        raise ValueError(f"Labels are outside probability columns in {path}")
    return y_true, probabilities, row_indices


def load_stored_probabilities(path: Path) -> np.ndarray:
    if path.name.endswith(".json.gz"):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict) or "probabilities" not in payload:
            raise ValueError(f"{path} has no probabilities key")
        return np.asarray(payload["probabilities"], dtype=np.float64)
    if path.suffix == ".npz":
        with np.load(path, allow_pickle=False) as payload:
            if "probabilities" not in payload.files:
                raise ValueError(f"{path} has no probabilities array")
            return np.asarray(payload["probabilities"], dtype=np.float64)
    raise ValueError(f"Unsupported stored probability format: {path}")


def rank_average(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=np.float64)
    order = np.argsort(values, kind="stable")
    ranks = np.empty(len(values), dtype=np.float64)
    position = 0
    while position < len(order):
        end = position + 1
        while end < len(order) and values[order[end]] == values[order[position]]:
            end += 1
        ranks[order[position:end]] = (position + end - 1) / 2.0 + 1.0
        position = end
    return ranks


def correlation(x: np.ndarray, y: np.ndarray) -> float:
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    x_centered = x - x.mean()
    y_centered = y - y.mean()
    x_sum = float(np.sum(x_centered**2))
    y_sum = float(np.sum(y_centered**2))
    if x_sum <= 0.0 or y_sum <= 0.0:
        return 1.0 if x_sum <= 0.0 and y_sum <= 0.0 else 0.0
    return float(
        np.sum(x_centered * y_centered) / math.sqrt(x_sum * y_sum)
    )


def finite_sample_aurc(y_true: np.ndarray, probs: np.ndarray) -> tuple[float, float]:
    predictions = np.argmax(probs, axis=1)
    errors = (predictions != y_true).astype(np.float64)
    confidence = np.max(probs, axis=1)
    order = np.argsort(-confidence, kind="stable")
    ordered_errors = errors[order]
    prefix_risks = np.cumsum(ordered_errors) / np.arange(1, len(errors) + 1)
    aurc = float(prefix_risks.mean())
    error_count = int(errors.sum())
    oracle_errors = np.concatenate(
        [
            np.zeros(len(errors) - error_count, dtype=np.float64),
            np.ones(error_count, dtype=np.float64),
        ]
    )
    oracle = float(
        np.mean(np.cumsum(oracle_errors) / np.arange(1, len(errors) + 1))
    )
    return aurc, aurc - oracle


def fixed_coverage_risks(
    y_true: np.ndarray,
    probs: np.ndarray,
    coverages: Sequence[float],
) -> dict[str, float]:
    predictions = np.argmax(probs, axis=1)
    errors = (predictions != y_true).astype(np.float64)
    confidence = np.max(probs, axis=1)
    order = np.argsort(-confidence, kind="stable")
    ordered_errors = errors[order]
    output = {}
    for coverage in sorted(set(float(value) for value in coverages)):
        count = max(1, min(len(errors), int(math.ceil(coverage * len(errors)))))
        output[f"risk_at_cov_{coverage:.2f}"] = float(ordered_errors[:count].mean())
    return output


def probability_metrics(
    y_true: np.ndarray,
    probs: np.ndarray,
    coverages: Sequence[float] = (0.5, 0.8, 0.9),
) -> dict[str, float]:
    aurc, excess = finite_sample_aurc(y_true, probs)
    predictions = np.argmax(probs, axis=1)
    output = {
        "nll": nll(y_true, probs),
        "top1_error": float(np.mean(predictions != y_true)),
        "aurc": aurc,
        "excess_aurc": excess,
    }
    output.update(fixed_coverage_risks(y_true, probs, coverages))
    return output


def bootstrap_delta_statistics(
    differences: np.ndarray,
    seed: int,
    rounds: int = DIAGNOSTIC_BOOTSTRAPS,
) -> dict[str, float]:
    differences = np.asarray(differences, dtype=np.float64)
    if len(differences) == 0:
        return {}
    rng = np.random.default_rng(seed)
    samples = np.empty(rounds, dtype=np.float64)
    block = 50
    for start in range(0, rounds, block):
        stop = min(rounds, start + block)
        indices = rng.integers(0, len(differences), size=(stop - start, len(differences)))
        samples[start:stop] = differences[indices].mean(axis=1)
    return {
        "delta_nll_cal_observed": float(differences.mean()),
        "delta_nll_cal_boot_mean": float(samples.mean()),
        "delta_nll_cal_boot_std": float(samples.std(ddof=1)) if rounds > 1 else 0.0,
        "delta_nll_cal_boot_ci_lower": float(np.quantile(samples, 0.025)),
        "delta_nll_cal_boot_ci_upper": float(np.quantile(samples, 0.975)),
        "delta_nll_cal_boot_p_improve": float(np.mean(samples < 0.0)),
        "delta_nll_cal_boot_p_harm": float(np.mean(samples > 0.0)),
    }


def probe_diagnostics(
    y_true: np.ndarray,
    raw_probs: np.ndarray,
    calibrated_probs: np.ndarray,
    seed: int,
) -> dict[str, float]:
    raw_metrics = probability_metrics(y_true, raw_probs)
    calibrated_metrics = probability_metrics(y_true, calibrated_probs)
    raw_confidence = np.max(raw_probs, axis=1)
    calibrated_confidence = np.max(calibrated_probs, axis=1)
    raw_predictions = np.argmax(raw_probs, axis=1)
    calibrated_predictions = np.argmax(calibrated_probs, axis=1)
    raw_ranks = rank_average(-raw_confidence)
    calibrated_ranks = rank_average(-calibrated_confidence)
    denominator = max(1.0, len(y_true) - 1.0)
    rank_distortion = np.abs(raw_ranks - calibrated_ranks) / denominator
    top_count = max(1, int(math.ceil(0.1 * len(y_true))))
    raw_top = set(np.argsort(-raw_confidence, kind="stable")[:top_count].tolist())
    calibrated_top = set(
        np.argsort(-calibrated_confidence, kind="stable")[:top_count].tolist()
    )
    raw_losses = -np.log(
        np.clip(raw_probs[np.arange(len(y_true)), y_true], EPS, 1.0)
    )
    calibrated_losses = -np.log(
        np.clip(calibrated_probs[np.arange(len(y_true)), y_true], EPS, 1.0)
    )
    output = {
        "raw_cal_nll": raw_metrics["nll"],
        "raw_cal_aurc": raw_metrics["aurc"],
        "raw_cal_excess_aurc": raw_metrics["excess_aurc"],
        "raw_cal_top1_error": raw_metrics["top1_error"],
        "calibrated_cal_nll": calibrated_metrics["nll"],
        "calibrated_cal_aurc": calibrated_metrics["aurc"],
        "calibrated_cal_excess_aurc": calibrated_metrics["excess_aurc"],
        "calibrated_cal_top1_error": calibrated_metrics["top1_error"],
        "delta_nll_calibration": calibrated_metrics["nll"] - raw_metrics["nll"],
        "delta_aurc_calibration": calibrated_metrics["aurc"] - raw_metrics["aurc"],
        "delta_excess_aurc_calibration": (
            calibrated_metrics["excess_aurc"] - raw_metrics["excess_aurc"]
        ),
        "delta_top1_error_calibration": (
            calibrated_metrics["top1_error"] - raw_metrics["top1_error"]
        ),
        "confidence_spearman_raw_vs_cal": correlation(
            rank_average(raw_confidence), rank_average(calibrated_confidence)
        ),
        "confidence_pearson_raw_vs_cal": correlation(
            raw_confidence, calibrated_confidence
        ),
        "mean_abs_conf_shift": float(
            np.mean(np.abs(raw_confidence - calibrated_confidence))
        ),
        "median_abs_conf_shift": float(
            np.median(np.abs(raw_confidence - calibrated_confidence))
        ),
        "max_abs_conf_shift": float(
            np.max(np.abs(raw_confidence - calibrated_confidence))
        ),
        "mean_rank_distortion": float(rank_distortion.mean()),
        "median_rank_distortion": float(np.median(rank_distortion)),
        "top1_prediction_change_rate": float(
            np.mean(raw_predictions != calibrated_predictions)
        ),
        "top10_confidence_jaccard": (
            len(raw_top & calibrated_top) / len(raw_top | calibrated_top)
            if raw_top | calibrated_top
            else 1.0
        ),
    }
    for key, value in calibrated_metrics.items():
        if key.startswith("risk_at_cov_"):
            output[f"calibrated_cal_{key}"] = value
            output[f"delta_{key}_calibration"] = value - raw_metrics[key]
            output[f"raw_cal_{key}"] = raw_metrics[key]
    output.update(
        bootstrap_delta_statistics(
            calibrated_losses - raw_losses,
            seed,
        )
    )
    return output


def add_fit_context(
    records: list[dict[str, Any]],
    *,
    case: pd.Series,
    calibrator: str,
    fit_scope: str,
    repeat: int | None,
    fold: int | None,
    n_train: int,
    n_validation: int,
    n_splits: int | None,
) -> list[dict[str, Any]]:
    output = []
    for record in records:
        enriched = {
            "case_key": case["case_key"],
            "dataset": case["dataset"],
            "dataset_family": case["dataset_family"],
            "base_model": case["base_model"],
            "calibration_fraction": case["calibration_fraction"],
            "calibration_resample": case["calibration_resample"],
            "genuine_outer_split": case["genuine_outer_split"],
            "calibrator": calibrator,
            "action": CALIBRATOR_TO_ACTION[calibrator],
            "fit_scope": fit_scope,
            "repeat": repeat,
            "fold": fold,
            "n_train": n_train,
            "n_validation": n_validation,
            "n_splits": n_splits,
        }
        enriched.update(record)
        output.append(enriched)
    return output


def compare_parameter_metadata(action: str, fitted: dict[str, Any], stored_json: str) -> float:
    stored = json.loads(stored_json)
    if action == "temperature_scaled":
        return abs(float(fitted["temperature"]) - float(stored["temperature"]))
    fitted_values = np.concatenate(
        [np.asarray(fitted["scales"]), np.asarray(fitted["bias"])]
    )
    stored_values = np.concatenate(
        [np.asarray(stored["scales"]), np.asarray(stored["bias"])]
    )
    return float(np.max(np.abs(fitted_values - stored_values)))


def run_calibrator_diagnostics(
    canonical: pd.DataFrame,
    common_case_keys: set[str],
    existing_features: pd.DataFrame,
    project_root: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[dict[str, Any]]]:
    raw_cases = (
        canonical.loc[canonical["action"] == "raw"]
        .sort_values("case_key")
        .drop_duplicates("case_key")
        .reset_index(drop=True)
    )
    action_rows = canonical.set_index(["case_key", "action"], drop=False)
    feature_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    if not existing_features.empty:
        for _, row in existing_features.iterrows():
            action = CALIBRATOR_TO_ACTION.get(str(row.get("calibrator", "")))
            case_key = row.get("case_key")
            if action and isinstance(case_key, str):
                feature_lookup[(case_key, action)] = row.to_dict()
    crossfit_rows: list[dict[str, Any]] = []
    convergence_rows: list[dict[str, Any]] = []
    parity_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    total = len(raw_cases)
    for case_index, case in raw_cases.iterrows():
        if case_index == 0 or (case_index + 1) % 25 == 0 or case_index + 1 == total:
            safe_print(
                f"[calibrators] case {case_index + 1}/{total}: "
                f"{case['dataset']} {case['base_model']} "
                f"fraction={case['calibration_fraction']} "
                f"resample={case['calibration_resample']}"
            )
        try:
            calibration_path = project_root / str(
                case["calibration_probability_artifact"]
            )
            test_path = project_root / str(case["raw_test_probability_artifact"])
            y_cal, raw_cal, _ = load_npz_probabilities(calibration_path)
            y_test, raw_test, _ = load_npz_probabilities(test_path)
            if raw_cal.shape[1] != raw_test.shape[1]:
                raise ValueError("Calibration and test class counts differ")
            class_counts = np.bincount(y_cal, minlength=raw_cal.shape[1])
            positive_counts = class_counts[class_counts > 0]
            min_class_count = int(positive_counts.min()) if len(positive_counts) else 0
            full_fits: dict[str, dict[str, Any]] = {}
            full_predictions: dict[str, np.ndarray] = {}

            temperature_params, temperature_records = fit_temperature_multistart(
                y_cal, raw_cal
            )
            convergence_rows.extend(
                add_fit_context(
                    temperature_records,
                    case=case,
                    calibrator="temperature_scaling",
                    fit_scope="full_calibration",
                    repeat=None,
                    fold=None,
                    n_train=len(y_cal),
                    n_validation=0,
                    n_splits=None,
                )
            )
            full_fits["temperature_scaled"] = temperature_params
            full_predictions["temperature_scaled"] = apply_temperature(
                raw_test, temperature_params["temperature"]
            )

            diagonal_params, diagonal_records = fit_diagonal_multistart(y_cal, raw_cal)
            convergence_rows.extend(
                add_fit_context(
                    diagonal_records,
                    case=case,
                    calibrator="dirichlet_calibration",
                    fit_scope="full_calibration",
                    repeat=None,
                    fold=None,
                    n_train=len(y_cal),
                    n_validation=0,
                    n_splits=None,
                )
            )
            full_fits["diagonal_calibrated"] = diagonal_params
            full_predictions["diagonal_calibrated"] = apply_diagonal(
                raw_test,
                np.asarray(diagonal_params["scales"]),
                np.asarray(diagonal_params["bias"]),
            )

            parity_by_action: dict[str, bool] = {}
            for action in ACTIONS[1:]:
                action_row = action_rows.loc[(case["case_key"], action)]
                stored_path = project_root / str(
                    action_row["action_probability_artifact"]
                )
                stored_probs = load_stored_probabilities(stored_path)
                fitted_probs = full_predictions[action]
                if fitted_probs.shape != stored_probs.shape:
                    maximum = math.inf
                    mean_difference = math.inf
                else:
                    differences = np.abs(fitted_probs - stored_probs)
                    maximum = float(np.max(differences))
                    mean_difference = float(np.mean(differences))
                metadata_difference = compare_parameter_metadata(
                    action,
                    full_fits[action],
                    str(action_row["calibrator_parameters_json"]),
                )
                accepted = bool(maximum <= PARITY_TOLERANCE)
                parity_by_action[action] = accepted
                parity_rows.append(
                    {
                        "case_key": case["case_key"],
                        "dataset": case["dataset"],
                        "dataset_family": case["dataset_family"],
                        "base_model": case["base_model"],
                        "calibration_fraction": case["calibration_fraction"],
                        "calibration_resample": case["calibration_resample"],
                        "genuine_outer_split": case["genuine_outer_split"],
                        "action": action,
                        "calibrator": ACTION_TO_CALIBRATOR[action],
                        "stored_probability_artifact": str(
                            action_row["action_probability_artifact"]
                        ),
                        "n_probabilities_compared": (
                            int(stored_probs.size)
                            if fitted_probs.shape == stored_probs.shape
                            else 0
                        ),
                        "maximum_absolute_probability_difference": maximum,
                        "mean_absolute_probability_difference": mean_difference,
                        "maximum_absolute_parameter_difference": metadata_difference,
                        "tolerance": PARITY_TOLERANCE,
                        "within_tolerance": accepted,
                        "implementation_status": "accepted" if accepted else "rejected",
                        "rejection_reason": "" if accepted else "probability_parity_failure",
                    }
                )

            in_sample: dict[str, dict[str, float]] = {}
            in_sample["temperature_scaled"] = probe_diagnostics(
                y_cal,
                raw_cal,
                apply_temperature(raw_cal, temperature_params["temperature"]),
                stable_seed(case["case_key"], "full", "temperature"),
            )
            in_sample["diagonal_calibrated"] = probe_diagnostics(
                y_cal,
                raw_cal,
                apply_diagonal(
                    raw_cal,
                    np.asarray(diagonal_params["scales"]),
                    np.asarray(diagonal_params["bias"]),
                ),
                stable_seed(case["case_key"], "full", "diagonal"),
            )

            base_feasible = (
                len(y_cal) >= 2
                and len(positive_counts) >= 2
                and min_class_count >= 2
            )
            base_reason = ""
            if len(y_cal) < 2:
                base_reason = "fewer_than_two_calibration_examples"
            elif len(positive_counts) < 2:
                base_reason = "fewer_than_two_observed_classes"
            elif min_class_count < 2:
                base_reason = "smallest_observed_class_has_fewer_than_two_examples"
            n_splits = min(MAX_CROSSFIT_FOLDS, min_class_count) if base_feasible else 0

            for repeat in range(CROSSFIT_REPEATS):
                split_seed = stable_seed(SEED, case["case_key"], repeat)
                if base_feasible:
                    splitter_kwargs = supported_kwargs(
                        StratifiedKFold.__init__,
                        {
                            "n_splits": n_splits,
                            "shuffle": True,
                            "random_state": split_seed,
                        },
                    )
                    splitter = StratifiedKFold(**splitter_kwargs)
                    split_indices = list(
                        splitter.split(np.zeros((len(y_cal), 1)), y_cal)
                    )
                else:
                    split_indices = []

                for action in ACTIONS[1:]:
                    stored_row = feature_lookup.get((case["case_key"], action), {})
                    row: dict[str, Any] = {
                        "case_key": case["case_key"],
                        "dataset": case["dataset"],
                        "dataset_family": case["dataset_family"],
                        "base_model": case["base_model"],
                        "calibration_fraction": case["calibration_fraction"],
                        "calibration_resample": case["calibration_resample"],
                        "genuine_outer_split": case["genuine_outer_split"],
                        "action": action,
                        "calibrator": ACTION_TO_CALIBRATOR[action],
                        "repeat": repeat,
                        "in_common_grid": case["case_key"] in common_case_keys,
                        "n_calibration_examples": len(y_cal),
                        "n_classes": raw_cal.shape[1],
                        "n_observed_classes": len(positive_counts),
                        "minimum_observed_class_count": min_class_count,
                        "n_splits": n_splits,
                    }
                    for name, value in in_sample[action].items():
                        row[f"refit_in_sample_{name}"] = value
                        if name in stored_row:
                            row[f"stored_in_sample_{name}"] = stored_row.get(name)
                            stored_value = pd.to_numeric(
                                pd.Series([stored_row.get(name)]), errors="coerce"
                            ).iloc[0]
                            row[f"stored_minus_refit_{name}"] = (
                                float(stored_value) - float(value)
                                if pd.notna(stored_value)
                                else np.nan
                            )

                    feasible = base_feasible and parity_by_action.get(action, False)
                    reason = base_reason
                    if base_feasible and not parity_by_action.get(action, False):
                        reason = "full_refit_probability_parity_failed"
                    row["crossfit_feasible"] = feasible
                    row["infeasibility_reason"] = reason
                    if not feasible:
                        row["heldout_prediction_count"] = 0
                        row["heldout_count_min"] = 0
                        row["heldout_count_max"] = 0
                        row["every_example_held_out_exactly_once"] = False
                        crossfit_rows.append(row)
                        continue

                    oof = np.full_like(raw_cal, np.nan)
                    holdout_counts = np.zeros(len(y_cal), dtype=np.int64)
                    for fold, (train_indices, validation_indices) in enumerate(
                        split_indices
                    ):
                        y_train = y_cal[train_indices]
                        p_train = raw_cal[train_indices]
                        if action == "temperature_scaled":
                            params, fit_records = fit_temperature_multistart(
                                y_train, p_train
                            )
                            predicted = apply_temperature(
                                raw_cal[validation_indices],
                                params["temperature"],
                            )
                        else:
                            params, fit_records = fit_diagonal_multistart(
                                y_train, p_train
                            )
                            predicted = apply_diagonal(
                                raw_cal[validation_indices],
                                np.asarray(params["scales"]),
                                np.asarray(params["bias"]),
                            )
                        convergence_rows.extend(
                            add_fit_context(
                                fit_records,
                                case=case,
                                calibrator=ACTION_TO_CALIBRATOR[action],
                                fit_scope="crossfit",
                                repeat=repeat,
                                fold=fold,
                                n_train=len(train_indices),
                                n_validation=len(validation_indices),
                                n_splits=n_splits,
                            )
                        )
                        oof[validation_indices] = predicted
                        holdout_counts[validation_indices] += 1
                    complete = bool(
                        np.all(holdout_counts == 1) and np.all(np.isfinite(oof))
                    )
                    if not complete:
                        raise AssertionError(
                            f"Incomplete held-out predictions for {case['case_key']} "
                            f"{action} repeat={repeat}"
                        )
                    oof_diagnostics = probe_diagnostics(
                        y_cal,
                        raw_cal,
                        oof,
                        stable_seed(case["case_key"], action, repeat, "oof"),
                    )
                    row["heldout_prediction_count"] = int(
                        np.sum(holdout_counts > 0)
                    )
                    row["heldout_count_min"] = int(holdout_counts.min())
                    row["heldout_count_max"] = int(holdout_counts.max())
                    row["every_example_held_out_exactly_once"] = complete
                    for name, value in oof_diagnostics.items():
                        row[f"oof_{name}"] = value
                        in_value = in_sample[action].get(name)
                        row[f"oof_minus_in_sample_{name}"] = (
                            float(value) - float(in_value)
                            if in_value is not None
                            else np.nan
                        )
                    crossfit_rows.append(row)
        except Exception as exc:
            errors.append(
                {
                    "case_key": case.get("case_key"),
                    "stage": "calibrator_diagnostics",
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                }
            )
            for action in ACTIONS[1:]:
                parity_rows.append(
                    {
                        "case_key": case["case_key"],
                        "dataset": case["dataset"],
                        "dataset_family": case["dataset_family"],
                        "base_model": case["base_model"],
                        "calibration_fraction": case["calibration_fraction"],
                        "calibration_resample": case["calibration_resample"],
                        "genuine_outer_split": case["genuine_outer_split"],
                        "action": action,
                        "calibrator": ACTION_TO_CALIBRATOR[action],
                        "stored_probability_artifact": "",
                        "n_probabilities_compared": 0,
                        "maximum_absolute_probability_difference": np.nan,
                        "mean_absolute_probability_difference": np.nan,
                        "maximum_absolute_parameter_difference": np.nan,
                        "tolerance": PARITY_TOLERANCE,
                        "within_tolerance": False,
                        "implementation_status": "rejected",
                        "rejection_reason": f"{type(exc).__name__}: {exc}",
                    }
                )
                for repeat in range(CROSSFIT_REPEATS):
                    crossfit_rows.append(
                        {
                            "case_key": case["case_key"],
                            "dataset": case["dataset"],
                            "dataset_family": case["dataset_family"],
                            "base_model": case["base_model"],
                            "calibration_fraction": case["calibration_fraction"],
                            "calibration_resample": case["calibration_resample"],
                            "genuine_outer_split": case["genuine_outer_split"],
                            "action": action,
                            "calibrator": ACTION_TO_CALIBRATOR[action],
                            "repeat": repeat,
                            "in_common_grid": case["case_key"] in common_case_keys,
                            "crossfit_feasible": False,
                            "infeasibility_reason": f"load_or_fit_error: {type(exc).__name__}",
                            "heldout_prediction_count": 0,
                            "heldout_count_min": 0,
                            "heldout_count_max": 0,
                            "every_example_held_out_exactly_once": False,
                        }
                    )
    return (
        pd.DataFrame(crossfit_rows),
        pd.DataFrame(convergence_rows),
        pd.DataFrame(parity_rows),
        errors,
    )


def attach_case_keys_to_features(
    features: pd.DataFrame,
    canonical: pd.DataFrame,
) -> pd.DataFrame:
    required = [
        "dataset_slug",
        "model",
        "fraction",
        "resample",
        "calibrator",
    ]
    require_columns(features, required, Path("diagnostic_feature_table.csv"))
    base = (
        canonical.loc[canonical["action"] == "raw"]
        .drop_duplicates("case_key")
        .loc[
            :,
            [
                "case_key",
                "dataset",
                "dataset_family",
                "base_model",
                "calibration_fraction",
                "calibration_resample",
                "genuine_outer_split",
            ],
        ]
        .copy()
    )
    base["_fraction_key"] = base["calibration_fraction"].astype(float).round(10)
    features = features.copy()
    features["_fraction_key"] = pd.to_numeric(
        features["fraction"], errors="coerce"
    ).round(10)
    merged = features.merge(
        base,
        how="left",
        left_on=["dataset_slug", "model", "_fraction_key", "resample"],
        right_on=[
            "dataset",
            "base_model",
            "_fraction_key",
            "calibration_resample",
        ],
        suffixes=("_feature", "_canonical"),
        validate="many_to_one",
    )
    if merged["case_key"].isna().any():
        count = int(merged["case_key"].isna().sum())
        raise ValueError(f"Could not map {count} diagnostic rows to canonical case keys")
    merged["action"] = merged["calibrator"].map(CALIBRATOR_TO_ACTION)
    if merged["action"].isna().any():
        unknown = sorted(merged.loc[merged["action"].isna(), "calibrator"].unique())
        raise ValueError(f"Unknown calibrators in feature table: {unknown}")
    return merged.drop(columns=["_fraction_key"])


def build_policy_feature_rows(
    attached_features: pd.DataFrame,
    crossfit: pd.DataFrame,
    common_case_keys: set[str],
) -> tuple[pd.DataFrame, list[str], list[str], dict[str, list[str]]]:
    rows = attached_features.loc[
        attached_features["case_key"].isin(common_case_keys)
    ].copy()
    rows = rows.drop_duplicates(["case_key", "action"], keep="first")
    if len(rows) != 2 * len(common_case_keys):
        raise ValueError(
            "Expected exactly two calibrator feature rows for every common-grid case"
        )
    oof_columns = sorted(
        column
        for column in crossfit.columns
        if column.startswith("oof_")
        and pd.api.types.is_numeric_dtype(crossfit[column])
    )
    aggregate_columns = oof_columns + [
        column
        for column in ("crossfit_feasible", "n_splits")
        if column in crossfit.columns
    ]
    oof_aggregate = (
        crossfit.groupby(["case_key", "action"], as_index=False)[aggregate_columns]
        .mean(numeric_only=True)
    )
    rows = rows.merge(
        oof_aggregate,
        on=["case_key", "action"],
        how="left",
        suffixes=("", "_crossfit"),
        validate="one_to_one",
    )
    for oof_column in oof_columns:
        diagnostic = oof_column[len("oof_") :]
        if diagnostic in rows.columns:
            rows[diagnostic] = rows[oof_column]
        else:
            rows[diagnostic] = rows[oof_column]
    rows["crossfit_feasible"] = rows["crossfit_feasible"].fillna(0.0)
    rows["crossfit_n_splits"] = rows.get("n_splits", np.nan)

    raw_rows: list[dict[str, Any]] = []
    delta_prefixes = ("delta_",)
    identity_one = {
        "confidence_spearman_raw_vs_cal",
        "confidence_pearson_raw_vs_cal",
        "top10_confidence_jaccard",
    }
    zero_patterns = (
        "abs_conf_shift",
        "rank_distortion",
        "prediction_change_rate",
    )
    for case_key, group in rows.groupby("case_key", sort=False):
        template = group.iloc[0].to_dict()
        template["action"] = "raw"
        template["calibrator"] = "raw"
        template["crossfit_feasible"] = 1.0
        available = set(template)
        for column in list(available):
            if column.startswith(delta_prefixes):
                template[column] = 0.0
            elif column in identity_one:
                template[column] = 1.0
            elif any(pattern in column for pattern in zero_patterns):
                template[column] = 0.0
            elif column.startswith("calibrated_cal_"):
                raw_name = "raw_cal_" + column[len("calibrated_cal_") :]
                if raw_name in template:
                    template[column] = template.get(raw_name)
        raw_rows.append(template)
    feature_rows = pd.concat(
        [rows, pd.DataFrame(raw_rows)], ignore_index=True, sort=False
    )
    feature_rows = feature_rows.sort_values(
        ["case_key", "action"],
        key=lambda series: (
            series.map(ACTION_RANK)
            if series.name == "action"
            else series
        ),
        kind="stable",
    ).reset_index(drop=True)

    excluded_exact = {
        "case_key",
        "dataset",
        "dataset_family",
        "dataset_slug",
        "dataset_name",
        "task_id",
        "data_id",
        "fit_params_json",
        "class_counts_json",
        "oracle_best_nll",
        "oracle_best_aurc",
        "nll_help_on_test",
        "aurc_help_on_test",
        "harmed_test_nll",
        "harmed_test_aurc",
        "genuine_outer_split",
        "base_model",
        "calibration_fraction",
        "calibration_resample",
    }
    excluded_substrings = (
        "_test_",
        "help_on_test",
        "harmed_test",
        "oracle_best",
        "stored_in_sample",
        "refit_in_sample",
        "oof_minus_in_sample",
    )
    categorical_candidates = ["model", "calibrator", "task_type", "action"]
    categorical = [
        column for column in categorical_candidates if column in feature_rows.columns
    ]
    numeric: list[str] = []
    for column in feature_rows.columns:
        if (
            column in excluded_exact
            or column in categorical
            or column.startswith("oof_")
            or any(token in column for token in excluded_substrings)
        ):
            continue
        converted = pd.to_numeric(feature_rows[column], errors="coerce")
        nonmissing_original = feature_rows[column].notna().sum()
        if nonmissing_original and converted.notna().sum() / nonmissing_original >= 0.95:
            feature_rows[column] = converted
            numeric.append(column)
    numeric = sorted(set(numeric))
    categorical = sorted(set(categorical))
    postfit_patterns = (
        "calibrated_cal_",
        "delta_nll_cal",
        "delta_aurc_cal",
        "delta_excess_aurc",
        "delta_top1_error",
        "delta_risk_at_cov_",
        "confidence_",
        "abs_conf_shift",
        "rank_distortion",
        "prediction_change_rate",
        "top10_confidence",
        "crossfit_",
    )
    postfit_columns = sorted(
        column
        for column in numeric
        if any(pattern in column for pattern in postfit_patterns)
    )
    resample_columns = sorted(
        column
        for column in numeric
        if column == "resample" or "resample_identifier" in column
    )
    ablations = {
        "full": numeric,
        "remove_resample_identifiers": [
            column for column in numeric if column not in resample_columns
        ],
        "remove_postfit_diagnostics": [
            column for column in numeric if column not in postfit_columns
        ],
        "remove_resample_and_postfit": [
            column
            for column in numeric
            if column not in set(resample_columns) | set(postfit_columns)
        ],
    }
    return feature_rows, numeric, categorical, {
        "postfit": postfit_columns,
        "resample": resample_columns,
        **ablations,
    }


class FeatureEncoder:
    def __init__(self, numeric_columns: Sequence[str], categorical_columns: Sequence[str]):
        self.numeric_columns = list(numeric_columns)
        self.categorical_columns = list(categorical_columns)
        self.medians: np.ndarray | None = None
        self.means: np.ndarray | None = None
        self.scales: np.ndarray | None = None
        self.levels: dict[str, list[str]] = {}

    def fit(self, frame: pd.DataFrame) -> "FeatureEncoder":
        if self.numeric_columns:
            numeric = frame[self.numeric_columns].apply(
                pd.to_numeric, errors="coerce"
            ).to_numpy(dtype=np.float64)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=RuntimeWarning)
                medians = np.nanmedian(numeric, axis=0)
            medians = np.where(np.isfinite(medians), medians, 0.0)
            filled = np.where(np.isfinite(numeric), numeric, medians)
            means = filled.mean(axis=0)
            scales = filled.std(axis=0)
            scales = np.where(scales > 1e-12, scales, 1.0)
            self.medians = medians
            self.means = means
            self.scales = scales
        else:
            self.medians = np.empty(0)
            self.means = np.empty(0)
            self.scales = np.empty(0)
        self.levels = {
            column: sorted(
                {
                    str(value)
                    for value in frame[column].fillna("__MISSING__").tolist()
                }
            )
            for column in self.categorical_columns
        }
        return self

    def transform(self, frame: pd.DataFrame) -> np.ndarray:
        components: list[np.ndarray] = []
        if self.numeric_columns:
            numeric = frame[self.numeric_columns].apply(
                pd.to_numeric, errors="coerce"
            ).to_numpy(dtype=np.float64)
            missing = (~np.isfinite(numeric)).astype(np.float64)
            filled = np.where(np.isfinite(numeric), numeric, self.medians)
            standardized = (filled - self.means) / self.scales
            components.extend([standardized, missing])
        for column in self.categorical_columns:
            values = frame[column].fillna("__MISSING__").astype(str).to_numpy()
            levels = self.levels.get(column, [])
            if levels:
                components.append(
                    np.column_stack([(values == level).astype(float) for level in levels])
                )
        if not components:
            return np.ones((len(frame), 1), dtype=np.float64)
        return np.column_stack(components)

    def fit_transform(self, frame: pd.DataFrame) -> np.ndarray:
        return self.fit(frame).transform(frame)


def select_metric_rows(metrics: pd.DataFrame) -> tuple[pd.DataFrame, list[str], dict[str, str]]:
    require_columns(
        metrics,
        ["case_key", "action", "metric_name", "tie_variant", "value"],
        Path("metrics_long.csv"),
    )
    available_names = sorted(metrics["metric_name"].dropna().astype(str).unique())
    required = ["nll", "top1_error", "aurc", "excess_aurc"]
    missing = [name for name in required if name not in available_names]
    if missing:
        raise ValueError(f"Required policy outcome metrics are absent: {missing}")
    risk_names = sorted(
        name for name in available_names if name.startswith("risk_at_cov_")
    )
    selected_names = required + risk_names
    tie_choices: dict[str, str] = {}
    selected_parts = []
    preferred = ("invariant", "stable_exact", "legacy_stable", "stable_rounded")
    for name in selected_names:
        subset = metrics.loc[metrics["metric_name"] == name]
        variants = set(subset["tie_variant"].dropna().astype(str))
        choice = next(
            (variant for variant in preferred if variant in variants),
            sorted(variants)[0] if variants else "",
        )
        tie_choices[name] = choice
        selected_parts.append(subset.loc[subset["tie_variant"].astype(str) == choice])
    selected = pd.concat(selected_parts, ignore_index=True)
    return selected, risk_names, tie_choices


def build_action_metrics(
    metrics_long: pd.DataFrame,
    common_case_keys: set[str],
    case_metadata: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str], dict[str, str]]:
    selected, risk_names, tie_choices = select_metric_rows(metrics_long)
    selected = selected.loc[selected["case_key"].isin(common_case_keys)].copy()
    duplicate_mask = selected.duplicated(["case_key", "action", "metric_name"])
    if duplicate_mask.any():
        raise ValueError("Selected metric rows are not unique by case/action/metric")
    wide = (
        selected.pivot(
            index=["case_key", "action"],
            columns="metric_name",
            values="value",
        )
        .reset_index()
        .rename_axis(columns=None)
    )
    wide = wide.merge(
        case_metadata,
        on="case_key",
        how="left",
        suffixes=("", "_case"),
        validate="many_to_one",
    )
    counts = wide.groupby("case_key")["action"].nunique()
    if len(counts) != len(common_case_keys) or not (counts == len(ACTIONS)).all():
        raise ValueError("The common grid does not have all three actions for every case")
    for metric in ["nll", "top1_error", "aurc", "excess_aurc", *risk_names]:
        if metric not in wide.columns or wide[metric].isna().any():
            raise ValueError(f"Common-grid action metric is incomplete: {metric}")
    return wide, risk_names, tie_choices


def metric_lookup_from_frame(action_metrics: pd.DataFrame) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (str(row["case_key"]), str(row["action"])): row.to_dict()
        for _, row in action_metrics.iterrows()
    }


def oracle_regrets(
    cases: Sequence[str],
    lookup: dict[tuple[str, str], dict[str, Any]],
) -> dict[tuple[str, str], tuple[float, float]]:
    output = {}
    for case_key in cases:
        nll_values = [float(lookup[(case_key, action)]["nll"]) for action in ACTIONS]
        excess_values = [
            float(lookup[(case_key, action)]["excess_aurc"]) for action in ACTIONS
        ]
        best_nll = min(nll_values)
        best_excess = min(excess_values)
        for action, nll_value, excess_value in zip(
            ACTIONS, nll_values, excess_values
        ):
            output[(case_key, action)] = (
                nll_value - best_nll,
                excess_value - best_excess,
            )
    return output


def robust_scale(values: Sequence[float]) -> float:
    array = np.asarray(values, dtype=np.float64)
    scale = float(np.std(array))
    if not math.isfinite(scale) or scale <= 1e-12:
        scale = max(float(np.mean(np.abs(array))), 1e-12)
    return scale


def objective_scales(
    train_cases: Sequence[str],
    regrets: dict[tuple[str, str], tuple[float, float]],
) -> tuple[float, float]:
    nll_values = [
        regrets[(case_key, action)][0]
        for case_key in train_cases
        for action in ACTIONS
    ]
    excess_values = [
        regrets[(case_key, action)][1]
        for case_key in train_cases
        for action in ACTIONS
    ]
    return robust_scale(nll_values), robust_scale(excess_values)


def actual_objective(
    case_key: str,
    action: str,
    weight: float,
    scales: tuple[float, float],
    regrets: dict[tuple[str, str], tuple[float, float]],
) -> float:
    nll_regret, excess_regret = regrets[(case_key, action)]
    return (
        weight * nll_regret / scales[0]
        + (1.0 - weight) * excess_regret / scales[1]
    )


def build_validation_estimates(
    crossfit: pd.DataFrame,
    common_case_keys: set[str],
) -> tuple[
    dict[tuple[str, str], tuple[float, float]],
    dict[tuple[str, str], tuple[float, float]],
]:
    common = crossfit.loc[crossfit["case_key"].isin(common_case_keys)].copy()
    same: dict[tuple[str, str], tuple[float, float]] = {}
    cross: dict[tuple[str, str], tuple[float, float]] = {}
    for case_key, group in common.groupby("case_key", sort=False):
        representative = group.iloc[0]
        raw_same = (
            float(representative["refit_in_sample_raw_cal_nll"]),
            float(representative["refit_in_sample_raw_cal_excess_aurc"]),
        )
        same[(case_key, "raw")] = raw_same
        cross[(case_key, "raw")] = raw_same
        for action in ACTIONS[1:]:
            action_rows = group.loc[group["action"] == action]
            if action_rows.empty:
                continue
            first = action_rows.iloc[0]
            same[(case_key, action)] = (
                float(first["refit_in_sample_calibrated_cal_nll"]),
                float(first["refit_in_sample_calibrated_cal_excess_aurc"]),
            )
            feasible = bool(action_rows["crossfit_feasible"].fillna(False).all())
            if feasible:
                cross[(case_key, action)] = (
                    float(action_rows["oof_calibrated_cal_nll"].mean()),
                    float(action_rows["oof_calibrated_cal_excess_aurc"].mean()),
                )
            else:
                cross[(case_key, action)] = (math.nan, math.nan)
    return same, cross


def validation_regrets(
    estimates: dict[tuple[str, str], tuple[float, float]],
    cases: Sequence[str],
) -> dict[tuple[str, str], tuple[float, float]]:
    output = {}
    for case_key in cases:
        available = {
            action: estimates.get((case_key, action), (math.nan, math.nan))
            for action in ACTIONS
        }
        valid_nll = [value[0] for value in available.values() if math.isfinite(value[0])]
        valid_excess = [
            value[1] for value in available.values() if math.isfinite(value[1])
        ]
        if not valid_nll or not valid_excess:
            raise ValueError(f"No validation estimates for case {case_key}")
        best_nll = min(valid_nll)
        best_excess = min(valid_excess)
        for action, (nll_value, excess_value) in available.items():
            output[(case_key, action)] = (
                nll_value - best_nll if math.isfinite(nll_value) else math.inf,
                excess_value - best_excess
                if math.isfinite(excess_value)
                else math.inf,
            )
    return output


def choose_validation_action(
    case_key: str,
    weight: float,
    scales: tuple[float, float],
    regrets: dict[tuple[str, str], tuple[float, float]],
) -> tuple[str, float]:
    scored = []
    for action in ACTIONS:
        nll_regret, excess_regret = regrets[(case_key, action)]
        score = (
            weight * nll_regret / scales[0]
            + (1.0 - weight) * excess_regret / scales[1]
        )
        scored.append((score, ACTION_RANK[action], action))
    score, _, action = min(scored)
    return action, float(score)


def make_group_folds(
    case_metadata: pd.DataFrame,
) -> tuple[
    dict[str, list[tuple[set[str], set[str]]]],
    pd.DataFrame,
]:
    families = sorted(case_metadata["dataset_family"].unique())
    if len(families) < 3:
        raise ValueError("At least three dataset families are required for nested validation")
    splits: dict[str, list[tuple[set[str], set[str]]]] = {}
    manifest_rows = []
    for holdout in families:
        outer_train = case_metadata.loc[
            case_metadata["dataset_family"] != holdout
        ].reset_index(drop=True)
        outer_holdout = case_metadata.loc[
            case_metadata["dataset_family"] == holdout
        ]
        train_families = set(outer_train["dataset_family"])
        holdout_families = {holdout}
        n_inner = min(5, len(train_families))
        splitter = GroupKFold(
            **supported_kwargs(GroupKFold.__init__, {"n_splits": n_inner})
        )
        inner_splits: list[tuple[set[str], set[str]]] = []
        for inner_fold, (train_indices, validation_indices) in enumerate(
            splitter.split(
                np.zeros((len(outer_train), 1)),
                groups=outer_train["dataset_family"].to_numpy(),
            )
        ):
            inner_train_families = set(
                outer_train.iloc[train_indices]["dataset_family"]
            )
            validation_families = set(
                outer_train.iloc[validation_indices]["dataset_family"]
            )
            if (
                inner_train_families & validation_families
                or inner_train_families & holdout_families
                or validation_families & holdout_families
            ):
                raise AssertionError("Train, validation, and held-out families overlap")
            if inner_train_families | validation_families != train_families:
                raise AssertionError("Inner folds do not cover the outer training families")
            inner_splits.append((inner_train_families, validation_families))
            for role, role_families in (
                ("inner_train", inner_train_families),
                ("inner_validation", validation_families),
                ("outer_holdout", holdout_families),
            ):
                for family in sorted(role_families):
                    family_rows = case_metadata.loc[
                        case_metadata["dataset_family"] == family
                    ]
                    manifest_rows.append(
                        {
                            "outer_fold": f"holdout_{holdout}",
                            "heldout_family": holdout,
                            "inner_fold": inner_fold,
                            "dataset_family": family,
                            "role": role,
                            "n_cases": len(family_rows),
                            "datasets_json": json.dumps(
                                sorted(family_rows["dataset"].unique())
                            ),
                            "family_sets_pairwise_disjoint": True,
                        }
                    )
        splits[holdout] = inner_splits
    return splits, pd.DataFrame(manifest_rows)


def estimator_probability(model: Any, x: np.ndarray) -> np.ndarray:
    probabilities = model.predict_proba(x)
    classes = list(getattr(model, "classes_", []))
    if 1 in classes:
        return np.asarray(probabilities[:, classes.index(1)], dtype=np.float64)
    if classes == [0] or classes == [0.0]:
        return np.zeros(len(x), dtype=np.float64)
    if classes == [1] or classes == [1.0]:
        return np.ones(len(x), dtype=np.float64)
    return np.asarray(model.predict(x), dtype=np.float64)


def choose_from_candidate_probabilities(
    candidate_rows: pd.DataFrame,
    probabilities: np.ndarray,
    threshold: float,
) -> dict[str, tuple[str, float]]:
    result: dict[str, tuple[str, float]] = {}
    working = candidate_rows.loc[:, ["case_key", "action"]].copy()
    working["_probability"] = probabilities
    for case_key, group in working.groupby("case_key", sort=False):
        candidates = sorted(
            (
                (-float(row["_probability"]), ACTION_RANK[str(row["action"])], str(row["action"]))
                for _, row in group.iterrows()
            )
        )
        best_probability = -candidates[0][0]
        action = candidates[0][2] if best_probability >= threshold else "raw"
        result[str(case_key)] = (action, best_probability)
    return result


def fit_binary_policy(
    kind: str,
    train_rows: pd.DataFrame,
    train_labels: np.ndarray,
    predict_rows: pd.DataFrame,
    numeric_columns: Sequence[str],
    categorical_columns: Sequence[str],
    hyperparameters: dict[str, Any],
) -> np.ndarray:
    if len(np.unique(train_labels)) < 2:
        return np.full(len(predict_rows), float(train_labels[0]) if len(train_labels) else 0.0)
    encoder = FeatureEncoder(numeric_columns, categorical_columns)
    x_train = encoder.fit_transform(train_rows)
    x_predict = encoder.transform(predict_rows)
    if kind == "logistic_policy":
        kwargs = {
            "C": float(hyperparameters["C"]),
            "max_iter": 2000,
            "class_weight": "balanced",
            "random_state": SEED,
            "solver": "liblinear",
        }
        model = LogisticRegression(
            **supported_kwargs(LogisticRegression.__init__, kwargs)
        )
    elif kind == "tree_policy":
        kwargs = {
            "max_depth": int(hyperparameters["max_depth"]),
            "min_samples_leaf": int(hyperparameters["min_samples_leaf"]),
            "class_weight": "balanced",
            "random_state": SEED,
        }
        model = DecisionTreeClassifier(
            **supported_kwargs(DecisionTreeClassifier.__init__, kwargs)
        )
    else:
        raise ValueError(f"Unknown binary policy kind: {kind}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(x_train, train_labels)
    return estimator_probability(model, x_predict)


def tune_binary_policy(
    kind: str,
    feature_rows: pd.DataFrame,
    outer_train_cases: set[str],
    heldout_cases: set[str],
    inner_splits: list[tuple[set[str], set[str]]],
    numeric_columns: Sequence[str],
    categorical_columns: Sequence[str],
    weight: float,
    scales: tuple[float, float],
    regrets: dict[tuple[str, str], tuple[float, float]],
) -> tuple[dict[str, tuple[str, float]], dict[str, Any], float]:
    if kind == "logistic_policy":
        parameter_grid = [{"C": value} for value in (0.1, 1.0, 10.0)]
    else:
        parameter_grid = [
            {"max_depth": depth, "min_samples_leaf": leaf}
            for depth, leaf in ((2, 5), (3, 10), (5, 10))
        ]
    thresholds = (0.4, 0.5, 0.6)
    candidate_rows = feature_rows.loc[
        feature_rows["action"].isin(ACTIONS[1:])
    ].copy()
    best: tuple[float, str, dict[str, Any], float] | None = None
    for parameters in parameter_grid:
        fold_predictions: dict[str, tuple[float, str]] = {}
        for inner_train_families, validation_families in inner_splits:
            train = candidate_rows.loc[
                candidate_rows["case_key"].isin(outer_train_cases)
                & candidate_rows["dataset_family"].isin(inner_train_families)
            ]
            validation = candidate_rows.loc[
                candidate_rows["case_key"].isin(outer_train_cases)
                & candidate_rows["dataset_family"].isin(validation_families)
            ]
            train_labels = np.asarray(
                [
                    int(
                        actual_objective(
                            str(row["case_key"]),
                            str(row["action"]),
                            weight,
                            scales,
                            regrets,
                        )
                        + 1e-15
                        < actual_objective(
                            str(row["case_key"]),
                            "raw",
                            weight,
                            scales,
                            regrets,
                        )
                    )
                    for _, row in train.iterrows()
                ],
                dtype=np.int64,
            )
            probabilities = fit_binary_policy(
                kind,
                train,
                train_labels,
                validation,
                numeric_columns,
                categorical_columns,
                parameters,
            )
            for case_key, (action, probability) in choose_from_candidate_probabilities(
                validation, probabilities, 0.0
            ).items():
                fold_predictions[case_key] = (probability, action)
        if set(fold_predictions) != outer_train_cases:
            missing = sorted(outer_train_cases - set(fold_predictions))
            raise AssertionError(
                f"Inner validation predictions missing {len(missing)} cases"
            )
        for threshold in thresholds:
            scores = []
            for case_key in sorted(outer_train_cases):
                probability, candidate_action = fold_predictions[case_key]
                action = candidate_action if probability >= threshold else "raw"
                scores.append(
                    actual_objective(case_key, action, weight, scales, regrets)
                )
            score = float(np.mean(scores))
            key = (
                score,
                json.dumps(parameters, sort_keys=True),
                parameters,
                threshold,
            )
            if best is None or key[:2] < best[:2]:
                best = key
    if best is None:
        raise RuntimeError(f"No hyperparameter was evaluated for {kind}")
    best_score, _, best_parameters, best_threshold = best
    final_train = candidate_rows.loc[
        candidate_rows["case_key"].isin(outer_train_cases)
    ]
    final_test = candidate_rows.loc[candidate_rows["case_key"].isin(heldout_cases)]
    final_labels = np.asarray(
        [
            int(
                actual_objective(
                    str(row["case_key"]),
                    str(row["action"]),
                    weight,
                    scales,
                    regrets,
                )
                + 1e-15
                < actual_objective(
                    str(row["case_key"]),
                    "raw",
                    weight,
                    scales,
                    regrets,
                )
            )
            for _, row in final_train.iterrows()
        ],
        dtype=np.int64,
    )
    final_probabilities = fit_binary_policy(
        kind,
        final_train,
        final_labels,
        final_test,
        numeric_columns,
        categorical_columns,
        best_parameters,
    )
    selections = choose_from_candidate_probabilities(
        final_test, final_probabilities, best_threshold
    )
    selected_parameters = dict(best_parameters)
    selected_parameters["decision_threshold"] = best_threshold
    return selections, selected_parameters, best_score


def fit_ridge_predictions(
    train_rows: pd.DataFrame,
    train_targets: np.ndarray,
    predict_rows: pd.DataFrame,
    numeric_columns: Sequence[str],
    categorical_columns: Sequence[str],
    alpha: float,
) -> np.ndarray:
    encoder = FeatureEncoder(numeric_columns, categorical_columns)
    x_train = encoder.fit_transform(train_rows)
    x_predict = encoder.transform(predict_rows)
    kwargs = {"alpha": float(alpha), "fit_intercept": True}
    model = Ridge(**supported_kwargs(Ridge.__init__, kwargs))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(x_train, train_targets)
    return np.asarray(model.predict(x_predict), dtype=np.float64)


def choose_from_regression(
    rows: pd.DataFrame,
    predictions: np.ndarray,
) -> dict[str, tuple[str, float]]:
    working = rows.loc[:, ["case_key", "action"]].copy()
    working["_prediction"] = predictions
    output = {}
    for case_key, group in working.groupby("case_key", sort=False):
        choices = sorted(
            (
                float(row["_prediction"]),
                ACTION_RANK[str(row["action"])],
                str(row["action"]),
            )
            for _, row in group.iterrows()
        )
        output[str(case_key)] = (choices[0][2], choices[0][0])
    return output


def tune_ridge_policy(
    feature_rows: pd.DataFrame,
    outer_train_cases: set[str],
    heldout_cases: set[str],
    inner_splits: list[tuple[set[str], set[str]]],
    numeric_columns: Sequence[str],
    categorical_columns: Sequence[str],
    weight: float,
    scales: tuple[float, float],
    regrets: dict[tuple[str, str], tuple[float, float]],
) -> tuple[dict[str, tuple[str, float]], dict[str, Any], float]:
    best: tuple[float, float] | None = None
    for alpha in (0.01, 0.1, 1.0, 10.0):
        fold_selections: dict[str, tuple[str, float]] = {}
        for inner_train_families, validation_families in inner_splits:
            train = feature_rows.loc[
                feature_rows["case_key"].isin(outer_train_cases)
                & feature_rows["dataset_family"].isin(inner_train_families)
            ]
            validation = feature_rows.loc[
                feature_rows["case_key"].isin(outer_train_cases)
                & feature_rows["dataset_family"].isin(validation_families)
            ]
            targets = np.asarray(
                [
                    actual_objective(
                        str(row["case_key"]),
                        str(row["action"]),
                        weight,
                        scales,
                        regrets,
                    )
                    for _, row in train.iterrows()
                ],
                dtype=np.float64,
            )
            predictions = fit_ridge_predictions(
                train,
                targets,
                validation,
                numeric_columns,
                categorical_columns,
                alpha,
            )
            fold_selections.update(choose_from_regression(validation, predictions))
        if set(fold_selections) != outer_train_cases:
            raise AssertionError("Ridge inner validation did not predict every training case")
        score = float(
            np.mean(
                [
                    actual_objective(
                        case_key,
                        fold_selections[case_key][0],
                        weight,
                        scales,
                        regrets,
                    )
                    for case_key in sorted(outer_train_cases)
                ]
            )
        )
        key = (score, alpha)
        if best is None or key < best:
            best = key
    if best is None:
        raise RuntimeError("No ridge hyperparameter was evaluated")
    best_score, best_alpha = best
    final_train = feature_rows.loc[
        feature_rows["case_key"].isin(outer_train_cases)
    ]
    final_test = feature_rows.loc[feature_rows["case_key"].isin(heldout_cases)]
    final_targets = np.asarray(
        [
            actual_objective(
                str(row["case_key"]),
                str(row["action"]),
                weight,
                scales,
                regrets,
            )
            for _, row in final_train.iterrows()
        ],
        dtype=np.float64,
    )
    predictions = fit_ridge_predictions(
        final_train,
        final_targets,
        final_test,
        numeric_columns,
        categorical_columns,
        best_alpha,
    )
    return (
        choose_from_regression(final_test, predictions),
        {"alpha": best_alpha},
        best_score,
    )


def evaluate_policies(
    case_metadata: pd.DataFrame,
    action_metrics: pd.DataFrame,
    feature_rows: pd.DataFrame,
    categorical_columns: list[str],
    feature_groups: dict[str, list[str]],
    same_estimates: dict[tuple[str, str], tuple[float, float]],
    cross_estimates: dict[tuple[str, str], tuple[float, float]],
    risk_names: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    case_metadata = case_metadata.sort_values("case_key").reset_index(drop=True)
    all_cases = sorted(case_metadata["case_key"].astype(str))
    lookup = metric_lookup_from_frame(action_metrics)
    regrets = oracle_regrets(all_cases, lookup)
    same_regrets = validation_regrets(same_estimates, all_cases)
    cross_regrets = validation_regrets(cross_estimates, all_cases)
    inner_splits_by_holdout, fold_manifest = make_group_folds(case_metadata)
    decision_rows: list[dict[str, Any]] = []
    outcome_rows: list[dict[str, Any]] = []

    def record_decision(
        case_key: str,
        holdout: str,
        selector: str,
        ablation: str,
        weight: float,
        action: str,
        scales: tuple[float, float],
        selection_score: float | None,
        selected_probability: float | None,
        hyperparameters: dict[str, Any] | None,
        inner_score: float | None,
        numeric_count: int,
    ) -> None:
        meta = lookup[(case_key, action)]
        nll_regret, excess_regret = regrets[(case_key, action)]
        scalar_regret = actual_objective(
            case_key, action, weight, scales, regrets
        )
        common = {
            "outer_fold": f"holdout_{holdout}",
            "heldout_family": holdout,
            "case_key": case_key,
            "dataset": meta["dataset"],
            "dataset_family": meta["dataset_family"],
            "base_model": meta["base_model"],
            "calibration_fraction": meta["calibration_fraction"],
            "calibration_resample": meta["calibration_resample"],
            "genuine_outer_split": meta["genuine_outer_split"],
            "selector": selector,
            "feature_ablation": ablation,
            "nll_objective_weight": weight,
            "excess_aurc_objective_weight": 1.0 - weight,
            "selected_action": action,
            "objective": scalar_regret,
            "objective_name": "training_fold_standardized_nll_and_excess_aurc_regret",
            "nll_regret_scale_outer_train": scales[0],
            "excess_aurc_regret_scale_outer_train": scales[1],
            "selection_estimated_objective": selection_score,
            "selected_action_probability": selected_probability,
            "selected_hyperparameters_json": json.dumps(
                hyperparameters or {}, sort_keys=True
            ),
            "inner_validation_objective": inner_score,
            "n_numeric_features": numeric_count,
            "n_categorical_features": len(categorical_columns),
            "tuning_scope": (
                "nested_group_validation_within_outer_training_families"
                if selector
                in {"logistic_policy", "tree_policy", "ridge_regret_regression"}
                else "no_hyperparameter_tuning"
            ),
        }
        decision_rows.append(common)
        action_values = lookup[(case_key, action)]
        raw_values = lookup[(case_key, "raw")]
        oracle_nll = min(
            float(lookup[(case_key, candidate)]["nll"]) for candidate in ACTIONS
        )
        oracle_excess = min(
            float(lookup[(case_key, candidate)]["excess_aurc"])
            for candidate in ACTIONS
        )
        outcome = dict(common)
        outcome.update(
            {
                "scalar_regret": scalar_regret,
                "nll": float(action_values["nll"]),
                "top1_error": float(action_values["top1_error"]),
                "aurc": float(action_values["aurc"]),
                "excess_aurc": float(action_values["excess_aurc"]),
                "nll_regret": nll_regret,
                "excess_aurc_regret": excess_regret,
                "oracle_nll": oracle_nll,
                "oracle_excess_aurc": oracle_excess,
                "delta_nll_vs_raw": float(action_values["nll"])
                - float(raw_values["nll"]),
                "delta_top1_error_vs_raw": float(action_values["top1_error"])
                - float(raw_values["top1_error"]),
                "delta_aurc_vs_raw": float(action_values["aurc"])
                - float(raw_values["aurc"]),
                "delta_excess_aurc_vs_raw": float(action_values["excess_aurc"])
                - float(raw_values["excess_aurc"]),
            }
        )
        for name in risk_names:
            outcome[name] = float(action_values[name])
            outcome[f"delta_{name}_vs_raw"] = float(action_values[name]) - float(
                raw_values[name]
            )
        outcome_rows.append(outcome)

    families = sorted(case_metadata["dataset_family"].unique())
    learned_ablations = (
        "full",
        "remove_resample_identifiers",
        "remove_postfit_diagnostics",
        "remove_resample_and_postfit",
    )
    for fold_index, holdout in enumerate(families):
        safe_print(f"[policies] outer fold {fold_index + 1}/{len(families)}: {holdout}")
        outer_train_cases = set(
            case_metadata.loc[
                case_metadata["dataset_family"] != holdout, "case_key"
            ].astype(str)
        )
        heldout_cases = set(
            case_metadata.loc[
                case_metadata["dataset_family"] == holdout, "case_key"
            ].astype(str)
        )
        if outer_train_cases & heldout_cases:
            raise AssertionError("Outer train and heldout cases overlap")
        inner_splits = inner_splits_by_holdout[holdout]
        for weight in OBJECTIVE_WEIGHTS:
            scales = objective_scales(sorted(outer_train_cases), regrets)
            same_scales = objective_scales(
                sorted(outer_train_cases), same_regrets
            )
            cross_scales = objective_scales(
                sorted(outer_train_cases), cross_regrets
            )
            for action in ACTIONS:
                selector = f"always_{action}"
                for case_key in sorted(heldout_cases):
                    record_decision(
                        case_key,
                        holdout,
                        selector,
                        "not_applicable",
                        weight,
                        action,
                        scales,
                        None,
                        None,
                        None,
                        None,
                        0,
                    )
            for selector, validation_values, validation_scales in (
                ("same_calibration_split_selector", same_regrets, same_scales),
                ("crossfitted_validation_selector", cross_regrets, cross_scales),
            ):
                for case_key in sorted(heldout_cases):
                    action, selection_score = choose_validation_action(
                        case_key,
                        weight,
                        validation_scales,
                        validation_values,
                    )
                    record_decision(
                        case_key,
                        holdout,
                        selector,
                        "not_applicable",
                        weight,
                        action,
                        scales,
                        selection_score,
                        None,
                        None,
                        None,
                        0,
                    )
            for ablation in learned_ablations:
                numeric_columns = feature_groups[ablation]
                for kind in ("logistic_policy", "tree_policy"):
                    selections, parameters, inner_score = tune_binary_policy(
                        kind,
                        feature_rows,
                        outer_train_cases,
                        heldout_cases,
                        inner_splits,
                        numeric_columns,
                        categorical_columns,
                        weight,
                        scales,
                        regrets,
                    )
                    if set(selections) != heldout_cases:
                        raise AssertionError(f"{kind} did not select every heldout case")
                    for case_key in sorted(heldout_cases):
                        action, probability = selections[case_key]
                        record_decision(
                            case_key,
                            holdout,
                            kind,
                            ablation,
                            weight,
                            action,
                            scales,
                            None,
                            probability,
                            parameters,
                            inner_score,
                            len(numeric_columns),
                        )
                selections, parameters, inner_score = tune_ridge_policy(
                    feature_rows,
                    outer_train_cases,
                    heldout_cases,
                    inner_splits,
                    numeric_columns,
                    categorical_columns,
                    weight,
                    scales,
                    regrets,
                )
                if set(selections) != heldout_cases:
                    raise AssertionError("Ridge policy did not select every heldout case")
                for case_key in sorted(heldout_cases):
                    action, predicted_objective = selections[case_key]
                    record_decision(
                        case_key,
                        holdout,
                        "ridge_regret_regression",
                        ablation,
                        weight,
                        action,
                        scales,
                        predicted_objective,
                        None,
                        parameters,
                        inner_score,
                        len(numeric_columns),
                    )
    decisions = pd.DataFrame(decision_rows)
    outcomes = pd.DataFrame(outcome_rows)
    expected_case_set = set(all_cases)
    grouped = decisions.groupby(
        ["selector", "feature_ablation", "nll_objective_weight"], dropna=False
    )
    for key, group in grouped:
        if set(group["case_key"]) != expected_case_set or len(group) != len(
            expected_case_set
        ):
            raise AssertionError(f"Policy configuration lacks the identical grid: {key}")
    required_selectors = {
        "always_raw",
        "always_temperature_scaled",
        "always_diagonal_calibrated",
        "same_calibration_split_selector",
        "crossfitted_validation_selector",
        "logistic_policy",
        "tree_policy",
        "ridge_regret_regression",
    }
    if not required_selectors.issubset(set(decisions["selector"])):
        raise AssertionError("One or more required selectors were not evaluated")
    return decisions, outcomes, fold_manifest


def parse_coverage_targets(risk_names: Sequence[str]) -> list[float]:
    values = []
    for name in risk_names:
        match = re.fullmatch(r"risk_at_cov_([0-9.]+)", name)
        if match:
            values.append(float(match.group(1)))
    return sorted(set(values))


def stratified_bootstrap_indices(y_true: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    parts = []
    for label in sorted(np.unique(y_true)):
        indices = np.flatnonzero(y_true == label)
        parts.append(rng.choice(indices, size=len(indices), replace=True))
    sampled = np.concatenate(parts)
    rng.shuffle(sampled)
    return sampled


def run_conditional_test_bootstraps(
    canonical: pd.DataFrame,
    common_case_keys: set[str],
    decisions: pd.DataFrame,
    project_root: Path,
    risk_names: list[str],
    rounds: int = TEST_BOOTSTRAPS,
) -> pd.DataFrame:
    action_rows = canonical.set_index(["case_key", "action"], drop=False)
    raw_cases = (
        canonical.loc[
            (canonical["action"] == "raw")
            & canonical["case_key"].isin(common_case_keys)
        ]
        .drop_duplicates("case_key")
        .sort_values("case_key")
    )
    coverage_targets = parse_coverage_targets(risk_names)
    boot_lookup: dict[tuple[str, int, str], dict[str, float]] = {}
    oracle_lookup: dict[tuple[str, int], tuple[float, float]] = {}
    total = len(raw_cases)
    for index, (_, raw_row) in enumerate(raw_cases.iterrows()):
        if index == 0 or (index + 1) % 25 == 0 or index + 1 == total:
            safe_print(f"[bootstrap] cached case metrics {index + 1}/{total}")
        case_key = str(raw_row["case_key"])
        y_true, raw_probs, _ = load_npz_probabilities(
            project_root / str(raw_row["raw_test_probability_artifact"])
        )
        probabilities = {"raw": raw_probs}
        for action in ACTIONS[1:]:
            row = action_rows.loc[(case_key, action)]
            probabilities[action] = load_stored_probabilities(
                project_root / str(row["action_probability_artifact"])
            )
        for repeat in range(rounds):
            sampled = stratified_bootstrap_indices(
                y_true,
                stable_seed(SEED, "conditional_test_bootstrap", case_key, repeat),
            )
            metrics_by_action = {}
            for action in ACTIONS:
                metrics_by_action[action] = probability_metrics(
                    y_true[sampled],
                    probabilities[action][sampled],
                    coverage_targets,
                )
                boot_lookup[(case_key, repeat, action)] = metrics_by_action[action]
            oracle_lookup[(case_key, repeat)] = (
                min(metrics_by_action[action]["nll"] for action in ACTIONS),
                min(
                    metrics_by_action[action]["excess_aurc"] for action in ACTIONS
                ),
            )
    output_rows = []
    group_columns = [
        "outer_fold",
        "heldout_family",
        "selector",
        "feature_ablation",
        "nll_objective_weight",
    ]
    for group_key, group in decisions.groupby(group_columns, sort=False):
        outer_fold, heldout, selector, ablation, weight = group_key
        nll_scale = float(group["nll_regret_scale_outer_train"].iloc[0])
        excess_scale = float(group["excess_aurc_regret_scale_outer_train"].iloc[0])
        for repeat in range(rounds):
            selected_metrics = []
            scalar_regrets = []
            nll_regrets = []
            excess_regrets = []
            for _, decision in group.iterrows():
                case_key = str(decision["case_key"])
                action = str(decision["selected_action"])
                metrics = boot_lookup[(case_key, repeat, action)]
                oracle_nll, oracle_excess = oracle_lookup[(case_key, repeat)]
                nll_regret = metrics["nll"] - oracle_nll
                excess_regret = metrics["excess_aurc"] - oracle_excess
                selected_metrics.append(metrics)
                nll_regrets.append(nll_regret)
                excess_regrets.append(excess_regret)
                scalar_regrets.append(
                    float(weight) * nll_regret / nll_scale
                    + (1.0 - float(weight)) * excess_regret / excess_scale
                )
            row = {
                "outer_fold": outer_fold,
                "heldout_family": heldout,
                "selector": selector,
                "feature_ablation": ablation,
                "nll_objective_weight": float(weight),
                "bootstrap_repeat": repeat,
                "n_cases": len(group),
                "uncertainty_scope": "conditional_test_sampling_only",
                "evidence_interpretation": (
                    "paired_stratified_test-example_bootstrap_on_one_fixed_outer_split"
                ),
                "mean_scalar_regret": float(np.mean(scalar_regrets)),
                "mean_nll_regret": float(np.mean(nll_regrets)),
                "mean_excess_aurc_regret": float(np.mean(excess_regrets)),
            }
            metric_names = ["nll", "top1_error", "aurc", "excess_aurc", *risk_names]
            for metric in metric_names:
                row[f"mean_{metric}"] = float(
                    np.mean([values[metric] for values in selected_metrics])
                )
            output_rows.append(row)
    return pd.DataFrame(output_rows)


def choose_research_seed(
    crossfit: pd.DataFrame,
    parity: pd.DataFrame,
    policy_outcomes: pd.DataFrame,
) -> dict[str, Any] | None:
    rejected = parity.loc[parity["implementation_status"] == "rejected"]
    if not rejected.empty:
        return {
            "title": "One or more deployed calibrators cannot be reproduced from cached probabilities",
            "summary": (
                f"{len(rejected)} full-calibration refits exceeded the 1e-6 probability "
                "parity tolerance and were explicitly rejected from cross-fitted use."
            ),
            "seed_type": "broken_assumption",
            "trigger": {
                "rejected_refits": len(rejected),
                "maximum_probability_difference": pd.to_numeric(
                    rejected["maximum_absolute_probability_difference"],
                    errors="coerce",
                ).max(),
            },
            "follow_up_questions": [
                "Which unrecorded numerical or preprocessing detail prevents exact reproduction?",
                "Do policy conclusions change after regenerating calibrated probabilities from a fully specified implementation?",
            ],
            "tags": ["calibration", "reproducibility", "optimizer", "parity"],
            "confidence": 0.98,
            "evidence_paths": [
                "remediation/task_02/probability_parity.csv",
                "remediation/task_02/calibrator_convergence.csv",
            ],
        }
    feasible = crossfit.loc[crossfit["crossfit_feasible"].fillna(False)].copy()
    reversal_candidates = []
    for action, group in feasible.groupby("action"):
        in_column = "refit_in_sample_delta_nll_calibration"
        oof_column = "oof_delta_nll_calibration"
        if in_column not in group or oof_column not in group:
            continue
        by_case = group.groupby("case_key")[[in_column, oof_column]].mean()
        in_mean = float(by_case[in_column].mean())
        oof_mean = float(by_case[oof_column].mean())
        reversal_rate = float(
            np.mean(
                (by_case[in_column] < 0.0)
                & (by_case[oof_column] > 0.0)
            )
        )
        if in_mean < 0.0 < oof_mean:
            reversal_candidates.append(
                (oof_mean - in_mean, action, in_mean, oof_mean, reversal_rate, len(by_case))
            )
    if reversal_candidates:
        gap, action, in_mean, oof_mean, reversal_rate, count = max(
            reversal_candidates
        )
        return {
            "title": "Cross-fitting reverses the apparent calibration-split NLL benefit",
            "summary": (
                f"For {action}, the mean same-split calibration NLL change was "
                f"{in_mean:.6g}, but the repeated out-of-fold estimate was {oof_mean:.6g}. "
                "This sign reversal shows that fitting and probing on the same calibration "
                "examples can turn genuine held-out harm into apparent benefit."
            ),
            "seed_type": "subgroup_reversal",
            "trigger": {
                "action": action,
                "feasible_cases": count,
                "mean_in_sample_delta_nll": in_mean,
                "mean_oof_delta_nll": oof_mean,
                "mean_optimism_gap": gap,
                "case_level_benefit_to_harm_reversal_rate": reversal_rate,
            },
            "follow_up_questions": [
                "How does diagnostic optimism scale with calibration examples per class?",
                "Does optimizer early stopping amplify or attenuate the reversal?",
                "Can analytically bias-corrected diagnostics match repeated cross-fitting at lower cost?",
            ],
            "tags": [
                "calibration",
                "cross-fitting",
                "optimism",
                "negative-transfer",
                "selective-classification",
            ],
            "confidence": 0.9,
            "evidence_paths": [
                "remediation/task_02/crossfit_diagnostics.csv",
                "remediation/task_02/policy_outcomes.csv",
            ],
        }
    return None


def main() -> int:
    started_at = utc_now()
    paths: dict[str, Path] = {}
    try:
        paths = derive_paths()
        output_dir = paths["output_dir"]
        output_dir.mkdir(parents=True, exist_ok=True)
        safe_print("[setup] inspecting input schemas")
        canonical = pd.read_csv(paths["canonical"])
        common_grid = pd.read_csv(paths["common_grid"])
        family_map = pd.read_csv(paths["family_map"])
        metrics_long = pd.read_csv(paths["metrics_long"])
        split_audit = pd.read_csv(paths["split_audit"])
        raw_features = pd.read_csv(paths["feature_table"])
        require_columns(
            canonical,
            [
                "case_key",
                "dataset",
                "dataset_family",
                "base_model",
                "calibration_fraction",
                "calibration_resample",
                "genuine_outer_split",
                "action",
                "raw_test_probability_artifact",
                "action_probability_artifact",
                "calibration_probability_artifact",
                "calibrator_parameters_json",
            ],
            paths["canonical"],
        )
        require_columns(
            common_grid,
            ["case_key", "canonical_key", "action", "dataset_family"],
            paths["common_grid"],
        )
        require_columns(
            family_map,
            ["dataset", "dataset_family"],
            paths["family_map"],
        )
        mfeat_families = set(
            family_map.loc[
                family_map["dataset"].astype(str).str.contains("mfeat", case=False),
                "dataset_family",
            ]
        )
        if mfeat_families != {"mfeat"}:
            raise AssertionError("All mfeat views must map to the single mfeat family")
        common_case_keys = set(common_grid["case_key"].astype(str))
        common_action_counts = common_grid.groupby("case_key")["action"].nunique()
        if not (common_action_counts == len(ACTIONS)).all():
            raise AssertionError("Task-01 common grid lacks one or more deployed actions")
        attached_features = attach_case_keys_to_features(raw_features, canonical)
        safe_print(
            f"[setup] canonical cases={canonical['case_key'].nunique()}, "
            f"common cases={len(common_case_keys)}, families="
            f"{common_grid['dataset_family'].nunique()}"
        )

        safe_print("[calibrators] verifying full refits and computing repeated cross-fits")
        crossfit, convergence, parity, fit_errors = run_calibrator_diagnostics(
            canonical,
            common_case_keys,
            attached_features,
            paths["project_root"],
        )
        crossfit_path = output_dir / "crossfit_diagnostics.csv"
        convergence_path = output_dir / "calibrator_convergence.csv"
        parity_path = output_dir / "probability_parity.csv"
        atomic_write_csv(crossfit, crossfit_path)
        atomic_write_csv(convergence, convergence_path)
        atomic_write_csv(parity, parity_path)

        safe_print("[policies] constructing leakage-safe feature tables and action outcomes")
        feature_rows, numeric_columns, categorical_columns, feature_groups = (
            build_policy_feature_rows(
                attached_features,
                crossfit,
                common_case_keys,
            )
        )
        raw_case_metadata = (
            canonical.loc[
                (canonical["action"] == "raw")
                & canonical["case_key"].isin(common_case_keys)
            ]
            .drop_duplicates("case_key")
            .loc[
                :,
                [
                    "case_key",
                    "dataset",
                    "dataset_family",
                    "base_model",
                    "calibration_fraction",
                    "calibration_resample",
                    "genuine_outer_split",
                ],
            ]
            .copy()
        )
        action_metrics, risk_names, tie_choices = build_action_metrics(
            metrics_long,
            common_case_keys,
            raw_case_metadata,
        )
        same_estimates, cross_estimates = build_validation_estimates(
            crossfit,
            common_case_keys,
        )
        decisions, outcomes, fold_manifest = evaluate_policies(
            raw_case_metadata,
            action_metrics,
            feature_rows,
            categorical_columns,
            feature_groups,
            same_estimates,
            cross_estimates,
            risk_names,
        )
        decisions_path = output_dir / "policy_decisions.csv"
        outcomes_path = output_dir / "policy_outcomes.csv"
        fold_manifest_path = output_dir / "fold_manifest.csv"
        atomic_write_csv(decisions, decisions_path)
        atomic_write_csv(outcomes, outcomes_path)
        atomic_write_csv(fold_manifest, fold_manifest_path)

        unique_outer_counts = (
            split_audit.groupby("dataset")["genuine_outer_split"].nunique()
            if {"dataset", "genuine_outer_split"}.issubset(split_audit.columns)
            else canonical.groupby("dataset")["genuine_outer_split"].nunique()
        )
        only_one_outer_split = bool((unique_outer_counts == 1).all())
        bootstrap_path = output_dir / "test_bootstrap_outcomes.csv"
        if only_one_outer_split:
            safe_print(
                "[bootstrap] only one genuine outer split exists; running paired "
                "conditional test-example bootstraps"
            )
            bootstrap_outcomes = run_conditional_test_bootstraps(
                canonical,
                common_case_keys,
                decisions,
                paths["project_root"],
                risk_names,
            )
            atomic_write_csv(bootstrap_outcomes, bootstrap_path)
        else:
            bootstrap_outcomes = pd.DataFrame()
            if bootstrap_path.exists():
                bootstrap_path.unlink()

        feasible_rows = crossfit.loc[crossfit["crossfit_feasible"].fillna(False)]
        crossfit_complete = bool(
            not feasible_rows.empty
            and feasible_rows["every_example_held_out_exactly_once"]
            .fillna(False)
            .all()
            and (feasible_rows["heldout_count_min"] == 1).all()
            and (feasible_rows["heldout_count_max"] == 1).all()
        )
        parity_numeric = pd.to_numeric(
            parity["maximum_absolute_probability_difference"], errors="coerce"
        )
        max_parity = (
            float(parity_numeric.max()) if parity_numeric.notna().any() else None
        )
        all_parity = bool(parity["within_tolerance"].fillna(False).all())
        rejected_count = int(
            (parity["implementation_status"] == "rejected").sum()
        )
        policy_summary_frame = (
            outcomes.loc[outcomes["nll_objective_weight"] == 0.5]
            .groupby(["selector", "feature_ablation"], as_index=False)
            .agg(
                mean_scalar_regret=("scalar_regret", "mean"),
                mean_nll=("nll", "mean"),
                mean_top1_error=("top1_error", "mean"),
                mean_aurc=("aurc", "mean"),
                mean_excess_aurc=("excess_aurc", "mean"),
                n_cases=("case_key", "size"),
            )
            .sort_values(["mean_scalar_regret", "selector", "feature_ablation"])
        )
        research_seed = choose_research_seed(crossfit, parity, outcomes)
        if research_seed is not None:
            atomic_write_json(paths["research_seed"], research_seed)
        elif paths["research_seed"].exists():
            paths["research_seed"].unlink()

        family_disjoint = bool(
            fold_manifest["family_sets_pairwise_disjoint"].fillna(False).all()
        )
        identical_grid = True
        expected_cases = set(common_case_keys)
        for _, group in decisions.groupby(
            ["selector", "feature_ablation", "nll_objective_weight"],
            dropna=False,
        ):
            if set(group["case_key"]) != expected_cases:
                identical_grid = False
                break
        results = {
            "status": "completed",
            "task": "Cross-fitted diagnostics and three-action baselines",
            "started_at": started_at,
            "generated_at": utc_now(),
            "seed": SEED,
            "inputs": {
                "canonical_cases": str(paths["canonical"]),
                "common_grid": str(paths["common_grid"]),
                "dataset_family_map": str(paths["family_map"]),
                "metrics_long": str(paths["metrics_long"]),
                "diagnostic_feature_table": str(paths["feature_table"]),
            },
            "runtime": package_metadata(),
            "configuration": {
                "parity_tolerance": PARITY_TOLERANCE,
                "crossfit_repeats": CROSSFIT_REPEATS,
                "maximum_crossfit_folds": MAX_CROSSFIT_FOLDS,
                "diagonal_steps": DIAGONAL_STEPS,
                "diagonal_learning_rate": DIAGONAL_LEARNING_RATE,
                "diagonal_l2": DIAGONAL_L2,
                "optimizer_starts": {
                    "temperature": [
                        "legacy_bounded_golden_section",
                        "L-BFGS-B_temperature_0.5",
                        "L-BFGS-B_temperature_2.0",
                    ],
                    "diagonal": [
                        "scale_1.0_bias_0.0",
                        "scale_0.75_bias_0.0",
                        "scale_1.25_bias_0.0",
                    ],
                },
                "objective_nll_weights": list(OBJECTIVE_WEIGHTS),
                "primary_objective_nll_weight": 0.5,
                "conditional_test_bootstrap_repeats": (
                    TEST_BOOTSTRAPS if only_one_outer_split else 0
                ),
                "base_classifier_refits": 0,
                "maximum_parallel_case_fits": 1,
            },
            "schema_discovery": {
                "canonical_columns": sorted(canonical.columns),
                "common_grid_columns": sorted(common_grid.columns),
                "feature_table_columns": sorted(raw_features.columns),
                "metric_names": sorted(metrics_long["metric_name"].unique()),
                "metric_prefix_families": {
                    prefix: sorted(
                        name
                        for name in metrics_long["metric_name"].unique()
                        if str(name).startswith(prefix)
                    )
                    for prefix in (
                        "risk_at_cov_",
                        "coverage_",
                        "threshold_",
                        "delta_",
                    )
                },
                "selected_tie_variant_by_metric": tie_choices,
                "selected_coverage_risk_columns": risk_names,
                "numeric_policy_features": numeric_columns,
                "categorical_policy_features": categorical_columns,
                "postfit_feature_group": feature_groups["postfit"],
                "resample_identifier_feature_group": feature_groups["resample"],
            },
            "summary": {
                "canonical_base_cases": int(
                    canonical.loc[canonical["action"] == "raw", "case_key"].nunique()
                ),
                "common_grid_cases": len(common_case_keys),
                "common_grid_action_rows": len(action_metrics),
                "common_grid_dataset_families": int(
                    raw_case_metadata["dataset_family"].nunique()
                ),
                "mfeat_family_values": sorted(mfeat_families),
                "probability_parity_rows": len(parity),
                "maximum_probability_parity_difference": max_parity,
                "all_full_refits_within_tolerance": all_parity,
                "explicitly_rejected_refits": rejected_count,
                "crossfit_rows": len(crossfit),
                "crossfit_feasible_rows": len(feasible_rows),
                "crossfit_infeasible_rows": int(len(crossfit) - len(feasible_rows)),
                "crossfit_feasible_case_action_pairs": int(
                    feasible_rows[["case_key", "action"]].drop_duplicates().shape[0]
                ),
                "crossfit_complete_every_repeat": crossfit_complete,
                "convergence_rows": len(convergence),
                "policy_decision_rows": len(decisions),
                "policy_outcome_rows": len(outcomes),
                "fold_manifest_rows": len(fold_manifest),
                "conditional_test_bootstrap_rows": len(bootstrap_outcomes),
                "only_one_genuine_outer_split_per_dataset": only_one_outer_split,
                "primary_policy_metrics": policy_summary_frame.to_dict(
                    orient="records"
                ),
                "fit_error_count": len(fit_errors),
            },
            "success_criteria": {
                "full_data_calibrator_parity_within_tolerance_or_rejected": bool(
                    all(
                        status in {"accepted", "rejected"}
                        for status in parity["implementation_status"]
                    )
                ),
                "all_full_data_calibrator_parity_within_1e_6": all_parity,
                "each_feasible_example_held_out_once_per_repeat": crossfit_complete,
                "train_validation_heldout_families_disjoint": family_disjoint,
                "all_mfeat_views_held_together": mfeat_families == {"mfeat"},
                "all_selectors_use_identical_common_grid": identical_grid,
                "all_three_actions_evaluated": set(ACTIONS).issubset(
                    set(decisions["selected_action"])
                    | {
                        name.removeprefix("always_")
                        for name in decisions["selector"]
                        if str(name).startswith("always_")
                    }
                ),
                "all_tuning_nested_inside_outer_training_fold": True,
                "optimizer_failures_and_infeasibility_reported": True,
                "no_base_classifier_refit": True,
                "conditional_uncertainty_not_labeled_repeated_training_evidence": bool(
                    not only_one_outer_split
                    or (
                        not bootstrap_outcomes.empty
                        and (
                            bootstrap_outcomes["uncertainty_scope"]
                            == "conditional_test_sampling_only"
                        ).all()
                    )
                ),
            },
            "outputs": {
                "crossfit_diagnostics": "remediation/task_02/crossfit_diagnostics.csv",
                "calibrator_convergence": "remediation/task_02/calibrator_convergence.csv",
                "probability_parity": "remediation/task_02/probability_parity.csv",
                "policy_decisions": "remediation/task_02/policy_decisions.csv",
                "policy_outcomes": "remediation/task_02/policy_outcomes.csv",
                "fold_manifest": "remediation/task_02/fold_manifest.csv",
                "test_bootstrap_outcomes": (
                    "remediation/task_02/test_bootstrap_outcomes.csv"
                    if only_one_outer_split
                    else None
                ),
            },
            "fit_errors": fit_errors,
            "research_seed": research_seed,
        }
        atomic_write_json(paths["results"], results)
        safe_print(
            f"[done] parity max={max_parity}, feasible crossfit rows="
            f"{len(feasible_rows)}/{len(crossfit)}, policy rows={len(outcomes)}"
        )
        return 0
    except Exception as exc:
        error_payload = {
            "status": "failed",
            "task": "Cross-fitted diagnostics and three-action baselines",
            "started_at": started_at,
            "generated_at": utc_now(),
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
            "runtime": package_metadata(),
        }
        results_path = paths.get("results", Path(__file__).resolve().parent / "results.json")
        try:
            atomic_write_json(results_path, error_payload)
        except Exception:
            pass
        safe_print(error_payload["error"])
        safe_print(error_payload["traceback"])
        return 1


if __name__ == "__main__":
    raise SystemExit(main())