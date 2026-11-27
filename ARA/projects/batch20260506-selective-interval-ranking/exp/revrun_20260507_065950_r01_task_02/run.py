#!/usr/bin/env python3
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
import site
import statistics
import sys
import traceback
from xml.sax.saxutils import escape
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def ensure_user_site() -> None:
    candidates = [
        Path.home() / ".local" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages",
        Path(site.getusersitepackages()) if hasattr(site, "getusersitepackages") else None,
    ]
    for candidate in candidates:
        if candidate and candidate.exists():
            path_str = str(candidate)
            if path_str not in sys.path:
                sys.path.append(path_str)


ensure_user_site()

try:
    import numpy as np  # type: ignore
except Exception:
    np = None  # type: ignore

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # type: ignore
except Exception:
    matplotlib = None  # type: ignore
    plt = None  # type: ignore


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True, ensure_ascii=True)
        handle.write("\n")


def read_csv_rows(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows: List[Dict[str, Any]] = []
        for row in reader:
            rows.append({k: parse_value(v) for k, v in row.items()})
        return rows


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({name: serialize_value(row.get(name)) for name in fieldnames})


def parse_value(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if stripped == "":
        return None
    lowered = stripped.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered == "nan":
        return None
    if lowered == "null":
        return None
    try:
        if any(ch in stripped for ch in [".", "e", "E"]):
            number = float(stripped)
            if math.isfinite(number):
                return number
            return None
        return int(stripped)
    except Exception:
        return stripped


def serialize_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""
        return f"{value:.12g}"
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=True)
    return value


def project_paths() -> Dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task01_dir": exp_dir / "revrun_20260507_065950_r01_task_01",
        "results_summary": exp_dir / "results_summary.json",
        "task06_metrics": exp_dir / "task_06" / "final_metrics_summary.csv",
    }


def bootstrap_mean_ci(values: Sequence[float], n_boot: int = 1000, seed: int = 42) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return None, None, None
    mean_value = sum(clean) / len(clean)
    if len(clean) == 1 or np is None:
        return mean_value, mean_value, mean_value
    rng = np.random.default_rng(seed)
    arr = np.asarray(clean, dtype=float)
    sample_means = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        sample = rng.choice(arr, size=len(arr), replace=True)
        sample_means[i] = float(sample.mean())
    lo, hi = np.percentile(sample_means, [2.5, 97.5])
    return mean_value, float(lo), float(hi)


def normal_approx_ci(successes: int, total: int, z: float = 1.96) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    if total <= 0:
        return None, None, None
    p = successes / total
    se = math.sqrt(max(p * (1.0 - p), 0.0) / total)
    lo = max(0.0, p - z * se)
    hi = min(1.0, p + z * se)
    return p, lo, hi


def canonical_dataset_name(record: Dict[str, Any]) -> str:
    for key in ["dataset_name", "dataset_slug", "dataset", "name"]:
        value = record.get(key)
        if value not in (None, ""):
            return str(value)
    return "unknown"


def load_manifest_like(results_summary: Dict[str, Any], task01_dir: Path) -> Dict[str, Any]:
    manifest_path = task01_dir / "datasets" / "manifest.json"
    manifest_data = read_json(manifest_path) if manifest_path.exists() else {}
    task01_summary = results_summary.get("tasks", {}).get("task_01", {})
    selected = task01_summary.get("datasets", []) or []
    errors = task01_summary.get("errors", []) or []
    return {
        "manifest_path": str(manifest_path.relative_to(task01_dir.parent)) if manifest_path.exists() else None,
        "manifest_data": manifest_data,
        "selected": selected,
        "errors": errors,
    }


