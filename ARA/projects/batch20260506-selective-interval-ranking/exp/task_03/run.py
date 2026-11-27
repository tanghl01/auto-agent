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
import random
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
import pickle
from statistics import NormalDist
from typing import Any, Dict, Iterable, List, Optional, Tuple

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
    if not (0.0 <= q <= 1.0):
        raise ValueError(f"q must be in [0, 1], got {q}")
    if a <= 0.0 or b <= 0.0:
        raise ValueError(f"Beta parameters must be positive, got a={a}, b={b}")
    if q == 0.0:
        return 0.0
    if q == 1.0:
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
            return clamp01(x)
    return clamp01(x)


def empirical_quantile(values: List[float], q: float) -> float:
    if not values:
        raise ValueError("Cannot compute quantile of an empty sequence")
    if q <= 0.0:
        return float(min(values))
    if q >= 1.0:
        return float(max(values))
    sorted_values = sorted(float(v) for v in values)
    idx = math.ceil(q * len(sorted_values)) - 1
    idx = max(0, min(idx, len(sorted_values) - 1))
    return float(sorted_values[idx])


def standard_normal_quantile(q: float) -> float:
    return NormalDist().inv_cdf(q)


def wilson_upper(k: int, n: int, confidence: float) -> float:
    alpha = 1.0 - confidence
    z = standard_normal_quantile(1.0 - alpha)
    phat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = phat + z2 / (2.0 * n)
    rad = z * math.sqrt((phat * (1.0 - phat) / n) + (z2 / (4.0 * n * n)))
    return clamp01((center + rad) / denom)


def jeffreys_upper(k: int, n: int, confidence: float) -> float:
    alpha = 1.0 - confidence
    return clamp01(beta_ppf(1.0 - alpha, k + 0.5, n - k + 0.5))


def clopper_pearson_upper(k: int, n: int, confidence: float) -> float:
    if k >= n:
        return 1.0
    alpha = 1.0 - confidence
    return clamp01(beta_ppf(1.0 - alpha, k + 1.0, n - k))


def mean(values: Iterable[float]) -> Optional[float]:
    values = list(values)
    if not values:
        return None
    return float(sum(values) / len(values))


@dataclass
class BootstrapResult:
    upper: float
    status: str
    diagnostics: Dict[str, Any]


def bootstrap_upper_bounds(
    k: int,
    n: int,
    confidence: float,
    rng: random.Random,
    n_boot: int = 1000,
    include_smoothed: bool = True,
) -> Dict[str, BootstrapResult]:
    alpha = 1.0 - confidence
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

    perc = clamp01(empirical_quantile(samples, confidence))
    basic_q = empirical_quantile(samples, alpha)
    basic = clamp01(2.0 * p_hat - basic_q)

    prop_less_raw = sum(1 for x in samples if x < p_hat) / n_boot
    prop_less = min(max(prop_less_raw, 1e-12), 1.0 - 1e-12)
    z0 = standard_normal_quantile(prop_less)
    z0_status = "degenerate_resamples" if degenerate else "ok"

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

    z_alpha = standard_normal_quantile(confidence)
    denom_term = 1.0 - accel * (z0 + z_alpha)
    if abs(denom_term) < 1e-12:
        adjusted = confidence
        bca_status = f"{z0_status}|{accel_status}|adjustment_singularity"
    else:
        adjusted = NormalDist().cdf(z0 + (z0 + z_alpha) / denom_term)
        bca_status = "ok" if (not degenerate and accel_status == "ok") else f"{z0_status}|{accel_status}"
    adjusted = min(max(adjusted, 0.0), 1.0)
    bca = clamp01(empirical_quantile(samples, adjusted))

    out = {
        "bootstrap_percentile": BootstrapResult(
            upper=perc,
            status="degenerate_resamples" if degenerate else "ok",
            diagnostics=dict(diagnostics),
        ),
        "bootstrap_basic": BootstrapResult(
            upper=basic,
            status="degenerate_resamples" if degenerate else "ok",
            diagnostics=dict(diagnostics),
        ),
        "bootstrap_bca": BootstrapResult(
            upper=bca,
            status=bca_status,
            diagnostics={
                **diagnostics,
                "z0": float(z0),
                "acceleration": float(accel),
                "adjusted_quantile": float(adjusted),
                "prop_less": float(prop_less_raw),
            },
        ),
    }

    if include_smoothed:
        smoothed_ps = [rng.betavariate(k + 0.5, n - k + 0.5) for _ in range(n_boot)]
        out["bootstrap_smoothed"] = BootstrapResult(
            upper=clamp01(empirical_quantile(smoothed_ps, confidence)),
            status="ok",
            diagnostics={
                "B": int(n_boot),
                "sample_min": float(min(smoothed_ps)),
                "sample_max": float(max(smoothed_ps)),
                "note": "beta_smoothed_parametric_bootstrap",
            },
        )
    return out


