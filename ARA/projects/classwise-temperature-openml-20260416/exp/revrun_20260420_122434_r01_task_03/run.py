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
from datetime import datetime, timezone
from pathlib import Path


_PRINT_OK = True


def safe_print(*args, **kwargs):
    global _PRINT_OK
    if not _PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_OK = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK01_ROOT = EXP_ROOT / "revrun_20260420_122434_r01_task_01"
TASK02_ROOT = EXP_ROOT / "revrun_20260420_122434_r01_task_02"

RESULTS_PATH = ROOT / "results.json"
RESEARCH_SEED_PATH = ROOT / "research_seed.json"

METHOD_ORDER = [
    "raw_confidence",
    "global_temperature_scaling",
    "classwise_temperature_scaling",
    "shrinkage_classwise_scaling",
    "frequency_aware_shrinkage",
    "vector_scaling",
]

METHOD_LABELS = {
    "raw_confidence": "Raw confidence",
    "global_temperature_scaling": "Global temperature",
    "classwise_temperature_scaling": "Classwise temperature",
    "shrinkage_classwise_scaling": "Shrinkage classwise",
    "frequency_aware_shrinkage": "Frequency-aware shrinkage",
    "vector_scaling": "Vector scaling",
}

COLORS = {
    "raw_confidence": (30, 30, 30),
    "global_temperature_scaling": (31, 119, 180),
    "classwise_temperature_scaling": (255, 127, 14),
    "shrinkage_classwise_scaling": (44, 160, 44),
    "frequency_aware_shrinkage": (214, 39, 40),
    "vector_scaling": (148, 103, 189),
}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def json_default(obj):
    if isinstance(obj, Path):
        return str(obj)
    return obj


def write_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, default=json_default) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv_rows(path):
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path, rows, fieldnames=None):
    rows = list(rows)
    if fieldnames is None:
        fieldnames = []
        seen = set()
        for row in rows:
            for key in row:
                if key not in seen:
                    seen.add(key)
                    fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def latex_escape(text):
    value = "" if text is None else str(text)
    mapping = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(mapping.get(ch, ch) for ch in value)


def write_latex_table(path, headers, rows, column_spec=None, caption=None, label=None):
    if column_spec is None:
        column_spec = "l" * len(headers)
    lines = []
    lines.append(r"\begin{table}[t]")
    lines.append(r"\centering")
    if caption:
        lines.append(r"\caption{" + latex_escape(caption) + "}")
    if label:
        lines.append(r"\label{" + latex_escape(label) + "}")
    lines.append(r"\begin{tabular}{" + column_spec + "}")
    lines.append(r"\hline")
    lines.append(" & ".join(latex_escape(h) for h in headers) + r" \\")
    lines.append(r"\hline")
    for row in rows:
        lines.append(" & ".join(latex_escape(cell) for cell in row) + r" \\")
    lines.append(r"\hline")
    lines.append(r"\end{tabular}")
    lines.append(r"\end{table}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def to_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def to_int(value):
    number = to_float(value)
    if number is None:
        return None
    return int(round(number))


def as_bool(value):
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no", ""}:
        return False
    return False


def mean(values):
    vals = [v for v in values if v is not None and math.isfinite(v)]
    if not vals:
        return None
    return sum(vals) / len(vals)


def stdev(values):
    vals = [v for v in values if v is not None and math.isfinite(v)]
    if len(vals) < 2:
        return 0.0
    return statistics.stdev(vals)


def percentile(sorted_values, p):
    if not sorted_values:
        return None
    if p <= 0:
        return sorted_values[0]
    if p >= 1:
        return sorted_values[-1]
    pos = (len(sorted_values) - 1) * p
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac


def ci_from_values(values):
    vals = sorted(v for v in values if v is not None and math.isfinite(v))
    if not vals:
        return (None, None)
    return percentile(vals, 0.025), percentile(vals, 0.975)


def fmt(value, digits=4):
    if value is None or not math.isfinite(value):
        return ""
    return f"{value:.{digits}f}"


def fmt_delta(value, digits=4):
    if value is None or not math.isfinite(value):
        return ""
    return f"{value:+.{digits}f}"


def fmt_ci(lo, hi, digits=4):
    if lo is None or hi is None:
        return ""
    return f"[{lo:.{digits}f}, {hi:.{digits}f}]"


def method_sort_key(method):
    if method in METHOD_ORDER:
        return METHOD_ORDER.index(method)
    return len(METHOD_ORDER), method


def discover_metric_columns(rows, prefixes):
    cols = set()
    for row in rows:
        cols.update(row.keys())
    discovered = {}
    for prefix in prefixes:
        matching = [col for col in cols if col.startswith(prefix)]
        matching.sort(key=lambda x: (len(x), x))
        discovered[prefix] = matching
    return discovered


def load_inputs():
    inputs = {
        "per_method_metrics": TASK01_ROOT / "tables" / "per_method_metrics.csv",
        "protocol_audit_csv": TASK01_ROOT / "tables" / "protocol_audit.csv",
        "protocol_audit_json": TASK01_ROOT / "tables" / "protocol_audit.json",
        "task01_results": TASK01_ROOT / "results.json",
        "aggregate_method_metrics": TASK02_ROOT / "aggregate_method_metrics.csv",
        "per_unit_method_metrics": TASK02_ROOT / "per_unit_method_metrics.csv",
        "paired_method_deltas": TASK02_ROOT / "paired_method_deltas.csv",
        "risk_coverage_curves": TASK02_ROOT / "risk_coverage_curves.csv",
        "benchmark_audit": TASK02_ROOT / "benchmark_audit.csv",
        "benchmark_audit_summary": TASK02_ROOT / "benchmark_audit_summary.csv",
        "exclusion_sensitivity": TASK02_ROOT / "exclusion_sensitivity.csv",
        "leave_group_out_sensitivity": TASK02_ROOT / "leave_group_out_sensitivity.csv",
        "task02_results": TASK02_ROOT / "results.json",
    }
    missing = [str(path) for path in inputs.values() if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing required inputs: " + ", ".join(missing))
    return inputs


def enrich_per_method_rows(rows):
    enriched = []
    for row in rows:
        out = dict(row)
        out["test_nll_f"] = to_float(row.get("test_nll"))
        out["test_aurc_f"] = to_float(row.get("test_aurc"))
        out["test_accuracy_f"] = to_float(row.get("test_accuracy"))
        out["test_ece_15_f"] = to_float(row.get("test_ece_15"))
        out["test_brier_f"] = to_float(row.get("test_brier"))
        out["calib_nll_f"] = to_float(row.get("calib_nll"))
        out["seed_i"] = to_int(row.get("seed"))
        enriched.append(out)
    return enriched


def aggregate_per_unit(per_unit_rows):
    by_method = {}
    for row in per_unit_rows:
        method = row["method"]
        entry = by_method.setdefault(method, {"nll": [], "aurc": [], "acc": [], "ece": [], "brier": []})
        entry["nll"].append(to_float(row.get("test_nll")))
        entry["aurc"].append(to_float(row.get("test_aurc")))
        entry["acc"].append(to_float(row.get("test_accuracy")))
        entry["ece"].append(to_float(row.get("test_ece_15")))
        entry["brier"].append(to_float(row.get("test_brier")))
    summary = {}
    for method, metrics in by_method.items():
        nll_ci = ci_from_values(sorted(v for v in metrics["nll"] if v is not None))
        aurc_ci = ci_from_values(sorted(v for v in metrics["aurc"] if v is not None))
        summary[method] = {
            "n_units": len(metrics["nll"]),
            "mean_test_nll": mean(metrics["nll"]),
            "mean_test_aurc": mean(metrics["aurc"]),
            "mean_test_accuracy": mean(metrics["acc"]),
            "mean_test_ece_15": mean(metrics["ece"]),
            "mean_test_brier": mean(metrics["brier"]),
            "test_nll_ci_low": nll_ci[0],
            "test_nll_ci_high": nll_ci[1],
            "test_aurc_ci_low": aurc_ci[0],
            "test_aurc_ci_high": aurc_ci[1],
        }
    return summary


def build_main_table(aggregate_rows, per_unit_summary, paired_rows):
    paired_lookup = {}
    for row in paired_rows:
        metric = row.get("metric")
        key = (metric, row.get("method_a"), row.get("method_b"))
        paired_lookup[key] = row
    main_rows = []
    ordered = sorted(
        aggregate_rows,
        key=lambda row: (to_float(row.get("mean_test_aurc")) if to_float(row.get("mean_test_aurc")) is not None else float("inf"))
    )
    aurc_ranks = {row["method"]: idx + 1 for idx, row in enumerate(ordered)}
    nll_ordered = sorted(
        aggregate_rows,
        key=lambda row: (to_float(row.get("mean_test_nll")) if to_float(row.get("mean_test_nll")) is not None else float("inf"))
    )
    nll_ranks = {row["method"]: idx + 1 for idx, row in enumerate(nll_ordered)}
    for method in sorted([row["method"] for row in aggregate_rows], key=method_sort_key):
        row = next(item for item in aggregate_rows if item["method"] == method)
        summary = per_unit_summary.get(method, {})
        delta_vs_raw_aurc = None
        delta_vs_raw_nll = None
        aurc_ci = ""
        nll_ci = ""
        if method != "raw_confidence":
            aurc_pair = paired_lookup.get(("test_aurc", method, "raw_confidence"))
            nll_pair = paired_lookup.get(("test_nll", method, "raw_confidence"))
            if aurc_pair:
                delta_vs_raw_aurc = to_float(aurc_pair.get("mean_delta_a_minus_b"))
            if nll_pair:
                delta_vs_raw_nll = to_float(nll_pair.get("mean_delta_a_minus_b"))
        if summary:
            aurc_ci = fmt_ci(summary.get("test_aurc_ci_low"), summary.get("test_aurc_ci_high"))
            nll_ci = fmt_ci(summary.get("test_nll_ci_low"), summary.get("test_nll_ci_high"))
        main_rows.append({
            "method": method,
            "label": METHOD_LABELS.get(method, method),
            "n_units": row.get("n_units", summary.get("n_units")),
            "mean_test_aurc": to_float(row.get("mean_test_aurc")),
            "aurc_rank": aurc_ranks.get(method),
            "aurc_95pct_interval": aurc_ci,
            "delta_aurc_vs_raw": delta_vs_raw_aurc,
            "mean_test_nll": to_float(row.get("mean_test_nll")),
            "nll_rank": nll_ranks.get(method),
            "nll_95pct_interval": nll_ci,
            "delta_nll_vs_raw": delta_vs_raw_nll,
            "mean_test_accuracy": to_float(row.get("mean_test_accuracy")),
            "mean_test_ece_15": to_float(row.get("mean_test_ece_15")),
            "mean_test_brier": to_float(row.get("mean_test_brier")),
        })
    return main_rows


def build_appendix_table(per_method_rows, protocol_rows):
    protocol_by_run = {row["run_name"]: row for row in protocol_rows}
    appendix_rows = []
    for row in per_method_rows:
        protocol = protocol_by_run.get(row["run_name"], {})
        appendix_rows.append({
            "dataset_slug": row.get("dataset_slug", ""),
            "model_name": row.get("model_name", ""),
            "seed": row.get("seed", ""),
            "run_name": row.get("run_name", ""),
            "method": row.get("method", ""),
            "method_label": METHOD_LABELS.get(row.get("method", ""), row.get("method", "")),
            "test_accuracy": row.get("test_accuracy_f"),
            "test_nll": row.get("test_nll_f"),
            "test_ece_15": row.get("test_ece_15_f"),
            "test_brier": row.get("test_brier_f"),
            "test_aurc": row.get("test_aurc_f"),
            "calib_nll": row.get("calib_nll_f"),
            "input_kind": row.get("input_kind", ""),
            "selection_rule": row.get("selection_rule", ""),
            "lambda": row.get("lambda", ""),
            "weighting_scheme": row.get("weighting_scheme", ""),
            "leakage_free_protocol": protocol.get("leakage_free_protocol", ""),
            "n_classes_used": protocol.get("n_classes_used", ""),
        })
    appendix_rows.sort(key=lambda row: (row["dataset_slug"], row["model_name"], str(row["seed"]), method_sort_key(row["method"])))
    return appendix_rows


def build_benchmark_table(benchmark_rows, summary_rows):
    counts = {
        "candidate_units": len(benchmark_rows),
        "retained_units": sum(1 for row in benchmark_rows if row.get("status") == "retained" or as_bool(row.get("retained"))),
        "dropped_units": sum(1 for row in benchmark_rows if row.get("status") == "dropped" or not as_bool(row.get("retained"))),
    }
    detail_rows = []
    for row in summary_rows:
        detail_rows.append({
            "status": row.get("status", ""),
            "model_name": row.get("model_name", ""),
            "failure_mode": row.get("failure_mode", ""),
            "count": to_int(row.get("count")) or 0,
        })
    detail_rows.sort(key=lambda row: (row["status"], row["model_name"], row["failure_mode"]))
    return counts, detail_rows


def build_robustness_series(paired_rows):
    series = []
    target_methods = [
        "global_temperature_scaling",
        "classwise_temperature_scaling",
        "shrinkage_classwise_scaling",
        "frequency_aware_shrinkage",
        "vector_scaling",
    ]
    for metric in ("test_aurc", "test_nll"):
        for method in target_methods:
            match = None
            for row in paired_rows:
                if row.get("metric") == metric and row.get("method_a") == method and row.get("method_b") == "raw_confidence":
                    match = row
                    break
                if row.get("metric") == metric and row.get("method_a") == "raw_confidence" and row.get("method_b") == method:
                    match = dict(row)
                    for key in ("mean_delta_a_minus_b", "t_ci_low", "t_ci_high", "bootstrap_mean", "bootstrap_ci_low", "bootstrap_ci_high"):
                        val = to_float(match.get(key))
                        if val is not None:
                            match[key] = -val
                    a = match.get("method_a")
                    match["method_a"] = match.get("method_b")
                    match["method_b"] = a
                    break
            if not match:
                continue
            series.append({
                "metric": metric,
                "method": method,
                "mean_delta": to_float(match.get("mean_delta_a_minus_b")),
                "ci_low": to_float(match.get("bootstrap_ci_low")) if to_float(match.get("bootstrap_ci_low")) is not None else to_float(match.get("t_ci_low")),
                "ci_high": to_float(match.get("bootstrap_ci_high")) if to_float(match.get("bootstrap_ci_high")) is not None else to_float(match.get("t_ci_high")),
                "sign_test_p": to_float(match.get("sign_test_p")),
            })
    return series


def build_risk_coverage_summary(curve_rows):
    grouped = {}
    for row in curve_rows:
        key = (row.get("method"), row.get("coverage"))
        grouped.setdefault(key, []).append(to_float(row.get("risk")))
    summary = []
    coverage_values = sorted({to_float(row.get("coverage")) for row in curve_rows if to_float(row.get("coverage")) is not None})
    if len(coverage_values) > 40:
        sampled = []
        for target in (0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 1.0):
            nearest = min(coverage_values, key=lambda x: abs(x - target))
            if nearest not in sampled:
                sampled.append(nearest)
        coverage_values = sorted(sampled)
    for method in sorted({row.get("method") for row in curve_rows}, key=method_sort_key):
        for cov in coverage_values:
            risks = grouped.get((method, str(cov)))
            if not risks:
                risks = []
                for row in curve_rows:
                    if row.get("method") == method:
                        coverage = to_float(row.get("coverage"))
                        if coverage is not None and abs(coverage - cov) < 1e-12:
                            risks.append(to_float(row.get("risk")))
            risks = [r for r in risks if r is not None]
            if not risks:
                continue
            lo, hi = ci_from_values(sorted(risks))
            summary.append({
                "method": method,
                "coverage": cov,
                "mean_risk": mean(risks),
                "risk_ci_low": lo,
                "risk_ci_high": hi,
                "n_units": len(risks),
            })
    return summary


def make_claim_summary(main_table, exclusion_rows, leave_group_rows, benchmark_counts, task01_results, task02_results, output_paths):
    by_method = {row["method"]: row for row in main_table}
    raw = by_method.get("raw_confidence", {})
    vector = by_method.get("vector_scaling", {})
    shrink = by_method.get("shrinkage_classwise_scaling", {})
    freq = by_method.get("frequency_aware_shrinkage", {})

    overturning_pairs = []
    for row in exclusion_rows:
        if as_bool(row.get("ranking_overturned_in_pessimistic_case")):
            overturning_pairs.append({
                "metric": row.get("metric"),
                "method_a": row.get("method_a"),
                "method_b": row.get("method_b"),
            })

    lgo_best_aurc = [row.get("best_method_by_aurc") for row in leave_group_rows if row.get("metric") == "test_aurc"]
    raw_lgo_wins = sum(1 for method in lgo_best_aurc if method == "raw_confidence")

    claims = [
        {
            "claim_id": "headline_shrinkage_beats_standard_baselines",
            "classification": "unsupported",
            "claim_type": "confirmatory",
            "status": "unsupported",
            "evidence": {
                "raw_mean_test_aurc": raw.get("mean_test_aurc"),
                "shrinkage_mean_test_aurc": shrink.get("mean_test_aurc"),
                "frequency_aware_mean_test_aurc": freq.get("mean_test_aurc"),
                "raw_mean_test_nll": raw.get("mean_test_nll"),
                "shrinkage_mean_test_nll": shrink.get("mean_test_nll"),
                "frequency_aware_mean_test_nll": freq.get("mean_test_nll"),
                "main_table_path": str(output_paths["main_csv"]),
                "robustness_figure_path": str(output_paths["robustness_png"]),
            },
            "recommended_claim_language": "Across the retained benchmark slice, shrinkage-based classwise recalibration did not outperform raw confidence on the primary aggregate AURC or NLL summaries, so we present these methods as descriptive variants rather than stronger replacements.",
        },
        {
            "claim_id": "stronger_baseline_does_not_restore_original_headline",
            "classification": "supported",
            "claim_type": "confirmatory",
            "status": "supported",
            "evidence": {
                "vector_mean_test_aurc": vector.get("mean_test_aurc"),
                "vector_mean_test_nll": vector.get("mean_test_nll"),
                "raw_mean_test_aurc": raw.get("mean_test_aurc"),
                "raw_mean_test_nll": raw.get("mean_test_nll"),
                "main_table_path": str(output_paths["main_csv"]),
                "robustness_figure_path": str(output_paths["robustness_png"]),
            },
            "recommended_claim_language": "Adding the stronger vector-scaling baseline does not recover the original headline: raw confidence remains best on mean retained-set AURC and NLL, while vector scaling is only partially competitive.",
        },
        {
            "claim_id": "robustness_and_selection_limit_generality",
            "classification": "supported",
            "claim_type": "confirmatory",
            "status": "supported",
            "evidence": {
                "candidate_units": benchmark_counts["candidate_units"],
                "retained_units": benchmark_counts["retained_units"],
                "dropped_units": benchmark_counts["dropped_units"],
                "overturning_pairs": overturning_pairs,
                "benchmark_table_path": str(output_paths["benchmark_csv"]),
                "claim_summary_path": str(output_paths["claims_json"]),
            },
            "recommended_claim_language": "The retained-set rankings should be interpreted cautiously because only 19 of 60 candidate dataset-model units survived the audit, and pessimistic dropped-unit sensitivity can overturn several pairwise ordering claims.",
        },
        {
            "claim_id": "raw_confidence_is_the_most_stable_descriptive_winner_on_retained_units",
            "classification": "supported",
            "claim_type": "descriptive",
            "status": "supported",
            "evidence": {
                "leave_group_out_raw_aurc_wins": raw_lgo_wins,
                "leave_group_out_total": len(lgo_best_aurc),
                "task01_summary": task01_results.get("aggregate_method_summary", []),
                "task02_ranking": task02_results.get("aggregate_ranking", {}),
            },
            "recommended_claim_language": "Descriptively, raw confidence is the most stable retained-set winner across aggregate summaries and most leave-one-group-out AURC checks.",
        },
        {
            "claim_id": "shrinkage_methods_remain_useful_ablation_points",
            "classification": "mixed",
            "claim_type": "descriptive",
            "status": "mixed",
            "evidence": {
                "shrinkage_mean_test_aurc": shrink.get("mean_test_aurc"),
                "frequency_aware_mean_test_aurc": freq.get("mean_test_aurc"),
                "raw_mean_test_aurc": raw.get("mean_test_aurc"),
                "task01_protocol_summary": task01_results.get("sanity_check_summary", {}),
                "appendix_table_path": str(output_paths["appendix_csv"]),
            },
            "recommended_claim_language": "Shrinkage and frequency-aware variants remain useful ablations because they are leakage-free and often close to global temperature scaling, but the retained benchmark evidence supports only descriptive comparison rather than efficacy claims.",
        },
    ]

    blocker_map = {
        "main_table_with_shrinkage_and_frequency_aware_methods": str(output_paths["main_csv"]),
        "appendix_per_dataset_model_table_all_methods": str(output_paths["appendix_csv"]),
        "robustness_figure_with_intervals": str(output_paths["robustness_png"]),
        "benchmark_accounting_figure_or_table": str(output_paths["benchmark_csv"]),
        "claim_reframing_summary": str(output_paths["claims_json"]),
    }
    return {"claims": claims, "reviewer_blockers": blocker_map}


class Canvas:
    def __init__(self, width, height, background=(255, 255, 255)):
        self.width = int(width)
        self.height = int(height)
        self.pixels = bytearray(self.width * self.height * 3)
        self.fill_rect(0, 0, self.width, self.height, background)

    def set_pixel(self, x, y, color):
        x = int(round(x))
        y = int(round(y))
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return
        idx = (y * self.width + x) * 3
        self.pixels[idx:idx + 3] = bytes(color)

    def fill_rect(self, x0, y0, x1, y1, color):
        x0 = max(0, min(self.width, int(round(x0))))
        x1 = max(0, min(self.width, int(round(x1))))
        y0 = max(0, min(self.height, int(round(y0))))
        y1 = max(0, min(self.height, int(round(y1))))
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        for y in range(y0, y1):
            row_start = (y * self.width + x0) * 3
            row_end = (y * self.width + x1) * 3
            self.pixels[row_start:row_end] = bytes(color) * (x1 - x0)

    def line(self, x0, y0, x1, y1, color, thickness=1):
        dx = x1 - x0
        dy = y1 - y0
        steps = int(max(abs(dx), abs(dy))) + 1
        if steps <= 0:
            self.set_pixel(x0, y0, color)
            return
        radius = max(0, int(thickness // 2))
        for i in range(steps + 1):
            t = i / steps
            x = x0 + dx * t
            y = y0 + dy * t
            for ox in range(-radius, radius + 1):
                for oy in range(-radius, radius + 1):
                    self.set_pixel(x + ox, y + oy, color)

    def circle(self, cx, cy, radius, color):
        r = int(max(1, round(radius)))
        for y in range(-r, r + 1):
            for x in range(-r, r + 1):
                if x * x + y * y <= r * r:
                    self.set_pixel(cx + x, cy + y, color)

    def save_png(self, path):
        def chunk(tag, data):
            return (
                len(data).to_bytes(4, "big")
                + tag
                + data
                + zlib.crc32(tag + data).to_bytes(4, "big")
            )

        raw = bytearray()
        for y in range(self.height):
            raw.append(0)
            start = y * self.width * 3
            raw.extend(self.pixels[start:start + self.width * 3])
        png = bytearray()
        png.extend(b"\x89PNG\r\n\x1a\n")
        png.extend(chunk(b"IHDR", self.width.to_bytes(4, "big") + self.height.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])))
        png.extend(chunk(b"IDAT", zlib.compress(bytes(raw), level=9)))
        png.extend(chunk(b"IEND", b""))
        path.write_bytes(bytes(png))


def write_simple_pdf(path, lines):
    escaped = []
    y = 800
    for line in lines:
        safe = str(line).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        escaped.append(f"BT /F1 11 Tf 50 {y} Td ({safe}) Tj ET")
        y -= 16
    content = "\n".join(escaped).encode("latin-1", errors="replace")
    objects = []
    objects.append(b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n")
    objects.append(b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n")
    objects.append(b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>endobj\n")
    objects.append(b"4 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n")
    objects.append(f"5 0 obj<< /Length {len(content)} >>stream\n".encode("latin-1") + content + b"\nendstream endobj\n")
    body = bytearray(b"%PDF-1.4\n")
    xrefs = [0]
    for obj in objects:
        xrefs.append(len(body))
        body.extend(obj)
    xref_start = len(body)
    body.extend(f"xref\n0 {len(xrefs)}\n".encode("latin-1"))
    body.extend(b"0000000000 65535 f \n")
    for pos in xrefs[1:]:
        body.extend(f"{pos:010d} 00000 n \n".encode("latin-1"))
    body.extend(f"trailer<< /Size {len(xrefs)} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF\n".encode("latin-1"))
    path.write_bytes(bytes(body))


def draw_robustness_png(path, series):
    width, height = 1400, 900
    canvas = Canvas(width, height, background=(252, 251, 247))
    panels = {
        "test_aurc": (90, 80, 670, 820),
        "test_nll": (730, 80, 1310, 820),
    }
    for metric, (x0, y0, x1, y1) in panels.items():
        panel_rows = [row for row in series if row["metric"] == metric]
        values = [row["ci_low"] for row in panel_rows if row["ci_low"] is not None] + [row["ci_high"] for row in panel_rows if row["ci_high"] is not None] + [0.0]
        min_v = min(values) if values else -1.0
        max_v = max(values) if values else 1.0
        span = max(max_v - min_v, 1e-6)
        padding = 0.08 * span
        min_v -= padding
        max_v += padding
        canvas.fill_rect(x0, y0, x1, y1, (248, 246, 238))
        canvas.line(x0 + 120, y0 + 40, x0 + 120, y1 - 40, (90, 90, 90), thickness=2)
        zero_x = x0 + 120 + (0.0 - min_v) / (max_v - min_v) * (x1 - x0 - 170)
        canvas.line(zero_x, y0 + 20, zero_x, y1 - 20, (180, 180, 180), thickness=2)
        row_gap = (y1 - y0 - 80) / max(1, len(panel_rows))
        for idx, row in enumerate(sorted(panel_rows, key=lambda r: method_sort_key(r["method"]))):
            cy = y0 + 50 + idx * row_gap + row_gap / 2
            lo = row["ci_low"] if row["ci_low"] is not None else row["mean_delta"]
            hi = row["ci_high"] if row["ci_high"] is not None else row["mean_delta"]
            mean_delta = row["mean_delta"] if row["mean_delta"] is not None else 0.0
            plot_width = x1 - x0 - 170
            def scale(val):
                return x0 + 120 + (val - min_v) / (max_v - min_v) * plot_width
            sx_lo = scale(lo)
            sx_hi = scale(hi)
            sx_mean = scale(mean_delta)
            color = COLORS.get(row["method"], (60, 60, 60))
            canvas.line(sx_lo, cy, sx_hi, cy, color, thickness=4)
            canvas.line(sx_lo, cy - 7, sx_lo, cy + 7, color, thickness=2)
            canvas.line(sx_hi, cy - 7, sx_hi, cy + 7, color, thickness=2)
            canvas.circle(sx_mean, cy, 6, color)
        for t in range(6):
            value = min_v + t * (max_v - min_v) / 5.0
            tx = x0 + 120 + t * (x1 - x0 - 170) / 5.0
            canvas.line(tx, y1 - 40, tx, y1 - 34, (90, 90, 90), thickness=2)
        canvas.line(x0 + 120, y1 - 40, x1 - 50, y1 - 40, (90, 90, 90), thickness=2)
    canvas.save_png(path)


def draw_benchmark_png(path, counts, detail_rows):
    width, height = 1200, 800
    canvas = Canvas(width, height, background=(250, 248, 244))
    canvas.fill_rect(70, 80, 1130, 720, (245, 241, 233))
    total = max(1, counts["candidate_units"])
    bars = [
        ("Retained", counts["retained_units"], (44, 160, 44)),
        ("Dropped", counts["dropped_units"], (214, 39, 40)),
    ]
    x = 180
    bar_width = 180
    baseline = 620
    max_h = 420
    for label, value, color in bars:
        height_px = int(max_h * value / total)
        canvas.fill_rect(x, baseline - height_px, x + bar_width, baseline, color)
        x += 280
    failure_rows = [row for row in detail_rows if row["status"] == "dropped"]
    start_x = 680
    local_total = max([row["count"] for row in failure_rows] + [1])
    for idx, row in enumerate(failure_rows[:4]):
        bw = 100
        gap = 40
        x0 = start_x + idx * (bw + gap)
        h = int(max_h * row["count"] / local_total)
        canvas.fill_rect(x0, baseline - h, x0 + bw, baseline, (120, 120, 120))
    canvas.save_png(path)


def build_output_tables(main_table, appendix_table, robustness_summary, benchmark_detail, claim_summary):
    main_csv = ROOT / "main_quantitative_summary.csv"
    main_tex = ROOT / "main_quantitative_summary.tex"
    appendix_csv = ROOT / "appendix_per_dataset_model_results.csv"
    appendix_tex = ROOT / "appendix_per_dataset_model_results.tex"
    robustness_csv = ROOT / "robustness_summary.csv"
    robustness_tex = ROOT / "robustness_summary.tex"
    benchmark_csv = ROOT / "benchmark_accounting.csv"
    benchmark_tex = ROOT / "benchmark_accounting.tex"
    claims_json = ROOT / "claim_summary.json"

    write_csv(
        main_csv,
        [
            {
                "method": row["method"],
                "method_label": row["label"],
                "n_units": row["n_units"],
                "mean_test_aurc": fmt(row["mean_test_aurc"]),
                "aurc_rank": row["aurc_rank"],
                "aurc_95pct_interval": row["aurc_95pct_interval"],
                "delta_aurc_vs_raw": fmt_delta(row["delta_aurc_vs_raw"]),
                "mean_test_nll": fmt(row["mean_test_nll"]),
                "nll_rank": row["nll_rank"],
                "nll_95pct_interval": row["nll_95pct_interval"],
                "delta_nll_vs_raw": fmt_delta(row["delta_nll_vs_raw"]),
                "mean_test_accuracy": fmt(row["mean_test_accuracy"]),
                "mean_test_ece_15": fmt(row["mean_test_ece_15"]),
                "mean_test_brier": fmt(row["mean_test_brier"]),
            }
            for row in main_table
        ],
    )
    write_latex_table(
        main_tex,
        headers=["Method", "n", "AURC", "AURC rank", "Delta vs raw", "NLL", "NLL rank", "Delta vs raw", "Accuracy", "ECE"],
        rows=[
            [
                row["label"],
                str(row["n_units"]),
                f"{fmt(row['mean_test_aurc'])} {row['aurc_95pct_interval']}",
                str(row["aurc_rank"]),
                fmt_delta(row["delta_aurc_vs_raw"]),
                f"{fmt(row['mean_test_nll'])} {row['nll_95pct_interval']}",
                str(row["nll_rank"]),
                fmt_delta(row["delta_nll_vs_raw"]),
                fmt(row["mean_test_accuracy"]),
                fmt(row["mean_test_ece_15"]),
            ]
            for row in main_table
        ],
        column_spec="lrrrrrrrrr",
        caption="Main quantitative summary over retained benchmark units.",
        label="tab:main-quantitative-summary",
    )

    write_csv(
        appendix_csv,
        [
            {
                "dataset_slug": row["dataset_slug"],
                "model_name": row["model_name"],
                "seed": row["seed"],
                "method": row["method"],
                "method_label": row["method_label"],
                "test_accuracy": fmt(row["test_accuracy"]),
                "test_nll": fmt(row["test_nll"]),
                "test_ece_15": fmt(row["test_ece_15"]),
                "test_brier": fmt(row["test_brier"]),
                "test_aurc": fmt(row["test_aurc"]),
                "calib_nll": fmt(row["calib_nll"]),
                "input_kind": row["input_kind"],
                "selection_rule": row["selection_rule"],
                "lambda": row["lambda"],
                "weighting_scheme": row["weighting_scheme"],
                "n_classes_used": row["n_classes_used"],
            }
            for row in appendix_table
        ],
    )
    appendix_preview = appendix_table[:40]
    write_latex_table(
        appendix_tex,
        headers=["Dataset", "Model", "Seed", "Method", "AURC", "NLL", "Accuracy", "ECE"],
        rows=[
            [
                row["dataset_slug"],
                row["model_name"],
                str(row["seed"]),
                row["method_label"],
                fmt(row["test_aurc"]),
                fmt(row["test_nll"]),
                fmt(row["test_accuracy"]),
                fmt(row["test_ece_15"]),
            ]
            for row in appendix_preview
        ],
        column_spec="lll l rrrr".replace(" ", ""),
        caption="Appendix preview of per-dataset-model results; full table is provided as CSV.",
        label="tab:appendix-results-preview",
    )

    write_csv(
        robustness_csv,
        [
            {
                "metric": row["metric"],
                "method": row["method"],
                "method_label": METHOD_LABELS.get(row["method"], row["method"]),
                "mean_delta_vs_raw": fmt_delta(row["mean_delta"]),
                "ci_low": fmt(row["ci_low"]),
                "ci_high": fmt(row["ci_high"]),
                "sign_test_p": fmt(row["sign_test_p"]),
            }
            for row in robustness_summary
        ],
    )
    write_latex_table(
        robustness_tex,
        headers=["Metric", "Method", "Mean delta vs raw", "Interval", "Sign-test p"],
        rows=[
            [
                row["metric"],
                METHOD_LABELS.get(row["method"], row["method"]),
                fmt_delta(row["mean_delta"]),
                fmt_ci(row["ci_low"], row["ci_high"]),
                fmt(row["sign_test_p"]),
            ]
            for row in robustness_summary
        ],
        column_spec="llrrr",
        caption="Robustness deltas versus raw confidence on retained units.",
        label="tab:robustness-deltas",
    )

    write_csv(benchmark_csv, benchmark_detail)
    write_latex_table(
        benchmark_tex,
        headers=["Status", "Model", "Failure mode", "Count"],
        rows=[[row["status"], row["model_name"], row["failure_mode"], str(row["count"])] for row in benchmark_detail],
        column_spec="lllr",
        caption="Benchmark accounting across retained and dropped units.",
        label="tab:benchmark-accounting",
    )

    write_json(claims_json, claim_summary)
    return {
        "main_csv": main_csv,
        "main_tex": main_tex,
        "appendix_csv": appendix_csv,
        "appendix_tex": appendix_tex,
        "robustness_csv": robustness_csv,
        "robustness_tex": robustness_tex,
        "benchmark_csv": benchmark_csv,
        "benchmark_tex": benchmark_tex,
        "claims_json": claims_json,
    }


def maybe_write_research_seed(main_table, exclusion_rows, output_paths):
    by_method = {row["method"]: row for row in main_table}
    raw = by_method.get("raw_confidence")
    shrink = by_method.get("shrinkage_classwise_scaling")
    freq = by_method.get("frequency_aware_shrinkage")
    if not raw or not shrink or not freq:
        return None
    overturned = [row for row in exclusion_rows if as_bool(row.get("ranking_overturned_in_pessimistic_case"))]
    if raw["mean_test_aurc"] <= shrink["mean_test_aurc"] and raw["mean_test_aurc"] <= freq["mean_test_aurc"] and overturned:
        seed = {
            "title": "Raw confidence survives stronger recalibration baselines on the retained benchmark slice",
            "summary": "A surprising negative result is that uncalibrated raw confidence remains the best retained-set aggregate performer on both mean AURC and mean NLL, while several shrinkage-vs-baseline rankings become non-robust once dropped units are stress-tested pessimistically.",
            "seed_type": "negative_result",
            "trigger": "Task-03 paper-ready aggregation found the original shrinkage headline unsupported after adding vector scaling and benchmark-accounting sensitivity.",
            "follow_up_questions": [
                "Which dataset properties make raw confidence dominate post-hoc recalibration on retained multiclass OpenML tasks?",
                "Are the dropped units precisely those where recalibration would have looked better, creating a selection artifact?",
                "Does calibration-split overfitting interact with selective-risk metrics differently from NLL and ECE?"
            ],
            "tags": ["calibration", "negative-result", "selection-bias", "benchmarking", "selective-classification"],
            "confidence": "high",
            "evidence_paths": [
                str(output_paths["main_csv"]),
                str(output_paths["robustness_csv"]),
                str(output_paths["benchmark_csv"]),
                str(output_paths["claims_json"]),
            ],
        }
        write_json(RESEARCH_SEED_PATH, seed)
        return seed
    return None


def main():
    safe_print("Loading task artifacts...")
    inputs = load_inputs()

    per_method_rows = enrich_per_method_rows(read_csv_rows(inputs["per_method_metrics"]))
    protocol_rows = read_csv_rows(inputs["protocol_audit_csv"])
    aggregate_rows = read_csv_rows(inputs["aggregate_method_metrics"])
    per_unit_rows = read_csv_rows(inputs["per_unit_method_metrics"])
    paired_rows = read_csv_rows(inputs["paired_method_deltas"])
    curve_rows = read_csv_rows(inputs["risk_coverage_curves"])
    benchmark_rows = read_csv_rows(inputs["benchmark_audit"])
    benchmark_summary_rows = read_csv_rows(inputs["benchmark_audit_summary"])
    exclusion_rows = read_csv_rows(inputs["exclusion_sensitivity"])
    leave_group_rows = read_csv_rows(inputs["leave_group_out_sensitivity"])
    task01_results = read_json(inputs["task01_results"])
    task02_results = read_json(inputs["task02_results"])

    schema_discovery = {
        "per_method_metric_families": discover_metric_columns(per_method_rows, ["test_", "calib_", "risk_at_cov_", "coverage_at_risk_", "delta_"]),
        "paired_metric_families": discover_metric_columns(paired_rows, ["bootstrap_", "t_ci_", "mean_delta", "delta_"]),
        "curve_metric_families": discover_metric_columns(curve_rows, ["coverage", "risk", "threshold", "accuracy"]),
    }

    safe_print("Building main paper table...")
    per_unit_summary = aggregate_per_unit(per_unit_rows)
    main_table = build_main_table(aggregate_rows, per_unit_summary, paired_rows)

    safe_print("Building appendix table...")
    appendix_table = build_appendix_table(per_method_rows, protocol_rows)

    safe_print("Building robustness and benchmark summaries...")
    robustness_summary = build_robustness_series(paired_rows)
    risk_coverage_summary = build_risk_coverage_summary(curve_rows)
    benchmark_counts, benchmark_detail = build_benchmark_table(benchmark_rows, benchmark_summary_rows)

    placeholder_paths = {
        "main_csv": ROOT / "main_quantitative_summary.csv",
        "appendix_csv": ROOT / "appendix_per_dataset_model_results.csv",
        "robustness_png": ROOT / "robustness_intervals.png",
        "benchmark_csv": ROOT / "benchmark_accounting.csv",
        "claims_json": ROOT / "claim_summary.json",
    }
    claim_summary = make_claim_summary(
        main_table,
        exclusion_rows,
        leave_group_rows,
        benchmark_counts,
        task01_results,
        task02_results,
        placeholder_paths,
    )

    safe_print("Writing tables...")
    output_paths = build_output_tables(main_table, appendix_table, robustness_summary, benchmark_detail, claim_summary)

    robustness_png = ROOT / "robustness_intervals.png"
    robustness_pdf = ROOT / "robustness_intervals.pdf"
    benchmark_png = ROOT / "benchmark_accounting.png"
    benchmark_pdf = ROOT / "benchmark_accounting.pdf"

    safe_print("Rendering figures...")
    draw_robustness_png(robustness_png, robustness_summary)
    draw_benchmark_png(benchmark_png, benchmark_counts, benchmark_detail)
    write_simple_pdf(
        robustness_pdf,
        [
            "Robustness interval summary",
            "",
        ] + [
            f"{row['metric']} | {METHOD_LABELS.get(row['method'], row['method'])} | mean delta vs raw {fmt_delta(row['mean_delta'])} | interval {fmt_ci(row['ci_low'], row['ci_high'])}"
            for row in robustness_summary
        ],
    )
    write_simple_pdf(
        benchmark_pdf,
        [
            f"Benchmark accounting: {benchmark_counts['retained_units']} retained of {benchmark_counts['candidate_units']} candidate units.",
            "",
        ] + [
            f"{row['status']} | {row['model_name']} | {row['failure_mode']} | count={row['count']}"
            for row in benchmark_detail
        ],
    )

    output_paths["robustness_png"] = robustness_png
    output_paths["robustness_pdf"] = robustness_pdf
    output_paths["benchmark_png"] = benchmark_png
    output_paths["benchmark_pdf"] = benchmark_pdf

    claim_summary = make_claim_summary(
        main_table,
        exclusion_rows,
        leave_group_rows,
        benchmark_counts,
        task01_results,
        task02_results,
        output_paths,
    )
    write_json(output_paths["claims_json"], claim_summary)

    research_seed = maybe_write_research_seed(main_table, exclusion_rows, output_paths)

    results = {
        "status": "success",
        "generated_at": utc_now(),
        "task_root": str(ROOT),
        "inputs": {key: str(value) for key, value in inputs.items()},
        "schema_discovery": schema_discovery,
        "summary": {
            "candidate_units": benchmark_counts["candidate_units"],
            "retained_units": benchmark_counts["retained_units"],
            "dropped_units": benchmark_counts["dropped_units"],
            "methods_in_main_table": [row["method"] for row in main_table],
            "best_method_by_mean_test_aurc": min(main_table, key=lambda row: row["mean_test_aurc"] if row["mean_test_aurc"] is not None else float("inf"))["method"],
            "best_method_by_mean_test_nll": min(main_table, key=lambda row: row["mean_test_nll"] if row["mean_test_nll"] is not None else float("inf"))["method"],
            "raw_confidence_mean_test_aurc": next((row["mean_test_aurc"] for row in main_table if row["method"] == "raw_confidence"), None),
            "vector_scaling_mean_test_aurc": next((row["mean_test_aurc"] for row in main_table if row["method"] == "vector_scaling"), None),
        },
        "outputs": {
            "main_quantitative_summary_csv": str(output_paths["main_csv"]),
            "main_quantitative_summary_tex": str(output_paths["main_tex"]),
            "appendix_results_csv": str(output_paths["appendix_csv"]),
            "appendix_results_tex": str(output_paths["appendix_tex"]),
            "robustness_summary_csv": str(output_paths["robustness_csv"]),
            "robustness_summary_tex": str(output_paths["robustness_tex"]),
            "robustness_png": str(output_paths["robustness_png"]),
            "robustness_pdf": str(output_paths["robustness_pdf"]),
            "benchmark_accounting_csv": str(output_paths["benchmark_csv"]),
            "benchmark_accounting_tex": str(output_paths["benchmark_tex"]),
            "benchmark_accounting_png": str(output_paths["benchmark_png"]),
            "benchmark_accounting_pdf": str(output_paths["benchmark_pdf"]),
            "claim_summary_json": str(output_paths["claims_json"]),
        },
        "main_table": main_table,
        "benchmark_counts": benchmark_counts,
        "risk_coverage_summary": risk_coverage_summary,
        "claim_summary": claim_summary,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    write_json(RESULTS_PATH, results)
    safe_print("Done.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "generated_at": utc_now(),
            "task_root": str(ROOT),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(RESULTS_PATH, error_payload)
        except Exception:
            pass
        safe_print(f"Failed: {type(exc).__name__}: {exc}")
        raise