def build_audit_table(
    per_slice_rows: Sequence[Dict[str, Any]],
    aggregate_rows: Sequence[Dict[str, Any]],
    manifest_info: Dict[str, Any],
    figure_refs: Sequence[str],
    table_refs: Sequence[str],
) -> List[Dict[str, Any]]:
    rows_by_dataset: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in per_slice_rows:
        rows_by_dataset[(str(row.get("dataset_source", "unknown")), str(row.get("dataset_name", "unknown")))].append(row)

    audit_rows: List[Dict[str, Any]] = []
    seen_keys = set()

    for item in manifest_info.get("selected", []):
        dataset_name = str(item.get("dataset_name") or item.get("dataset_slug") or "unknown")
        key = ("openml_curated", dataset_name)
        seen_keys.add(key)
        slice_rows = rows_by_dataset.get(key, [])
        statuses = sorted({str(r.get("status") or "unknown") for r in slice_rows})
        used_rows = [r for r in slice_rows if bool(r.get("enters_main_paper_comparison"))]
        methods = sorted({str(r.get("interval_method")) for r in used_rows if r.get("interval_method") is not None})
        audit_rows.append(
            {
                "dataset_or_source": dataset_name,
                "source_family": "openml_curated",
                "source_detail": item.get("dataset_slug"),
                "processing_status": "processed" if slice_rows else "manifest_only",
                "in_final_interval_comparisons": bool(used_rows),
                "n_slice_rows": len(slice_rows),
                "n_used_rows": len(used_rows),
                "status_values": "|".join(statuses),
                "interval_methods_seen": "|".join(methods),
                "downstream_table_refs": "|".join(table_refs),
                "downstream_figure_refs": "|".join(figure_refs),
                "notes": f"data_id={item.get('data_id')}; n_rows={item.get('n_rows')}; n_classes={item.get('n_classes')}",
            }
        )

    for err in manifest_info.get("errors", []):
        dataset_name = str(err.get("dataset") or "unknown")
        key = ("openml_curated", dataset_name)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        audit_rows.append(
            {
                "dataset_or_source": dataset_name,
                "source_family": "openml_curated",
                "source_detail": None,
                "processing_status": f"failed_{err.get('stage', 'unknown')}",
                "in_final_interval_comparisons": False,
                "n_slice_rows": 0,
                "n_used_rows": 0,
                "status_values": None,
                "interval_methods_seen": None,
                "downstream_table_refs": "dataset_source_audit.csv",
                "downstream_figure_refs": None,
                "notes": err.get("error"),
            }
        )

    for (source, dataset_name), slice_rows in sorted(rows_by_dataset.items()):
        if (source, dataset_name) in seen_keys:
            continue
        seen_keys.add((source, dataset_name))
        used_rows = [r for r in slice_rows if bool(r.get("enters_main_paper_comparison"))]
        statuses = sorted({str(r.get("status") or "unknown") for r in slice_rows})
        methods = sorted({str(r.get("interval_method")) for r in used_rows if r.get("interval_method") is not None})
        note_parts = []
        split_values = sorted({str(r.get("split_or_seed")) for r in slice_rows if r.get("split_or_seed") is not None})
        score_values = sorted({str(r.get("score_type")) for r in slice_rows if r.get("score_type") is not None})
        if split_values:
            note_parts.append(f"splits={','.join(split_values[:8])}")
        if score_values:
            note_parts.append(f"scores={','.join(score_values[:8])}")
        audit_rows.append(
            {
                "dataset_or_source": dataset_name,
                "source_family": source,
                "source_detail": dataset_name,
                "processing_status": "processed",
                "in_final_interval_comparisons": bool(used_rows),
                "n_slice_rows": len(slice_rows),
                "n_used_rows": len(used_rows),
                "status_values": "|".join(statuses),
                "interval_methods_seen": "|".join(methods),
                "downstream_table_refs": "|".join(table_refs),
                "downstream_figure_refs": "|".join(figure_refs),
                "notes": "; ".join(note_parts),
            }
        )

    if aggregate_rows:
        aggregate_methods = sorted({str(r.get("interval_method")) for r in aggregate_rows if r.get("interval_method") is not None})
        audit_rows.append(
            {
                "dataset_or_source": "aggregate_regimes",
                "source_family": "benchmark_aggregate",
                "source_detail": "task_01 aggregate metrics",
                "processing_status": "processed",
                "in_final_interval_comparisons": True,
                "n_slice_rows": len(aggregate_rows),
                "n_used_rows": len(aggregate_rows),
                "status_values": "aggregate",
                "interval_methods_seen": "|".join(aggregate_methods),
                "downstream_table_refs": "|".join(table_refs),
                "downstream_figure_refs": "|".join(figure_refs),
                "notes": "Derived from benchmark_aggregate_metrics.csv",
            }
        )
    return sorted(audit_rows, key=lambda x: (str(x["source_family"]), str(x["dataset_or_source"])))


