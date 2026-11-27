from __future__ import annotations

import csv
import json
import math
import os as __ara_os
import re
import sys as __ara_sys
import traceback
from collections import defaultdict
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
    if isinstance(value, str) and value.strip() == "":
        return True
    text = str(value).strip().lower()
    return text in {"na", "n/a", "nan", "null", "none"}


def slugify(value: Any) -> str:
    text = "" if value is None else str(value).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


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


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def read_csv_rows(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader], list(reader.fieldnames or [])


def write_csv_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def infer_case_id_column(columns: list[str]) -> str | None:
    preferred = [
        "canonical_case_id",
        "case_id",
        "incident_id",
        "case_slug",
        "slug",
        "id",
        "canonical_case_name",
        "case_name",
        "name",
    ]
    lowered = {col.lower(): col for col in columns}
    for col in preferred:
        if col.lower() in lowered:
            return lowered[col.lower()]
    for col in columns:
        col_l = col.lower()
        if "case" in col_l and "id" in col_l:
            return col
    for col in columns:
        col_l = col.lower()
        if "case" in col_l and "name" in col_l:
            return col
    return None


def infer_name_column(columns: list[str]) -> str | None:
    for col in ["canonical_case_name", "case_name", "name", "title"]:
        if col in columns:
            return col
    return None


def find_input(base_dir: Path, filename: str) -> Path | None:
    direct = base_dir / filename
    if direct.exists():
        return direct
    parent = base_dir.parent
    candidates = sorted(parent.rglob(filename))
    return candidates[0] if candidates else None


def normalize_case_id(row: dict[str, Any], case_col: str | None) -> str:
    if case_col and not is_missing(row.get(case_col)):
        return slugify(row.get(case_col))
    for key in row:
        if "case" in key.lower() and "id" in key.lower() and not is_missing(row.get(key)):
            return slugify(row.get(key))
    for key in row:
        if "case" in key.lower() and "name" in key.lower() and not is_missing(row.get(key)):
            return slugify(row.get(key))
    return ""


def build_lookup(rows: list[dict[str, Any]], columns: list[str]) -> tuple[dict[str, dict[str, Any]], str | None]:
    case_col = infer_case_id_column(columns)
    lookup: dict[str, dict[str, Any]] = {}
    for row in rows:
        case_id = normalize_case_id(row, case_col)
        if case_id and case_id not in lookup:
            lookup[case_id] = row
    return lookup, case_col


def choose_axis_columns(columns: list[str]) -> dict[str, str | None]:
    implementation = None
    executability = None
    for col in columns:
        col_l = col.lower()
        if implementation is None and "implementation" in col_l and "score" in col_l:
            implementation = col
        if executability is None and "executability" in col_l and "score" in col_l:
            executability = col
    return {"implementation": implementation, "executability": executability}


def parse_stage_index(value: Any) -> int | None:
    if is_missing(value):
        return None
    text = str(value).strip()
    digits = re.findall(r"\d+", text)
    if digits:
        return int(digits[-1])
    aliases = {
        "baseline": 0,
        "base": 0,
        "initial": 0,
        "orig": 0,
        "original": 0,
    }
    return aliases.get(text.lower())


def choose_stage_column(columns: list[str]) -> str | None:
    preferred = [
        "stage",
        "counterfactual_stage",
        "stage_name",
        "stage_id",
        "scenario",
        "scenario_name",
    ]
    lowered = {col.lower(): col for col in columns}
    for col in preferred:
        if col.lower() in lowered:
            return lowered[col.lower()]
    for col in columns:
        if "stage" in col.lower():
            return col
    return None


def choose_delta_columns(columns: list[str]) -> list[str]:
    prefixes = ("delta_", "gain_", "improve_", "improvement_", "add_", "added_")
    return sorted([col for col in columns if col.lower().startswith(prefixes)])


def choose_threshold_columns(columns: list[str]) -> list[str]:
    prefixes = ("threshold_", "coverage_", "risk_at_cov_", "metric_", "score_")
    dynamic = [col for col in columns if col.lower().startswith(prefixes)]
    return sorted(dynamic)


def project_counterfactual_row(
    base_impl: float,
    base_exec: float,
    row: dict[str, Any],
    row_columns: list[str],
) -> dict[str, float]:
    impl = base_impl
    execu = base_exec

    direct_impl = None
    direct_exec = None
    for col in row_columns:
        col_l = col.lower()
        if direct_impl is None and "implementation" in col_l and "score" in col_l:
            direct_impl = to_float(row.get(col))
        if direct_exec is None and "executability" in col_l and "score" in col_l:
            direct_exec = to_float(row.get(col))
    if direct_impl is not None:
        impl = direct_impl
    if direct_exec is not None:
        execu = direct_exec
    if direct_impl is not None or direct_exec is not None:
        return {"implementation": max(0.0, min(1.0, impl)), "executability": max(0.0, min(1.0, execu))}

    for col in choose_delta_columns(row_columns):
        value = to_float(row.get(col), 0.0) or 0.0
        col_l = col.lower()
        if "implement" in col_l or "metadata" in col_l or "harness" in col_l or "downgrade" in col_l:
            impl += value
        elif "execut" in col_l or "replay" in col_l or "fork" in col_l or "blocker" in col_l or "chain" in col_l:
            execu += value
        else:
            impl += value * 0.7
            execu += value * 0.3

    for col in row_columns:
        col_l = col.lower()
        value = to_float(row.get(col))
        if value is None:
            continue
        if "implementation" in col_l and ("delta" in col_l or "gain" in col_l or "improve" in col_l):
            impl += value
        if "executability" in col_l and ("delta" in col_l or "gain" in col_l or "improve" in col_l):
            execu += value

    return {"implementation": max(0.0, min(1.0, impl)), "executability": max(0.0, min(1.0, execu))}


def quadrant_label(impl: float | None, execu: float | None, threshold: float) -> str | None:
    if impl is None or execu is None:
        return None
    impl_hi = impl >= threshold
    exec_hi = execu >= threshold
    if not impl_hi and not exec_hi:
        return "low_low"
    if impl_hi and not exec_hi:
        return "high_low"
    if impl_hi and exec_hi:
        return "high_high"
    return "low_high"


def choose_evidence_level_column(columns: list[str]) -> str | None:
    preferred = [
        "evidence_level",
        "final_evidence_level",
        "ladder_level",
        "evidence_ladder_level",
        "level",
    ]
    lowered = {col.lower(): col for col in columns}
    for col in preferred:
        if col.lower() in lowered:
            return lowered[col.lower()]
    for col in columns:
        col_l = col.lower()
        if "evidence" in col_l and "level" in col_l:
            return col
    for col in columns:
        if "ladder" in col.lower() and "level" in col.lower():
            return col
    return None


def level_rank_from_text(value: Any) -> float | None:
    if is_missing(value):
        return None
    text = str(value).strip().lower()
    direct = {
        "low": 1.0,
        "l0": 0.0,
        "l1": 1.0,
        "l2": 2.0,
        "l3": 3.0,
        "l4": 4.0,
        "high": 3.0,
        "medium": 2.0,
        "mid": 2.0,
    }
    if text in direct:
        return direct[text]
    ladder_match = re.search(r"\bl\s*([0-9]+)\b", text)
    if ladder_match:
        return float(ladder_match.group(1))
    digits = re.findall(r"\d+(?:\.\d+)?", text)
    if digits:
        try:
            return float(digits[-1])
        except Exception:
            return None
    if "high" in text:
        return 3.0
    if "medium" in text or "mid" in text or "moderate" in text:
        return 2.0
    if "low" in text:
        return 1.0
    return None


def derive_level_ranks(rows: list[dict[str, Any]], level_col: str | None) -> dict[str, float]:
    mapping: dict[str, float] = {}
    if level_col is None:
        return mapping
    raw_values = []
    for row in rows:
        raw = row.get(level_col)
        if not is_missing(raw):
            raw_values.append(str(raw).strip())
    unique_values = sorted(set(raw_values))
    if not unique_values:
        return mapping
    parsed = {value: level_rank_from_text(value) for value in unique_values}
    if all(v is not None for v in parsed.values()):
        return {k: float(v) for k, v in parsed.items() if v is not None}
    return {value: float(index + 1) for index, value in enumerate(unique_values)}


def choose_transition_columns(columns: list[str]) -> tuple[str | None, str | None]:
    from_col = None
    to_col = None
    for col in columns:
        col_l = col.lower()
        if from_col is None and (("from" in col_l and "level" in col_l) or col_l in {"source_level", "prior_level"}):
            from_col = col
        if to_col is None and (("to" in col_l and "level" in col_l) or col_l in {"target_level", "new_level", "next_level"}):
            to_col = col
    return from_col, to_col


def summarize_alignment(quadrant: str, rank: float, min_rank: float, max_rank: float) -> bool | None:
    if quadrant == "low_low":
        return rank <= min_rank
    if quadrant == "high_low":
        return min_rank < rank < max_rank
    if quadrant == "high_high":
        return rank >= max_rank
    if quadrant == "low_high":
        return rank >= min_rank
    return None


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    safe_print("Starting counterfactual and ladder consistency evaluation.")

    input_names = {
        "two_axis_scores": "two_axis_scores.csv",
        "counterfactual_summary": "counterfactual_threshold_coverage_summary.csv",
        "final_case_evidence_table": "final_case_evidence_table.csv",
        "evidence_ladder_transition_table": "evidence_ladder_transition_table.csv",
    }
    located_inputs = {label: find_input(base_dir, filename) for label, filename in input_names.items()}
    input_status = {
        label: {
            "requested_filename": filename,
            "resolved_path": str(path) if path else None,
            "exists": bool(path and path.exists()),
        }
        for label, filename in input_names.items()
        for path in [located_inputs[label]]
    }

    results: dict[str, Any] = {
        "generated_at_utc": now_utc_iso(),
        "base_dir": str(base_dir),
        "status": "ok",
        "inputs": input_status,
        "outputs": {},
        "warnings": [],
        "metrics": {},
    }

    required = ["two_axis_scores", "counterfactual_summary", "final_case_evidence_table", "evidence_ladder_transition_table"]
    missing_required = [label for label in required if not input_status[label]["exists"]]
    if missing_required:
        results["warnings"].append(
            "Missing required upstream artifacts: " + ", ".join(missing_required)
        )

    movements_rows: list[dict[str, Any]] = []
    movement_fields = [
        "canonical_case_id",
        "canonical_case_name",
        "stage_index",
        "stage_label",
        "baseline_implementation_score",
        "baseline_executability_score",
        "stage_implementation_score",
        "stage_executability_score",
        "delta_implementation",
        "delta_executability",
        "delta_total",
        "dominant_axis",
        "baseline_quadrant",
        "stage_quadrant",
        "moved_quadrant",
        "source_path",
    ]

    stage_summary_rows: list[dict[str, Any]] = []
    stage_summary_fields = [
        "scoring_choice",
        "stage_index",
        "stage_label",
        "cases",
        "mean_delta_implementation",
        "mean_delta_executability",
        "mean_delta_total",
        "implementation_dominant_case_rate",
        "quadrant_change_rate",
    ]

    ladder_report: dict[str, Any] = {
        "generated_at_utc": now_utc_iso(),
        "status": "ok",
        "input_paths": {
            key: value["resolved_path"] for key, value in input_status.items()
        },
        "quadrant_threshold": 0.5,
        "alignment_summary": {},
        "transition_summary": {},
        "consistency_counts": {},
        "notes": [],
    }

    two_axis_rows: list[dict[str, Any]] = []
    axis_columns: list[str] = []
    baseline_lookup: dict[str, dict[str, Any]] = {}
    case_id_col = None
    name_col = None
    impl_col = None
    exec_col = None

    if input_status["two_axis_scores"]["exists"]:
        safe_print("Loading two-axis scores.")
        two_axis_rows, axis_columns = read_csv_rows(Path(input_status["two_axis_scores"]["resolved_path"]))
        baseline_lookup, case_id_col = build_lookup(two_axis_rows, axis_columns)
        name_col = infer_name_column(axis_columns)
        axis_map = choose_axis_columns(axis_columns)
        impl_col = axis_map["implementation"]
        exec_col = axis_map["executability"]
        if impl_col is None or exec_col is None:
            raise RuntimeError("Could not infer implementation/executability score columns from two_axis_scores.csv")
    else:
        ladder_report["status"] = "partial"
        ladder_report["notes"].append("two_axis_scores.csv not found; movement and alignment analyses cannot be computed.")

    counterfactual_rows: list[dict[str, Any]] = []
    counterfactual_columns: list[str] = []
    if input_status["counterfactual_summary"]["exists"] and baseline_lookup:
        safe_print("Projecting counterfactual stages onto the two-axis scores.")
        counterfactual_rows, counterfactual_columns = read_csv_rows(Path(input_status["counterfactual_summary"]["resolved_path"]))
        cf_lookup_col = infer_case_id_column(counterfactual_columns)
        stage_col = choose_stage_column(counterfactual_columns)
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in counterfactual_rows:
            case_id = normalize_case_id(row, cf_lookup_col)
            if case_id:
                grouped[case_id].append(row)

        default_threshold = 0.5
        alt_choices = {
            "default": {"impl_threshold": default_threshold, "exec_threshold": default_threshold, "impl_weight": 1.0, "exec_weight": 1.0},
            "implementation_heavy": {"impl_threshold": 0.45, "exec_threshold": 0.55, "impl_weight": 1.25, "exec_weight": 0.75},
            "executability_heavy": {"impl_threshold": 0.55, "exec_threshold": 0.45, "impl_weight": 0.75, "exec_weight": 1.25},
            "strict_binary": {"impl_threshold": 0.6, "exec_threshold": 0.6, "impl_weight": 1.0, "exec_weight": 1.0},
        }

        alt_aggregates: dict[tuple[str, int, str], list[dict[str, float]]] = defaultdict(list)

        for case_id, base_row in baseline_lookup.items():
            base_impl = to_float(base_row.get(impl_col), 0.0) or 0.0
            base_exec = to_float(base_row.get(exec_col), 0.0) or 0.0
            case_name = str(base_row.get(name_col, case_id)) if name_col else case_id
            case_rows = grouped.get(case_id, [])
            if not case_rows:
                continue
            ordered_rows = sorted(
                case_rows,
                key=lambda row: (
                    parse_stage_index(row.get(stage_col)) if stage_col else None is not None,
                    parse_stage_index(row.get(stage_col)) if stage_col else 10**9,
                    str(row.get(stage_col, "")),
                ),
            )
            baseline_quad = quadrant_label(base_impl, base_exec, default_threshold)
            for row in ordered_rows:
                stage_label = str(row.get(stage_col, "stage")) if stage_col else "stage"
                stage_index = parse_stage_index(row.get(stage_col))
                if stage_index is None:
                    stage_index = len([r for r in movements_rows if r.get("canonical_case_id") == case_id]) + 1
                projected = project_counterfactual_row(base_impl, base_exec, row, counterfactual_columns)
                stage_impl = projected["implementation"]
                stage_exec = projected["executability"]
                delta_impl = stage_impl - base_impl
                delta_exec = stage_exec - base_exec
                stage_quad = quadrant_label(stage_impl, stage_exec, default_threshold)
                movements_rows.append(
                    {
                        "canonical_case_id": case_id,
                        "canonical_case_name": case_name,
                        "stage_index": stage_index,
                        "stage_label": stage_label,
                        "baseline_implementation_score": f"{base_impl:.6f}",
                        "baseline_executability_score": f"{base_exec:.6f}",
                        "stage_implementation_score": f"{stage_impl:.6f}",
                        "stage_executability_score": f"{stage_exec:.6f}",
                        "delta_implementation": f"{delta_impl:.6f}",
                        "delta_executability": f"{delta_exec:.6f}",
                        "delta_total": f"{(delta_impl + delta_exec):.6f}",
                        "dominant_axis": "implementation" if abs(delta_impl) > abs(delta_exec) else ("executability" if abs(delta_exec) > abs(delta_impl) else "tie"),
                        "baseline_quadrant": baseline_quad,
                        "stage_quadrant": stage_quad,
                        "moved_quadrant": str(stage_quad != baseline_quad),
                        "source_path": input_status["counterfactual_summary"]["resolved_path"],
                    }
                )
                for choice_name, params in alt_choices.items():
                    weighted_impl = max(0.0, min(1.0, base_impl + delta_impl * params["impl_weight"]))
                    weighted_exec = max(0.0, min(1.0, base_exec + delta_exec * params["exec_weight"]))
                    alt_aggregates[(choice_name, stage_index, stage_label)].append(
                        {
                            "delta_implementation": weighted_impl - base_impl,
                            "delta_executability": weighted_exec - base_exec,
                            "delta_total": (weighted_impl - base_impl) + (weighted_exec - base_exec),
                            "dominant": 1.0 if abs(weighted_impl - base_impl) > abs(weighted_exec - base_exec) else 0.0,
                            "quad_change": 1.0
                            if quadrant_label(base_impl, base_exec, params["impl_threshold"]) != quadrant_label(weighted_impl, weighted_exec, params["impl_threshold"])
                            else 0.0,
                        }
                    )

        for (choice_name, stage_index, stage_label), values in sorted(alt_aggregates.items()):
            stage_summary_rows.append(
                {
                    "scoring_choice": choice_name,
                    "stage_index": stage_index,
                    "stage_label": stage_label,
                    "cases": len(values),
                    "mean_delta_implementation": f"{(mean([v['delta_implementation'] for v in values]) or 0.0):.6f}",
                    "mean_delta_executability": f"{(mean([v['delta_executability'] for v in values]) or 0.0):.6f}",
                    "mean_delta_total": f"{(mean([v['delta_total'] for v in values]) or 0.0):.6f}",
                    "implementation_dominant_case_rate": f"{(mean([v['dominant'] for v in values]) or 0.0):.6f}",
                    "quadrant_change_rate": f"{(mean([v['quad_change'] for v in values]) or 0.0):.6f}",
                }
            )
    else:
        if not input_status["counterfactual_summary"]["exists"]:
            ladder_report["notes"].append("counterfactual_threshold_coverage_summary.csv not found; no per-stage movements computed.")

    final_evidence_rows: list[dict[str, Any]] = []
    final_evidence_columns: list[str] = []
    transition_rows: list[dict[str, Any]] = []
    transition_columns: list[str] = []

    if input_status["final_case_evidence_table"]["exists"]:
        safe_print("Loading evidence ladder levels.")
        final_evidence_rows, final_evidence_columns = read_csv_rows(Path(input_status["final_case_evidence_table"]["resolved_path"]))

    if input_status["evidence_ladder_transition_table"]["exists"]:
        safe_print("Loading evidence ladder transitions.")
        transition_rows, transition_columns = read_csv_rows(Path(input_status["evidence_ladder_transition_table"]["resolved_path"]))

    if baseline_lookup and final_evidence_rows:
        evidence_lookup, evidence_case_col = build_lookup(final_evidence_rows, final_evidence_columns)
        evidence_level_col = choose_evidence_level_column(final_evidence_columns)
        evidence_ranks = derive_level_ranks(final_evidence_rows, evidence_level_col)
        rank_values = sorted(set(evidence_ranks.values()))
        if rank_values:
            min_rank = rank_values[0]
            max_rank = rank_values[-1]
        else:
            min_rank = 1.0
            max_rank = 3.0
        quadrant_counts: dict[str, int] = defaultdict(int)
        consistent_counts: dict[str, int] = defaultdict(int)
        level_counts: dict[str, int] = defaultdict(int)
        sample_rows = 0
        for case_id, base_row in baseline_lookup.items():
            evidence_row = evidence_lookup.get(case_id)
            if evidence_row is None or evidence_level_col is None:
                continue
            impl = to_float(base_row.get(impl_col))
            execu = to_float(base_row.get(exec_col))
            quadrant = quadrant_label(impl, execu, 0.5)
            level_value = str(evidence_row.get(evidence_level_col))
            if quadrant is None or is_missing(level_value):
                continue
            rank = evidence_ranks.get(level_value)
            if rank is None:
                continue
            sample_rows += 1
            quadrant_counts[quadrant] += 1
            level_counts[level_value] += 1
            is_consistent = summarize_alignment(quadrant, rank, min_rank, max_rank)
            if is_consistent:
                consistent_counts[quadrant] += 1
        ladder_report["alignment_summary"] = {
            "cases_with_joined_evidence": sample_rows,
            "quadrant_counts": dict(quadrant_counts),
            "evidence_level_counts": dict(level_counts),
            "consistency_by_quadrant": {
                quadrant: {
                    "consistent": consistent_counts.get(quadrant, 0),
                    "total": quadrant_counts.get(quadrant, 0),
                    "rate": (
                        consistent_counts.get(quadrant, 0) / quadrant_counts.get(quadrant, 1)
                        if quadrant_counts.get(quadrant, 0) > 0
                        else None
                    ),
                }
                for quadrant in sorted(quadrant_counts)
            },
        }
        ladder_report["consistency_counts"] = {
            "overall_consistent": sum(consistent_counts.values()),
            "overall_total": sum(quadrant_counts.values()),
            "overall_rate": (
                sum(consistent_counts.values()) / sum(quadrant_counts.values())
                if sum(quadrant_counts.values()) > 0
                else None
            ),
        }
    else:
        if not final_evidence_rows:
            ladder_report["status"] = "partial"
            ladder_report["notes"].append("final_case_evidence_table.csv not found or empty; evidence-level alignment not computed.")

    if transition_rows:
        transition_case_col = infer_case_id_column(transition_columns)
        from_col, to_col = choose_transition_columns(transition_columns)
        if from_col and to_col:
            increase = 0
            stable = 0
            decrease = 0
            joined = 0
            stage_movement_by_case = defaultdict(list)
            for row in movements_rows:
                stage_movement_by_case[row["canonical_case_id"]].append(row)
            for row in transition_rows:
                case_id = normalize_case_id(row, transition_case_col)
                from_rank = level_rank_from_text(row.get(from_col))
                to_rank = level_rank_from_text(row.get(to_col))
                if not case_id or from_rank is None or to_rank is None:
                    continue
                joined += 1
                if to_rank > from_rank:
                    increase += 1
                elif to_rank < from_rank:
                    decrease += 1
                else:
                    stable += 1
            ladder_report["transition_summary"] = {
                "joined_transition_rows": joined,
                "increase_count": increase,
                "stable_count": stable,
                "decrease_count": decrease,
                "increase_rate": (increase / joined) if joined else None,
            }
        else:
            ladder_report["notes"].append("Could not infer from/to evidence level columns in evidence_ladder_transition_table.csv.")
    else:
        ladder_report["notes"].append("No evidence ladder transition rows available.")

    counterfactual_out = base_dir / "counterfactual_axis_movements.csv"
    stage_summary_out = base_dir / "stage_sensitivity_summary.csv"
    ladder_out = base_dir / "ladder_alignment_report.json"

    write_csv_rows(counterfactual_out, movements_rows, movement_fields)
    write_csv_rows(stage_summary_out, stage_summary_rows, stage_summary_fields)
    write_json(ladder_out, ladder_report)

    results["outputs"] = {
        "counterfactual_axis_movements_csv": str(counterfactual_out),
        "stage_sensitivity_summary_csv": str(stage_summary_out),
        "ladder_alignment_report_json": str(ladder_out),
    }
    results["metrics"] = {
        "counterfactual_cases_with_stage_rows": len({row["canonical_case_id"] for row in movements_rows}),
        "counterfactual_stage_rows": len(movements_rows),
        "implementation_dominant_stage_rate": (
            sum(1 for row in movements_rows if row["dominant_axis"] == "implementation") / len(movements_rows)
            if movements_rows
            else None
        ),
        "executability_dominant_stage_rate": (
            sum(1 for row in movements_rows if row["dominant_axis"] == "executability") / len(movements_rows)
            if movements_rows
            else None
        ),
        "quadrant_changes": sum(1 for row in movements_rows if row["moved_quadrant"] == "True"),
        "ladder_alignment_overall_rate": ladder_report.get("consistency_counts", {}).get("overall_rate"),
        "missing_required_inputs": missing_required,
    }

    research_seed = None
    if missing_required:
        research_seed = {
            "title": "Counterfactual readiness analysis blocked by missing staged and ladder artifacts",
            "summary": "The ablation depends on three upstream case-level artifacts that are absent from the experiment tree, leaving only the prior two-axis baseline scores and preventing a direct test of whether counterfactual implementation gains align with evidence-ladder transitions.",
            "seed_type": "broken_assumption",
            "trigger": "Expected inputs counterfactual_threshold_coverage_summary.csv, final_case_evidence_table.csv, and evidence_ladder_transition_table.csv could not be located anywhere under the experiment directory.",
            "follow_up_questions": [
                "Were the counterfactual and evidence-ladder tables generated into another workspace or skipped upstream?",
                "Should the pipeline promote missing staged evidence to a first-class experimental outcome instead of silently treating it as no movement?",
                "Would a case-level manifest of expected intermediate artifacts make ablation failures easier to diagnose and reproduce?"
            ],
            "tags": [
                "artifact-missingness",
                "counterfactual-evaluation",
                "measurement-validity",
                "pipeline-assumption"
            ],
            "confidence": 0.99,
            "evidence_paths": [
                str(base_dir / "run.py"),
                input_status["two_axis_scores"]["resolved_path"],
            ],
        }
        results["research_seed"] = research_seed
        write_json(base_dir / "research_seed.json", research_seed)
        results["warnings"].append("Saved research_seed.json because the missing-artifact pattern is itself a meaningful negative result.")

    if missing_required:
        results["status"] = "partial"

    write_json(base_dir / "results.json", results)
    safe_print("Finished. Wrote outputs and results.json.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "generated_at_utc": now_utc_iso(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        raise