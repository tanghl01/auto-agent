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
import sys
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")


def normalize_scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null"}:
        return ""
    return text


def sanitize_token(value: Any) -> str:
    text = normalize_scalar(value).lower()
    return "".join(ch for ch in text if ch.isalnum() or ch in {"_", "-", "."})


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

    roots_to_members: Dict[str, List[str]] = defaultdict(list)
    for node in all_nodes:
        roots_to_members[find(node)].append(node)

    assignment: Dict[str, str] = {}
    for idx, members in enumerate(sorted(roots_to_members.values(), key=lambda m: (min(m), len(m)))):
        group_id = f"cc_{idx:04d}"
        for member in members:
            assignment[member] = group_id
    return assignment


def pair_confusion(reference: Sequence[str], predicted: Sequence[str]) -> Dict[str, int]:
    n = len(reference)
    tp = fp = fn = tn = 0
    for i in range(n):
        ri = reference[i]
        pi = predicted[i]
        for j in range(i + 1, n):
            same_ref = ri == reference[j]
            same_pred = pi == predicted[j]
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
    contingency: Dict[Tuple[str, str], int] = Counter(zip(reference, predicted))
    sum_comb_c = sum(comb2(v) for v in contingency.values())
    sum_comb_ref = sum(comb2(v) for v in ref_counts.values())
    sum_comb_pred = sum(comb2(v) for v in pred_counts.values())
    total_pairs = comb2(n)
    if total_pairs == 0:
        return 1.0
    expected_index = (sum_comb_ref * sum_comb_pred) / total_pairs
    max_index = 0.5 * (sum_comb_ref + sum_comb_pred)
    denominator = max_index - expected_index
    if denominator == 0:
        return 1.0
    return (sum_comb_c - expected_index) / denominator


def clustering_metrics(reference: Sequence[str], predicted: Sequence[str]) -> Dict[str, Any]:
    confusion = pair_confusion(reference, predicted)
    tp = confusion["pair_true_positive"]
    fp = confusion["pair_false_positive"]
    fn = confusion["pair_false_negative"]
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    pair_f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    ref_to_pred: Dict[str, Counter[str]] = defaultdict(Counter)
    pred_to_ref: Dict[str, Counter[str]] = defaultdict(Counter)
    for r, p in zip(reference, predicted):
        ref_to_pred[r][p] += 1
        pred_to_ref[p][r] += 1

    exact = 0
    split = 0
    for ref_group, pred_counts in ref_to_pred.items():
        if len(pred_counts) == 1:
            pred_group = next(iter(pred_counts))
            if len(pred_to_ref[pred_group]) == 1 and sum(pred_counts.values()) == sum(pred_to_ref[pred_group].values()):
                exact += 1
        if len(pred_counts) > 1:
            split += 1

    merged = sum(1 for pred_counts in pred_to_ref.values() if len(pred_counts) > 1)
    ari = adjusted_rand_index(reference, predicted)
    return {
        **confusion,
        "pair_precision": precision,
        "pair_recall": recall,
        "pair_f1": pair_f1,
        "adjusted_rand_index": ari,
        "reference_group_count": len(ref_to_pred),
        "predicted_group_count": len(pred_to_ref),
        "exact_group_recovery_count": exact,
        "exact_group_recovery_rate": exact / len(ref_to_pred) if ref_to_pred else None,
        "split_reference_group_count": split,
        "split_reference_group_rate": split / len(ref_to_pred) if ref_to_pred else None,
        "merge_predicted_group_count": merged,
        "merge_predicted_group_rate": merged / len(pred_to_ref) if pred_to_ref else None,
        "n_rows": len(reference),
    }


@dataclass
class RuleSpec:
    name: str
    fields: Tuple[str, ...]
    reason: str


def build_allowed_rule_specs(rows: Sequence[Dict[str, Any]], denied_fields: Sequence[str], denied_rule_names: Sequence[str]) -> List[RuleSpec]:
    denied_fields_set = set(denied_fields)
    denied_rule_names_set = set(denied_rule_names)
    candidate_specs: Dict[str, RuleSpec] = {}
    for row in rows:
        for cand in row.get("candidate_rules", []):
            rule_name = normalize_scalar(cand.get("rule"))
            group_id = normalize_scalar(cand.get("group_id"))
            if not rule_name or not group_id or rule_name in denied_rule_names_set:
                continue
            pieces = group_id.split("|")
            fields: Tuple[str, ...]
            if rule_name == "protocol_file_line":
                fields = ("protocol", "file_name", "line_span")
            elif rule_name == "function_anchor":
                fields = ("protocol", "file_name", "function_name", "normalized_category")
            elif rule_name == "normalized_title_category":
                fields = ("protocol", "normalized_category", "title_family")
            elif rule_name == "report_backed_id":
                fields = ("protocol", "incident_id", "normalized_category", "title_family")
            elif rule_name == "local_report_linkage":
                fields = ("protocol", "report_link", "normalized_category", "title_family")
            else:
                field_count = max(0, len(pieces) - 1)
                feature_keys = list(row.get("features", {}).keys())
                fields = tuple(feature_keys[:field_count])
            if any(field in denied_fields_set for field in fields):
                continue
            candidate_specs.setdefault(
                rule_name,
                RuleSpec(name=rule_name, fields=tuple(fields), reason=f"derived_from_candidate_rule:{rule_name}"),
            )
    return sorted(candidate_specs.values(), key=lambda spec: spec.name)


def group_with_rules(
    rows: Sequence[Dict[str, Any]],
    rule_specs: Sequence[RuleSpec],
    active_channels: Optional[Sequence[str]] = None,
) -> Tuple[Dict[str, str], Dict[str, Any]]:
    active_channel_set = set(active_channels) if active_channels is not None else None
    edges: List[Tuple[str, str]] = []
    rule_match_counts: Counter[str] = Counter()
    signature_buckets_by_rule: Dict[str, Dict[Tuple[str, ...], List[str]]] = {}

    for spec in rule_specs:
        if active_channel_set is not None and not set(spec.fields).issubset(active_channel_set):
            continue
        buckets: Dict[Tuple[str, ...], List[str]] = defaultdict(list)
        for row in rows:
            row_id = normalize_scalar(row.get("row_id"))
            if not row_id:
                continue
            features = row.get("features", {})
            signature = tuple(normalize_scalar(features.get(field)) for field in spec.fields)
            if not signature or any(part == "" for part in signature):
                continue
            buckets[signature].append(row_id)
        signature_buckets_by_rule[spec.name] = buckets
        for members in buckets.values():
            if len(members) <= 1:
                continue
            rule_match_counts[spec.name] += len(members)
            anchor = members[0]
            for member in members[1:]:
                edges.append((anchor, member))

    all_nodes = [normalize_scalar(row.get("row_id")) for row in rows if normalize_scalar(row.get("row_id"))]
    assignments = connected_components(edges, all_nodes)
    summary = {
        "active_rule_specs": [
            {"rule_name": spec.name, "fields": list(spec.fields), "reason": spec.reason}
            for spec in rule_specs
            if active_channel_set is None or set(spec.fields).issubset(active_channel_set)
        ],
        "predicted_rule_match_counts": dict(rule_match_counts),
        "singleton_count": sum(1 for group_id in Counter(assignments.values()).values() if group_id == 1),
        "predicted_group_count": len(set(assignments.values())),
    }
    return assignments, summary


def derive_reference_group(row: Dict[str, Any]) -> Optional[str]:
    features = row.get("features", {})
    incident_id = normalize_scalar(features.get("incident_id"))
    category = normalize_scalar(features.get("normalized_category"))
    title_family = normalize_scalar(features.get("title_family"))
    if incident_id and category and title_family:
        return f"ref|{incident_id}|{category}|{title_family}"
    return None


def find_project_root(script_path: Path) -> Path:
    for parent in [script_path.parent] + list(script_path.parents):
        if parent.name == "blockchain-static-alert-grouping-20260514":
            return parent
    return script_path.parent


def load_primary_inputs(project_root: Path) -> Dict[str, Any]:
    exp_root = project_root / "exp"
    candidates = {
        "decision_trace": exp_root / "task_03" / "grouping_decision_trace.jsonl",
        "assignments": exp_root / "task_03" / "evidence_group_assignments.jsonl",
        "final_metrics": exp_root / "task_06" / "final_metrics.json",
        "ablation_metrics": exp_root / "task_05" / "ablation_metrics.json",
        "ablation_runs": exp_root / "task_05" / "ablation_runs.json",
        "inventory_results": exp_root / "task_01" / "results.json",
        "normalized_findings": exp_root / "task_01" / "normalized_findings.jsonl",
    }
    payload: Dict[str, Any] = {"paths": {name: str(path) for name, path in candidates.items() if path.exists()}}
    if candidates["decision_trace"].exists():
        payload["decision_trace"] = read_jsonl(candidates["decision_trace"])
    else:
        raise FileNotFoundError(f"Missing required artifact: {candidates['decision_trace']}")
    for key in ["assignments", "final_metrics", "ablation_metrics", "ablation_runs", "inventory_results"]:
        if candidates[key].exists():
            payload[key] = read_json(candidates[key]) if candidates[key].suffix == ".json" else read_jsonl(candidates[key])
    if candidates["normalized_findings"].exists():
        payload["normalized_findings"] = read_jsonl(candidates["normalized_findings"])
    return payload


