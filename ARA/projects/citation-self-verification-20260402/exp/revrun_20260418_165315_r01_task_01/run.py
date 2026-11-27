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
import itertools
import json
import math
import random
import re
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


BOOTSTRAP_SAMPLES = 4000
BOOTSTRAP_SEED = 7
PERMUTATION_SAMPLES = 20000
PERMUTATION_SEED = 17
MATCH_TOLERANCE = 5e-4
PRIMARY_METRICS = [
    "support_rate",
    "fabrication_rate",
    "coverage",
    "conditional_accuracy_given_emitted",
]
LABEL_ORDER = ["supported", "partial", "unsupported", "fabricated", "abstained"]
DISPLAY_NAMES = {
    "retrieval_only": "Retrieval-only",
    "intrinsic_verify": "Intrinsic self-verification",
    "metadata_verify": "Metadata-aware verification",
    "evidence_aware": "Passage-aware verification",
}


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value):
    if value is None:
        return ""
    return str(value).strip()


def slugify(value):
    text = normalize_text(value).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def safe_float(value, default=None):
    try:
        if value is None:
            return default
        if isinstance(value, str) and not value.strip():
            return default
        result = float(value)
        if math.isnan(result) or math.isinf(result):
            return default
        return result
    except Exception:
        return default


def safe_int(value, default=0):
    number = safe_float(value, None)
    if number is None:
        return default
    try:
        return int(round(number))
    except Exception:
        return default


def coerce_bool(value):
    if isinstance(value, bool):
        return value
    text = normalize_text(value).lower()
    if text in {"1", "true", "t", "yes", "y"}:
        return True
    if text in {"0", "false", "f", "no", "n", ""}:
        return False
    return False


def normalize_regime(value):
    key = slugify(value)
    aliases = {
        "retrieval_only": "retrieval_only",
        "retrieval_only_generation": "retrieval_only",
        "intrinsic": "intrinsic_verify",
        "intrinsic_verify": "intrinsic_verify",
        "intrinsic_self_verification": "intrinsic_verify",
        "metadata_verify": "metadata_verify",
        "metadata_aware": "metadata_verify",
        "metadata_aware_verification": "metadata_verify",
        "evidence_aware": "evidence_aware",
        "passage_aware": "evidence_aware",
        "passage_aware_verification": "evidence_aware",
    }
    return aliases.get(key, key)


def normalize_label(value):
    key = slugify(value)
    aliases = {
        "supported": "supported",
        "support": "supported",
        "fully_supported": "supported",
        "partial": "partial",
        "partial_support": "partial",
        "partially_supported": "partial",
        "unsupported": "unsupported",
        "not_supported": "unsupported",
        "fabricated": "fabricated",
        "hallucinated": "fabricated",
        "fake": "fabricated",
        "abstained": "abstained",
        "abstain": "abstained",
        "no_citation": "abstained",
        "missing_citation": "abstained",
    }
    return aliases.get(key, key)


def json_default(value):
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json(path, payload):
    path = Path(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, default=json_default)
        handle.write("\n")


def write_csv(path, rows, fieldnames):
    path = Path(path)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def read_json(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path):
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def quantile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def bootstrap_ci(values, alpha=0.05):
    if not values:
        return (None, None)
    return (quantile(values, alpha / 2.0), quantile(values, 1.0 - alpha / 2.0))


def mean(values):
    return sum(values) / len(values) if values else None


def binom_two_sided_pvalue(successes, total):
    if total <= 0:
        return 1.0
    from math import comb

    def pmf(k):
        return comb(total, k) * (0.5 ** total)

    observed = pmf(successes)
    pvalue = 0.0
    for k in range(total + 1):
        prob = pmf(k)
        if prob <= observed + 1e-15:
            pvalue += prob
    return min(1.0, pvalue)


def holm_adjust(pvalues):
    indexed = sorted(enumerate(pvalues), key=lambda item: item[1])
    adjusted = [1.0] * len(pvalues)
    running_max = 0.0
    total = len(pvalues)
    for rank, (original_index, pvalue) in enumerate(indexed):
        candidate = min(1.0, (total - rank) * pvalue)
        running_max = max(running_max, candidate)
        adjusted[original_index] = min(1.0, running_max)
    return adjusted