def compute_interval_bounds(
    k: int,
    n: int,
    confidence: float,
    rng: random.Random,
    n_boot: int,
) -> Dict[str, Dict[str, Any]]:
    methods: Dict[str, Dict[str, Any]] = {
        "wilson": {"upper_bound": wilson_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
        "jeffreys": {"upper_bound": jeffreys_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
        "clopper_pearson": {"upper_bound": clopper_pearson_upper(k, n, confidence), "status": "ok", "diagnostics": {}},
    }
    boot_methods = bootstrap_upper_bounds(k, n, confidence, rng=rng, n_boot=n_boot, include_smoothed=True)
    for name, result in boot_methods.items():
        methods[name] = {
            "upper_bound": float(result.upper),
            "status": result.status,
            "diagnostics": result.diagnostics,
        }
    return methods


def discover_manifest(task_dir: Path) -> Dict[str, Any]:
    candidates = [
        task_dir / "experiment_manifest.json",
        task_dir.parent / "task_01" / "datasets" / "manifest.json",
        task_dir.parent / "task_01" / "results.json",
    ]
    for path in candidates:
        if not path.exists():
            continue
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            info: Dict[str, Any] = {
                "path": os.path.relpath(path, task_dir),
                "exists": True,
                "top_level_type": type(data).__name__,
            }
            if isinstance(data, dict):
                info["top_level_keys"] = sorted(data.keys())
                dataset_count = None
                if "datasets" in data and isinstance(data["datasets"], list):
                    dataset_count = len(data["datasets"])
                info["dataset_count"] = dataset_count
            return {"selected_manifest": info, "data": data}
        except Exception as exc:
            return {
                "selected_manifest": {
                    "path": os.path.relpath(path, task_dir),
                    "exists": True,
                    "error": f"{type(exc).__name__}: {exc}",
                },
                "data": None,
            }
    return {"selected_manifest": {"path": None, "exists": False}, "data": None}


def discover_interval_reference(task_dir: Path) -> Dict[str, Any]:
    path = task_dir.parent / "task_02" / "results.json"
    if not path.exists():
        return {"path": os.path.relpath(path, task_dir), "exists": False, "methods": []}
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        methods = []
        if isinstance(data, dict):
            raw_methods = data.get("methods", [])
            if isinstance(raw_methods, list):
                methods = [str(x) for x in raw_methods]
        return {
            "path": os.path.relpath(path, task_dir),
            "exists": True,
            "top_level_keys": sorted(data.keys()) if isinstance(data, dict) else None,
            "methods": methods,
        }
    except Exception as exc:
        return {
            "path": os.path.relpath(path, task_dir),
            "exists": True,
            "error": f"{type(exc).__name__}: {exc}",
            "methods": [],
        }


def make_regime_name(params: Dict[str, Any]) -> str:
    parts = [
        f"n{params['n_accept_target']}",
        f"r{int(round(params['true_error_rate'] * 1000))}",
        f"ov{params['score_overlap']}",
        f"q{params['quantization_levels']}",
        f"imb{int(round(params['imbalance'] * 100))}",
        f"disp{params['overdispersion_strength']}",
        f"mis{params['miscalibration']}",
    ]
    return "_".join(parts)


def beta_from_mean_and_strength(mean: float, strength: float) -> Tuple[float, float]:
    mean = clamp01(mean)
    strength = max(float(strength), 1e-6)
    return max(mean * strength, 1e-6), max((1.0 - mean) * strength, 1e-6)


def quantize_scores(scores: List[float], levels: int) -> List[float]:
    if levels <= 1:
        return [0.0 for _ in scores]
    out = []
    denom = levels - 1
    for score in scores:
        clipped = clamp01(score)
        out.append(round(clipped * denom) / denom)
    return out


def sample_labels(
    n: int,
    imbalance: float,
    n_classes: int,
    rng: random.Random,
) -> List[int]:
    if n_classes < 2:
        raise ValueError("n_classes must be at least 2")
    imbalance = float(min(max(imbalance, 0.0), 0.95))
    major = 1.0 / n_classes + imbalance * (1.0 - 1.0 / n_classes)
    remaining = max(1.0 - major, 1e-8)
    probs = [major] + [remaining / (n_classes - 1)] * (n_classes - 1)
    total = sum(probs)
    probs = [p / total for p in probs]
    classes = list(range(n_classes))
    return rng.choices(classes, weights=probs, k=n)


def simulate_split(
    n: int,
    true_error_rate: float,
    score_overlap: str,
    quantization_levels: int,
    imbalance: float,
    overdispersion_strength: float,
    miscalibration: str,
    n_classes: int,
    rng: random.Random,
) -> Dict[str, List[Any]]:
    labels = sample_labels(n=n, imbalance=imbalance, n_classes=n_classes, rng=rng)
    err_alpha, err_beta = beta_from_mean_and_strength(true_error_rate, overdispersion_strength)
    incorrect: List[bool] = []
    correct: List[bool] = []
    base_score: List[float] = []

    overlap_settings = {
        "low": ((14.0, 2.0), (3.0, 11.0)),
        "medium": ((10.0, 4.0), (4.0, 8.0)),
        "high": ((8.0, 5.0), (5.0, 7.0)),
    }
    if score_overlap not in overlap_settings:
        raise ValueError(f"Unknown score_overlap={score_overlap}")
    correct_shape, incorrect_shape = overlap_settings[score_overlap]
    for _ in range(n):
        per_example_error = rng.betavariate(err_alpha, err_beta)
        is_incorrect = rng.random() < per_example_error
        incorrect.append(is_incorrect)
        correct.append(not is_incorrect)
        if is_incorrect:
            base_score.append(rng.betavariate(incorrect_shape[0], incorrect_shape[1]))
        else:
            base_score.append(rng.betavariate(correct_shape[0], correct_shape[1]))

    if miscalibration == "none":
        score = list(base_score)
    elif miscalibration == "overconfident":
        score = [(s ** 0.45 if incorrect[i] else s ** 0.75) for i, s in enumerate(base_score)]
    elif miscalibration == "underconfident":
        score = [(s ** 0.85 if incorrect[i] else s ** 1.35) for i, s in enumerate(base_score)]
    elif miscalibration == "reversed_tail":
        score = list(base_score)
        for i in range(n):
            if correct[i] and rng.random() < 0.15:
                score[i] *= 0.55
            elif incorrect[i] and rng.random() < 0.35:
                score[i] = 0.45 + 0.55 * score[i]
    else:
        raise ValueError(f"Unknown miscalibration={miscalibration}")

    score = quantize_scores([clamp01(s) for s in score], quantization_levels)
    return {
        "labels": labels,
        "incorrect": [1 if x else 0 for x in incorrect],
        "correct": [1 if x else 0 for x in correct],
        "score": [float(x) for x in score],
    }


def choose_threshold(scores: List[float], n_accept_target: int) -> float:
    if not scores:
        raise ValueError("scores is empty")
    n_accept_target = int(max(1, min(n_accept_target, len(scores))))
    ordered = sorted(scores)
    kth_index = len(scores) - n_accept_target
    return float(ordered[kth_index])


def evaluate_threshold(scores: List[float], incorrect: List[int], threshold: float) -> Dict[str, Any]:
    accepted_indices = [i for i, score in enumerate(scores) if score >= threshold]
    accepted_count = int(len(accepted_indices))
    if accepted_count <= 0:
        return {
            "accepted_count": 0,
            "error_count": 0,
            "empirical_risk": None,
            "score_min": None,
            "score_max": None,
        }
    accepted_errors = [incorrect[i] for i in accepted_indices]
    return {
        "accepted_count": accepted_count,
        "error_count": int(sum(accepted_errors)),
        "empirical_risk": float(sum(accepted_errors) / accepted_count),
        "score_min": float(min(scores[i] for i in accepted_indices)),
        "score_max": float(max(scores[i] for i in accepted_indices)),
    }


def try_write_parquet(rows: List[Dict[str, Any]], path: Path) -> Dict[str, Any]:
    try:
        import pandas as pd  # type: ignore

        df = pd.DataFrame(rows)
        df.to_parquet(path, index=False)
        return {"path": path.name, "format": "parquet", "ok": True}
    except Exception as exc:
        fallback_csv = path.with_suffix(".csv")
        if rows:
            with fallback_csv.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
        else:
            fallback_csv.write_text("", encoding="utf-8")
        fallback_pickle = path.with_suffix(".pkl")
        with fallback_pickle.open("wb") as handle:
            pickle.dump(rows, handle)
        return {
            "path": path.name,
            "format": "fallback",
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "fallback_csv": fallback_csv.name,
            "fallback_pickle": fallback_pickle.name,
        }


def summarize_trial_results(
    trial_rows: List[Dict[str, Any]],
    bootstrap_logs: List[Dict[str, Any]],
    manifest_info: Dict[str, Any],
    interval_reference: Dict[str, Any],
    output_status: Dict[str, Any],
) -> Dict[str, Any]:
    columns = list(trial_rows[0].keys()) if trial_rows else []
    method_names = sorted({str(row["method"]) for row in trial_rows if "method" in row})
    coverage_cols = sorted([col for col in columns if col.startswith("accepted_") or col.startswith("calib_") or col.startswith("test_")])
    metric_cols = sorted([col for col in columns if col.endswith("_risk") or col.endswith("_bound") or col.endswith("_rate") or col.endswith("_count")])
    violation_summary = {}
    if trial_rows and "method" in columns and "violation" in columns:
        bucket: Dict[str, List[float]] = {}
        for row in trial_rows:
            val = row.get("violation")
            if val is None:
                continue
            bucket.setdefault(str(row["method"]), []).append(1.0 if bool(val) else 0.0)
        violation_summary = {key: float(sum(vals) / len(vals)) for key, vals in sorted(bucket.items())}
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "manifest": manifest_info,
        "interval_reference": interval_reference,
        "output_status": output_status,
        "n_trials": len({int(row["trial_id"]) for row in trial_rows}) if trial_rows and "trial_id" in columns else 0,
        "n_rows": int(len(trial_rows)),
        "methods": method_names,
        "method_violation_rates": violation_summary,
        "coverage_like_columns": coverage_cols,
        "metric_like_columns": metric_cols,
        "bootstrap_log_count": int(len(bootstrap_logs)),
        "regime_count": len({str(row["regime_name"]) for row in trial_rows}) if trial_rows and "regime_name" in columns else 0,
        "n_accept_values": sorted({int(row["n_accept_target"]) for row in trial_rows}) if trial_rows and "n_accept_target" in columns else [],
        "observed_k_values": sorted({int(row["calib_error_count"]) for row in trial_rows}) if trial_rows and "calib_error_count" in columns else [],
    }


def detect_research_seeds(trial_rows: List[Dict[str, Any]], output_status: Dict[str, Any]) -> List[Dict[str, Any]]:
    seeds: List[Dict[str, Any]] = []
    if not trial_rows:
        return seeds
    needed = {"method", "violation", "n_accept_target", "calib_error_count", "quantization_levels", "score_overlap", "bootstrap_problem"}
    if not needed.issubset(trial_rows[0].keys()):
        return seeds
    boundary_slice = [
        row for row in trial_rows
        if int(row["n_accept_target"]) in [5, 8, 10, 12, 20, 30]
        and int(row["calib_error_count"]) in [0, 1]
        and int(row["quantization_levels"]) <= 5
        and str(row["score_overlap"]) == "high"
    ]
    if not boundary_slice:
        return seeds
    grouped: Dict[str, List[float]] = {}
    for row in boundary_slice:
        if row["violation"] is None:
            continue
        grouped.setdefault(str(row["method"]), []).append(1.0 if bool(row["violation"]) else 0.0)
    grouped_means = {k: float(sum(v) / len(v)) for k, v in grouped.items() if v}
    if "bootstrap_percentile" in grouped_means and "jeffreys" in grouped_means:
        gap = float(grouped_means["bootstrap_percentile"] - grouped_means["jeffreys"])
        if gap >= 0.08:
            seeds.append(
                {
                    "title": "Bootstrap percentile undercovers on tied tiny accepted sets",
                    "summary": "In tiny accepted sets with heavy score quantization and high score overlap, the non-smoothed percentile bootstrap violated substantially more often than Jeffreys.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "slice": {
                            "n_accept_target": [5, 8, 10, 12, 20, 30],
                            "calib_error_count": [0, 1],
                            "quantization_levels_max": 5,
                            "score_overlap": "high",
                        },
                        "violation_rate_gap": gap,
                    },
                    "follow_up_questions": [
                        "Does tie-aware randomization or threshold jitter remove the gap?",
                        "Is the issue driven more by quantization or by zero/one-error boundary conditioning?",
                        "How much of the gap remains under larger calibration pools with the same accepted-set size?",
                    ],
                    "tags": ["selective_prediction", "bootstrap", "tiny_n", "ties", "undercoverage"],
                    "confidence": 0.75,
                    "evidence_paths": [output_status["trial_results_path"], output_status["summary_path"], output_status["bootstrap_logs_path"]],
                }
            )

    unstable = [
        row for row in boundary_slice
        if str(row["method"]) in ["bootstrap_basic", "bootstrap_percentile", "bootstrap_bca"]
        and bool(row["bootstrap_problem"])
    ]
    if unstable and float(len(unstable)) / float(max(len(boundary_slice), 1)) >= 0.2:
        seeds.append(
            {
                "title": "Bootstrap diagnostics collapse frequently in boundary-conditioned threshold calibration",
                "summary": "Boundary-conditioned accepted sets with k in {0,1} produced a high fraction of degenerate or unstable bootstrap diagnostics.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "problem_fraction": float(len(unstable)) / float(max(len(boundary_slice), 1)),
                    "n_problem_rows": int(len(unstable)),
                },
                "follow_up_questions": [
                    "Can a beta-binomial or Bayesian posterior bootstrap replace empirical resampling here?",
                    "Which bootstrap variant fails first as overdispersion increases?",
                    "Should threshold-based selective calibration avoid raw bootstrap methods for tiny accepted sets?",
                ],
                "tags": ["bootstrap", "degeneracy", "boundary_case", "selective_prediction"],
                "confidence": 0.7,
                "evidence_paths": [output_status["trial_results_path"], output_status["bootstrap_logs_path"]],
            }
        )

    return seeds


