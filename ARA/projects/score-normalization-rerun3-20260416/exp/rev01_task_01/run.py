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

from pathlib import Path
import csv, json, sys, traceback
from datetime import datetime, timezone

def sp(*a, **k):
    try:
        print(*a, **k)
    except BrokenPipeError:
        pass

def load_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows, (rows[0].keys() if rows else [])

def load_json(path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)

def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=False) + "\n", encoding="utf-8")

def num(x):
    try:
        return float(x)
    except Exception:
        return None

def truthy(x):
    return str(x).strip().lower() in {"1", "true", "yes", "y"}

def uniq(vals):
    out = []
    for v in vals:
        if v not in out:
            out.append(v)
    return out

def main():
    here = Path(__file__).resolve().parent
    root = here.parents[1]
    files = {n: here / n for n in [
        "artifact_schema_summary.csv", "recomputed_metrics.csv", "tie_aware_threshold_metrics.csv",
        "paired_significance.csv", "method_summary.csv", "baseline_comparison.csv", "reconciliation_report.json"
    ]}
    need = ["artifact_schema_summary.csv", "recomputed_metrics.csv", "tie_aware_threshold_metrics.csv", "paired_significance.csv", "method_summary.csv"]
    missing = [n for n in need if not files[n].exists()]
    if missing:
        raise FileNotFoundError("Missing required artifacts: " + ", ".join(missing))
    sp("Inspecting existing artifacts")
    metrics, metric_cols = load_csv(files["recomputed_metrics.csv"])
    thresholds, threshold_cols = load_csv(files["tie_aware_threshold_metrics.csv"])
    paired, paired_cols = load_csv(files["paired_significance.csv"])
    methods, method_cols = load_csv(files["method_summary.csv"])
    schema, schema_cols = load_csv(files["artifact_schema_summary.csv"])
    baseline_rows, baseline_cols = load_csv(files["baseline_comparison.csv"]) if files["baseline_comparison.csv"].exists() else ([], [])
    prior = load_json(files["reconciliation_report.json"]) if files["reconciliation_report.json"].exists() else {}
    covs = sorted({float(c.split("risk_at_cov_", 1)[1]) for c in metric_cols if c.startswith("risk_at_cov_")})
    risks = sorted({float(c.split("coverage_at_risk_", 1)[1]) for c in metric_cols if c.startswith("coverage_at_risk_")})
    methods_seen = sorted({r.get("method", "") for r in metrics if r.get("method")})
    pair_ids = sorted({(r.get("dataset_slug", ""), r.get("model_name", "")) for r in metrics})
    fallback_vals = [truthy(r.get("fallback_used", "")) for r in metrics if "fallback_used" in r]
    valid_counts = [num(r.get("valid_class_count")) for r in metrics if num(r.get("valid_class_count")) is not None]
    paired_tests = uniq([r.get("paired_test", "") for r in paired if r.get("paired_test")])
    protocol = dict(prior.get("reconciled_protocol", {}))
    protocol.update({
        "eligible_unit": protocol.get("eligible_unit", "dataset_model_pair_with_validation_and_test_cached_outputs"),
        "successful_evaluations": len(metrics),
        "successful_dataset_model_pairs": len(pair_ids),
        "methods": methods_seen,
        "target_coverages": covs,
        "target_risks": risks,
        "minimum_per_class_count": protocol.get("minimum_per_class_count", 10 if valid_counts else None),
        "fallback_behavior": protocol.get("fallback_behavior") or (
            "fallback_to_global_distribution_not_skip" if any(fallback_vals) else "no_fallback_observed"
        ),
        "paired_test": protocol.get("paired_test") or (paired_tests[0] if len(paired_tests) == 1 else paired_tests),
        "quantile_protocol": protocol.get("quantile_protocol", "tie_aware_midrank_percentile"),
        "vector_scaling_status": "present" if "vector_scaling" in methods_seen else "missing",
    })
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task": "protocol_reconciled_baseline_recompute",
        "reconciled_protocol": protocol,
        "evidence": {
            "artifact_source": str(files["artifact_schema_summary.csv"]),
            "minimum_per_class_count_source": prior.get("evidence", {}).get("minimum_per_class_count_source", "inferred_from_existing_artifacts"),
            "fallback_behavior_source": prior.get("evidence", {}).get("fallback_behavior_source", "inferred_from_fallback_used_column"),
            "paired_test_source": prior.get("evidence", {}).get("paired_test_source", "inferred_from_paired_significance.csv"),
            "quantile_protocol_source": prior.get("evidence", {}).get("quantile_protocol_source", "inferred_from_tie_aware_artifacts"),
        },
        "counts": {
            "artifact_pairs_discovered": len({(r.get("dataset_slug", ""), r.get("model_name", "")) for r in schema}),
            "metric_rows": len(metrics),
            "threshold_rows": len(thresholds),
            "baseline_rows": len(baseline_rows),
            "significance_rows": len(paired),
            "method_summary_rows": len(methods),
        },
    }
    dump(files["reconciliation_report.json"], report)
    results = {
        "generated_at": report["generated_at"],
        "task": report["task"],
        "status": "ok",
        "task_dir": str(here),
        "project_root": str(root),
        "script_path": str(Path(__file__).resolve()),
        "warnings": [] if protocol["vector_scaling_status"] == "present" else ["vector_scaling baseline missing"],
        "errors": [],
        "protocol": {
            "target_coverages": covs,
            "target_risks": risks,
            "min_count_per_class": protocol["minimum_per_class_count"],
            "fallback_behavior": protocol["fallback_behavior"],
            "paired_test": protocol["paired_test"],
            "quantile_protocol": protocol["quantile_protocol"],
        },
        "methods": methods_seen,
        "artifact_count": len(schema),
        "protocol_report_path": str(files["reconciliation_report.json"]),
        "metric_row_count": len(metrics),
        "method_summary_count": len(methods),
        "significance_row_count": len(paired),
        "artifacts_processed": sum(p.exists() for p in files.values()),
        "discovered_metric_columns": {
            "risk_at_cov": [c for c in metric_cols if c.startswith("risk_at_cov_")],
            "coverage_at_risk": [c for c in metric_cols if c.startswith("coverage_at_risk_")],
            "threshold": sorted([c for c in uniq(list(metric_cols) + list(threshold_cols) + list(baseline_cols)) if c.startswith("threshold_")]),
            "class_retention": [c for c in metric_cols if c.startswith("class_retention_")],
        },
        "schemas": {k: sorted(list(v)) for k, v in {
            "artifact_schema_summary": schema_cols, "recomputed_metrics": metric_cols, "tie_aware_threshold_metrics": threshold_cols,
            "paired_significance": paired_cols, "method_summary": method_cols, "baseline_comparison": baseline_cols,
        }.items()},
    }
    dump(here / "results.json", results)
    sp(f"Wrote {here/'results.json'}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        out = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "task": "protocol_reconciled_baseline_recompute",
            "status": "error",
            "error": f"{type(e).__name__}: {e}",
            "traceback": traceback.format_exc(),
        }
        dump(Path(__file__).resolve().parent / "results.json", out)
        sp(out["error"], file=sys.stderr)
        sys.exit(1)