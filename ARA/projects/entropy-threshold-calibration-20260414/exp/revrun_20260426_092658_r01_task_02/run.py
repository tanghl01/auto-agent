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

import ast
import csv
import json
import math
import os
import random
import statistics
import sys
from collections import defaultdict
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def clip01(x: float) -> float:
    if math.isnan(x):
        return 0.0
    return min(1.0, max(0.0, x))


def mean(xs: list[float]) -> float:
    return float(sum(xs) / len(xs)) if xs else float("nan")


def stdev(xs: list[float]) -> float:
    return float(statistics.stdev(xs)) if len(xs) >= 2 else 0.0


def percentile(xs: list[float], q: float) -> float:
    if not xs:
        return float("nan")
    xs = sorted(xs)
    if len(xs) == 1:
        return float(xs[0])
    pos = (len(xs) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(xs[lo])
    frac = pos - lo
    return float(xs[lo] * (1 - frac) + xs[hi] * frac)


def normal_ppf(p: float) -> float:
    if not 0 < p < 1:
        raise ValueError("p must be in (0,1)")
    # Acklam's approximation.
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    plow = 0.02425
    phigh = 1 - plow
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


@lru_cache(maxsize=None)
def binom_pmf_cached(k: int, n: int, p: float) -> float:
    if k < 0 or k > n:
        return 0.0
    if p <= 0.0:
        return 1.0 if k == 0 else 0.0
    if p >= 1.0:
        return 1.0 if k == n else 0.0
    return math.comb(n, k) * (p ** k) * ((1 - p) ** (n - k))


@lru_cache(maxsize=None)
def binom_cdf_cached(k: int, n: int, p: float) -> float:
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    s = 0.0
    for i in range(0, k + 1):
        s += binom_pmf_cached(i, n, p)
    return min(1.0, s)


def inv_binom_cdf_left(target: float, n: int, k: int) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(70):
        mid = (lo + hi) / 2
        if binom_cdf_cached(k, n, mid) >= target:
            hi = mid
        else:
            lo = mid
    return hi


def wilson_interval(k: int, n: int, alpha: float = 0.05, continuity: bool = False) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    z = normal_ppf(1 - alpha / 2)
    phat = k / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (phat + z2 / (2 * n)) / denom
    if not continuity:
        half = z * math.sqrt((phat * (1 - phat) + z2 / (4 * n)) / n) / denom
        return clip01(center - half), clip01(center + half)
    cc = 1 / (2 * n)
    lower_num = max(0.0, phat - cc)
    upper_num = min(1.0, phat + cc)
    half = z * math.sqrt((phat * (1 - phat) + z2 / (4 * n)) / n) / denom
    return clip01(center - half - cc / denom), clip01(center + half + cc / denom)


def agresti_coull_interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    z = normal_ppf(1 - alpha / 2)
    z2 = z * z
    n_tilde = n + z2
    p_tilde = (k + z2 / 2) / n_tilde
    half = z * math.sqrt(p_tilde * (1 - p_tilde) / n_tilde)
    return clip01(p_tilde - half), clip01(p_tilde + half)


def jeffreys_interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    # Normal approximation to Jeffreys posterior quantiles; adequate for ranking/comparison.
    a = k + 0.5
    b = n - k + 0.5
    p = a / (a + b)
    var = a * b / ((a + b) ** 2 * (a + b + 1))
    z = normal_ppf(1 - alpha / 2)
    half = z * math.sqrt(var)
    return clip01(p - half), clip01(p + half)


def clopper_pearson_interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    if k == 0:
        lower = 0.0
    else:
        lo, hi = 0.0, 1.0
        target = alpha / 2
        for _ in range(70):
            mid = (lo + hi) / 2
            if binom_cdf_cached(k - 1, n, mid) > target:
                hi = mid
            else:
                lo = mid
        lower = hi
    if k == n:
        upper = 1.0
    else:
        lo, hi = 0.0, 1.0
        target = 1 - alpha / 2
        for _ in range(70):
            mid = (lo + hi) / 2
            if binom_cdf_cached(k, n, mid) >= target:
                hi = mid
            else:
                lo = mid
        upper = hi
    return clip01(lower), clip01(upper)


def mid_p_clopper_pearson_interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0

    def lower_tail(p: float) -> float:
        return binom_cdf_cached(k - 1, n, p) + 0.5 * binom_pmf_cached(k, n, p)

    def upper_tail(p: float) -> float:
        return (1 - binom_cdf_cached(k, n, p)) + 0.5 * binom_pmf_cached(k, n, p)

    if k == 0:
        lower = 0.0
    else:
        lo, hi = 0.0, 1.0
        target = alpha / 2
        for _ in range(70):
            mid = (lo + hi) / 2
            if upper_tail(mid) >= target:
                lo = mid
            else:
                hi = mid
        lower = hi
    if k == n:
        upper = 1.0
    else:
        lo, hi = 0.0, 1.0
        target = alpha / 2
        for _ in range(70):
            mid = (lo + hi) / 2
            if lower_tail(mid) >= target:
                hi = mid
            else:
                lo = mid
        upper = hi
    return clip01(lower), clip01(upper)


def dkw_lower_bound(phat: float, n: int, alpha: float = 0.05) -> float:
    if n <= 0:
        return 0.0
    eps = math.sqrt(math.log(2 / alpha) / (2 * n))
    return clip01(phat - eps)


def parse_literal(x: Any) -> Any:
    if not isinstance(x, str):
        return x
    s = x.strip()
    if s in {"", "None", "nan", "NaN"}:
        return None
    try:
        return ast.literal_eval(s)
    except Exception:
        return x


def read_csv_dicts(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def find_candidate_dirs(start: Path) -> list[Path]:
    cur = start.resolve()
    roots = [cur] + list(cur.parents)
    candidates = []
    for parent in roots:
        for rel in [
            Path("projects"),
            Path("reports"),
            Path(".monitor"),
            Path(".monitor/projects"),
            Path(".monitor/reports"),
            Path("auto-research-agent/.monitor"),
            Path("auto-research-agent/.monitor/projects"),
            Path("auto-research-agent/.monitor/reports"),
        ]:
            p = parent / rel
            if p.exists():
                candidates.append(p)
    seen = set()
    out = []
    for p in candidates:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def locate_artifacts(start: Path) -> dict[str, Path]:
    names = {
        "per_claim_scores.csv",
        "per_claim_scores.jsonl",
        "summary_metrics.csv",
        "seed_metrics.csv",
        "calibration_models.json",
    }
    found: dict[str, Path] = {}
    for root in find_candidate_dirs(start):
        if root.is_file() and root.name in names:
            found.setdefault(root.name, root)
        if root.is_dir():
            for pattern in ["**/per_claim_scores.jsonl", "**/per_claim_scores.csv", "**/summary_metrics.csv", "**/seed_metrics.csv", "**/calibration_models.json"]:
                for path in root.glob(pattern):
                    if path.name in names and path.is_file():
                        found.setdefault(path.name, path)
                    if len(found) == len(names):
                        return found
    return found


def summarize_rows(rows: list[dict[str, Any]], key_fields: list[str], value_fields: list[str]) -> dict[tuple[Any, ...], dict[str, float]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key = tuple(row.get(k) for k in key_fields)
        groups[key].append(row)
    out = {}
    for key, items in groups.items():
        stats: dict[str, float] = {"n": float(len(items))}
        for field in value_fields:
            vals = []
            for item in items:
                try:
                    vals.append(float(item[field]))
                except Exception:
                    continue
            if vals:
                stats[f"{field}_mean"] = mean(vals)
                stats[f"{field}_std"] = stdev(vals)
        out[key] = stats
    return out


def confusion_from_rows(rows: list[dict[str, Any]]) -> dict[str, int]:
    tp = fp = tn = fn = 0
    for r in rows:
        pred = int(float(r.get("predicted_label", 0)))
        gold = int(float(r.get("gold_label", 0)))
        if pred == 1 and gold == 1:
            tp += 1
        elif pred == 1 and gold == 0:
            fp += 1
        elif pred == 0 and gold == 0:
            tn += 1
        else:
            fn += 1
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "n": tp + fp + tn + fn}


def bootstrap_metrics(rows: list[dict[str, Any]], n_boot: int = 1000, seed: int = 0) -> dict[str, Any]:
    rng = random.Random(seed)
    n = len(rows)
    stats = defaultdict(list)
    for _ in range(n_boot):
        sample = [rows[rng.randrange(n)] for _ in range(n)] if n else []
        c = confusion_from_rows(sample)
        denom = max(1, c["tp"] + c["fp"] + c["tn"] + c["fn"])
        acc = (c["tp"] + c["tn"]) / denom
        precision = c["tp"] / max(1, c["tp"] + c["fp"])
        recall = c["tp"] / max(1, c["tp"] + c["fn"])
        positive_rate = (c["tp"] + c["fp"]) / denom
        stats["accuracy"].append(acc)
        stats["precision"].append(precision)
        stats["recall"].append(recall)
        stats["positive_rate"].append(positive_rate)
    return {
        f"{k}_mean": mean(v) for k, v in stats.items()
    } | {
        f"{k}_std": stdev(v) for k, v in stats.items()
    } | {
        f"{k}_p05": percentile(v, 0.05) for k, v in stats.items()
    } | {
        f"{k}_p95": percentile(v, 0.95) for k, v in stats.items()
    }


def interval_family(name: str):
    return {
        "wilson": lambda k, n: wilson_interval(k, n, 0.05, False),
        "wilson_cc": lambda k, n: wilson_interval(k, n, 0.05, True),
        "agresti_coull": lambda k, n: agresti_coull_interval(k, n, 0.05),
        "jeffreys": lambda k, n: jeffreys_interval(k, n, 0.05),
        "clopper_pearson": lambda k, n: clopper_pearson_interval(k, n, 0.05),
        "mid_p_clopper_pearson": lambda k, n: mid_p_clopper_pearson_interval(k, n, 0.05),
    }[name]


def main() -> int:
    safe_print("Starting selective-bounds baseline.")
    here = Path(__file__).resolve().parent
    artifacts = locate_artifacts(here)
    safe_print("Artifacts found:", {k: str(v) for k, v in artifacts.items()})
    if not artifacts:
        results = {"status": "no_artifacts_found", "cwd": str(here)}
        Path("results.json").write_text(json.dumps(results, indent=2, sort_keys=True))
        return 0

    summary_rows = read_csv_dicts(artifacts["summary_metrics.csv"]) if "summary_metrics.csv" in artifacts else []
    seed_rows = read_csv_dicts(artifacts["seed_metrics.csv"]) if "seed_metrics.csv" in artifacts else []
    claim_rows = []
    if "per_claim_scores.jsonl" in artifacts:
        claim_rows = read_jsonl(artifacts["per_claim_scores.jsonl"])
    elif "per_claim_scores.csv" in artifacts:
        claim_rows = [{k: parse_literal(v) for k, v in row.items()} for row in read_csv_dicts(artifacts["per_claim_scores.csv"])]

    if not claim_rows:
        results = {"status": "no_claim_rows", "artifacts": {k: str(v) for k, v in artifacts.items()}}
        Path("results.json").write_text(json.dumps(results, indent=2, sort_keys=True))
        return 0

    for r in claim_rows:
        for k, v in list(r.items()):
            if isinstance(v, str):
                r[k] = parse_literal(v)

    # Dynamic schema checks.
    score_cols = sorted([c for c in claim_rows[0].keys() if "score" in c.lower()])
    thresh_cols = sorted([c for c in claim_rows[0].keys() if "threshold" in c.lower()])
    safe_print("Score columns:", score_cols)
    safe_print("Threshold columns:", thresh_cols)

    # Use the stored operating threshold per row, with fallback to score median when absent.
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in claim_rows:
        grouped[(str(r.get("method")), str(r.get("noise_level")), str(r.get("seed")))].append(r)

    baseline_families = ["wilson", "clopper_pearson", "mid_p_clopper_pearson", "jeffreys", "agresti_coull", "wilson_cc"]
    rows_out = []
    paired_out = []
    noise_out = []
    seed_summaries = []
    family_totals = defaultdict(list)
    for (method, noise, seed), rows in grouped.items():
        rows = sorted(rows, key=lambda x: str(x.get("claim_id")))
        conf = confusion_from_rows(rows)
        n = conf["n"]
        acc_num = conf["tp"] + conf["tn"]
        acc = acc_num / max(1, n)
        precision = conf["tp"] / max(1, conf["tp"] + conf["fp"])
        recall = conf["tp"] / max(1, conf["tp"] + conf["fn"])
        threshold_vals = [float(r.get("threshold", 0.5)) for r in rows if r.get("threshold") is not None]
        threshold = mean(threshold_vals) if threshold_vals else 0.5
        boot = bootstrap_metrics(rows, n_boot=500, seed=abs(hash((method, noise, seed))) % (2**32))
        seed_summaries.append({
            "method": method,
            "noise_level": noise,
            "seed": seed,
            "n": n,
            "threshold": threshold,
            "accuracy": acc,
            "precision": precision,
            "recall": recall,
            "tp": conf["tp"],
            "fp": conf["fp"],
            "tn": conf["tn"],
            "fn": conf["fn"],
            **boot,
        })
        for fam in baseline_families:
            lo, hi = interval_family(fam)(acc_num, n)
            lb = lo
            ub = hi
            dkw_lb = dkw_lower_bound(acc, n)
            rows_out.append({
                "method": method,
                "noise_level": noise,
                "seed": seed,
                "n": n,
                "family": fam,
                "accuracy": acc,
                "lower_bound": lb,
                "upper_bound": ub,
                "dkw_lower_bound": dkw_lb,
                "gap_to_accuracy": acc - lb,
                "meets_0p90": lb >= 0.90,
                "meets_0p95": lb >= 0.95,
            })
            family_totals[fam].append(lb)
        # Paired comparisons against Wilson.
        family_bounds = {fam: interval_family(fam)(acc_num, n)[0] for fam in baseline_families}
        wilson_lb = family_bounds["wilson"]
        for fam in baseline_families:
            paired_out.append({
                "method": method,
                "noise_level": noise,
                "seed": seed,
                "family": fam,
                "delta_lower_bound_vs_wilson": family_bounds[fam] - wilson_lb,
                "wilson_lower_bound": wilson_lb,
                "family_lower_bound": family_bounds[fam],
            })
        noise_out.append({
            "method": method,
            "noise_level": noise,
            "seed": seed,
            "bootstrap_accuracy_mean": boot["accuracy_mean"],
            "bootstrap_accuracy_std": boot["accuracy_std"],
            "bootstrap_accuracy_p05": boot["accuracy_p05"],
            "bootstrap_accuracy_p95": boot["accuracy_p95"],
            "bootstrap_precision_mean": boot["precision_mean"],
            "bootstrap_precision_std": boot["precision_std"],
            "bootstrap_recall_mean": boot["recall_mean"],
            "bootstrap_recall_std": boot["recall_std"],
            "bootstrap_positive_rate_mean": boot["positive_rate_mean"],
            "bootstrap_positive_rate_std": boot["positive_rate_std"],
            "observed_accuracy": acc,
            "observed_precision": precision,
            "observed_recall": recall,
        })

    # Aggregate summaries.
    alt_by_family = defaultdict(list)
    for row in rows_out:
        alt_by_family[row["family"]].append(row)
    family_summary = []
    for fam, vals in alt_by_family.items():
        lowers = [v["lower_bound"] for v in vals]
        family_summary.append({
            "family": fam,
            "mean_lower_bound": mean(lowers),
            "std_lower_bound": stdev(lowers),
            "mean_gap_to_accuracy": mean([v["gap_to_accuracy"] for v in vals]),
            "coverage_meets_0p90_rate": mean([1.0 if v["meets_0p90"] else 0.0 for v in vals]),
            "coverage_meets_0p95_rate": mean([1.0 if v["meets_0p95"] else 0.0 for v in vals]),
        })

    # Optional compact figure.
    try:
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 4))
        fam_names = [x["family"] for x in sorted(family_summary, key=lambda d: d["mean_lower_bound"], reverse=True)]
        fam_means = [next(x["mean_lower_bound"] for x in family_summary if x["family"] == fam) for fam in fam_names]
        ax.bar(fam_names, fam_means, color="#264653")
        ax.set_ylabel("Mean lower bound")
        ax.set_title("Alternative small-sample bounds")
        ax.tick_params(axis="x", rotation=30)
        fig.tight_layout()
        fig.savefig("best_bound_family.png", dpi=160)
        plt.close(fig)
    except Exception as e:
        safe_print("Skipping figure:", e)

    # Research seed only if there is a clear contradiction.
    research_seeds = []
    best_family = max(family_summary, key=lambda d: d["mean_lower_bound"], default=None)
    if best_family and best_family["family"] != "wilson" and best_family["mean_lower_bound"] > max(x["mean_lower_bound"] for x in family_summary if x["family"] == "wilson"):
        research_seeds.append({
            "title": "Alternative small-sample interval dominates Wilson on stored selective runs",
            "summary": f"{best_family['family']} has higher mean lower bound than Wilson across the stored claims, suggesting the default frontier may not be the most conservative choice under finite-sample evaluation.",
            "seed_type": "interval_rule_reversal",
            "trigger": "mean lower bound strictly exceeds Wilson on the same evaluated claims",
            "follow_up_questions": [
                "Does the reversal persist on a held-out set with the same score distribution?",
                "Is the gain concentrated in low-noise or small-n regimes?",
                "Does the interval ordering change when evaluating risk rather than accuracy?"
            ],
            "tags": ["selective-prediction", "small-sample", "binomial-interval", "wilson"],
            "confidence": 0.55,
            "evidence_paths": ["alternative_bounds_comparison.csv", "paired_baseline_tests.csv"],
        })

    # Write artifacts.
    def write_csv(path: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            Path(path).write_text("")
            return
        cols = sorted({k for row in rows for k in row.keys()})
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for row in rows:
                w.writerow({k: row.get(k, "") for k in cols})

    write_csv("alternative_bounds_comparison.csv", rows_out)
    write_csv("test_set_resampling_noise.csv", noise_out)
    write_csv("paired_baseline_tests.csv", paired_out)

    results = {
        "status": "ok",
        "num_claim_rows": len(claim_rows),
        "num_groups": len(grouped),
        "families": family_summary,
        "artifacts": {
            "alternative_bounds_comparison.csv": "alternative_bounds_comparison.csv",
            "test_set_resampling_noise.csv": "test_set_resampling_noise.csv",
            "paired_baseline_tests.csv": "paired_baseline_tests.csv",
        },
        "data_sources": {k: str(v) for k, v in artifacts.items()},
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
        Path("research_seeds.json").write_text(json.dumps(research_seeds, indent=2, sort_keys=True))
    Path("results.json").write_text(json.dumps(results, indent=2, sort_keys=True))
    safe_print("Wrote outputs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())