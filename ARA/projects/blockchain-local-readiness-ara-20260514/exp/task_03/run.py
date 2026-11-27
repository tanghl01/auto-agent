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
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def normalize_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "t", "yes", "y"}


def clean_text(value):
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in {"", "nan", "null"}:
        return ""
    return text


def clean_chain(value):
    return clean_text(value).lower().replace("-", "_")


def parse_float(value):
    text = clean_text(value)
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def format_score(value):
    return f"{value:.4f}"


def load_csv(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fieldnames = list(reader.fieldnames or [])
    return rows, fieldnames


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def stable_key(row):
    for key in ("stable_case_id", "incident_slug", "slug", "incident"):
        value = clean_text(row.get(key))
        if value:
            return value
    raise ValueError(f"Could not derive stable key from row: {row}")


def bucket_for_score(score):
    if score >= 70.0:
        return "high"
    return "low"


def outcome_rank(value):
    mapping = {"no_test": 0, "failed": 1, "verified": 2}
    return mapping.get(clean_text(value), -1)


def build_rubric():
    return [
        {
            "feature": "chain_specificity",
            "description": "Case names a concrete chain rather than blank or multi-chain scope.",
            "source_fields": ["chain_normalized", "chain"],
            "derivation": "1 if chain_normalized/chain is present and not equal to multi-evm/multi_evm; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 1.0,
        },
        {
            "feature": "protocol_linkage",
            "description": "Case has a stable incident/protocol linkage slug.",
            "source_fields": ["incident_slug", "slug", "stable_case_id"],
            "derivation": "1 if incident_slug or slug is present and stable_case_id is present; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 1.0,
        },
        {
            "feature": "tx_or_fork_anchor",
            "description": "Case has an on-chain replay anchor locally observable from replay metadata.",
            "source_fields": ["fork_block", "fork_block_numeric", "command"],
            "derivation": "1 if a positive fork_block/fork_block_numeric is present; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 2.0,
        },
        {
            "feature": "replay_scaffold",
            "description": "Replay scaffold exists locally.",
            "source_fields": ["test_path", "replay_test", "has_replay_test", "has_replay_test_bool"],
            "derivation": "1 if test_path or replay_test is present, or blocker matrix says has_replay_test=true; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 3.0,
        },
        {
            "feature": "rpc_binding",
            "description": "Case binds to a chain RPC environment and local blocker matrix says RPC is configured.",
            "source_fields": ["rpc_env", "rpc_configured", "rpc_configured_bool"],
            "derivation": "1 if rpc_env present and rpc_configured=true; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 2.0,
        },
        {
            "feature": "metadata_ready",
            "description": "Local replay metadata passed validation.",
            "source_fields": ["metadata_status", "metadata_passed", "metadata_passed_bool"],
            "derivation": "1 if metadata_status=passed or metadata_passed=true; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 2.0,
        },
        {
            "feature": "contract_context",
            "description": "Replay has concrete contract/test context locally observable.",
            "source_fields": ["test_path", "command", "replay_test", "log_path"],
            "derivation": "1 if test_path and replay_test are present, or a non-empty replay command/log path exists; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 1.0,
        },
        {
            "feature": "no_archive_blocker",
            "description": "Replay is not blocked by archive-state requirements.",
            "source_fields": ["needs_archive_rpc", "needs_archive_rpc_bool", "blocker_category", "blocker"],
            "derivation": "1 if needs_archive_rpc is false and blocker is not archive_state_unavailable; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 2.0,
        },
        {
            "feature": "no_logic_gap",
            "description": "Replay is not missing implementation/replay logic according to blocker-derived requirements.",
            "source_fields": ["needs_replay_logic", "needs_replay_logic_bool", "blocker_category"],
            "derivation": "1 if needs_replay_logic is false and blocker_category is not replay_implementation_gap; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 3.0,
        },
        {
            "feature": "evm_harness_fit",
            "description": "Replay does not require a non-EVM harness absent from the local workflow.",
            "source_fields": ["needs_non_evm_harness", "needs_non_evm_harness_bool", "chain_normalized"],
            "derivation": "1 if needs_non_evm_harness is false; else 0",
            "equal_weight": 1.0,
            "necessity_weight": 2.0,
        },
    ]


def compute_features(replay_row, blocker_row):
    chain_value = clean_text(replay_row.get("chain_normalized")) or clean_text(replay_row.get("chain"))
    chain_norm = clean_chain(chain_value)
    incident_slug = clean_text(replay_row.get("incident_slug")) or clean_text(replay_row.get("slug"))
    stable_case = clean_text(replay_row.get("stable_case_id"))
    fork_block = parse_float(replay_row.get("fork_block_numeric"))
    if fork_block is None:
        fork_block = parse_float(replay_row.get("fork_block"))
    test_path = clean_text(replay_row.get("test_path"))
    replay_test = clean_text(replay_row.get("replay_test"))
    rpc_env = clean_text(replay_row.get("rpc_env"))
    metadata_status = clean_text(replay_row.get("metadata_status")).lower()
    command = clean_text(replay_row.get("command"))
    log_path = clean_text(replay_row.get("log_path"))
    blocker = clean_text(replay_row.get("blocker")) or clean_text(blocker_row.get("blocker"))
    blocker_category = clean_text(replay_row.get("blocker_category")) or clean_text(blocker_row.get("blocker_category"))

    has_replay_test = normalize_bool(blocker_row.get("has_replay_test_bool")) or normalize_bool(blocker_row.get("has_replay_test"))
    rpc_configured = normalize_bool(blocker_row.get("rpc_configured_bool")) or normalize_bool(blocker_row.get("rpc_configured"))
    metadata_passed = normalize_bool(blocker_row.get("metadata_passed_bool")) or normalize_bool(blocker_row.get("metadata_passed"))
    needs_archive_rpc = normalize_bool(blocker_row.get("needs_archive_rpc_bool")) or normalize_bool(blocker_row.get("needs_archive_rpc"))
    needs_replay_logic = normalize_bool(blocker_row.get("needs_replay_logic_bool")) or normalize_bool(blocker_row.get("needs_replay_logic"))
    needs_non_evm_harness = normalize_bool(blocker_row.get("needs_non_evm_harness_bool")) or normalize_bool(blocker_row.get("needs_non_evm_harness"))

    features = {
        "chain_specificity": int(bool(chain_norm) and chain_norm not in {"multi_evm", "multi-evm", "multi_chain", "multi-chain"}),
        "protocol_linkage": int(bool(incident_slug) and bool(stable_case)),
        "tx_or_fork_anchor": int(fork_block is not None and fork_block > 0),
        "replay_scaffold": int(bool(test_path or replay_test or has_replay_test)),
        "rpc_binding": int(bool(rpc_env) and rpc_configured),
        "metadata_ready": int(metadata_status == "passed" or metadata_passed),
        "contract_context": int(bool((test_path and replay_test) or command or log_path)),
        "no_archive_blocker": int((not needs_archive_rpc) and blocker != "archive_state_unavailable"),
        "no_logic_gap": int((not needs_replay_logic) and blocker_category != "replay_implementation_gap"),
        "evm_harness_fit": int(not needs_non_evm_harness),
    }
    return features


def score_case(features, rubric):
    equal_total = sum(item["equal_weight"] for item in rubric)
    necessity_total = sum(item["necessity_weight"] for item in rubric)
    equal_score = 100.0 * sum(features[item["feature"]] * item["equal_weight"] for item in rubric) / equal_total
    necessity_score = 100.0 * sum(features[item["feature"]] * item["necessity_weight"] for item in rubric) / necessity_total
    return round(equal_score, 4), round(necessity_score, 4)


def summarize_thresholds(rows, metric):
    unique_scores = sorted({row[metric] for row in rows})
    summaries = []
    for threshold in unique_scores:
        subset = [row for row in rows if row[metric] >= threshold]
        counts = outcome_counts(subset)
        verified_rate = counts["verified"] / len(subset) if subset else 0.0
        summaries.append(
            {
                "metric": metric,
                "threshold_gte": format_score(threshold),
                "n_cases": len(subset),
                "verified": counts["verified"],
                "failed": counts["failed"],
                "no_test": counts["no_test"],
                "verified_rate": format_score(verified_rate),
            }
        )
    return summaries


def outcome_counts(rows):
    counts = {"verified": 0, "failed": 0, "no_test": 0}
    for row in rows:
        outcome = clean_text(row["status"])
        if outcome in counts:
            counts[outcome] += 1
    return counts


def summarize_buckets(rows, metric, bucket_field):
    ordered_buckets = ["low", "high"]
    summaries = []
    for bucket in ordered_buckets:
        subset = [row for row in rows if row[bucket_field] == bucket]
        if not subset:
            continue
        counts = outcome_counts(subset)
        values = [row[metric] for row in subset]
        summaries.append(
            {
                "metric": metric,
                "bucket": bucket,
                "n_cases": len(subset),
                "verified": counts["verified"],
                "failed": counts["failed"],
                "no_test": counts["no_test"],
                "score_min": format_score(min(values)),
                "score_max": format_score(max(values)),
            }
        )
    return summaries


def contingency_rows(rows, dimension, value_field):
    output = []
    ordered_values = []
    for row in rows:
        value = row[value_field]
        if value not in ordered_values:
            ordered_values.append(value)
    for value in ordered_values:
        subset = [row for row in rows if row[value_field] == value]
        counts = outcome_counts(subset)
        output.append(
            {
                "dimension": dimension,
                "value": value,
                "n_cases": len(subset),
                "verified": counts["verified"],
                "failed": counts["failed"],
                "no_test": counts["no_test"],
            }
        )
    total_counts = outcome_counts(rows)
    output.append(
        {
            "dimension": dimension,
            "value": "__total__",
            "n_cases": len(rows),
            "verified": total_counts["verified"],
            "failed": total_counts["failed"],
            "no_test": total_counts["no_test"],
        }
    )
    return output


def monotonicity_summary(rows, metric):
    pairs = [
        ("verified", "failed"),
        ("verified", "no_test"),
        ("failed", "no_test"),
    ]
    pair_details = {}
    concordant = 0
    discordant = 0
    ties = 0
    for higher, lower in pairs:
        high_rows = [row for row in rows if row["status"] == higher]
        low_rows = [row for row in rows if row["status"] == lower]
        pair_key = f"{higher}_vs_{lower}"
        pair_concordant = 0
        pair_discordant = 0
        pair_ties = 0
        for left in high_rows:
            for right in low_rows:
                left_score = left[metric]
                right_score = right[metric]
                if left_score > right_score:
                    pair_concordant += 1
                    concordant += 1
                elif left_score < right_score:
                    pair_discordant += 1
                    discordant += 1
                else:
                    pair_ties += 1
                    ties += 1
        total = pair_concordant + pair_discordant + pair_ties
        pair_details[pair_key] = {
            "concordant": pair_concordant,
            "discordant": pair_discordant,
            "ties": pair_ties,
            "total": total,
        }
    comparisons = concordant + discordant + ties
    monotonicity_rate = concordant / comparisons if comparisons else None
    strict_denom = concordant + discordant
    strict_rate = concordant / strict_denom if strict_denom else None
    return {
        "metric": metric,
        "comparisons": comparisons,
        "concordant": concordant,
        "discordant": discordant,
        "ties": ties,
        "monotonicity_rate": round(monotonicity_rate, 4) if monotonicity_rate is not None else None,
        "strict_concordance_rate_ex_ties": round(strict_rate, 4) if strict_rate is not None else None,
        "pair_details": pair_details,
    }


def mean(values):
    return sum(values) / len(values) if values else None


def maybe_build_research_seed(rows, monotonicity):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["status"]].append(row)
    failed = grouped.get("failed", [])
    no_test = grouped.get("no_test", [])
    if not failed or not no_test:
        return None

    failed_equal_mean = mean([row["equal_score"] for row in failed])
    failed_necessity_mean = mean([row["necessity_score"] for row in failed])
    no_test_equal_mean = mean([row["equal_score"] for row in no_test])
    no_test_necessity_mean = mean([row["necessity_score"] for row in no_test])

    surprising = (
        failed_equal_mean is not None
        and no_test_equal_mean is not None
        and failed_necessity_mean is not None
        and no_test_necessity_mean is not None
        and failed_equal_mean > no_test_equal_mean
        and failed_necessity_mean > no_test_necessity_mean
    )
    if not surprising:
        return None

    return {
        "title": "Readiness exceeds outcome when execution blockers dominate implementation blockers",
        "summary": "Failed executed cases score materially above no-test cases on both readiness metrics, yet still do not verify, indicating that replay readiness is necessary but not sufficient once implementation exists.",
        "seed_type": "surprising_negative_result",
        "trigger": {
            "failed_equal_mean": round(failed_equal_mean, 4),
            "failed_necessity_mean": round(failed_necessity_mean, 4),
            "no_test_equal_mean": round(no_test_equal_mean, 4),
            "no_test_necessity_mean": round(no_test_necessity_mean, 4),
            "necessity_monotonicity_rate": monotonicity["necessity_score"]["monotonicity_rate"],
        },
        "follow_up_questions": [
            "Which additional executable-context features separate verified from merely runnable replays?",
            "Does archive-state availability act as a bottleneck even after local scaffolding is complete?",
        ],
        "tags": [
            "replay-readiness",
            "blockchain-security",
            "measurement",
            "necessary-not-sufficient",
        ],
        "confidence": "medium",
        "evidence_paths": [
            "per_case_replay_readiness_scores.csv",
            "threshold_summary_equal_score.csv",
            "threshold_summary_necessity_score.csv",
            "results.json",
        ],
    }