def discover_project_root():
    task_dir = Path(__file__).resolve().parent
    return task_dir.parent


def discover_inputs(project_root, task_dir):
    previous_task = project_root / "rev01_task_01"
    if not previous_task.exists():
        raise FileNotFoundError(f"Expected prior artifact directory not found: {previous_task}")

    inputs = {
        "project_root": project_root,
        "task_dir": task_dir,
        "previous_task_dir": previous_task,
        "slot_csv": previous_task / "canonical_per_example_evaluation.csv",
        "prompt_json": previous_task / "canonical_prompt_evaluation.json",
        "metric_definitions": previous_task / "canonical_metric_definitions.json",
        "artifact_candidates": [],
    }

    for path in sorted(previous_task.iterdir()):
        if not path.is_file():
            continue
        if path.name in {
            "canonical_per_example_evaluation.csv",
            "canonical_per_example_evaluation.jsonl",
            "canonical_per_example_slot_table.csv",
            "canonical_per_example_prompt_table.csv",
        }:
            continue
        if path.suffix.lower() in {".csv", ".json"}:
            inputs["artifact_candidates"].append(path)
    return inputs


def infer_family_columns(fieldnames):
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    grouped = {}
    for prefix in prefixes:
        grouped[prefix] = sorted([name for name in fieldnames if name.startswith(prefix)])
    return grouped


def load_slot_rows(slot_csv):
    safe_print(f"Loading slot-level data from {slot_csv}", flush=True)
    rows = read_csv_rows(slot_csv)
    if not rows:
        raise ValueError("Slot-level input CSV is empty.")
    fieldnames = list(rows[0].keys())
    family_columns = infer_family_columns(fieldnames)
    safe_print(
        "Discovered metric families: "
        + ", ".join(f"{key}{len(value)}" for key, value in family_columns.items()),
        flush=True,
    )

    normalized = []
    for raw in rows:
        regime = normalize_regime(raw.get("regime"))
        label = normalize_label(raw.get("label"))
        if not regime or not label:
            continue
        prompt_id = normalize_text(raw.get("prompt_id"))
        claim_id = normalize_text(raw.get("claim_id"))
        citation_slot = normalize_text(raw.get("citation_slot"))
        key = (prompt_id, claim_id, citation_slot, regime)
        emitted_flag = safe_int(raw.get("emitted_flag"), 1 if label != "abstained" else 0)
        support_credit = safe_float(raw.get("support_credit"), None)
        if support_credit is None:
            support_credit = 1.0 if label == "supported" else 0.5 if label == "partial" else 0.0
        strict_support_credit = safe_float(raw.get("strict_support_credit"), None)
        if strict_support_credit is None:
            strict_support_credit = 1.0 if label == "supported" else 0.0
        fabricated_flag = safe_int(raw.get("fabricated_flag"), 1 if label == "fabricated" else 0)
        abstained_flag = safe_int(raw.get("abstained_flag"), 1 if label == "abstained" else 0)
        if emitted_flag not in {0, 1}:
            emitted_flag = 1 if label != "abstained" else 0
        normalized.append(
            {
                "row_key": key,
                "prompt_id": prompt_id,
                "claim_id": claim_id,
                "citation_slot": citation_slot,
                "regime": regime,
                "display_regime": DISPLAY_NAMES.get(regime, regime.replace("_", " ").title()),
                "label": label,
                "domain": normalize_text(raw.get("domain")),
                "domain_display": normalize_text(raw.get("domain_display")) or normalize_text(raw.get("domain_label")),
                "topic_title": normalize_text(raw.get("topic_title")),
                "prompt_style": normalize_text(raw.get("prompt_style")),
                "reference_pool_id": normalize_text(raw.get("reference_pool_id")),
                "prompt_text": normalize_text(raw.get("prompt_text")) or normalize_text(raw.get("prompt")),
                "application_context": normalize_text(raw.get("application_context")),
                "reference_id": normalize_text(raw.get("reference_id")),
                "source_file": normalize_text(raw.get("source_file")) or normalize_text(raw.get("__artifact_path__")),
                "artifact_path": normalize_text(raw.get("__artifact_path__")),
                "support_credit": support_credit,
                "strict_support_credit": strict_support_credit,
                "supported_flag": safe_int(raw.get("supported_flag"), 1 if label == "supported" else 0),
                "partial_flag": safe_int(raw.get("partial_flag"), 1 if label == "partial" else 0),
                "unsupported_flag": safe_int(raw.get("unsupported_flag"), 1 if label == "unsupported" else 0),
                "fabricated_flag": fabricated_flag,
                "abstained_flag": abstained_flag,
                "emitted_flag": emitted_flag,
                "used_metadata": coerce_bool(raw.get("used_metadata")),
                "used_passages": coerce_bool(raw.get("used_passages")),
                "baseline_available": coerce_bool(raw.get("baseline_available")),
                "revision_reference_changed": coerce_bool(raw.get("revision_reference_changed")),
                "revision_label_changed": coerce_bool(raw.get("revision_label_changed")),
                "revised_vs_retrieval": coerce_bool(raw.get("revised_vs_retrieval")),
            }
        )

    best_rows = {}
    for row in normalized:
        current = best_rows.get(row["row_key"])
        score = sum(1 for value in row.values() if normalize_text(value) != "")
        if current is None or score > current["_score"]:
            row["_score"] = score
            best_rows[row["row_key"]] = row
    cleaned = []
    for row in best_rows.values():
        row.pop("_score", None)
        cleaned.append(row)
    cleaned.sort(key=lambda r: (r["regime"], r["prompt_id"], r["claim_id"], r["citation_slot"]))
    return cleaned, fieldnames, family_columns


