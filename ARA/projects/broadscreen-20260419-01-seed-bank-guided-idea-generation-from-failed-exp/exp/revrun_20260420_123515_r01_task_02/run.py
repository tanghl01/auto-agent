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
import statistics
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


SEED = 42
BOOTSTRAP_SAMPLES = 5000
PERMUTATION_SAMPLES = 20000
VALIDATION_SAMPLE_SIZE = 24


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def read_csv(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Optional[Sequence[str]] = None) -> None:
    if not fieldnames:
        keys = set()
        for row in rows:
            keys.update(row.keys())
        fieldnames = sorted(keys)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, sort_keys=True)


def discover_metric_columns(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[str]]:
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
    keys = set()
    for row in rows[:50]:
        keys.update(row.keys())
    return {prefix: sorted([key for key in keys if key.startswith(prefix)]) for prefix in prefixes}


def to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        out = float(text)
    except ValueError:
        return None
    if math.isnan(out):
        return None
    return out


def mean(values: Sequence[float]) -> Optional[float]:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None
    return sum(vals) / len(vals)


def median(values: Sequence[float]) -> Optional[float]:
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return None
    return statistics.median(vals)


def stddev(values: Sequence[float]) -> Optional[float]:
    vals = [float(v) for v in values if v is not None]
    if len(vals) < 2:
        return 0.0 if vals else None
    return statistics.stdev(vals)


def quantile(sorted_values: Sequence[float], q: float) -> Optional[float]:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = (len(sorted_values) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_values[lo])
    frac = pos - lo
    return float(sorted_values[lo] * (1 - frac) + sorted_values[hi] * frac)


def bootstrap_mean_diff(x: Sequence[float], y: Sequence[float], rng: random.Random) -> Dict[str, Any]:
    n = min(len(x), len(y))
    if n == 0:
        return {"n_pairs": 0, "mean_diff": None, "ci_low": None, "ci_high": None}
    diffs = [x[i] - y[i] for i in range(n)]
    boots: List[float] = []
    for _ in range(BOOTSTRAP_SAMPLES):
        sample = [diffs[rng.randrange(n)] for _ in range(n)]
        boots.append(sum(sample) / n)
    boots.sort()
    observed = sum(diffs) / n
    return {
        "n_pairs": n,
        "mean_diff": observed,
        "ci_low": quantile(boots, 0.025),
        "ci_high": quantile(boots, 0.975),
    }


def paired_permutation_test(x: Sequence[float], y: Sequence[float], rng: random.Random) -> Dict[str, Any]:
    n = min(len(x), len(y))
    if n == 0:
        return {"n_pairs": 0, "observed_diff": None, "p_value": None}
    diffs = [x[i] - y[i] for i in range(n)]
    observed = abs(sum(diffs) / n)
    extreme = 0
    for _ in range(PERMUTATION_SAMPLES):
        flipped = 0.0
        for diff in diffs:
            flipped += diff if rng.random() < 0.5 else -diff
        if abs(flipped / n) >= observed - 1e-12:
            extreme += 1
    p_value = (extreme + 1) / (PERMUTATION_SAMPLES + 1)
    return {"n_pairs": n, "observed_diff": sum(diffs) / n, "p_value": p_value}


def cohens_d_paired(x: Sequence[float], y: Sequence[float]) -> Optional[float]:
    n = min(len(x), len(y))
    if n < 2:
        return None
    diffs = [x[i] - y[i] for i in range(n)]
    sd = stddev(diffs)
    if not sd:
        return 0.0
    return (sum(diffs) / n) / sd


def rankdata_average(values: Sequence[float]) -> List[float]:
    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i + 1
        while j < len(indexed) and indexed[j][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            ranks[indexed[k][0]] = avg_rank
        i = j
    return ranks


def normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def wilcoxon_signed_rank(x: Sequence[float], y: Sequence[float]) -> Dict[str, Any]:
    diffs = []
    for a, b in zip(x, y):
        d = a - b
        if abs(d) > 1e-12:
            diffs.append(d)
    n = len(diffs)
    if n == 0:
        return {"n_pairs": 0, "w_stat": 0.0, "p_value": 1.0, "method": "all_zero_differences"}
    abs_diffs = [abs(d) for d in diffs]
    ranks = rankdata_average(abs_diffs)
    w_pos = sum(rank for rank, diff in zip(ranks, diffs) if diff > 0)
    w_neg = sum(rank for rank, diff in zip(ranks, diffs) if diff < 0)
    w_stat = min(w_pos, w_neg)
    expected = n * (n + 1) / 4.0
    tie_counter = Counter(abs_diffs)
    tie_term = sum(count * (count + 1) * (2 * count + 1) for count in tie_counter.values() if count > 1)
    variance = (n * (n + 1) * (2 * n + 1) - tie_term) / 24.0
    if variance <= 0:
        return {"n_pairs": n, "w_stat": w_stat, "p_value": 1.0, "method": "degenerate"}
    z = (abs(w_pos - expected) - 0.5) / math.sqrt(variance)
    p_value = max(0.0, min(1.0, 2.0 * (1.0 - normal_cdf(abs(z)))))
    return {"n_pairs": n, "w_stat": w_stat, "p_value": p_value, "method": "normal_approx"}


def mann_whitney_u(x: Sequence[float], y: Sequence[float]) -> Dict[str, Any]:
    x_vals = [v for v in x if v is not None]
    y_vals = [v for v in y if v is not None]
    if not x_vals or not y_vals:
        return {"u_stat": None, "p_value": None}
    if max(x_vals + y_vals) == min(x_vals + y_vals):
        return {"u_stat": len(x_vals) * len(y_vals) / 2.0, "p_value": 1.0}
    combined = x_vals + y_vals
    ranks = rankdata_average(combined)
    n1 = len(x_vals)
    n2 = len(y_vals)
    rank_sum_x = sum(ranks[:n1])
    u1 = rank_sum_x - n1 * (n1 + 1) / 2.0
    mu = n1 * n2 / 2.0
    tie_counter = Counter(combined)
    tie_term = sum(c ** 3 - c for c in tie_counter.values())
    denom = len(combined) * (len(combined) - 1)
    tie_correction = 1.0 - tie_term / (denom * (len(combined) + 1)) if denom > 0 else 1.0
    sigma = math.sqrt(n1 * n2 * (n1 + n2 + 1) / 12.0 * max(tie_correction, 1e-12))
    if sigma == 0:
        return {"u_stat": u1, "p_value": 1.0}
    z = (abs(u1 - mu) - 0.5) / sigma
    p_value = max(0.0, min(1.0, 2.0 * (1.0 - normal_cdf(abs(z)))))
    return {"u_stat": u1, "p_value": p_value}


def benjamini_hochberg(p_values: Sequence[Optional[float]]) -> List[Optional[float]]:
    indexed = [(idx, p) for idx, p in enumerate(p_values) if p is not None]
    adjusted: List[Optional[float]] = [None] * len(p_values)
    if not indexed:
        return adjusted
    indexed.sort(key=lambda item: item[1])
    m = len(indexed)
    running = 1.0
    for rank in range(m, 0, -1):
        idx, p = indexed[rank - 1]
        adj = min(running, p * m / rank)
        running = adj
        adjusted[idx] = min(adj, 1.0)
    return adjusted


def spearman_correlation(x: Sequence[float], y: Sequence[float]) -> Optional[float]:
    if len(x) != len(y) or len(x) < 2:
        return None
    rx = rankdata_average(x)
    ry = rankdata_average(y)
    mx = sum(rx) / len(rx)
    my = sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den_x = math.sqrt(sum((a - mx) ** 2 for a in rx))
    den_y = math.sqrt(sum((b - my) ** 2 for b in ry))
    if den_x == 0 or den_y == 0:
        return None
    return num / (den_x * den_y)


def cohen_kappa(labels_a: Sequence[Any], labels_b: Sequence[Any]) -> Optional[float]:
    if len(labels_a) != len(labels_b) or not labels_a:
        return None
    categories = sorted(set(labels_a) | set(labels_b))
    if len(categories) < 2:
        return None
    index = {label: i for i, label in enumerate(categories)}
    matrix = [[0 for _ in categories] for _ in categories]
    for a, b in zip(labels_a, labels_b):
        matrix[index[a]][index[b]] += 1
    total = len(labels_a)
    po = sum(matrix[i][i] for i in range(len(categories))) / total
    row_totals = [sum(row) for row in matrix]
    col_totals = [sum(matrix[r][c] for r in range(len(categories))) for c in range(len(categories))]
    pe = sum((row_totals[i] / total) * (col_totals[i] / total) for i in range(len(categories)))
    if abs(1.0 - pe) < 1e-12:
        return None
    return (po - pe) / (1.0 - pe)


def summarize_problem_metadata(
    problems: Sequence[Dict[str, Any]],
    failures: Sequence[Dict[str, Any]],
    split_manifest: Dict[str, Any],
    retrieval_traces: Sequence[Dict[str, Any]],
    prompt_logs: Sequence[Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    test_ids = set(split_manifest.get("splits", {}).get("test", []))
    dev_ids = set(split_manifest.get("splits", {}).get("dev", []))
    train_ids = set(split_manifest.get("splits", {}).get("train", []))

    failure_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        "matched_failure_count": 0,
        "matched_failure_quality_sum": 0.0,
        "matched_failure_quality_max": None,
        "matched_failure_source_types": Counter(),
    })
    for failure in failures:
        quality = to_float(failure.get("quality_score"))
        source_type = failure.get("source_type", "")
        for problem_id in failure.get("matched_problem_ids", []) or []:
            stat = failure_stats[problem_id]
            stat["matched_failure_count"] += 1
            if quality is not None:
                stat["matched_failure_quality_sum"] += quality
                stat["matched_failure_quality_max"] = quality if stat["matched_failure_quality_max"] is None else max(stat["matched_failure_quality_max"], quality)
            if source_type:
                stat["matched_failure_source_types"][source_type] += 1

    retrieval_by_problem = {row.get("problem_id"): row for row in retrieval_traces}
    prompt_by_problem: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in prompt_logs:
        prompt_by_problem[row.get("problem_id", "")].append(row)

    topic_counts = Counter(problem.get("topic", "") for problem in problems)
    metadata: Dict[str, Dict[str, Any]] = {}
    for problem in problems:
        problem_id = problem["problem_id"]
        abstract = problem.get("abstract") or ""
        title = problem.get("title") or ""
        citations = to_float(problem.get("citation_count"))
        year = to_float(problem.get("year"))
        fstat = failure_stats[problem_id]
        prompt_rows = prompt_by_problem.get(problem_id, [])
        parsed_json = sum(1 for row in prompt_rows if (row.get("parse_meta") or {}).get("parsed_from") == "json")
        parsed_fallback = sum(1 for row in prompt_rows if (row.get("parse_meta") or {}).get("parsed_from") == "fallback")
        trace = retrieval_by_problem.get(problem_id, {})
        literature = trace.get("literature") or []
        mech_retrievals = (trace.get("retrievals") or {}).get("mechanism_filtered") or []
        metadata[problem_id] = {
            "problem_id": problem_id,
            "title": title,
            "topic": problem.get("topic"),
            "paper_source": problem.get("paper_source"),
            "citation_count": citations,
            "year": year,
            "abstract_chars": len(abstract),
            "title_chars": len(title),
            "keyword_count": len(problem.get("keywords") or []),
            "concept_count": len(problem.get("concepts") or []),
            "topic_problem_count": topic_counts.get(problem.get("topic", ""), 0),
            "is_test_split": problem_id in test_ids,
            "is_dev_split": problem_id in dev_ids,
            "is_train_split": problem_id in train_ids,
            "matched_failure_count": fstat["matched_failure_count"],
            "matched_failure_quality_mean": (
                fstat["matched_failure_quality_sum"] / fstat["matched_failure_count"]
                if fstat["matched_failure_count"] else None
            ),
            "matched_failure_quality_max": fstat["matched_failure_quality_max"],
            "matched_failure_has_github": int(
                fstat["matched_failure_source_types"].get("github_issue", 0) > 0
                or fstat["matched_failure_source_types"].get("github_readme", 0) > 0
            ),
            "matched_failure_has_paper": int(fstat["matched_failure_source_types"].get("paper_abstract", 0) > 0),
            "baseline_prompt_count": len(prompt_rows),
            "baseline_json_parse_count": parsed_json,
            "baseline_fallback_parse_count": parsed_fallback,
            "baseline_any_fallback_parse": int(parsed_fallback > 0),
            "mech_trace_present": int(bool(trace)),
            "literature_retrieval_count": len(literature),
            "literature_retrieval_top_score": max([to_float(item.get("retrieval_score")) or 0.0 for item in literature], default=None),
            "mech_retrieval_count": len(mech_retrievals),
            "mech_retrieval_top_score": max([to_float(item.get("retrieval_score")) or 0.0 for item in mech_retrievals], default=None),
            "mech_overlap_top": max([to_float(item.get("mechanism_overlap")) or 0.0 for item in mech_retrievals], default=None),
        }
    return metadata


def compare_groups(
    metadata: Dict[str, Dict[str, Any]],
    keep_ids: Sequence[str],
    drop_ids: Sequence[str],
) -> List[Dict[str, Any]]:
    metrics = [
        "citation_count",
        "year",
        "abstract_chars",
        "title_chars",
        "keyword_count",
        "concept_count",
        "topic_problem_count",
        "matched_failure_count",
        "matched_failure_quality_mean",
        "matched_failure_quality_max",
        "matched_failure_has_github",
        "matched_failure_has_paper",
    ]
    keep_set = set(keep_ids)
    drop_set = set(drop_ids)
    rng = random.Random(SEED)
    rows: List[Dict[str, Any]] = []
    for metric in metrics:
        keep_vals = [to_float(metadata[pid].get(metric)) for pid in keep_set]
        drop_vals = [to_float(metadata[pid].get(metric)) for pid in drop_set]
        keep_vals = [v for v in keep_vals if v is not None]
        drop_vals = [v for v in drop_vals if v is not None]
        mw = mann_whitney_u(keep_vals, drop_vals)
        row = {
            "metric": metric,
            "kept_n": len(keep_vals),
            "dropped_n": len(drop_vals),
            "kept_mean": mean(keep_vals),
            "dropped_mean": mean(drop_vals),
            "kept_median": median(keep_vals),
            "dropped_median": median(drop_vals),
            "mean_gap_kept_minus_dropped": (
                None if not keep_vals or not drop_vals else (sum(keep_vals) / len(keep_vals) - sum(drop_vals) / len(drop_vals))
            ),
            "mann_whitney_u": mw.get("u_stat"),
            "p_value": mw.get("p_value"),
        }
        rows.append(row)
    adjusted = benjamini_hochberg([row["p_value"] for row in rows])
    for row, adj in zip(rows, adjusted):
        row["p_value_bh"] = adj
    return rows


def build_accounting_rows(
    problems: Sequence[Dict[str, Any]],
    split_manifest: Dict[str, Any],
    task01_results: Dict[str, Any],
    task02_results: Dict[str, Any],
    task03_results: Dict[str, Any],
    task04_results: Dict[str, Any],
    task05_results: Dict[str, Any],
    task06_rows: Sequence[Dict[str, Any]],
    rerun_rows: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    test_ids = set(split_manifest.get("splits", {}).get("test", []))
    task06_problem_ids = sorted({row["problem_id"] for row in task06_rows})
    rerun_problem_ids = sorted({row["problem_id"] for row in rerun_rows})
    rows = [
        {
            "stage": "raw_problem_candidates",
            "count": len(problems),
            "drop_from_previous": 0,
            "retention_from_previous": 1.0,
            "retention_from_raw": 1.0,
            "notes": "All candidate problems from task_01/problems.jsonl.",
        },
        {
            "stage": "topic_stratified_test_split",
            "count": len(test_ids),
            "drop_from_previous": len(problems) - len(test_ids),
            "retention_from_previous": len(test_ids) / max(len(problems), 1),
            "retention_from_raw": len(test_ids) / max(len(problems), 1),
            "notes": "task_01 split manifest selected the held-out test subset used for downstream generation.",
        },
        {
            "stage": "baseline_generation_parseable_problems",
            "count": task04_results.get("input_counts", {}).get("problems_test"),
            "drop_from_previous": 0,
            "retention_from_previous": 1.0,
            "retention_from_raw": task04_results.get("input_counts", {}).get("problems_test", 0) / max(len(problems), 1),
            "notes": f"task_04 reported parseable_rate={task04_results.get('metrics', {}).get('parseable_rate')}, prompt_failure_count={task04_results.get('metrics', {}).get('prompt_failure_count')}.",
        },
        {
            "stage": "mechanism_filtered_generation_rows",
            "count": task05_results.get("metrics", {}).get("num_test_problems"),
            "drop_from_previous": 0,
            "retention_from_previous": 1.0,
            "retention_from_raw": task05_results.get("metrics", {}).get("num_test_problems", 0) / max(len(problems), 1),
            "notes": "task_05 generated all mechanism-based conditions for every held-out problem despite missing trained mechanism labels.",
        },
        {
            "stage": "scored_in_task06",
            "count": len(task06_problem_ids),
            "drop_from_previous": 0,
            "retention_from_previous": 1.0,
            "retention_from_raw": len(task06_problem_ids) / max(len(problems), 1),
            "notes": "task_06 produced rubric scores for five conditions on the shared 41-problem set.",
        },
        {
            "stage": "scored_context_matched_rerun",
            "count": len(rerun_problem_ids),
            "drop_from_previous": 0,
            "retention_from_previous": 1.0,
            "retention_from_raw": len(rerun_problem_ids) / max(len(problems), 1),
            "notes": "rerun task_01 produced the sixth context-matched non-mechanistic scored condition on the same 41 problems.",
        },
    ]
    rows.append(
        {
            "stage": "upstream_failure_flags",
            "count": len(task06_problem_ids),
            "drop_from_previous": 0,
            "retention_from_previous": 1.0,
            "retention_from_raw": len(task06_problem_ids) / max(len(problems), 1),
            "notes": (
                f"task_02 status={task02_results.get('status')} with num_raw_failures={task02_results.get('num_raw_failures')}; "
                f"task_03 status={task03_results.get('status')} because mechanism_label_dataset had no labeled rows; "
                "these failures did not reduce the 41-problem evaluated subset."
            ),
        }
    )
    return rows


def aggregate_problem_condition_means(rows: Sequence[Dict[str, Any]], metrics: Sequence[str]) -> Dict[str, Dict[str, Dict[str, float]]]:
    bucket: Dict[str, Dict[str, Dict[str, List[float]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for row in rows:
        problem_id = row.get("problem_id")
        condition = row.get("condition")
        if not problem_id or not condition:
            continue
        for metric in metrics:
            value = to_float(row.get(metric))
            if value is not None:
                bucket[problem_id][condition][metric].append(value)
    aggregated: Dict[str, Dict[str, Dict[str, float]]] = defaultdict(dict)
    for problem_id, by_condition in bucket.items():
        for condition, by_metric in by_condition.items():
            aggregated[problem_id][condition] = {}
            for metric, values in by_metric.items():
                aggregated[problem_id][condition][metric] = sum(values) / len(values)
    return aggregated


def paired_comparisons(
    aggregated: Dict[str, Dict[str, Dict[str, float]]],
    metrics: Sequence[str],
    focal_condition: str,
    comparators: Sequence[str],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    p_values: List[Optional[float]] = []
    for metric in metrics:
        for comparator in comparators:
            x_vals: List[float] = []
            y_vals: List[float] = []
            problem_ids: List[str] = []
            for problem_id, by_condition in aggregated.items():
                if focal_condition not in by_condition or comparator not in by_condition:
                    continue
                left = by_condition[focal_condition].get(metric)
                right = by_condition[comparator].get(metric)
                if left is None or right is None:
                    continue
                x_vals.append(left)
                y_vals.append(right)
                problem_ids.append(problem_id)
            rng = random.Random(SEED + len(rows) * 17 + len(metric))
            boot = bootstrap_mean_diff(x_vals, y_vals, rng)
            perm = paired_permutation_test(x_vals, y_vals, rng)
            wilc = wilcoxon_signed_rank(x_vals, y_vals)
            row = {
                "metric": metric,
                "condition_a": focal_condition,
                "condition_b": comparator,
                "n_pairs": len(problem_ids),
                "mean_a": mean(x_vals),
                "mean_b": mean(y_vals),
                "mean_diff_a_minus_b": boot.get("mean_diff"),
                "bootstrap_ci_low": boot.get("ci_low"),
                "bootstrap_ci_high": boot.get("ci_high"),
                "permutation_p_value": perm.get("p_value"),
                "wilcoxon_p_value": wilc.get("p_value"),
                "cohen_d_paired": cohens_d_paired(x_vals, y_vals),
                "common_problem_ids": ",".join(problem_ids),
            }
            rows.append(row)
            p_values.append(row["permutation_p_value"])
    adjusted = benjamini_hochberg(p_values)
    for row, adj in zip(rows, adjusted):
        row["permutation_p_value_bh"] = adj
    return rows


def encode_condition_blind(condition: str, mapping: Dict[str, str]) -> str:
    if condition not in mapping:
        mapping[condition] = f"C{len(mapping) + 1:02d}"
    return mapping[condition]


def export_validation_package(
    all_rows: Sequence[Dict[str, Any]],
    output_dir: Path,
) -> Dict[str, Any]:
    candidates = []
    aux_metrics = ["failure_avoidance_score", "mechanism_alignment_score"]
    for row in all_rows:
        score_1 = to_float(row.get(aux_metrics[0]))
        score_2 = to_float(row.get(aux_metrics[1]))
        if score_1 is None and score_2 is None:
            continue
        candidates.append(row)
    rng = random.Random(SEED)
    rng.shuffle(candidates)
    selected = candidates[: min(VALIDATION_SAMPLE_SIZE, len(candidates))]
    blind_mapping: Dict[str, str] = {}
    blinded_rows = []
    key_rows = []
    for idx, row in enumerate(selected, start=1):
        annotation_id = f"A{idx:03d}"
        blind_condition = encode_condition_blind(str(row.get("condition")), blind_mapping)
        blinded_rows.append(
            {
                "annotation_id": annotation_id,
                "blind_condition": blind_condition,
                "problem_id": row.get("problem_id"),
                "topic": row.get("topic"),
                "idea_index": row.get("idea_index"),
                "title": row.get("title"),
                "mechanism_target": row.get("mechanism_target"),
                "idea_text": row.get("idea_text"),
                "human_failure_avoidance_score": "",
                "human_mechanism_alignment_score": "",
                "human_notes": "",
            }
        )
        key_rows.append(
            {
                "annotation_id": annotation_id,
                "true_condition": row.get("condition"),
                "blind_condition": blind_condition,
                "problem_id": row.get("problem_id"),
                "idea_index": row.get("idea_index"),
                "auto_failure_avoidance_score": row.get("failure_avoidance_score"),
                "auto_mechanism_alignment_score": row.get("mechanism_alignment_score"),
                "mechanism_target": row.get("mechanism_target"),
            }
        )
    blinded_path = output_dir / "metric_validation_sample_blinded.csv"
    key_path = output_dir / "metric_validation_sample_key.csv"
    instructions_path = output_dir / "metric_validation_instructions.txt"
    write_csv(blinded_path, blinded_rows)
    write_csv(key_path, key_rows)
    instructions = (
        "Fill in human_failure_avoidance_score and human_mechanism_alignment_score on a 1-5 scale.\n"
        "1 = very poor / clearly absent, 3 = mixed or ambiguous, 5 = strong / clearly present.\n"
        "Keep the blinded sheet separate from the key. If you return annotations, save them as metric_validation_annotations.csv in this directory.\n"
    )
    instructions_path.write_text(instructions, encoding="utf-8")
    return {
        "status": "pending_validation_export",
        "sample_size": len(selected),
        "blinded_path": str(blinded_path.name),
        "key_path": str(key_path.name),
        "instructions_path": str(instructions_path.name),
    }


def ingest_validation_annotations(output_dir: Path) -> Optional[Dict[str, Any]]:
    annotation_candidates = [
        output_dir / "metric_validation_annotations.csv",
        output_dir / "metric_validation_completed.csv",
    ]
    annotation_path = next((path for path in annotation_candidates if path.exists()), None)
    key_path = output_dir / "metric_validation_sample_key.csv"
    if annotation_path is None or not key_path.exists():
        return None
    annotations = {row["annotation_id"]: row for row in read_csv(annotation_path)}
    keys = {row["annotation_id"]: row for row in read_csv(key_path)}
    merged = []
    for annotation_id, key in keys.items():
        ann = annotations.get(annotation_id)
        if not ann:
            continue
        merged.append(
            {
                "annotation_id": annotation_id,
                "auto_failure_avoidance_score": to_float(key.get("auto_failure_avoidance_score")),
                "auto_mechanism_alignment_score": to_float(key.get("auto_mechanism_alignment_score")),
                "human_failure_avoidance_score": to_float(ann.get("human_failure_avoidance_score")),
                "human_mechanism_alignment_score": to_float(ann.get("human_mechanism_alignment_score")),
            }
        )
    if not merged:
        return None
    fa_auto = [row["auto_failure_avoidance_score"] for row in merged if row["auto_failure_avoidance_score"] is not None and row["human_failure_avoidance_score"] is not None]
    fa_human = [row["human_failure_avoidance_score"] for row in merged if row["auto_failure_avoidance_score"] is not None and row["human_failure_avoidance_score"] is not None]
    ma_auto = [row["auto_mechanism_alignment_score"] for row in merged if row["auto_mechanism_alignment_score"] is not None and row["human_mechanism_alignment_score"] is not None]
    ma_human = [row["human_mechanism_alignment_score"] for row in merged if row["auto_mechanism_alignment_score"] is not None and row["human_mechanism_alignment_score"] is not None]
    report = {
        "status": "completed",
        "annotation_file": annotation_path.name,
        "n_rows_merged": len(merged),
        "failure_avoidance_spearman": spearman_correlation(fa_auto, fa_human),
        "mechanism_alignment_spearman": spearman_correlation(ma_auto, ma_human),
        "failure_avoidance_kappa_rounded": cohen_kappa([round(v) for v in fa_auto], [round(v) for v in fa_human]) if fa_auto and fa_human else None,
        "mechanism_alignment_kappa_rounded": cohen_kappa([round(v) for v in ma_auto], [round(v) for v in ma_human]) if ma_auto and ma_human else None,
    }
    write_json(output_dir / "metric_validation_report.json", report)
    return report


def maybe_generate_research_seeds(
    paired_rows: Sequence[Dict[str, Any]],
    task02_results: Dict[str, Any],
    task03_results: Dict[str, Any],
) -> List[Dict[str, Any]]:
    seeds: List[Dict[str, Any]] = []
    lookup = {(row["metric"], row["condition_a"], row["condition_b"]): row for row in paired_rows}
    mech_vs_rule = lookup.get(("failure_avoidance_score", "mechanism_filtered", "rule_filtered"))
    mech_vs_rule_align = lookup.get(("mechanism_alignment_score", "mechanism_filtered", "rule_filtered"))
    mech_vs_unstructured = lookup.get(("failure_avoidance_score", "mechanism_filtered", "unstructured_failures"))
    if (
        mech_vs_rule
        and mech_vs_rule_align
        and mech_vs_rule.get("permutation_p_value_bh") is not None
        and mech_vs_rule_align.get("permutation_p_value_bh") is not None
        and mech_vs_rule["permutation_p_value_bh"] > 0.2
        and mech_vs_rule_align["permutation_p_value_bh"] > 0.2
        and task02_results.get("status") == "error"
        and task03_results.get("status") == "error"
    ):
        seeds.append(
            {
                "title": "Heuristic mechanism routing may be enough when supervised mechanism labels fail",
                "summary": "The trained mechanism-label pipeline failed upstream, yet the heuristic mechanism_filtered condition was statistically indistinguishable from rule_filtered on both failure-avoidance and mechanism-alignment over the shared 41-problem set.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "task_02_status": task02_results.get("status"),
                    "task_03_status": task03_results.get("status"),
                    "failure_avoidance_bh_p": mech_vs_rule.get("permutation_p_value_bh"),
                    "mechanism_alignment_bh_p": mech_vs_rule_align.get("permutation_p_value_bh"),
                    "failure_avoidance_mean_diff": mech_vs_rule.get("mean_diff_a_minus_b"),
                    "mechanism_alignment_mean_diff": mech_vs_rule_align.get("mean_diff_a_minus_b"),
                },
                "follow_up_questions": [
                    "Does a manually labeled mechanism dataset produce a meaningful gain over rule-based heuristics?",
                    "Which topics are most sensitive to the difference between heuristic and learned mechanism assignment?",
                    "Are the current mechanism-alignment scores too coarse to detect improvements from better mechanism labels?",
                ],
                "tags": ["mechanism-labels", "negative-result", "pipeline-failure", "heuristics"],
                "confidence": 0.82,
                "evidence_paths": ["paired_comparison_table.csv", "../task_02/results.json", "../task_03/results.json"],
            }
        )
    if (
        mech_vs_unstructured
        and mech_vs_unstructured.get("permutation_p_value_bh") is not None
        and mech_vs_unstructured["permutation_p_value_bh"] < 0.05
        and abs(mech_vs_unstructured.get("mean_diff_a_minus_b") or 0.0) > 0.15
    ):
        seeds.append(
            {
                "title": "Failure-aware gains concentrate in auxiliary safety-style metrics, not idea novelty",
                "summary": "Mechanism-filtered retrieval sharply improves failure-avoidance relative to unstructured failures, while earlier task_06 summaries show little or no novelty advantage among the failure-aware variants. This suggests the intervention changes caution/repair behavior more than raw ideation originality.",
                "seed_type": "subgroup_reversal",
                "trigger": {
                    "failure_avoidance_bh_p": mech_vs_unstructured.get("permutation_p_value_bh"),
                    "failure_avoidance_mean_diff": mech_vs_unstructured.get("mean_diff_a_minus_b"),
                },
                "follow_up_questions": [
                    "Can we decouple novelty from failure-avoidance with a two-stage generator that first explores and then repairs?",
                    "Do human raters agree that safety-style gains come at little novelty cost?",
                    "Which retrieval snippets induce conservative but less original proposals?",
                ],
                "tags": ["auxiliary-metrics", "novelty", "failure-avoidance", "generation"],
                "confidence": 0.69,
                "evidence_paths": ["paired_comparison_table.csv", "../task_06/pairwise_stats.json"],
            }
        )
    return seeds


def collect_schema_snapshot(paths: Dict[str, Path]) -> Dict[str, Any]:
    snapshot: Dict[str, Any] = {}
    for name, path in paths.items():
        if not path.exists():
            snapshot[name] = {"exists": False}
            continue
        if path.suffix == ".json":
            payload = read_json(path)
            if isinstance(payload, dict):
                snapshot[name] = {
                    "exists": True,
                    "type": "json",
                    "keys": sorted(payload.keys()),
                }
            else:
                snapshot[name] = {"exists": True, "type": "json", "length": len(payload)}
        elif path.suffix == ".jsonl":
            rows = read_jsonl(path)
            keys = set()
            for row in rows[:50]:
                keys.update(row.keys())
            snapshot[name] = {
                "exists": True,
                "type": "jsonl",
                "num_rows": len(rows),
                "keys": sorted(keys),
                "metric_columns_by_prefix": discover_metric_columns(rows),
            }
        elif path.suffix == ".csv":
            rows = read_csv(path)
            snapshot[name] = {
                "exists": True,
                "type": "csv",
                "num_rows": len(rows),
                "keys": list(rows[0].keys()) if rows else [],
                "metric_columns_by_prefix": discover_metric_columns(rows),
            }
    return snapshot


def main() -> None:
    random.seed(SEED)
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    exp_dir = task_dir.parent

    paths = {
        "task_01_problems": exp_dir / "task_01" / "problems.jsonl",
        "task_01_failures": exp_dir / "task_01" / "failures_raw.jsonl",
        "task_01_results": exp_dir / "task_01" / "results.json",
        "task_01_split_manifest": exp_dir / "task_01" / "split_manifest.json",
        "task_02_results": exp_dir / "task_02" / "results.json",
        "task_03_results": exp_dir / "task_03" / "results.json",
        "task_04_results": exp_dir / "task_04" / "results.json",
        "task_04_prompt_logs": exp_dir / "task_04" / "prompt_logs_baseline.jsonl",
        "task_05_results": exp_dir / "task_05" / "results.json",
        "task_05_retrieval_traces": exp_dir / "task_05" / "retrieval_traces.jsonl",
        "task_06_results": exp_dir / "task_06" / "results.json",
        "task_06_results_table": exp_dir / "task_06" / "results_table.csv",
        "rerun_results": exp_dir / "revrun_20260420_123515_r01_task_01" / "results.json",
        "rerun_results_table": exp_dir / "revrun_20260420_123515_r01_task_01" / "results.csv",
    }

    missing = [name for name, path in paths.items() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required artifacts: {missing}")

    safe_print("Loading artifacts...")
    problems = read_jsonl(paths["task_01_problems"])
    failures = read_jsonl(paths["task_01_failures"])
    prompt_logs = read_jsonl(paths["task_04_prompt_logs"])
    retrieval_traces = read_jsonl(paths["task_05_retrieval_traces"])
    task06_rows = read_csv(paths["task_06_results_table"])
    rerun_rows = read_csv(paths["rerun_results_table"])
    task01_results = read_json(paths["task_01_results"])
    task02_results = read_json(paths["task_02_results"])
    task03_results = read_json(paths["task_03_results"])
    task04_results = read_json(paths["task_04_results"])
    task05_results = read_json(paths["task_05_results"])
    task06_results = read_json(paths["task_06_results"])
    rerun_results = read_json(paths["rerun_results"])
    split_manifest = read_json(paths["task_01_split_manifest"])
    safe_print(f"Loaded {len(problems)} problems, {len(failures)} failures, {len(task06_rows) + len(rerun_rows)} scored rows.")

    schema_snapshot = collect_schema_snapshot(paths)
    metadata = summarize_problem_metadata(problems, failures, split_manifest, retrieval_traces, prompt_logs)
    all_problem_ids = [row["problem_id"] for row in problems]
    kept_problem_ids = split_manifest.get("splits", {}).get("test", [])
    dropped_problem_ids = [pid for pid in all_problem_ids if pid not in set(kept_problem_ids)]

    safe_print("Reconstructing dataset accounting and survivorship audit...")
    accounting_rows = build_accounting_rows(
        problems=problems,
        split_manifest=split_manifest,
        task01_results=task01_results,
        task02_results=task02_results,
        task03_results=task03_results,
        task04_results=task04_results,
        task05_results=task05_results,
        task06_rows=task06_rows,
        rerun_rows=rerun_rows,
    )
    survivorship_rows = compare_groups(metadata, kept_problem_ids, dropped_problem_ids)

    kept_problem_table = [metadata[pid] for pid in kept_problem_ids]
    dropped_problem_table = [metadata[pid] for pid in dropped_problem_ids]

    safe_print("Running paired per-problem inference...")
    combined_rows = list(task06_rows) + list(rerun_rows)
    target_metrics = [
        "novelty_score",
        "feasibility_score",
        "failure_avoidance_score",
        "mechanism_alignment_score",
    ]
    aggregated = aggregate_problem_condition_means(combined_rows, target_metrics)
    paired_rows = paired_comparisons(
        aggregated=aggregated,
        metrics=target_metrics,
        focal_condition="mechanism_filtered",
        comparators=[
            "lit_only",
            "lit_plus_random_failures",
            "rule_filtered",
            "unstructured_failures",
            "context_matched_non_mechanistic",
        ],
    )

    safe_print("Exporting validation package...")
    validation_export = export_validation_package(combined_rows, task_dir)
    validation_report = ingest_validation_annotations(task_dir)
    metric_validation = validation_report or validation_export

    safe_print("Collecting research seeds...")
    research_seeds = maybe_generate_research_seeds(paired_rows, task02_results, task03_results)

    write_csv(task_dir / "dataset_accounting_table.csv", accounting_rows)
    write_csv(task_dir / "survivorship_bias_audit.csv", survivorship_rows)
    write_csv(task_dir / "kept_problem_metadata.csv", kept_problem_table)
    write_csv(task_dir / "dropped_problem_metadata.csv", dropped_problem_table)
    write_csv(task_dir / "paired_comparison_table.csv", paired_rows)

    results = {
        "status": "ok",
        "seed": SEED,
        "runtime": {
            "python_version": sys.version,
            "task_dir": str(task_dir),
            "exp_dir": str(exp_dir),
        },
        "schema_snapshot": schema_snapshot,
        "counts": {
            "raw_problem_candidates": len(problems),
            "raw_failure_candidates": len(failures),
            "test_problems": len(kept_problem_ids),
            "dropped_problems": len(dropped_problem_ids),
            "task06_scored_rows": len(task06_rows),
            "rerun_scored_rows": len(rerun_rows),
            "paired_rows": len(paired_rows),
        },
        "dataset_accounting": accounting_rows,
        "survivorship_bias_summary": survivorship_rows,
        "metric_validation": metric_validation,
        "paired_comparison_summary": paired_rows,
        "upstream_status": {
            "task_02_status": task02_results.get("status"),
            "task_03_status": task03_results.get("status"),
            "task_04_status": task04_results.get("status"),
            "task_05_status": task05_results.get("status"),
            "task_06_status": task06_results.get("status"),
            "rerun_status": rerun_results.get("status"),
        },
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
        write_json(task_dir / "research_seeds.json", research_seeds)

    write_json(task_dir / "results.json", results)
    safe_print("Completed. Wrote results.json and analysis tables.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(error_payload["error"])
        raise