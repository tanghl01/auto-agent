from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Callable

import numpy as np
from scipy.stats import beta, betabinom, binom, norm


ROOT = Path(__file__).resolve().parent
ARTIFACTS = ROOT / "artifacts"
ARTIFACTS.mkdir(parents=True, exist_ok=True)

METHODS = [
    "agresti_coull",
    "wilson",
    "jeffreys",
    "clopper_pearson",
    "bootstrap_basic",
    "bootstrap_percentile",
    "bootstrap_smoothed",
]


def clamp01(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def agresti_coull_upper(k: int, n: int, alpha: float) -> float:
    z = float(norm.ppf(1.0 - alpha))
    z2 = z * z
    n_tilde = n + z2
    p_tilde = (k + z2 / 2.0) / n_tilde
    return clamp01(p_tilde + z * math.sqrt(p_tilde * (1.0 - p_tilde) / n_tilde))


def wilson_upper(k: int, n: int, alpha: float) -> float:
    z = float(norm.ppf(1.0 - alpha))
    z2 = z * z
    p_hat = k / n
    denom = 1.0 + z2 / n
    center = p_hat + z2 / (2.0 * n)
    radius = z * math.sqrt((p_hat * (1.0 - p_hat) / n) + (z2 / (4.0 * n * n)))
    return clamp01((center + radius) / denom)


def jeffreys_upper(k: int, n: int, alpha: float) -> float:
    return clamp01(float(beta.ppf(1.0 - alpha, k + 0.5, n - k + 0.5)))


def clopper_pearson_upper(k: int, n: int, alpha: float) -> float:
    if k >= n:
        return 1.0
    return clamp01(float(beta.ppf(1.0 - alpha, k + 1.0, n - k)))


def bootstrap_percentile_upper(k: int, n: int, alpha: float) -> float:
    p_hat = k / n
    return clamp01(float(binom.ppf(1.0 - alpha, n, p_hat)) / n)


def bootstrap_basic_upper(k: int, n: int, alpha: float) -> float:
    p_hat = k / n
    lower_q = float(binom.ppf(alpha, n, p_hat)) / n
    return clamp01(2.0 * p_hat - lower_q)


def bootstrap_smoothed_upper(k: int, n: int, alpha: float) -> float:
    # Beta-binomial version of drawing p from Jeffreys-smoothed Beta posterior,
    # then drawing a binomial bootstrap replicate at that p.
    return clamp01(float(betabinom.ppf(1.0 - alpha, n, k + 0.5, n - k + 0.5)) / n)


UPPER_FUNCTIONS: dict[str, Callable[[int, int, float], float]] = {
    "agresti_coull": agresti_coull_upper,
    "wilson": wilson_upper,
    "jeffreys": jeffreys_upper,
    "clopper_pearson": clopper_pearson_upper,
    "bootstrap_basic": bootstrap_basic_upper,
    "bootstrap_percentile": bootstrap_percentile_upper,
    "bootstrap_smoothed": bootstrap_smoothed_upper,
}


def exact_pointwise_coverage(alpha: float) -> list[dict[str, float | int | str]]:
    rows: list[dict[str, float | int | str]] = []
    for n in [5, 10, 20, 50, 100]:
        for p_true in [0.01, 0.03, 0.05, 0.10, 0.20]:
            probs = binom.pmf(np.arange(n + 1), n, p_true)
            for method in METHODS:
                undercoverage = 0.0
                mean_upper = 0.0
                for k, prob in enumerate(probs):
                    upper = UPPER_FUNCTIONS[method](k, n, alpha)
                    mean_upper += float(prob) * upper
                    if upper < p_true:
                        undercoverage += float(prob)
                rows.append(
                    {
                        "experiment": "fixed_n_known_p",
                        "method": method,
                        "n": n,
                        "p_true": p_true,
                        "alpha": alpha,
                        "undercoverage": undercoverage,
                        "mean_upper": mean_upper,
                    }
                )
    return rows


def risk_function(scores: np.ndarray, p_min: float, p_max: float, gamma: float) -> np.ndarray:
    return p_min + (p_max - p_min) * np.power(1.0 - scores, gamma)


def conditional_risk_above(threshold: float, p_min: float, p_max: float, gamma: float) -> float:
    tail = max(1.0 - threshold, 1.0e-12)
    return float(p_min + (p_max - p_min) * (tail**gamma) / (gamma + 1.0))


def precompute_bounds(max_n: int, alpha: float) -> dict[str, list[list[float]]]:
    bounds: dict[str, list[list[float]]] = {}
    for method in METHODS:
        table: list[list[float]] = [[]]
        fn = UPPER_FUNCTIONS[method]
        for n in range(1, max_n + 1):
            table.append([fn(k, n, alpha) for k in range(n + 1)])
        bounds[method] = table
    return bounds


def adaptive_threshold_search(alpha: float, seed: int = 20260507) -> list[dict[str, float | int | str]]:
    rng = np.random.default_rng(seed)
    scenarios = [
        {"scenario": "m200_target005_steep", "m": 200, "target": 0.05, "p_min": 0.005, "p_max": 0.30, "gamma": 2.5},
        {"scenario": "m200_target010_moderate", "m": 200, "target": 0.10, "p_min": 0.010, "p_max": 0.35, "gamma": 1.6},
        {"scenario": "m500_target005_steep", "m": 500, "target": 0.05, "p_min": 0.005, "p_max": 0.30, "gamma": 2.5},
    ]
    trials = 4000
    max_m = max(int(s["m"]) for s in scenarios)
    bounds = precompute_bounds(max_m, alpha)
    rows: list[dict[str, float | int | str]] = []
    for scenario in scenarios:
        m = int(scenario["m"])
        target = float(scenario["target"])
        p_min = float(scenario["p_min"])
        p_max = float(scenario["p_max"])
        gamma = float(scenario["gamma"])
        stats: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for _ in range(trials):
            scores = rng.random(m)
            risks = risk_function(scores, p_min, p_max, gamma)
            errors = rng.binomial(1, risks)
            order = np.argsort(-scores)
            sorted_scores = scores[order]
            cumulative_errors = np.cumsum(errors[order])
            true_risks = np.array(
                [conditional_risk_above(float(sorted_scores[n - 1]), p_min, p_max, gamma) for n in range(1, m + 1)]
            )
            for method in METHODS:
                chosen_n = 0
                chosen_upper = float("nan")
                chosen_true_risk = float("nan")
                for n in range(m, 0, -1):
                    k = int(cumulative_errors[n - 1])
                    upper = bounds[method][n][k]
                    if upper <= target:
                        chosen_n = n
                        chosen_upper = upper
                        chosen_true_risk = float(true_risks[n - 1])
                        break
                s = stats[method]
                s["trials"] += 1.0
                if chosen_n == 0:
                    s["no_deploy"] += 1.0
                    continue
                s["deploy"] += 1.0
                s["coverage"] += chosen_n / m
                s["upper"] += chosen_upper
                s["true_risk"] += chosen_true_risk
                s["bound_violation"] += float(chosen_true_risk > chosen_upper)
                s["target_failure"] += float(chosen_true_risk > target)
        for method in METHODS:
            s = stats[method]
            deployed = max(s["deploy"], 1.0)
            rows.append(
                {
                    "experiment": "adaptive_threshold_search",
                    "scenario": str(scenario["scenario"]),
                    "method": method,
                    "alpha": alpha,
                    "target_risk": target,
                    "trials": int(s["trials"]),
                    "deploy_rate": s["deploy"] / s["trials"],
                    "no_deploy_rate": s["no_deploy"] / s["trials"],
                    "mean_coverage_when_deployed": s["coverage"] / deployed,
                    "mean_bound_when_deployed": s["upper"] / deployed,
                    "mean_true_risk_when_deployed": s["true_risk"] / deployed,
                    "bound_violation_when_deployed": s["bound_violation"] / deployed,
                    "target_failure_when_deployed": s["target_failure"] / deployed,
                }
            )
    return rows


def summarize(rows: list[dict[str, float | int | str]]) -> dict[str, object]:
    fixed_rows = [r for r in rows if r["experiment"] == "fixed_n_known_p"]
    adaptive_rows = [r for r in rows if r["experiment"] == "adaptive_threshold_search"]
    fixed_family: dict[str, list[float]] = defaultdict(list)
    for row in fixed_rows:
        family = "classical" if not str(row["method"]).startswith("bootstrap") else "bootstrap"
        fixed_family[family].append(float(row["undercoverage"]))
    adaptive_family: dict[str, list[float]] = defaultdict(list)
    for row in adaptive_rows:
        family = "classical" if not str(row["method"]).startswith("bootstrap") else "bootstrap"
        adaptive_family[family].append(float(row["bound_violation_when_deployed"]))
    return {
        "alpha": 0.1,
        "fixed_known_p_mean_undercoverage": {k: float(np.mean(v)) for k, v in fixed_family.items()},
        "adaptive_selected_mean_bound_violation": {k: float(np.mean(v)) for k, v in adaptive_family.items()},
        "n_rows": len(rows),
        "outputs": [
            "interval_validity_decomposition.csv",
            "adaptive_threshold_summary.csv",
            "summary.json",
        ],
    }


def main() -> None:
    alpha = 0.1
    rows = exact_pointwise_coverage(alpha)
    adaptive_rows = adaptive_threshold_search(alpha)
    rows.extend(adaptive_rows)

    with (ARTIFACTS / "interval_validity_decomposition.csv").open("w", newline="", encoding="utf-8") as f:
        fieldnames = sorted({key for row in rows for key in row.keys()})
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    with (ARTIFACTS / "adaptive_threshold_summary.csv").open("w", newline="", encoding="utf-8") as f:
        fieldnames = sorted({key for row in adaptive_rows for key in row.keys()})
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(adaptive_rows)

    summary = summarize(rows)
    (ARTIFACTS / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