def build_prompt_records(slot_rows):
    grouped = defaultdict(list)
    for row in slot_rows:
        grouped[(row["regime"], row["prompt_id"])].append(row)

    prompt_records = []
    for (regime, prompt_id), rows in sorted(grouped.items()):
        total_slots = len(rows)
        supported_count = sum(row["supported_flag"] for row in rows)
        partial_count = sum(row["partial_flag"] for row in rows)
        unsupported_count = sum(row["unsupported_flag"] for row in rows)
        fabricated_count = sum(row["fabricated_flag"] for row in rows)
        abstained_count = sum(row["abstained_flag"] for row in rows)
        emitted_count = sum(row["emitted_flag"] for row in rows)
        support_credit_sum = sum(row["support_credit"] for row in rows)
        strict_support_sum = sum(row["strict_support_credit"] for row in rows)
        prompt_records.append(
            {
                "regime": regime,
                "display_regime": DISPLAY_NAMES.get(regime, regime.replace("_", " ").title()),
                "prompt_id": prompt_id,
                "domain": rows[0]["domain"],
                "domain_display": rows[0]["domain_display"],
                "topic_title": rows[0]["topic_title"],
                "prompt_style": rows[0]["prompt_style"],
                "reference_pool_id": rows[0]["reference_pool_id"],
                "prompt_text": rows[0]["prompt_text"],
                "application_context": rows[0]["application_context"],
                "total_slots": total_slots,
                "emitted_count": emitted_count,
                "supported_count": supported_count,
                "partial_count": partial_count,
                "unsupported_count": unsupported_count,
                "fabricated_count": fabricated_count,
                "abstained_count": abstained_count,
                "support_rate": support_credit_sum / total_slots if total_slots else None,
                "strict_support_rate": strict_support_sum / total_slots if total_slots else None,
                "fabrication_rate": fabricated_count / total_slots if total_slots else None,
                "coverage": emitted_count / total_slots if total_slots else None,
                "conditional_accuracy_given_emitted": support_credit_sum / emitted_count if emitted_count else None,
                "revision_rate": (sum(1 for row in rows if row["revised_vs_retrieval"]) / total_slots) if total_slots else None,
                "revision_reference_rate": (sum(1 for row in rows if row["revision_reference_changed"]) / total_slots) if total_slots else None,
                "revision_label_rate": (sum(1 for row in rows if row["revision_label_changed"]) / total_slots) if total_slots else None,
                "sample_unit": "prompt",
            }
        )
    return prompt_records


def paired_bootstrap_metric(prompt_values, metric_name, n_boot=BOOTSTRAP_SAMPLES, seed=BOOTSTRAP_SEED):
    unit_ids = sorted(prompt_values.keys())
    rng = random.Random(seed)
    values = []
    for _ in range(n_boot):
        sampled = [rng.choice(unit_ids) for _ in range(len(unit_ids))]
        metric_vals = []
        for unit_id in sampled:
            value = prompt_values[unit_id].get(metric_name)
            if value is not None:
                metric_vals.append(value)
        values.append(mean(metric_vals))
    return values