def write_summary_csv(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    rows = list(rows)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def aggregate_summary(rows: List[Dict[str, Any]], group_cols: List[str]) -> List[Dict[str, Any]]:
    buckets: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for row in rows:
        key = tuple(row[col] for col in group_cols)
        buckets.setdefault(key, []).append(row)

    out: List[Dict[str, Any]] = []
    for key, group in buckets.items():
        summary = {col: key[i] for i, col in enumerate(group_cols)}
        summary["n_trials"] = len({int(r["trial_id"]) for r in group})
        summary["mean_calib_accepted"] = float(sum(float(r["calib_accepted_count"]) for r in group) / len(group))
        summary["mean_test_accepted"] = float(sum(float(r["test_accepted_count"]) for r in group) / len(group))
        summary["mean_test_true_risk"] = float(sum(float(r["test_true_risk"]) for r in group if r["test_true_risk"] is not None) / max(sum(1 for r in group if r["test_true_risk"] is not None), 1))
        summary["mean_upper_bound"] = float(sum(float(r["upper_bound"]) for r in group) / len(group))
        summary["mean_bound_slack"] = float(sum(float(r["bound_slack"]) for r in group if r["bound_slack"] is not None) / max(sum(1 for r in group if r["bound_slack"] is not None), 1))
        summary["empirical_violation_rate"] = float(sum(1.0 if bool(r["violation"]) else 0.0 for r in group if r["violation"] is not None) / max(sum(1 for r in group if r["violation"] is not None), 1))
        summary["bootstrap_problem_rate"] = float(sum(1.0 if bool(r["bootstrap_problem"]) else 0.0 for r in group) / len(group))
        summary["mean_tie_excess"] = float(sum(float(r["calib_tie_excess"]) for r in group) / len(group))
        out.append(summary)
    out.sort(key=lambda r: (r["n_accept_target"], r["calib_error_count"], r["true_error_rate"], str(r["score_overlap"]), r["quantization_levels"], str(r["method"])))
    return out


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir.parent.parent
    safe_print(f"[start] synthetic selective prediction stress tests in {task_dir}")

    manifest_bundle = discover_manifest(task_dir)
    interval_reference = discover_interval_reference(task_dir)

    seed = 20260507
    random.seed(seed)
    py_rng = random.Random(seed)

    confidence = 0.9
    n_boot = 400
    calib_pool_size = 180
    test_size = 10000
    n_classes = 5
    replicates = 6

    grid = {
        "n_accept_target": [5, 8, 10, 12, 20, 30],
        "true_error_rate": [0.02, 0.05, 0.10, 0.20],
        "score_overlap": ["low", "high"],
        "quantization_levels": [3, 17],
        "imbalance": [0.0, 0.6],
        "overdispersion_strength": [6.0, 50.0],
        "miscalibration": ["none", "reversed_tail"],
    }

    schedule = list(
        product(
            grid["n_accept_target"],
            grid["true_error_rate"],
            grid["score_overlap"],
            grid["quantization_levels"],
            grid["imbalance"],
            grid["overdispersion_strength"],
            grid["miscalibration"],
        )
    )
    total_trials = len(schedule) * replicates
    safe_print(f"[plan] regimes={len(schedule)} replicates={replicates} total_trials={total_trials}")

    rows: List[Dict[str, Any]] = []
    bootstrap_logs: List[Dict[str, Any]] = []
    trial_id = 0

    for regime_index, combo in enumerate(schedule, start=1):
        regime_params = {
            "n_accept_target": int(combo[0]),
            "true_error_rate": float(combo[1]),
            "score_overlap": str(combo[2]),
            "quantization_levels": int(combo[3]),
            "imbalance": float(combo[4]),
            "overdispersion_strength": float(combo[5]),
            "miscalibration": str(combo[6]),
        }
        regime_name = make_regime_name(regime_params)
        if regime_index == 1 or regime_index % 25 == 0:
            safe_print(f"[regime] {regime_index}/{len(schedule)} {regime_name}")

        for rep in range(replicates):
            trial_id += 1
            calib = simulate_split(
                n=calib_pool_size,
                true_error_rate=regime_params["true_error_rate"],
                score_overlap=regime_params["score_overlap"],
                quantization_levels=regime_params["quantization_levels"],
                imbalance=regime_params["imbalance"],
                overdispersion_strength=regime_params["overdispersion_strength"],
                miscalibration=regime_params["miscalibration"],
                n_classes=n_classes,
                rng=py_rng,
            )
            test = simulate_split(
                n=test_size,
                true_error_rate=regime_params["true_error_rate"],
                score_overlap=regime_params["score_overlap"],
                quantization_levels=regime_params["quantization_levels"],
                imbalance=regime_params["imbalance"],
                overdispersion_strength=regime_params["overdispersion_strength"],
                miscalibration=regime_params["miscalibration"],
                n_classes=n_classes,
                rng=py_rng,
            )

            threshold = choose_threshold(calib["score"], regime_params["n_accept_target"])
            calib_eval = evaluate_threshold(calib["score"], calib["incorrect"], threshold)
            test_eval = evaluate_threshold(test["score"], test["incorrect"], threshold)

            accepted_n = int(calib_eval["accepted_count"])
            if accepted_n <= 0:
                continue
            k = int(calib_eval["error_count"])
            method_bounds = compute_interval_bounds(k=k, n=accepted_n, confidence=confidence, rng=py_rng, n_boot=n_boot)

            tie_excess = int(accepted_n - regime_params["n_accept_target"])
            for method, payload in method_bounds.items():
                upper_bound = float(payload["upper_bound"])
                test_risk = test_eval["empirical_risk"]
                violation = None if test_risk is None else bool(test_risk > upper_bound + 1e-12)
                status = str(payload["status"])
                diagnostics = payload["diagnostics"]
                bootstrap_problem = method.startswith("bootstrap_") and status != "ok"
                row = {
                    "trial_id": int(trial_id),
                    "replicate_id": int(rep),
                    "regime_id": int(regime_index),
                    "regime_name": regime_name,
                    "method": method,
                    "confidence": float(confidence),
                    "n_accept_target": int(regime_params["n_accept_target"]),
                    "true_error_rate": float(regime_params["true_error_rate"]),
                    "score_overlap": regime_params["score_overlap"],
                    "quantization_levels": int(regime_params["quantization_levels"]),
                    "imbalance": float(regime_params["imbalance"]),
                    "overdispersion_strength": float(regime_params["overdispersion_strength"]),
                    "miscalibration": regime_params["miscalibration"],
                    "calib_pool_size": int(calib_pool_size),
                    "threshold": float(threshold),
                    "calib_accepted_count": int(accepted_n),
                    "calib_error_count": int(k),
                    "calib_empirical_risk": float(calib_eval["empirical_risk"]) if calib_eval["empirical_risk"] is not None else None,
                    "calib_tie_excess": int(tie_excess),
                    "test_accepted_count": int(test_eval["accepted_count"]),
                    "test_error_count": int(test_eval["error_count"]),
                    "test_true_risk": float(test_risk) if test_risk is not None else None,
                    "upper_bound": upper_bound,
                    "bound_slack": None if test_risk is None else float(upper_bound - test_risk),
                    "violation": violation,
                    "status": status,
                    "bootstrap_problem": bool(bootstrap_problem),
                    "diagnostics_json": json.dumps(diagnostics, sort_keys=True),
                }
                rows.append(row)

                if bootstrap_problem or ("bootstrap_" in method and diagnostics.get("unique_values", 2) <= 2):
                    bootstrap_logs.append(
                        {
                            "trial_id": int(trial_id),
                            "replicate_id": int(rep),
                            "regime_id": int(regime_index),
                            "regime_name": regime_name,
                            "method": method,
                            "status": status,
                            "n_accept_target": int(regime_params["n_accept_target"]),
                            "calib_accepted_count": int(accepted_n),
                            "calib_error_count": int(k),
                            "threshold": float(threshold),
                            "quantization_levels": int(regime_params["quantization_levels"]),
                            "score_overlap": regime_params["score_overlap"],
                            "miscalibration": regime_params["miscalibration"],
                            "true_error_rate": float(regime_params["true_error_rate"]),
                            "overdispersion_strength": float(regime_params["overdispersion_strength"]),
                            "diagnostics": diagnostics,
                        }
                    )

            if trial_id % 250 == 0:
                safe_print(f"[progress] completed_trials={trial_id}/{total_trials} rows={len(rows)}")

    if not rows:
        raise RuntimeError("No trial rows were generated")

    group_cols = [
        "n_accept_target",
        "calib_error_count",
        "true_error_rate",
        "score_overlap",
        "quantization_levels",
        "imbalance",
        "overdispersion_strength",
        "miscalibration",
        "method",
    ]
    summary_rows = aggregate_summary(rows, group_cols)
    summary_path = task_dir / "synthetic_regime_summary.csv"
    write_summary_csv(summary_path, summary_rows)

    trial_results_path = task_dir / "synthetic_trial_results.parquet"
    trial_write_status = try_write_parquet(rows, trial_results_path)

    bootstrap_log_path = task_dir / "Bootstrap_instability_logs.json"
    with bootstrap_log_path.open("w", encoding="utf-8") as handle:
        json.dump(bootstrap_logs, handle, indent=2, sort_keys=True)

    output_status = {
        "trial_results_path": trial_results_path.name,
        "trial_results_write": trial_write_status,
        "summary_path": summary_path.name,
        "bootstrap_logs_path": bootstrap_log_path.name,
    }
    results = summarize_trial_results(
        trial_rows=rows,
        bootstrap_logs=bootstrap_logs,
        manifest_info=manifest_bundle["selected_manifest"],
        interval_reference=interval_reference,
        output_status=output_status,
    )

    seeds = detect_research_seeds(trial_rows=rows, output_status=output_status)
    if seeds:
        results["research_seeds"] = seeds
        seed_path = task_dir / ("research_seed.json" if len(seeds) == 1 else "research_seeds.json")
        with seed_path.open("w", encoding="utf-8") as handle:
            json.dump(seeds[0] if len(seeds) == 1 else seeds, handle, indent=2, sort_keys=True)
        results["research_seed_file"] = seed_path.name

    results_path = task_dir / "results.json"
    with results_path.open("w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2, sort_keys=True)

    safe_print(f"[done] rows={len(rows)} regimes={len({row['regime_name'] for row in rows})} results={results_path.name}")
    if not trial_write_status.get("ok", False):
        safe_print(f"[note] parquet unavailable; wrote fallbacks {trial_write_status.get('fallback_csv')} and {trial_write_status.get('fallback_pickle')}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        task_dir = Path(__file__).resolve().parent
        error_payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            with (task_dir / "results.json").open("w", encoding="utf-8") as handle:
                json.dump(error_payload, handle, indent=2, sort_keys=True)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise