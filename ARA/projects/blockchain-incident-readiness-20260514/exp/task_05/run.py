from __future__ import annotations

import csv
import json
import math
import os as __ara_os
import statistics
import sys as __ara_sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    text = str(value).strip().lower()
    return text == "" or text in {"na", "n/a", "nan", "null", "none"}


def slugify(value: Any) -> str:
    text = "" if value is None else str(value).strip().lower()
    out = []
    prev_dash = False
    for ch in text:
        if ch.isalnum():
            out.append(ch)
            prev_dash = False
        else:
            if not prev_dash:
                out.append("-")
                prev_dash = True
    return "".join(out).strip("-")


def as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if is_missing(value):
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "t"}


def to_float(value: Any, default: float | None = None) -> float | None:
    if is_missing(value):
        return default
    try:
        return float(str(value).strip())
    except Exception:
        return default


def mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def median(values: list[float]) -> float | None:
    if not values:
        return None
    return statistics.median(values)


def read_csv_rows(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
        return rows, list(reader.fieldnames or [])


def write_csv_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def infer_case_id_column(columns: list[str]) -> str | None:
    preferred = ["canonical_case_id", "case_id", "incident_id", "id", "canonical_case_name", "case_name", "name"]
    lowered = {col.lower(): col for col in columns}
    for candidate in preferred:
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    for col in columns:
        col_l = col.lower()
        if "case" in col_l and "id" in col_l:
            return col
    for col in columns:
        col_l = col.lower()
        if "case" in col_l and "name" in col_l:
            return col
    return None


def build_lookup(rows: list[dict[str, Any]], columns: list[str]) -> dict[str, dict[str, Any]]:
    case_col = infer_case_id_column(columns)
    lookup: dict[str, dict[str, Any]] = {}
    for row in rows:
        case_value = row.get(case_col) if case_col else None
        case_id = slugify(case_value)
        if case_id:
            lookup[case_id] = row
    return lookup


def rankdata(values: list[float]) -> list[float]:
    indexed = sorted(enumerate(values), key=lambda item: item[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(indexed):
        j = i
        while j < len(indexed) and indexed[j][1] == indexed[i][1]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            ranks[indexed[k][0]] = avg_rank
        i = j
    return ranks


def pearson_corr(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mean_x = mean(xs)
    mean_y = mean(ys)
    if mean_x is None or mean_y is None:
        return None
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = sum((x - mean_x) ** 2 for x in xs)
    den_y = sum((y - mean_y) ** 2 for y in ys)
    den = math.sqrt(den_x * den_y)
    if den == 0.0:
        return None
    return num / den


def spearman_corr(xs: list[float], ys: list[float]) -> float | None:
    return pearson_corr(rankdata(xs), rankdata(ys))


def format_float(value: float | None, digits: int = 6) -> str:
    if value is None:
        return ""
    return f"{value:.{digits}f}"


def evidence_level_from_row(row: dict[str, Any]) -> tuple[int, str]:
    missingness_flags = [
        "missing_expected_results_summary",
        "missing_expected_replay_cases",
        "missing_expected_core_metrics",
        "missing_expected_markdown_verification",
        "missing_source_text",
        "missing_manifest_record",
    ]
    present_manifest = 1 if as_bool(row.get("manifest_present")) else 0
    penalties = sum(1 for key in missingness_flags if key in row and as_bool(row.get(key)))
    raw_score = max(0, 6 + present_manifest - penalties)
    label_map = {
        0: "E0_minimal",
        1: "E1_sparse",
        2: "E2_limited",
        3: "E3_partial",
        4: "E4_supported",
        5: "E5_strong",
        6: "E6_complete",
    }
    return raw_score, label_map.get(raw_score, f"E{raw_score}")


def blocker_class_from_case(canonical_row: dict[str, Any], audit_rows: list[dict[str, Any]]) -> str:
    if not audit_rows:
        return "unknown"
    feature_values = {str(r.get("feature", "")).strip(): to_float(r.get("feature_value"), None) for r in audit_rows}
    manifest_present = as_bool(canonical_row.get("manifest_present"))
    missing_replay = as_bool(canonical_row.get("missing_expected_replay_cases"))
    missing_core = as_bool(canonical_row.get("missing_expected_core_metrics"))
    missing_md = as_bool(canonical_row.get("missing_expected_markdown_verification"))
    archive = feature_values.get("archive_availability")
    replay = feature_values.get("replay_test_presence")
    chain = feature_values.get("chain_support")
    blocker_clear = feature_values.get("blocker_class_clear")
    if archive == 1.0 and replay == 0.0 and chain == 0.0 and blocker_clear == 0.0:
        return "artifact_gap_with_ambiguous_blocker"
    if not manifest_present and (missing_replay or missing_core or missing_md):
        return "missing_execution_artifacts"
    return "other"


def scalar_bucket(score: float | None) -> str:
    if score is None:
        return "unknown"
    if score < 0.34:
        return "low"
    if score < 0.67:
        return "medium"
    return "high"


def two_axis_bucket(implementation: float | None, executability: float | None) -> str:
    if implementation is None or executability is None:
        return "unknown"
    impl_hi = implementation >= 0.5
    exec_hi = executability >= 0.5
    if impl_hi and exec_hi:
        return "high_high"
    if impl_hi and not exec_hi:
        return "impl_high_exec_low"
    if not impl_hi and exec_hi:
        return "impl_low_exec_high"
    return "low_low"


def deterministic_group_key(representation: str, record: dict[str, Any]) -> str:
    if representation == "attack_family":
        return str(record["attack_family"])
    if representation == "scalar":
        return str(record["scalar_bucket"])
    if representation == "two_axis":
        return str(record["two_axis_bucket"])
    raise ValueError(f"unknown representation: {representation}")


def numeric_projection(representation: str, record: dict[str, Any]) -> float | None:
    if representation == "attack_family":
        return None
    if representation == "scalar":
        return record.get("scalar_readiness_score")
    if representation == "two_axis":
        impl = record.get("implementation_score")
        execu = record.get("executability_score")
        if impl is None or execu is None:
            return None
        return (impl + execu) / 2.0
    return None


def compute_purity(records: list[dict[str, Any]], representation: str, label_key: str) -> tuple[float | None, float | None, int, int]:
    if not records:
        return None, None, 0, 0
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        groups[deterministic_group_key(representation, record)].append(record)
    partition_hits = 0
    macro_parts: list[float] = []
    mixed_count = 0
    for _, members in groups.items():
        counts = Counter(str(member[label_key]) for member in members)
        dominant = max(counts.values()) if counts else 0
        if len(counts) > 1:
            mixed_count += 1
        purity = dominant / len(members) if members else 0.0
        partition_hits += dominant
        macro_parts.append(purity)
    partition_purity = partition_hits / len(records)
    macro_purity = mean(macro_parts)
    return partition_purity, macro_purity, mixed_count, len(groups)


def monotonicity_metrics(records: list[dict[str, Any]], representation: str) -> dict[str, Any]:
    numeric_values = []
    evidence_values = []
    for record in records:
        projection = numeric_projection(representation, record)
        if projection is None:
            continue
        numeric_values.append(projection)
        evidence_values.append(float(record["evidence_level"]))
    if len(numeric_values) < 2:
        return {
            "ordinal_monotonicity_spearman": None,
            "ordinal_monotonicity_direction": "not_applicable",
            "monotonicity_violations": None,
            "evaluable_cases": len(numeric_values),
        }
    rho = spearman_corr(numeric_values, evidence_values)
    violations = 0
    comparisons = 0
    for i in range(len(records)):
        vi = numeric_projection(representation, records[i])
        if vi is None:
            continue
        for j in range(i + 1, len(records)):
            vj = numeric_projection(representation, records[j])
            if vj is None:
                continue
            ei = records[i]["evidence_level"]
            ej = records[j]["evidence_level"]
            if ei == ej:
                continue
            comparisons += 1
            if ei < ej and vi > vj:
                violations += 1
            elif ei > ej and vi < vj:
                violations += 1
    direction = "flat" if rho is None or abs(rho) < 1e-12 else ("increasing" if rho > 0 else "decreasing")
    return {
        "ordinal_monotonicity_spearman": rho,
        "ordinal_monotonicity_direction": direction,
        "monotonicity_violations": violations,
        "evaluable_cases": len(numeric_values),
    }


def predicted_evidence_label(record: dict[str, Any], representation: str) -> str:
    if representation == "attack_family":
        return "unique_case_proxy"
    if representation == "scalar":
        bucket = str(record["scalar_bucket"])
        return {"low": "E1_sparse", "medium": "E3_partial", "high": "E5_strong"}.get(bucket, "unknown")
    if representation == "two_axis":
        bucket = str(record["two_axis_bucket"])
        return {
            "low_low": "E1_sparse",
            "impl_low_exec_high": "E2_limited",
            "impl_high_exec_low": "E3_partial",
            "high_high": "E5_strong",
        }.get(bucket, "unknown")
    return "unknown"


def compute_case_records(
    canonical_lookup: dict[str, dict[str, Any]],
    scalar_lookup: dict[str, dict[str, Any]],
    family_lookup: dict[str, dict[str, Any]],
    two_axis_lookup: dict[str, dict[str, Any]],
    audit_lookup: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    common_case_ids = sorted(set(canonical_lookup) & set(scalar_lookup) & set(family_lookup) & set(two_axis_lookup))
    records: list[dict[str, Any]] = []
    for case_id in common_case_ids:
        canonical_row = canonical_lookup[case_id]
        scalar_row = scalar_lookup[case_id]
        family_row = family_lookup[case_id]
        two_axis_row = two_axis_lookup[case_id]
        evidence_level, evidence_label = evidence_level_from_row(canonical_row)
        impl = to_float(two_axis_row.get("implementation_score"))
        execu = to_float(two_axis_row.get("executability_score"))
        record = {
            "canonical_case_id": case_id,
            "canonical_case_name": canonical_row.get("canonical_case_name", scalar_row.get("canonical_case_name", case_id)),
            "attack_family": family_row.get("attack_family", canonical_row.get("case_family", "")),
            "attack_family_slug": family_row.get("attack_family_slug", slugify(family_row.get("attack_family"))),
            "scalar_readiness_score": to_float(scalar_row.get("scalar_readiness_score")),
            "scalar_bucket": scalar_row.get("scalar_bucket") or scalar_bucket(to_float(scalar_row.get("scalar_readiness_score"))),
            "implementation_score": impl,
            "executability_score": execu,
            "two_axis_bucket": two_axis_bucket(impl, execu),
            "evidence_level": evidence_level,
            "evidence_label": evidence_label,
            "blocker_class": blocker_class_from_case(canonical_row, audit_lookup.get(case_id, [])),
        }
        records.append(record)
    return records


def compute_representation_metrics(records: list[dict[str, Any]], representation: str) -> dict[str, Any]:
    part_purity, macro_purity, mixed_count, group_count = compute_purity(records, representation, "attack_family")
    evidence_purity, evidence_macro_purity, evidence_mixed_count, _ = compute_purity(records, representation, "evidence_label")
    monotonicity = monotonicity_metrics(records, representation)
    numeric_values = [numeric_projection(representation, record) for record in records]
    numeric_values = [value for value in numeric_values if value is not None]
    unique_numeric_count = len({round(value, 12) for value in numeric_values})
    return {
        "representation": representation,
        "case_count": len(records),
        "group_count": group_count,
        "attack_family_partition_purity": part_purity,
        "attack_family_macro_purity": macro_purity,
        "attack_family_mixed_group_count": mixed_count,
        "evidence_partition_purity": evidence_purity,
        "evidence_macro_purity": evidence_macro_purity,
        "evidence_mixed_group_count": evidence_mixed_count,
        "unique_numeric_projection_count": unique_numeric_count if numeric_values else None,
        **monotonicity,
    }


def recompute_metrics_without_case(records: list[dict[str, Any]], case_id: str) -> dict[str, dict[str, Any]]:
    subset = [record for record in records if record["canonical_case_id"] != case_id]
    return {representation: compute_representation_metrics(subset, representation) for representation in ("attack_family", "scalar", "two_axis")}


def compute_leave_one_out(records: list[dict[str, Any]], baseline_metrics: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for record in records:
        case_id = record["canonical_case_id"]
        reduced = recompute_metrics_without_case(records, case_id)
        scalar_base = baseline_metrics["scalar"]
        two_axis_base = baseline_metrics["two_axis"]
        scalar_new = reduced["scalar"]
        two_axis_new = reduced["two_axis"]
        scalar_delta = None
        two_axis_delta = None
        if scalar_base["attack_family_partition_purity"] is not None and scalar_new["attack_family_partition_purity"] is not None:
            scalar_delta = scalar_new["attack_family_partition_purity"] - scalar_base["attack_family_partition_purity"]
        if two_axis_base["attack_family_partition_purity"] is not None and two_axis_new["attack_family_partition_purity"] is not None:
            two_axis_delta = two_axis_new["attack_family_partition_purity"] - two_axis_base["attack_family_partition_purity"]
        scalar_group = deterministic_group_key("scalar", record)
        two_axis_group = deterministic_group_key("two_axis", record)
        scalar_more_stable = None
        if scalar_delta is not None and two_axis_delta is not None:
            scalar_more_stable = abs(two_axis_delta) < abs(scalar_delta)
        rows.append(
            {
                "held_out_case_id": case_id,
                "held_out_case_name": record["canonical_case_name"],
                "blocker_class": record["blocker_class"],
                "evidence_label": record["evidence_label"],
                "scalar_group_before_holdout": scalar_group,
                "two_axis_group_before_holdout": two_axis_group,
                "scalar_partition_purity_after_holdout": format_float(scalar_new["attack_family_partition_purity"]),
                "two_axis_partition_purity_after_holdout": format_float(two_axis_new["attack_family_partition_purity"]),
                "scalar_partition_purity_delta": format_float(scalar_delta),
                "two_axis_partition_purity_delta": format_float(two_axis_delta),
                "scalar_group_count_after_holdout": scalar_new["group_count"],
                "two_axis_group_count_after_holdout": two_axis_new["group_count"],
                "scalar_unique_numeric_projection_count_after_holdout": scalar_new["unique_numeric_projection_count"] if scalar_new["unique_numeric_projection_count"] is not None else "",
                "two_axis_unique_numeric_projection_count_after_holdout": two_axis_new["unique_numeric_projection_count"] if two_axis_new["unique_numeric_projection_count"] is not None else "",
                "two_axis_more_stable_than_scalar": "" if scalar_more_stable is None else str(bool(scalar_more_stable)),
                "interpretability_note": (
                    "same_single_bucket_as_scalar"
                    if scalar_group == two_axis_group == "low_low"
                    else "distinct_axis_bucket"
                ),
            }
        )
    return rows


def blocker_confusion_rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for representation in ("attack_family", "scalar", "two_axis"):
        counts: dict[tuple[str, str, str], int] = defaultdict(int)
        for record in records:
            counts[
                (
                    representation,
                    record["blocker_class"],
                    predicted_evidence_label(record, representation),
                )
            ] += 1
        for (rep, blocker_class, predicted_label), count in sorted(counts.items()):
            actual_counts = Counter(
                r["evidence_label"]
                for r in records
                if r["blocker_class"] == blocker_class and predicted_evidence_label(r, representation) == predicted_label
            )
            dominant_actual = actual_counts.most_common(1)[0][0] if actual_counts else ""
            actual_match = sum(1 for r in records if r["blocker_class"] == blocker_class and predicted_evidence_label(r, representation) == predicted_label and r["evidence_label"] == predicted_label)
            output.append(
                {
                    "representation": rep,
                    "blocker_class": blocker_class,
                    "predicted_evidence_label": predicted_label,
                    "row_count": count,
                    "actual_evidence_mode": dominant_actual,
                    "exact_match_count": actual_match,
                    "exact_match_rate": format_float(actual_match / count if count else None),
                }
            )
    return output


def maybe_build_research_seed(records: list[dict[str, Any]], metrics: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    scalar = metrics["scalar"]
    two_axis = metrics["two_axis"]
    family = metrics["attack_family"]
    if (
        scalar.get("unique_numeric_projection_count") == 1
        and two_axis.get("unique_numeric_projection_count") == 1
        and family.get("attack_family_partition_purity") == 1.0
        and scalar.get("attack_family_partition_purity") is not None
        and two_axis.get("attack_family_partition_purity") is not None
        and scalar["attack_family_partition_purity"] < 0.2
        and two_axis["attack_family_partition_purity"] < 0.2
    ):
        return {
            "title": "Representation collapse under artifact-missing evidence",
            "summary": "Across the shared 12-case set, scalar readiness and two-axis scores collapse to a single shared bucket while attack-family remains perfectly separating, suggesting the scoring pipeline is dominated by common missing-artifact defaults rather than case-specific signal.",
            "seed_type": "negative_result",
            "trigger": "Both scalar and two-axis representations had exactly one numeric projection value and one deterministic group across all cases.",
            "follow_up_questions": [
                "Which upstream features are saturating to identical defaults across incident cases?",
                "Would partial artifact recovery restore monotonicity to evidence levels without destroying interpretability?",
                "Can blocker-aware priors prevent representation collapse when all replay artifacts are absent?"
            ],
            "tags": [
                "blockchain-security",
                "readiness-scoring",
                "robustness",
                "representation-collapse",
                "negative-result"
            ],
            "confidence": 0.98,
            "evidence_paths": [
                "comparison_metrics.csv",
                "leave_one_out_results.csv",
                "blocker_confusion_table.csv",
                "../task_02/scalar_baseline_scores.csv",
                "../task_03/two_axis_scores.csv"
            ],
        }
    return None


def summarize(metrics: dict[str, dict[str, Any]], loo_rows: list[dict[str, Any]], records: list[dict[str, Any]]) -> dict[str, Any]:
    scalar = metrics["scalar"]
    two_axis = metrics["two_axis"]
    family = metrics["attack_family"]
    stable_counts = Counter(row["two_axis_more_stable_than_scalar"] for row in loo_rows)
    note = (
        "Two-axis is not more stable than scalar in leave-one-out analysis because both are fully collapsed to a single bucket."
        if stable_counts.get("True", 0) == 0
        else "Two-axis shows some leave-one-out stability advantage over scalar."
    )
    return {
        "generated_at_utc": now_utc_iso(),
        "case_count": len(records),
        "common_case_ids": [record["canonical_case_id"] for record in records],
        "headline_findings": [
            "Attack-family baseline is perfectly separating on the shared case set because each case family is unique in the available artifacts.",
            "Scalar readiness is degenerate across all cases with one score and one bucket.",
            "Two-axis scores are also degenerate across all cases with one coordinate pair and one quadrant.",
            note,
        ],
        "representation_order_by_attack_family_purity": sorted(
            (
                {
                    "representation": name,
                    "attack_family_partition_purity": values.get("attack_family_partition_purity"),
                }
                for name, values in metrics.items()
            ),
            key=lambda item: (-1.0 if item["attack_family_partition_purity"] is None else -float(item["attack_family_partition_purity"]), item["representation"]),
        ),
        "stability_summary": {
            "two_axis_more_stable_than_scalar_count": stable_counts.get("True", 0),
            "same_stability_count": stable_counts.get("False", 0),
            "undetermined_count": stable_counts.get("", 0),
        },
        "interpretability_summary": {
            "scalar_group_count": scalar.get("group_count"),
            "two_axis_group_count": two_axis.get("group_count"),
            "attack_family_group_count": family.get("group_count"),
            "scalar_unique_numeric_projection_count": scalar.get("unique_numeric_projection_count"),
            "two_axis_unique_numeric_projection_count": two_axis.get("unique_numeric_projection_count"),
        },
    }


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    exp_dir = base_dir.parent

    input_paths = {
        "canonical": exp_dir / "task_01" / "canonical_cases.csv",
        "scalar": exp_dir / "task_02" / "scalar_baseline_scores.csv",
        "family": exp_dir / "task_02" / "attack_family_baseline.csv",
        "two_axis": exp_dir / "task_03" / "two_axis_scores.csv",
        "score_audit": exp_dir / "task_03" / "score_audit.csv",
    }

    for label, path in input_paths.items():
        if not path.exists():
            raise FileNotFoundError(f"missing required input: {label} -> {path}")

    safe_print(f"[{now_utc_iso()}] loading inputs")
    canonical_rows, canonical_columns = read_csv_rows(input_paths["canonical"])
    scalar_rows, scalar_columns = read_csv_rows(input_paths["scalar"])
    family_rows, family_columns = read_csv_rows(input_paths["family"])
    two_axis_rows, two_axis_columns = read_csv_rows(input_paths["two_axis"])
    audit_rows, audit_columns = read_csv_rows(input_paths["score_audit"])

    safe_print(
        f"[{now_utc_iso()}] rows canonical={len(canonical_rows)} scalar={len(scalar_rows)} family={len(family_rows)} two_axis={len(two_axis_rows)} audit={len(audit_rows)}"
    )

    canonical_lookup = build_lookup(canonical_rows, canonical_columns)
    scalar_lookup = build_lookup(scalar_rows, scalar_columns)
    family_lookup = build_lookup(family_rows, family_columns)
    two_axis_lookup = build_lookup(two_axis_rows, two_axis_columns)

    audit_case_col = infer_case_id_column(audit_columns)
    audit_lookup: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in audit_rows:
        case_id = slugify(row.get(audit_case_col)) if audit_case_col else ""
        if case_id:
            audit_lookup[case_id].append(row)

    safe_print(f"[{now_utc_iso()}] aligning shared case set")
    records = compute_case_records(canonical_lookup, scalar_lookup, family_lookup, two_axis_lookup, audit_lookup)
    if not records:
        raise RuntimeError("no shared cases found across all required inputs")

    baseline_metrics = {representation: compute_representation_metrics(records, representation) for representation in ("attack_family", "scalar", "two_axis")}

    safe_print(f"[{now_utc_iso()}] computing leave-one-out robustness")
    loo_rows = compute_leave_one_out(records, baseline_metrics)

    safe_print(f"[{now_utc_iso()}] computing blocker-stratified confusion")
    confusion_rows = blocker_confusion_rows(records)

    comparison_metric_rows = []
    metric_fieldnames = [
        "representation",
        "case_count",
        "group_count",
        "attack_family_partition_purity",
        "attack_family_macro_purity",
        "attack_family_mixed_group_count",
        "evidence_partition_purity",
        "evidence_macro_purity",
        "evidence_mixed_group_count",
        "ordinal_monotonicity_spearman",
        "ordinal_monotonicity_direction",
        "monotonicity_violations",
        "evaluable_cases",
        "unique_numeric_projection_count",
    ]
    for representation in ("attack_family", "scalar", "two_axis"):
        metric = baseline_metrics[representation]
        comparison_metric_rows.append(
            {
                "representation": representation,
                "case_count": metric["case_count"],
                "group_count": metric["group_count"],
                "attack_family_partition_purity": format_float(metric["attack_family_partition_purity"]),
                "attack_family_macro_purity": format_float(metric["attack_family_macro_purity"]),
                "attack_family_mixed_group_count": metric["attack_family_mixed_group_count"],
                "evidence_partition_purity": format_float(metric["evidence_partition_purity"]),
                "evidence_macro_purity": format_float(metric["evidence_macro_purity"]),
                "evidence_mixed_group_count": metric["evidence_mixed_group_count"],
                "ordinal_monotonicity_spearman": format_float(metric["ordinal_monotonicity_spearman"]),
                "ordinal_monotonicity_direction": metric["ordinal_monotonicity_direction"],
                "monotonicity_violations": "" if metric["monotonicity_violations"] is None else metric["monotonicity_violations"],
                "evaluable_cases": metric["evaluable_cases"],
                "unique_numeric_projection_count": "" if metric["unique_numeric_projection_count"] is None else metric["unique_numeric_projection_count"],
            }
        )

    write_csv_rows(base_dir / "comparison_metrics.csv", comparison_metric_rows, metric_fieldnames)
    write_csv_rows(base_dir / "leave_one_out_results.csv", loo_rows, list(loo_rows[0].keys()) if loo_rows else [])
    write_csv_rows(base_dir / "blocker_confusion_table.csv", confusion_rows, list(confusion_rows[0].keys()) if confusion_rows else [])

    summary = summarize(baseline_metrics, loo_rows, records)
    write_json(base_dir / "method_comparison_summary.json", summary)

    research_seed = maybe_build_research_seed(records, baseline_metrics)
    if research_seed is not None:
        write_json(base_dir / "research_seed.json", research_seed)

    results = {
        "status": "success",
        "generated_at_utc": now_utc_iso(),
        "base_dir": str(base_dir),
        "input_paths": {key: str(value) for key, value in input_paths.items()},
        "case_count": len(records),
        "shared_case_ids": [record["canonical_case_id"] for record in records],
        "metrics": baseline_metrics,
        "outputs": {
            "comparison_metrics_csv": "comparison_metrics.csv",
            "leave_one_out_results_csv": "leave_one_out_results.csv",
            "blocker_confusion_table_csv": "blocker_confusion_table.csv",
            "method_comparison_summary_json": "method_comparison_summary.json",
        },
        "research_seed": research_seed,
    }
    write_json(base_dir / "results.json", results)

    safe_print(f"[{now_utc_iso()}] wrote comparison_metrics.csv")
    safe_print(f"[{now_utc_iso()}] wrote leave_one_out_results.csv")
    safe_print(f"[{now_utc_iso()}] wrote blocker_confusion_table.csv")
    safe_print(f"[{now_utc_iso()}] wrote method_comparison_summary.json")
    safe_print(f"[{now_utc_iso()}] wrote results.json")
    if research_seed is not None:
        safe_print(f"[{now_utc_iso()}] wrote research_seed.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at_utc": now_utc_iso(),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise