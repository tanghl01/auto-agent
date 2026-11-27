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
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_PRINT_ENABLED = True
_ORIG_PRINT = print


def print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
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


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, (list, tuple)):
        return ", ".join(clean_text(item) for item in value if clean_text(item))
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return " ".join(str(value).split())


def slugify(value: Any, missing: str = "") -> str:
    text = clean_text(value).lower()
    chars: list[str] = []
    prev_us = False
    for ch in text:
        if ch.isalnum():
            chars.append(ch)
            prev_us = False
        else:
            if not prev_us:
                chars.append("_")
            prev_us = True
    result = "".join(chars).strip("_")
    return result or missing


def normalize_file_name(path_like: Any) -> str:
    value = clean_text(path_like)
    if not value:
        return ""
    try:
        return Path(value).name
    except Exception:
        return value


def normalize_line_span(row: dict[str, Any]) -> str:
    span = clean_text(row.get("location_span"))
    if span:
        return span
    start = clean_text(row.get("location_line"))
    end = clean_text(row.get("location_end_line"))
    if start and end and start != end:
        return f"{start}-{end}"
    return start


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for candidate in [resolved.parent] + list(resolved.parents):
        if (candidate / "exp").exists():
            return candidate
    raise RuntimeError("Could not derive project root from Path(__file__).resolve()")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"Expected object at {path}:{line_number}")
            rows.append(obj)
    return rows


