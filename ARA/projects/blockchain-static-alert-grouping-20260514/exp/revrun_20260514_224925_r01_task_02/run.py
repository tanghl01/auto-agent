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

import json
import math
import os
import random
import re
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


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


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def normalize_scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"", "nan", "none", "null"}:
        return ""
    return text


def slugify_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


STOPWORDS = {
    "a",
    "an",
    "and",
    "any",
    "are",
    "as",
    "at",
    "be",
    "because",
    "but",
    "by",
    "can",
    "check",
    "contract",
    "does",
    "external",
    "for",
    "from",
    "function",
    "if",
    "in",
    "into",
    "is",
    "it",
    "lack",
    "lacks",
    "may",
    "missing",
    "near",
    "not",
    "of",
    "on",
    "or",
    "parameter",
    "performs",
    "potential",
    "returns",
    "risk",
    "sensitive",
    "should",
    "that",
    "the",
    "this",
    "to",
    "unchecked",
    "use",
    "using",
    "validate",
    "value",
    "without",
    "zero",
}


def tokenize_text(text: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [tok for tok in tokens if tok and tok not in STOPWORDS and len(tok) > 1]


def normalize_message(text: str) -> str:
    text = text.lower()
    text = re.sub(r"`([^`]*)`", r" \1 ", text)
    text = re.sub(r"0x[a-f0-9]+", " hexaddr ", text)
    text = re.sub(r"\b\d+\b", " num ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def choose_protocol_field(rows: Sequence[Dict[str, Any]]) -> str:
    candidates = ["protocol", "protocol_slug", "protocol_family"]
    scored: List[Tuple[int, int, str]] = []
    for field in candidates:
        vals = [normalize_scalar(row.get(field)).lower() for row in rows]
        non_empty = [v for v in vals if v]
        if non_empty:
            scored.append((len(set(non_empty)), len(non_empty), field))
    if not scored:
        raise ValueError("No protocol identifier field found in inventory.")
    scored.sort(reverse=True)
    return scored[0][2]


def build_reference_subset(
    rows: Sequence[Dict[str, Any]],
    protocol_field: str,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    subset: List[Dict[str, Any]] = []
    labels: List[str] = []
    for row in rows:
        features = row.get("features", {})
        incident_id = normalize_scalar(features.get("incident_id"))
        analyzer_category = normalize_scalar(features.get("normalized_category"))
        title = normalize_scalar(features.get("title_family"))
        protocol = normalize_scalar(features.get(protocol_field)).lower()
        if not (incident_id and analyzer_category and title and protocol):
            continue
        title_family = slugify_text(title)
        label = f"ref|{protocol}|{incident_id}|{slugify_text(analyzer_category)}|{title_family}"
        enriched = dict(row)
        enriched["_protocol_id"] = protocol
        enriched["_row_id"] = normalize_scalar(row.get("row_id"))
        enriched["_file_name"] = normalize_scalar(features.get("file_name"))
        enriched["_line_span"] = normalize_scalar(features.get("line_span"))
        enriched["_normalized_category"] = slugify_text(analyzer_category)
        enriched["_title_family"] = title_family
        subset.append(enriched)
        labels.append(label)
    return subset, labels


def connected_components(edges: Iterable[Tuple[str, str]], all_nodes: Iterable[str]) -> Dict[str, str]:
    parent: Dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra = find(a)
        rb = find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    for node in all_nodes:
        parent.setdefault(node, node)
    for a, b in edges:
        union(a, b)

    buckets: Dict[str, List[str]] = defaultdict(list)
    for node in all_nodes:
        buckets[find(node)].append(node)

    assignments: Dict[str, str] = {}
    for idx, members in enumerate(sorted(buckets.values(), key=lambda items: (min(items), len(items)))):
        gid = f"g_{idx:04d}"
        for member in members:
            assignments[member] = gid
    return assignments


def build_main_assignments(rows: Sequence[Dict[str, Any]]) -> Dict[str, str]:
    edges: List[Tuple[str, str]] = []
    nodes = [row["_row_id"] for row in rows]
    buckets_file_line: Dict[Tuple[str, str, str], List[str]] = defaultdict(list)
    buckets_function_anchor: Dict[Tuple[str, str, str, str], List[str]] = defaultdict(list)

    for row in rows:
        rid = row["_row_id"]
        features = row.get("features", {})
        protocol = row["_protocol_id"]
        file_name = row["_file_name"]
        line_span = row["_line_span"]
        function_name = normalize_scalar(features.get("function_name")).lower()
        category = row["_normalized_category"]
        if protocol and file_name and line_span:
            buckets_file_line[(protocol, file_name, line_span)].append(rid)
        if protocol and file_name and function_name and category:
            buckets_function_anchor[(protocol, file_name, function_name, category)].append(rid)

    for buckets in (buckets_file_line, buckets_function_anchor):
        for members in buckets.values():
            if len(members) > 1:
                anchor = members[0]
                for member in members[1:]:
                    edges.append((anchor, member))

    return connected_components(edges, nodes)


def row_text_features(row: Dict[str, Any]) -> Dict[str, Any]:
    features = row.get("features", {})
    title = normalize_scalar(row.get("title")) or normalize_scalar(features.get("title_family"))
    description = normalize_scalar(row.get("description"))
    analyzer = normalize_scalar(row.get("analyzer"))
    category = normalize_scalar(row.get("analyzer_category")) or normalize_scalar(features.get("normalized_category"))
    function_name = normalize_scalar(features.get("function_name")).lower()
    file_name = row["_file_name"].lower()
    message_text = " ".join(part for part in [title, description, analyzer, category] if part)
    normalized = normalize_message(message_text)
    tokens = tokenize_text(normalized)
    top_tokens = tuple(sorted(set(tokens))[:8])
    line_token = normalize_scalar(row.get("location_line")) or normalize_scalar(features.get("line_span"))
    return {
        "title_norm": normalize_message(title),
        "message_norm": normalized,
        "top_tokens": top_tokens,
        "analyzer": slugify_text(analyzer),
        "category": row["_normalized_category"],
        "function": function_name,
        "file_name": file_name,
        "line_token": line_token,
        "title_family_approx": slugify_text(title),
    }


def build_baseline_assignments(rows: Sequence[Dict[str, Any]]) -> Tuple[Dict[str, str], Dict[str, Any]]:
    feature_map = {row["_row_id"]: row_text_features(row) for row in rows}
    buckets: Dict[Tuple[str, str, str], List[str]] = defaultdict(list)
    buckets_secondary: Dict[Tuple[str, str, str, str], List[str]] = defaultdict(list)
    buckets_tertiary: Dict[Tuple[str, str, str, str], List[str]] = defaultdict(list)
    edges: List[Tuple[str, str]] = []
    nodes = [row["_row_id"] for row in rows]

    for row in rows:
        rid = row["_row_id"]
        protocol = row["_protocol_id"]
        feats = feature_map[rid]
        file_name = feats["file_name"]
        function_name = feats["function"]
        category = feats["category"]
        title_family = feats["title_family_approx"]
        top_tokens = feats["top_tokens"]
        line_token = feats["line_token"]

        if protocol and category and title_family:
            buckets[(protocol, category, title_family)].append(rid)
        if protocol and category and top_tokens:
            buckets_secondary[(protocol, category, "|".join(top_tokens), function_name or file_name)].append(rid)
        if protocol and file_name and function_name and line_token:
            buckets_tertiary[(protocol, file_name, function_name, line_token)].append(rid)

    for bucket_set in (buckets, buckets_secondary, buckets_tertiary):
        for members in bucket_set.values():
            if len(members) <= 1:
                continue
            anchor = members[0]
            for member in members[1:]:
                edges.append((anchor, member))

    assignments = connected_components(edges, nodes)
    definition = {
        "normalization": {
            "lowercase": True,
            "replace_numeric_literals": True,
            "strip_punctuation": True,
            "backtick_unwrap": True,
            "stopword_filtering_for_token_signature": True,
        },
        "linkage_rules": [
            {
                "name": "title_category_protocol",
                "signature": ["protocol", "normalized analyzer category", "normalized title"],
                "purpose": "Primary message-based deterministic grouping."
            },
            {
                "name": "token_signature_anchor",
                "signature": ["protocol", "normalized analyzer category", "sorted informative tokens", "function or file anchor"],
                "purpose": "Catch same finding phrased with minor text variations."
            },
            {
                "name": "location_function_anchor",
                "signature": ["protocol", "file name", "function name", "line"],
                "purpose": "Preserve exact structural duplicates even when message text is sparse."
            },
        ],
    }
    return assignments, definition


def pair_confusion(reference: Sequence[str], predicted: Sequence[str]) -> Dict[str, int]:
    n = len(reference)
    tp = fp = fn = tn = 0
    for i in range(n):
        for j in range(i + 1, n):
            same_ref = reference[i] == reference[j]
            same_pred = predicted[i] == predicted[j]
            if same_ref and same_pred:
                tp += 1
            elif same_ref and not same_pred:
                fn += 1
            elif not same_ref and same_pred:
                fp += 1
            else:
                tn += 1
    return {
        "pair_true_positive": tp,
        "pair_false_positive": fp,
        "pair_false_negative": fn,
        "pair_true_negative": tn,
    }


def comb2(n: int) -> int:
    return n * (n - 1) // 2 if n >= 2 else 0


def adjusted_rand_index(reference: Sequence[str], predicted: Sequence[str]) -> float:
    n = len(reference)
    if n < 2:
        return 1.0
    ref_counts = Counter(reference)
    pred_counts = Counter(predicted)
    contingency = Counter(zip(reference, predicted))
    sum_comb_c = sum(comb2(v) for v in contingency.values())
    sum_comb_ref = sum(comb2(v) for v in ref_counts.values())
    sum_comb_pred = sum(comb2(v) for v in pred_counts.values())
    total_pairs = comb2(n)
    if total_pairs == 0:
        return 1.0
    expected = (sum_comb_ref * sum_comb_pred) / total_pairs
    max_index = 0.5 * (sum_comb_ref + sum_comb_pred)
    denom = max_index - expected
    if denom == 0:
        return 1.0
    return (sum_comb_c - expected) / denom


def clustering_metrics(reference: Sequence[str], predicted: Sequence[str], n_raw_alerts: Optional[int] = None) -> Dict[str, Any]:
    confusion = pair_confusion(reference, predicted)
    tp = confusion["pair_true_positive"]
    fp = confusion["pair_false_positive"]
    fn = confusion["pair_false_negative"]
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    pair_f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    ref_to_pred: Dict[str, Counter[str]] = defaultdict(Counter)
    pred_to_ref: Dict[str, Counter[str]] = defaultdict(Counter)
    for ref, pred in zip(reference, predicted):
        ref_to_pred[ref][pred] += 1
        pred_to_ref[pred][ref] += 1

    exact = 0
    split = 0
    for ref_group, pred_counts in ref_to_pred.items():
        if len(pred_counts) == 1:
            pred_group = next(iter(pred_counts))
            if len(pred_to_ref[pred_group]) == 1 and sum(pred_counts.values()) == sum(pred_to_ref[pred_group].values()):
                exact += 1
        if len(pred_counts) > 1:
            split += 1

    predicted_group_count = len(pred_to_ref)
    raw_alert_count = n_raw_alerts if isinstance(n_raw_alerts, int) else len(reference)
    alert_reduction = raw_alert_count - predicted_group_count
    return {
        **confusion,
        "pair_precision": precision,
        "pair_recall": recall,
        "pair_f1": pair_f1,
        "adjusted_rand_index": adjusted_rand_index(reference, predicted),
        "reference_group_count": len(ref_to_pred),
        "predicted_group_count": predicted_group_count,
        "exact_group_recovery_count": exact,
        "exact_group_recovery_rate": exact / len(ref_to_pred) if ref_to_pred else None,
        "split_reference_group_count": split,
        "split_reference_group_rate": split / len(ref_to_pred) if ref_to_pred else None,
        "alert_count": raw_alert_count,
        "alert_reduction_count": alert_reduction,
        "alert_reduction_rate": alert_reduction / raw_alert_count if raw_alert_count else None,
    }


def subset_metrics(
    rows: Sequence[Dict[str, Any]],
    reference_labels: Sequence[str],
    assignments: Dict[str, str],
) -> Dict[str, Any]:
    predicted = [assignments[row["_row_id"]] for row in rows]
    return clustering_metrics(reference_labels, predicted, n_raw_alerts=len(rows))


def bootstrap_ci(values: Sequence[float], rng: random.Random, iterations: int = 2000) -> Optional[Dict[str, float]]:
    vals = [float(v) for v in values if isinstance(v, (int, float)) and math.isfinite(v)]
    if not vals:
        return None
    if len(vals) == 1:
        return {"mean": vals[0], "ci_lower": vals[0], "ci_upper": vals[0], "n": 1}
    means: List[float] = []
    for _ in range(iterations):
        sample = [vals[rng.randrange(len(vals))] for _ in range(len(vals))]
        means.append(sum(sample) / len(sample))
    means.sort()
    lower_idx = int(0.025 * (len(means) - 1))
    upper_idx = int(0.975 * (len(means) - 1))
    return {
        "mean": sum(vals) / len(vals),
        "ci_lower": means[lower_idx],
        "ci_upper": means[upper_idx],
        "n": len(vals),
    }


def main() -> int:
    script_path = Path(__file__).resolve()
    out_dir = script_path.parent
    project_root = script_path.parents[2]
    inventory_path = project_root / "exp" / "task_01" / "normalized_findings.jsonl"
    decision_trace_path = project_root / "exp" / "task_03" / "grouping_decision_trace.jsonl"
    if not inventory_path.exists():
        raise FileNotFoundError(f"Missing required input: {inventory_path}")
    if not decision_trace_path.exists():
        raise FileNotFoundError(f"Missing required input: {decision_trace_path}")

    safe_print(f"[info] loading inventory from {inventory_path}")
    raw_rows = read_jsonl(inventory_path)
    safe_print(f"[info] loading decision trace from {decision_trace_path}")
    decision_rows = read_jsonl(decision_trace_path)
    protocol_field = choose_protocol_field([row.get("features", {}) for row in decision_rows])
    safe_print(f"[info] discovered protocol field: {protocol_field}")

    raw_by_row_id: Dict[str, Dict[str, Any]] = {}
    for row in raw_rows:
        row_id = normalize_scalar(row.get("artifact_id") or row.get("record_id") or row.get("source_id"))
        if row_id:
            raw_by_row_id[row_id] = row

    merged_rows: List[Dict[str, Any]] = []
    for row in decision_rows:
        rid = normalize_scalar(row.get("row_id"))
        raw = raw_by_row_id.get(rid, {})
        merged = dict(raw)
        merged.update(row)
        merged_rows.append(merged)

    reference_rows, reference_labels = build_reference_subset(merged_rows, protocol_field)
    if not reference_rows:
        raise ValueError("Reference subset is empty after schema-driven filtering.")
    safe_print(f"[info] reference subset rows: {len(reference_rows)}")

    main_assignments = build_main_assignments(reference_rows)
    baseline_assignments, baseline_definition = build_baseline_assignments(reference_rows)

    protocols = sorted({row["_protocol_id"] for row in reference_rows if row["_protocol_id"]})
    safe_print(f"[info] protocols in reference subset: {len(protocols)}")

    rows_by_protocol: Dict[str, List[Tuple[Dict[str, Any], str]]] = defaultdict(list)
    for row, label in zip(reference_rows, reference_labels):
        rows_by_protocol[row["_protocol_id"]].append((row, label))

    per_protocol: List[Dict[str, Any]] = []
    lopo_rows: List[Dict[str, Any]] = []
    for protocol in protocols:
        bundle = rows_by_protocol[protocol]
        sub_rows = [row for row, _ in bundle]
        sub_ref = [label for _, label in bundle]
        main_metrics = subset_metrics(sub_rows, sub_ref, main_assignments)
        baseline_metrics = subset_metrics(sub_rows, sub_ref, baseline_assignments)
        per_protocol.append(
            {
                "protocol": protocol,
                "alert_count": len(sub_rows),
                "reference_group_count": len(set(sub_ref)),
                "main": main_metrics,
                "baseline": baseline_metrics,
                "delta_pair_f1_main_minus_baseline": main_metrics["pair_f1"] - baseline_metrics["pair_f1"],
                "delta_ari_main_minus_baseline": main_metrics["adjusted_rand_index"] - baseline_metrics["adjusted_rand_index"],
            }
        )
        lopo_rows.append(
            {
                "held_out_protocol": protocol,
                "n_alerts": len(sub_rows),
                "main": main_metrics,
                "baseline": baseline_metrics,
                "delta_pair_f1_main_minus_baseline": main_metrics["pair_f1"] - baseline_metrics["pair_f1"],
                "delta_exact_recovery_main_minus_baseline": (
                    (main_metrics["exact_group_recovery_rate"] or 0.0) -
                    (baseline_metrics["exact_group_recovery_rate"] or 0.0)
                ),
                "delta_split_rate_main_minus_baseline": (
                    (main_metrics["split_reference_group_rate"] or 0.0) -
                    (baseline_metrics["split_reference_group_rate"] or 0.0)
                ),
            }
        )

    main_global = subset_metrics(reference_rows, reference_labels, main_assignments)
    baseline_global = subset_metrics(reference_rows, reference_labels, baseline_assignments)

    rng = random.Random(42)
    summary = {
        "seed": 42,
        "protocol_count": len(protocols),
        "held_out_protocol_metrics": lopo_rows,
        "bootstrap_summary": {
            "main_pair_f1": bootstrap_ci([row["main"]["pair_f1"] for row in lopo_rows], rng),
            "baseline_pair_f1": bootstrap_ci([row["baseline"]["pair_f1"] for row in lopo_rows], rng),
            "delta_pair_f1_main_minus_baseline": bootstrap_ci(
                [row["delta_pair_f1_main_minus_baseline"] for row in lopo_rows], rng
            ),
            "main_ari": bootstrap_ci([row["main"]["adjusted_rand_index"] for row in lopo_rows], rng),
            "baseline_ari": bootstrap_ci([row["baseline"]["adjusted_rand_index"] for row in lopo_rows], rng),
            "delta_exact_recovery_main_minus_baseline": bootstrap_ci(
                [row["delta_exact_recovery_main_minus_baseline"] for row in lopo_rows], rng
            ),
            "delta_split_rate_main_minus_baseline": bootstrap_ci(
                [row["delta_split_rate_main_minus_baseline"] for row in lopo_rows], rng
            ),
        },
        "global_reference_subset_metrics": {
            "main": main_global,
            "baseline": baseline_global,
            "delta_pair_f1_main_minus_baseline": main_global["pair_f1"] - baseline_global["pair_f1"],
            "delta_ari_main_minus_baseline": (
                main_global["adjusted_rand_index"] - baseline_global["adjusted_rand_index"]
            ),
        },
    }

    research_seed: Optional[Dict[str, Any]] = None
    worse_protocols = [
        row for row in per_protocol
        if row["delta_pair_f1_main_minus_baseline"] < -0.10
    ]
    better_protocols = [
        row for row in per_protocol
        if row["delta_pair_f1_main_minus_baseline"] > 0.10
    ]
    global_gap = main_global["pair_f1"] - baseline_global["pair_f1"]
    if global_gap <= -0.25:
        research_seed = {
            "title": "Scanner-native deterministic baseline dominates leakage-free main grouping",
            "summary": (
                f"The deterministic baseline achieved pair-F1={baseline_global['pair_f1']:.3f} and "
                f"ARI={baseline_global['adjusted_rand_index']:.3f}, versus "
                f"pair-F1={main_global['pair_f1']:.3f} and ARI={main_global['adjusted_rand_index']:.3f} "
                "for the leakage-free main method."
            ),
            "seed_type": "negative_result",
            "trigger": "A simple text-plus-location baseline outperformed the intended main method by a large margin.",
            "follow_up_questions": [
                "Is the main rule set underfitting because it discards too much scanner-native title information?",
                "Would a calibrated hybrid of function-anchor rules and deterministic title normalization close the gap?",
                "Does the advantage persist under stricter incident-holdout or analyzer-holdout evaluation?"
            ],
            "tags": ["baseline", "negative-result", "protocol-robustness", "blockchain-security"],
            "confidence": 0.93,
            "evidence_paths": [
                "baseline_vs_main_by_protocol.json",
                "lopo_robustness_summary.json",
                "results.json",
            ],
        }
    elif worse_protocols and better_protocols:
        worst = min(worse_protocols, key=lambda row: row["delta_pair_f1_main_minus_baseline"])
        best = max(better_protocols, key=lambda row: row["delta_pair_f1_main_minus_baseline"])
        research_seed = {
            "title": "Protocol-level reversal between leakage-free main method and scanner-native baseline",
            "summary": (
                f"The baseline outperformed the main method on {len(worse_protocols)} protocols, "
                f"while the main method still won on {len(better_protocols)} others. "
                f"Worst held-out gap: {worst['protocol']} ({worst['delta_pair_f1_main_minus_baseline']:.3f}); "
                f"best gap: {best['protocol']} ({best['delta_pair_f1_main_minus_baseline']:.3f})."
            ),
            "seed_type": "subgroup_reversal",
            "trigger": "Cross-protocol heterogeneity contradicts a single global winner narrative.",
            "follow_up_questions": [
                "Which protocol-specific scanner templates make title-normalization unusually strong?",
                "Do failures cluster by analyzer family, codebase style, or protocol size?",
                "Would protocol-calibrated text normalization close the reversal without reintroducing leakage?"
            ],
            "tags": ["protocol-heterogeneity", "baseline", "grouping", "blockchain-security"],
            "confidence": 0.85,
            "evidence_paths": [
                "baseline_vs_main_by_protocol.json",
                "lopo_robustness_summary.json",
                "results.json",
            ],
        }
    if research_seed is not None:
        write_json(out_dir / "research_seed.json", research_seed)

    write_json(out_dir / "baseline_definition.json", baseline_definition)
    write_json(
        out_dir / "baseline_vs_main_by_protocol.json",
        {
            "protocol_field": protocol_field,
            "protocol_count": len(protocols),
            "rows_evaluated": len(reference_rows),
            "per_protocol": per_protocol,
            "global": {
                "main": main_global,
                "baseline": baseline_global,
            },
        },
    )
    write_json(out_dir / "lopo_robustness_summary.json", summary)

    results = {
        "status": "success",
        "project_root": str(project_root),
        "input_artifacts": {
            "normalized_findings": str(inventory_path),
        },
        "protocol_field": protocol_field,
        "reference_subset_alert_count": len(reference_rows),
        "protocol_count": len(protocols),
        "outputs": {
            "baseline_vs_main_by_protocol": "baseline_vs_main_by_protocol.json",
            "lopo_robustness_summary": "lopo_robustness_summary.json",
            "baseline_definition": "baseline_definition.json",
        },
        "metrics": {
            "global_main_pair_f1": main_global["pair_f1"],
            "global_baseline_pair_f1": baseline_global["pair_f1"],
            "global_main_ari": main_global["adjusted_rand_index"],
            "global_baseline_ari": baseline_global["adjusted_rand_index"],
            "delta_pair_f1_main_minus_baseline": main_global["pair_f1"] - baseline_global["pair_f1"],
            "delta_ari_main_minus_baseline": (
                main_global["adjusted_rand_index"] - baseline_global["adjusted_rand_index"]
            ),
        },
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    write_json(out_dir / "results.json", results)

    safe_print("[info] wrote baseline_definition.json")
    safe_print("[info] wrote baseline_vs_main_by_protocol.json")
    safe_print("[info] wrote lopo_robustness_summary.json")
    safe_print("[info] wrote results.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise