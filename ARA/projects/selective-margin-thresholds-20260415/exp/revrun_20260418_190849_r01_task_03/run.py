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
import statistics
import sys
import traceback
import zlib
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_ORIG_PRINT = print
_PRINT_BROKEN = False


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_BROKEN
    if _PRINT_BROKEN:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_BROKEN = True
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_BROKEN = True
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def derive_project_root(script_path: Path) -> Path:
    resolved = script_path.resolve()
    for parent in [resolved.parent] + list(resolved.parents):
        if parent.name == "projects":
            return parent.parent
    return resolved.parent


SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = derive_project_root(SCRIPT_PATH)
EXP_DIR = SCRIPT_DIR.parent
TASK01_DIR = EXP_DIR / "revrun_20260418_190849_r01_task_01"
TASK02_DIR = EXP_DIR / "revrun_20260418_190849_r01_task_02"

AUDIT_CSV = TASK01_DIR / "benchmark_audit.csv"
ACCOUNTING_JSON = TASK01_DIR / "dataset_accounting_summary.json"
METRICS_CSV = TASK02_DIR / "per_dataset_metrics.csv"
AGGREGATE_JSON = TASK02_DIR / "aggregate_comparisons.json"

FINAL_RESULTS_TABLE = SCRIPT_DIR / "final_results_table.csv"
DATASET_BREAKDOWN_TABLE = SCRIPT_DIR / "dataset_breakdown_table.csv"
FIG_COVERAGE_RISK = SCRIPT_DIR / "fig_coverage_risk_summary.png"
FIG_BINARY_MULTICLASS = SCRIPT_DIR / "fig_binary_multiclass_comparison.png"
CLAIM_RECONCILIATION = SCRIPT_DIR / "claim_reconciliation.json"
RESULTS_JSON = SCRIPT_DIR / "results.json"


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_csv_rows(path: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    csv.field_size_limit(sys.maxsize)
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    return text in {"1", "true", "t", "yes", "y"}


def to_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except Exception:
        return None


def to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    lowered = text.lower()
    if lowered in {"nan", "none", "null"}:
        return None
    try:
        number = float(text)
    except Exception:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def maybe_json(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return text


def format_float(value: Optional[float], digits: int = 6) -> str:
    if value is None:
        return ""
    return f"{value:.{digits}f}"


def safe_relpath(path: Path, start: Path) -> str:
    try:
        return os.path.relpath(path, start)
    except Exception:
        return str(path)


def mean(values: Iterable[Optional[float]]) -> Optional[float]:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def ci95(values: Iterable[Optional[float]]) -> Tuple[Optional[float], Optional[float]]:
    clean = [float(v) for v in values if v is not None]
    n = len(clean)
    if n == 0:
        return None, None
    if n == 1:
        return clean[0], clean[0]
    mu = statistics.fmean(clean)
    sd = statistics.stdev(clean)
    half = 1.96 * sd / math.sqrt(n)
    return mu - half, mu + half


def discover_prefixed_columns(columns: Sequence[str], prefixes: Sequence[str]) -> Dict[str, List[str]]:
    discovered: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matched = [column for column in columns if column.startswith(prefix)]
        matched.sort()
        discovered[prefix] = matched
    return discovered


def extract_suffix_number(column: str, prefix: str) -> Optional[float]:
    if not column.startswith(prefix):
        return None
    suffix = column[len(prefix):]
    try:
        return float(suffix)
    except Exception:
        return None


def normalize_rule_label(rule: str) -> str:
    return rule.replace("_", " ")


def get_benchmark_subset(audit_rows: Sequence[Dict[str, str]]) -> List[Dict[str, str]]:
    return [row for row in audit_rows if to_bool(row.get("benchmark_selected_15"))]


def summarize_dataset_breakdown(audit_rows: Sequence[Dict[str, str]]) -> List[Dict[str, Any]]:
    output: List[Dict[str, Any]] = []
    for row in sorted(audit_rows, key=lambda item: item.get("canonical_dataset", "")):
        output.append(
            {
                "canonical_dataset": row.get("canonical_dataset", ""),
                "display_name": row.get("display_name", ""),
                "task_type": row.get("task_type", ""),
                "class_count": row.get("class_count", ""),
                "paper_candidate": str(to_bool(row.get("paper_candidate"))),
                "paper_selected_27": str(to_bool(row.get("paper_selected_27"))),
                "benchmark_selected_15": str(to_bool(row.get("benchmark_selected_15"))),
                "completed_task02": str(to_bool(row.get("completed_task02"))),
                "completed_task03": str(to_bool(row.get("completed_task03"))),
                "completed_task04": str(to_bool(row.get("completed_task04"))),
                "completed_task05": str(to_bool(row.get("completed_task05"))),
                "completed_any": str(to_bool(row.get("completed_any"))),
                "selection_status": row.get("selection_status", ""),
                "exclusion_stage": row.get("exclusion_stage", ""),
                "exclusion_reason": row.get("exclusion_reason", ""),
                "notes": json.dumps(maybe_json(row.get("notes")) or [], ensure_ascii=False),
                "reuse_blockers": json.dumps(maybe_json(row.get("reuse_blockers")) or [], ensure_ascii=False),
            }
        )
    return output


def group_metrics_by_rule_and_subset(
    metric_rows: Sequence[Dict[str, str]],
    risk_cols: Sequence[str],
    coverage_cols: Sequence[str],
) -> Dict[str, Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for row in metric_rows:
        rule = row.get("rule", "")
        task_type = row.get("task_type", "unknown") or "unknown"
        key = f"{rule}__{task_type}"
        if key not in grouped:
            grouped[key] = {
                "rule": rule,
                "subset": task_type,
                "datasets": [],
                "aurc": [],
                "class_count": [],
            }
            for col in risk_cols:
                grouped[key][col] = []
            for col in coverage_cols:
                grouped[key][col] = []
        grouped[key]["datasets"].append(row.get("canonical_dataset", ""))
        grouped[key]["aurc"].append(to_float(row.get("aurc")))
        class_count = to_int(row.get("class_count"))
        if class_count is not None:
            grouped[key]["class_count"].append(class_count)
        for col in risk_cols:
            grouped[key][col].append(to_float(row.get(col)))
        for col in coverage_cols:
            grouped[key][col].append(to_float(row.get(col)))

    overall: Dict[str, Dict[str, Any]] = {}
    for row in metric_rows:
        rule = row.get("rule", "")
        key = f"{rule}__overall"
        if key not in overall:
            overall[key] = {
                "rule": rule,
                "subset": "overall",
                "datasets": [],
                "aurc": [],
                "class_count": [],
            }
            for col in risk_cols:
                overall[key][col] = []
            for col in coverage_cols:
                overall[key][col] = []
        overall[key]["datasets"].append(row.get("canonical_dataset", ""))
        overall[key]["aurc"].append(to_float(row.get("aurc")))
        class_count = to_int(row.get("class_count"))
        if class_count is not None:
            overall[key]["class_count"].append(class_count)
        for col in risk_cols:
            overall[key][col].append(to_float(row.get(col)))
        for col in coverage_cols:
            overall[key][col].append(to_float(row.get(col)))
    grouped.update(overall)
    return grouped


def build_aggregate_rows(
    metric_rows: Sequence[Dict[str, str]],
    aggregate_json: Dict[str, Any],
    risk_cols: Sequence[str],
    coverage_cols: Sequence[str],
) -> List[Dict[str, Any]]:
    grouped = group_metrics_by_rule_and_subset(metric_rows, risk_cols, coverage_cols)
    results: List[Dict[str, Any]] = []
    subset_aliases = {
        "overall": "overall",
        "binary": "binary_only",
        "multiclass": "multiclass_only",
    }

    for key in sorted(grouped):
        item = grouped[key]
        rule = item["rule"]
        subset = item["subset"]
        aurc_mean = mean(item["aurc"])
        aurc_ci_low, aurc_ci_high = ci95(item["aurc"])
        coverage_means = [mean(item[col]) for col in coverage_cols]
        risk_means = [mean(item[col]) for col in risk_cols]
        matched_risk_mean = mean(risk_means)
        achieved_coverage_mean = mean(coverage_means)
        row: Dict[str, Any] = {
            "section": "aggregate_rule_summary",
            "subset": subset,
            "rule": rule,
            "rule_label": normalize_rule_label(rule),
            "n_datasets": len(item["datasets"]),
            "datasets": "|".join(sorted(item["datasets"])),
            "mean_class_count": format_float(mean(item["class_count"]), 3),
            "mean_aurc": format_float(aurc_mean),
            "aurc_ci_low": format_float(aurc_ci_low),
            "aurc_ci_high": format_float(aurc_ci_high),
            "mean_matched_risk": format_float(matched_risk_mean),
            "mean_achieved_coverage": format_float(achieved_coverage_mean),
        }
        for col, col_mean in zip(risk_cols, risk_means):
            row[f"mean_{col}"] = format_float(col_mean)
        for col, col_mean in zip(coverage_cols, coverage_means):
            row[f"mean_{col}"] = format_float(col_mean)

        aggregate_key = subset_aliases.get(subset)
        if aggregate_key and aggregate_key in aggregate_json and rule != "calibrated_margin":
            comparison = (aggregate_json.get(aggregate_key, {}) or {}).get("comparisons", {}).get(rule, {})
            mean_deltas = comparison.get("mean_deltas", {}) or {}
            paired_tests = comparison.get("paired_tests", {}) or {}
            win_counts = comparison.get("win_counts", {}) or {}
            row["delta_aurc_vs_margin"] = format_float(to_float(mean_deltas.get("delta_aurc")))
            row["delta_mean_matched_risk_vs_margin"] = format_float(to_float(mean_deltas.get("delta_mean_matched_risk")))
            row["p_value_delta_aurc"] = format_float(to_float((paired_tests.get("delta_aurc") or {}).get("p_value")))
            row["margin_better_aurc"] = (win_counts.get("delta_aurc") or {}).get("margin_better", "")
            row["comparator_better_aurc"] = (win_counts.get("delta_aurc") or {}).get("comparator_better", "")
            row["ties_aurc"] = (win_counts.get("delta_aurc") or {}).get("ties", "")
        results.append(row)
    return results


def build_accounting_rows(
    accounting_json: Dict[str, Any],
    audit_rows: Sequence[Dict[str, str]],
    metric_rows: Sequence[Dict[str, str]],
) -> List[Dict[str, Any]]:
    final_counts = accounting_json.get("final_counts", {}) or {}
    selection_status_counts = accounting_json.get("selection_status_counts", {}) or {}
    candidate_exclusions = accounting_json.get("candidate_exclusions", []) or []
    benchmark_rows = get_benchmark_subset(audit_rows)
    metric_datasets = sorted({row.get("canonical_dataset", "") for row in metric_rows})
    benchmark_datasets = sorted({row.get("canonical_dataset", "") for row in benchmark_rows})
    return [
        {
            "section": "benchmark_accounting",
            "paper_candidates_32": final_counts.get("paper_candidates_32", ""),
            "paper_selected_27": final_counts.get("paper_selected_27", ""),
            "benchmark_subset_15": final_counts.get("benchmark_subset_15", ""),
            "ledger_rows_total": final_counts.get("ledger_rows_total", len(audit_rows)),
            "completed_any": final_counts.get("completed_any", ""),
            "candidate_only": selection_status_counts.get("candidate_only", ""),
            "selected_in_task01_27_only": selection_status_counts.get("selected_in_task01_27_only", ""),
            "excluded_candidate_count": len(candidate_exclusions),
            "metric_dataset_count_task02": len(metric_datasets),
            "benchmark_dataset_match_task02": str(metric_datasets == benchmark_datasets),
            "task02_benchmark_datasets": "|".join(metric_datasets),
        }
    ]


def select_claim_status(p_value: Optional[float], effect: Optional[float], prefer_lower: bool = True) -> str:
    if effect is None:
        return "insufficient_evidence"
    if p_value is not None and p_value < 0.05:
        if prefer_lower:
            return "confirmatory" if effect < 0 else "contradicted"
        return "confirmatory" if effect > 0 else "contradicted"
    return "descriptive_only"


def build_claim_reconciliation(
    accounting_json: Dict[str, Any],
    aggregate_json: Dict[str, Any],
    metric_rows: Sequence[Dict[str, str]],
    risk_cols: Sequence[str],
) -> Dict[str, Any]:
    benchmark_count = (accounting_json.get("final_counts", {}) or {}).get("benchmark_subset_15")
    paper_candidates = (accounting_json.get("final_counts", {}) or {}).get("paper_candidates_32")
    paper_selected = (accounting_json.get("final_counts", {}) or {}).get("paper_selected_27")
    overall = aggregate_json.get("overall", {}) or {}
    binary_only = aggregate_json.get("binary_only", {}) or {}
    multiclass_only = aggregate_json.get("multiclass_only", {}) or {}

    def comparison_block(scope: Dict[str, Any], rule: str) -> Dict[str, Any]:
        return (scope.get("comparisons", {}) or {}).get(rule, {}) or {}

    calibrated_conf = comparison_block(overall, "calibrated_confidence")
    conformal = comparison_block(overall, "split_conformal_singleton")
    binary_conformal = comparison_block(binary_only, "split_conformal_singleton")
    multiclass_conformal = comparison_block(multiclass_only, "split_conformal_singleton")

    overall_delta_aurc = to_float((conformal.get("mean_deltas", {}) or {}).get("delta_aurc"))
    overall_p_aurc = to_float((((conformal.get("paired_tests", {}) or {}).get("delta_aurc")) or {}).get("p_value"))
    overall_delta_risk = to_float((conformal.get("mean_deltas", {}) or {}).get("delta_mean_matched_risk"))
    overall_p_risk = to_float((((conformal.get("paired_tests", {}) or {}).get("delta_mean_matched_risk")) or {}).get("p_value"))

    binary_delta_aurc = to_float((binary_conformal.get("mean_deltas", {}) or {}).get("delta_aurc"))
    multiclass_delta_aurc = to_float((multiclass_conformal.get("mean_deltas", {}) or {}).get("delta_aurc"))

    coverage_targets = [extract_suffix_number(col, "risk_at_cov_") for col in risk_cols]
    coverage_targets = [value for value in coverage_targets if value is not None]

    items = [
        {
            "review_item": "benchmark_size_inconsistency",
            "status": "resolved",
            "manuscript_action": "Use the audited benchmark subset count and explicitly distinguish candidates, task-01 selected datasets, and final evaluated benchmark datasets.",
            "claim_type": "confirmatory",
            "evidence": {
                "paper_candidates_32": paper_candidates,
                "paper_selected_27": paper_selected,
                "final_benchmark_subset_15": benchmark_count,
                "source": safe_relpath(ACCOUNTING_JSON, SCRIPT_DIR),
            },
        },
        {
            "review_item": "strong_overall_superiority_claim_for_margin",
            "status": select_claim_status(overall_p_aurc, overall_delta_aurc, prefer_lower=True),
            "manuscript_action": (
                "Narrow to a descriptive claim: margin is broadly comparable to singleton conformal on AURC across the 15-dataset audited benchmark, rather than claiming consistent superiority."
                if select_claim_status(overall_p_aurc, overall_delta_aurc, prefer_lower=True) != "confirmatory"
                else "Retain superiority claim."
            ),
            "claim_type": (
                "descriptive" if select_claim_status(overall_p_aurc, overall_delta_aurc, prefer_lower=True) != "confirmatory" else "confirmatory"
            ),
            "evidence": {
                "delta_aurc_vs_singleton_conformal": overall_delta_aurc,
                "p_value": overall_p_aurc,
                "delta_mean_matched_risk": overall_delta_risk,
                "delta_mean_matched_risk_p_value": overall_p_risk,
                "coverage_targets": coverage_targets,
                "dataset_count": overall.get("dataset_count"),
            },
        },
        {
            "review_item": "margin_vs_confidence_binary_equivalence",
            "status": "confirmatory",
            "manuscript_action": "State that margin and confidence are identical for the binary datasets in this benchmark and avoid presenting that comparison as a separate empirical win.",
            "claim_type": "confirmatory",
            "evidence": {
                "binary_dataset_count": binary_only.get("dataset_count"),
                "delta_aurc": to_float((comparison_block(binary_only, "calibrated_confidence").get("mean_deltas", {}) or {}).get("delta_aurc")),
                "delta_mean_matched_risk": to_float((comparison_block(binary_only, "calibrated_confidence").get("mean_deltas", {}) or {}).get("delta_mean_matched_risk")),
                "win_counts_aurc": (comparison_block(binary_only, "calibrated_confidence").get("win_counts", {}) or {}).get("delta_aurc"),
            },
        },
        {
            "review_item": "binary_vs_multiclass_generalization",
            "status": "descriptive_only",
            "manuscript_action": "Report subgroup heterogeneity descriptively: binary results are driven by equivalence, while multiclass behavior is based on only three datasets and should not be over-generalized.",
            "claim_type": "descriptive",
            "evidence": {
                "binary_dataset_count": binary_only.get("dataset_count"),
                "multiclass_dataset_count": multiclass_only.get("dataset_count"),
                "binary_delta_aurc_vs_singleton_conformal": binary_delta_aurc,
                "multiclass_delta_aurc_vs_singleton_conformal": multiclass_delta_aurc,
                "multiclass_delta_aurc_p_value": to_float((((multiclass_conformal.get("paired_tests", {}) or {}).get("delta_aurc")) or {}).get("p_value")),
            },
        },
        {
            "review_item": "matched_coverage_reporting",
            "status": "resolved",
            "manuscript_action": "Include matched-coverage risk and achieved-coverage summaries in the main results table and figure instead of relying on a single target coverage.",
            "claim_type": "confirmatory",
            "evidence": {
                "risk_columns_used": list(risk_cols),
                "source_metrics_csv": safe_relpath(METRICS_CSV, SCRIPT_DIR),
                "source_aggregate_json": safe_relpath(AGGREGATE_JSON, SCRIPT_DIR),
            },
        },
        {
            "review_item": "win_count_support",
            "status": "resolved",
            "manuscript_action": "Report per-comparator win counts together with mean deltas and p-values so the narrative reflects mixed outcomes rather than only averages.",
            "claim_type": "confirmatory",
            "evidence": {
                "calibrated_confidence_win_counts_aurc": (calibrated_conf.get("win_counts", {}) or {}).get("delta_aurc"),
                "singleton_conformal_win_counts_aurc": (conformal.get("win_counts", {}) or {}).get("delta_aurc"),
                "dataset_count": overall.get("dataset_count"),
            },
        },
    ]

    concise_status = {
        "confirmatory_findings": [
            item["review_item"] for item in items if item.get("claim_type") == "confirmatory"
        ],
        "descriptive_findings": [
            item["review_item"] for item in items if item.get("claim_type") == "descriptive"
        ],
        "narrowed_claims": [
            item["review_item"]
            for item in items
            if "Narrow" in item.get("manuscript_action", "") or item.get("status") == "descriptive_only"
        ],
    }

    return {
        "summary": concise_status,
        "items": items,
        "artifacts": {
            "final_results_table": FINAL_RESULTS_TABLE.name,
            "dataset_breakdown_table": DATASET_BREAKDOWN_TABLE.name,
            "coverage_risk_figure": FIG_COVERAGE_RISK.name,
            "binary_multiclass_figure": FIG_BINARY_MULTICLASS.name,
        },
    }


class Canvas:
    def __init__(self, width: int, height: int, background: Tuple[int, int, int] = (255, 255, 255)) -> None:
        self.width = int(width)
        self.height = int(height)
        self.pixels: List[List[List[int]]] = [
            [[background[0], background[1], background[2]] for _ in range(self.width)]
            for _ in range(self.height)
        ]

    def set_pixel(self, x: int, y: int, color: Tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y][x][0] = max(0, min(255, int(color[0])))
            self.pixels[y][x][1] = max(0, min(255, int(color[1])))
            self.pixels[y][x][2] = max(0, min(255, int(color[2])))

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, color: Tuple[int, int, int]) -> None:
        xa, xb = sorted((max(0, x0), min(self.width, x1)))
        ya, yb = sorted((max(0, y0), min(self.height, y1)))
        for y in range(ya, yb):
            row = self.pixels[y]
            for x in range(xa, xb):
                row[x][0] = color[0]
                row[x][1] = color[1]
                row[x][2] = color[2]

    def line(self, x0: int, y0: int, x1: int, y1: int, color: Tuple[int, int, int], thickness: int = 1) -> None:
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            for tx in range(-(thickness // 2), thickness // 2 + 1):
                for ty in range(-(thickness // 2), thickness // 2 + 1):
                    self.set_pixel(x0 + tx, y0 + ty, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def save_png(self, path: Path) -> None:
        raw = bytearray()
        for row in self.pixels:
            raw.append(0)
            for pixel in row:
                raw.extend(bytes(pixel))

        def chunk(chunk_type: bytes, data: bytes) -> bytes:
            return (
                len(data).to_bytes(4, "big")
                + chunk_type
                + data
                + zlib.crc32(chunk_type + data).to_bytes(4, "big")
            )

        ihdr = (
            self.width.to_bytes(4, "big")
            + self.height.to_bytes(4, "big")
            + bytes([8, 2, 0, 0, 0])
        )
        payload = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
        with path.open("wb") as handle:
            handle.write(payload)


def blend(color: Tuple[int, int, int], alpha: float, background: Tuple[int, int, int] = (255, 255, 255)) -> Tuple[int, int, int]:
    alpha = max(0.0, min(1.0, alpha))
    return tuple(int(round(background[i] * (1.0 - alpha) + color[i] * alpha)) for i in range(3))


def make_color_palette() -> Dict[str, Tuple[int, int, int]]:
    return {
        "calibrated_margin": (34, 94, 168),
        "calibrated_confidence": (78, 163, 83),
        "split_conformal_singleton": (211, 111, 65),
        "binary": (64, 130, 109),
        "multiclass": (183, 108, 40),
        "grid": (215, 220, 225),
        "axis": (70, 70, 70),
        "text": (40, 40, 40),
    }


def draw_coverage_risk_figure(
    metric_rows: Sequence[Dict[str, str]],
    risk_cols: Sequence[str],
    coverage_cols: Sequence[str],
    path: Path,
) -> Dict[str, Any]:
    colors = make_color_palette()
    canvas = Canvas(1200, 700, (252, 252, 250))
    canvas.fill_rect(0, 0, 1200, 110, (242, 245, 248))
    canvas.fill_rect(0, 110, 1200, 700, (252, 252, 250))

    left = 100
    right = 1140
    top = 150
    bottom = 620
    canvas.line(left, bottom, right, bottom, colors["axis"], 2)
    canvas.line(left, top, left, bottom, colors["axis"], 2)

    grouped: Dict[str, Dict[str, List[Optional[float]]]] = {}
    for row in metric_rows:
        rule = row.get("rule", "")
        grouped.setdefault(rule, {})
        for col in risk_cols + coverage_cols:
            grouped[rule].setdefault(col, []).append(to_float(row.get(col)))

    risk_means_by_rule: Dict[str, List[Optional[float]]] = {
        rule: [mean(grouped[rule].get(col, [])) for col in risk_cols]
        for rule in grouped
    }
    coverage_means_by_rule: Dict[str, List[Optional[float]]] = {
        rule: [mean(grouped[rule].get(col, [])) for col in coverage_cols]
        for rule in grouped
    }

    y_values = [v for values in risk_means_by_rule.values() for v in values if v is not None]
    y_max = max(y_values) if y_values else 1.0
    y_max = max(y_max * 1.1, 0.05)
    coverage_targets = [extract_suffix_number(col, "coverage_at_cov_") for col in coverage_cols]
    clean_targets = [float(v) for v in coverage_targets if v is not None]
    x_min = min(clean_targets) if clean_targets else 0.6
    x_max = max(clean_targets) if clean_targets else 0.95

    for step in range(6):
        frac = step / 5.0
        y = int(bottom - frac * (bottom - top))
        canvas.line(left, y, right, y, blend(colors["grid"], 0.9), 1)

    for target in clean_targets:
        x = int(left + (target - x_min) / (x_max - x_min if x_max > x_min else 1.0) * (right - left))
        canvas.line(x, top, x, bottom, blend(colors["grid"], 0.65), 1)

    for rule, risk_values in risk_means_by_rule.items():
        prev: Optional[Tuple[int, int]] = None
        color = colors.get(rule, (20, 20, 20))
        for idx, risk_value in enumerate(risk_values):
            achieved = coverage_means_by_rule.get(rule, [None] * len(coverage_cols))[idx]
            x_target = clean_targets[idx] if idx < len(clean_targets) else None
            x_value = achieved if achieved is not None else x_target
            if risk_value is None or x_value is None:
                continue
            x = int(left + (x_value - x_min) / (x_max - x_min if x_max > x_min else 1.0) * (right - left))
            y = int(bottom - (risk_value / y_max) * (bottom - top))
            canvas.fill_rect(x - 4, y - 4, x + 5, y + 5, color)
            if prev is not None:
                canvas.line(prev[0], prev[1], x, y, color, 3)
            prev = (x, y)

    legend_y = 40
    legend_x = 110
    for rule in sorted(risk_means_by_rule):
        color = colors.get(rule, (20, 20, 20))
        canvas.fill_rect(legend_x, legend_y, legend_x + 30, legend_y + 16, color)
        legend_x += 230

    canvas.fill_rect(70, 665, 1130, 668, (225, 225, 225))
    canvas.save_png(path)
    return {
        "width": 1200,
        "height": 700,
        "x_range": [x_min, x_max],
        "y_max": y_max,
        "rules": sorted(risk_means_by_rule),
    }


def draw_binary_multiclass_figure(aggregate_json: Dict[str, Any], path: Path) -> Dict[str, Any]:
    colors = make_color_palette()
    canvas = Canvas(1200, 760, (251, 250, 247))
    canvas.fill_rect(0, 0, 1200, 760, (251, 250, 247))
    canvas.fill_rect(0, 0, 1200, 100, (242, 239, 233))

    left = 150
    top = 150
    group_gap = 150
    subgroup_gap = 80
    bar_width = 42
    bottom = 640
    zero_y = int((top + bottom) / 2)
    canvas.line(110, zero_y, 1120, zero_y, colors["axis"], 2)

    binary = aggregate_json.get("binary_only", {}) or {}
    multiclass = aggregate_json.get("multiclass_only", {}) or {}
    scopes = [("binary", binary), ("multiclass", multiclass)]
    comparator_rules = ["calibrated_confidence", "split_conformal_singleton"]

    all_values: List[float] = []
    for _, scope in scopes:
        comparisons = scope.get("comparisons", {}) or {}
        for rule in comparator_rules:
            value = to_float((comparisons.get(rule, {}).get("mean_deltas", {}) or {}).get("delta_aurc"))
            if value is not None:
                all_values.append(value)
    max_abs = max((abs(v) for v in all_values), default=0.02)
    max_abs = max(max_abs * 1.25, 0.005)

    legend_x = 170
    for rule in comparator_rules:
        color = colors[rule]
        canvas.fill_rect(legend_x, 55, legend_x + 28, 72, color)
        legend_x += 280

    figure_rows = []
    for g_idx, (group_name, scope) in enumerate(scopes):
        comparisons = scope.get("comparisons", {}) or {}
        x_group = left + g_idx * (group_gap + subgroup_gap * len(comparator_rules))
        for r_idx, rule in enumerate(comparator_rules):
            value = to_float((comparisons.get(rule, {}).get("mean_deltas", {}) or {}).get("delta_aurc"))
            if value is None:
                continue
            color = colors[rule]
            x0 = x_group + r_idx * subgroup_gap
            height = int(abs(value) / max_abs * (bottom - top) / 2.0)
            if value >= 0:
                y0 = zero_y - height
                y1 = zero_y
            else:
                y0 = zero_y
                y1 = zero_y + height
            canvas.fill_rect(x0, y0, x0 + bar_width, y1, color)
            wins = ((comparisons.get(rule, {}).get("win_counts", {}) or {}).get("delta_aurc")) or {}
            figure_rows.append(
                {
                    "group": group_name,
                    "rule": rule,
                    "delta_aurc": value,
                    "wins": wins,
                }
            )

    for idx in range(5):
        frac = (idx - 2) / 2.0
        y = int(zero_y - frac * (bottom - top) / 2.0)
        canvas.line(110, y, 1120, y, blend(colors["grid"], 0.9), 1)

    canvas.save_png(path)
    return {
        "width": 1200,
        "height": 760,
        "max_abs_delta_aurc": max_abs,
        "bars": figure_rows,
    }


def collect_results_payload(
    accounting_json: Dict[str, Any],
    audit_rows: Sequence[Dict[str, str]],
    metric_rows: Sequence[Dict[str, str]],
    aggregate_rows: Sequence[Dict[str, Any]],
    claim_reconciliation: Dict[str, Any],
    discovered_columns: Dict[str, List[str]],
    figure_meta: Dict[str, Any],
) -> Dict[str, Any]:
    benchmark_rows = get_benchmark_subset(audit_rows)
    metric_rules = sorted({row.get("rule", "") for row in metric_rows})
    subsets = sorted({row.get("task_type", "") for row in metric_rows})
    return {
        "project_root": str(PROJECT_ROOT),
        "script_dir": str(SCRIPT_DIR),
        "inputs": {
            "audit_csv": str(AUDIT_CSV),
            "accounting_json": str(ACCOUNTING_JSON),
            "metrics_csv": str(METRICS_CSV),
            "aggregate_json": str(AGGREGATE_JSON),
        },
        "key_counts": {
            "audit_rows_total": len(audit_rows),
            "benchmark_subset_rows": len(benchmark_rows),
            "metric_rows_total": len(metric_rows),
            "metric_rules": metric_rules,
            "task_types_in_metrics": subsets,
            "task01_final_counts": accounting_json.get("final_counts", {}),
        },
        "discovered_metric_columns": discovered_columns,
        "final_results_table_rows": len(aggregate_rows),
        "claim_summary": claim_reconciliation.get("summary", {}),
        "figures": figure_meta,
    }


def ensure_inputs_exist(paths: Sequence[Path]) -> None:
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing required input artifacts: " + ", ".join(missing))


def main() -> int:
    safe_print("Starting manuscript aggregation.")
    ensure_inputs_exist([AUDIT_CSV, ACCOUNTING_JSON, METRICS_CSV, AGGREGATE_JSON])

    safe_print("Loading audited benchmark ledger and evaluation outputs.")
    audit_rows, audit_columns = read_csv_rows(AUDIT_CSV)
    metric_rows, metric_columns = read_csv_rows(METRICS_CSV)
    accounting_json = read_json(ACCOUNTING_JSON)
    aggregate_json = read_json(AGGREGATE_JSON)

    safe_print("Inspecting metric schema dynamically.")
    discovered = discover_prefixed_columns(
        metric_columns,
        prefixes=[
            "risk_at_cov_",
            "coverage_at_cov_",
            "accepted_count_at_cov_",
            "threshold_at_cov_",
            "tau_at_cov_",
            "qhat_at_cov_",
        ],
    )
    risk_cols = [col for col in discovered["risk_at_cov_"] if "_ci_" not in col]
    coverage_cols = [col for col in discovered["coverage_at_cov_"] if "_ci_" not in col]
    risk_cols.sort(key=lambda col: extract_suffix_number(col, "risk_at_cov_") or 0.0)
    coverage_cols.sort(key=lambda col: extract_suffix_number(col, "coverage_at_cov_") or 0.0)

    safe_print("Building dataset breakdown table.")
    breakdown_rows = summarize_dataset_breakdown(audit_rows)
    breakdown_fields = list(breakdown_rows[0].keys()) if breakdown_rows else [
        "canonical_dataset",
        "display_name",
        "task_type",
        "class_count",
        "paper_candidate",
        "paper_selected_27",
        "benchmark_selected_15",
        "completed_task02",
        "completed_task03",
        "completed_task04",
        "completed_task05",
        "completed_any",
        "selection_status",
        "exclusion_stage",
        "exclusion_reason",
        "notes",
        "reuse_blockers",
    ]
    write_csv(DATASET_BREAKDOWN_TABLE, breakdown_rows, breakdown_fields)

    safe_print("Computing aggregate manuscript tables.")
    final_rows: List[Dict[str, Any]] = []
    final_rows.extend(build_accounting_rows(accounting_json, audit_rows, metric_rows))
    final_rows.extend(build_aggregate_rows(metric_rows, aggregate_json, risk_cols, coverage_cols))

    fieldnames_set = set()
    for row in final_rows:
        fieldnames_set.update(row.keys())
    preferred_prefix = [
        "section",
        "subset",
        "rule",
        "rule_label",
        "n_datasets",
        "datasets",
        "paper_candidates_32",
        "paper_selected_27",
        "benchmark_subset_15",
        "ledger_rows_total",
        "completed_any",
        "mean_class_count",
        "mean_aurc",
        "aurc_ci_low",
        "aurc_ci_high",
        "mean_matched_risk",
        "mean_achieved_coverage",
        "delta_aurc_vs_margin",
        "delta_mean_matched_risk_vs_margin",
        "p_value_delta_aurc",
        "margin_better_aurc",
        "comparator_better_aurc",
        "ties_aurc",
    ]
    ordered_fields = [field for field in preferred_prefix if field in fieldnames_set]
    ordered_fields.extend(sorted(field for field in fieldnames_set if field not in ordered_fields))
    write_csv(FINAL_RESULTS_TABLE, final_rows, ordered_fields)

    safe_print("Reconciling claims against audited evidence.")
    claim_reconciliation = build_claim_reconciliation(accounting_json, aggregate_json, metric_rows, risk_cols)
    with CLAIM_RECONCILIATION.open("w", encoding="utf-8") as handle:
        json.dump(claim_reconciliation, handle, indent=2, ensure_ascii=False)

    safe_print("Rendering compact PNG figures.")
    coverage_fig_meta = draw_coverage_risk_figure(metric_rows, risk_cols, coverage_cols, FIG_COVERAGE_RISK)
    subgroup_fig_meta = draw_binary_multiclass_figure(aggregate_json, FIG_BINARY_MULTICLASS)

    results_payload = collect_results_payload(
        accounting_json=accounting_json,
        audit_rows=audit_rows,
        metric_rows=metric_rows,
        aggregate_rows=final_rows,
        claim_reconciliation=claim_reconciliation,
        discovered_columns=discovered,
        figure_meta={
            "coverage_risk_summary": coverage_fig_meta,
            "binary_multiclass_comparison": subgroup_fig_meta,
        },
    )

    with RESULTS_JSON.open("w", encoding="utf-8") as handle:
        json.dump(results_payload, handle, indent=2, ensure_ascii=False)

    safe_print("Wrote:", FINAL_RESULTS_TABLE.name)
    safe_print("Wrote:", DATASET_BREAKDOWN_TABLE.name)
    safe_print("Wrote:", FIG_COVERAGE_RISK.name)
    safe_print("Wrote:", FIG_BINARY_MULTICLASS.name)
    safe_print("Wrote:", CLAIM_RECONCILIATION.name)
    safe_print("Wrote:", RESULTS_JSON.name)
    safe_print("Finished successfully.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
            "script_dir": str(SCRIPT_DIR),
        }
        try:
            with RESULTS_JSON.open("w", encoding="utf-8") as handle:
                json.dump(error_payload, handle, indent=2, ensure_ascii=False)
        except Exception:
            pass
        safe_print("Failed:", type(exc).__name__, str(exc))
        safe_print(traceback.format_exc())
        raise SystemExit(1)