def build_exclusion_manifest(all_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    deny_fields = [
        {
            "field": "incident_id",
            "reason": "Direct incident-oriented identifier; near-explicit membership label for the reference partition.",
            "category": "incident_identifier",
        },
        {
            "field": "report_link",
            "reason": "Report-backed linkage key; ties alerts to report/document provenance close to the reference partition.",
            "category": "report_backed_identifier",
        },
        {
            "field": "title_family",
            "reason": "Normalized title family is part of the stated reference definition.",
            "category": "reference_partition_component",
        },
        {
            "field": "callback_key",
            "reason": "Rationale-derived callback naming can encode manual grouping rationale and near-label semantics.",
            "category": "rationale_derived",
        },
    ]
    deny_rule_names = [
        {
            "rule_name": "report_backed_id",
            "reason": "Uses incident/report-backed identifiers and title-family information.",
            "category": "label_adjacent_rule",
        },
        {
            "rule_name": "normalized_title_category",
            "reason": "Directly depends on title-family, a reference-defining field.",
            "category": "reference_partition_rule",
        },
        {
            "rule_name": "local_report_linkage",
            "reason": "Depends on report-backed linkage and title-family fields.",
            "category": "report_backed_rule",
        },
    ]
    observed_feature_keys = sorted(
        {
            key
            for row in all_rows
            for key in row.get("features", {}).keys()
        }
    )
    return {
        "observed_feature_keys": observed_feature_keys,
        "excluded_fields": deny_fields,
        "excluded_rule_names": deny_rule_names,
    }


def detect_surprising_seed(main_metrics: Dict[str, Any], baseline_metrics: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not baseline_metrics:
        return None
    base = baseline_metrics.get("grouping_fidelity", {}).get("evidence_aware", {})
    if not base:
        return None
    base_pair_f1 = base.get("pair_f1")
    audit_pair_f1 = main_metrics.get("pair_f1")
    if isinstance(base_pair_f1, (int, float)) and isinstance(audit_pair_f1, (int, float)):
        drop = base_pair_f1 - audit_pair_f1
        if base_pair_f1 >= 0.99 and audit_pair_f1 <= 0.8 and drop >= 0.19:
            return {
                "title": "Perfect evidence-aware grouping does not survive leakage-free ablation",
                "summary": (
                    f"The saved evidence-aware result was pair-F1={base_pair_f1:.4f}, "
                    f"but the leakage-free reconstruction fell to pair-F1={audit_pair_f1:.4f}."
                ),
                "seed_type": "contradiction",
                "trigger": "Large structural-fidelity collapse after removing label-adjacent evidence channels.",
                "follow_up_questions": [
                    "Which remaining structural channels are genuinely causal versus proxies for title families?",
                    "Does a stricter protocol/file/function-only family generalize to unseen incidents?",
                    "Can reference groups be redefined without report-derived title normalization?"
                ],
                "tags": [
                    "grouping",
                    "label-leakage",
                    "structural-fidelity",
                    "blockchain-security",
                ],
                "confidence": 0.91,
                "evidence_paths": [
                    "leakage_free_ablation_metrics.json",
                    "feature_exclusion_manifest.json",
                    "results.json",
                ],
            }
    return None


def main() -> int:
    script_path = Path(__file__).resolve()
    out_dir = script_path.parent
    project_root = find_project_root(script_path)
    safe_print(f"[audit] project_root={project_root}")

    loaded = load_primary_inputs(project_root)
    all_rows = loaded["decision_trace"]
    safe_print(f"[audit] loaded_decision_trace_rows={len(all_rows)}")

    reference_rows = []
    reference_labels = []
    for row in all_rows:
        ref = derive_reference_group(row)
        if ref is not None:
            reference_rows.append(row)
            reference_labels.append(ref)
    safe_print(f"[audit] reference_subset_rows={len(reference_rows)}")

    manifest = build_exclusion_manifest(all_rows)
    denied_fields = [item["field"] for item in manifest["excluded_fields"]]
    denied_rule_names = [item["rule_name"] for item in manifest["excluded_rule_names"]]

    allowed_rule_specs = build_allowed_rule_specs(reference_rows, denied_fields, denied_rule_names)
    safe_print(f"[audit] allowed_rule_specs={len(allowed_rule_specs)}")

    leakage_assignments, leakage_summary = group_with_rules(reference_rows, allowed_rule_specs)
    predicted_labels = [leakage_assignments[normalize_scalar(row["row_id"])] for row in reference_rows]
    leakage_metrics = clustering_metrics(reference_labels, predicted_labels)

    raw_row_count = None
    if "inventory_results" in loaded:
        raw_row_count = (
            loaded["inventory_results"].get("metrics", {}).get("normalized_record_count")
            or loaded["inventory_results"].get("metrics", {}).get("anchor_candidate_count")
        )
    if not isinstance(raw_row_count, int):
        raw_row_count = len(all_rows)

    leakage_payload = {
        "condition": "leakage_free",
        "reference_definition": "incident_id + normalized_category + title_family",
        "excluded_fields": manifest["excluded_fields"],
        "excluded_rule_names": manifest["excluded_rule_names"],
        "allowed_rule_specs": leakage_summary["active_rule_specs"],
        "retention_metrics": {
            "reference_subset_count": len(reference_rows),
            "reference_subset_retention_rate": len(reference_rows) / len(reference_rows) if reference_rows else None,
            "raw_inventory_count": raw_row_count,
            "reference_subset_vs_raw_inventory_rate": len(reference_rows) / raw_row_count if raw_row_count else None,
        },
        **leakage_metrics,
    }
    write_json(out_dir / "leakage_free_ablation_metrics.json", leakage_payload)

    observed_channels = [
        channel for channel in ["protocol", "file_name", "function_name", "line_span", "normalized_category", "callback_key"]
        if channel in manifest["observed_feature_keys"] and channel not in denied_fields
    ]
    base_channel_set = [channel for channel in observed_channels if channel != "callback_key"]
    combined_assignments, combined_summary = group_with_rules(reference_rows, allowed_rule_specs, active_channels=base_channel_set)
    combined_predicted = [combined_assignments[normalize_scalar(row["row_id"])] for row in reference_rows]
    combined_metrics = clustering_metrics(reference_labels, combined_predicted)

    channel_loo_rows: List[Dict[str, Any]] = []
    for channel in base_channel_set:
        active = [c for c in base_channel_set if c != channel]
        loo_assignments, loo_summary = group_with_rules(reference_rows, allowed_rule_specs, active_channels=active)
        loo_predicted = [loo_assignments[normalize_scalar(row["row_id"])] for row in reference_rows]
        loo_metrics = clustering_metrics(reference_labels, loo_predicted)
        channel_loo_rows.append(
            {
                "disabled_channel": channel,
                "active_channels": active,
                "combined_metrics": combined_metrics,
                "leave_one_out_metrics": loo_metrics,
                "delta_pair_f1_from_combined": loo_metrics["pair_f1"] - combined_metrics["pair_f1"],
                "delta_ari_from_combined": loo_metrics["adjusted_rand_index"] - combined_metrics["adjusted_rand_index"],
                "delta_exact_recovery_from_combined": loo_metrics["exact_group_recovery_rate"] - combined_metrics["exact_group_recovery_rate"],
                "delta_split_rate_from_combined": loo_metrics["split_reference_group_rate"] - combined_metrics["split_reference_group_rate"],
                "delta_merge_rate_from_combined": loo_metrics["merge_predicted_group_rate"] - combined_metrics["merge_predicted_group_rate"],
                "retention_rate": len(reference_rows) / raw_row_count if raw_row_count else None,
                "active_rule_specs": loo_summary["active_rule_specs"],
            }
        )
    write_json(out_dir / "channel_leave_one_out_metrics.json", channel_loo_rows)
    write_json(out_dir / "feature_exclusion_manifest.json", manifest)

    prior_final = loaded.get("final_metrics")
    research_seed = detect_surprising_seed(leakage_metrics, prior_final if isinstance(prior_final, dict) else None)
    if research_seed is not None:
        write_json(out_dir / "research_seed.json", research_seed)

    results = {
        "status": "success",
        "project_root": str(project_root),
        "input_artifacts": loaded.get("paths", {}),
        "reference_subset_count": len(reference_rows),
        "raw_inventory_count": raw_row_count,
        "allowed_rule_count": len(allowed_rule_specs),
        "allowed_rule_names": [spec.name for spec in allowed_rule_specs],
        "leakage_free_ablation_metrics_path": "leakage_free_ablation_metrics.json",
        "channel_leave_one_out_metrics_path": "channel_leave_one_out_metrics.json",
        "feature_exclusion_manifest_path": "feature_exclusion_manifest.json",
        "leakage_free_metrics": leakage_payload,
        "channel_leave_one_out_summary": [
            {
                "disabled_channel": row["disabled_channel"],
                "pair_f1": row["leave_one_out_metrics"]["pair_f1"],
                "adjusted_rand_index": row["leave_one_out_metrics"]["adjusted_rand_index"],
                "exact_group_recovery_rate": row["leave_one_out_metrics"]["exact_group_recovery_rate"],
                "split_reference_group_rate": row["leave_one_out_metrics"]["split_reference_group_rate"],
                "merge_predicted_group_rate": row["leave_one_out_metrics"]["merge_predicted_group_rate"],
                "delta_pair_f1_from_combined": row["delta_pair_f1_from_combined"],
            }
            for row in channel_loo_rows
        ],
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
        results["research_seed_path"] = "research_seed.json"

    write_json(out_dir / "results.json", results)
    safe_print("[audit] wrote leakage_free_ablation_metrics.json")
    safe_print("[audit] wrote channel_leave_one_out_metrics.json")
    safe_print("[audit] wrote feature_exclusion_manifest.json")
    safe_print("[audit] wrote results.json")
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
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(f"[audit] error: {exc}", file=sys.stderr)
        raise