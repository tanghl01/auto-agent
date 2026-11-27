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
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [{k: (v if v is not None else "") for k, v in row.items()} for row in reader]
        return rows, list(reader.fieldnames or [])


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: encode_cell(row.get(key)) for key in fieldnames})


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(json_ready(payload), handle, indent=2, sort_keys=True)
        handle.write("\n")


def encode_cell(value: Any) -> Any:
    if isinstance(value, float):
        return f"{value:.6f}"
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True)
    return value


def json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): json_ready(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_ready(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        return None
    return value


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def parse_int(value: Any) -> int | None:
    number = parse_float(value)
    if number is None:
        return None
    try:
        return int(round(number))
    except Exception:
        return None


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = "" if value is None else str(value).strip().lower()
    return text in {"1", "true", "t", "yes", "y"}


def normalize_text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def slugify(value: Any) -> str:
    text = normalize_text(value)
    chars: list[str] = []
    prev_dash = False
    for ch in text:
        if ch.isalnum():
            chars.append(ch)
            prev_dash = False
        else:
            if not prev_dash:
                chars.append("-")
                prev_dash = True
    return "".join(chars).strip("-")


def bucket_from_score(score: float | None) -> str:
    if score is None:
        return ""
    if score >= 0.80:
        return "high"
    if score >= 0.60:
        return "medium"
    return "low"


def ordinal_bucket(value: str) -> int | None:
    mapping = {"low": 0, "medium": 1, "high": 2}
    return mapping.get(normalize_text(value))


def mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def variance(values: list[float]) -> float | None:
    if len(values) < 2:
        return 0.0 if values else None
    avg = mean(values)
    if avg is None:
        return None
    return sum((v - avg) ** 2 for v in values) / (len(values) - 1)


def pearsonr(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    x_mean = mean(xs)
    y_mean = mean(ys)
    if x_mean is None or y_mean is None:
        return None
    num = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - x_mean) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - y_mean) ** 2 for y in ys))
    if den_x == 0.0 or den_y == 0.0:
        return None
    return num / (den_x * den_y)


def rankdata(values: list[float]) -> list[float]:
    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j + 1 < len(indexed) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + j + 2) / 2.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_rank
        i = j + 1
    return ranks