def group_per_slice(rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, Any, Any, Any], List[Dict[str, Any]]]:
    grouped: Dict[Tuple[str, Any, Any, Any], List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[
            (
                str(row.get("interval_method")),
                row.get("accepted_set_size_n"),
                row.get("observed_errors_k"),
                row.get("alpha"),
            )
        ].append(row)
    return grouped


def method_summary_from_slices(per_slice_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped = group_per_slice([r for r in per_slice_rows if bool(r.get("enters_main_paper_comparison"))])
    summary_rows: List[Dict[str, Any]] = []
    for (method, n_value, k_value, alpha), rows in sorted(grouped.items()):
        upper_values = [float(r["upper_bound"]) for r in rows if r.get("upper_bound") is not None]
        width_values = [float(r["bound_width_or_proxy"]) for r in rows if r.get("bound_width_or_proxy") is not None]
        risk_values = [float(r["true_risk"]) for r in rows if r.get("true_risk") is not None]
        cov_values = [float(r["retained_coverage_proxy"]) for r in rows if r.get("retained_coverage_proxy") is not None]
        violation_values = [1.0 if bool(r.get("violation_flag")) else 0.0 for r in rows if r.get("violation_flag") is not None]
        violation_mean, violation_lo, violation_hi = bootstrap_mean_ci(violation_values)
        upper_mean, upper_lo, upper_hi = bootstrap_mean_ci(upper_values)
        width_mean, width_lo, width_hi = bootstrap_mean_ci(width_values)
        risk_mean, risk_lo, risk_hi = bootstrap_mean_ci(risk_values)
        cov_mean, cov_lo, cov_hi = bootstrap_mean_ci(cov_values)
        summary_rows.append(
            {
                "interval_method": method,
                "accepted_set_size_n": n_value,
                "observed_errors_k": k_value,
                "alpha": alpha,
                "n_regimes": len(rows),
                "violation_rate_mean": violation_mean,
                "violation_rate_ci_lo": violation_lo,
                "violation_rate_ci_hi": violation_hi,
                "mean_upper_bound": upper_mean,
                "upper_bound_ci_lo": upper_lo,
                "upper_bound_ci_hi": upper_hi,
                "mean_bound_width_or_proxy": width_mean,
                "bound_width_ci_lo": width_lo,
                "bound_width_ci_hi": width_hi,
                "mean_true_risk": risk_mean,
                "true_risk_ci_lo": risk_lo,
                "true_risk_ci_hi": risk_hi,
                "mean_retained_coverage_proxy": cov_mean,
                "retained_coverage_ci_lo": cov_lo,
                "retained_coverage_ci_hi": cov_hi,
            }
        )
    return summary_rows


def summarize_aggregate(aggregate_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    summary: List[Dict[str, Any]] = []
    for row in aggregate_rows:
        out = dict(row)
        violation_rate = out.get("violation_rate")
        alpha = out.get("alpha")
        if violation_rate is not None and alpha is not None:
            out["validity_margin"] = float(alpha) - float(violation_rate)
        else:
            out["validity_margin"] = None
        ci_span = None
        if out.get("violation_rate_bootstrap_lo") is not None and out.get("violation_rate_bootstrap_hi") is not None:
            ci_span = float(out["violation_rate_bootstrap_hi"]) - float(out["violation_rate_bootstrap_lo"])
        out["violation_bootstrap_ci_span"] = ci_span
        summary.append(out)
    return summary


def rank_methods(aggregate_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: Dict[Tuple[Any, Any, Any], List[Dict[str, Any]]] = defaultdict(list)
    for row in aggregate_rows:
        groups[(row.get("n_bin"), row.get("k_bin"), row.get("alpha"))].append(row)
    ranked_rows: List[Dict[str, Any]] = []
    for regime_key, rows in sorted(groups.items(), key=lambda kv: tuple("" if v is None else str(v) for v in kv[0])):
        ordered = sorted(
            rows,
            key=lambda r: (
                0 if (r.get("violation_rate") is not None and r.get("alpha") is not None and float(r["violation_rate"]) <= float(r["alpha"])) else 1,
                abs(float(r.get("mean_excess_over_alpha") or 0.0)),
                float(r.get("mean_bound_width_or_proxy") or float("inf")),
            ),
        )
        for idx, row in enumerate(ordered, start=1):
            ranked = dict(row)
            ranked["recommendation_rank"] = idx
            ranked["best_in_regime"] = idx == 1
            ranked_rows.append(ranked)
    return ranked_rows


def select_claims(
    audit_rows: Sequence[Dict[str, Any]],
    aggregate_rows: Sequence[Dict[str, Any]],
    results_summary: Dict[str, Any],
) -> Dict[str, Any]:
    source_counter = Counter(str(r.get("source_family")) for r in audit_rows if r.get("in_final_interval_comparisons"))
    methods = sorted({str(r.get("interval_method")) for r in aggregate_rows if r.get("interval_method") is not None})
    bootstrap_rows = [r for r in aggregate_rows if "bootstrap" in str(r.get("interval_method", ""))]
    classical_rows = [r for r in aggregate_rows if "bootstrap" not in str(r.get("interval_method", ""))]

    def safe_mean(rows: Sequence[Dict[str, Any]], key: str) -> Optional[float]:
        vals = [float(r[key]) for r in rows if r.get(key) is not None]
        return (sum(vals) / len(vals)) if vals else None

    bootstrap_violation = safe_mean(bootstrap_rows, "violation_rate")
    classical_violation = safe_mean(classical_rows, "violation_rate")
    bootstrap_width = safe_mean(bootstrap_rows, "mean_bound_width_or_proxy")
    classical_width = safe_mean(classical_rows, "mean_bound_width_or_proxy")

    confirmatory = []
    descriptive = []
    if bootstrap_violation is not None and classical_violation is not None:
        target = confirmatory if bootstrap_violation > classical_violation else descriptive
        target.append(
            {
                "claim": "Bootstrap-style interval methods have higher average violation than classical one-sided bounds in the available benchmark aggregate.",
                "support": {
                    "bootstrap_violation_mean": bootstrap_violation,
                    "classical_violation_mean": classical_violation,
                    "methods_considered": methods,
                },
                "evidence_scope": "aggregate benchmark regimes",
            }
        )
    if bootstrap_width is not None and classical_width is not None:
        descriptive.append(
            {
                "claim": "Any efficiency advantage for bootstrap methods should be framed descriptively because the real-data component is narrow and source-mixed.",
                "support": {
                    "bootstrap_width_mean": bootstrap_width,
                    "classical_width_mean": classical_width,
                    "comparison_sources": dict(source_counter),
                },
                "evidence_scope": "mixed synthetic and limited real-data evidence",
            }
        )

    task05 = results_summary.get("tasks", {}).get("task_05", {})
    dataset_meta = task05.get("dataset", {})
    descriptive.append(
        {
            "claim": "Transformer-based real-data results remain descriptive rather than confirmatory because they are drawn from a single text dataset/configuration.",
            "support": {
                "dataset_name": dataset_meta.get("dataset_name"),
                "dataset_config": dataset_meta.get("dataset_config"),
                "train_examples": dataset_meta.get("train_examples"),
                "source_validation_examples": dataset_meta.get("source_validation_examples"),
            },
            "evidence_scope": "single text-model dataset",
        }
    )

    task01_errors = results_summary.get("tasks", {}).get("task_01", {}).get("errors", [])
    if task01_errors:
        descriptive.append(
            {
                "claim": "Dataset accounting should explicitly mention curated-source attrition because some candidate OpenML datasets were excluded or failed to load.",
                "support": {"n_errors": len(task01_errors), "examples": task01_errors[:3]},
                "evidence_scope": "dataset curation and loading",
            }
        )

    return {
        "confirmatory_claims": confirmatory,
        "descriptive_claims": descriptive,
        "evidence_balance": {
            "sources_in_final_comparisons": dict(source_counter),
            "real_data_is_narrow": True,
        },
    }


def maybe_write_research_seed(
    aggregate_rows: Sequence[Dict[str, Any]],
    task01_dir: Path,
    out_dir: Path,
) -> Optional[Dict[str, Any]]:
    existing_seed_path = task01_dir / "research_seed.json"
    if existing_seed_path.exists():
        existing = read_json(existing_seed_path)
        write_json(out_dir / "research_seed.json", existing)
        return existing

    candidates = []
    by_regime: Dict[Tuple[Any, Any, Any], List[Dict[str, Any]]] = defaultdict(list)
    for row in aggregate_rows:
        by_regime[(row.get("n_bin"), row.get("k_bin"), row.get("alpha"))].append(row)

    for regime, rows in by_regime.items():
        boot = [r for r in rows if "bootstrap" in str(r.get("interval_method", ""))]
        classical = [r for r in rows if "bootstrap" not in str(r.get("interval_method", ""))]
        boot_mean = statistics.fmean([float(r["violation_rate"]) for r in boot if r.get("violation_rate") is not None]) if boot else None
        class_mean = statistics.fmean([float(r["violation_rate"]) for r in classical if r.get("violation_rate") is not None]) if classical else None
        if boot_mean is not None and class_mean is not None and boot_mean - class_mean >= 0.20:
            candidates.append(
                {
                    "title": f"Bootstrap violation gap in regime n={regime[0]}, k={regime[1]}, alpha={regime[2]}",
                    "summary": "Bootstrap methods are materially less valid than classical one-sided intervals in this regime.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "n_bin": regime[0],
                        "k_bin": regime[1],
                        "alpha": regime[2],
                        "bootstrap_violation_mean": boot_mean,
                        "classical_violation_mean": class_mean,
                    },
                    "follow_up_questions": [
                        "Is the gap concentrated in boundary-count slices or broad across scores and sources?",
                        "Does smoothing or Bayesian shrinkage recover validity without giving up too much efficiency?",
                    ],
                    "tags": ["intervals", "bootstrap", "validity", "regime-stratified"],
                    "confidence": "medium",
                    "evidence_paths": [
                        "benchmark_aggregate_metrics.csv",
                        "benchmark_per_slice.csv",
                    ],
                }
            )
    if candidates:
        write_json(out_dir / "research_seeds.json", candidates)
        return candidates[0]
    return None


def plot_regime_lines(aggregate_rows: Sequence[Dict[str, Any]], out_path: Path) -> bool:
    if plt is None:
        return plot_regime_lines_svg(aggregate_rows, out_path.with_suffix(".svg"))
    alpha_target = 0.1
    rows = [r for r in aggregate_rows if r.get("alpha") == alpha_target]
    if not rows:
        rows = list(aggregate_rows)
    bins = sorted({str(r.get("n_bin")) for r in rows})
    methods = sorted({str(r.get("interval_method")) for r in rows})
    x_map = {label: idx for idx, label in enumerate(bins)}
    fig, axes = plt.subplots(2, 1, figsize=(10, 9), sharex=True)
    colors = {}
    for idx, method in enumerate(methods):
        color = plt.cm.tab10(idx % 10)
        colors[method] = color
        xs = []
        ys_v = []
        ys_w = []
        for label in bins:
            method_rows = [r for r in rows if str(r.get("interval_method")) == method and str(r.get("n_bin")) == label]
            if not method_rows:
                continue
            xs.append(x_map[label])
            ys_v.append(statistics.fmean([float(r["violation_rate"]) for r in method_rows if r.get("violation_rate") is not None]))
            ys_w.append(statistics.fmean([float(r["mean_bound_width_or_proxy"]) for r in method_rows if r.get("mean_bound_width_or_proxy") is not None]))
        if xs:
            axes[0].plot(xs, ys_v, marker="o", label=method, color=color, linewidth=2)
            axes[1].plot(xs, ys_w, marker="o", label=method, color=color, linewidth=2)
    axes[0].set_ylabel("Violation rate")
    axes[1].set_ylabel("Mean width/proxy")
    axes[1].set_xlabel("Accepted-set size bin")
    axes[0].axhline(alpha_target, color="black", linestyle="--", linewidth=1, label=f"alpha={alpha_target}")
    axes[0].set_title("Method behavior versus accepted-set size")
    axes[1].set_title("Efficiency proxy versus accepted-set size")
    axes[1].set_xticks(list(x_map.values()), list(x_map.keys()), rotation=25, ha="right")
    axes[0].legend(loc="upper right", fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_alpha_panels(aggregate_rows: Sequence[Dict[str, Any]], out_path: Path) -> bool:
    if plt is None:
        return plot_alpha_panels_svg(aggregate_rows, out_path.with_suffix(".svg"))
    methods = sorted({str(r.get("interval_method")) for r in aggregate_rows})
    alpha_values = sorted({r.get("alpha") for r in aggregate_rows if r.get("alpha") is not None})
    if not methods or not alpha_values:
        return False
    fig, ax = plt.subplots(figsize=(10, 5))
    x_map = {float(alpha): idx for idx, alpha in enumerate(alpha_values)}
    for idx, method in enumerate(methods):
        xs = []
        ys = []
        yerr_lo = []
        yerr_hi = []
        for alpha in alpha_values:
            subset = [r for r in aggregate_rows if str(r.get("interval_method")) == method and r.get("alpha") == alpha]
            if not subset:
                continue
            xs.append(x_map[float(alpha)])
            mean_v = statistics.fmean([float(r["violation_rate"]) for r in subset if r.get("violation_rate") is not None])
            lo_v = statistics.fmean([float(r["violation_rate_bootstrap_lo"]) for r in subset if r.get("violation_rate_bootstrap_lo") is not None])
            hi_v = statistics.fmean([float(r["violation_rate_bootstrap_hi"]) for r in subset if r.get("violation_rate_bootstrap_hi") is not None])
            ys.append(mean_v)
            yerr_lo.append(max(mean_v - lo_v, 0.0))
            yerr_hi.append(max(hi_v - mean_v, 0.0))
        if xs:
            ax.errorbar(xs, ys, yerr=[yerr_lo, yerr_hi], marker="o", linewidth=1.8, capsize=3, label=method)
    ax.plot(list(x_map.values()), [float(a) for a in alpha_values], color="black", linestyle="--", linewidth=1, label="nominal alpha")
    ax.set_xticks(list(x_map.values()), [str(a) for a in alpha_values])
    ax.set_xlabel("Alpha")
    ax.set_ylabel("Violation rate")
    ax.set_title("Violation rate versus alpha")
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_k_stratified(aggregate_rows: Sequence[Dict[str, Any]], out_path: Path) -> bool:
    if plt is None:
        return plot_k_stratified_svg(aggregate_rows, out_path.with_suffix(".svg"))
    methods = sorted({str(r.get("interval_method")) for r in aggregate_rows})
    k_bins = sorted({str(r.get("k_bin")) for r in aggregate_rows})
    if not methods or not k_bins:
        return False
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    x_map = {label: idx for idx, label in enumerate(k_bins)}
    for method in methods:
        xs = []
        ys_v = []
        ys_u = []
        for k_bin in k_bins:
            subset = [r for r in aggregate_rows if str(r.get("interval_method")) == method and str(r.get("k_bin")) == k_bin]
            if not subset:
                continue
            xs.append(x_map[k_bin])
            ys_v.append(statistics.fmean([float(r["violation_rate"]) for r in subset if r.get("violation_rate") is not None]))
            ys_u.append(statistics.fmean([float(r["mean_upper_bound"]) for r in subset if r.get("mean_upper_bound") is not None]))
        if xs:
            axes[0].plot(xs, ys_v, marker="o", linewidth=2, label=method)
            axes[1].plot(xs, ys_u, marker="o", linewidth=2, label=method)
    axes[0].set_title("Violation rate versus observed-error bin")
    axes[1].set_title("Upper bound versus observed-error bin")
    for ax in axes:
        ax.set_xticks(list(x_map.values()), list(x_map.keys()), rotation=20, ha="right")
        ax.set_xlabel("Observed errors k bin")
    axes[0].set_ylabel("Violation rate")
    axes[1].set_ylabel("Mean upper bound")
    axes[0].legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return True


def plot_bootstrap_failure_onset(aggregate_rows: Sequence[Dict[str, Any]], out_path: Path) -> bool:
    if plt is None:
        return plot_bootstrap_failure_onset_svg(aggregate_rows, out_path.with_suffix(".svg"))
    bootstrap_rows = [r for r in aggregate_rows if "bootstrap" in str(r.get("interval_method", ""))]
    classical_rows = [r for r in aggregate_rows if "bootstrap" not in str(r.get("interval_method", ""))]
    if not bootstrap_rows or not classical_rows:
        return False
    paired = []
    classical_by_regime = defaultdict(list)
    for row in classical_rows:
        classical_by_regime[(row.get("n_bin"), row.get("k_bin"), row.get("alpha"))].append(row)
    for row in bootstrap_rows:
        regime = (row.get("n_bin"), row.get("k_bin"), row.get("alpha"))
        reference = classical_by_regime.get(regime)
        if not reference:
            continue
        classical_mean = statistics.fmean([float(r["violation_rate"]) for r in reference if r.get("violation_rate") is not None])
        boot_violation = row.get("violation_rate")
        if boot_violation is None:
            continue
        paired.append(
            {
                "method": str(row.get("interval_method")),
                "n_bin": str(row.get("n_bin")),
                "k_bin": str(row.get("k_bin")),
                "alpha": float(row.get("alpha")),
                "gap": float(boot_violation) - classical_mean,
            }
        )
    if not paired:
        return False
    paired.sort(key=lambda x: (x["alpha"], x["n_bin"], x["k_bin"], x["method"]))
    labels = [f"{p['method']}\n{p['n_bin']}/{p['k_bin']}\na={p['alpha']}" for p in paired[:24]]
    gaps = [p["gap"] for p in paired[:24]]
    fig, ax = plt.subplots(figsize=(14, 6))
    colors = ["#c62828" if g > 0.05 else "#1565c0" for g in gaps]
    ax.bar(range(len(gaps)), gaps, color=colors)
    ax.axhline(0.0, color="black", linewidth=1)
    ax.set_xticks(range(len(labels)), labels, rotation=70, ha="right")
    ax.set_ylabel("Bootstrap minus classical violation rate")
    ax.set_title("Bootstrap failure onset by regime")
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return True


def color_cycle(index: int) -> str:
    palette = ["#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02", "#a6761d", "#666666"]
    return palette[index % len(palette)]


def svg_header(width: int, height: int, title: str) -> List[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<title>{escape(title)}</title>',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222} .small{font-size:11px} .axis{stroke:#444;stroke-width:1} .grid{stroke:#ddd;stroke-width:1} .legend{font-size:11px}</style>',
    ]


def svg_footer() -> List[str]:
    return ["</svg>"]


def plot_regime_lines_svg(aggregate_rows: Sequence[Dict[str, Any]], out_path: Path) -> bool:
    rows = [r for r in aggregate_rows if r.get("alpha") == 0.1] or list(aggregate_rows)
    bins = sorted({str(r.get("n_bin")) for r in rows})
    methods = sorted({str(r.get("interval_method")) for r in rows})
    if not bins or not methods:
        return False
    width, height = 1100, 760
    margin = 80
    inner_w = width - 2 * margin
    panel_h = 250
    svg = svg_header(width, height, "Method behavior versus accepted-set size")
    panels = [
        ("Violation rate", "violation_rate", 80),
        ("Mean width/proxy", "mean_bound_width_or_proxy", 390),
    ]
    for title, key, top in panels:
        svg.append(f'<text x="{width/2:.0f}" y="{top-25}" text-anchor="middle">{escape(title)}</text>')
        svg.append(f'<line class="axis" x1="{margin}" y1="{top+panel_h}" x2="{width-margin}" y2="{top+panel_h}"/>')
        svg.append(f'<line class="axis" x1="{margin}" y1="{top}" x2="{margin}" y2="{top+panel_h}"/>')
        values = [float(r[key]) for r in rows if r.get(key) is not None]
        if not values:
            continue
        max_v = max(values) if max(values) > 0 else 1.0
        for g in range(5):
            y = top + panel_h - g * panel_h / 4
            label = max_v * g / 4
            svg.append(f'<line class="grid" x1="{margin}" y1="{y:.1f}" x2="{width-margin}" y2="{y:.1f}"/>')
            svg.append(f'<text class="small" x="{margin-10}" y="{y+4:.1f}" text-anchor="end">{label:.2f}</text>')
        for idx, method in enumerate(methods):
            points = []
            for i, bin_label in enumerate(bins):
                subset = [r for r in rows if str(r.get("interval_method")) == method and str(r.get("n_bin")) == bin_label and r.get(key) is not None]
                if not subset:
                    continue
                mean_v = statistics.fmean([float(r[key]) for r in subset])
                x = margin + (i / max(len(bins) - 1, 1)) * inner_w
                y = top + panel_h - (mean_v / max_v) * panel_h
                points.append((x, y))
            if points:
                pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
                svg.append(f'<polyline fill="none" stroke="{color_cycle(idx)}" stroke-width="2" points="{pts}"/>')
                for x, y in points:
                    svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color_cycle(idx)}"/>')
        for i, bin_label in enumerate(bins):
            x = margin + (i / max(len(bins) - 1, 1)) * inner_w
            svg.append(f'<text class="small" x="{x:.1f}" y="{top+panel_h+18}" text-anchor="middle">{escape(bin_label)}</text>')
    legend_y = 690
    for idx, method in enumerate(methods):
        x = 90 + (idx % 4) * 240
        y = legend_y + (idx // 4) * 20
        svg.append(f'<line x1="{x}" y1="{y}" x2="{x+20}" y2="{y}" stroke="{color_cycle(idx)}" stroke-width="2"/>')
        svg.append(f'<text class="legend" x="{x+28}" y="{y+4}">{escape(method)}</text>')
    svg.extend(svg_footer())
    out_path.write_text("\n".join(svg), encoding="utf-8")
    return True


def plot_alpha_panels_svg(aggregate_rows: Sequence[Dict[str, Any]], out_path: Path) -> bool:
    methods = sorted({str(r.get("interval_method")) for r in aggregate_rows})
    alpha_values = sorted({float(r.get("alpha")) for r in aggregate_rows if r.get("alpha") is not None})
    if not methods or not alpha_values:
        return False
    width, height = 1000, 520
    margin = 80
    inner_w = width - 2 * margin
    inner_h = 320
    top = 100
    values = [float(r["violation_rate"]) for r in aggregate_rows if r.get("violation_rate") is not None]
    max_v = max(values + alpha_values) if values else max(alpha_values)
    svg = svg_header(width, height, "Violation rate versus alpha")
    svg.append(f'<text x="{width/2:.0f}" y="40" text-anchor="middle">Violation rate versus alpha</text>')
    svg.append(f'<line class="axis" x1="{margin}" y1="{top+inner_h}" x2="{width-margin}" y2="{top+inner_h}"/>')
    svg.append(f'<line class="axis" x1="{margin}" y1="{top}" x2="{margin}" y2="{top+inner_h}"/>')
    for g in range(5):
        y = top + inner_h - g * inner_h / 4
        label = max_v * g / 4
        svg.append(f'<line class="grid" x1="{margin}" y1="{y:.1f}" x2="{width-margin}" y2="{y:.1f}"/>')
        svg.append(f'<text class="small" x="{margin-10}" y="{y+4:.1f}" text-anchor="end">{label:.2f}</text>')
    xs_nom = []
    for i, alpha in enumerate(alpha_values):
        x = margin + (i / max(len(alpha_values) - 1, 1)) * inner_w
        xs_nom.append((x, top + inner_h - (alpha / max_v) * inner_h))
        svg.append(f'<text class="small" x="{x:.1f}" y="{top+inner_h+18}" text-anchor="middle">{alpha:.2f}</text>')
    svg.append(f'<polyline fill="none" stroke="#111" stroke-dasharray="4 4" stroke-width="1.5" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in xs_nom)}"/>')
    for idx, method in enumerate(methods):
        points = []
        for i, alpha in enumerate(alpha_values):
            subset = [r for r in aggregate_rows if str(r.get("interval_method")) == method and r.get("alpha") == alpha and r.get("violation_rate") is not None]
            if not subset:
                continue
            mean_v = statistics.fmean([float(r["violation_rate"]) for r in subset])
            x = margin + (i / max(len(alpha_values) - 1, 1)) * inner_w
            y = top + inner_h - (mean_v / max_v) * inner_h
            points.append((x, y))
        if points:
            svg.append(f'<polyline fill="none" stroke="{color_cycle(idx)}" stroke-width="2" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}"/>')
    for idx, method in enumerate(methods):
        x = 90 + (idx % 4) * 220
        y = 460 + (idx // 4) * 18
        svg.append(f'<line x1="{x}" y1="{y}" x2="{x+18}" y2="{y}" stroke="{color_cycle(idx)}" stroke-width="2"/>')
        svg.append(f'<text class="legend" x="{x+24}" y="{y+4}">{escape(method)}</text>')
    svg.extend(svg_footer())
    out_path.write_text("\n".join(svg), encoding="utf-8")
    return True


def plot_k_stratified_svg(aggregate_rows: Sequence[Dict[str, Any]], out_path: Path) -> bool:
    methods = sorted({str(r.get("interval_method")) for r in aggregate_rows})
    k_bins = sorted({str(r.get("k_bin")) for r in aggregate_rows})
    if not methods or not k_bins:
        return False
    width, height = 1100, 760
    margin = 80
    inner_w = width - 2 * margin
    panel_h = 250
    svg = svg_header(width, height, "Method behavior versus observed-error bins")
    panels = [
        ("Violation rate", "violation_rate", 80),
        ("Mean upper bound", "mean_upper_bound", 390),
    ]
    for title, key, top in panels:
        svg.append(f'<text x="{width/2:.0f}" y="{top-25}" text-anchor="middle">{escape(title)}</text>')
        svg.append(f'<line class="axis" x1="{margin}" y1="{top+panel_h}" x2="{width-margin}" y2="{top+panel_h}"/>')
        svg.append(f'<line class="axis" x1="{margin}" y1="{top}" x2="{margin}" y2="{top+panel_h}"/>')
        values = [float(r[key]) for r in aggregate_rows if r.get(key) is not None]
        max_v = max(values) if values and max(values) > 0 else 1.0
        for idx, method in enumerate(methods):
            pts = []
            for i, label in enumerate(k_bins):
                subset = [r for r in aggregate_rows if str(r.get("interval_method")) == method and str(r.get("k_bin")) == label and r.get(key) is not None]
                if not subset:
                    continue
                mean_v = statistics.fmean([float(r[key]) for r in subset])
                x = margin + (i / max(len(k_bins) - 1, 1)) * inner_w
                y = top + panel_h - (mean_v / max_v) * panel_h
                pts.append((x, y))
            if pts:
                svg.append(f'<polyline fill="none" stroke="{color_cycle(idx)}" stroke-width="2" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}"/>')
        for i, label in enumerate(k_bins):
            x = margin + (i / max(len(k_bins) - 1, 1)) * inner_w
            svg.append(f'<text class="small" x="{x:.1f}" y="{top+panel_h+18}" text-anchor="middle">{escape(label)}</text>')
    svg.extend(svg_footer())
    out_path.write_text("\n".join(svg), encoding="utf-8")
    return True


def plot_bootstrap_failure_onset_svg(aggregate_rows: Sequence[Dict[str, Any]], out_path: Path) -> bool:
    bootstrap_rows = [r for r in aggregate_rows if "bootstrap" in str(r.get("interval_method", ""))]
    classical_rows = [r for r in aggregate_rows if "bootstrap" not in str(r.get("interval_method", ""))]
    if not bootstrap_rows or not classical_rows:
        return False
    classical_by_regime = defaultdict(list)
    for row in classical_rows:
        classical_by_regime[(row.get("n_bin"), row.get("k_bin"), row.get("alpha"))].append(row)
    paired = []
    for row in bootstrap_rows:
        key = (row.get("n_bin"), row.get("k_bin"), row.get("alpha"))
        ref = classical_by_regime.get(key)
        if not ref or row.get("violation_rate") is None:
            continue
        ref_mean = statistics.fmean([float(r["violation_rate"]) for r in ref if r.get("violation_rate") is not None])
        paired.append((f"{row.get('interval_method')}|{row.get('n_bin')}|{row.get('k_bin')}|{row.get('alpha')}", float(row["violation_rate"]) - ref_mean))
    paired = paired[:24]
    if not paired:
        return False
    width, height = 1400, 700
    margin = 80
    inner_w = width - 2 * margin
    inner_h = 360
    top = 80
    max_abs = max(abs(v) for _, v in paired) or 1.0
    baseline = top + inner_h / 2
    svg = svg_header(width, height, "Bootstrap failure onset by regime")
    svg.append(f'<text x="{width/2:.0f}" y="40" text-anchor="middle">Bootstrap minus classical violation rate</text>')
    svg.append(f'<line class="axis" x1="{margin}" y1="{baseline}" x2="{width-margin}" y2="{baseline}"/>')
    svg.append(f'<line class="axis" x1="{margin}" y1="{top}" x2="{margin}" y2="{top+inner_h}"/>')
    bar_w = inner_w / max(len(paired), 1) * 0.75
    for i, (label, gap) in enumerate(paired):
        x = margin + (i + 0.5) * inner_w / len(paired)
        y = baseline - (gap / max_abs) * (inner_h / 2 - 15)
        rect_y = min(y, baseline)
        rect_h = abs(baseline - y)
        color = "#c62828" if gap > 0 else "#1565c0"
        svg.append(f'<rect x="{x-bar_w/2:.1f}" y="{rect_y:.1f}" width="{bar_w:.1f}" height="{rect_h:.1f}" fill="{color}"/>')
        short_label = label.replace("|", "\n")
        parts = short_label.split("\n")
        for j, part in enumerate(parts[:3]):
            svg.append(f'<text class="small" x="{x:.1f}" y="{top+inner_h+18 + j*12:.1f}" text-anchor="middle">{escape(part)}</text>')
    svg.extend(svg_footer())
    out_path.write_text("\n".join(svg), encoding="utf-8")
    return True


def main() -> int:
    paths = project_paths()
    task_dir = paths["task_dir"]
    task01_dir = paths["task01_dir"]
    safe_print("[info] task_dir=", task_dir)
    safe_print("[info] task01_dir=", task01_dir)

    try:
        benchmark_aggregate_path = task01_dir / "benchmark_aggregate_metrics.csv"
        benchmark_slice_path = task01_dir / "benchmark_per_slice.csv"
        if not benchmark_aggregate_path.exists():
            raise FileNotFoundError(f"Missing aggregate metrics: {benchmark_aggregate_path}")
        if not benchmark_slice_path.exists():
            raise FileNotFoundError(f"Missing per-slice metrics: {benchmark_slice_path}")

        results_summary = read_json(paths["results_summary"]) if paths["results_summary"].exists() else {}
        manifest_info = load_manifest_like(results_summary, task01_dir)

        safe_print("[info] loading benchmark CSV files")
        aggregate_rows = read_csv_rows(benchmark_aggregate_path)
        per_slice_rows = read_csv_rows(benchmark_slice_path)
        safe_print(f"[info] aggregate_rows={len(aggregate_rows)} per_slice_rows={len(per_slice_rows)}")

        field_prefix_report = {}
        if per_slice_rows:
            sample_keys = list(per_slice_rows[0].keys())
            for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]:
                field_prefix_report[prefix.rstrip('_')] = sorted([k for k in sample_keys if k.startswith(prefix)])

        figure_files = [
            "figure_regime_vs_n.svg" if plt is None else "figure_regime_vs_n.png",
            "figure_violation_vs_alpha.svg" if plt is None else "figure_violation_vs_alpha.png",
            "figure_regime_vs_k.svg" if plt is None else "figure_regime_vs_k.png",
            "figure_bootstrap_failure_onset.svg" if plt is None else "figure_bootstrap_failure_onset.png",
        ]
        table_files = [
            "dataset_source_audit.csv",
            "interval_validity_summary.csv",
            "interval_efficiency_summary.csv",
            "regime_method_ranking.csv",
        ]

        safe_print("[info] building audit and summary tables")
        audit_rows = build_audit_table(per_slice_rows, aggregate_rows, manifest_info, figure_files, table_files)
        summary_rows = method_summary_from_slices(per_slice_rows)
        aggregate_summary_rows = summarize_aggregate(aggregate_rows)
        ranking_rows = rank_methods(aggregate_rows)

        validity_rows = []
        efficiency_rows = []
        for row in summary_rows:
            validity_rows.append(
                {
                    "interval_method": row["interval_method"],
                    "accepted_set_size_n": row["accepted_set_size_n"],
                    "observed_errors_k": row["observed_errors_k"],
                    "alpha": row["alpha"],
                    "n_regimes": row["n_regimes"],
                    "violation_rate_mean": row["violation_rate_mean"],
                    "violation_rate_ci_lo": row["violation_rate_ci_lo"],
                    "violation_rate_ci_hi": row["violation_rate_ci_hi"],
                    "mean_true_risk": row["mean_true_risk"],
                    "true_risk_ci_lo": row["true_risk_ci_lo"],
                    "true_risk_ci_hi": row["true_risk_ci_hi"],
                }
            )
            efficiency_rows.append(
                {
                    "interval_method": row["interval_method"],
                    "accepted_set_size_n": row["accepted_set_size_n"],
                    "observed_errors_k": row["observed_errors_k"],
                    "alpha": row["alpha"],
                    "n_regimes": row["n_regimes"],
                    "mean_upper_bound": row["mean_upper_bound"],
                    "upper_bound_ci_lo": row["upper_bound_ci_lo"],
                    "upper_bound_ci_hi": row["upper_bound_ci_hi"],
                    "mean_bound_width_or_proxy": row["mean_bound_width_or_proxy"],
                    "bound_width_ci_lo": row["bound_width_ci_lo"],
                    "bound_width_ci_hi": row["bound_width_ci_hi"],
                    "mean_retained_coverage_proxy": row["mean_retained_coverage_proxy"],
                    "retained_coverage_ci_lo": row["retained_coverage_ci_lo"],
                    "retained_coverage_ci_hi": row["retained_coverage_ci_hi"],
                }
            )

        write_csv(task_dir / "dataset_source_audit.csv", audit_rows, list(audit_rows[0].keys()) if audit_rows else ["dataset_or_source"])
        write_csv(task_dir / "interval_validity_summary.csv", validity_rows, list(validity_rows[0].keys()) if validity_rows else ["interval_method"])
        write_csv(task_dir / "interval_efficiency_summary.csv", efficiency_rows, list(efficiency_rows[0].keys()) if efficiency_rows else ["interval_method"])
        write_csv(task_dir / "regime_method_ranking.csv", ranking_rows, list(ranking_rows[0].keys()) if ranking_rows else ["interval_method"])
        write_csv(task_dir / "aggregate_regime_summary.csv", aggregate_summary_rows, list(aggregate_summary_rows[0].keys()) if aggregate_summary_rows else ["interval_method"])

        safe_print("[info] rendering figures")
        rendered_figures = []
        for name, fn in [
            ("figure_regime_vs_n.png", plot_regime_lines),
            ("figure_violation_vs_alpha.png", plot_alpha_panels),
            ("figure_regime_vs_k.png", plot_k_stratified),
            ("figure_bootstrap_failure_onset.png", plot_bootstrap_failure_onset),
        ]:
            try:
                if fn(aggregate_rows, task_dir / name):
                    rendered_figures.append(name if plt is not None else str(Path(name).with_suffix(".svg")))
            except Exception as exc:
                safe_print(f"[warn] failed to render {name}: {exc}")

        safe_print("[info] writing claim discipline summary")
        claim_summary = select_claims(audit_rows, aggregate_rows, results_summary)
        write_json(task_dir / "claim_discipline_summary.json", claim_summary)

        seed_obj = maybe_write_research_seed(aggregate_rows, task01_dir, task_dir)

        benchmark_methods = sorted({str(r.get("interval_method")) for r in aggregate_rows if r.get("interval_method") is not None})
        source_usage = Counter(str(r.get("source_family")) for r in audit_rows if r.get("in_final_interval_comparisons"))
        processed_counts = Counter(str(r.get("processing_status")) for r in audit_rows)
        bootstrap_rows = [r for r in aggregate_rows if "bootstrap" in str(r.get("interval_method", ""))]
        classical_rows = [r for r in aggregate_rows if "bootstrap" not in str(r.get("interval_method", ""))]
        bootstrap_validity = normal_approx_ci(
            sum(1 for r in bootstrap_rows if r.get("violation_rate") is not None and r.get("alpha") is not None and float(r["violation_rate"]) <= float(r["alpha"])),
            len(bootstrap_rows),
        )
        classical_validity = normal_approx_ci(
            sum(1 for r in classical_rows if r.get("violation_rate") is not None and r.get("alpha") is not None and float(r["violation_rate"]) <= float(r["alpha"])),
            len(classical_rows),
        )

        results = {
            "generated_from": {
                "task_dir": str(task_dir),
                "task01_dir": str(task01_dir),
                "aggregate_metrics": str(benchmark_aggregate_path),
                "per_slice_metrics": str(benchmark_slice_path),
                "results_summary": str(paths["results_summary"]) if paths["results_summary"].exists() else None,
            },
            "schema_report": {
                "aggregate_columns": list(aggregate_rows[0].keys()) if aggregate_rows else [],
                "per_slice_columns": list(per_slice_rows[0].keys()) if per_slice_rows else [],
                "metric_family_columns": field_prefix_report,
            },
            "counts": {
                "audit_rows": len(audit_rows),
                "aggregate_rows": len(aggregate_rows),
                "per_slice_rows": len(per_slice_rows),
                "rendered_figures": len(rendered_figures),
                "processed_status_counts": dict(processed_counts),
                "source_usage_in_final_comparisons": dict(source_usage),
            },
            "method_overview": {
                "interval_methods": benchmark_methods,
                "bootstrap_regime_validity_share": {
                    "mean": bootstrap_validity[0],
                    "ci_lo": bootstrap_validity[1],
                    "ci_hi": bootstrap_validity[2],
                },
                "classical_regime_validity_share": {
                    "mean": classical_validity[0],
                    "ci_lo": classical_validity[1],
                    "ci_hi": classical_validity[2],
                },
            },
            "outputs": {
                "tables": table_files + ["aggregate_regime_summary.csv", "claim_discipline_summary.json"],
                "figures": rendered_figures,
            },
            "claim_discipline_summary": claim_summary,
        }
        if seed_obj is not None:
            results["research_seed"] = seed_obj
        write_json(task_dir / "results.json", results)

        safe_print("[done] wrote results.json and paper-ready artifacts")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(task_dir / "results.json", error_payload)
        safe_print("[error]", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())