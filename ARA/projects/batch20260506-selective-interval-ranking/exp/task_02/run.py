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
import random
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist
from typing import Any, Dict, List


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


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
        raise ValueError("Cannot compute a quantile of an empty sequence")
    if q <= 0.0:
        return float(min(values))
    if q >= 1.0:
        return float(max(values))
    sorted_values = sorted(float(v) for v in values)
    idx = math.ceil(q * len(sorted_values)) - 1
    if idx < 0:
        idx = 0
    if idx >= len(sorted_values):
        idx = len(sorted_values) - 1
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


def binomial_sample(rng: random.Random, n: int, p: float) -> int:
    try:
        return rng.binomialvariate(n=n, p=p)
    except AttributeError:
        total = 0
        for _ in range(n):
            if rng.random() < p:
                total += 1
        return total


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
    B: int = 1000,
    smoothed: bool = True,
) -> Dict[str, BootstrapResult]:
    alpha = 1.0 - confidence
    p_hat = k / n
    samples = [binomial_sample(rng, n, p_hat) / n for _ in range(B)]
    unique_count = len(set(samples))
    degenerate = unique_count == 1
    diagnostics = {
        "B": int(B),
        "unique_values": int(unique_count),
        "degenerate": bool(degenerate),
        "sample_min": float(min(samples)),
        "sample_max": float(max(samples)),
    }

    perc = clamp01(empirical_quantile(samples, confidence))
    basic_q = empirical_quantile(samples, alpha)
    basic = clamp01(2.0 * p_hat - basic_q)

    prop_less_raw = sum(1 for x in samples if x < p_hat) / B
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
        bca_status = "ok" if not degenerate and accel_status == "ok" else f"{z0_status}|{accel_status}"
    adjusted = min(max(adjusted, 0.0), 1.0)
    bca = clamp01(empirical_quantile(samples, adjusted))

    result = {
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

    if smoothed:
        smoothed_ps = [rng.betavariate(k + 0.5, n - k + 0.5) for _ in range(B)]
        result["bootstrap_smoothed"] = BootstrapResult(
            upper=clamp01(empirical_quantile(smoothed_ps, confidence)),
            status="ok",
            diagnostics={
                "B": int(B),
                "sample_min": float(min(smoothed_ps)),
                "sample_max": float(max(smoothed_ps)),
                "note": "beta_smoothed_parametric_bootstrap",
            },
        )

    return result


def evaluate_case(
    n: int,
    k: int,
    confidence: float,
    rng: random.Random,
    B: int,
    include_smoothed: bool,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    classical = {
        "wilson": wilson_upper(k, n, confidence),
        "jeffreys": jeffreys_upper(k, n, confidence),
        "clopper_pearson": clopper_pearson_upper(k, n, confidence),
    }
    for method, bound in classical.items():
        rows.append(
            {
                "n": n,
                "k": k,
                "confidence": confidence,
                "alpha": 1.0 - confidence,
                "method": method,
                "upper_bound": float(bound),
                "status": "ok",
                "is_boundary_case": k == 0 or k == n,
                "diagnostics_json": "{}",
            }
        )
    boot = bootstrap_upper_bounds(k, n, confidence, rng=rng, B=B, smoothed=include_smoothed)
    for method, outcome in boot.items():
        rows.append(
            {
                "n": n,
                "k": k,
                "confidence": confidence,
                "alpha": 1.0 - confidence,
                "method": method,
                "upper_bound": float(outcome.upper),
                "status": outcome.status,
                "is_boundary_case": k == 0 or k == n,
                "diagnostics_json": json.dumps(outcome.diagnostics, sort_keys=True),
            }
        )
    return rows


def grouped(rows: List[Dict[str, Any]], key_names: List[str]) -> Dict[tuple, List[Dict[str, Any]]]:
    out: Dict[tuple, List[Dict[str, Any]]] = {}
    for row in rows:
        key = tuple(row[name] for name in key_names)
        out.setdefault(key, []).append(row)
    return out


def monotonicity_checks(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    eps = 1e-10
    methods = sorted({row["method"] for row in rows})
    results: Dict[str, Any] = {}

    for method in methods:
        mrows = [row for row in rows if row["method"] == method]
        k_failures: List[Dict[str, Any]] = []
        conf_failures: List[Dict[str, Any]] = []
        boundary_issues: List[Dict[str, Any]] = []

        by_conf_n = grouped(mrows, ["confidence", "n"])
        for (confidence, n), group_rows in by_conf_n.items():
            ordered = sorted(group_rows, key=lambda r: r["k"])
            for left, right in zip(ordered, ordered[1:]):
                if right["upper_bound"] + eps < left["upper_bound"]:
                    k_failures.append(
                        {
                            "n": int(n),
                            "confidence": float(confidence),
                            "k_left": int(left["k"]),
                            "k_right": int(right["k"]),
                            "bound_left": float(left["upper_bound"]),
                            "bound_right": float(right["upper_bound"]),
                        }
                    )

        by_n_k = grouped(mrows, ["n", "k"])
        for (n, k), group_rows in by_n_k.items():
            ordered = sorted(group_rows, key=lambda r: r["confidence"])
            for left, right in zip(ordered, ordered[1:]):
                if right["upper_bound"] + eps < left["upper_bound"]:
                    conf_failures.append(
                        {
                            "n": int(n),
                            "k": int(k),
                            "confidence_low": float(left["confidence"]),
                            "confidence_high": float(right["confidence"]),
                            "bound_low": float(left["upper_bound"]),
                            "bound_high": float(right["upper_bound"]),
                        }
                    )

        invalid_rows = [
            row for row in mrows if (not math.isfinite(row["upper_bound"])) or row["upper_bound"] < 0.0 or row["upper_bound"] > 1.0
        ]

        by_conf = grouped(mrows, ["confidence"])
        for (confidence,), group_rows in by_conf.items():
            zero_rows = [row for row in group_rows if row["k"] == 0]
            for row in zero_rows:
                if (not math.isfinite(row["upper_bound"])) or row["upper_bound"] < -eps or row["upper_bound"] > 1.0 + eps:
                    boundary_issues.append(
                        {
                            "type": "k0_out_of_range",
                            "n": int(row["n"]),
                            "confidence": float(confidence),
                            "value": float(row["upper_bound"]),
                        }
                    )
            full_rows = [row for row in group_rows if row["k"] == row["n"]]
            for row in full_rows:
                if (not math.isfinite(row["upper_bound"])) or row["upper_bound"] < -eps or row["upper_bound"] > 1.0 + eps:
                    boundary_issues.append(
                        {
                            "type": "kn_out_of_range",
                            "n": int(row["n"]),
                            "confidence": float(confidence),
                            "value": float(row["upper_bound"]),
                        }
                    )

        status_counts: Dict[str, int] = {}
        for row in mrows:
            status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1

        results[method] = {
            "k_monotone_pass": len(k_failures) == 0,
            "confidence_monotone_pass": len(conf_failures) == 0,
            "bounds_in_unit_interval_pass": len(invalid_rows) == 0,
            "bounds_finite_pass": all(math.isfinite(row["upper_bound"]) for row in mrows),
            "boundary_cases_pass": len(boundary_issues) == 0,
            "k_monotonicity_failures": k_failures,
            "confidence_monotonicity_failures": conf_failures,
            "boundary_issues": boundary_issues,
            "status_counts": status_counts,
        }

    strict_methods = [
        "wilson",
        "jeffreys",
        "clopper_pearson",
        "bootstrap_percentile",
        "bootstrap_basic",
        "bootstrap_bca",
    ]
    strict_overall_pass = all(
        results[method]["k_monotone_pass"]
        and results[method]["confidence_monotone_pass"]
        and results[method]["bounds_in_unit_interval_pass"]
        and results[method]["bounds_finite_pass"]
        and results[method]["boundary_cases_pass"]
        for method in strict_methods
        if method in results
    )
    optional_method_notes = {}
    if "bootstrap_smoothed" in results:
        optional_method_notes["bootstrap_smoothed"] = {
            "included_in_strict_overall_pass": False,
            "reason": "Optional stochastic diagnostic; Monte Carlo noise can induce small monotonicity violations even when bounds stay finite and in-range.",
        }
    return {
        "overall_pass": strict_overall_pass,
        "strict_methods": strict_methods,
        "methods": results,
        "optional_method_notes": optional_method_notes,
    }


def load_manifest(task_dir: Path) -> Dict[str, Any]:
    manifest_path = task_dir / "experiment_manifest.json"
    if not manifest_path.exists():
        return {"path": "experiment_manifest.json", "exists": False, "data": None}
    try:
        with manifest_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            "path": "experiment_manifest.json",
            "exists": True,
            "top_level_type": type(data).__name__,
            "top_level_keys": sorted(data.keys()) if isinstance(data, dict) else None,
            "data": data if isinstance(data, dict) else None,
        }
    except Exception as exc:
        return {"path": "experiment_manifest.json", "exists": True, "error": f"{type(exc).__name__}: {exc}"}


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    fieldnames = ["n", "k", "confidence", "alpha", "method", "upper_bound", "status", "is_boundary_case", "diagnostics_json"]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def summarize_results(rows: List[Dict[str, Any]], manifest_info: Dict[str, Any]) -> Dict[str, Any]:
    status_counts: Dict[str, int] = {}
    methods = sorted({row["method"] for row in rows})
    case_keys = {(row["n"], row["k"], row["confidence"]) for row in rows}
    bootstrap_problem_rows = [row for row in rows if row["status"] != "ok"]
    for row in rows:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
    return {
        "manifest": manifest_info,
        "n_cases": len(case_keys),
        "n_rows": len(rows),
        "methods": methods,
        "confidence_levels": sorted({row["confidence"] for row in rows}),
        "n_values": sorted({row["n"] for row in rows}),
        "status_counts": status_counts,
        "bootstrap_problem_case_count": len(bootstrap_problem_rows),
        "bootstrap_problem_examples": bootstrap_problem_rows[:10],
    }


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    manifest_info = load_manifest(task_dir)
    safe_print(f"[info] task_dir={task_dir}")
    safe_print(f"[info] manifest_exists={manifest_info.get('exists', False)}")

    n_grid = [5, 8, 10, 12, 20, 30]
    confidence_levels = [0.80, 0.90, 0.95, 0.99]
    bootstrap_B = 1000
    include_smoothed = True
    seed = 314159
    rng = random.Random(seed)

    rows: List[Dict[str, Any]] = []
    total_cases = sum(n + 1 for n in n_grid) * len(confidence_levels)
    case_counter = 0

    for confidence in confidence_levels:
        safe_print(f"[info] confidence={confidence:.2f}")
        for n in n_grid:
            for k in range(n + 1):
                case_counter += 1
                if case_counter == 1 or case_counter % 25 == 0 or case_counter == total_cases:
                    safe_print(f"[progress] case={case_counter}/{total_cases} n={n} k={k} conf={confidence:.2f}")
                rows.extend(evaluate_case(n=n, k=k, confidence=confidence, rng=rng, B=bootstrap_B, include_smoothed=include_smoothed))

    rows.sort(key=lambda r: (r["confidence"], r["n"], r["k"], r["method"]))

    csv_path = task_dir / "interval_validation.csv"
    write_csv(csv_path, rows)
    safe_print(f"[info] wrote {csv_path.name} rows={len(rows)}")

    sanity = monotonicity_checks(rows)
    sanity["config"] = {
        "n_grid": n_grid,
        "confidence_levels": confidence_levels,
        "bootstrap_B": bootstrap_B,
        "seed": seed,
        "include_smoothed": include_smoothed,
    }
    sanity_path = task_dir / "interval_sanity_checks.json"
    with sanity_path.open("w", encoding="utf-8") as f:
        json.dump(sanity, f, indent=2, sort_keys=True)
    safe_print(f"[info] wrote {sanity_path.name}")

    results = summarize_results(rows, manifest_info)
    results["sanity_overall_pass"] = bool(sanity["overall_pass"])
    results["sanity_methods"] = {
        method: {
            "k_monotone_pass": checks["k_monotone_pass"],
            "confidence_monotone_pass": checks["confidence_monotone_pass"],
            "bounds_in_unit_interval_pass": checks["bounds_in_unit_interval_pass"],
            "bounds_finite_pass": checks["bounds_finite_pass"],
            "boundary_cases_pass": checks["boundary_cases_pass"],
        }
        for method, checks in sanity["methods"].items()
    }
    results_path = task_dir / "results.json"
    with results_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)
    safe_print(f"[info] wrote {results_path.name}")
    safe_print(f"[info] sanity_overall_pass={sanity['overall_pass']}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            with (Path(__file__).resolve().parent / "results.json").open("w", encoding="utf-8") as f:
                json.dump(error_payload, f, indent=2, sort_keys=True)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise