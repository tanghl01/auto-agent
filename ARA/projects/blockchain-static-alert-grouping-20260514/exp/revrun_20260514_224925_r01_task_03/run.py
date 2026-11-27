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
import sys
import traceback
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def coerce_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if math.isnan(float(value)) or math.isinf(float(value)):
            return None
        return float(value)
    if isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return None
        if math.isnan(number) or math.isinf(number):
            return None
        return number
    return None


def discover_metric_keys(obj: Any, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for key, value in obj.items():
            full_key = f"{prefix}.{key}" if prefix else str(key)
            if is_number(value):
                keys.add(full_key)
            elif isinstance(value, (dict, list)):
                keys.update(discover_metric_keys(value, full_key))
    elif isinstance(obj, list):
        for index, value in enumerate(obj[:10]):
            list_prefix = f"{prefix}[{index}]"
            keys.update(discover_metric_keys(value, list_prefix))
    return keys


def choose_metric(available: set[str], candidates: list[str]) -> str | None:
    for candidate in candidates:
        if candidate in available:
            return candidate
    return None


def metric_label(metric: str) -> str:
    return (
        metric.replace("_", " ")
        .replace("ari", "ARI")
        .replace("f1", "F1")
        .replace("lopo", "LOPO")
        .title()
        .replace("Ari", "ARI")
        .replace("F1", "F1")
    )


def fmt_metric(value: Any, digits: int = 3) -> str:
    number = coerce_float(value)
    if number is None:
        return "NA"
    return f"{number:.{digits}f}"


def relative_path(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def collect_candidate_artifacts(task_dir: Path, project_root: Path) -> dict[str, Path]:
    exp_dir = task_dir.parent
    candidates = {
        "task1_results": exp_dir / "revrun_20260514_224925_r01_task_01" / "results.json",
        "task1_ablation": exp_dir / "revrun_20260514_224925_r01_task_01" / "leakage_free_ablation_metrics.json",
        "task1_loco": exp_dir / "revrun_20260514_224925_r01_task_01" / "channel_leave_one_out_metrics.json",
        "task2_results": exp_dir / "revrun_20260514_224925_r01_task_02" / "results.json",
        "task2_protocol": exp_dir / "revrun_20260514_224925_r01_task_02" / "baseline_vs_main_by_protocol.json",
        "task2_lopo": exp_dir / "revrun_20260514_224925_r01_task_02" / "lopo_robustness_summary.json",
        "prior_final_metrics": exp_dir / "task_06" / "final_metrics.json",
        "prior_final_tables": exp_dir / "task_06" / "final_tables.csv",
        "results_summary": exp_dir / "results_summary.json",
        "execution_report": exp_dir / "execution_report.json",
    }
    return {name: path for name, path in candidates.items() if path.exists()}


def build_primary_comparison_rows(
    ablation: dict[str, Any],
    protocol_data: dict[str, Any],
    prior_metrics: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, float]]]:
    rows: list[dict[str, Any]] = []
    plot_metrics: dict[str, dict[str, float]] = {}

    conditions: list[tuple[str, str, dict[str, Any], str]] = []
    if prior_metrics:
        evidence = prior_metrics.get("grouping_fidelity", {}).get("evidence_aware")
        if isinstance(evidence, dict):
            conditions.append(("headline_comparison", "Old pooled draft headline", evidence, "prior_draft"))
    global_metrics = protocol_data.get("global_reference_subset_metrics", {})
    main_metrics = global_metrics.get("main")
    baseline_metrics = global_metrics.get("baseline")
    if isinstance(main_metrics, dict):
        conditions.append(("headline_comparison", "Leakage-free main", main_metrics, "task_01/task_02"))
    if isinstance(baseline_metrics, dict):
        conditions.append(("headline_comparison", "Stronger structural baseline", baseline_metrics, "task_02"))
    if isinstance(ablation, dict) and main_metrics is not ablation:
        conditions.append(("headline_comparison", "Leakage-free ablation file", ablation, "task_01"))

    selected_metrics = [
        "adjusted_rand_index",
        "pair_f1",
        "exact_group_recovery_rate",
        "split_reference_group_rate",
        "alert_reduction_rate",
    ]

    for section, condition_name, metrics, source in conditions:
        plot_metrics[condition_name] = {}
        for metric in selected_metrics:
            value = coerce_float(metrics.get(metric))
            if value is None:
                continue
            plot_metrics[condition_name][metric] = value
            rows.append(
                {
                    "section": section,
                    "table": "main_comparison",
                    "condition": condition_name,
                    "metric": metric,
                    "value": value,
                    "formatted_value": fmt_metric(value),
                    "source": source,
                }
            )
    return rows, plot_metrics