def pair_confusion(reference_labels: list[str], predicted_labels: list[str]) -> dict[str, int]:
    ref_counts = Counter(reference_labels)
    pred_counts = Counter(predicted_labels)
    contingency = Counter(zip(reference_labels, predicted_labels))
    tp = sum(count * (count - 1) // 2 for count in contingency.values())
    ref_pairs = sum(count * (count - 1) // 2 for count in ref_counts.values())
    pred_pairs = sum(count * (count - 1) // 2 for count in pred_counts.values())
    fp = pred_pairs - tp
    fn = ref_pairs - tp
    total_pairs = len(reference_labels) * (len(reference_labels) - 1) // 2
    tn = total_pairs - tp - fp - fn
    return {"tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn)}


def adjusted_rand_index(reference_labels: list[str], predicted_labels: list[str]) -> float:
    n = len(reference_labels)
    if n <= 1:
        return 1.0
    ref_counts = Counter(reference_labels)
    pred_counts = Counter(predicted_labels)
    contingency = Counter(zip(reference_labels, predicted_labels))

    def comb2(x: int) -> float:
        return x * (x - 1) / 2.0

    sum_ij = sum(comb2(count) for count in contingency.values())
    sum_a = sum(comb2(count) for count in ref_counts.values())
    sum_b = sum(comb2(count) for count in pred_counts.values())
    total = comb2(n)
    if total == 0.0:
        return 1.0
    expected = (sum_a * sum_b) / total
    max_index = 0.5 * (sum_a + sum_b)
    denominator = max_index - expected
    if abs(denominator) < 1e-12:
        return 1.0 if abs(sum_ij - expected) < 1e-12 else 0.0
    return float((sum_ij - expected) / denominator)


def cluster_index(labels: list[str]) -> dict[str, list[int]]:
    clusters: dict[str, list[int]] = defaultdict(list)
    for idx, label in enumerate(labels):
        clusters[label].append(idx)
    return dict(clusters)


def compute_grouping_metrics(reference_labels: list[str], predicted_labels: list[str], condition: str) -> dict[str, Any]:
    confusion = pair_confusion(reference_labels, predicted_labels)
    tp = confusion["tp"]
    fp = confusion["fp"]
    fn = confusion["fn"]
    tn = confusion["tn"]
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    ref_clusters = cluster_index(reference_labels)
    pred_clusters = cluster_index(predicted_labels)
    exact_group_recovery_count = 0
    split_reference_group_count = 0
    for ref_members in ref_clusters.values():
        predicted_for_ref = {predicted_labels[idx] for idx in ref_members}
        if len(predicted_for_ref) > 1:
            split_reference_group_count += 1
        if len(predicted_for_ref) == 1:
            pred_label = next(iter(predicted_for_ref))
            if set(pred_clusters[pred_label]) == set(ref_members):
                exact_group_recovery_count += 1
    overmerged_predicted_group_count = 0
    for pred_members in pred_clusters.values():
        if len({reference_labels[idx] for idx in pred_members}) > 1:
            overmerged_predicted_group_count += 1
    return {
        "condition": condition,
        "n_rows": len(reference_labels),
        "reference_group_count": len(ref_clusters),
        "predicted_group_count": len(pred_clusters),
        "exact_group_recovery_count": exact_group_recovery_count,
        "exact_group_recovery_rate": exact_group_recovery_count / len(ref_clusters) if ref_clusters else 0.0,
        "split_reference_group_count": split_reference_group_count,
        "split_reference_group_rate": split_reference_group_count / len(ref_clusters) if ref_clusters else 0.0,
        "overmerged_predicted_group_count": overmerged_predicted_group_count,
        "overmerged_predicted_group_rate": overmerged_predicted_group_count / len(pred_clusters) if pred_clusters else 0.0,
        "pair_true_positive": tp,
        "pair_false_positive": fp,
        "pair_false_negative": fn,
        "pair_true_negative": tn,
        "pair_precision": precision,
        "pair_recall": recall,
        "pair_f1": f1,
        "adjusted_rand_index": adjusted_rand_index(reference_labels, predicted_labels),
    }


def choose_reference_label(row: dict[str, Any]) -> str:
    incident_id = clean_text(row.get("incident_id"))
    title_family = clean_text(row.get("title_family"))
    normalized_category = clean_text(row.get("normalized_category"))
    if incident_id and title_family:
        return "|".join([incident_id, normalized_category or "unknown_category", title_family])
    return ""


def summarize_schema(rows: list[dict[str, Any]], limit: int = 5) -> dict[str, Any]:
    columns = sorted({key for row in rows for key in row})
    sample_rows = rows[:limit]
    return {"row_count": len(rows), "columns": columns, "sample_rows": sample_rows}


GROUPING_RULES: dict[str, dict[str, Any]] = {
    "report_backed_id": {
        "channels": ["incident_id", "title_family", "normalized_category"],
        "priority": 0,
        "builder": lambda row: "|".join(
            [
                "report",
                row["protocol_slug"],
                row["incident_id"],
                row["normalized_category"] or "unknown_category",
                row["title_family"],
            ]
        ),
    },
    "protocol_file_line": {
        "channels": ["protocol", "file_name", "line_span"],
        "priority": 1,
        "builder": lambda row: "|".join(["file_line", row["protocol_slug"], row["file_name"], row["line_span"]]),
    },
    "function_anchor": {
        "channels": ["protocol", "file_name", "function_name", "normalized_category"],
        "priority": 2,
        "builder": lambda row: "|".join(
            [
                "function",
                row["protocol_slug"],
                row["file_name"],
                slugify(row["function_name"], missing="unknown_function"),
                row["normalized_category"] or "unknown_category",
            ]
        ),
    },
    "normalized_title_category": {
        "channels": ["protocol", "normalized_category", "title_family"],
        "priority": 3,
        "builder": lambda row: "|".join(
            [
                "title",
                row["protocol_slug"],
                row["normalized_category"],
                row["title_family"],
            ]
        ),
    },
    "callback_collapse": {
        "channels": ["protocol", "normalized_category", "callback_key"],
        "priority": 4,
        "builder": lambda row: "|".join(
            [
                "callback",
                row["protocol_slug"],
                row["normalized_category"] or "unknown_category",
                row["callback_key"],
            ]
        ),
    },
    "local_report_linkage": {
        "channels": ["protocol", "report_link", "normalized_category", "title_family"],
        "priority": 5,
        "builder": lambda row: "|".join(
            [
                "local_report",
                row["protocol_slug"],
                row["report_link"],
                row["normalized_category"],
                row["title_family"],
            ]
        ),
    },
}


FILTER_RULE_DESCRIPTIONS = {
    "public_erc20_entrypoint": "Manual false-positive reclassification for standard ERC-20 public entrypoints.",
    "onlyPool_or_role_gate": "Local source already guarded by explicit role or modifier.",
    "callback_duplicate": "Duplicate callback/CEI family finding within a large grouped family.",
    "interface_or_declaration_only": "Interface or declaration-only surface, not executable implementation logic.",
    "pure_or_view_non_stateful": "Pure/view or read-only behavior limits stateful exploitability.",
    "constant_denominator": "Fixed denominator or scale factor documented as non-zero.",
    "explicit_zero_guard": "Explicit local zero-check invalidates denominator-zero concern.",
    "trusted_architecture_assumption": "Trusted architecture assumption documented as accepted boundary.",
}


@dataclass
class ConditionConfig:
    name: str
    mode: str
    enabled_group_rules: set[str]
    enabled_filter_rules: set[str]
    enabled_channels: set[str]
    disable_group_rule: str | None = None
    disable_filter_rule: str | None = None
    disable_channel: str | None = None


def canonical_row(anchor_row: dict[str, Any], assignment_row: dict[str, Any] | None) -> dict[str, Any]:
    protocol = clean_text(anchor_row.get("protocol") or (assignment_row or {}).get("protocol"))
    protocol_slug = slugify(protocol, missing="unknown_protocol")
    return {
        "row_id": clean_text((assignment_row or {}).get("row_id") or anchor_row.get("record_id") or anchor_row.get("anchor_id")),
        "record_id": clean_text(anchor_row.get("record_id") or anchor_row.get("anchor_id")),
        "anchor_id": clean_text(anchor_row.get("anchor_id")),
        "artifact_id": clean_text(anchor_row.get("artifact_id")),
        "protocol": protocol,
        "protocol_slug": protocol_slug,
        "incident_id": clean_text(anchor_row.get("incident_id") or (assignment_row or {}).get("incident_id")),
        "anchor_type": clean_text(anchor_row.get("anchor_type")),
        "replay_status": clean_text(anchor_row.get("replay_status")),
        "title": clean_text(anchor_row.get("title")),
        "function_name": clean_text((assignment_row or {}).get("function_name") or anchor_row.get("function_name")),
        "file_name": clean_text((assignment_row or {}).get("file_name")) or normalize_file_name(anchor_row.get("location_file")),
        "line_span": clean_text((assignment_row or {}).get("line_span")) or normalize_line_span(anchor_row),
        "normalized_category": clean_text((assignment_row or {}).get("normalized_category")),
        "title_family": clean_text((assignment_row or {}).get("title_family")),
        "callback_key": clean_text((assignment_row or {}).get("callback_key")),
        "report_link": clean_text((assignment_row or {}).get("report_link")),
        "source_provenance": clean_text((assignment_row or {}).get("source_provenance")),
        "original_group_rule": clean_text((assignment_row or {}).get("rule")),
        "original_group_id": clean_text((assignment_row or {}).get("group_id")),
        "evidence_pointers": anchor_row.get("evidence_pointers") if isinstance(anchor_row.get("evidence_pointers"), list) else [],
        "location_file": clean_text(anchor_row.get("location_file")),
        "location_line": clean_text(anchor_row.get("location_line")),
    }


def can_apply_group_rule(row: dict[str, Any], rule_name: str) -> bool:
    rule = GROUPING_RULES[rule_name]
    if not all(clean_text(row.get(channel)) for channel in rule["channels"]):
        return False
    try:
        group_id = rule["builder"](row)
    except Exception:
        return False
    return bool(clean_text(group_id))


def build_group_assignment(row: dict[str, Any], enabled_group_rules: set[str], enabled_channels: set[str]) -> tuple[str, str, list[dict[str, Any]]]:
    candidates: list[tuple[int, str, str, list[str]]] = []
    for rule_name, meta in GROUPING_RULES.items():
        if rule_name not in enabled_group_rules:
            continue
        if any(channel not in enabled_channels for channel in meta["channels"]):
            continue
        if not can_apply_group_rule(row, rule_name):
            continue
        group_id = clean_text(meta["builder"](row))
        if not group_id:
            continue
        candidates.append((int(meta["priority"]), rule_name, group_id, list(meta["channels"])))
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    if candidates:
        _, selected_rule, selected_group_id, _ = candidates[0]
    else:
        selected_rule = "singleton_fallback"
        selected_group_id = f"singleton|{row['row_id']}"
    trace = [
        {
            "rule": rule_name,
            "group_id": group_id,
            "channels": channels,
        }
        for _, rule_name, group_id, channels in candidates
    ]
    return selected_rule, selected_group_id, trace


def build_predicted_groups(rows: list[dict[str, Any]], config: ConditionConfig) -> list[dict[str, Any]]:
    assigned: list[dict[str, Any]] = []
    for row in rows:
        selected_rule, group_id, trace = build_group_assignment(
            row=row,
            enabled_group_rules=config.enabled_group_rules,
            enabled_channels=config.enabled_channels,
        )
        enriched = dict(row)
        enriched["predicted_group_rule"] = selected_rule
        enriched["predicted_group_id"] = group_id
        enriched["group_rule_trace"] = trace
        assigned.append(enriched)
    return assigned


def provenance_ok(row: dict[str, Any]) -> bool:
    if row.get("incident_id"):
        return True
    if row.get("report_link"):
        return True
    if row.get("source_provenance"):
        return True
    pointers = row.get("evidence_pointers")
    return isinstance(pointers, list) and len(pointers) > 0


def anchor_ok(row: dict[str, Any]) -> bool:
    return bool(clean_text(row.get("record_id")) and clean_text(row.get("anchor_id")))


def apply_filtering(rows: list[dict[str, Any]], ledger_by_record: dict[str, list[dict[str, Any]]], config: ConditionConfig) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    retained: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    for row in rows:
        matches = ledger_by_record.get(row["record_id"], [])
        eligible = [entry for entry in matches if clean_text(entry.get("rule_family")) in config.enabled_filter_rules]
        if eligible:
            chosen = sorted(
                eligible,
                key=lambda entry: (
                    clean_text(entry.get("rule_family")),
                    clean_text(entry.get("confidence")),
                    clean_text(entry.get("title")),
                ),
            )[0]
            annotated = dict(row)
            annotated["filter_removed"] = True
            annotated["filter_rule_family"] = clean_text(chosen.get("rule_family"))
            annotated["filter_confidence"] = clean_text(chosen.get("confidence"))
            annotated["filter_rationale"] = clean_text(chosen.get("rationale"))
            removed.append(annotated)
        else:
            annotated = dict(row)
            annotated["filter_removed"] = False
            annotated["filter_rule_family"] = ""
            retained.append(annotated)
    return retained, removed


def compute_delta(current: float | int | None, base: float | int | None) -> float | None:
    if current is None or base is None:
        return None
    try:
        return float(current) - float(base)
    except Exception:
        return None


def summarise_condition(
    config: ConditionConfig,
    grouped_rows: list[dict[str, Any]],
    retained_rows: list[dict[str, Any]],
    removed_rows: list[dict[str, Any]],
    raw_count: int,
    baseline_metrics_by_heuristic: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    retained_reference_rows = [row for row in retained_rows if choose_reference_label(row)]
    reference_labels = [choose_reference_label(row) for row in retained_reference_rows]
    predicted_labels = [row["predicted_group_id"] for row in retained_reference_rows]
    grouping_metrics = compute_grouping_metrics(reference_labels, predicted_labels, config.name) if retained_reference_rows else {}
    provenance_failures = [row["row_id"] for row in retained_rows if not provenance_ok(row)]
    anchor_failures = [row["row_id"] for row in retained_rows if not anchor_ok(row)]
    removed_by_rule = Counter(row.get("filter_rule_family") for row in removed_rows if row.get("filter_rule_family"))
    grouped_by_rule = Counter(row.get("predicted_group_rule") for row in retained_rows)
    singleton_count = sum(1 for row in retained_rows if row.get("predicted_group_rule") == "singleton_fallback")
    report_backed_groups = sum(1 for row in retained_rows if row.get("incident_id"))
    result: dict[str, Any] = {
        "condition": config.name,
        "mode": config.mode,
        "row_count_raw": raw_count,
        "row_count_retained": len(retained_rows),
        "row_count_removed": len(removed_rows),
        "reduction_count": len(removed_rows),
        "reduction_rate": len(removed_rows) / raw_count if raw_count else 0.0,
        "retention_count": len(retained_rows),
        "retention_rate": len(retained_rows) / raw_count if raw_count else 0.0,
        "anchor_retention_count": sum(1 for row in retained_rows if anchor_ok(row)),
        "anchor_retention_rate": sum(1 for row in retained_rows if anchor_ok(row)) / raw_count if raw_count else 0.0,
        "provenance_retention_count": sum(1 for row in retained_rows if provenance_ok(row)),
        "provenance_retention_rate": sum(1 for row in retained_rows if provenance_ok(row)) / raw_count if raw_count else 0.0,
        "failure_flags": {
            "lost_anchors": bool(anchor_failures),
            "lost_provenance": bool(provenance_failures),
            "empty_retained_set": len(retained_rows) == 0,
            "empty_reference_subset": len(retained_reference_rows) == 0,
        },
        "failure_examples": {
            "anchor_loss_row_ids": anchor_failures[:10],
            "provenance_loss_row_ids": provenance_failures[:10],
        },
        "grouping_summary": {
            "reference_subset_count": len(retained_reference_rows),
            "singleton_count": singleton_count,
            "report_backed_retained_count": report_backed_groups,
            "predicted_group_count": len({row["predicted_group_id"] for row in retained_rows}),
            "predicted_rule_counts": dict(sorted(grouped_by_rule.items())),
            "removed_count_by_filter_rule": dict(sorted(removed_by_rule.items())),
        },
        "grouping_metrics": grouping_metrics,
        "config": {
            "enabled_group_rules": sorted(config.enabled_group_rules),
            "enabled_filter_rules": sorted(config.enabled_filter_rules),
            "enabled_channels": sorted(config.enabled_channels),
            "disable_group_rule": config.disable_group_rule,
            "disable_filter_rule": config.disable_filter_rule,
            "disable_channel": config.disable_channel,
        },
        "baseline_comparison": {},
    }
    for heuristic, baseline in baseline_metrics_by_heuristic.items():
        comparison = {}
        for key in (
            "pair_f1",
            "pair_precision",
            "pair_recall",
            "adjusted_rand_index",
            "exact_group_recovery_rate",
            "overmerged_predicted_group_rate",
            "split_reference_group_rate",
            "predicted_group_count",
        ):
            if key in grouping_metrics and key in baseline:
                comparison[f"delta_{key}"] = compute_delta(grouping_metrics.get(key), baseline.get(key))
        result["baseline_comparison"][heuristic] = comparison
    return result


def discover_grouping_channels(rows: list[dict[str, Any]]) -> list[str]:
    channel_counts: Counter[str] = Counter()
    for channel in sorted({channel for meta in GROUPING_RULES.values() for channel in meta["channels"]}):
        channel_counts[channel] = sum(1 for row in rows if clean_text(row.get(channel)))
    return [channel for channel, count in sorted(channel_counts.items()) if count > 0]


def build_condition_sweep(all_group_rules: set[str], all_filter_rules: set[str], all_channels: set[str]) -> list[ConditionConfig]:
    configs: list[ConditionConfig] = [
        ConditionConfig(
            name="raw_control",
            mode="raw",
            enabled_group_rules=set(),
            enabled_filter_rules=set(),
            enabled_channels=set(),
        ),
        ConditionConfig(
            name="grouping_only",
            mode="grouping_only",
            enabled_group_rules=set(all_group_rules),
            enabled_filter_rules=set(),
            enabled_channels=set(all_channels),
        ),
        ConditionConfig(
            name="filtering_only",
            mode="filtering_only",
            enabled_group_rules=set(),
            enabled_filter_rules=set(all_filter_rules),
            enabled_channels=set(),
        ),
        ConditionConfig(
            name="combined",
            mode="combined",
            enabled_group_rules=set(all_group_rules),
            enabled_filter_rules=set(all_filter_rules),
            enabled_channels=set(all_channels),
        ),
    ]
    for rule_name in sorted(all_filter_rules):
        configs.append(
            ConditionConfig(
                name=f"leave_one_filter_rule_out__{rule_name}",
                mode="leave_one_filter_rule_out",
                enabled_group_rules=set(all_group_rules),
                enabled_filter_rules={rule for rule in all_filter_rules if rule != rule_name},
                enabled_channels=set(all_channels),
                disable_filter_rule=rule_name,
            )
        )
    for rule_name in sorted(all_group_rules):
        configs.append(
            ConditionConfig(
                name=f"leave_one_group_rule_out__{rule_name}",
                mode="leave_one_group_rule_out",
                enabled_group_rules={rule for rule in all_group_rules if rule != rule_name},
                enabled_filter_rules=set(all_filter_rules),
                enabled_channels=set(all_channels),
                disable_group_rule=rule_name,
            )
        )
    for channel in sorted(all_channels):
        configs.append(
            ConditionConfig(
                name=f"leave_one_evidence_channel_out__{channel}",
                mode="leave_one_evidence_channel_out",
                enabled_group_rules=set(all_group_rules),
                enabled_filter_rules=set(all_filter_rules),
                enabled_channels={value for value in all_channels if value != channel},
                disable_channel=channel,
            )
        )
    return configs


def maybe_emit_research_seed(results: list[dict[str, Any]], output_dir: Path) -> list[dict[str, Any]]:
    raw = next((row for row in results if row["condition"] == "raw_control"), None)
    grouping_only = next((row for row in results if row["condition"] == "grouping_only"), None)
    filtering_only = next((row for row in results if row["condition"] == "filtering_only"), None)
    combined = next((row for row in results if row["condition"] == "combined"), None)
    if not raw or not grouping_only or not filtering_only or not combined:
        return []
    seeds: list[dict[str, Any]] = []
    combined_f1 = combined.get("grouping_metrics", {}).get("pair_f1")
    grouping_f1 = grouping_only.get("grouping_metrics", {}).get("pair_f1")
    filtering_f1 = filtering_only.get("grouping_metrics", {}).get("pair_f1")
    combined_retention = combined.get("retention_rate")
    grouping_retention = grouping_only.get("retention_rate")
    if (
        isinstance(combined_f1, (int, float))
        and isinstance(grouping_f1, (int, float))
        and isinstance(filtering_f1, (int, float))
        and combined_f1 + 1e-12 < min(grouping_f1, filtering_f1)
    ):
        seeds.append(
            {
                "title": "Combined ablation underperforms both single-component controls",
                "summary": "The combined grouping+filtering condition produced lower pair F1 than both grouping-only and filtering-only, suggesting interaction effects between boundary pruning and evidence aggregation.",
                "seed_type": "negative_result",
                "trigger": {
                    "combined_pair_f1": combined_f1,
                    "grouping_only_pair_f1": grouping_f1,
                    "filtering_only_pair_f1": filtering_f1,
                },
                "follow_up_questions": [
                    "Which removed rows account for the F1 drop under the combined condition?",
                    "Do specific boundary rules disproportionately erase report-backed evidence families needed by grouping?",
                ],
                "tags": ["ablation", "interaction_effect", "grouping", "filtering"],
                "confidence": 0.78,
                "evidence_paths": [
                    str(output_dir / "ablation_metrics.json"),
                    str(output_dir / "ablation_runs.json"),
                ],
            }
        )
    if (
        isinstance(combined_retention, (int, float))
        and isinstance(grouping_retention, (int, float))
        and combined_retention < grouping_retention - 0.2
        and isinstance(combined_f1, (int, float))
        and isinstance(grouping_f1, (int, float))
        and combined_f1 >= grouping_f1
    ):
        seeds.append(
            {
                "title": "Large retention loss without grouping degradation",
                "summary": "Boundary filtering removes a large share of rows while preserving grouping quality, indicating a potentially compressible static-alert frontier.",
                "seed_type": "surprising_negative_result",
                "trigger": {
                    "combined_retention_rate": combined_retention,
                    "grouping_only_retention_rate": grouping_retention,
                    "combined_pair_f1": combined_f1,
                    "grouping_only_pair_f1": grouping_f1,
                },
                "follow_up_questions": [
                    "Are the removed alerts concentrated in a few rule families or protocols?",
                    "Can this retention drop be replicated on a broader incident corpus?",
                ],
                "tags": ["retention", "static-analysis", "false-positive-boundary"],
                "confidence": 0.67,
                "evidence_paths": [
                    str(output_dir / "rule_contribution_table.csv"),
                    str(output_dir / "ablation_metrics.json"),
                ],
            }
        )
    if seeds:
        path = output_dir / ("research_seed.json" if len(seeds) == 1 else "research_seeds.json")
        write_json(path, seeds[0] if len(seeds) == 1 else seeds)
    return seeds


def main() -> int:
    here = Path(__file__).resolve().parent
    project_root = find_project_root(Path(__file__))
    exp_root = project_root / "exp"
    input_paths = {
        "baseline_metrics": exp_root / "task_02" / "baseline_metrics.json",
        "evidence_group_assignments": exp_root / "task_03" / "evidence_group_assignments.jsonl",
        "false_positive_boundary_ledger": exp_root / "task_04" / "false_positive_boundary_ledger.jsonl",
        "anchor_candidates": exp_root / "task_01" / "anchor_candidates.jsonl",
    }
    safe_print("Loading inputs")
    missing = [name for name, path in input_paths.items() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {missing}")

    baseline_metrics_payload = load_json(input_paths["baseline_metrics"])
    baseline_metrics_rows = baseline_metrics_payload.get("metrics")
    if not isinstance(baseline_metrics_rows, list) or not all(isinstance(row, dict) for row in baseline_metrics_rows):
        raise ValueError("baseline_metrics.json does not contain a valid metrics list")
    baseline_metrics_by_heuristic = {
        clean_text(row.get("heuristic")): row
        for row in baseline_metrics_rows
        if clean_text(row.get("heuristic"))
    }
    group_assignments = load_jsonl(input_paths["evidence_group_assignments"])
    boundary_ledger = load_jsonl(input_paths["false_positive_boundary_ledger"])
    anchor_candidates = load_jsonl(input_paths["anchor_candidates"])

    assignment_by_row_id = {
        clean_text(row.get("row_id")): row for row in group_assignments if clean_text(row.get("row_id"))
    }
    ledger_by_record: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in boundary_ledger:
        record_id = clean_text(row.get("record_id"))
        if record_id:
            ledger_by_record[record_id].append(row)

    safe_print("Building canonical row universe")
    canonical_rows: list[dict[str, Any]] = []
    missing_assignment_count = 0
    for anchor in anchor_candidates:
        record_id = clean_text(anchor.get("record_id"))
        assignment = assignment_by_row_id.get(record_id)
        if assignment is None:
            missing_assignment_count += 1
        canonical_rows.append(canonical_row(anchor, assignment))

    available_channels = discover_grouping_channels(canonical_rows)
    available_group_rules = {
        rule_name
        for rule_name in GROUPING_RULES
        if any(can_apply_group_rule(row, rule_name) for row in canonical_rows)
    }
    available_filter_rules = {
        clean_text(row.get("rule_family"))
        for row in boundary_ledger
        if clean_text(row.get("rule_family"))
    }
    safe_print("Preparing condition sweep")
    conditions = build_condition_sweep(
        all_group_rules=available_group_rules,
        all_filter_rules=available_filter_rules,
        all_channels=set(available_channels),
    )

    run_rows: list[dict[str, Any]] = []
    metric_rows: list[dict[str, Any]] = []
    raw_count = len(canonical_rows)

    for idx, config in enumerate(conditions, 1):
        safe_print(f"[{idx}/{len(conditions)}] Running {config.name}")
        grouped = build_predicted_groups(canonical_rows, config)
        retained, removed = apply_filtering(grouped, ledger_by_record, config)
        summary = summarise_condition(
            config=config,
            grouped_rows=grouped,
            retained_rows=retained,
            removed_rows=removed,
            raw_count=raw_count,
            baseline_metrics_by_heuristic=baseline_metrics_by_heuristic,
        )
        run_rows.append(summary)
        metric_row = {
            "condition": config.name,
            "mode": config.mode,
            "row_count_raw": summary["row_count_raw"],
            "row_count_retained": summary["row_count_retained"],
            "row_count_removed": summary["row_count_removed"],
            "reduction_rate": summary["reduction_rate"],
            "retention_rate": summary["retention_rate"],
            "anchor_retention_rate": summary["anchor_retention_rate"],
            "provenance_retention_rate": summary["provenance_retention_rate"],
            "lost_anchors": summary["failure_flags"]["lost_anchors"],
            "lost_provenance": summary["failure_flags"]["lost_provenance"],
            "disabled_group_rule": config.disable_group_rule or "",
            "disabled_filter_rule": config.disable_filter_rule or "",
            "disabled_channel": config.disable_channel or "",
        }
        metric_row.update(summary.get("grouping_metrics", {}))
        combined = next((row for row in run_rows if row["condition"] == "combined"), None)
        grouping_only = next((row for row in run_rows if row["condition"] == "grouping_only"), None)
        filtering_only = next((row for row in run_rows if row["condition"] == "filtering_only"), None)
        raw_control = next((row for row in run_rows if row["condition"] == "raw_control"), None)
        for base_name, base_row in (
            ("raw_control", raw_control),
            ("grouping_only", grouping_only),
            ("filtering_only", filtering_only),
            ("combined", combined),
        ):
            if base_row is None:
                continue
            base_metrics = base_row.get("grouping_metrics", {})
            for key in ("pair_f1", "adjusted_rand_index", "pair_precision", "pair_recall", "exact_group_recovery_rate"):
                if key in metric_row and key in base_metrics:
                    metric_row[f"delta_vs_{base_name}__{key}"] = compute_delta(metric_row.get(key), base_metrics.get(key))
            metric_row[f"delta_vs_{base_name}__retention_rate"] = compute_delta(metric_row.get("retention_rate"), base_row.get("retention_rate"))
            metric_row[f"delta_vs_{base_name}__reduction_rate"] = compute_delta(metric_row.get("reduction_rate"), base_row.get("reduction_rate"))
        metric_rows.append(metric_row)

    rule_table_rows: list[dict[str, Any]] = []
    combined_metrics = next((row for row in metric_rows if row["condition"] == "combined"), None)
    for rule_name in sorted(available_filter_rules):
        leave_one = next((row for row in metric_rows if row["condition"] == f"leave_one_filter_rule_out__{rule_name}"), None)
        if leave_one is None:
            continue
        rule_table_rows.append(
            {
                "rule_family": rule_name,
                "description": FILTER_RULE_DESCRIPTIONS.get(rule_name, ""),
                "combined_reduction_rate": combined_metrics.get("reduction_rate") if combined_metrics else None,
                "loo_reduction_rate": leave_one.get("reduction_rate"),
                "combined_retention_rate": combined_metrics.get("retention_rate") if combined_metrics else None,
                "loo_retention_rate": leave_one.get("retention_rate"),
                "combined_pair_f1": combined_metrics.get("pair_f1") if combined_metrics else None,
                "loo_pair_f1": leave_one.get("pair_f1"),
                "delta_pair_f1_from_combined": compute_delta(leave_one.get("pair_f1"), combined_metrics.get("pair_f1") if combined_metrics else None),
                "delta_ari_from_combined": compute_delta(leave_one.get("adjusted_rand_index"), combined_metrics.get("adjusted_rand_index") if combined_metrics else None),
                "delta_retention_from_combined": compute_delta(leave_one.get("retention_rate"), combined_metrics.get("retention_rate") if combined_metrics else None),
                "delta_reduction_from_combined": compute_delta(leave_one.get("reduction_rate"), combined_metrics.get("reduction_rate") if combined_metrics else None),
                "lost_anchors": leave_one.get("lost_anchors"),
                "lost_provenance": leave_one.get("lost_provenance"),
            }
        )

    channel_table_rows: list[dict[str, Any]] = []
    for channel in sorted(available_channels):
        leave_one = next((row for row in metric_rows if row["condition"] == f"leave_one_evidence_channel_out__{channel}"), None)
        if leave_one is None:
            continue
        channel_table_rows.append(
            {
                "evidence_channel": channel,
                "combined_pair_f1": combined_metrics.get("pair_f1") if combined_metrics else None,
                "loo_pair_f1": leave_one.get("pair_f1"),
                "combined_adjusted_rand_index": combined_metrics.get("adjusted_rand_index") if combined_metrics else None,
                "loo_adjusted_rand_index": leave_one.get("adjusted_rand_index"),
                "combined_exact_group_recovery_rate": combined_metrics.get("exact_group_recovery_rate") if combined_metrics else None,
                "loo_exact_group_recovery_rate": leave_one.get("exact_group_recovery_rate"),
                "combined_retention_rate": combined_metrics.get("retention_rate") if combined_metrics else None,
                "loo_retention_rate": leave_one.get("retention_rate"),
                "delta_pair_f1_from_combined": compute_delta(leave_one.get("pair_f1"), combined_metrics.get("pair_f1") if combined_metrics else None),
                "delta_ari_from_combined": compute_delta(leave_one.get("adjusted_rand_index"), combined_metrics.get("adjusted_rand_index") if combined_metrics else None),
                "delta_exact_group_recovery_rate_from_combined": compute_delta(leave_one.get("exact_group_recovery_rate"), combined_metrics.get("exact_group_recovery_rate") if combined_metrics else None),
                "delta_retention_from_combined": compute_delta(leave_one.get("retention_rate"), combined_metrics.get("retention_rate") if combined_metrics else None),
                "lost_anchors": leave_one.get("lost_anchors"),
                "lost_provenance": leave_one.get("lost_provenance"),
            }
        )

    safe_print("Writing outputs")
    write_json(here / "ablation_runs.json", run_rows)
    write_json(here / "ablation_metrics.json", metric_rows)
    write_csv(here / "rule_contribution_table.csv", rule_table_rows)
    write_csv(here / "evidence_channel_contribution_table.csv", channel_table_rows)

    research_seeds = maybe_emit_research_seed(run_rows, here)
    results = {
        "status": "ok",
        "timestamp_utc": utc_now(),
        "project_root": str(project_root),
        "task_dir": str(here),
        "inputs": {name: str(path) for name, path in input_paths.items()},
        "schema_summary": {
            "baseline_metrics": summarize_schema(baseline_metrics_rows),
            "evidence_group_assignments": summarize_schema(group_assignments),
            "false_positive_boundary_ledger": summarize_schema(boundary_ledger),
            "anchor_candidates": summarize_schema(anchor_candidates),
        },
        "summary": {
            "raw_row_count": raw_count,
            "missing_assignment_count": missing_assignment_count,
            "available_group_rules": sorted(available_group_rules),
            "available_filter_rules": sorted(available_filter_rules),
            "available_evidence_channels": sorted(available_channels),
            "condition_count": len(conditions),
        },
        "outputs": {
            "ablation_runs": str(here / "ablation_runs.json"),
            "ablation_metrics": str(here / "ablation_metrics.json"),
            "rule_contribution_table": str(here / "rule_contribution_table.csv"),
            "evidence_channel_contribution_table": str(here / "evidence_channel_contribution_table.csv"),
        },
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
    write_json(here / "results.json", results)
    safe_print("Completed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "timestamp_utc": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise