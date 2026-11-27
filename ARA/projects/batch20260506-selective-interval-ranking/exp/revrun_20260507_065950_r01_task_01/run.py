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

import csv
import json
import math
import os
import pickle
import random
import sys
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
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


def clamp01(x: float) -> float:
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return float(x)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, set):
        return sorted(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        if math.isfinite(float(value)):
            return float(value)
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "na"}:
        return None
    try:
        out = float(text)
    except Exception:
        return None
    if not math.isfinite(out):
        return None
    return out


def safe_int(value: Any) -> Optional[int]:
    out = safe_float(value)
    if out is None:
        return None
    if abs(out - round(out)) > 1e-9:
        return None
    return int(round(out))


def safe_bool(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def choose_first_key(mapping: Dict[str, Any], candidates: Sequence[str]) -> Optional[str]:
    for key in candidates:
        if key in mapping:
            return key
    return None


def find_prefixed_keys(keys: Iterable[str], prefixes: Sequence[str]) -> List[str]:
    out = []
    for key in keys:
        if any(str(key).startswith(prefix) for prefix in prefixes):
            out.append(str(key))
    return sorted(out)


def relpath_or_none(path: Optional[Path], start: Path) -> Optional[str]:
    if path is None:
        return None
    try:
        return os.path.relpath(path, start)
    except Exception:
        return str(path)


def log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def _betacf(a: float, b: float, x: float) -> float:
    max_iter = 200
    eps = 3.0e-14
    fpmin = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    if a <= 0.0 or b <= 0.0:
        raise ValueError(f"Beta parameters must be positive, got a={a}, b={b}")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_bt = a * math.log(x) + b * math.log1p(-x) - log_beta(a, b)
    bt = math.exp(ln_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def beta_ppf(q: float, a: float, b: float, tol: float = 1e-12, max_iter: int = 200) -> float:
    if q <= 0.0:
        return 0.0
    if q >= 1.0:
        return 1.0
    lo = 0.0
    hi = 1.0
    x = a / (a + b)
    for _ in range(max_iter):
        cdf = regularized_incomplete_beta(x, a, b)
        if abs(cdf - q) <= tol:
            return clamp01(x)
        if cdf < q:
            lo = x
        else:
            hi = x
        x = 0.5 * (lo + hi)
        if hi - lo <= tol:
            break
    return clamp01(x)


def empirical_quantile(values: Sequence[float], q: float) -> float:
    if not values:
        raise ValueError("empty values")
    ordered = sorted(float(v) for v in values)
    if q <= 0.0:
        return ordered[0]
    if q >= 1.0:
        return ordered[-1]
    idx = math.ceil(q * len(ordered)) - 1
    idx = min(max(idx, 0), len(ordered) - 1)
    return float(ordered[idx])


def normal_quantile(q: float) -> float:
    q = min(max(q, 1e-12), 1.0 - 1e-12)
    return NormalDist().inv_cdf(q)


def wilson_upper(k: int, n: int, confidence: float) -> float:
    z = normal_quantile(confidence)
    phat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = phat + z2 / (2.0 * n)
    rad = z * math.sqrt((phat * (1.0 - phat) / n) + (z2 / (4.0 * n * n)))
    return clamp01((center + rad) / denom)


def jeffreys_upper(k: int, n: int, confidence: float) -> float:
    return clamp01(beta_ppf(confidence, k + 0.5, n - k + 0.5))


def clopper_pearson_upper(k: int, n: int, confidence: float) -> float:
    if k >= n:
        return 1.0
    return clamp01(beta_ppf(confidence, k + 1.0, n - k))


def agresti_coull_upper(k: int, n: int, confidence: float) -> float:
    z = normal_quantile(confidence)
    z2 = z * z
    n_tilde = n + z2
    p_tilde = (k + 0.5 * z2) / n_tilde
    rad = z * math.sqrt(p_tilde * (1.0 - p_tilde) / n_tilde)
    return clamp01(p_tilde + rad)


def bootstrap_upper_bounds(
    k: int,
    n: int,
    confidence: float,
    seed: int,
    n_boot: int = 400,
) -> Dict[str, Dict[str, Any]]:
    rng = random.Random(seed)
    p_hat = k / n
    samples = [sum(1 for _ in range(n) if rng.random() < p_hat) / n for _ in range(n_boot)]
    unique_count = len(set(samples))
    degenerate = unique_count == 1
    diagnostics = {
        "B": int(n_boot),
        "unique_values": int(unique_count),
        "degenerate": bool(degenerate),
        "sample_min": float(min(samples)),
        "sample_max": float(max(samples)),
    }

    percentile = clamp01(empirical_quantile(samples, confidence))
    basic_q = empirical_quantile(samples, 1.0 - confidence)
    basic = clamp01(2.0 * p_hat - basic_q)

    prop_less_raw = sum(1 for x in samples if x < p_hat) / n_boot
    prop_less = min(max(prop_less_raw, 1e-12), 1.0 - 1e-12)
    z0 = normal_quantile(prop_less)

    if p_hat <= 0.0 or p_hat >= 1.0:
        accel = 0.0
        accel_status = "boundary_jackknife_flat"
    else:
        jackknife_props = []
        for i in range(n):
            successes_minus_i = k - 1 if i < k else k
            jackknife_props.append(successes_minus_i / (n - 1))
        jack_mean = sum(jackknife_props) / len(jackknife_props)
        diffs = [jack_mean - x for x in jackknife_props]
        sum_sq = sum(d * d for d in diffs)
        denom = 6.0 * (sum_sq ** 1.5)
        if denom <= 1e-18:
            accel = 0.0
            accel_status = "jackknife_flat"
        else:
            accel = sum(d ** 3 for d in diffs) / denom
            accel_status = "ok"

    z_alpha = normal_quantile(confidence)
    denom_term = 1.0 - accel * (z0 + z_alpha)
    if abs(denom_term) < 1e-12:
        adjusted = confidence
        bca_status = "adjustment_singularity"
    else:
        adjusted = NormalDist().cdf(z0 + (z0 + z_alpha) / denom_term)
        bca_status = "ok" if (not degenerate and accel_status == "ok") else accel_status
    adjusted = min(max(adjusted, 0.0), 1.0)
    bca = clamp01(empirical_quantile(samples, adjusted))

    smoothed = [rng.betavariate(k + 0.5, n - k + 0.5) for _ in range(n_boot)]
    return {
        "bootstrap_percentile": {
            "upper": percentile,
            "status": "degenerate_resamples" if degenerate else "ok",
            "diagnostics": diagnostics,
        },
        "bootstrap_basic": {
            "upper": basic,
            "status": "degenerate_resamples" if degenerate else "ok",
            "diagnostics": diagnostics,
        },
        "bootstrap_bca": {
            "upper": bca,
            "status": bca_status if not degenerate else f"degenerate_resamples|{bca_status}",
            "diagnostics": {
                **diagnostics,
                "z0": float(z0),
                "acceleration": float(accel),
                "adjusted_quantile": float(adjusted),
                "prop_less": float(prop_less_raw),
            },
        },
        "bootstrap_smoothed": {
            "upper": clamp01(empirical_quantile(smoothed, confidence)),
            "status": "ok",
            "diagnostics": {
                "B": int(n_boot),
                "sample_min": float(min(smoothed)),
                "sample_max": float(max(smoothed)),
                "note": "beta_smoothed_parametric_bootstrap",
            },
        },
    }


def compute_all_bounds(k: int, n: int, confidence: float, seed: int) -> Dict[str, Dict[str, Any]]:
    methods = {
        "wilson": {"upper": wilson_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
        "jeffreys": {"upper": jeffreys_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
        "clopper_pearson": {"upper": clopper_pearson_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
        "agresti_coull": {"upper": agresti_coull_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
    }
    methods.update(bootstrap_upper_bounds(k, n, confidence, seed=seed))
    return methods


def discover_artifact_paths(task_root: Path) -> Dict[str, List[Path]]:
    exp_root = task_root.parent
    return {
        "synthetic_raw": [
            exp_root / "task_03" / "synthetic_trial_results.csv",
            task_root / "synthetic_trial_results.csv",
        ],
        "synthetic_summary": [
            exp_root / "task_03" / "synthetic_regime_summary.csv",
            task_root / "synthetic_regime_summary.csv",
        ],
        "interval_reference": [
            exp_root / "task_02" / "interval_validation.csv",
            task_root / "interval_validation.csv",
        ],
        "text_parquet": [
            exp_root / "task_05" / "hf_selective_results.parquet",
            task_root / "hf_selective_results.parquet",
        ],
        "text_csv": [
            exp_root / "task_05" / "hf_selective_results.csv",
            task_root / "hf_selective_results.csv",
        ],
        "text_json": [
            exp_root / "task_05" / "results.json",
            task_root / "results_text_model.json",
        ],
        "task03_json": [
            exp_root / "task_03" / "results.json",
        ],
        "task06_summary": [
            exp_root / "task_06" / "final_metrics_summary.csv",
        ],
        "manifest": [
            exp_root / "task_01" / "datasets" / "manifest.json",
            exp_root / "task_04" / "datasets" / "manifest.json",
            task_root / "experiment_manifest.json",
        ],
    }


def first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def load_csv_rows(path: Path) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
        fieldnames = list(reader.fieldnames or [])
    schema = {
        "path": str(path),
        "format": "csv",
        "rows": len(rows),
        "columns": fieldnames,
        "metric_like_columns": find_prefixed_keys(fieldnames, ("risk", "error", "upper", "lower", "bound", "delta")),
        "coverage_like_columns": find_prefixed_keys(fieldnames, ("coverage", "accepted", "retained", "threshold")),
    }
    return rows, schema


def load_pickle_rows(path: Path) -> Tuple[Optional[List[Dict[str, Any]]], Dict[str, Any]]:
    try:
        with path.open("rb") as handle:
            obj = pickle.load(handle)
    except Exception as exc:
        return None, {"path": str(path), "format": "pickle", "error": f"{type(exc).__name__}: {exc}"}
    if isinstance(obj, list) and (not obj or isinstance(obj[0], dict)):
        keys = sorted({str(k) for row in obj for k in row.keys()})
        return list(obj), {
            "path": str(path),
            "format": "pickle",
            "rows": len(obj),
            "columns": keys,
            "metric_like_columns": find_prefixed_keys(keys, ("risk", "error", "upper", "lower", "bound", "delta")),
            "coverage_like_columns": find_prefixed_keys(keys, ("coverage", "accepted", "retained", "threshold")),
        }
    return None, {
        "path": str(path),
        "format": "pickle",
        "error": f"Unsupported pickle payload type: {type(obj).__name__}",
    }


def load_parquet_rows(path: Path) -> Tuple[Optional[List[Dict[str, Any]]], Dict[str, Any]]:
    try:
        import pandas as pd  # type: ignore
    except Exception as exc:
        return None, {"path": str(path), "format": "parquet", "error": f"Parquet unavailable: {type(exc).__name__}: {exc}"}
    try:
        df = pd.read_parquet(path)
    except Exception as exc:
        return None, {"path": str(path), "format": "parquet", "error": f"{type(exc).__name__}: {exc}"}
    rows = df.to_dict(orient="records")
    columns = [str(c) for c in df.columns]
    return rows, {
        "path": str(path),
        "format": "parquet",
        "rows": len(rows),
        "columns": columns,
        "metric_like_columns": find_prefixed_keys(columns, ("risk", "error", "upper", "lower", "bound", "delta")),
        "coverage_like_columns": find_prefixed_keys(columns, ("coverage", "accepted", "retained", "threshold")),
    }


def parse_alpha_confidence(row: Dict[str, Any]) -> Tuple[float, float]:
    confidence_key = choose_first_key(row, ["confidence", "conf", "coverage_confidence"])
    alpha_key = choose_first_key(row, ["alpha", "nominal_alpha", "risk_level"])
    risk_target_key = choose_first_key(row, ["target_risk", "risk_target", "epsilon"])
    confidence = safe_float(row.get(confidence_key)) if confidence_key else None
    alpha = safe_float(row.get(alpha_key)) if alpha_key else None
    if alpha is None and risk_target_key:
        alpha = safe_float(row.get(risk_target_key))
    if confidence is None and alpha is not None:
        confidence = 1.0 - alpha
    if alpha is None and confidence is not None:
        alpha = 1.0 - confidence
    if confidence is None:
        confidence = 0.9
    if alpha is None:
        alpha = 0.1
    confidence = min(max(confidence, 1e-6), 1.0 - 1e-12)
    alpha = min(max(alpha, 0.0), 1.0)
    return alpha, confidence


def accepted_bin_label(n: int) -> str:
    if n <= 10:
        return "1-10"
    if n <= 30:
        return "11-30"
    if n <= 100:
        return "31-100"
    if n <= 250:
        return "101-250"
    if n <= 1000:
        return "251-1000"
    return "1001+"


def error_bin_label(k: int) -> str:
    if k <= 1:
        return "0-1"
    if k <= 3:
        return "2-3"
    if k <= 5:
        return "4-5"
    if k <= 10:
        return "6-10"
    return "11+"


def alpha_label(alpha: float) -> str:
    return f"{alpha:.6f}".rstrip("0").rstrip(".")


def interval_score(upper: float, true_risk: Optional[float], violation: bool) -> Optional[float]:
    if true_risk is None:
        return None
    slack = upper - true_risk
    if violation:
        return slack
    return slack


def normalize_existing_row(row: Dict[str, Any], source_name: str, row_index: int) -> Optional[Dict[str, Any]]:
    method = str(row.get("method", "")).strip()
    if not method:
        alt = choose_first_key(row, ["interval_method", "bound_method", "family"])
        if alt:
            method = str(row.get(alt, "")).strip()
    if not method:
        return None

    n = safe_int(row.get("calib_accepted_count"))
    if n is None:
        n = safe_int(row.get("accepted_set_size"))
    if n is None:
        n = safe_int(row.get("n"))
    if n is None or n <= 0:
        return None

    k = safe_int(row.get("calib_error_count"))
    if k is None:
        k = safe_int(row.get("observed_error_count"))
    if k is None:
        k = safe_int(row.get("k"))
    if k is None or k < 0 or k > n:
        return None

    upper = safe_float(row.get("upper_bound"))
    if upper is None:
        upper = safe_float(row.get("upper"))
    if upper is None:
        return None

    alpha, confidence = parse_alpha_confidence(row)
    true_risk = safe_float(row.get("test_true_risk"))
    if true_risk is None:
        true_risk = safe_float(row.get("true_error_rate"))
    if true_risk is None:
        true_risk = safe_float(row.get("test_empirical_risk"))
    violation = safe_bool(row.get("violation"))
    if violation is None and true_risk is not None:
        violation = true_risk > upper + 1e-15
    if violation is None:
        violation = False

    dataset = str(row.get("regime_name") or row.get("dataset_name") or row.get("dataset") or source_name)
    split = str(row.get("replicate_id") or row.get("seed") or row.get("trial_id") or "0")
    score_type = str(row.get("score_name") or row.get("score_type") or "default")
    threshold = safe_float(row.get("threshold"))
    lower = safe_float(row.get("lower_bound"))
    retained = safe_float(row.get("retained_coverage"))
    if retained is None:
        retained = safe_float(row.get("test_accepted_count"))
    if retained is not None:
        test_pool = safe_float(row.get("test_pool_size"))
        if test_pool and test_pool > 0 and retained > 1.0:
            retained = retained / test_pool
    if retained is None:
        accepted_target = safe_float(row.get("n_accept_target"))
        if accepted_target is not None:
            retained = accepted_target / n if n > 0 else None

    status = str(row.get("status") or "ok")
    main_flag = safe_bool(row.get("in_paper_comparison"))
    if main_flag is None:
        main_flag = method != "unknown"

    return {
        "dataset_source": source_name,
        "dataset_name": dataset,
        "split_or_seed": split,
        "score_type": score_type,
        "slice_id": f"{source_name}|{dataset}|{split}|{score_type}|{row_index}",
        "alpha": alpha,
        "confidence": confidence,
        "accepted_set_size_n": n,
        "observed_errors_k": k,
        "interval_method": method,
        "lower_bound": lower if lower is not None else 0.0,
        "upper_bound": upper,
        "violation_flag": bool(violation),
        "bound_width_or_proxy": upper if lower is None else max(upper - lower, 0.0),
        "retained_coverage_proxy": retained,
        "true_risk": true_risk,
        "threshold": threshold,
        "status": status,
        "diagnostics_json": row.get("diagnostics_json") if row.get("diagnostics_json") is not None else "",
        "enters_main_paper_comparison": bool(main_flag),
    }


def build_added_baseline_rows(
    base_rows: List[Dict[str, Any]],
    existing_method_names: Iterable[str],
) -> List[Dict[str, Any]]:
    keys_seen = set()
    for row in base_rows:
        keys_seen.add((row["slice_id"], row["interval_method"]))
    source_groups: Dict[Tuple[str, str, str, str, float, int, int], Dict[str, Any]] = {}
    for row in base_rows:
        source_key = (
            row["dataset_source"],
            row["dataset_name"],
            row["split_or_seed"],
            row["score_type"],
            row["alpha"],
            row["accepted_set_size_n"],
            row["observed_errors_k"],
        )
        if source_key not in source_groups:
            source_groups[source_key] = row
    out: List[Dict[str, Any]] = []
    for key, template in source_groups.items():
        slice_key = (template["slice_id"], "agresti_coull")
        if slice_key in keys_seen or "agresti_coull" in set(existing_method_names):
            pass
        n = template["accepted_set_size_n"]
        k = template["observed_errors_k"]
        confidence = template["confidence"]
        upper = agresti_coull_upper(k, n, confidence)
        violation = bool(template["true_risk"] is not None and template["true_risk"] > upper + 1e-15)
        row = dict(template)
        row["interval_method"] = "agresti_coull"
        row["lower_bound"] = 0.0
        row["upper_bound"] = upper
        row["violation_flag"] = violation
        row["bound_width_or_proxy"] = upper
        row["status"] = "recomputed"
        row["diagnostics_json"] = ""
        out.append(row)
    return out


def build_interval_validation_rows(path: Path) -> List[Dict[str, Any]]:
    rows, _ = load_csv_rows(path)
    normalized = []
    for idx, row in enumerate(rows):
        out = normalize_existing_row(row, "interval_validation", idx)
        if out is not None:
            normalized.append(out)
    return normalized


def build_recomputed_rows_from_raw(raw_rows: List[Dict[str, Any]], source_name: str) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[str, str, str, str, float, int, int], Dict[str, Any]] = {}
    for idx, row in enumerate(raw_rows):
        n = safe_int(row.get("calib_accepted_count"))
        k = safe_int(row.get("calib_error_count"))
        if n is None or k is None or n <= 0 or k < 0 or k > n:
            continue
        alpha, confidence = parse_alpha_confidence(row)
        dataset = str(row.get("regime_name") or row.get("dataset_name") or row.get("dataset") or source_name)
        split = str(row.get("replicate_id") or row.get("seed") or row.get("trial_id") or "0")
        score_type = str(row.get("score_name") or row.get("score_type") or "default")
        key = (dataset, split, score_type, source_name, alpha, n, k)
        if key in grouped:
            continue
        grouped[key] = {
            "dataset_source": source_name,
            "dataset_name": dataset,
            "split_or_seed": split,
            "score_type": score_type,
            "slice_id": f"{source_name}|{dataset}|{split}|{score_type}|{idx}",
            "alpha": alpha,
            "confidence": confidence,
            "accepted_set_size_n": n,
            "observed_errors_k": k,
            "true_risk": safe_float(row.get("test_true_risk")) or safe_float(row.get("true_error_rate")),
            "threshold": safe_float(row.get("threshold")),
            "retained_coverage_proxy": None,
            "status": "recomputed",
            "diagnostics_json": "",
            "enters_main_paper_comparison": True,
        }
        test_accepted = safe_float(row.get("test_accepted_count"))
        if test_accepted is not None:
            grouped[key]["retained_coverage_proxy"] = test_accepted
        target_accept = safe_float(row.get("n_accept_target"))
        if grouped[key]["retained_coverage_proxy"] is None and target_accept is not None and n > 0:
            grouped[key]["retained_coverage_proxy"] = target_accept / n

    out: List[Dict[str, Any]] = []
    for template in grouped.values():
        n = template["accepted_set_size_n"]
        k = template["observed_errors_k"]
        confidence = template["confidence"]
        seed_value = abs(hash((template["dataset_name"], template["split_or_seed"], template["score_type"], n, k, confidence))) % (2**32)
        methods = compute_all_bounds(k, n, confidence, seed=seed_value)
        for method_name, payload in methods.items():
            upper = float(payload["upper"])
            violation = bool(template["true_risk"] is not None and template["true_risk"] > upper + 1e-15)
            diag = payload.get("diagnostics", {})
            row = dict(template)
            row["interval_method"] = method_name
            row["lower_bound"] = 0.0
            row["upper_bound"] = upper
            row["violation_flag"] = violation
            row["bound_width_or_proxy"] = upper
            row["status"] = str(payload.get("status", "ok"))
            row["diagnostics_json"] = json.dumps(diag, sort_keys=True) if diag else ""
            out.append(row)
    return out


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            clean = {}
            for key in fieldnames:
                value = row.get(key)
                if isinstance(value, float):
                    clean[key] = f"{value:.12g}"
                else:
                    clean[key] = value
            writer.writerow(clean)


def quantile_interval(values: Sequence[float], level: float = 0.95) -> Tuple[Optional[float], Optional[float]]:
    if not values:
        return None, None
    alpha = (1.0 - level) / 2.0
    return empirical_quantile(values, alpha), empirical_quantile(values, 1.0 - alpha)


def bootstrap_group_metrics(rows: List[Dict[str, Any]], rng_seed: int, n_boot: int = 300) -> Dict[str, Optional[float]]:
    regime_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        regime_id = f"{row['dataset_source']}|{row['dataset_name']}|{row['split_or_seed']}|{row['score_type']}"
        regime_groups[regime_id].append(row)
    regimes = list(regime_groups.values())
    if not regimes:
        return {
            "violation_rate_bootstrap_lo": None,
            "violation_rate_bootstrap_hi": None,
            "upper_bound_bootstrap_lo": None,
            "upper_bound_bootstrap_hi": None,
        }
    rng = random.Random(rng_seed)
    viol_samples = []
    upper_samples = []
    for _ in range(n_boot):
        sampled = [regimes[rng.randrange(len(regimes))] for _ in range(len(regimes))]
        flat = [row for group in sampled for row in group]
        viol_samples.append(sum(1 for row in flat if row["violation_flag"]) / len(flat))
        uppers = [row["upper_bound"] for row in flat if safe_float(row["upper_bound"]) is not None]
        upper_samples.append(sum(uppers) / len(uppers) if uppers else 0.0)
    viol_lo, viol_hi = quantile_interval(viol_samples)
    upper_lo, upper_hi = quantile_interval(upper_samples)
    return {
        "violation_rate_bootstrap_lo": viol_lo,
        "violation_rate_bootstrap_hi": viol_hi,
        "upper_bound_bootstrap_lo": upper_lo,
        "upper_bound_bootstrap_hi": upper_hi,
    }


def binomial_wilson_interval(successes: int, total: int, level: float = 0.95) -> Tuple[Optional[float], Optional[float]]:
    if total <= 0:
        return None, None
    z = normal_quantile(0.5 + level / 2.0)
    phat = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = phat + z2 / (2.0 * total)
    rad = z * math.sqrt((phat * (1.0 - phat) / total) + z2 / (4.0 * total * total))
    lo = clamp01((center - rad) / denom)
    hi = clamp01((center + rad) / denom)
    return lo, hi


def build_aggregate_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[str, str, str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[
            (
                row["interval_method"],
                accepted_bin_label(int(row["accepted_set_size_n"])),
                error_bin_label(int(row["observed_errors_k"])),
                alpha_label(float(row["alpha"])),
            )
        ].append(row)
    out = []
    for (method, n_bin, k_bin, alpha_str), group_rows in sorted(grouped.items()):
        total = len(group_rows)
        violations = sum(1 for row in group_rows if row["violation_flag"])
        upper_values = [float(row["upper_bound"]) for row in group_rows]
        width_values = [float(row["bound_width_or_proxy"]) for row in group_rows]
        retained_values = [float(row["retained_coverage_proxy"]) for row in group_rows if safe_float(row["retained_coverage_proxy"]) is not None]
        true_risks = [float(row["true_risk"]) for row in group_rows if safe_float(row["true_risk"]) is not None]
        violation_lo, violation_hi = binomial_wilson_interval(violations, total)
        boot = bootstrap_group_metrics(group_rows, rng_seed=abs(hash((method, n_bin, k_bin, alpha_str))) % (2**32))
        aggregate_row = {
            "interval_method": method,
            "n_bin": n_bin,
            "k_bin": k_bin,
            "alpha": alpha_str,
            "n_rows": total,
            "n_regimes": len({f"{r['dataset_source']}|{r['dataset_name']}|{r['split_or_seed']}|{r['score_type']}" for r in group_rows}),
            "violation_rate": violations / total if total else None,
            "violation_rate_ci_lo": violation_lo,
            "violation_rate_ci_hi": violation_hi,
            "mean_upper_bound": sum(upper_values) / len(upper_values) if upper_values else None,
            "mean_bound_width_or_proxy": sum(width_values) / len(width_values) if width_values else None,
            "mean_retained_coverage_proxy": sum(retained_values) / len(retained_values) if retained_values else None,
            "mean_true_risk": sum(true_risks) / len(true_risks) if true_risks else None,
            "mean_excess_over_alpha": (
                (violations / total) - float(alpha_str)
                if total and alpha_str not in {"", None}
                else None
            ),
        }
        aggregate_row.update(boot)
        out.append(aggregate_row)
    return out


def summarize_sources(task_root: Path, paths: Dict[str, List[Path]]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {}
    for name, candidates in paths.items():
        existing = [path for path in candidates if path.exists()]
        summary[name] = {
            "candidates": [relpath_or_none(path, task_root) for path in candidates],
            "existing": [relpath_or_none(path, task_root) for path in existing],
        }
    return summary


def detect_research_seeds(aggregate_rows: List[Dict[str, Any]], task_root: Path) -> List[Dict[str, Any]]:
    by_group: Dict[Tuple[str, str, str], Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for row in aggregate_rows:
        key = (row["n_bin"], row["k_bin"], row["alpha"])
        by_group[key][row["interval_method"]] = row
    seeds = []
    for key, methods in by_group.items():
        if "bootstrap_bca" not in methods or "agresti_coull" not in methods or "clopper_pearson" not in methods:
            continue
        bca = methods["bootstrap_bca"]
        ac = methods["agresti_coull"]
        cp = methods["clopper_pearson"]
        if (
            safe_float(bca.get("violation_rate")) is not None
            and safe_float(cp.get("violation_rate")) is not None
            and safe_float(ac.get("violation_rate")) is not None
        ):
            bca_v = float(bca["violation_rate"])
            cp_v = float(cp["violation_rate"])
            ac_v = float(ac["violation_rate"])
            if bca_v - cp_v >= 0.20 and abs(ac_v - cp_v) <= 0.03:
                n_bin, k_bin, alpha_str = key
                seeds.append(
                    {
                        "title": f"Bootstrap BCa instability persists in regime {n_bin}, k={k_bin}, alpha={alpha_str}",
                        "summary": "BCa shows materially higher empirical violation than conservative classical bounds, while Agresti-Coull stays close to Clopper-Pearson in the same regime.",
                        "seed_type": "negative_result",
                        "trigger": {
                            "n_bin": n_bin,
                            "k_bin": k_bin,
                            "alpha": alpha_str,
                            "bootstrap_bca_violation_rate": bca_v,
                            "clopper_pearson_violation_rate": cp_v,
                            "agresti_coull_violation_rate": ac_v,
                        },
                        "follow_up_questions": [
                            "Is the divergence driven by k near zero, tie-heavy thresholding, or BCa degeneracy diagnostics?",
                            "Does a smoothed or Bayesian bootstrap remove the gap without paying the full Clopper-Pearson width penalty?",
                        ],
                        "tags": ["intervals", "bootstrap", "small-sample", "regime-stratified"],
                        "confidence": "medium",
                        "evidence_paths": [
                            "benchmark_aggregate_metrics.csv",
                            "benchmark_per_slice.csv",
                            "baseline_coverage_note.json",
                        ],
                    }
                )
                break
    return seeds


def main() -> int:
    task_root = Path(__file__).resolve().parent
    safe_print(f"[start] task_root={task_root}")
    paths = discover_artifact_paths(task_root)
    artifact_summary = summarize_sources(task_root, paths)

    schema_report: Dict[str, Any] = {}
    exclusions: List[Dict[str, Any]] = []
    unified_rows: List[Dict[str, Any]] = []

    synthetic_raw_path = first_existing(paths["synthetic_raw"])
    if synthetic_raw_path is not None:
        safe_print(f"[load] synthetic raw: {relpath_or_none(synthetic_raw_path, task_root)}")
        raw_rows, schema = load_csv_rows(synthetic_raw_path)
        schema_report["synthetic_raw"] = schema
        existing_rows = []
        for idx, row in enumerate(raw_rows):
            out = normalize_existing_row(row, "synthetic_raw_existing", idx)
            if out is not None:
                existing_rows.append(out)
        recomputed_rows = build_recomputed_rows_from_raw(raw_rows, "synthetic_raw")
        unified_rows.extend(existing_rows)
        unified_rows.extend(recomputed_rows)
    else:
        exclusions.append(
            {
                "source": "synthetic_raw",
                "reason": "No synthetic raw CSV artifact found.",
            }
        )

    interval_validation_path = first_existing(paths["interval_reference"])
    if interval_validation_path is not None:
        safe_print(f"[load] interval validation: {relpath_or_none(interval_validation_path, task_root)}")
        _, schema = load_csv_rows(interval_validation_path)
        schema_report["interval_reference"] = schema
        unified_rows.extend(build_interval_validation_rows(interval_validation_path))

    text_csv_path = first_existing(paths["text_csv"])
    text_parquet_path = first_existing(paths["text_parquet"])
    if text_csv_path is not None:
        safe_print(f"[load] text model CSV: {relpath_or_none(text_csv_path, task_root)}")
        text_rows, schema = load_csv_rows(text_csv_path)
        schema_report["text_csv"] = schema
        unified_rows.extend(build_recomputed_rows_from_raw(text_rows, "text_model"))
    elif text_parquet_path is not None:
        safe_print(f"[probe] text model parquet: {relpath_or_none(text_parquet_path, task_root)}")
        parquet_rows, schema = load_parquet_rows(text_parquet_path)
        schema_report["text_parquet"] = schema
        if parquet_rows is None:
            exclusions.append(
                {
                    "source": "text_model",
                    "reason": "Parquet artifact exists but cannot be read in the current python runtime.",
                    "artifact": relpath_or_none(text_parquet_path, task_root),
                    "details": schema.get("error"),
                }
            )
        else:
            unified_rows.extend(build_recomputed_rows_from_raw(parquet_rows, "text_model"))
    else:
        text_json_path = first_existing(paths["text_json"])
        if text_json_path is not None:
            payload = read_json(text_json_path)
            exclusions.append(
                {
                    "source": "text_model",
                    "reason": "Only summary JSON found; no reconstructible slice-level counts were available in a readable table format.",
                    "artifact": relpath_or_none(text_json_path, task_root),
                    "available_top_level_keys": sorted(payload.keys()) if isinstance(payload, dict) else None,
                }
            )

    task06_summary_path = first_existing(paths["task06_summary"])
    if task06_summary_path is not None:
        _, schema = load_csv_rows(task06_summary_path)
        schema_report["task06_summary"] = schema

    if not unified_rows:
        result = {
            "status": "error",
            "generated_at": now_utc(),
            "task_root": str(task_root),
            "message": "No usable benchmark rows could be constructed from local artifacts.",
            "artifacts_scanned": artifact_summary,
            "schema_report": schema_report,
            "exclusions": exclusions,
        }
        write_json(task_root / "results.json", result)
        safe_print("[error] no usable rows")
        return 1

    safe_print(f"[compute] normalized rows={len(unified_rows)}")
    existing_methods = {row["interval_method"] for row in unified_rows}
    added_baseline_rows = build_added_baseline_rows(unified_rows, existing_methods)
    unified_rows.extend(added_baseline_rows)

    seen_rows = set()
    deduped_rows = []
    for row in unified_rows:
        key = (row["slice_id"], row["interval_method"], row["dataset_source"])
        if key in seen_rows:
            continue
        seen_rows.add(key)
        deduped_rows.append(row)
    unified_rows = deduped_rows

    per_slice_fields = [
        "dataset_source",
        "dataset_name",
        "split_or_seed",
        "score_type",
        "slice_id",
        "alpha",
        "confidence",
        "accepted_set_size_n",
        "observed_errors_k",
        "interval_method",
        "lower_bound",
        "upper_bound",
        "violation_flag",
        "bound_width_or_proxy",
        "retained_coverage_proxy",
        "true_risk",
        "threshold",
        "status",
        "diagnostics_json",
        "enters_main_paper_comparison",
    ]
    unified_rows.sort(
        key=lambda r: (
            str(r["dataset_source"]),
            str(r["dataset_name"]),
            str(r["split_or_seed"]),
            float(r["alpha"]),
            int(r["accepted_set_size_n"]),
            int(r["observed_errors_k"]),
            str(r["interval_method"]),
        )
    )
    per_slice_path = task_root / "benchmark_per_slice.csv"
    write_csv(per_slice_path, unified_rows, per_slice_fields)
    safe_print(f"[write] {per_slice_path.name}")

    aggregate_rows = build_aggregate_rows(unified_rows)
    aggregate_fields = [
        "interval_method",
        "n_bin",
        "k_bin",
        "alpha",
        "n_rows",
        "n_regimes",
        "violation_rate",
        "violation_rate_ci_lo",
        "violation_rate_ci_hi",
        "violation_rate_bootstrap_lo",
        "violation_rate_bootstrap_hi",
        "mean_upper_bound",
        "mean_bound_width_or_proxy",
        "mean_retained_coverage_proxy",
        "mean_true_risk",
        "mean_excess_over_alpha",
        "upper_bound_bootstrap_lo",
        "upper_bound_bootstrap_hi",
    ]
    aggregate_path = task_root / "benchmark_aggregate_metrics.csv"
    write_csv(aggregate_path, aggregate_rows, aggregate_fields)
    safe_print(f"[write] {aggregate_path.name}")

    baseline_note = {
        "generated_at": now_utc(),
        "added_comparator": {
            "method": "agresti_coull",
            "type": "one_sided_upper_bound",
            "implementation": "Recomputed directly from accepted-set counts using the adjusted Wald/Agresti-Coull upper endpoint.",
            "formula_inputs": ["accepted_set_size_n", "observed_errors_k", "confidence"],
        },
        "available_methods_in_benchmark": sorted({row["interval_method"] for row in unified_rows}),
        "reconstruction_policy": {
            "raw_slice_artifacts_preferred": True,
            "retraining_performed": False,
            "parquet_optional": True,
        },
        "exclusions": exclusions,
    }
    baseline_note_path = task_root / "baseline_coverage_note.json"
    write_json(baseline_note_path, baseline_note)
    safe_print(f"[write] {baseline_note_path.name}")

    seeds = detect_research_seeds(aggregate_rows, task_root)
    if seeds:
        seed_path = task_root / ("research_seed.json" if len(seeds) == 1 else "research_seeds.json")
        payload: Any = seeds[0] if len(seeds) == 1 else seeds
        write_json(seed_path, payload)
        safe_print(f"[write] {seed_path.name}")

    task03_json_path = first_existing(paths["task03_json"])
    task03_json = read_json(task03_json_path) if task03_json_path is not None else None
    summary = {
        "status": "ok",
        "generated_at": now_utc(),
        "task_root": str(task_root),
        "artifacts_scanned": artifact_summary,
        "schema_report": schema_report,
        "sources_used": sorted({row["dataset_source"] for row in unified_rows}),
        "methods": sorted({row["interval_method"] for row in unified_rows}),
        "rows": {
            "per_slice": len(unified_rows),
            "aggregate": len(aggregate_rows),
            "added_baseline_rows": len(added_baseline_rows),
        },
        "outputs": {
            "per_slice_csv": per_slice_path.name,
            "aggregate_csv": aggregate_path.name,
            "baseline_note_json": baseline_note_path.name,
        },
        "key_metrics": {
            "overall_violation_rate_by_method": {
                method: sum(1 for row in unified_rows if row["interval_method"] == method and row["violation_flag"]) /
                max(1, sum(1 for row in unified_rows if row["interval_method"] == method))
                for method in sorted({row["interval_method"] for row in unified_rows})
            },
            "overall_mean_upper_bound_by_method": {
                method: (
                    sum(row["upper_bound"] for row in unified_rows if row["interval_method"] == method) /
                    max(1, sum(1 for row in unified_rows if row["interval_method"] == method))
                )
                for method in sorted({row["interval_method"] for row in unified_rows})
            },
            "agresti_coull_vs_existing_methods": {
                "agresti_coull_rows": sum(1 for row in unified_rows if row["interval_method"] == "agresti_coull"),
                "agresti_coull_violation_rate": (
                    sum(1 for row in unified_rows if row["interval_method"] == "agresti_coull" and row["violation_flag"]) /
                    max(1, sum(1 for row in unified_rows if row["interval_method"] == "agresti_coull"))
                ),
            },
        },
        "prior_reference": {
            "task03_methods": task03_json.get("methods") if isinstance(task03_json, dict) else None,
            "task03_violation_rates": task03_json.get("method_violation_rates") if isinstance(task03_json, dict) else None,
        },
        "exclusions": exclusions,
    }
    if seeds:
        summary["research_seeds"] = seeds
    write_json(task_root / "results.json", summary)
    safe_print("[done] benchmark recomputation completed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": now_utc(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise