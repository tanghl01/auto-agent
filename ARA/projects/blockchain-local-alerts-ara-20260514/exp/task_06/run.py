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
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt


HERE = Path(__file__).resolve().parent
EXP = HERE.parent


def load_json(rel: str):
    with (EXP / rel).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_jsonl(rel: str) -> list[dict]:
    rows = []
    with (EXP / rel).open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_json(name: str, obj) -> None:
    (HERE / name).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(name: str, rows: list[dict]) -> None:
    fields = sorted({key for row in rows for key in row})
    with (HERE / name).open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def figure_counts(rows: list[dict]) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.5), dpi=180)
    labels = [row["metric"] for row in rows]
    values = [int(row["value"]) for row in rows]
    bars = ax.bar(labels, values, color=["#4c78a8", "#59a14f", "#f28e2b", "#e15759", "#76b7b2"])
    ax.set_ylabel("Alert count")
    ax.set_title("Raw, grouped, removed, and retained alerts")
    ax.tick_params(axis="x", rotation=20)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value, str(value), ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    fig.savefig(HERE / "figure_1_analyzer_reduction.png")
    fig.savefig(HERE / "figure_1_raw_vs_filtered.png")
    plt.close(fig)


def figure_waterfall(cumulative: list[dict]) -> None:
    labels = [row["rule_id"].replace("_", "\n") for row in cumulative]
    values = [int(row["incremental_removed_count"]) for row in cumulative]
    fig, ax = plt.subplots(figsize=(11, 5.8), dpi=180)
    bars = ax.bar(range(len(values)), values, color="#4c78a8")
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Incremental alerts removed")
    ax.set_title("Boundary filtering contribution by rule")
    for bar, value in zip(bars, values):
        if value:
            ax.text(bar.get_x() + bar.get_width() / 2, value, str(value), ha="center", va="bottom", fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "figure_2_boundary_waterfall.png")
    fig.savefig(HERE / "figure_2_rule_ablation.png")
    plt.close(fig)


def figure_heatmap(ledger: list[dict], rule_order: list[str]) -> None:
    protocols = sorted({str(row.get("protocol", "unknown")) for row in ledger})
    counts: dict[str, Counter] = defaultdict(Counter)
    for row in ledger:
        counts[str(row.get("protocol", "unknown"))][str(row.get("matched_rule", "unmatched"))] += 1
    matrix = [[counts[protocol][rule] for rule in rule_order] for protocol in protocols]
    fig, ax = plt.subplots(figsize=(max(9, 0.8 * len(rule_order)), max(5, 0.45 * len(protocols))), dpi=180)
    image = ax.imshow(matrix, cmap="YlGnBu", aspect="auto")
    ax.set_xticks(range(len(rule_order)))
    ax.set_xticklabels([rule.replace("_", "\n") for rule in rule_order], rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(len(protocols)))
    ax.set_yticklabels(protocols)
    ax.set_xlabel("Boundary rule")
    ax.set_ylabel("Protocol")
    ax.set_title("Protocol by rule removal heatmap")
    fig.colorbar(image, ax=ax, label="Removed alerts")
    for y, row in enumerate(matrix):
        for x, value in enumerate(row):
            if value:
                ax.text(x, y, str(value), ha="center", va="center", fontsize=7)
    fig.tight_layout()
    fig.savefig(HERE / "figure_3_protocol_rule_heatmap.png")
    plt.close(fig)


def main() -> None:
    baseline = load_json("task_03/baseline_metrics.json")
    control = load_json("task_03/control_reductions.json")
    rules = load_json("task_04/rule_match_summary.json")
    ablation = load_json("task_05/ablation_metrics.json")
    retention = load_json("task_05/plausible_retention.json")
    ledger = load_jsonl("task_04/boundary_ledger.jsonl")

    raw = int(baseline.get("total_alerts", ablation["baseline"]["input_findings"]))
    removed = int(ablation["baseline"]["removed_findings"])
    retained = int(ablation["baseline"]["retained_findings"])
    grouped_file_function = int(control["overall"]["file_function"]["grouped_alert_count"])
    grouped_category = int(control["overall"]["category_only"]["grouped_alert_count"])

    table1 = [
        {"metric": "raw_alerts", "value": raw, "rate": 1.0},
        {"metric": "file_function_groups", "value": grouped_file_function, "rate": round(grouped_file_function / raw, 6)},
        {"metric": "category_groups", "value": grouped_category, "rate": round(grouped_category / raw, 6)},
        {"metric": "boundary_removed", "value": removed, "rate": round(removed / raw, 6)},
        {"metric": "boundary_retained", "value": retained, "rate": round(retained / raw, 6)},
    ]
    by_rule = {row["rule_id"]: row for row in rules["per_rule"]}
    table2 = []
    for row in ablation["per_rule"]:
        src = by_rule.get(row["rule_id"], {})
        table2.append(
            {
                "rule_id": row["rule_id"],
                "family": src.get("family", ""),
                "matched_count": row.get("matched_count", src.get("match_count", 0)),
                "unique_removed_count": row.get("unique_removed_count", src.get("removed_count", 0)),
                "single_rule_reduction_rate": row.get("single_rule_reduction_rate", 0),
                "marginal_share_of_all_removed": row.get("marginal_share_of_all_removed", 0),
                "description": src.get("description", row.get("description", "")),
            }
        )
    table3 = [{"scope": scope, **stats} for scope, stats in retention["retention_summary"].items()]

    final_metrics = {
        "alert_reduction": {
            "raw_alert_count": raw,
            "file_function_grouped_count": grouped_file_function,
            "category_grouped_count": grouped_category,
            "boundary_removed_count": removed,
            "boundary_retained_count": retained,
            "boundary_reduction_rate": round(removed / raw, 6),
        },
        "rule_coverage": {
            "rule_count": len(table2),
            "rules_with_removed_alerts": sum(1 for row in table2 if int(row["unique_removed_count"]) > 0),
            "ledger_rows": len(ledger),
            "ledger_reconciles_with_ablation": len(ledger) == removed,
        },
        "sharpness": {
            "scanner_native_reduction_rate": control["overall"]["scanner_native"]["reduction_rate"],
            "file_function_reduction_rate": control["overall"]["file_function"]["reduction_rate"],
            "category_only_reduction_rate": control["overall"]["category_only"]["reduction_rate"],
            "boundary_filter_reduction_rate": round(removed / raw, 6),
        },
        "stability": {
            "removed_plus_retained_equals_input": removed + retained == raw,
            "rule_summary_reconciled": bool(rules["totals"].get("reconciled")),
            "cumulative_monotonic": all(
                ablation["cumulative"][i]["cumulative_removed_count"] <= ablation["cumulative"][i + 1]["cumulative_removed_count"]
                for i in range(len(ablation["cumulative"]) - 1)
            ),
        },
        "retention": retention["retention_summary"],
        "claim_bound": "Local deterministic analysis only; ambiguous retention anchors are reported separately from confident matches.",
    }
    threats = {
        "mapping_limits": [
            "Audit anchors may describe grouped issues rather than individual static analyzer alerts.",
            "Ambiguous anchors are not counted as confirmed retention.",
        ],
        "schema_risks": [
            "Analyzer schemas were normalized before grouping.",
            "Line-level fields may be absent or unstable across local artifacts.",
        ],
        "protocol_scope_limits": [
            "The run covers only local workspace protocols and reports.",
            "No external RPC, clone, or live-chain validation is included.",
        ],
        "failed_assumptions": [
            "A suppressing boundary rule is not proof that every removed alert is a false positive.",
            "Coverage metrics may be biased if local audit reports under-document true positives.",
        ],
    }

    write_json("final_metrics.json", final_metrics)
    write_json("threats_to_validity.json", threats)
    write_json("results.json", {"status": "success", "primary_result": final_metrics["alert_reduction"]})
    write_csv("table_1_raw_vs_filtered.csv", table1)
    write_csv("table_2_rule_library.csv", table2)
    write_csv("table_3_retention.csv", table3)
    figure_counts(table1)
    figure_waterfall(ablation["cumulative"])
    figure_heatmap(ledger, ablation["rule_order"])
    print(json.dumps({"status": "success", "removed": removed, "retained": retained, "rules": len(table2)}))


if __name__ == "__main__":
    main()