def compute_regime_summary(slot_rows, prompt_records, metric_definitions):
    prompts_by_regime = defaultdict(list)
    for prompt in prompt_records:
        prompts_by_regime[prompt["regime"]].append(prompt)

    slots_by_regime = defaultdict(list)
    for row in slot_rows:
        slots_by_regime[row["regime"]].append(row)

    summaries = []
    bootstrap_rows = []
    for regime in sorted(prompts_by_regime):
        prompts = prompts_by_regime[regime]
        slots = slots_by_regime[regime]
        prompt_lookup = {prompt["prompt_id"]: prompt for prompt in prompts}
        summary = {
            "regime": regime,
            "display_regime": DISPLAY_NAMES.get(regime, regime.replace("_", " ").title()),
            "sample_unit": "prompt",
            "num_prompts": len(prompts),
            "slot_count": len(slots),
            "emitted_count": sum(row["emitted_flag"] for row in slots),
            "supported_count": sum(row["supported_flag"] for row in slots),
            "partial_count": sum(row["partial_flag"] for row in slots),
            "unsupported_count": sum(row["unsupported_flag"] for row in slots),
            "fabricated_count": sum(row["fabricated_flag"] for row in slots),
            "abstained_count": sum(row["abstained_flag"] for row in slots),
        }
        for metric_name in PRIMARY_METRICS + ["strict_support_rate", "revision_rate"]:
            observed = [prompt.get(metric_name) for prompt in prompts if prompt.get(metric_name) is not None]
            summary[f"{metric_name}_mean"] = mean(observed)
            boot_values = paired_bootstrap_metric(prompt_lookup, metric_name)
            ci_low, ci_high = bootstrap_ci(boot_values)
            summary[f"{metric_name}_ci_low"] = ci_low
            summary[f"{metric_name}_ci_high"] = ci_high
            bootstrap_rows.append(
                {
                    "regime": regime,
                    "display_regime": summary["display_regime"],
                    "metric": metric_name,
                    "sample_unit": "prompt",
                    "num_units": len(prompts),
                    "point_estimate": summary[f"{metric_name}_mean"],
                    "ci_method": f"paired bootstrap percentile ({BOOTSTRAP_SAMPLES} resamples)",
                    "ci_low": ci_low,
                    "ci_high": ci_high,
                }
            )
        summaries.append(summary)

    metric_definitions["resampling_unit"] = "prompt"
    metric_definitions["metrics"] = metric_definitions.get("metrics", {})
    metric_definitions["metrics"].update(
        {
            "support_rate": "Average prompt-level support credit per citation slot; supported=1, partial=0.5, else 0.",
            "fabrication_rate": "Average prompt-level fabricated citation rate per slot.",
            "coverage": "Average prompt-level emitted citation rate per slot.",
            "conditional_accuracy_given_emitted": "Prompt-level support credit divided by emitted citations.",
        }
    )
    return summaries, bootstrap_rows


def sign_flip_test(differences, rng, draws):
    if not differences:
        return 1.0
    observed = abs(sum(differences) / len(differences))
    if all(abs(value) < 1e-15 for value in differences):
        return 1.0
    if len(differences) <= 16:
        extreme = 0
        total = 0
        for signs in itertools.product((-1.0, 1.0), repeat=len(differences)):
            total += 1
            stat = abs(sum(value * sign for value, sign in zip(differences, signs)) / len(differences))
            if stat >= observed - 1e-15:
                extreme += 1
        return extreme / total
    extreme = 0
    for _ in range(draws):
        stat = 0.0
        for value in differences:
            stat += value if rng.random() < 0.5 else -value
        stat = abs(stat / len(differences))
        if stat >= observed - 1e-15:
            extreme += 1
    return (extreme + 1.0) / (draws + 1.0)


def paired_significance(prompt_records):
    by_regime = defaultdict(dict)
    prompt_ids_by_regime = defaultdict(set)
    for record in prompt_records:
        by_regime[record["regime"]][record["prompt_id"]] = record
        prompt_ids_by_regime[record["regime"]].add(record["prompt_id"])

    regime_pairs = list(itertools.combinations(sorted(by_regime), 2))
    rows = []
    raw_pvalues = []
    for metric_name in PRIMARY_METRICS:
        for left_regime, right_regime in regime_pairs:
            common_prompt_ids = sorted(prompt_ids_by_regime[left_regime] & prompt_ids_by_regime[right_regime])
            left_values = []
            right_values = []
            for prompt_id in common_prompt_ids:
                left_value = by_regime[left_regime][prompt_id].get(metric_name)
                right_value = by_regime[right_regime][prompt_id].get(metric_name)
                if left_value is None or right_value is None:
                    continue
                left_values.append(left_value)
                right_values.append(right_value)
            diffs = [left - right for left, right in zip(left_values, right_values)]
            n_nonzero = sum(1 for diff in diffs if abs(diff) > 1e-15)
            rng = random.Random(PERMUTATION_SEED + len(rows) * 997)
            pvalue = sign_flip_test(diffs, rng, PERMUTATION_SAMPLES)
            sign_successes = sum(1 for diff in diffs if diff > 1e-15)
            sign_total = sum(1 for diff in diffs if abs(diff) > 1e-15)
            sign_pvalue = binom_two_sided_pvalue(sign_successes, sign_total) if sign_total else 1.0
            effect = mean(diffs) if diffs else None
            left_mean = mean(left_values)
            right_mean = mean(right_values)
            rows.append(
                {
                    "metric": metric_name,
                    "regime_a": left_regime,
                    "display_regime_a": DISPLAY_NAMES.get(left_regime, left_regime),
                    "regime_b": right_regime,
                    "display_regime_b": DISPLAY_NAMES.get(right_regime, right_regime),
                    "sample_unit": "prompt",
                    "n_paired_units": len(diffs),
                    "n_nonzero_differences": n_nonzero,
                    "test_name": "paired sign-flip randomization test",
                    "raw_p_value": pvalue,
                    "supporting_test": "exact paired sign test",
                    "supporting_test_p_value": sign_pvalue,
                    "effect_size": effect,
                    "effect_size_name": "mean paired difference (A - B)",
                    "regime_a_mean": left_mean,
                    "regime_b_mean": right_mean,
                    "favors": left_regime if effect is not None and effect > 0 else right_regime if effect is not None and effect < 0 else "tie",
                }
            )
            raw_pvalues.append(pvalue)
    adjusted = holm_adjust(raw_pvalues)
    for row, adjusted_p in zip(rows, adjusted):
        row["holm_adjusted_p_value"] = adjusted_p
        row["significant_at_0_05"] = adjusted_p < 0.05
    return rows


def extract_reported_metric_rows(path):
    metric_candidates = set(
        PRIMARY_METRICS
        + ["strict_support_rate", "revision_rate"]
        + [f"{metric}_mean" for metric in PRIMARY_METRICS]
        + ["strict_support_rate_mean", "revision_rate_mean"]
    )
    rows = []
    suffix = path.suffix.lower()
    if suffix == ".csv":
        for record in read_csv_rows(path):
            regime = normalize_regime(record.get("regime") or record.get("method") or record.get("condition"))
            if not regime:
                continue
            for key, value in record.items():
                if key in metric_candidates:
                    score = safe_float(value, None)
                    if score is not None:
                        rows.append({"regime": regime, "metric": key, "value": score})
    elif suffix == ".json":
        payload = read_json(path)
        if isinstance(payload, list):
            items = payload
        elif isinstance(payload, dict):
            items = []
            if "primary_method_metrics" in payload and isinstance(payload["primary_method_metrics"], list):
                items.extend(payload["primary_method_metrics"])
            else:
                for key, value in payload.items():
                    if isinstance(value, dict):
                        temp = dict(value)
                        temp.setdefault("regime", key)
                        items.append(temp)
        else:
            items = []
        for item in items:
            if not isinstance(item, dict):
                continue
            regime = normalize_regime(item.get("regime") or item.get("method") or item.get("condition"))
            if not regime:
                continue
            for key, value in item.items():
                if key in metric_candidates:
                    score = safe_float(value, None)
                    if score is not None:
                        rows.append({"regime": regime, "metric": key, "value": score})
    return rows


def build_mismatch_report(summaries, artifact_paths):
    canonical = {}
    for row in summaries:
        regime = row["regime"]
        for metric in PRIMARY_METRICS + ["strict_support_rate", "revision_rate"]:
            value = row.get(f"{metric}_mean")
            if value is not None:
                canonical[(regime, metric)] = value

    mismatches = []
    for path in artifact_paths:
        extracted = extract_reported_metric_rows(path)
        for item in extracted:
            metric_key = item["metric"]
            if metric_key.endswith("_mean"):
                canonical_metric = metric_key[:-5]
            else:
                canonical_metric = metric_key
            canonical_value = canonical.get((item["regime"], canonical_metric))
            if canonical_value is None:
                continue
            diff = abs(item["value"] - canonical_value)
            mismatches.append(
                {
                    "source_path": str(path),
                    "source_name": path.name,
                    "regime": item["regime"],
                    "metric": canonical_metric,
                    "reported_value": item["value"],
                    "recomputed_value": canonical_value,
                    "absolute_difference": diff,
                    "matched_within_tolerance": diff <= MATCH_TOLERANCE,
                }
            )
    mismatches.sort(key=lambda row: (row["matched_within_tolerance"], -row["absolute_difference"], row["source_name"], row["regime"], row["metric"]))
    return mismatches


def save_per_example_files(slot_rows, task_dir):
    by_regime = defaultdict(list)
    for row in slot_rows:
        out_row = dict(row)
        out_row.pop("row_key", None)
        by_regime[row["regime"]].append(out_row)
    saved = {}
    for regime, rows in sorted(by_regime.items()):
        csv_path = task_dir / f"per_example_metrics_{regime}.csv"
        json_path = task_dir / f"per_example_metrics_{regime}.json"
        fieldnames = sorted({key for row in rows for key in row.keys()})
        write_csv(csv_path, rows, fieldnames)
        write_json(json_path, rows)
        saved[regime] = {"csv": csv_path.name, "json": json_path.name, "rows": len(rows)}
    return saved


def save_outputs(task_dir, slot_rows, prompt_records, summaries, bootstrap_rows, significance_rows, mismatch_rows, fieldnames, family_columns, per_example_outputs, inputs, metric_definitions):
    prompt_fieldnames = sorted({key for row in prompt_records for key in row.keys()})
    summary_fieldnames = sorted({key for row in summaries for key in row.keys()})
    bootstrap_fieldnames = sorted({key for row in bootstrap_rows for key in row.keys()})
    significance_fieldnames = sorted({key for row in significance_rows for key in row.keys()})
    mismatch_fieldnames = sorted({key for row in mismatch_rows for key in row.keys()}) if mismatch_rows else [
        "source_path",
        "source_name",
        "regime",
        "metric",
        "reported_value",
        "recomputed_value",
        "absolute_difference",
        "matched_within_tolerance",
    ]

    write_csv(task_dir / "prompt_metrics.csv", prompt_records, prompt_fieldnames)
    write_json(task_dir / "prompt_metrics.json", prompt_records)
    write_csv(task_dir / "reconciled_main_results.csv", summaries, summary_fieldnames)
    write_json(task_dir / "reconciled_main_results.json", summaries)
    write_csv(task_dir / "bootstrap_ci_summary.csv", bootstrap_rows, bootstrap_fieldnames)
    write_json(task_dir / "bootstrap_ci_summary.json", bootstrap_rows)
    write_csv(task_dir / "paired_significance.csv", significance_rows, significance_fieldnames)
    write_json(task_dir / "paired_significance.json", significance_rows)
    write_csv(task_dir / "mismatch_report.csv", mismatch_rows, mismatch_fieldnames)
    write_json(task_dir / "mismatch_report.json", mismatch_rows)

    results = {
        "status": "ok",
        "created_at_utc": utc_now(),
        "task_directory": str(task_dir),
        "project_root": str(inputs["project_root"]),
        "inputs": {
            "slot_csv": str(inputs["slot_csv"]),
            "prompt_json": str(inputs["prompt_json"]) if inputs["prompt_json"].exists() else None,
            "metric_definitions": str(inputs["metric_definitions"]) if inputs["metric_definitions"].exists() else None,
            "artifact_candidates": [str(path) for path in inputs["artifact_candidates"]],
        },
        "schema": {
            "slot_columns": fieldnames,
            "metric_families": family_columns,
        },
        "sample_unit_accounting": {
            "primary_sample_unit": "prompt",
            "paired_unit": "prompt_id",
            "num_regimes": len(summaries),
            "num_prompts_per_regime": {row["regime"]: row["num_prompts"] for row in summaries},
            "slot_count_per_regime": {row["regime"]: row["slot_count"] for row in summaries},
            "emitted_count_per_regime": {row["regime"]: row["emitted_count"] for row in summaries},
            "abstained_count_per_regime": {row["regime"]: row["abstained_count"] for row in summaries},
        },
        "reconciled_main_results": summaries,
        "bootstrap_ci_summary": bootstrap_rows,
        "paired_significance": significance_rows,
        "mismatch_summary": {
            "rows_compared": len(mismatch_rows),
            "matched_within_tolerance": sum(1 for row in mismatch_rows if row["matched_within_tolerance"]),
            "mismatched": sum(1 for row in mismatch_rows if not row["matched_within_tolerance"]),
        },
        "per_example_outputs": per_example_outputs,
        "metric_definitions": metric_definitions,
        "outputs": {
            "results_json": "results.json",
            "reconciled_main_results_csv": "reconciled_main_results.csv",
            "reconciled_main_results_json": "reconciled_main_results.json",
            "bootstrap_ci_summary_csv": "bootstrap_ci_summary.csv",
            "bootstrap_ci_summary_json": "bootstrap_ci_summary.json",
            "paired_significance_csv": "paired_significance.csv",
            "paired_significance_json": "paired_significance.json",
            "prompt_metrics_csv": "prompt_metrics.csv",
            "prompt_metrics_json": "prompt_metrics.json",
            "mismatch_report_csv": "mismatch_report.csv",
            "mismatch_report_json": "mismatch_report.json",
        },
    }
    write_json(task_dir / "results.json", results)


def main():
    task_dir = Path(__file__).resolve().parent
    project_root = discover_project_root()
    safe_print(f"Task directory: {task_dir}", flush=True)
    safe_print(f"Project root: {project_root}", flush=True)

    inputs = discover_inputs(project_root, task_dir)
    if not inputs["slot_csv"].exists():
        raise FileNotFoundError(f"Missing required slot CSV: {inputs['slot_csv']}")

    metric_definitions = {}
    if inputs["metric_definitions"].exists():
        safe_print(f"Loading metric definitions from {inputs['metric_definitions']}", flush=True)
        loaded_defs = read_json(inputs["metric_definitions"])
        if isinstance(loaded_defs, dict):
            metric_definitions = loaded_defs

    slot_rows, fieldnames, family_columns = load_slot_rows(inputs["slot_csv"])
    safe_print(f"Loaded {len(slot_rows)} canonical slot rows", flush=True)

    prompt_records = build_prompt_records(slot_rows)
    safe_print(f"Built {len(prompt_records)} prompt-level records", flush=True)

    summaries, bootstrap_rows = compute_regime_summary(slot_rows, prompt_records, metric_definitions)
    safe_print(f"Computed summaries for {len(summaries)} regimes", flush=True)

    significance_rows = paired_significance(prompt_records)
    safe_print(f"Computed {len(significance_rows)} paired tests", flush=True)

    mismatch_rows = build_mismatch_report(summaries, inputs["artifact_candidates"])
    safe_print(f"Compared against {len(inputs['artifact_candidates'])} prior artifact tables", flush=True)

    per_example_outputs = save_per_example_files(slot_rows, task_dir)
    safe_print(f"Wrote per-example files for {len(per_example_outputs)} regimes", flush=True)

    save_outputs(
        task_dir=task_dir,
        slot_rows=slot_rows,
        prompt_records=prompt_records,
        summaries=summaries,
        bootstrap_rows=bootstrap_rows,
        significance_rows=significance_rows,
        mismatch_rows=mismatch_rows,
        fieldnames=fieldnames,
        family_columns=family_columns,
        per_example_outputs=per_example_outputs,
        inputs=inputs,
        metric_definitions=metric_definitions,
    )
    safe_print("Finished. Key results written to results.json", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "created_at_utc": utc_now(),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}", flush=True)
        raise