def main():
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = script_path.parents[2]
    input_dir = project_root / "exp" / "task_01"

    incident_path = input_dir / "cleaned_incident_table.csv"
    replay_path = input_dir / "cleaned_replay_results.csv"
    blocker_path = input_dir / "cleaned_blocker_matrix.csv"

    missing = [str(path) for path in [incident_path, replay_path, blocker_path] if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required input files: {missing}")

    safe_print(f"[info] project_root={project_root}")
    safe_print("[info] loading source tables")

    incident_rows, incident_fields = load_csv(incident_path)
    replay_rows, replay_fields = load_csv(replay_path)
    blocker_rows, blocker_fields = load_csv(blocker_path)

    safe_print(f"[info] incident rows={len(incident_rows)} columns={len(incident_fields)}")
    safe_print(f"[info] replay rows={len(replay_rows)} columns={len(replay_fields)}")
    safe_print(f"[info] blocker rows={len(blocker_rows)} columns={len(blocker_fields)}")

    blocker_by_key = {stable_key(row): row for row in blocker_rows}

    rubric = build_rubric()
    per_case_rows = []
    for replay_row in replay_rows:
        case_key = stable_key(replay_row)
        blocker_row = blocker_by_key.get(case_key)
        if blocker_row is None:
            raise KeyError(f"No blocker row found for stable case {case_key}")
        features = compute_features(replay_row, blocker_row)
        equal_score, necessity_score = score_case(features, rubric)
        output_row = {
            "stable_case_id": clean_text(replay_row.get("stable_case_id")),
            "incident_name": clean_text(replay_row.get("incident_name")) or clean_text(replay_row.get("incident")),
            "incident_slug": clean_text(replay_row.get("incident_slug")) or clean_text(replay_row.get("slug")),
            "chain_normalized": clean_text(replay_row.get("chain_normalized")) or clean_text(replay_row.get("chain")),
            "status": clean_text(replay_row.get("status")),
            "normalized_outcome": clean_text(replay_row.get("normalized_outcome")),
            "blocker_category": clean_text(replay_row.get("blocker_category")) or clean_text(blocker_row.get("blocker_category")),
            "blocker": clean_text(replay_row.get("blocker")) or clean_text(blocker_row.get("blocker")),
            "rpc_env": clean_text(replay_row.get("rpc_env")),
            "fork_block": clean_text(replay_row.get("fork_block")),
            "test_path": clean_text(replay_row.get("test_path")),
            "replay_test": clean_text(replay_row.get("replay_test")),
        }
        for feature_name, feature_value in features.items():
            output_row[feature_name] = feature_value
        output_row["equal_score"] = equal_score
        output_row["necessity_score"] = necessity_score
        output_row["equal_bucket"] = bucket_for_score(equal_score)
        output_row["necessity_bucket"] = bucket_for_score(necessity_score)
        per_case_rows.append(output_row)

    per_case_rows.sort(key=lambda row: (-row["necessity_score"], -row["equal_score"], row["stable_case_id"]))
    safe_print(f"[info] scored realized cases={len(per_case_rows)}")

    for spec in rubric:
        present = sum(row[spec["feature"]] for row in per_case_rows)
        spec["cases_feature_present"] = present
        spec["cases_feature_absent"] = len(per_case_rows) - present

    threshold_equal = summarize_thresholds(per_case_rows, "equal_score")
    threshold_necessity = summarize_thresholds(per_case_rows, "necessity_score")
    bucket_summary = summarize_buckets(per_case_rows, "equal_score", "equal_bucket")
    bucket_summary.extend(summarize_buckets(per_case_rows, "necessity_score", "necessity_bucket"))
    contingency = contingency_rows(per_case_rows, "equal_bucket", "equal_bucket")
    contingency.extend(contingency_rows(per_case_rows, "necessity_bucket", "necessity_bucket"))

    monotonicity = {
        "equal_score": monotonicity_summary(per_case_rows, "equal_score"),
        "necessity_score": monotonicity_summary(per_case_rows, "necessity_score"),
    }

    rubric_csv_rows = []
    for item in rubric:
        rubric_csv_rows.append(
            {
                "feature": item["feature"],
                "description": item["description"],
                "source_fields": ";".join(item["source_fields"]),
                "derivation": item["derivation"],
                "equal_weight": f"{item['equal_weight']:.1f}",
                "necessity_weight": f"{item['necessity_weight']:.1f}",
                "cases_feature_present": item["cases_feature_present"],
                "cases_feature_absent": item["cases_feature_absent"],
            }
        )

    per_case_csv_rows = []
    per_case_fields = [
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
    ] + [item["feature"] for item in rubric] + ["equal_score", "necessity_score", "equal_bucket", "necessity_bucket"]
    for row in per_case_rows:
        out = {}
        for field in per_case_fields:
            value = row[field]
            if isinstance(value, float):
                if field in {"equal_score", "necessity_score"}:
                    out[field] = f"{value:.4f}".rstrip("0").rstrip(".") if not math.isclose(value % 1, 0.0) else f"{value:.1f}"
                else:
                    out[field] = value
            else:
                out[field] = value
        per_case_csv_rows.append(out)

    write_csv(task_dir / "replay_readiness_rubric_spec.csv", list(rubric_csv_rows[0].keys()), rubric_csv_rows)
    write_csv(task_dir / "per_case_replay_readiness_scores.csv", per_case_fields, per_case_csv_rows)
    write_csv(task_dir / "threshold_summary_equal_score.csv", list(threshold_equal[0].keys()), threshold_equal)
    write_csv(task_dir / "threshold_summary_necessity_score.csv", list(threshold_necessity[0].keys()), threshold_necessity)
    write_csv(task_dir / "score_bucket_summary.csv", list(bucket_summary[0].keys()), bucket_summary)
    write_csv(task_dir / "exact_contingency_tables.csv", list(contingency[0].keys()), contingency)

    research_seed = maybe_build_research_seed(per_case_rows, monotonicity)
    if research_seed is not None:
        with (task_dir / "research_seed.json").open("w", encoding="utf-8") as handle:
            json.dump(research_seed, handle, indent=2, sort_keys=False)
            handle.write("\n")

    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "inputs": {
            "incident_table": str(incident_path),
            "replay_results": str(replay_path),
            "blocker_matrix": str(blocker_path),
        },
        "row_counts": {
            "incident_rows": len(incident_rows),
            "replay_rows": len(replay_rows),
            "blocker_rows": len(blocker_rows),
            "realized_rows": len(per_case_rows),
        },
        "rubric_spec": rubric,
        "ordinal_monotonicity": monotonicity,
        "outputs": {
            "rubric_spec_csv": "replay_readiness_rubric_spec.csv",
            "per_case_scores_csv": "per_case_replay_readiness_scores.csv",
            "threshold_summary_equal_score_csv": "threshold_summary_equal_score.csv",
            "threshold_summary_necessity_score_csv": "threshold_summary_necessity_score.csv",
            "score_bucket_summary_csv": "score_bucket_summary.csv",
            "exact_contingency_tables_csv": "exact_contingency_tables.csv",
            "results_json": "results.json",
        },
    }
    if research_seed is not None:
        results["research_seed"] = research_seed

    with (task_dir / "results.json").open("w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2, sort_keys=False)
        handle.write("\n")

    safe_print("[info] wrote outputs:")
    for name in [
        "replay_readiness_rubric_spec.csv",
        "per_case_replay_readiness_scores.csv",
        "threshold_summary_equal_score.csv",
        "threshold_summary_necessity_score.csv",
        "score_bucket_summary.csv",
        "exact_contingency_tables.csv",
        "results.json",
    ]:
        safe_print(f"[info] - {name}")
    if research_seed is not None:
        safe_print("[info] - research_seed.json")
    safe_print("[info] completed successfully")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"[error] {exc}", file=sys.stderr)
        raise