def spearmanr(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    return pearsonr(rankdata(xs), rankdata(ys))


def balanced_accuracy(y_true: list[int], y_pred: list[int]) -> float | None:
    classes = sorted(set(y_true))
    if len(classes) < 2:
        return None
    recalls = []
    for cls in classes:
        idxs = [i for i, y in enumerate(y_true) if y == cls]
        if not idxs:
            continue
        correct = sum(1 for i in idxs if y_pred[i] == cls)
        recalls.append(correct / len(idxs))
    if not recalls:
        return None
    return sum(recalls) / len(recalls)


def exact_binom_two_sided_ci(successes: int, trials: int, alpha: float = 0.05) -> tuple[float, float]:
    if trials <= 0:
        return (0.0, 1.0)
    if successes < 0 or successes > trials:
        raise ValueError("successes out of range")

    def pmf(k: int, p: float) -> float:
        return math.comb(trials, k) * (p ** k) * ((1.0 - p) ** (trials - k))

    def cdf(k: int, p: float) -> float:
        return sum(pmf(i, p) for i in range(0, k + 1))

    target = alpha / 2.0
    if successes == 0:
        lower = 0.0
    else:
        lo, hi = 0.0, successes / trials
        for _ in range(80):
            mid = (lo + hi) / 2.0
            sf = 1.0 - cdf(successes - 1, mid)
            if sf > target:
                hi = mid
            else:
                lo = mid
        lower = (lo + hi) / 2.0

    if successes == trials:
        upper = 1.0
    else:
        lo, hi = successes / trials, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2.0
            c = cdf(successes, mid)
            if c < target:
                hi = mid
            else:
                lo = mid
        upper = (lo + hi) / 2.0
    return (max(0.0, lower), min(1.0, upper))


def discover_paths(task_dir: Path) -> dict[str, Path]:
    project_dir = task_dir.parents[1]
    repo_root = task_dir.parents[3]
    candidates = {
        "scoring_spec": [
            project_dir / "exp" / "revrun_20260514_224925_r01_task_01" / "scoring_spec_reconciled.json",
            project_dir / "exp" / "task_01" / "scoring_spec_reconciled.json",
        ],
        "two_axis_scores": [
            project_dir / "exp" / "task_03" / "two_axis_scores.csv",
            project_dir / "exp" / "task_01" / "two_axis_case_table.csv",
        ],
        "provenance_audit": [
            project_dir / "exp" / "revrun_20260514_224925_r01_task_01" / "case_provenance_audit.csv",
        ],
        "counterfactual_scenarios": [
            repo_root / "projects" / "blockchain-local-readiness-ara-20260514" / "exp" / "task_04" / "counterfactual_scenario_table.csv",
        ],
        "counterfactual_thresholds": [
            repo_root / "projects" / "blockchain-local-readiness-ara-20260514" / "exp" / "task_04" / "counterfactual_threshold_coverage_summary.csv",
        ],
        "replay_baseline_reference": [
            repo_root / "projects" / "blockchain-local-readiness-ara-20260514" / "exp" / "task_02" / "baseline_per_case_table.csv",
        ],
    }
    resolved: dict[str, Path] = {}
    missing: list[str] = []
    for key, options in candidates.items():
        chosen = next((path for path in options if path.exists()), None)
        if chosen is None:
            missing.append(key)
        else:
            resolved[key] = chosen
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {', '.join(missing)}")
    return resolved


def stronger_baseline_from_local_evidence(case_row: dict[str, Any]) -> dict[str, Any]:
    two_axis = case_row["two_axis_path"]
    impl_features = two_axis.get("implementation", {}).get("features", {})
    exec_features = two_axis.get("executability", {}).get("features", {})
    verified = float(case_row.get("verification_present", 0.0))
    replay_present = float(impl_features.get("replay_test_presence", 0.0))
    fork_present = float(exec_features.get("fork_block_availability", 0.0))
    harness_present = float(impl_features.get("harness_scaffold_logic_evidence", 0.0))
    metadata_present = float(impl_features.get("metadata_passed", 0.0))
    archive_present = float(exec_features.get("archive_availability", 0.0))
    chain_support = max(float(exec_features.get("chain_support", 0.0)), float(impl_features.get("chain_support", 0.0)))

    if verified >= 1.0 or replay_present >= 1.0:
        label = "verified_replay"
        level = 3
    elif metadata_present >= 1.0 and archive_present >= 1.0 and (fork_present >= 1.0 or chain_support >= 1.0):
        label = "evidence_complete_but_execution_blocked"
        level = 2
    elif metadata_present >= 1.0 and archive_present >= 1.0:
        label = "metadata_only"
        level = 1
    else:
        label = "insufficient_local_evidence"
        level = 0

    components = {
        "verified": verified,
        "replay_test_presence": replay_present,
        "fork_block_availability": fork_present,
        "harness_scaffold_logic_evidence": harness_present,
        "metadata_passed": metadata_present,
        "archive_availability": archive_present,
        "chain_support": chain_support,
    }
    return {"baseline_label": label, "baseline_level": level, "components": components}


def build_case_table(spec: dict[str, Any], provenance_rows: list[dict[str, str]], two_axis_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    provenance_by_case = {row.get("canonical_case_id", ""): row for row in provenance_rows}
    two_axis_by_case = {row.get("canonical_case_id", ""): row for row in two_axis_rows}
    cases: list[dict[str, Any]] = []
    for item in spec.get("per_case_reproduction", []):
        case_id = item.get("canonical_case_id", "")
        prov = provenance_by_case.get(case_id, {})
        two_axis_csv = two_axis_by_case.get(case_id, {})
        scalar = item.get("scalar", {})
        two_axis = item.get("two_axis", {})
        scalar_path = scalar.get("path", {})
        two_axis_path = two_axis.get("path", {})
        features = scalar_path.get("features", {})
        case = {
            "canonical_case_id": case_id,
            "canonical_case_name": prov.get("canonical_case_name") or two_axis_csv.get("canonical_case_name") or case_id,
            "scalar_score": parse_float(scalar.get("recomputed")),
            "scalar_bucket": scalar.get("bucket_recomputed") or bucket_from_score(parse_float(scalar.get("recomputed"))),
            "implementation_score": parse_float(two_axis.get("implementation_recomputed")) or parse_float(two_axis_csv.get("implementation_score")),
            "executability_score": parse_float(two_axis.get("executability_recomputed")) or parse_float(two_axis_csv.get("executability_score")),
            "scalar_features": features,
            "two_axis_path": two_axis_path,
            "linkage_status": prov.get("linkage_status", ""),
            "linkage_notes": prov.get("linkage_notes", ""),
            "manifest_present": parse_bool(prov.get("manifest_present")),
            "source_text_exists": parse_bool(prov.get("source_text_exists")),
            "archive_title_count": parse_int(prov.get("archive_title_count")) or 0,
            "verification_present": float(features.get("verification_present", 0.0)),
            "results_summary_present": float(features.get("results_summary_present", 0.0)),
            "replay_cases_present": float(features.get("replay_cases_present", 0.0)),
            "source_text_present": float(features.get("source_text_present", 0.0)),
        }
        case.update(stronger_baseline_from_local_evidence(case))
        case["two_axis_sum"] = (case["implementation_score"] or 0.0) + (case["executability_score"] or 0.0)
        case["two_axis_gap"] = (case["implementation_score"] or 0.0) - (case["executability_score"] or 0.0)
        cases.append(case)
    return cases


def representation_summary(name: str, values: list[Any]) -> dict[str, Any]:
    counter = Counter(values)
    total = len(values)
    non_singleton = len(counter) > 1
    entropy = 0.0
    if total > 0:
        for count in counter.values():
            p = count / total
            entropy -= p * math.log2(p)
    return {
        "representation": name,
        "n_cases": total,
        "n_unique_values": len(counter),
        "most_common_value": max(counter.items(), key=lambda kv: kv[1])[0] if counter else "",
        "most_common_count": max(counter.values()) if counter else 0,
        "partition_entropy_bits": entropy,
        "non_singleton_partition": non_singleton,
    }


def leave_one_out_unique_values(values: list[Any]) -> list[int]:
    outputs = []
    for idx in range(len(values)):
        reduced = values[:idx] + values[idx + 1 :]
        outputs.append(len(set(reduced)))
    return outputs


def compare_representations(cases: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    scalar_scores = [float(case["scalar_score"]) for case in cases if case["scalar_score"] is not None]
    impl_scores = [float(case["implementation_score"]) for case in cases if case["implementation_score"] is not None]
    exec_scores = [float(case["executability_score"]) for case in cases if case["executability_score"] is not None]
    scalar_buckets = [case["scalar_bucket"] for case in cases]
    baseline_labels = [case["baseline_label"] for case in cases]
    two_axis_pairs = [(case["implementation_score"], case["executability_score"]) for case in cases]

    baseline_metrics_rows = []
    summaries = [
        representation_summary("scalar_bucket", scalar_buckets),
        representation_summary("stronger_baseline_label", baseline_labels),
        representation_summary("two_axis_pair", two_axis_pairs),
    ]
    for summary in summaries:
        name = summary["representation"]
        raw_values = {
            "scalar_bucket": scalar_buckets,
            "stronger_baseline_label": baseline_labels,
            "two_axis_pair": two_axis_pairs,
        }[name]
        loo = leave_one_out_unique_values(raw_values)
        summary["leave_one_out_unique_values_min"] = min(loo) if loo else 0
        summary["leave_one_out_unique_values_max"] = max(loo) if loo else 0
        summary["leave_one_out_unique_values_mean"] = mean([float(v) for v in loo]) or 0.0
        baseline_metrics_rows.append(summary)

    target_levels = [int(case["baseline_level"]) for case in cases]
    scalar_ordinals = [ordinal_bucket(case["scalar_bucket"]) for case in cases]
    scalar_ordinals_clean = [v if v is not None else -1 for v in scalar_ordinals]
    two_axis_sum = [float(case["two_axis_sum"]) for case in cases]
    two_axis_gap = [float(case["two_axis_gap"]) for case in cases]
    predicted_from_sum = [3 if score >= 1.5 else 2 if score >= 1.0 else 1 if score >= 0.4 else 0 for score in two_axis_sum]
    predicted_from_scalar = [2 if val >= 2 else 1 if val >= 1 else 0 for val in scalar_ordinals_clean]

    metrics_rows = [
        {
            "comparison": "scalar_vs_stronger_baseline",
            "metric": "balanced_accuracy",
            "value": balanced_accuracy(target_levels, predicted_from_scalar),
            "notes": "Undefined when stronger baseline has a singleton class only.",
        },
        {
            "comparison": "two_axis_sum_vs_stronger_baseline",
            "metric": "balanced_accuracy",
            "value": balanced_accuracy(target_levels, predicted_from_sum),
            "notes": "Undefined when stronger baseline has a singleton class only.",
        },
        {
            "comparison": "scalar_vs_stronger_baseline",
            "metric": "spearman_rho",
            "value": spearmanr([float(v) for v in scalar_ordinals_clean], [float(v) for v in target_levels]),
            "notes": "Ordinal association.",
        },
        {
            "comparison": "two_axis_sum_vs_stronger_baseline",
            "metric": "spearman_rho",
            "value": spearmanr(two_axis_sum, [float(v) for v in target_levels]),
            "notes": "Ordinal association.",
        },
        {
            "comparison": "implementation_vs_executability",
            "metric": "pearson_r",
            "value": pearsonr(impl_scores, exec_scores),
            "notes": "Undefined when either axis is constant.",
        },
        {
            "comparison": "scalar_vs_two_axis_sum",
            "metric": "pearson_r",
            "value": pearsonr(scalar_scores, two_axis_sum),
            "notes": "Undefined when either representation is constant.",
        },
        {
            "comparison": "scalar_vs_two_axis_pair",
            "metric": "pair_partition_purity",
            "value": 1.0 if len(set(zip(scalar_buckets, two_axis_pairs))) == 1 else None,
            "notes": "Here 1.0 means both representations collapse to a single joint cell; it is not evidence of informativeness.",
        },
        {
            "comparison": "stronger_baseline_vs_two_axis_pair",
            "metric": "pair_partition_purity",
            "value": 1.0 if len(set(zip(baseline_labels, two_axis_pairs))) == 1 else None,
            "notes": "Computed only as a compact degeneracy diagnostic.",
        },
    ]

    blocker_successes = sum(1 for case in cases if case["replay_cases_present"] <= 0.0)
    blocker_ci = exact_binom_two_sided_ci(blocker_successes, len(cases))
    metrics_rows.append(
        {
            "comparison": "review_blocker_replay_evidence_absent",
            "metric": "exact_binomial_95pct_ci",
            "value": None,
            "notes": f"{blocker_successes}/{len(cases)} cases lacked replay-case evidence; exact CI=[{blocker_ci[0]:.6f}, {blocker_ci[1]:.6f}]",
        }
    )

    paired_rows = []
    for case in cases:
        paired_rows.append(
            {
                "canonical_case_id": case["canonical_case_id"],
                "canonical_case_name": case["canonical_case_name"],
                "scalar_score": case["scalar_score"],
                "scalar_bucket": case["scalar_bucket"],
                "stronger_baseline_label": case["baseline_label"],
                "stronger_baseline_level": case["baseline_level"],
                "implementation_score": case["implementation_score"],
                "executability_score": case["executability_score"],
                "two_axis_sum": case["two_axis_sum"],
                "implementation_minus_executability": case["two_axis_gap"],
                "scalar_minus_two_axis_sum": (case["scalar_score"] or 0.0) - case["two_axis_sum"],
                "linkage_status": case["linkage_status"],
                "linkage_notes": case["linkage_notes"],
            }
        )

    summary = {
        "n_cases": len(cases),
        "scalar_unique_scores": len(set(scalar_scores)),
        "scalar_unique_buckets": len(set(scalar_buckets)),
        "baseline_unique_labels": len(set(baseline_labels)),
        "two_axis_unique_pairs": len(set(two_axis_pairs)),
        "all_cases_same_scalar": len(set(scalar_scores)) == 1,
        "all_cases_same_two_axis_pair": len(set(two_axis_pairs)) == 1,
        "all_cases_same_stronger_baseline": len(set(baseline_labels)) == 1,
        "replay_evidence_absent_ci_95pct": {"successes": blocker_successes, "trials": len(cases), "lower": blocker_ci[0], "upper": blocker_ci[1]},
    }
    return baseline_metrics_rows, metrics_rows, summary, paired_rows


def load_counterfactual_thresholds(rows: list[dict[str, str]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row.get("scenario_id", "")].append(
            {
                "score_key": row.get("score_key", ""),
                "threshold_gte": parse_float(row.get("threshold_gte")),
                "score_value": parse_float(row.get("score_value")),
                "coverage_rate": parse_float(row.get("coverage_rate")),
                "crossing_groups": parse_int(row.get("crossing_groups")),
                "non_crossing_groups": parse_int(row.get("non_crossing_groups")),
            }
        )
    for items in grouped.values():
        items.sort(key=lambda item: (item["score_key"], item["threshold_gte"] if item["threshold_gte"] is not None else float("inf")))
    return grouped


def counterfactual_axes_from_features(row: dict[str, str]) -> dict[str, Any]:
    impl_map = {
        "metadata_passed": parse_float(row.get("metadata_ready")) or 0.0,
        "replay_test_presence": parse_float(row.get("replay_scaffold")) or 0.0,
        "harness_scaffold_logic_evidence": min(parse_float(row.get("replay_scaffold")) or 0.0, parse_float(row.get("contract_context")) or 0.0, parse_float(row.get("no_logic_gap")) or 0.0),
        "chain_support": min(parse_float(row.get("chain_specificity")) or 0.0, parse_float(row.get("protocol_linkage")) or 0.0),
        "l2_to_l3_downgrade_evidence": parse_float(row.get("evm_harness_fit")) or 0.0,
    }
    exec_map = {
        "archive_availability": parse_float(row.get("metadata_ready")) or 0.0,
        "replay_test_presence": parse_float(row.get("replay_scaffold")) or 0.0,
        "chain_support": min(parse_float(row.get("chain_specificity")) or 0.0, parse_float(row.get("protocol_linkage")) or 0.0),
        "fork_block_availability": min(parse_float(row.get("tx_or_fork_anchor")) or 0.0, parse_float(row.get("rpc_binding")) or 0.0),
        "blocker_class_clear": min(parse_float(row.get("no_archive_blocker")) or 0.0, parse_float(row.get("no_logic_gap")) or 0.0),
    }
    impl_score = sum(impl_map.values()) / len(impl_map)
    exec_score = sum(exec_map.values()) / len(exec_map)
    return {
        "implementation_score_counterfactual": impl_score,
        "executability_score_counterfactual": exec_score,
        "implementation_features_json": impl_map,
        "executability_features_json": exec_map,
    }


def compute_counterfactual_analysis(scenario_rows: list[dict[str, str]], threshold_rows: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    thresholds_by_scenario = load_counterfactual_thresholds(threshold_rows)
    scenario_map: dict[str, dict[str, Any]] = {}
    output_rows: list[dict[str, Any]] = []
    for row in scenario_rows:
        scenario_id = row.get("scenario_id", "")
        derived = counterfactual_axes_from_features(row)
        record = {
            "scenario_id": scenario_id,
            "scenario_label": row.get("scenario_label", ""),
            "analysis_type": "scenario_state",
            "manipulation": scenario_id,
            "implementation_score_counterfactual": derived["implementation_score_counterfactual"],
            "executability_score_counterfactual": derived["executability_score_counterfactual"],
            "implementation_minus_executability": derived["implementation_score_counterfactual"] - derived["executability_score_counterfactual"],
            "equal_score": parse_float(row.get("equal_score")),
            "necessity_score": parse_float(row.get("necessity_score")),
            "equal_bucket": row.get("equal_bucket", ""),
            "necessity_bucket": row.get("necessity_bucket", ""),
            "independent_axis_signal": "",
            "passes_direction_test": "",
            "threshold_coverage_excerpt_json": thresholds_by_scenario.get(scenario_id, [])[:6],
            "implementation_features_json": derived["implementation_features_json"],
            "executability_features_json": derived["executability_features_json"],
        }
        scenario_map[scenario_id] = record
        output_rows.append(record)

    comparisons = [
        (
            "scaffold_toggle",
            "metadata_only",
            "metadata_plus_scaffold",
            "implementation_score_counterfactual",
            "executability_score_counterfactual",
            "Adding scaffold should move implementation more than executability.",
        ),
        (
            "logic_toggle",
            "metadata_plus_scaffold",
            "metadata_plus_scaffold_plus_logic",
            "implementation_score_counterfactual",
            "executability_score_counterfactual",
            "Adding logic evidence should move implementation and blocker clarity jointly.",
        ),
    ]

    comparison_rows = []
    for label, base_id, changed_id, primary_axis, secondary_axis, note in comparisons:
        if base_id not in scenario_map or changed_id not in scenario_map:
            continue
        base = scenario_map[base_id]
        changed = scenario_map[changed_id]
        impl_delta = changed["implementation_score_counterfactual"] - base["implementation_score_counterfactual"]
        exec_delta = changed["executability_score_counterfactual"] - base["executability_score_counterfactual"]
        if label == "scaffold_toggle":
            passes = impl_delta > 0.0 and impl_delta > exec_delta
            signal = "implementation_dominant" if passes else "not_separated"
        else:
            passes = impl_delta > 0.0 and exec_delta > 0.0
            signal = "joint_move_expected" if passes else "unexpected_direction"
        comparison_rows.append(
            {
                "scenario_id": changed_id,
                "scenario_label": changed["scenario_label"],
                "analysis_type": "paired_counterfactual_delta",
                "manipulation": label,
                "base_scenario_id": base_id,
                "changed_scenario_id": changed_id,
                "implementation_score_counterfactual": changed["implementation_score_counterfactual"],
                "executability_score_counterfactual": changed["executability_score_counterfactual"],
                "implementation_delta": impl_delta,
                "executability_delta": exec_delta,
                "independent_axis_signal": signal,
                "passes_direction_test": passes,
                "notes": note,
            }
        )
    output_rows.extend(comparison_rows)

    separation_summary = {
        "scenario_count": len(scenario_rows),
        "paired_tests": len(comparison_rows),
        "paired_tests_passed": sum(1 for row in comparison_rows if row.get("passes_direction_test") is True),
        "implementation_score_variance": variance([row["implementation_score_counterfactual"] for row in scenario_map.values()]),
        "executability_score_variance": variance([row["executability_score_counterfactual"] for row in scenario_map.values()]),
        "axis_correlation": pearsonr(
            [row["implementation_score_counterfactual"] for row in scenario_map.values()],
            [row["executability_score_counterfactual"] for row in scenario_map.values()],
        ),
        "threshold_score_keys_discovered": sorted({row.get("score_key", "") for row in threshold_rows if row.get("score_key", "")}),
    }
    return output_rows, separation_summary


def maybe_build_research_seed(case_summary: dict[str, Any], paths: dict[str, Path]) -> dict[str, Any] | None:
    if not (
        case_summary.get("all_cases_same_scalar")
        and case_summary.get("all_cases_same_two_axis_pair")
        and case_summary.get("all_cases_same_stronger_baseline")
    ):
        return None
    return {
        "title": "Repaired 12-case corpus collapses to one readiness cell under all three representations",
        "summary": "The repaired corpus provides no within-corpus variation for scalar readiness, stronger replay-grounded baseline strata, or the proposed two-axis representation. This blocks discriminative validation and suggests the reconstructed evidence path may have collapsed distinct incidents into a common fallback evidence profile.",
        "seed_type": "negative_result",
        "trigger": "All 12 repaired cases had scalar=0.55, implementation=0.2, executability=0.2, and the same stronger local-evidence baseline label.",
        "follow_up_questions": [
            "Can the repaired case construction recover per-incident replay artifacts instead of routing all cases through the same fallback source?",
            "Does validation become non-degenerate if replay outcome labels are imported directly from incident-specific local evidence rather than reconstructed provenance fallbacks?",
            "Are the counterfactual improvements aligned with the intended axes enough to justify collecting a new benchmark with real independent implementation and executability variation?",
        ],
        "tags": ["blockchain-security", "readiness-scoring", "degenerate-benchmark", "counterfactual-validation"],
        "confidence": "high",
        "evidence_paths": [
            str(paths["scoring_spec"]),
            str(paths["two_axis_scores"]),
            str(paths["provenance_audit"]),
        ],
    }


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    safe_print(f"[{now_utc()}] Starting baseline validation from {task_dir}")
    try:
        paths = discover_paths(task_dir)
        safe_print(f"[{now_utc()}] Resolved inputs: {json.dumps({k: str(v) for k, v in paths.items()}, sort_keys=True)}")

        scoring_spec = read_json(paths["scoring_spec"])
        provenance_rows, provenance_cols = read_csv(paths["provenance_audit"])
        two_axis_rows, two_axis_cols = read_csv(paths["two_axis_scores"])
        scenario_rows, scenario_cols = read_csv(paths["counterfactual_scenarios"])
        threshold_rows, threshold_cols = read_csv(paths["counterfactual_thresholds"])
        replay_reference_rows, replay_reference_cols = read_csv(paths["replay_baseline_reference"])

        safe_print(f"[{now_utc()}] Loaded {len(scoring_spec.get('per_case_reproduction', []))} repaired cases and {len(scenario_rows)} counterfactual scenarios")

        cases = build_case_table(scoring_spec, provenance_rows, two_axis_rows)
        baseline_metrics_rows, comparison_metrics_rows, case_summary, paired_rows = compare_representations(cases)
        counterfactual_rows, counterfactual_summary = compute_counterfactual_analysis(scenario_rows, threshold_rows)

        baseline_metrics_path = task_dir / "baseline_metrics.csv"
        comparison_metrics_path = task_dir / "two_axis_vs_scalar_metrics.csv"
        paired_path = task_dir / "paired_case_differences.csv"
        counterfactual_path = task_dir / "counterfactual_axis_separation.csv"

        write_csv(
            baseline_metrics_path,
            baseline_metrics_rows,
            [
                "representation",
                "n_cases",
                "n_unique_values",
                "most_common_value",
                "most_common_count",
                "partition_entropy_bits",
                "non_singleton_partition",
                "leave_one_out_unique_values_min",
                "leave_one_out_unique_values_max",
                "leave_one_out_unique_values_mean",
            ],
        )
        write_csv(
            comparison_metrics_path,
            comparison_metrics_rows,
            ["comparison", "metric", "value", "notes"],
        )
        write_csv(
            paired_path,
            paired_rows,
            [
                "canonical_case_id",
                "canonical_case_name",
                "scalar_score",
                "scalar_bucket",
                "stronger_baseline_label",
                "stronger_baseline_level",
                "implementation_score",
                "executability_score",
                "two_axis_sum",
                "implementation_minus_executability",
                "scalar_minus_two_axis_sum",
                "linkage_status",
                "linkage_notes",
            ],
        )

        counterfactual_fieldnames = sorted({key for row in counterfactual_rows for key in row.keys()})
        write_csv(counterfactual_path, counterfactual_rows, counterfactual_fieldnames)

        results = {
            "status": "ok",
            "generated_at_utc": now_utc(),
            "task_dir": str(task_dir),
            "inputs": {k: str(v) for k, v in paths.items()},
            "schema_inspection": {
                "provenance_audit_columns": provenance_cols,
                "two_axis_score_columns": two_axis_cols,
                "counterfactual_scenario_columns": scenario_cols,
                "counterfactual_threshold_columns": threshold_cols,
                "replay_baseline_reference_columns": replay_reference_cols,
                "per_case_reproduction_count": len(scoring_spec.get("per_case_reproduction", [])),
            },
            "repaired_case_validation": case_summary,
            "counterfactual_validation": counterfactual_summary,
            "outputs": {
                "baseline_metrics_csv": str(baseline_metrics_path),
                "two_axis_vs_scalar_metrics_csv": str(comparison_metrics_path),
                "paired_case_differences_csv": str(paired_path),
                "counterfactual_axis_separation_csv": str(counterfactual_path),
            },
        }

        seed = maybe_build_research_seed(case_summary, paths)
        if seed is not None:
            seed_path = task_dir / "research_seed.json"
            write_json(seed_path, seed)
            results["research_seed"] = seed
            results["research_seed_path"] = str(seed_path)

        write_json(task_dir / "results.json", results)
        safe_print(f"[{now_utc()}] Wrote outputs to {task_dir}")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at_utc": now_utc(),
            "task_dir": str(task_dir),
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            write_json(task_dir / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[{now_utc()}] ERROR: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())