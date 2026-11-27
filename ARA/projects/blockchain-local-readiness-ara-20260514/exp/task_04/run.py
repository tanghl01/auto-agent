#!/usr/bin/env python3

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
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


_PRINT_ENABLED = True


def safe_print(*args, **kwargs):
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


def clean_text(value):
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"", "nan", "null", "none"}:
        return ""
    return text


def normalize_bool(value):
    text = clean_text(value).lower()
    return text in {"1", "true", "t", "yes", "y"}


def parse_float(value):
    text = clean_text(value)
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def round4(value):
    return round(float(value), 4)


def fmt4(value):
    return f"{float(value):.4f}"


def load_csv(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def stable_case_id(row):
    for key in ("stable_case_id", "incident_slug", "slug", "incident"):
        value = clean_text(row.get(key))
        if value:
            return value
    raise ValueError(f"Unable to derive stable id from row: {row}")


def discover_feature_columns(rows, rubric_rows):
    rubric_features = [clean_text(row.get("feature")) for row in rubric_rows if clean_text(row.get("feature"))]
    if rubric_features:
        discovered = [feature for feature in rubric_features if any(feature in row for row in rows)]
        if discovered:
            return discovered
    score_like = {
        "stable_case_id",
        "incident_name",
        "incident_slug",
        "chain_normalized",
        "status",
        "normalized_outcome",
        "blocker_category",
        "blocker",
        "rpc_env",
        "fork_block",
        "test_path",
        "replay_test",
        "equal_score",
        "necessity_score",
        "equal_bucket",
        "necessity_bucket",
    }
    numeric_binary = []
    if not rows:
        return numeric_binary
    for key in rows[0].keys():
        if key in score_like:
            continue
        values = {clean_text(row.get(key)) for row in rows}
        if values and values.issubset({"0", "1"}):
            numeric_binary.append(key)
    return numeric_binary


def discover_thresholds(threshold_rows, score_rows):
    values = set()
    for row in threshold_rows:
        threshold = parse_float(row.get("threshold_gte"))
        if threshold is not None:
            values.add(round4(threshold))
    for score_key in ("equal_score", "necessity_score"):
        for row in score_rows:
            value = parse_float(row.get(score_key))
            if value is not None:
                values.add(round4(value))
    return sorted(values)


def parse_weights(rubric_rows, feature_columns):
    equal_weights = {}
    necessity_weights = {}
    for feature in feature_columns:
        equal_weights[feature] = 1.0
        necessity_weights[feature] = 1.0
    for row in rubric_rows:
        feature = clean_text(row.get("feature"))
        if feature not in feature_columns:
            continue
        equal_weights[feature] = parse_float(row.get("equal_weight")) or 1.0
        necessity_weights[feature] = parse_float(row.get("necessity_weight")) or 1.0
    return equal_weights, necessity_weights


def bucketize(score):
    if score >= 80.0:
        return "high"
    if score >= 50.0:
        return "medium"
    return "low"


def score_from_features(feature_values, equal_weights, necessity_weights, enabled_features=None):
    enabled = set(enabled_features or feature_values.keys())
    equal_total = sum(equal_weights[name] for name in feature_values.keys())
    necessity_total = sum(necessity_weights[name] for name in feature_values.keys())
    equal_hit = sum(feature_values[name] * equal_weights[name] for name in enabled)
    necessity_hit = sum(feature_values[name] * necessity_weights[name] for name in enabled)
    equal_score = 0.0 if equal_total <= 0 else 100.0 * equal_hit / equal_total
    necessity_score = 0.0 if necessity_total <= 0 else 100.0 * necessity_hit / necessity_total
    return round4(equal_score), round4(necessity_score)


def outcome_counts(rows):
    counts = {"verified": 0, "failed": 0, "no_test": 0}
    for row in rows:
        status = clean_text(row.get("status"))
        if status in counts:
            counts[status] += 1
    return counts


def mean(values):
    return sum(values) / len(values) if values else None


def build_variants():
    return [
        {"variant_id": "full", "variant_label": "Full rubric", "disabled_features": []},
        {
            "variant_id": "minus_logic",
            "variant_label": "Exclude replay-logic sufficiency evidence",
            "disabled_features": ["no_logic_gap"],
        },
        {
            "variant_id": "minus_scaffold",
            "variant_label": "Exclude replay scaffold evidence",
            "disabled_features": ["replay_scaffold", "contract_context"],
        },
        {
            "variant_id": "minus_scaffold_and_logic",
            "variant_label": "Exclude scaffold and replay-logic evidence",
            "disabled_features": ["replay_scaffold", "contract_context", "no_logic_gap"],
        },
    ]


def build_ablation_rows(per_case_rows, feature_columns, equal_weights, necessity_weights, variants):
    output = []
    by_variant = {}
    for variant in variants:
        disabled = set(variant["disabled_features"])
        enabled = [feature for feature in feature_columns if feature not in disabled]
        variant_rows = []
        for row in per_case_rows:
            feature_values = {feature: int(parse_float(row.get(feature)) or 0) for feature in feature_columns}
            equal_score, necessity_score = score_from_features(feature_values, equal_weights, necessity_weights, enabled)
            variant_row = dict(row)
            variant_row["variant_id"] = variant["variant_id"]
            variant_row["variant_label"] = variant["variant_label"]
            variant_row["disabled_features"] = ";".join(variant["disabled_features"])
            variant_row["equal_score"] = equal_score
            variant_row["necessity_score"] = necessity_score
            variant_row["equal_bucket"] = bucketize(equal_score)
            variant_row["necessity_bucket"] = bucketize(necessity_score)
            base_equal = parse_float(row.get("equal_score")) or 0.0
            base_necessity = parse_float(row.get("necessity_score")) or 0.0
            variant_row["equal_delta_vs_full"] = round4(equal_score - base_equal)
            variant_row["necessity_delta_vs_full"] = round4(necessity_score - base_necessity)
            variant_rows.append(variant_row)
            output.append(variant_row)
        by_variant[variant["variant_id"]] = variant_rows
    return output, by_variant


def summarize_variant_table(by_variant, variants):
    rows = []
    for variant in variants:
        variant_rows = by_variant[variant["variant_id"]]
        counts = outcome_counts(variant_rows)
        equal_scores = [parse_float(row.get("equal_score")) or 0.0 for row in variant_rows]
        necessity_scores = [parse_float(row.get("necessity_score")) or 0.0 for row in variant_rows]
        equal_deltas = [parse_float(row.get("equal_delta_vs_full")) or 0.0 for row in variant_rows]
        necessity_deltas = [parse_float(row.get("necessity_delta_vs_full")) or 0.0 for row in variant_rows]
        rows.append(
            {
                "variant_id": variant["variant_id"],
                "variant_label": variant["variant_label"],
                "disabled_features": ";".join(variant["disabled_features"]),
                "n_cases": len(variant_rows),
                "verified_cases": counts["verified"],
                "failed_cases": counts["failed"],
                "no_test_cases": counts["no_test"],
                "mean_equal_score": fmt4(mean(equal_scores) or 0.0),
                "mean_necessity_score": fmt4(mean(necessity_scores) or 0.0),
                "mean_equal_delta_vs_full": fmt4(mean(equal_deltas) or 0.0),
                "mean_necessity_delta_vs_full": fmt4(mean(necessity_deltas) or 0.0),
                "min_equal_score": fmt4(min(equal_scores) if equal_scores else 0.0),
                "max_equal_score": fmt4(max(equal_scores) if equal_scores else 0.0),
                "min_necessity_score": fmt4(min(necessity_scores) if necessity_scores else 0.0),
                "max_necessity_score": fmt4(max(necessity_scores) if necessity_scores else 0.0),
            }
        )
    return rows


def build_threshold_summary(by_variant, variants, thresholds):
    rows = []
    disagreements = []
    disagreement_summary = []
    verified_total_cache = {}
    for variant in variants:
        variant_rows = by_variant[variant["variant_id"]]
        for score_key in ("equal_score", "necessity_score"):
            verified_total = sum(1 for row in variant_rows if clean_text(row.get("status")) == "verified")
            verified_total_cache[(variant["variant_id"], score_key)] = verified_total
            for threshold in thresholds:
                selected = [row for row in variant_rows if (parse_float(row.get(score_key)) or 0.0) >= threshold]
                counts = outcome_counts(selected)
                purity = counts["verified"] / len(selected) if selected else 0.0
                coverage = counts["verified"] / verified_total if verified_total else 0.0
                false_positive_count = counts["failed"] + counts["no_test"]
                false_negative_count = verified_total - counts["verified"]
                rows.append(
                    {
                        "variant_id": variant["variant_id"],
                        "variant_label": variant["variant_label"],
                        "disabled_features": ";".join(variant["disabled_features"]),
                        "score_key": score_key,
                        "threshold_gte": fmt4(threshold),
                        "n_cases": len(variant_rows),
                        "selected_cases": len(selected),
                        "selected_rate": fmt4(len(selected) / len(variant_rows) if variant_rows else 0.0),
                        "verified_selected": counts["verified"],
                        "failed_selected": counts["failed"],
                        "no_test_selected": counts["no_test"],
                        "purity_verified_rate": fmt4(purity),
                        "coverage_verified_rate": fmt4(coverage),
                        "false_positive_count": false_positive_count,
                        "false_negative_count": false_negative_count,
                    }
                )
                disagreement_summary.append(
                    {
                        "variant_id": variant["variant_id"],
                        "score_key": score_key,
                        "threshold_gte": fmt4(threshold),
                        "false_positive_count": false_positive_count,
                        "false_negative_count": false_negative_count,
                    }
                )
                for row in variant_rows:
                    score_value = parse_float(row.get(score_key)) or 0.0
                    predicted_positive = score_value >= threshold
                    actual_positive = clean_text(row.get("status")) == "verified"
                    disagreement_type = ""
                    if predicted_positive and not actual_positive:
                        disagreement_type = "false_positive"
                    elif (not predicted_positive) and actual_positive:
                        disagreement_type = "false_negative"
                    if disagreement_type:
                        disagreements.append(
                            {
                                "variant_id": variant["variant_id"],
                                "variant_label": variant["variant_label"],
                                "score_key": score_key,
                                "threshold_gte": fmt4(threshold),
                                "disagreement_type": disagreement_type,
                                "stable_case_id": row["stable_case_id"],
                                "incident_name": row.get("incident_name", ""),
                                "status": row.get("status", ""),
                                "blocker_category": row.get("blocker_category", ""),
                                "score_value": fmt4(score_value),
                            }
                        )
    return rows, disagreement_summary, disagreements


def choose_group_count_field(counterfactual_rows):
    candidates = [
        "benchmark_denominator_groups_numeric",
        "benchmark_denominator_groups",
        "observed_blocker_count_numeric",
        "observed_blocker_count",
    ]
    for key in candidates:
        values = [parse_float(row.get(key)) for row in counterfactual_rows]
        numeric = [value for value in values if value is not None]
        if numeric:
            return key
    raise ValueError("Unable to determine counterfactual benchmark denominator column")


def blocker_to_feature_map():
    return {
        "rpc_configuration": ["rpc_binding"],
        "historical_state": ["no_archive_blocker"],
        "block_number": ["tx_or_fork_anchor"],
        "transaction_hash": ["tx_or_fork_anchor"],
        "contract_addresses": ["metadata_ready"],
        "test_scaffold": ["replay_scaffold", "contract_context"],
        "replay_logic": ["no_logic_gap"],
    }


def build_scenarios():
    return [
        {
            "scenario_id": "metadata_only",
            "scenario_label": "Metadata only",
            "feature_overrides": {
                "chain_specificity": 1,
                "protocol_linkage": 1,
                "tx_or_fork_anchor": 1,
                "replay_scaffold": 0,
                "rpc_binding": 1,
                "metadata_ready": 1,
                "contract_context": 0,
                "no_archive_blocker": 0,
                "no_logic_gap": 0,
                "evm_harness_fit": 1,
            },
        },
        {
            "scenario_id": "metadata_plus_scaffold",
            "scenario_label": "Metadata plus scaffold",
            "feature_overrides": {
                "chain_specificity": 1,
                "protocol_linkage": 1,
                "tx_or_fork_anchor": 1,
                "replay_scaffold": 1,
                "rpc_binding": 1,
                "metadata_ready": 1,
                "contract_context": 1,
                "no_archive_blocker": 0,
                "no_logic_gap": 0,
                "evm_harness_fit": 1,
            },
        },
        {
            "scenario_id": "metadata_plus_scaffold_plus_logic",
            "scenario_label": "Metadata plus scaffold plus logic",
            "feature_overrides": {
                "chain_specificity": 1,
                "protocol_linkage": 1,
                "tx_or_fork_anchor": 1,
                "replay_scaffold": 1,
                "rpc_binding": 1,
                "metadata_ready": 1,
                "contract_context": 1,
                "no_archive_blocker": 0,
                "no_logic_gap": 1,
                "evm_harness_fit": 1,
            },
        },
    ]


def build_counterfactual_tables(counterfactual_rows, feature_columns, equal_weights, necessity_weights, thresholds):
    group_count_field = choose_group_count_field(counterfactual_rows)
    total_groups = int(round(parse_float(counterfactual_rows[0].get(group_count_field)) or 0.0))
    blockers = blocker_to_feature_map()
    scenarios = build_scenarios()
    scenario_rows = []
    coverage_rows = []
    for scenario in scenarios:
        feature_values = {feature: int(scenario["feature_overrides"].get(feature, 0)) for feature in feature_columns}
        equal_score, necessity_score = score_from_features(feature_values, equal_weights, necessity_weights, feature_columns)
        artifact_coverage = {}
        satisfied = []
        unsatisfied = []
        for row in counterfactual_rows:
            blocker = clean_text(row.get("blocker_type")) or clean_text(row.get("blocker_category"))
            mapped_features = blockers.get(blocker, [])
            solved = bool(mapped_features) and all(feature_values.get(feature, 0) == 1 for feature in mapped_features)
            artifact_coverage[blocker] = total_groups if solved else 0
            if solved:
                satisfied.append(blocker)
            else:
                unsatisfied.append(blocker)
        scenario_row = {
            "scenario_id": scenario["scenario_id"],
            "scenario_label": scenario["scenario_label"],
            "total_benchmark_groups": total_groups,
        }
        for feature in feature_columns:
            scenario_row[feature] = feature_values.get(feature, 0)
        scenario_row.update(
            {
                "equal_score": fmt4(equal_score),
                "necessity_score": fmt4(necessity_score),
                "equal_bucket": bucketize(equal_score),
                "necessity_bucket": bucketize(necessity_score),
                "satisfied_blockers": ";".join(sorted(satisfied)),
                "unsatisfied_blockers": ";".join(sorted(unsatisfied)),
                "artifact_coverage_json": json.dumps(dict(sorted(artifact_coverage.items())), sort_keys=True),
            }
        )
        scenario_rows.append(scenario_row)
        for score_key, score_value in (("equal_score", equal_score), ("necessity_score", necessity_score)):
            for threshold in thresholds:
                crossing = total_groups if score_value >= threshold else 0
                coverage_rows.append(
                    {
                        "scenario_id": scenario["scenario_id"],
                        "scenario_label": scenario["scenario_label"],
                        "score_key": score_key,
                        "threshold_gte": fmt4(threshold),
                        "score_value": fmt4(score_value),
                        "crossing_groups": crossing,
                        "coverage_rate": fmt4(crossing / total_groups if total_groups else 0.0),
                        "non_crossing_groups": total_groups - crossing,
                    }
                )
    return scenario_rows, coverage_rows


def maybe_build_research_seed(scenario_rows, thresholds):
    by_id = {row["scenario_id"]: row for row in scenario_rows}
    logic_row = by_id.get("metadata_plus_scaffold_plus_logic")
    if not logic_row:
        return None
    equal_score = parse_float(logic_row.get("equal_score")) or 0.0
    necessity_score = parse_float(logic_row.get("necessity_score")) or 0.0
    missed_high_thresholds = [threshold for threshold in thresholds if threshold >= 90.0 and equal_score < threshold]
    if not missed_high_thresholds and necessity_score >= 90.0:
        return None
    return {
        "title": "Staged artifacts never clear high readiness thresholds without archive-state availability",
        "summary": "Even when metadata, scaffold, and replay logic are staged in, the counterfactual benchmark groups remain below the high-threshold readiness regime because archive-state requirements stay unsatisfied.",
        "seed_type": "broken_assumption",
        "trigger": {
            "high_thresholds_without_group_crossings": missed_high_thresholds or [threshold for threshold in thresholds if threshold > equal_score],
            "max_threshold_evaluated": max(thresholds) if thresholds else None,
            "metadata_plus_scaffold_plus_logic_equal_score": round4(equal_score),
            "metadata_plus_scaffold_plus_logic_necessity_score": round4(necessity_score),
        },
        "follow_up_questions": [
            "Does adding an explicit archive-state artifact stage collapse the apparent non-linearity in readiness threshold crossings?",
            "Should historical-state availability be treated as a separate readiness axis rather than bundled into a scalar score?",
        ],
        "tags": [
            "counterfactual-readiness",
            "threshold-crossing",
            "archive-state",
            "blockchain-security",
        ],
        "confidence": "medium",
        "evidence_paths": [
            "counterfactual_scenario_table.csv",
            "counterfactual_threshold_coverage_summary.csv",
            "results.json",
        ],
    }


def main():
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = script_path.parents[2]
    task01_dir = project_root / "exp" / "task_01"
    task03_dir = project_root / "exp" / "task_03"

    input_paths = {
        "counterfactual_groups": task01_dir / "cleaned_counterfactual_groups.csv",
        "blocker_matrix": task01_dir / "cleaned_blocker_matrix.csv",
        "per_case_scores": task03_dir / "per_case_replay_readiness_scores.csv",
        "rubric_spec": task03_dir / "replay_readiness_rubric_spec.csv",
        "threshold_equal": task03_dir / "threshold_summary_equal_score.csv",
        "threshold_necessity": task03_dir / "threshold_summary_necessity_score.csv",
    }
    missing = [str(path) for path in input_paths.values() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {missing}")

    safe_print(f"[info] project_root={project_root}")
    safe_print("[info] loading prior task artifacts")

    per_case_rows, per_case_columns = load_csv(input_paths["per_case_scores"])
    rubric_rows, rubric_columns = load_csv(input_paths["rubric_spec"])
    counterfactual_rows, counterfactual_columns = load_csv(input_paths["counterfactual_groups"])
    threshold_equal_rows, _ = load_csv(input_paths["threshold_equal"])
    threshold_necessity_rows, _ = load_csv(input_paths["threshold_necessity"])

    feature_columns = discover_feature_columns(per_case_rows, rubric_rows)
    equal_weights, necessity_weights = parse_weights(rubric_rows, feature_columns)
    thresholds = discover_thresholds(threshold_equal_rows + threshold_necessity_rows, per_case_rows)

    safe_print(f"[info] realized cases={len(per_case_rows)} feature_columns={len(feature_columns)} thresholds={len(thresholds)}")

    variants = build_variants()
    ablation_rows, by_variant = build_ablation_rows(per_case_rows, feature_columns, equal_weights, necessity_weights, variants)
    variant_table_rows = summarize_variant_table(by_variant, variants)
    ablation_threshold_rows, disagreement_summary_rows, disagreement_rows = build_threshold_summary(by_variant, variants, thresholds)
    scenario_rows, counterfactual_threshold_rows = build_counterfactual_tables(
        counterfactual_rows,
        feature_columns,
        equal_weights,
        necessity_weights,
        thresholds,
    )

    ablation_per_case_columns = (
        ["variant_id", "variant_label", "disabled_features"]
        + [column for column in per_case_columns if column not in {"equal_score", "necessity_score", "equal_bucket", "necessity_bucket"}]
        + feature_columns
        + ["equal_score", "necessity_score", "equal_bucket", "necessity_bucket", "equal_delta_vs_full", "necessity_delta_vs_full"]
    )
    ablation_per_case_columns = list(dict.fromkeys(ablation_per_case_columns))

    scenario_columns = [
        "scenario_id",
        "scenario_label",
        "total_benchmark_groups",
        *feature_columns,
        "equal_score",
        "necessity_score",
        "equal_bucket",
        "necessity_bucket",
        "satisfied_blockers",
        "unsatisfied_blockers",
        "artifact_coverage_json",
    ]

    write_csv(task_dir / "ablation_per_case_scores.csv", ablation_per_case_columns, ablation_rows)
    write_csv(
        task_dir / "ablation_variant_table.csv",
        [
            "variant_id",
            "variant_label",
            "disabled_features",
            "n_cases",
            "verified_cases",
            "failed_cases",
            "no_test_cases",
            "mean_equal_score",
            "mean_necessity_score",
            "mean_equal_delta_vs_full",
            "mean_necessity_delta_vs_full",
            "min_equal_score",
            "max_equal_score",
            "min_necessity_score",
            "max_necessity_score",
        ],
        variant_table_rows,
    )
    write_csv(
        task_dir / "ablation_threshold_coverage_summary.csv",
        [
            "variant_id",
            "variant_label",
            "disabled_features",
            "score_key",
            "threshold_gte",
            "n_cases",
            "selected_cases",
            "selected_rate",
            "verified_selected",
            "failed_selected",
            "no_test_selected",
            "purity_verified_rate",
            "coverage_verified_rate",
            "false_positive_count",
            "false_negative_count",
        ],
        ablation_threshold_rows,
    )
    write_csv(
        task_dir / "disagreement_summary.csv",
        ["variant_id", "score_key", "threshold_gte", "false_positive_count", "false_negative_count"],
        disagreement_summary_rows,
    )
    write_csv(
        task_dir / "disagreement_case_inventory.csv",
        [
            "variant_id",
            "variant_label",
            "score_key",
            "threshold_gte",
            "disagreement_type",
            "stable_case_id",
            "incident_name",
            "status",
            "blocker_category",
            "score_value",
        ],
        disagreement_rows,
    )
    write_csv(task_dir / "counterfactual_scenario_table.csv", scenario_columns, scenario_rows)
    write_csv(
        task_dir / "counterfactual_threshold_coverage_summary.csv",
        [
            "scenario_id",
            "scenario_label",
            "score_key",
            "threshold_gte",
            "score_value",
            "crossing_groups",
            "coverage_rate",
            "non_crossing_groups",
        ],
        counterfactual_threshold_rows,
    )

    research_seed = maybe_build_research_seed(scenario_rows, thresholds)
    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "task_dir": str(task_dir),
        "inputs": {key: str(path) for key, path in input_paths.items()},
        "schemas": {
            "per_case_columns": per_case_columns,
            "rubric_columns": rubric_columns,
            "counterfactual_group_columns": counterfactual_columns,
            "feature_columns": feature_columns,
            "thresholds": thresholds,
        },
        "variants": variants,
        "scenarios": [{"scenario_id": row["scenario_id"], "scenario_label": row["scenario_label"]} for row in scenario_rows],
        "row_counts": {
            "per_case_rows": len(per_case_rows),
            "ablation_per_case_rows": len(ablation_rows),
            "counterfactual_group_rows": len(counterfactual_rows),
            "scenario_rows": len(scenario_rows),
            "disagreement_rows": len(disagreement_rows),
        },
        "key_metrics": {
            "full_variant_mean_equal_score": parse_float(variant_table_rows[0]["mean_equal_score"]) if variant_table_rows else None,
            "full_variant_mean_necessity_score": parse_float(variant_table_rows[0]["mean_necessity_score"]) if variant_table_rows else None,
            "scenario_scores": {
                row["scenario_id"]: {
                    "equal_score": parse_float(row["equal_score"]),
                    "necessity_score": parse_float(row["necessity_score"]),
                    "unsatisfied_blockers": [item for item in row["unsatisfied_blockers"].split(";") if item],
                }
                for row in scenario_rows
            },
            "thresholds_evaluated": thresholds,
        },
        "outputs": {
            "ablation_per_case_scores_csv": "ablation_per_case_scores.csv",
            "ablation_variant_table_csv": "ablation_variant_table.csv",
            "ablation_threshold_coverage_summary_csv": "ablation_threshold_coverage_summary.csv",
            "counterfactual_scenario_table_csv": "counterfactual_scenario_table.csv",
            "counterfactual_threshold_coverage_summary_csv": "counterfactual_threshold_coverage_summary.csv",
            "disagreement_summary_csv": "disagreement_summary.csv",
            "disagreement_case_inventory_csv": "disagreement_case_inventory.csv",
            "results_json": "results.json",
        },
    }
    if research_seed:
        results["research_seed"] = research_seed
        results["research_seeds"] = [research_seed]
        with (task_dir / "research_seed.json").open("w", encoding="utf-8") as handle:
            json.dump(research_seed, handle, indent=2, sort_keys=True)
    elif (task_dir / "research_seed.json").exists():
        (task_dir / "research_seed.json").unlink()

    with (task_dir / "results.json").open("w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2, sort_keys=True)

    safe_print("[info] wrote ablation and counterfactual outputs")
    safe_print("[info] done")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "status": "error",
            "error_type": exc.__class__.__name__,
            "error_message": str(exc),
        }
        try:
            with Path("results.json").open("w", encoding="utf-8") as handle:
                json.dump(error_payload, handle, indent=2, sort_keys=True)
        except Exception:
            pass
        safe_print(f"[error] {exc.__class__.__name__}: {exc}")
        raise