def build_leave_one_out_rows(loco: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    records: list[dict[str, Any]] = []
    for entry in loco:
        record = {
            "disabled_channel": entry.get("disabled_channel", "unknown"),
            "retention_rate": coerce_float(entry.get("retention_rate")),
        }
        for key in sorted(entry):
            if key.startswith("delta_"):
                record[key] = coerce_float(entry.get(key))
        records.append(record)
    loco_df = pd.DataFrame(records)
    sort_key = "delta_pair_f1_from_combined" if "delta_pair_f1_from_combined" in loco_df.columns else None
    if sort_key:
        loco_df = loco_df.sort_values(sort_key)
    for _, row in loco_df.iterrows():
        base = {
            "section": "ablation_detail",
            "table": "leave_one_out",
            "condition": row["disabled_channel"],
            "source": "task_01",
        }
        for column in loco_df.columns:
            if column == "disabled_channel":
                continue
            value = coerce_float(row[column])
            if value is None:
                continue
            out = dict(base)
            out["metric"] = column
            out["value"] = value
            out["formatted_value"] = fmt_metric(value)
            rows.append(out)
    return rows, loco_df


def build_protocol_rows(protocol_compare: dict[str, Any], lopo_summary: dict[str, Any]) -> tuple[list[dict[str, Any]], pd.DataFrame]:
    rows: list[dict[str, Any]] = []
    protocol_rows = protocol_compare.get("per_protocol", [])
    lopo_rows = lopo_summary.get("held_out_protocol_metrics", [])

    compare_df = pd.DataFrame(protocol_rows)
    lopo_df = pd.DataFrame(lopo_rows)

    if not compare_df.empty:
        flattened_compare = []
        for entry in protocol_rows:
            flat = {
                "protocol": entry.get("protocol"),
                "alert_count": entry.get("alert_count"),
                "reference_group_count": entry.get("reference_group_count"),
            }
            baseline = entry.get("baseline", {})
            main = entry.get("main", {})
            for prefix, metrics in (("baseline", baseline), ("main", main)):
                if isinstance(metrics, dict):
                    for key, value in metrics.items():
                        if is_number(value):
                            flat[f"{prefix}_{key}"] = value
            for key, value in entry.items():
                if key in {"baseline", "main", "protocol"}:
                    continue
                if is_number(value):
                    flat[key] = value
            flattened_compare.append(flat)
        compare_df = pd.DataFrame(flattened_compare)

    if not lopo_df.empty:
        flattened_lopo = []
        for entry in lopo_rows:
            flat = {
                "protocol": entry.get("held_out_protocol"),
                "n_alerts": entry.get("n_alerts"),
            }
            baseline = entry.get("baseline", {})
            main = entry.get("main", {})
            for prefix, metrics in (("heldout_baseline", baseline), ("heldout_main", main)):
                if isinstance(metrics, dict):
                    for key, value in metrics.items():
                        if is_number(value):
                            flat[f"{prefix}_{key}"] = value
            for key, value in entry.items():
                if key in {"baseline", "main", "held_out_protocol"}:
                    continue
                if is_number(value):
                    flat[key] = value
            flattened_lopo.append(flat)
        lopo_df = pd.DataFrame(flattened_lopo)

    merged = compare_df.merge(lopo_df, on="protocol", how="outer", suffixes=("_subset", "_heldout"))
    sort_column = None
    for candidate in [
        "delta_pair_f1_main_minus_baseline",
        "delta_exact_recovery_main_minus_baseline",
        "delta_split_rate_main_minus_baseline",
    ]:
        if candidate in merged.columns:
            sort_column = candidate
            break
    if sort_column:
        merged = merged.sort_values(sort_column)

    for _, row in merged.iterrows():
        protocol = row.get("protocol", "unknown")
        for column in merged.columns:
            if column == "protocol":
                continue
            value = coerce_float(row[column])
            if value is None:
                continue
            rows.append(
                {
                    "section": "protocol_robustness",
                    "table": "per_protocol",
                    "condition": protocol,
                    "metric": column,
                    "value": value,
                    "formatted_value": fmt_metric(value),
                    "source": "task_02",
                }
            )
    return rows, merged


def build_bootstrap_rows(lopo_summary: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    bootstrap = lopo_summary.get("bootstrap_summary", {})
    for metric_name, summary in sorted(bootstrap.items()):
        if not isinstance(summary, dict):
            continue
        for stat_name in ("mean", "ci_lower", "ci_upper", "n"):
            value = coerce_float(summary.get(stat_name))
            if value is None:
                continue
            rows.append(
                {
                    "section": "protocol_robustness",
                    "table": "bootstrap_summary",
                    "condition": metric_name,
                    "metric": stat_name,
                    "value": value,
                    "formatted_value": fmt_metric(value),
                    "source": "task_02",
                }
            )
    return rows


def infer_old_headline_deltas(
    prior_metrics: dict[str, Any] | None,
    leakage_free_main: dict[str, Any] | None,
    stronger_baseline: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    if not prior_metrics:
        return []
    evidence = prior_metrics.get("grouping_fidelity", {}).get("evidence_aware")
    if not isinstance(evidence, dict):
        return []
    rows: list[dict[str, Any]] = []
    comparisons = [
        ("leakage_free_main_vs_old_pooled", leakage_free_main),
        ("stronger_baseline_vs_old_pooled", stronger_baseline),
    ]
    metric_candidates = [
        "adjusted_rand_index",
        "pair_f1",
        "exact_group_recovery_rate",
        "split_reference_group_rate",
    ]
    for comparison_name, metrics in comparisons:
        if not isinstance(metrics, dict):
            continue
        for metric in metric_candidates:
            new_value = coerce_float(metrics.get(metric))
            old_value = coerce_float(evidence.get(metric))
            if new_value is None or old_value is None:
                continue
            rows.append(
                {
                    "section": "draft_delta",
                    "table": "headline_delta_vs_old_pooled",
                    "condition": comparison_name,
                    "metric": metric,
                    "value": new_value - old_value,
                    "formatted_value": fmt_metric(new_value - old_value),
                    "source": "task_02/task_06",
                }
            )
    return rows


def render_figures(
    output_path: Path,
    plot_metrics: dict[str, dict[str, float]],
    bootstrap_summary: dict[str, Any],
    protocol_df: pd.DataFrame,
) -> dict[str, Any]:
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5), constrained_layout=True)

    metric_order = [
        "adjusted_rand_index",
        "pair_f1",
        "exact_group_recovery_rate",
        "split_reference_group_rate",
    ]
    conditions = [name for name in plot_metrics if plot_metrics.get(name)]
    x = np.arange(len(metric_order))
    width = 0.22 if len(conditions) >= 3 else 0.28
    colors = ["#355C7D", "#C06C84", "#6C9A8B", "#F67280"]

    for idx, condition in enumerate(conditions):
        values = [plot_metrics[condition].get(metric, np.nan) for metric in metric_order]
        offset = (idx - (len(conditions) - 1) / 2.0) * width
        axes[0].bar(x + offset, values, width=width, label=condition, color=colors[idx % len(colors)])
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(["ARI", "Pair F1", "Exact recovery", "Split rate"], rotation=10)
    axes[0].set_ylim(0.0, 1.05)
    axes[0].set_title("Leakage-Free Performance vs Draft Headline")
    axes[0].set_ylabel("Metric value")
    axes[0].legend(fontsize=8, frameon=False)
    axes[0].grid(axis="y", alpha=0.25)

    bootstrap_pair = bootstrap_summary.get("delta_pair_f1_main_minus_baseline", {})
    bootstrap_exact = bootstrap_summary.get("delta_exact_recovery_main_minus_baseline", {})
    bootstrap_split = bootstrap_summary.get("delta_split_rate_main_minus_baseline", {})
    summary_points = [
        ("Pair F1", bootstrap_pair),
        ("Exact recovery", bootstrap_exact),
        ("Split rate", bootstrap_split),
    ]
    summary_y = np.arange(len(summary_points))
    means = [coerce_float(item.get("mean")) for _, item in summary_points]
    lowers = [coerce_float(item.get("ci_lower")) for _, item in summary_points]
    uppers = [coerce_float(item.get("ci_upper")) for _, item in summary_points]
    lower_err = [abs((m or 0.0) - (l if l is not None else (m or 0.0))) for m, l in zip(means, lowers)]
    upper_err = [abs((u if u is not None else (m or 0.0)) - (m or 0.0)) for m, u in zip(means, uppers)]
    axes[1].axvline(0.0, color="black", linewidth=1, linestyle="--", alpha=0.5)
    axes[1].errorbar(
        means,
        summary_y,
        xerr=[lower_err, upper_err],
        fmt="o",
        color="#355C7D",
        ecolor="#355C7D",
        capsize=4,
        label="LOPO bootstrap mean and 95% interval",
    )

    if not protocol_df.empty and "delta_pair_f1_main_minus_baseline" in protocol_df.columns:
        top_protocols = protocol_df[["protocol", "delta_pair_f1_main_minus_baseline"]].dropna()
        top_protocols = top_protocols.sort_values("delta_pair_f1_main_minus_baseline").head(5)
        for _, row in top_protocols.iterrows():
            axes[1].scatter(
                [row["delta_pair_f1_main_minus_baseline"]],
                [summary_y[0] + 0.25],
                color="#C06C84",
                s=35,
                alpha=0.8,
            )
            axes[1].text(
                row["delta_pair_f1_main_minus_baseline"],
                summary_y[0] + 0.35,
                str(row["protocol"]),
                fontsize=7,
                rotation=20,
                ha="center",
            )

    axes[1].set_yticks(summary_y)
    axes[1].set_yticklabels([label for label, _ in summary_points])
    axes[1].set_title("Protocol Robustness: Main Minus Baseline")
    axes[1].set_xlabel("Delta")
    axes[1].grid(axis="x", alpha=0.25)
    axes[1].legend(fontsize=8, frameon=False, loc="lower right")

    fig.savefig(output_path, dpi=220)
    plt.close(fig)
    return {
        "figure_path": str(output_path),
        "panels": 2,
        "comparison_conditions": conditions,
    }


def build_claim_calibration(
    ablation: dict[str, Any],
    protocol_data: dict[str, Any],
    lopo_summary: dict[str, Any],
    prior_metrics: dict[str, Any] | None,
    loco_df: pd.DataFrame,
    protocol_df: pd.DataFrame,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    global_metrics = protocol_data.get("global_reference_subset_metrics", {})
    main = global_metrics.get("main", {})
    baseline = global_metrics.get("baseline", {})
    evidence = None
    if prior_metrics:
        evidence = prior_metrics.get("grouping_fidelity", {}).get("evidence_aware")

    confirmatory: list[dict[str, Any]] = []
    descriptive: list[dict[str, Any]] = []
    unsupported: list[dict[str, Any]] = []

    available_main_metrics = set(main.keys()) if isinstance(main, dict) else set()
    headline_metric = choose_metric(
        available_main_metrics,
        ["pair_f1", "adjusted_rand_index", "exact_group_recovery_rate"],
    )
    if headline_metric and isinstance(main, dict):
        confirmatory.append(
            {
                "claim": f"On the leakage-free reference subset, the revised main method reaches {fmt_metric(main.get(headline_metric))} {metric_label(headline_metric)}.",
                "label": "confirmatory",
                "scope": "reference subset only",
                "evidence_paths": [
                    "revrun_20260514_224925_r01_task_01/leakage_free_ablation_metrics.json",
                    "revrun_20260514_224925_r01_task_02/lopo_robustness_summary.json",
                ],
                "metric": headline_metric,
                "value": coerce_float(main.get(headline_metric)),
            }
        )

    if isinstance(main, dict) and isinstance(baseline, dict):
        pair_delta = coerce_float(main.get("pair_f1"))
        base_pair = coerce_float(baseline.get("pair_f1"))
        ari_delta = coerce_float(main.get("adjusted_rand_index"))
        base_ari = coerce_float(baseline.get("adjusted_rand_index"))
        if pair_delta is not None and base_pair is not None and ari_delta is not None and base_ari is not None:
            confirmatory.append(
                {
                    "claim": "The stronger structural baseline outperforms the revised main method on the same leakage-free reference subset.",
                    "label": "confirmatory",
                    "scope": "reference subset only",
                    "evidence_paths": [
                        "revrun_20260514_224925_r01_task_02/baseline_vs_main_by_protocol.json",
                        "revrun_20260514_224925_r01_task_02/lopo_robustness_summary.json",
                    ],
                    "metrics": {
                        "delta_pair_f1_main_minus_baseline": pair_delta - base_pair,
                        "delta_ari_main_minus_baseline": ari_delta - base_ari,
                    },
                }
            )

    bootstrap = lopo_summary.get("bootstrap_summary", {})
    pair_boot = bootstrap.get("delta_pair_f1_main_minus_baseline", {})
    exact_boot = bootstrap.get("delta_exact_recovery_main_minus_baseline", {})
    if isinstance(pair_boot, dict) and isinstance(exact_boot, dict):
        descriptive.append(
            {
                "claim": "Across leave-one-protocol-out resamples, the main method remains below the stronger baseline on average.",
                "label": "descriptive",
                "scope": "protocol robustness diagnostics",
                "evidence_paths": ["revrun_20260514_224925_r01_task_02/lopo_robustness_summary.json"],
                "metrics": {
                    "delta_pair_f1_mean": coerce_float(pair_boot.get("mean")),
                    "delta_pair_f1_ci_lower": coerce_float(pair_boot.get("ci_lower")),
                    "delta_pair_f1_ci_upper": coerce_float(pair_boot.get("ci_upper")),
                    "delta_exact_recovery_mean": coerce_float(exact_boot.get("mean")),
                },
            }
        )

    if not loco_df.empty:
        metric_cols = [col for col in loco_df.columns if col.startswith("delta_")]
        if metric_cols:
            weakest = loco_df.sort_values(metric_cols[0]).iloc[0].to_dict()
            descriptive.append(
                {
                    "claim": "Leave-one-channel ablations indicate the revised method is sensitive to individual evidence channels, but these are diagnostic rather than external-generalization claims.",
                    "label": "descriptive",
                    "scope": "within-benchmark ablation diagnostics",
                    "evidence_paths": ["revrun_20260514_224925_r01_task_01/channel_leave_one_out_metrics.json"],
                    "most_negative_channel": weakest.get("disabled_channel"),
                    "diagnostic_metrics": {
                        key: coerce_float(weakest.get(key)) for key in metric_cols
                    },
                }
            )

    if isinstance(evidence, dict):
        unsupported.append(
            {
                "claim": "The old pooled draft headline should not be presented as evidence of real-world generalization.",
                "label": "unsupported",
                "reason": "It comes from pooled evidence-aware grouping that reaches perfect scores under a materially different and easier protocol than the leakage-free rerun.",
                "evidence_paths": [
                    "task_06/final_metrics.json",
                    "revrun_20260514_224925_r01_task_01/leakage_free_ablation_metrics.json",
                    "revrun_20260514_224925_r01_task_02/lopo_robustness_summary.json",
                ],
                "metrics": {
                    "old_pooled_pair_f1": coerce_float(evidence.get("pair_f1")),
                    "leakage_free_pair_f1": coerce_float(main.get("pair_f1")) if isinstance(main, dict) else None,
                    "old_pooled_ari": coerce_float(evidence.get("adjusted_rand_index")),
                    "leakage_free_ari": coerce_float(main.get("adjusted_rand_index")) if isinstance(main, dict) else None,
                },
            }
        )
        unsupported.append(
            {
                "claim": "Any headline claiming the revised method beats strong non-leaky baselines is unsupported by the repaired evidence.",
                "label": "unsupported",
                "reason": "The stronger baseline is better on the same leakage-free reference subset and in protocol-robustness summaries.",
                "evidence_paths": [
                    "revrun_20260514_224925_r01_task_02/baseline_vs_main_by_protocol.json",
                    "revrun_20260514_224925_r01_task_02/lopo_robustness_summary.json",
                ],
            }
        )

    summary = {
        "benchmark_conditional_headline_claims": confirmatory,
        "descriptive_only_findings": descriptive,
        "unsupported_claims_to_downgrade": unsupported,
        "claim_discipline_notes": [
            "Use explicit benchmark qualifiers such as 'on the leakage-free reference subset' or 'in leave-one-protocol-out diagnostics'.",
            "Do not translate channel ablations or protocol diagnostics into broad deployment claims.",
            "Treat prior pooled evidence-aware results as historical comparison context, not the revised headline result.",
        ],
    }

    research_seed = None
    if isinstance(evidence, dict) and isinstance(main, dict) and isinstance(baseline, dict):
        old_pair = coerce_float(evidence.get("pair_f1"))
        new_pair = coerce_float(main.get("pair_f1"))
        baseline_pair = coerce_float(baseline.get("pair_f1"))
        if old_pair is not None and new_pair is not None and baseline_pair is not None:
            if old_pair - new_pair > 0.4 and baseline_pair - new_pair > 0.4:
                research_seed = {
                    "title": "Leakage-free rerun reverses the prior pooled headline",
                    "summary": "The leakage-free main method is far below both the old pooled evidence-aware headline and the stronger structural baseline, suggesting the original pooled setting masked a substantial protocol dependence.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "old_pooled_pair_f1": old_pair,
                        "leakage_free_pair_f1": new_pair,
                        "baseline_pair_f1": baseline_pair,
                    },
                    "follow_up_questions": [
                        "Which benchmark channels create the largest protocol shortcut when evidence is pooled?",
                        "Can a revised model recover robustness without reintroducing leakage-prone features?",
                        "Are protocol-specific failure modes concentrated in a few incident families or broadly distributed?",
                    ],
                    "tags": ["claim-calibration", "leakage", "benchmark-shift", "negative-result"],
                    "confidence": 0.92,
                    "evidence_paths": [
                        "task_06/final_metrics.json",
                        "revrun_20260514_224925_r01_task_01/leakage_free_ablation_metrics.json",
                        "revrun_20260514_224925_r01_task_02/baseline_vs_main_by_protocol.json",
                        "revrun_20260514_224925_r01_task_02/lopo_robustness_summary.json",
                    ],
                }

    return summary, research_seed


def write_revision_tables(path: Path, rows: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError("No table rows were generated.")
    sort_columns = [col for col in ["section", "table", "condition", "metric"] if col in df.columns]
    df = df.sort_values(sort_columns).reset_index(drop=True)
    df.to_csv(path, index=False)
    return df


def write_results(
    output_path: Path,
    task_dir: Path,
    project_root: Path,
    artifacts: dict[str, Path],
    table_df: pd.DataFrame,
    claim_summary: dict[str, Any],
    figure_metadata: dict[str, Any],
    research_seed: dict[str, Any] | None,
) -> dict[str, Any]:
    sections = sorted(table_df["section"].unique().tolist())
    results = {
        "status": "ok",
        "project_root": str(project_root),
        "task_dir": str(task_dir),
        "artifacts_used": {name: relative_path(path, task_dir.parent) for name, path in artifacts.items()},
        "outputs": {
            "revision_tables_csv": "revision_tables.csv",
            "revision_figures_png": "revision_figures.png",
            "claim_calibration_summary_json": "claim_calibration_summary.json",
        },
        "table_summary": {
            "row_count": int(len(table_df)),
            "sections": sections,
        },
        "claim_summary_counts": {
            "confirmatory": len(claim_summary.get("benchmark_conditional_headline_claims", [])),
            "descriptive": len(claim_summary.get("descriptive_only_findings", [])),
            "unsupported": len(claim_summary.get("unsupported_claims_to_downgrade", [])),
        },
        "figure_summary": figure_metadata,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
        results["research_seed_path"] = "research_seed.json"
    write_json(output_path, results)
    return results


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir.parents[3]
    safe_print(f"[info] task_dir={task_dir}")
    safe_print(f"[info] project_root={project_root}")

    artifacts = collect_candidate_artifacts(task_dir, project_root)
    required = ["task1_ablation", "task1_loco", "task2_protocol", "task2_lopo"]
    missing = [name for name in required if name not in artifacts]
    if missing:
        raise FileNotFoundError(f"Missing required input artifacts: {missing}")

    safe_print(f"[info] discovered_artifacts={sorted(artifacts)}")

    ablation = load_json(artifacts["task1_ablation"])
    loco = load_json(artifacts["task1_loco"])
    protocol_compare = load_json(artifacts["task2_protocol"])
    lopo_summary = load_json(artifacts["task2_lopo"])
    prior_metrics = load_json(artifacts["prior_final_metrics"]) if "prior_final_metrics" in artifacts else None

    schema_report = {
        "ablation_numeric_keys": sorted(discover_metric_keys(ablation)),
        "loco_numeric_keys": sorted(discover_metric_keys(loco)),
        "protocol_numeric_keys": sorted(discover_metric_keys(protocol_compare)),
        "lopo_numeric_keys": sorted(discover_metric_keys(lopo_summary)),
    }
    safe_print("[info] schema discovery complete")
    for name, keys in schema_report.items():
        safe_print(f"[schema] {name}: {len(keys)} numeric paths")

    primary_rows, plot_metrics = build_primary_comparison_rows(ablation, lopo_summary, prior_metrics)
    loco_rows, loco_df = build_leave_one_out_rows(loco)
    protocol_rows, protocol_df = build_protocol_rows(protocol_compare, lopo_summary)
    bootstrap_rows = build_bootstrap_rows(lopo_summary)
    global_metrics = lopo_summary.get("global_reference_subset_metrics", {})
    draft_delta_rows = infer_old_headline_deltas(
        prior_metrics,
        global_metrics.get("main") if isinstance(global_metrics, dict) else None,
        global_metrics.get("baseline") if isinstance(global_metrics, dict) else None,
    )

    all_rows = primary_rows + loco_rows + protocol_rows + bootstrap_rows + draft_delta_rows
    revision_tables_path = task_dir / "revision_tables.csv"
    revision_figures_path = task_dir / "revision_figures.png"
    claim_summary_path = task_dir / "claim_calibration_summary.json"
    results_path = task_dir / "results.json"
    research_seed_path = task_dir / "research_seed.json"

    safe_print("[info] writing revision tables")
    table_df = write_revision_tables(revision_tables_path, all_rows)

    safe_print("[info] rendering compact figures")
    figure_metadata = render_figures(
        revision_figures_path,
        plot_metrics,
        lopo_summary.get("bootstrap_summary", {}),
        protocol_df,
    )

    safe_print("[info] calibrating claims")
    claim_summary, research_seed = build_claim_calibration(
        ablation,
        protocol_compare,
        lopo_summary,
        prior_metrics,
        loco_df,
        protocol_df,
    )
    write_json(claim_summary_path, claim_summary)

    if research_seed is not None:
        safe_print("[info] saving research seed")
        write_json(research_seed_path, research_seed)

    safe_print("[info] writing results")
    results = write_results(
        results_path,
        task_dir,
        project_root,
        artifacts,
        table_df,
        claim_summary,
        figure_metadata,
        research_seed,
    )

    safe_print("[done] outputs generated")
    safe_print(json.dumps(results["claim_summary_counts"], sort_keys=True))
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
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(json.dumps(error_payload, indent=2))
        raise