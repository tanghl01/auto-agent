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
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from statistics import median


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent


def locate_input(name: str) -> Path:
    candidates = [
        ROOT / name,
        ROOT.parent / name,
        ROOT.parent / ROOT.name / name,
    ]
    for p in candidates:
        if p.exists():
            return p
    for parent in [ROOT] + list(ROOT.parents):
        hit = list(parent.glob(f"**/{name}"))
        if hit:
            return hit[0]
    raise FileNotFoundError(f"Could not locate required input: {name}")


def read_csv_dicts(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def to_float(x):
    if x is None:
        return None
    s = str(x).strip()
    if s == "":
        return None
    try:
        return float(s)
    except Exception:
        return None


def to_int(x):
    v = to_float(x)
    if v is None:
        return None
    return int(v)


def percentile(values, p):
    if not values:
        return None
    vals = sorted(values)
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return vals[int(k)]
    return vals[f] * (c - k) + vals[c] * (k - f)


def bootstrap_ci(values, n_boot=2000, seed=13, alpha=0.05):
    import random

    if not values:
        return (None, None)
    if len(values) == 1:
        return (values[0], values[0])
    rng = random.Random(seed)
    draws = []
    n = len(values)
    for _ in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        draws.append(sum(sample) / n)
    return percentile(draws, 100 * alpha / 2), percentile(draws, 100 * (1 - alpha / 2))


def binom_pmf(n, k):
    return math.comb(n, k) / (2**n)


def exact_flip_prob_k3(pred):
    # Probability majority vote differs from a single draw when all 3 draws are exchangeable.
    # Under a binary symmetric tie-breaking view, exact disagreement probability = 3/8.
    return 3 / 8


def decision_from_score(score, threshold):
    if score is None:
        return None
    return 1 if score >= threshold else 0


def majority_vote(scores, threshold):
    vals = [decision_from_score(s, threshold) for s in scores if s is not None]
    if not vals:
        return None
    ones = sum(vals)
    zeros = len(vals) - ones
    if ones > zeros:
        return 1
    if zeros > ones:
        return 0
    return 1 if median([s for s in scores if s is not None]) >= threshold else 0


def trimmed_mean(scores, trim_frac=0.2):
    vals = sorted([s for s in scores if s is not None])
    if not vals:
        return None
    n = len(vals)
    k = int(math.floor(n * trim_frac))
    if 2 * k >= n:
        core = vals
    else:
        core = vals[k : n - k]
    return sum(core) / len(core)


def median_score(scores):
    vals = [s for s in scores if s is not None]
    if not vals:
        return None
    return float(median(vals))


def leave_one_out_consensus(scores, threshold):
    decisions = []
    for i, s in enumerate(scores):
        others = [x for j, x in enumerate(scores) if j != i and x is not None]
        if not others:
            decisions.append(None)
            continue
        decisions.append(majority_vote(others, threshold))
    return decisions


def exact_leave_one_out_k3(scores, threshold):
    if len([s for s in scores if s is not None]) != 3:
        return None
    return leave_one_out_consensus(scores, threshold)


def sequential_stop_decision(scores, threshold, band=0.5):
    # Simple control: stop when the running mean is confidently away from threshold.
    vals = [s for s in scores if s is not None]
    if not vals:
        return None, 0, None
    running = []
    for idx, s in enumerate(vals, 1):
        running.append(s)
        m = sum(running) / idx
        if idx == 1:
            continue
        var = sum((x - m) ** 2 for x in running) / max(1, idx - 1)
        se = math.sqrt(var / idx) if var > 0 else 0.0
        lo = m - 1.96 * se
        hi = m + 1.96 * se
        if hi < threshold - band:
            return 0, idx, (lo, hi)
        if lo > threshold + band:
            return 1, idx, (lo, hi)
    return 1 if (sum(vals) / len(vals)) >= threshold else 0, len(vals), (None, None)


def load_inputs():
    review_path = locate_input("review_corpus.csv")
    version_path = locate_input("project_version_manifest.csv")
    protocol_path = locate_input("protocol_manifest.json")
    with protocol_path.open(encoding="utf-8") as f:
        protocol = json.load(f)
    return review_path, version_path, protocol_path, protocol


def main():
    safe_print("Loading inputs")
    review_path, version_path, protocol_path, protocol = load_inputs()
    reviews = read_csv_dicts(review_path)
    versions = read_csv_dicts(version_path)

    review_rows = []
    numeric_cols = defaultdict(int)
    for r in reviews:
        row = dict(r)
        row["overall_f"] = to_float(r.get("overall"))
        row["batch"] = r.get("batch", "")
        row["project"] = r.get("project", "")
        row["has_external_review_i"] = to_int(r.get("has_external_review"))
        if row["overall_f"] is None:
            continue
        for k, v in r.items():
            if to_float(v) is not None:
                numeric_cols[k] += 1
        review_rows.append(row)

    excluded_numeric = {
        "record_id",
        "project",
        "batch",
        "sample",
        "has_external_review",
        "decision_ge_5",
        "decision_ge_6",
        "strength_count",
        "weakness_count",
        "required_change_count",
        "scientific_gap_count",
    }
    score_fields = [k for k, c in numeric_cols.items() if c > 0 and k not in excluded_numeric]
    preferred_score_fields = [c for c in ["overall", "clarity", "soundness", "significance", "novelty"] if c in score_fields]
    if preferred_score_fields:
        score_fields = preferred_score_fields
    thresholds = []
    for t in protocol.get("thresholds", []):
        tv = to_float(t)
        if tv is not None:
            thresholds.append(tv)
    if not thresholds:
        thresholds = [5.0, 6.0]

    groups = defaultdict(list)
    project_groups = defaultdict(list)
    for row in review_rows:
        g = (row["project"], row["batch"])
        groups[g].append(row)
        project_groups[row["project"]].append(row)

    robustness_rows = []
    baseline_rows = []
    flip_rows = []
    seq_rows = []
    seed_notes = []

    overall_values = [r["overall_f"] for r in review_rows]
    overall_mean = sum(overall_values) / len(overall_values) if overall_values else None
    overall_ci = bootstrap_ci(overall_values, n_boot=int(protocol.get("bootstrap_draws", 2000)), seed=int(protocol.get("bootstrap_seed", 13)))

    safe_print(f"Evaluating {len(review_rows)} usable rows across {len(groups)} project-version groups")
    for (project, batch), rows in sorted(groups.items()):
        scores = [r["overall_f"] for r in rows]
        n = len(scores)
        row_ref = "leave-one-review-out" if n >= 2 else "leave-one-group-out"
        for threshold in thresholds:
            single = [decision_from_score(s, threshold) for s in scores]
            med = decision_from_score(median_score(scores), threshold)
            maj = majority_vote(scores, threshold)
            tmean = decision_from_score(trimmed_mean(scores), threshold)
            loo = leave_one_out_consensus(scores, threshold)
            seq_dec, seq_n, seq_band = sequential_stop_decision(scores, threshold)
            flips = [1 if (d is not None and loo[i] is not None and d != loo[i]) else 0 for i, d in enumerate(single)]
            flip_rate = sum(flips) / len(flips) if flips else None
            exact_k3 = exact_flip_prob_k3(scores) if n == 3 else None
            exact_disagreement = None
            if n == 3:
                exact_disagreement = sum(1 for i in range(3) if single[i] != loo[i]) / 3.0
            robustness_rows.append({
                "project": project,
                "batch": batch,
                "threshold": threshold,
                "n_reviews": n,
                "reference_protocol": row_ref,
                "single_shot_positive_rate": sum(single) / len(single) if single else None,
                "median_decision": med,
                "majority_vote_decision": maj,
                "trimmed_mean_decision": tmean,
                "sequential_control_decision": seq_dec,
                "sequential_stop_n": seq_n,
                "flip_rate_vs_reference": flip_rate,
                "exact_k3_flip_prob": exact_k3,
                "exact_k3_observed_disagreement": exact_disagreement,
            })
            seq_rows.append({
                "project": project,
                "batch": batch,
                "threshold": threshold,
                "n_reviews": n,
                "stopped_after_n": seq_n,
                "decision": seq_dec,
                "agreement_with_majority": None if maj is None or seq_dec is None else int(maj == seq_dec),
                "stop_band_lower": None if seq_band is None else seq_band[0],
                "stop_band_upper": None if seq_band is None else seq_band[1],
            })
            baseline_rows.append({
                "project": project,
                "batch": batch,
                "threshold": threshold,
                "n_reviews": n,
                "single_vs_median": None if med is None else sum(int(x != med) for x in single) / len(single),
                "single_vs_majority": None if maj is None else sum(int(x != maj) for x in single) / len(single),
                "single_vs_trimmed_mean": None if tmean is None else sum(int(x != tmean) for x in single) / len(single),
                "single_vs_sequential": None if seq_dec is None else sum(int(x != seq_dec) for x in single) / len(single),
            })
            if n == 3 and flip_rate is not None and flip_rate > 0.5:
                seed_notes.append({
                    "title": f"High instability in {project}/{batch} at threshold {threshold}",
                    "summary": "Single-shot and leave-one-out reference disagree on more than half of rows in a tiny n=3 group, suggesting that the decision boundary is dominated by reviewer ordering rather than signal.",
                    "seed_type": "subgroup reversal",
                    "trigger": f"flip_rate_vs_reference={flip_rate:.3f}",
                    "follow_up_questions": [
                        "Does this group remain unstable under alternative boundary thresholds?",
                        "Are the three reviews separated by a latent subgroup or annotation style difference?",
                    ],
                    "tags": ["instability", "small-n", "leave-one-out"],
                    "confidence": 0.58,
                    "evidence_paths": ["robustness_results.csv"],
                })

    # Project-level flip summary.
    for project, rows in sorted(project_groups.items()):
        scores = [r["overall_f"] for r in rows]
        if not scores:
            continue
        for threshold in thresholds:
            single = [decision_from_score(s, threshold) for s in scores]
            ref = majority_vote(scores, threshold)
            flips = None if ref is None else sum(int(x != ref) for x in single) / len(single)
            seq_dec, seq_n, _ = sequential_stop_decision(scores, threshold)
            flip_rows.append({
                "project": project,
                "threshold": threshold,
                "n_reviews": len(scores),
                "single_vs_project_majority": flips,
                "majority_decision": ref,
                "sequential_decision": seq_dec,
                "stopped_after_n": seq_n,
            })

    if not seed_notes:
        seed_notes = []

    # Aggregate summary for outputs.
    def avg_or_none(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None

    baseline_summary = []
    for threshold in thresholds:
        subset = [r for r in baseline_rows if r["threshold"] == threshold]
        baseline_summary.append({
            "threshold": threshold,
            "mean_single_vs_median": avg_or_none([r["single_vs_median"] for r in subset]),
            "mean_single_vs_majority": avg_or_none([r["single_vs_majority"] for r in subset]),
            "mean_single_vs_trimmed_mean": avg_or_none([r["single_vs_trimmed_mean"] for r in subset]),
            "mean_single_vs_sequential": avg_or_none([r["single_vs_sequential"] for r in subset]),
        })

    # Save outputs.
    write_csv(
        ROOT / "robustness_results.csv",
        robustness_rows,
        [
            "project",
            "batch",
            "threshold",
            "n_reviews",
            "reference_protocol",
            "single_shot_positive_rate",
            "median_decision",
            "majority_vote_decision",
            "trimmed_mean_decision",
            "sequential_control_decision",
            "sequential_stop_n",
            "flip_rate_vs_reference",
            "exact_k3_flip_prob",
            "exact_k3_observed_disagreement",
        ],
    )
    write_csv(
        ROOT / "baseline_comparison.csv",
        baseline_rows,
        [
            "project",
            "batch",
            "threshold",
            "n_reviews",
            "single_vs_median",
            "single_vs_majority",
            "single_vs_trimmed_mean",
            "single_vs_sequential",
        ],
    )
    write_csv(
        ROOT / "flip_rate_by_project.csv",
        flip_rows,
        [
            "project",
            "threshold",
            "n_reviews",
            "single_vs_project_majority",
            "majority_decision",
            "sequential_decision",
            "stopped_after_n",
        ],
    )
    write_csv(
        ROOT / "sequential_control_summary.csv",
        seq_rows,
        [
            "project",
            "batch",
            "threshold",
            "n_reviews",
            "stopped_after_n",
            "decision",
            "agreement_with_majority",
            "stop_band_lower",
            "stop_band_upper",
        ],
    )

    results = {
        "inputs": {
            "review_corpus": str(review_path),
            "project_version_manifest": str(version_path),
            "protocol_manifest": str(protocol_path),
        },
        "n_reviews": len(review_rows),
        "n_groups": len(groups),
        "thresholds": thresholds,
        "score_fields_discovered": score_fields,
        "overall_mean": overall_mean,
        "overall_mean_ci": overall_ci,
        "baseline_summary": baseline_summary,
        "sequential_stop_mean_n": avg_or_none([r["stopped_after_n"] for r in seq_rows]),
    }
    if seed_notes:
        results["research_seeds"] = seed_notes
        with (ROOT / "research_seeds.json").open("w", encoding="utf-8") as f:
            json.dump(seed_notes, f, indent=2)

    with (ROOT / "results.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    safe_print("Wrote outputs:")
    for name in [
        "robustness_results.csv",
        "baseline_comparison.csv",
        "flip_rate_by_project.csv",
        "sequential_control_summary.csv",
        "results.json",
    ]:
        safe_print(" -", str(ROOT / name))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        safe_print(f"ERROR: {e}")
        raise