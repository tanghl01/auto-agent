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
import os
import re
import sys
import traceback
from collections import Counter, defaultdict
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
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True)
    if isinstance(value, (list, tuple)):
        return ", ".join(clean_text(item) for item in value if clean_text(item))
    return re.sub(r"\s+", " ", str(value)).strip()


def slugify(value: Any, missing: str = "") -> str:
    text = clean_text(value).lower()
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text or missing


def normalize_line_span(row: dict[str, Any]) -> str:
    span = clean_text(row.get("location_span"))
    if span:
        return span
    start = clean_text(row.get("location_line"))
    end = clean_text(row.get("location_end_line"))
    if start and end and start != end:
        return f"{start}-{end}"
    return start


def normalize_file_name(path_like: Any) -> str:
    value = clean_text(path_like)
    if not value:
        return ""
    try:
        return Path(value).name
    except Exception:
        return value


def extract_function_name(row: dict[str, Any]) -> str:
    direct = clean_text(row.get("function_name"))
    if direct:
        return direct
    text = " ".join(
        clean_text(row.get(key))
        for key in ("title", "description", "code_snippet")
        if clean_text(row.get(key))
    )
    patterns = [
        r"`([A-Za-z_][A-Za-z0-9_]*)`",
        r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)\b",
        r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return clean_text(match.group(1))
    return ""


def normalize_title_family(title: Any) -> str:
    text = clean_text(title).lower()
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\bpotential\s+", "", text)
    text = re.sub(r"\bmissing\s+`?nonreentrant`?\s+on\s+", "missing nonreentrant ", text)
    text = re.sub(r"\bcei violation in\s+", "cei violation ", text)
    text = re.sub(r"\bpotential cross-function reentrancy:\s*", "cross function reentrancy ", text)
    text = re.sub(r"\b(state change after external call|with external calls)\b", "", text)
    text = re.sub(r"\b(and|or)\b\s+`?[A-Za-z_][A-Za-z0-9_]*`?", "", text)
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text


def normalize_category(row: dict[str, Any]) -> str:
    return slugify(
        row.get("analyzer_category")
        or row.get("analyzer")
        or row.get("title")
    )


def callback_family(row: dict[str, Any], function_name: str) -> str:
    analyzer = clean_text(row.get("analyzer")).lower()
    category = clean_text(row.get("analyzer_category")).lower()
    title = clean_text(row.get("title")).lower()
    if "reentr" not in analyzer and "reentr" not in category and "reentr" not in title:
        return ""
    code_points = re.findall(r"`([^`]+)`", clean_text(row.get("title")))
    for token in code_points:
        lowered = token.lower()
        if any(marker in lowered for marker in ("callback", "flash", "swap", "hook")):
            return slugify(lowered)
    lowered_fn = function_name.lower()
    if any(marker in lowered_fn for marker in ("callback", "flash", "swap", "hook")):
        return slugify(lowered_fn)
    return ""


def local_report_linkage(row: dict[str, Any]) -> str:
    parts: list[str] = []
    incident_id = clean_text(row.get("incident_id"))
    if incident_id:
        parts.append(incident_id)
    for pointer in row.get("evidence_pointers") or []:
        if isinstance(pointer, dict):
            label = clean_text(pointer.get("label"))
            path = normalize_file_name(pointer.get("path"))
            token = "|".join(part for part in (label, path) if part)
            if token:
                parts.append(token)
    source_path = normalize_file_name(row.get("source_path"))
    if source_path:
        parts.append(source_path)
    reference_urls = row.get("reference_urls") or []
    if isinstance(reference_urls, list):
        for url in reference_urls[:2]:
            parts.append(clean_text(url))
    if not parts:
        return ""
    return slugify("|".join(parts))


def identify_row(row: dict[str, Any], fallback_index: int) -> str:
    for key in ("artifact_id", "record_id", "source_id", "anchor_id"):
        value = clean_text(row.get(key))
        if value:
            return value
    return f"row_{fallback_index:06d}"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc
            if not isinstance(parsed, dict):
                raise ValueError(f"Expected object at {path}:{line_number}")
            rows.append(parsed)
    return rows


def find_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for candidate in [resolved.parent] + list(resolved.parents):
        if (candidate / "exp").exists():
            return candidate
    raise RuntimeError("Could not derive project root from Path(__file__).resolve()")


def load_baseline_metrics(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    metrics = payload.get("metrics")
    if not isinstance(metrics, list):
        raise ValueError("baseline_metrics.json does not contain a metrics list")
    return [row for row in metrics if isinstance(row, dict)]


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
    comb2 = lambda x: x * (x - 1) / 2.0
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
    groups: dict[str, list[int]] = defaultdict(list)
    for idx, label in enumerate(labels):
        groups[label].append(idx)
    return dict(groups)


def compute_metrics(reference_labels: list[str], predicted_labels: list[str], heuristic: str) -> dict[str, Any]:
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
        "heuristic": heuristic,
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


def collect_schema_summary(rows: list[dict[str, Any]], sample_size: int = 3) -> dict[str, Any]:
    columns = sorted({key for row in rows for key in row.keys()})
    nonempty_counts: dict[str, int] = {}
    for column in columns:
        nonempty_counts[column] = sum(
            1
            for row in rows
            if row.get(column) not in (None, "", [], {}, ())
        )
    return {
        "row_count": len(rows),
        "columns": columns,
        "nonempty_counts": nonempty_counts,
        "sample_rows": rows[:sample_size],
    }


def build_anchor_index(anchor_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for row in anchor_rows:
        record_id = clean_text(row.get("record_id"))
        if record_id and record_id not in index:
            index[record_id] = row
    return index


def row_features(row: dict[str, Any], anchor_row: dict[str, Any] | None) -> dict[str, str]:
    protocol = slugify(row.get("protocol_slug") or row.get("protocol"), missing="unknown_protocol")
    file_name = normalize_file_name(row.get("location_file") or (anchor_row or {}).get("location_file"))
    line_span = normalize_line_span(row) or normalize_line_span(anchor_row or {})
    function_name = extract_function_name(row) or extract_function_name(anchor_row or {})
    normalized_category = normalize_category(row)
    title_family = normalize_title_family(row.get("title"))
    incident_id = clean_text(row.get("incident_id") or (anchor_row or {}).get("incident_id"))
    callback_key = callback_family(row, function_name)
    report_link = local_report_linkage(row)
    return {
        "protocol": protocol,
        "file_name": file_name,
        "line_span": line_span,
        "function_name": function_name,
        "normalized_category": normalized_category,
        "title_family": title_family,
        "incident_id": incident_id,
        "callback_key": callback_key,
        "report_link": report_link,
    }


def compute_rule_candidates(features: dict[str, str]) -> list[tuple[str, str]]:
    protocol = features["protocol"]
    candidates: list[tuple[str, str]] = []
    if features["incident_id"] and features["title_family"]:
        candidates.append(
            (
                "report_backed_id",
                "|".join(
                    [
                        "report",
                        protocol,
                        features["incident_id"],
                        features["normalized_category"] or "unknown_category",
                        features["title_family"],
                    ]
                ),
            )
        )
    if features["file_name"] and features["line_span"]:
        candidates.append(
            (
                "protocol_file_line",
                "|".join(["file_line", protocol, features["file_name"], features["line_span"]]),
            )
        )
    if features["file_name"] and features["function_name"]:
        candidates.append(
            (
                "function_anchor",
                "|".join(
                    [
                        "function",
                        protocol,
                        features["file_name"],
                        slugify(features["function_name"], missing="unknown_function"),
                        features["normalized_category"] or "unknown_category",
                    ]
                ),
            )
        )
    if features["normalized_category"] and features["title_family"]:
        candidates.append(
            (
                "normalized_title_category",
                "|".join(
                    [
                        "title",
                        protocol,
                        features["normalized_category"],
                        features["title_family"],
                    ]
                ),
            )
        )
    if features["callback_key"]:
        candidates.append(
            (
                "callback_collapse",
                "|".join(
                    [
                        "callback",
                        protocol,
                        features["normalized_category"] or "unknown_category",
                        features["callback_key"],
                    ]
                ),
            )
        )
    if features["report_link"] and features["normalized_category"] and features["title_family"]:
        candidates.append(
            (
                "local_report_linkage",
                "|".join(
                    [
                        "local_report",
                        protocol,
                        features["report_link"],
                        features["normalized_category"],
                        features["title_family"],
                    ]
                ),
            )
        )
    return candidates


def baseline_group_key(features: dict[str, str], mode: str, row_id: str) -> str:
    if mode == "file_line":
        return "|".join(
            [
                features["protocol"],
                features["file_name"] or "__missing_file__",
                features["line_span"] or "__missing_line__",
            ]
        )
    if mode == "file_function":
        return "|".join(
            [
                features["protocol"],
                features["file_name"] or "__missing_file__",
                slugify(features["function_name"], missing="__unknown_function__"),
            ]
        )
    if mode == "detector_label":
        return "|".join([features["protocol"], features["normalized_category"] or "__missing_category__"])
    if mode == "scanner_native":
        return row_id
    raise ValueError(f"Unsupported baseline mode: {mode}")


def build_reference_subset(enriched_rows: list[dict[str, Any]]) -> tuple[list[int], list[str], dict[str, Any]]:
    subset_indices: list[int] = []
    reference_labels: list[str] = []
    group_sizes: Counter[str] = Counter()
    for idx, row in enumerate(enriched_rows):
        features = row["features"]
        if features["incident_id"] and features["title_family"]:
            reference_label = "|".join(
                [
                    features["incident_id"],
                    features["normalized_category"] or "unknown_category",
                    features["title_family"],
                ]
            )
            subset_indices.append(idx)
            reference_labels.append(reference_label)
            group_sizes[reference_label] += 1
    summary = {
        "subset_size": len(subset_indices),
        "reference_group_count": len(group_sizes),
        "duplicated_reference_group_count": sum(1 for size in group_sizes.values() if size > 1),
        "max_reference_group_size": max(group_sizes.values()) if group_sizes else 0,
        "reference_definition": "incident_id + normalized_category + normalized_title_family",
    }
    return subset_indices, reference_labels, summary


def assign_evidence_groups(enriched_rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    group_members: dict[str, list[str]] = defaultdict(list)
    group_meta: dict[str, dict[str, Any]] = {}
    assignments: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []

    for index, row in enumerate(enriched_rows):
        row_id = row["row_id"]
        features = row["features"]
        candidates = compute_rule_candidates(features)
        selected_rule = "singleton_fallback"
        selected_group_id = f"singleton|{row_id}"
        for rule_name, candidate_group_id in candidates:
            selected_rule = rule_name
            selected_group_id = candidate_group_id
            break

        if selected_group_id not in group_meta:
            group_meta[selected_group_id] = {
                "group_id": selected_group_id,
                "primary_rule": selected_rule,
                "protocol": features["protocol"],
                "normalized_category": features["normalized_category"],
                "title_family": features["title_family"],
                "report_backed": bool(features["incident_id"]),
                "report_ids": sorted({features["incident_id"]} - {""}),
                "callback_keys": sorted({features["callback_key"]} - {""}),
                "files": sorted({features["file_name"]} - {""}),
                "functions": sorted({features["function_name"]} - {""}),
                "line_spans": sorted({features["line_span"]} - {""}),
                "evidence_sources": sorted({clean_text(row["finding"].get("source_provenance"))} - {""}),
            }
        else:
            meta = group_meta[selected_group_id]
            if features["incident_id"] and features["incident_id"] not in meta["report_ids"]:
                meta["report_ids"] = sorted(meta["report_ids"] + [features["incident_id"]])
            if features["callback_key"] and features["callback_key"] not in meta["callback_keys"]:
                meta["callback_keys"] = sorted(meta["callback_keys"] + [features["callback_key"]])
            if features["file_name"] and features["file_name"] not in meta["files"]:
                meta["files"] = sorted(meta["files"] + [features["file_name"]])
            if features["function_name"] and features["function_name"] not in meta["functions"]:
                meta["functions"] = sorted(meta["functions"] + [features["function_name"]])
            if features["line_span"] and features["line_span"] not in meta["line_spans"]:
                meta["line_spans"] = sorted(meta["line_spans"] + [features["line_span"]])
            source_provenance = clean_text(row["finding"].get("source_provenance"))
            if source_provenance and source_provenance not in meta["evidence_sources"]:
                meta["evidence_sources"] = sorted(meta["evidence_sources"] + [source_provenance])

        group_members[selected_group_id].append(row_id)
        assignments.append(
            {
                "row_id": row_id,
                "group_id": selected_group_id,
                "rule": selected_rule,
                "protocol": features["protocol"],
                "file_name": features["file_name"],
                "line_span": features["line_span"],
                "function_name": features["function_name"],
                "normalized_category": features["normalized_category"],
                "title_family": features["title_family"],
                "incident_id": features["incident_id"],
                "callback_key": features["callback_key"],
                "report_link": features["report_link"],
                "source_provenance": clean_text(row["finding"].get("source_provenance")),
            }
        )
        traces.append(
            {
                "row_id": row_id,
                "selected_rule": selected_rule,
                "selected_group_id": selected_group_id,
                "candidate_rules": [
                    {"rule": rule_name, "group_id": candidate_group_id}
                    for rule_name, candidate_group_id in candidates
                ],
                "features": features,
            }
        )

    grouped_findings: list[dict[str, Any]] = []
    for group_id in sorted(group_members):
        member_ids = sorted(group_members[group_id])
        meta = group_meta[group_id]
        grouped_findings.append(
            {
                **meta,
                "member_count": len(member_ids),
                "member_ids": member_ids,
                "provenance_loss_controlled": meta["report_backed"] or meta["primary_rule"] != "normalized_title_category",
            }
        )
    return grouped_findings, assignments, traces


def evaluate_methods(
    enriched_rows: list[dict[str, Any]],
    subset_indices: list[int],
    reference_labels: list[str],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    methods = ["file_line", "file_function", "detector_label", "scanner_native", "evidence_aware"]
    for method in methods:
        predicted_labels: list[str] = []
        for idx in subset_indices:
            row = enriched_rows[idx]
            if method == "evidence_aware":
                predicted_labels.append(row["evidence_group_id"])
            else:
                predicted_labels.append(baseline_group_key(row["features"], method, row["row_id"]))
        results.append(compute_metrics(reference_labels, predicted_labels, method))
    return results


def strongest_baseline(metrics_rows: list[dict[str, Any]]) -> dict[str, Any]:
    baseline_rows = [row for row in metrics_rows if row.get("heuristic") != "evidence_aware"]
    if not baseline_rows:
        raise ValueError("No baseline rows available")
    return max(
        baseline_rows,
        key=lambda row: (
            float(row.get("pair_f1", 0.0)),
            float(row.get("adjusted_rand_index", 0.0)),
            float(row.get("exact_group_recovery_rate", 0.0)),
            -float(row.get("overmerged_predicted_group_rate", 1.0)),
        ),
    )


def select_primary_metric_columns(rows: list[dict[str, Any]]) -> list[str]:
    preferred = ["pair_f1", "adjusted_rand_index", "exact_group_recovery_rate", "split_reference_group_rate"]
    return [column for column in preferred if any(column in row for row in rows)]


def compare_to_baseline(metrics_rows: list[dict[str, Any]], provided_baseline_rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_name = {clean_text(row.get("heuristic")): row for row in metrics_rows}
    evidence = by_name["evidence_aware"]
    local_strongest = strongest_baseline(metrics_rows)
    provided_strongest = strongest_baseline(provided_baseline_rows)
    primary_columns = select_primary_metric_columns(metrics_rows)
    improvements_local: dict[str, float] = {}
    for column in primary_columns:
        if column not in evidence or column not in local_strongest:
            continue
        delta = float(evidence[column]) - float(local_strongest[column])
        if column.endswith("_rate") and "split" in column:
            delta = -delta
        improvements_local[column] = delta
    improvements_provided: dict[str, float] = {}
    for column in primary_columns:
        if column not in evidence or column not in provided_strongest:
            continue
        delta = float(evidence[column]) - float(provided_strongest[column])
        if column.endswith("_rate") and "split" in column:
            delta = -delta
        improvements_provided[column] = delta
    return {
        "local_strongest_structural_baseline": local_strongest,
        "provided_strongest_structural_baseline": provided_strongest,
        "primary_metric_columns": primary_columns,
        "evidence_minus_local_strongest": improvements_local,
        "evidence_minus_provided_strongest": improvements_provided,
        "improved_any_primary_metric_vs_local_strongest": any(delta > 0 for delta in improvements_local.values()),
    }


def maybe_build_research_seed(summary: dict[str, Any], comparison: dict[str, Any], output_dir: Path) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    local_improvements = comparison.get("evidence_minus_local_strongest", {})
    if comparison.get("improved_any_primary_metric_vs_local_strongest") and local_improvements.get("pair_f1", 0.0) > 0.2:
        pass
    evidence_summary = summary.get("evidence_summary", {})
    if evidence_summary.get("normalized_title_category_groups_without_report", 0) > evidence_summary.get("group_count", 1) * 0.6:
        seeds.append(
            {
                "title": "Title-family fallback dominates non-report-backed alerts",
                "summary": "Most evidence-aware groups were assigned by normalized title/category fallback without report-backed IDs, which suggests the current corpus still lacks stronger provenance anchors for many findings.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "normalized_title_category_groups_without_report": evidence_summary.get("normalized_title_category_groups_without_report", 0),
                    "group_count": evidence_summary.get("group_count", 0),
                },
                "follow_up_questions": [
                    "Can the upstream normalization pipeline recover more report-local identifiers from incident writeups?",
                    "Would AST-level function span extraction reduce reliance on title-only fallback rules?",
                ],
                "tags": ["grouping", "provenance", "evidence", "static-analysis"],
                "confidence": 0.76,
                "evidence_paths": [
                    str(output_dir / "evidence_grouped_findings.json"),
                    str(output_dir / "grouping_decision_trace.jsonl"),
                ],
            }
        )
    return seeds


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = find_project_root(script_path)
    task01_dir = task_dir.parent / "task_01"
    task02_dir = task_dir.parent / "task_02"

    normalized_path = task01_dir / "normalized_findings.jsonl"
    anchor_candidates_path = task01_dir / "anchor_candidates.jsonl"
    baseline_metrics_path = task02_dir / "baseline_metrics.json"

    for required_path in (normalized_path, anchor_candidates_path, baseline_metrics_path):
        if not required_path.exists():
            raise FileNotFoundError(f"Missing required input: {required_path}")

    safe_print("Loading artifacts...")
    normalized_rows = load_jsonl(normalized_path)
    anchor_rows = load_jsonl(anchor_candidates_path)
    provided_baseline_metrics = load_baseline_metrics(baseline_metrics_path)
    if not normalized_rows:
        raise ValueError("normalized_findings.jsonl is empty")

    safe_print("Deriving anchor index and normalized features...")
    anchor_index = build_anchor_index(anchor_rows)
    enriched_rows: list[dict[str, Any]] = []
    for idx, finding in enumerate(normalized_rows):
        row_id = identify_row(finding, idx)
        anchor_row = anchor_index.get(clean_text(finding.get("record_id")))
        features = row_features(finding, anchor_row)
        enriched_rows.append(
            {
                "row_id": row_id,
                "finding": finding,
                "anchor": anchor_row or {},
                "features": features,
            }
        )

    safe_print("Assigning deterministic evidence-aware groups...")
    grouped_findings, assignments, traces = assign_evidence_groups(enriched_rows)
    evidence_group_map = {row["row_id"]: row["group_id"] for row in assignments}
    for row in enriched_rows:
        row["evidence_group_id"] = evidence_group_map[row["row_id"]]

    safe_print("Building report-backed evaluation subset...")
    subset_indices, reference_labels, benchmark_summary = build_reference_subset(enriched_rows)
    if len(subset_indices) < 2:
        raise ValueError("Not enough report-backed rows to evaluate grouping")

    safe_print("Evaluating baselines and evidence-aware grouping...")
    evaluation_metrics = evaluate_methods(enriched_rows, subset_indices, reference_labels)
    comparison = compare_to_baseline(evaluation_metrics, provided_baseline_metrics)

    evidence_group_count = len(grouped_findings)
    raw_alert_count = len(enriched_rows)
    rule_counter = Counter(assignment["rule"] for assignment in assignments)
    provenance_controlled_groups = sum(1 for group in grouped_findings if group["provenance_loss_controlled"])
    evidence_summary = {
        "raw_alert_count": raw_alert_count,
        "group_count": evidence_group_count,
        "alert_reduction_count": raw_alert_count - evidence_group_count,
        "alert_reduction_rate": (raw_alert_count - evidence_group_count) / raw_alert_count if raw_alert_count else 0.0,
        "rule_counts": dict(sorted(rule_counter.items())),
        "report_backed_group_count": sum(1 for group in grouped_findings if group["report_backed"]),
        "normalized_title_category_groups_without_report": sum(
            1
            for group in grouped_findings
            if group["primary_rule"] == "normalized_title_category" and not group["report_backed"]
        ),
        "controlled_provenance_group_rate": provenance_controlled_groups / evidence_group_count if evidence_group_count else 0.0,
    }

    outputs = {
        "evidence_grouped_findings": str(task_dir / "evidence_grouped_findings.json"),
        "evidence_group_assignments": str(task_dir / "evidence_group_assignments.jsonl"),
        "evidence_grouping_metrics": str(task_dir / "evidence_grouping_metrics.json"),
        "grouping_decision_trace": str(task_dir / "grouping_decision_trace.jsonl"),
        "results": str(task_dir / "results.json"),
    }

    write_json(task_dir / "evidence_grouped_findings.json", {"groups": grouped_findings})
    write_jsonl(task_dir / "evidence_group_assignments.jsonl", assignments)
    write_jsonl(task_dir / "grouping_decision_trace.jsonl", traces)
    write_json(
        task_dir / "evidence_grouping_metrics.json",
        {
            "benchmark_summary": benchmark_summary,
            "evaluation_metrics": evaluation_metrics,
            "comparison": comparison,
            "evidence_summary": evidence_summary,
        },
    )

    summary = {
        "status": "success",
        "generated_at": utc_now(),
        "task_dir": str(task_dir),
        "project_root": str(project_root),
        "inputs": {
            "normalized_findings": str(normalized_path),
            "anchor_candidates": str(anchor_candidates_path),
            "baseline_metrics": str(baseline_metrics_path),
        },
        "schemas": {
            "normalized_findings": collect_schema_summary(normalized_rows),
            "anchor_candidates": collect_schema_summary(anchor_rows),
            "baseline_metrics_columns": sorted({key for row in provided_baseline_metrics for key in row.keys()}),
        },
        "benchmark_summary": benchmark_summary,
        "evaluation_metrics": evaluation_metrics,
        "comparison": comparison,
        "evidence_summary": evidence_summary,
        "outputs": outputs,
    }

    research_seeds = maybe_build_research_seed(summary, comparison, task_dir)
    if research_seeds:
        if len(research_seeds) == 1:
            write_json(task_dir / "research_seed.json", research_seeds[0])
            summary["research_seed"] = research_seeds[0]
            outputs["research_seed"] = str(task_dir / "research_seed.json")
        else:
            write_json(task_dir / "research_seeds.json", research_seeds)
            summary["research_seeds"] = research_seeds
            outputs["research_seeds"] = str(task_dir / "research_seeds.json")

    results_payload = {
        "status": summary["status"],
        "generated_at": summary["generated_at"],
        "inputs": summary["inputs"],
        "benchmark_summary": summary["benchmark_summary"],
        "evidence_summary": summary["evidence_summary"],
        "comparison": summary["comparison"],
        "outputs": outputs,
    }
    if "research_seed" in summary:
        results_payload["research_seed"] = summary["research_seed"]
    if "research_seeds" in summary:
        results_payload["research_seeds"] = summary["research_seeds"]

    write_json(task_dir / "results.json", results_payload)
    safe_print("Completed evidence-aware grouping experiment.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        raise SystemExit(1)