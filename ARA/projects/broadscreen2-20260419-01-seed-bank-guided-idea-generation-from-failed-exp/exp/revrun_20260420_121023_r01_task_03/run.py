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
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, sort_keys=False)
        handle.write("\n")


def read_csv_rows(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def write_csv_rows(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def maybe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        number = float(text)
    except Exception:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def maybe_int(value: Any) -> Optional[int]:
    number = maybe_float(value)
    if number is None:
        return None
    return int(round(number))


def fmt_num(value: Any, digits: int = 3, pct: bool = False) -> str:
    number = maybe_float(value)
    if number is None:
        return "NA"
    if pct:
        return f"{100.0 * number:.1f}%"
    return f"{number:.{digits}f}"


def fmt_ci(mean: Any, low: Any, high: Any, digits: int = 3) -> str:
    mean_f = maybe_float(mean)
    low_f = maybe_float(low)
    high_f = maybe_float(high)
    if mean_f is None:
        return "NA"
    if low_f is None or high_f is None:
        return f"{mean_f:.{digits}f}"
    return f"{mean_f:.{digits}f} [{low_f:.{digits}f}, {high_f:.{digits}f}]"


def discover_metric_columns(columns: Sequence[str]) -> Dict[str, List[str]]:
    families = ("risk_at_cov_", "coverage_", "threshold_", "delta_", "baseline_", "structured_", "summary_", "controlled_", "retrieval_", "utility_", "novelty_")
    found: Dict[str, List[str]] = {}
    for prefix in families:
        matches = sorted(col for col in columns if col.startswith(prefix))
        if matches:
            found[prefix] = matches
    return found


def infer_query_count(rows: Sequence[Dict[str, Any]], preferred_keys: Sequence[str] = ("query_record_id",)) -> int:
    for key in preferred_keys:
        values = {str(row.get(key, "")).strip() for row in rows if str(row.get(key, "")).strip()}
        if values:
            return len(values)
    return len(rows)


def build_schema_summary(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    columns = list(rows[0].keys()) if rows else []
    return {
        "row_count": len(rows),
        "columns": columns,
        "metric_columns": discover_metric_columns(columns),
    }


def rows_to_index(rows: Sequence[Dict[str, Any]], key: str) -> Dict[str, Dict[str, Any]]:
    indexed: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        row_key = str(row.get(key, "")).strip()
        if row_key:
            indexed[row_key] = row
    return indexed


def load_optional_claims(task_dir: Path, exp_root: Path, task01_results: Dict[str, Any], task02_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    candidates = [
        task_dir / "claims.json",
        task_dir / "claims.txt",
        task_dir / "claim_list.json",
        task_dir / "claim_list.txt",
        exp_root / "task_06" / "claims.json",
    ]
    for path in candidates:
        if not path.exists():
            continue
        if path.suffix.lower() == ".json":
            data = read_json(path)
            if isinstance(data, list):
                claims = []
                for idx, item in enumerate(data, start=1):
                    if isinstance(item, str):
                        claims.append({"claim_id": f"claim_{idx}", "text": item, "source_path": str(path)})
                    elif isinstance(item, dict):
                        record = dict(item)
                        record.setdefault("claim_id", f"claim_{idx}")
                        record.setdefault("source_path", str(path))
                        claims.append(record)
                if claims:
                    return claims
        else:
            lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            if lines:
                return [{"claim_id": f"claim_{idx}", "text": line, "source_path": str(path)} for idx, line in enumerate(lines, start=1)]
    return [
        {
            "claim_id": "retrieval_improves",
            "text": "Structured remediation improves retrieval quality over the raw baseline.",
            "claim_type": "confirmatory",
        },
        {
            "claim_id": "structured_beats_controls",
            "text": "Structured remediation beats stronger compression-matched or polarity controls.",
            "claim_type": "confirmatory",
        },
        {
            "claim_id": "retrieval_supports_hypothesis_quality",
            "text": "Structured remediation yields higher-quality hypotheses than the baseline system.",
            "claim_type": "confirmatory",
        },
        {
            "claim_id": "failure_audit_mechanism",
            "text": "The observed behavior reflects targeted failure retrieval rather than trivial same-dataset bias or overretrieval.",
            "claim_type": "confirmatory",
        },
        {
            "claim_id": "descriptive_artifact",
            "text": "The artifacts document retrieval deltas, audit rates, and hypothesis-quality summaries for this benchmark revision.",
            "claim_type": "descriptive",
        },
    ]


def classify_claims(
    claims: Sequence[Dict[str, Any]],
    retrieval_rows: Sequence[Dict[str, Any]],
    paired_rows: Sequence[Dict[str, Any]],
    task02_results: Dict[str, Any],
    system_rows: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    paired_index = {(str(r.get("slice", "")).strip(), str(r.get("metric", "")).strip()): r for r in paired_rows}
    retrieval_index = {(str(r.get("slice", "")).strip(), str(r.get("metric", "")).strip()): r for r in retrieval_rows}
    system_index = rows_to_index(system_rows, "system")
    audit_summary = task02_results.get("audit_summary", {}) if isinstance(task02_results, dict) else {}
    key_findings = task02_results.get("key_findings", {}) if isinstance(task02_results, dict) else {}
    statuses = []

    all_mrr = retrieval_index.get(("all", "mrr"), {})
    failure_mrr = retrieval_index.get(("failure", "mrr"), {})
    all_mrr_delta = maybe_float(all_mrr.get("delta_mean"))
    failure_mrr_delta = maybe_float(failure_mrr.get("delta_mean"))
    all_mrr_p = maybe_float(paired_index.get(("all", "mrr"), {}).get("permutation_p_value"))
    failure_mrr_p = maybe_float(paired_index.get(("failure", "mrr"), {}).get("permutation_p_value"))

    baseline_system = system_index.get("baseline", {})
    structured_system = system_index.get("structured", {})
    baseline_utility = maybe_float(baseline_system.get("utility_proxy_mean"))
    structured_utility = maybe_float(structured_system.get("utility_proxy_mean"))

    same_dataset_bias = maybe_float(audit_summary.get("success_same_dataset_bias_flag_rate"))
    overretrieval_rate = maybe_float(audit_summary.get("success_overretrieval_flag_rate"))
    stronger_baseline_ndcg_delta = maybe_float(key_findings.get("structured_minus_summarized_failure_ndcg10"))

    for claim in claims:
        claim_id = str(claim.get("claim_id", "claim")).strip() or "claim"
        text = str(claim.get("text", "")).strip()
        lowered = text.lower()
        status = "descriptive"
        rationale = "No confirmatory test matched this claim; reporting as descriptive only."
        narrowest = text
        support = []

        claim_type = str(claim.get("claim_type", "")).strip().lower()

        if claim_type == "descriptive" or "document" in lowered or "artifact" in lowered or "summary" in lowered:
            status = "descriptive"
            rationale = "This is a descriptive bookkeeping claim rather than a confirmatory causal claim."
            narrowest = text if text else "Descriptive benchmark summary only."
        elif "improves retrieval" in lowered or "retrieval quality" in lowered:
            if all_mrr_delta is not None and failure_mrr_delta is not None and all_mrr_p is not None and failure_mrr_p is not None:
                if all_mrr_delta > 0 and failure_mrr_delta > 0 and all_mrr_p < 0.05 and failure_mrr_p < 0.05:
                    status = "supported"
                    rationale = "Both all-query and failure-query MRR deltas are positive with permutation p < 0.05."
                    narrowest = "Structured remediation improves retrieval on this benchmark."
                elif all_mrr_delta < 0 and failure_mrr_delta < 0:
                    status = "unsupported"
                    rationale = "Both all-query and failure-query MRR deltas are negative, contradicting the original direction."
                    narrowest = "On this benchmark, structured remediation underperforms the raw baseline on retrieval and should be framed as a negative result."
                else:
                    status = "descriptive"
                    rationale = "Effects are mixed across slices, so only descriptive reporting is defensible."
                    narrowest = "Retrieval effects are mixed across query slices on this benchmark."
                support = [
                    {"metric": "all_mrr_delta", "value": all_mrr_delta},
                    {"metric": "all_mrr_permutation_p", "value": all_mrr_p},
                    {"metric": "failure_mrr_delta", "value": failure_mrr_delta},
                    {"metric": "failure_mrr_permutation_p", "value": failure_mrr_p},
                ]
        elif "beats stronger" in lowered or "compression-matched" in lowered or "polarity controls" in lowered:
            if stronger_baseline_ndcg_delta is not None:
                if stronger_baseline_ndcg_delta > 0:
                    status = "supported"
                    rationale = "Structured is above the stronger baseline on failure-query NDCG@10."
                    narrowest = "Structured remediation exceeds the stronger baseline on the reported failure-query comparison."
                elif stronger_baseline_ndcg_delta < 0:
                    status = "unsupported"
                    rationale = "The compression-matched summarized baseline exceeds structured on failure-query NDCG@10."
                    narrowest = "Any causal mechanism claim should be downgraded: the compression-matched summarized baseline outperforms structured on this benchmark."
                else:
                    status = "descriptive"
                    rationale = "The stronger-baseline comparison is effectively tied."
                    narrowest = "Structured and stronger baselines are tied on the reported failure-query comparison."
                support = [{"metric": "structured_minus_summarized_failure_ndcg10", "value": stronger_baseline_ndcg_delta}]
        elif "higher-quality hypotheses" in lowered or "hypothesis" in lowered:
            if baseline_utility is not None and structured_utility is not None:
                delta = structured_utility - baseline_utility
                if delta > 0:
                    status = "supported"
                    rationale = "Structured utility proxy exceeds baseline utility proxy."
                    narrowest = "Structured remediation improves the selected hypothesis-quality proxy on this benchmark."
                elif delta < 0:
                    status = "unsupported"
                    rationale = "Structured utility proxy is lower than the baseline utility proxy."
                    narrowest = "Hypothesis-quality claims should be downgraded: structured is worse than baseline on the available proxy."
                else:
                    status = "descriptive"
                    rationale = "The systems are tied on the available hypothesis-quality proxy."
                    narrowest = "Hypothesis quality is indistinguishable on the available proxy."
                support = [
                    {"metric": "baseline_utility_proxy_mean", "value": baseline_utility},
                    {"metric": "structured_utility_proxy_mean", "value": structured_utility},
                ]
        elif "same-dataset bias" in lowered or "overretrieval" in lowered or "targeted failure retrieval" in lowered:
            if same_dataset_bias is not None and overretrieval_rate is not None:
                if same_dataset_bias < 0.5 and overretrieval_rate < 0.1:
                    status = "supported"
                    rationale = "Audit flag rates do not indicate dominant bias or overretrieval."
                    narrowest = "The audit does not show dominant same-dataset bias or overretrieval in the measured success-query rates."
                else:
                    status = "descriptive"
                    rationale = "Audit rates show substantial same-dataset bias, so mechanism claims are too strong."
                    narrowest = "Failure-mode audit rates should be reported descriptively; same-dataset bias remains substantial in this benchmark."
                support = [
                    {"metric": "success_same_dataset_bias_flag_rate", "value": same_dataset_bias},
                    {"metric": "success_overretrieval_flag_rate", "value": overretrieval_rate},
                ]
        else:
            status = "descriptive"
            rationale = "No matched confirmatory evidence was found for this claim."
            narrowest = text if text else "Descriptive benchmark summary only."

        statuses.append(
            {
                "claim_id": claim_id,
                "claim_text": text,
                "input_claim_type": claim.get("claim_type", "unspecified"),
                "status": status,
                "recommended_framing": "confirmatory" if status == "supported" else "descriptive",
                "narrowest_defensible_conclusion": narrowest,
                "rationale": rationale,
                "supporting_metrics": support,
            }
        )

    summary_counts: Dict[str, int] = defaultdict(int)
    for item in statuses:
        summary_counts[item["status"]] += 1
    return {"claims": statuses, "summary": dict(summary_counts)}


def make_retrieval_table(aggregate_rows: Sequence[Dict[str, Any]], paired_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    paired_index = {(str(r.get("slice", "")).strip(), str(r.get("metric", "")).strip()): r for r in paired_rows}
    output = []
    for row in aggregate_rows:
        metric = str(row.get("metric", "")).strip()
        slc = str(row.get("slice", "")).strip()
        paired = paired_index.get((slc, metric), {})
        output.append(
            {
                "slice": slc,
                "metric": metric,
                "n_queries": maybe_int(row.get("query_count")),
                "baseline_mean_ci95": fmt_ci(row.get("baseline_mean"), row.get("baseline_ci_low"), row.get("baseline_ci_high")),
                "structured_mean_ci95": fmt_ci(row.get("structured_mean"), row.get("structured_ci_low"), row.get("structured_ci_high")),
                "delta_mean_ci95": fmt_ci(row.get("delta_mean"), row.get("delta_ci_low"), row.get("delta_ci_high")),
                "delta_mean": fmt_num(row.get("delta_mean")),
                "sign_test_p_value": fmt_num(paired.get("sign_test_p_value"), digits=4),
                "permutation_p_value": fmt_num(paired.get("permutation_p_value"), digits=4),
                "positive_deltas": maybe_int(paired.get("positive_deltas")),
                "negative_deltas": maybe_int(paired.get("negative_deltas")),
                "ties": maybe_int(paired.get("ties")),
            }
        )
    return output


def stronger_baseline_table(task02_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    retrieval_summary = task02_results.get("retrieval_summary", {}) if isinstance(task02_results, dict) else {}
    downstream = task02_results.get("downstream_proxy_summary", {}) if isinstance(task02_results, dict) else {}
    rows: List[Dict[str, Any]] = []
    for slice_name, systems in retrieval_summary.items():
        if not isinstance(systems, dict):
            continue
        metrics = sorted({metric for payload in systems.values() if isinstance(payload, dict) for metric in payload.keys()})
        for metric in metrics:
            row: Dict[str, Any] = {"slice": slice_name, "metric": metric}
            for system_name in sorted(systems.keys()):
                payload = systems.get(system_name, {})
                row[system_name] = fmt_num(payload.get(metric)) if isinstance(payload, dict) else "NA"
            if isinstance(systems.get("structured"), dict) and isinstance(systems.get("summarized"), dict):
                structured = maybe_float(systems["structured"].get(metric))
                summarized = maybe_float(systems["summarized"].get(metric))
                if structured is not None and summarized is not None:
                    row["structured_minus_summarized"] = fmt_num(structured - summarized)
            if isinstance(systems.get("structured"), dict) and isinstance(systems.get("polarity_control"), dict):
                structured = maybe_float(systems["structured"].get(metric))
                control = maybe_float(systems["polarity_control"].get(metric))
                if structured is not None and control is not None:
                    row["structured_minus_polarity_control"] = fmt_num(structured - control)
            rows.append(row)
    for metric, systems in sorted(downstream.items()):
        if not isinstance(systems, dict):
            continue
        row = {"slice": "downstream_proxy", "metric": metric}
        for system_name, value in sorted(systems.items()):
            row[system_name] = fmt_num(value)
        if "structured" in systems and "summarized" in systems:
            delta = maybe_float(systems.get("structured")) - maybe_float(systems.get("summarized"))
            row["structured_minus_summarized"] = fmt_num(delta)
        rows.append(row)
    return rows


def failure_mode_audit_table(audit_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    summary_rate_cols = sorted(col for col in (audit_rows[0].keys() if audit_rows else []) if col.startswith("summary_") and col.endswith("_rate"))
    binary_flag_cols = sorted(col for col in (audit_rows[0].keys() if audit_rows else []) if col.endswith("_flag"))
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in audit_rows:
        grouped[str(row.get("query_polarity", "unknown")).strip() or "unknown"].append(row)
    output = []
    for polarity, rows in sorted(grouped.items()):
        summary: Dict[str, Any] = {"query_polarity": polarity, "n_queries": len(rows)}
        for col in summary_rate_cols + binary_flag_cols:
            values = [maybe_float(r.get(col)) for r in rows]
            values = [v for v in values if v is not None]
            if values:
                summary[col] = fmt_num(sum(values) / len(values))
        output.append(summary)
    return output


def hypothesis_quality_table(system_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    columns = list(system_rows[0].keys()) if system_rows else []
    desired = ["system", "query_count", "hypothesis_count"]
    desired.extend(sorted(col for col in columns if col.endswith("_mean") and any(token in col for token in ("utility", "novelty", "retrieval_mrr", "retrieval_ndcg", "positive_rate", "budget_tokens"))))
    desired.extend(sorted(col for col in columns if col.endswith("_median") and any(token in col for token in ("utility", "novelty", "budget_tokens"))))
    seen = set()
    field_order = []
    for col in desired:
        if col in columns and col not in seen:
            seen.add(col)
            field_order.append(col)
    output = []
    for row in system_rows:
        out = {}
        for col in field_order:
            if col.endswith(("_mean", "_median")):
                out[col] = fmt_num(row.get(col))
            elif col.endswith("_count"):
                out[col] = maybe_int(row.get(col))
            else:
                out[col] = row.get(col)
        output.append(out)
    return output


def merged_results_table(
    retrieval_rows: Sequence[Dict[str, Any]],
    stronger_rows: Sequence[Dict[str, Any]],
    audit_table_rows: Sequence[Dict[str, Any]],
    hypothesis_rows: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    for row in retrieval_rows:
        merged.append(
            {
                "section": "retrieval",
                "item": f"{row.get('slice')}::{row.get('metric')}",
                "key_result": row.get("delta_mean_ci95"),
                "comparison": f"baseline={row.get('baseline_mean_ci95')} vs structured={row.get('structured_mean_ci95')}",
                "sample_count": row.get("n_queries"),
                "evidence_strength": "confirmatory" if maybe_float(row.get("permutation_p_value")) is not None and maybe_float(row.get("permutation_p_value")) < 0.05 else "descriptive",
            }
        )
    for row in stronger_rows:
        merged.append(
            {
                "section": "stronger_baseline",
                "item": f"{row.get('slice')}::{row.get('metric')}",
                "key_result": row.get("structured_minus_summarized", row.get("structured_minus_polarity_control", "NA")),
                "comparison": " | ".join(f"{k}={v}" for k, v in row.items() if k not in {"slice", "metric"} and v not in (None, "", "NA")),
                "sample_count": "",
                "evidence_strength": "descriptive",
            }
        )
    for row in audit_table_rows:
        merged.append(
            {
                "section": "failure_mode_audit",
                "item": row.get("query_polarity"),
                "key_result": f"n={row.get('n_queries')}",
                "comparison": " | ".join(f"{k}={v}" for k, v in row.items() if k not in {"query_polarity", "n_queries"}),
                "sample_count": row.get("n_queries"),
                "evidence_strength": "descriptive",
            }
        )
    for row in hypothesis_rows:
        merged.append(
            {
                "section": "hypothesis_quality",
                "item": row.get("system"),
                "key_result": row.get("utility_proxy_mean", row.get("retrieval_mean_proxy_utility_at_k_mean", "NA")),
                "comparison": " | ".join(f"{k}={v}" for k, v in row.items() if k != "system"),
                "sample_count": row.get("query_count", ""),
                "evidence_strength": "descriptive",
            }
        )
    return merged


def collect_research_seeds(task01_results: Dict[str, Any], task02_results: Dict[str, Any], claim_summary: Dict[str, Any]) -> List[Dict[str, Any]]:
    seeds: List[Dict[str, Any]] = []
    for payload in (task01_results.get("research_seed"), task02_results.get("research_seed")):
        if isinstance(payload, dict) and payload:
            seeds.append(payload)
    for claim in claim_summary.get("claims", []):
        if claim.get("status") == "unsupported":
            text = str(claim.get("narrowest_defensible_conclusion", "")).lower()
            if "negative result" in text or "underperform" in text or "downgraded" in text:
                seeds.append(
                    {
                        "title": f"Revision blocker from {claim.get('claim_id')}",
                        "summary": claim.get("narrowest_defensible_conclusion"),
                        "seed_type": "revision_negative_result",
                        "trigger": {"claim_id": claim.get("claim_id"), "status": claim.get("status")},
                        "follow_up_questions": [
                            "Which representation choices cause the observed reversal?",
                            "Does the effect persist with broader datasets or alternate retrieval backends?",
                            "Can the benchmark isolate compression effects from structure effects?"
                        ],
                        "tags": ["revision", "negative-result", "claim-discipline"],
                        "confidence": "medium",
                        "evidence_paths": [],
                    }
                )
    unique = []
    seen = set()
    for seed in seeds:
        fingerprint = json.dumps(seed, sort_keys=True, ensure_ascii=False)
        if fingerprint not in seen:
            seen.add(fingerprint)
            unique.append(seed)
    return unique


def build_appendix_summary(
    aggregate_rows: Sequence[Dict[str, Any]],
    paired_rows: Sequence[Dict[str, Any]],
    audit_rows: Sequence[Dict[str, Any]],
    system_rows: Sequence[Dict[str, Any]],
) -> str:
    slices = sorted({str(r.get("slice", "")).strip() for r in aggregate_rows if str(r.get("slice", "")).strip()})
    metrics = sorted({str(r.get("metric", "")).strip() for r in aggregate_rows if str(r.get("metric", "")).strip()})
    query_count = max((maybe_int(r.get("query_count")) or 0 for r in aggregate_rows), default=0)
    failure_queries = len([r for r in audit_rows if str(r.get("query_polarity", "")).strip() == "failure"])
    success_queries = len([r for r in audit_rows if str(r.get("query_polarity", "")).strip() == "success"])
    lines = [
        "Statistics summary for the revision bundle",
        "",
        f"Units of inference: individual test queries (retrieval, audit) and generated hypotheses aggregated by system (hypothesis-quality table).",
        f"Exact sample counts: {query_count} total queries; {failure_queries} failure queries; {success_queries} success queries.",
        f"Retrieval slices summarized: {', '.join(slices) if slices else 'NA'}.",
        f"Retrieval metrics summarized: {', '.join(metrics) if metrics else 'NA'}.",
        "Confirmatory tests reused from Task 01: paired sign test counts and paired permutation p-values by slice and metric.",
        "Confidence intervals: direct 95% intervals read from upstream aggregate tables and rendered as mean [low, high].",
        "Stronger-baseline and failure-mode audit comparisons: descriptive only unless an upstream paired test is explicitly available.",
    ]
    if system_rows:
        systems = ", ".join(str(r.get("system")) for r in system_rows if r.get("system"))
        lines.append(f"Hypothesis-quality systems summarized: {systems}.")
    if paired_rows:
        pair_count = len(paired_rows)
        lines.append(f"Exact paired-test rows consumed: {pair_count}.")
    lines.append("All metric/key access was schema-driven; missing families or columns were skipped rather than assumed.")
    return "\n".join(lines) + "\n"


def sanitize_filename_part(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"_", "-", "."} else "_" for ch in value)


def make_figures_with_matplotlib(
    task_dir: Path,
    retrieval_rows: Sequence[Dict[str, Any]],
    stronger_rows: Sequence[Dict[str, Any]],
) -> List[str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return []

    outputs = []

    plot_rows = [row for row in retrieval_rows if row.get("slice") in {"all", "failure"}]
    if plot_rows:
        labels = [f"{row['slice']}:{row['metric']}" for row in plot_rows]
        baseline_vals = [maybe_float(row.get("baseline_mean_ci95", "").split(" ")[0]) for row in plot_rows]
        structured_vals = [maybe_float(row.get("structured_mean_ci95", "").split(" ")[0]) for row in plot_rows]
        x = list(range(len(labels)))
        width = 0.38
        fig, ax = plt.subplots(figsize=(11, 5.5))
        ax.bar([i - width / 2 for i in x], baseline_vals, width=width, label="Raw baseline", color="#4C78A8")
        ax.bar([i + width / 2 for i in x], structured_vals, width=width, label="Structured", color="#F58518")
        ax.axhline(0.0, color="black", linewidth=0.8)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=30, ha="right")
        ax.set_ylabel("Metric value")
        ax.set_title("Retrieval metrics: raw baseline vs structured")
        ax.legend(frameon=False)
        fig.tight_layout()
        for ext in ("png", "pdf"):
            out = task_dir / f"figure_retrieval_deltas.{ext}"
            fig.savefig(out, dpi=200, bbox_inches="tight")
            outputs.append(str(out.name))
        plt.close(fig)

    stronger_plot_rows = [row for row in stronger_rows if row.get("slice") == "failure_queries" and row.get("metric") in {"mrr", "ndcg@10", "recall@10"}]
    if stronger_plot_rows:
        labels = [str(row["metric"]) for row in stronger_plot_rows]
        series = ["raw", "structured", "summarized", "polarity_control"]
        colors = {"raw": "#4C78A8", "structured": "#F58518", "summarized": "#54A24B", "polarity_control": "#B279A2"}
        x = list(range(len(labels)))
        width = 0.18
        fig, ax = plt.subplots(figsize=(10, 5.2))
        for idx, name in enumerate(series):
            vals = [maybe_float(row.get(name)) for row in stronger_plot_rows]
            ax.bar([i + (idx - 1.5) * width for i in x], vals, width=width, label=name.replace("_", " "), color=colors.get(name))
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylabel("Metric value")
        ax.set_title("Failure-query comparison against stronger baselines and controls")
        ax.legend(frameon=False, ncol=2)
        fig.tight_layout()
        for ext in ("png", "pdf"):
            out = task_dir / f"figure_baseline_vs_structured.{ext}"
            fig.savefig(out, dpi=200, bbox_inches="tight")
            outputs.append(str(out.name))
        plt.close(fig)

    return outputs


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    exp_root = task_dir.parent

    task01_dir = exp_root / "revrun_20260420_121023_r01_task_01"
    task02_dir = exp_root / "revrun_20260420_121023_r01_task_02"
    task06_dir = exp_root / "task_06"

    safe_print("Loading upstream artifacts...")

    aggregate_csv = task01_dir / "aggregate_metrics.csv"
    paired_csv = task01_dir / "paired_significance_tests.csv"
    audit_csv = task02_dir / "failure_mode_audit.csv"
    task01_results_path = task01_dir / "results.json"
    task02_results_path = task02_dir / "results.json"
    metric_summary_csv = task06_dir / "metric_summary.csv"

    required = [aggregate_csv, paired_csv, audit_csv, task01_results_path, task02_results_path]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {missing}")

    aggregate_rows = read_csv_rows(aggregate_csv)
    paired_rows = read_csv_rows(paired_csv)
    audit_rows = read_csv_rows(audit_csv)
    task01_results = read_json(task01_results_path)
    task02_results = read_json(task02_results_path)
    system_rows = read_csv_rows(metric_summary_csv) if metric_summary_csv.exists() else []

    schemas = {
        "aggregate_metrics": build_schema_summary(aggregate_rows),
        "paired_significance_tests": build_schema_summary(paired_rows),
        "failure_mode_audit": build_schema_summary(audit_rows),
        "metric_summary": build_schema_summary(system_rows),
    }

    safe_print("Assembling final tables...")

    retrieval_table = make_retrieval_table(aggregate_rows, paired_rows)
    stronger_table = stronger_baseline_table(task02_results)
    audit_table = failure_mode_audit_table(audit_rows)
    hypothesis_table = hypothesis_quality_table(system_rows)
    merged_table = merged_results_table(retrieval_table, stronger_table, audit_table, hypothesis_table)

    write_csv_rows(
        task_dir / "final_retrieval_results_table.csv",
        retrieval_table,
        [
            "slice",
            "metric",
            "n_queries",
            "baseline_mean_ci95",
            "structured_mean_ci95",
            "delta_mean_ci95",
            "delta_mean",
            "sign_test_p_value",
            "permutation_p_value",
            "positive_deltas",
            "negative_deltas",
            "ties",
        ],
    )

    stronger_fields = sorted({key for row in stronger_table for key in row.keys()})
    write_csv_rows(task_dir / "stronger_baseline_comparison_table.csv", stronger_table, stronger_fields)

    audit_fields = sorted({key for row in audit_table for key in row.keys()})
    write_csv_rows(task_dir / "failure_mode_audit_table.csv", audit_table, audit_fields)

    hypothesis_fields = sorted({key for row in hypothesis_table for key in row.keys()})
    write_csv_rows(task_dir / "hypothesis_quality_table.csv", hypothesis_table, hypothesis_fields)

    merged_fields = ["section", "item", "key_result", "comparison", "sample_count", "evidence_strength"]
    write_csv_rows(task_dir / "final_merged_results_table.csv", merged_table, merged_fields)

    safe_print("Building claim summary...")

    claims = load_optional_claims(task_dir, exp_root, task01_results, task02_results)
    claim_summary = classify_claims(claims, aggregate_rows, paired_rows, task02_results, system_rows)
    write_json(task_dir / "claim_status.json", claim_summary)

    appendix_text = build_appendix_summary(aggregate_rows, paired_rows, audit_rows, system_rows)
    (task_dir / "appendix_statistics_summary.txt").write_text(appendix_text, encoding="utf-8")

    safe_print("Rendering figures...")
    figure_outputs = make_figures_with_matplotlib(task_dir, retrieval_table, stronger_table)
    if not figure_outputs:
        figure_outputs = [
            path.name
            for path in sorted(task_dir.glob("figure_*.*"))
            if path.suffix.lower() in {".png", ".pdf"}
        ]

    research_seeds = collect_research_seeds(task01_results, task02_results, claim_summary)
    if research_seeds:
        seed_path = task_dir / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json")
        write_json(seed_path, research_seeds[0] if len(research_seeds) == 1 else research_seeds)

    safe_print("Writing results.json...")

    results_payload = {
        "status": "ok",
        "task": "Remediation Synthesis Tables and Figures",
        "project_root": str(exp_root),
        "task_dir": str(task_dir),
        "inputs": {
            "task01_aggregate_metrics": str(aggregate_csv),
            "task01_paired_significance_tests": str(paired_csv),
            "task02_failure_mode_audit": str(audit_csv),
            "task01_results": str(task01_results_path),
            "task02_results": str(task02_results_path),
            "task06_metric_summary": str(metric_summary_csv) if metric_summary_csv.exists() else None,
        },
        "schema_summary": schemas,
        "sample_accounting": {
            "retrieval_query_count_max": max((maybe_int(row.get("query_count")) or 0 for row in aggregate_rows), default=0),
            "audit_query_count": infer_query_count(audit_rows),
            "hypothesis_query_count": maybe_int(system_rows[0].get("query_count")) if system_rows else None,
        },
        "output_files": {
            "final_retrieval_results_table": "final_retrieval_results_table.csv",
            "stronger_baseline_comparison_table": "stronger_baseline_comparison_table.csv",
            "failure_mode_audit_table": "failure_mode_audit_table.csv",
            "hypothesis_quality_table": "hypothesis_quality_table.csv",
            "final_merged_results_table": "final_merged_results_table.csv",
            "claim_status": "claim_status.json",
            "appendix_statistics_summary": "appendix_statistics_summary.txt",
            "figures": figure_outputs,
        },
        "claim_summary": claim_summary,
        "headline_findings": [
            claim["narrowest_defensible_conclusion"] for claim in claim_summary.get("claims", [])[:5]
        ],
        "research_seeds": research_seeds if research_seeds else [],
    }
    write_json(task_dir / "results.json", results_payload)

    safe_print("Done.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise SystemExit(0)
    except Exception as exc:
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        traceback.print_exc()
        error_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        raise SystemExit(1)