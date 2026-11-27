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
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


HERE = Path(__file__).resolve().parent
EXP = HERE.parent
TASK1 = EXP / "revrun_20260514_224925_r01_task_01"
TASK2 = EXP / "revrun_20260514_224925_r01_task_02"


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = sorted({key for row in rows for key in row})
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def save_two_axis_map(audit: pd.DataFrame) -> None:
    x = pd.to_numeric(audit["implementation_score_recomputed"], errors="coerce")
    y = pd.to_numeric(audit["executability_score_recomputed"], errors="coerce")
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    ax.scatter(x, y, s=70, color="#4c78a8", edgecolor="white", linewidth=0.8)
    for _, row in audit.iterrows():
        ax.annotate(str(row["canonical_case_id"]).split("-")[0], (row["implementation_score_recomputed"], row["executability_score_recomputed"]), fontsize=7, xytext=(4, 4), textcoords="offset points")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Implementation readiness")
    ax.set_ylabel("Executability readiness")
    ax.set_title("Repaired two-axis readiness map")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(HERE / "figure_two_axis_map.svg")
    plt.close(fig)


def save_baseline_comparison(metrics: pd.DataFrame) -> None:
    value_col = "unique_value_count" if "unique_value_count" in metrics.columns else "n_unique_values"
    plot_df = metrics[["representation", value_col]].copy()
    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.bar(plot_df["representation"], plot_df[value_col], color="#59a14f")
    ax.set_ylabel("Unique projected values")
    ax.set_title("Nondegenerate representation check")
    ax.tick_params(axis="x", rotation=35)
    fig.tight_layout()
    fig.savefig(HERE / "figure_baseline_comparison.svg")
    plt.close(fig)


def save_counterfactual(counter: pd.DataFrame) -> None:
    scenario_col = "scenario" if "scenario" in counter.columns else "scenario_id"
    impl_col = "delta_implementation" if "delta_implementation" in counter.columns else "implementation_delta"
    exe_col = "delta_executability" if "delta_executability" in counter.columns else "executability_delta"
    grouped = counter.groupby(scenario_col)[[impl_col, exe_col]].mean().reset_index()
    x = range(len(grouped))
    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.bar([i - 0.18 for i in x], grouped[impl_col], width=0.36, label="implementation", color="#4c78a8")
    ax.bar([i + 0.18 for i in x], grouped[exe_col], width=0.36, label="executability", color="#f28e2b")
    ax.set_xticks(list(x))
    ax.set_xticklabels(grouped[scenario_col], rotation=30, ha="right")
    ax.set_ylabel("Mean controlled delta")
    ax.set_title("Controlled counterfactual axis movement")
    ax.legend()
    fig.tight_layout()
    fig.savefig(HERE / "figure_counterfactual_separation.svg")
    plt.close(fig)


def main() -> None:
    audit = pd.read_csv(TASK1 / "case_provenance_audit.csv")
    metrics = pd.read_csv(TASK2 / "baseline_metrics.csv")
    paired = pd.read_csv(TASK2 / "paired_case_differences.csv")
    counter = pd.read_csv(TASK2 / "counterfactual_axis_separation.csv")
    with (TASK2 / "uncertainty_summary.json").open("r", encoding="utf-8") as fh:
        uncertainty = json.load(fh)

    main_rows = []
    for _, row in paired.iterrows():
        scalar_value = row.get("scalar_readiness", row.get("scalar_score", ""))
        impl_value = row.get("implementation_axis", row.get("implementation_score", ""))
        exe_value = row.get("executability_axis", row.get("executability_score", ""))
        two_axis_value = row.get("two_axis_mean", row.get("two_axis_sum", ""))
        main_rows.append(
            {
                "canonical_case_id": row["canonical_case_id"],
                "scalar_readiness": scalar_value,
                "implementation_axis": impl_value,
                "executability_axis": exe_value,
                "two_axis_mean": two_axis_value,
                "validation_role": "descriptive_negative_validation",
                "claim_status": "descriptive",
            }
        )
    write_csv(HERE / "final_main_table.csv", main_rows)

    appendix_rows = []
    keep_cols = [
        "canonical_case_id",
        "canonical_case_name",
        "incident_id_source",
        "source_url",
        "manifest_present",
        "source_text_exists",
        "linkage_status",
        "linkage_notes",
        "scalar_score_matches_reported",
        "implementation_score_matches_reported",
        "executability_score_matches_reported",
    ]
    for _, row in audit.iterrows():
        appendix_rows.append({col: row.get(col, "") for col in keep_cols})
    write_csv(HERE / "final_provenance_appendix.csv", appendix_rows)

    claims = {
        "blocking_review_items": [
            {
                "item": "Reconcile corpus provenance and scoring method",
                "evidence": "case_provenance_audit.csv and scoring_spec_reconciled.json",
                "claim_status": "confirmatory_for_reproducibility_accounting",
            },
            {
                "item": "Compare scalar, two-axis, and stronger baseline representations",
                "evidence": "two_axis_vs_scalar_metrics.csv and baseline_metrics.csv",
                "claim_status": "negative_validation",
            },
            {
                "item": "Test independent axis movement",
                "evidence": "counterfactual_axis_separation.csv",
                "claim_status": "controlled_descriptive_only",
            },
        ],
        "accepted_claims": [
            "The repaired local corpus is auditable at the case level.",
            "The observed 12-case corpus is degenerate for scalar and two-axis readiness scores.",
            "Controlled counterfactual perturbations can move implementation and executability axes independently, but this is not observed evidence of discriminative performance.",
        ],
        "rejected_or_narrowed_claims": [
            "Do not claim that the two-axis representation outperforms scalar readiness on this corpus.",
            "Do not claim external validity beyond local deterministic artifacts.",
        ],
        "uncertainty_summary": uncertainty,
    }
    write_json(HERE / "final_claim_ledger.json", claims)

    save_two_axis_map(audit)
    save_baseline_comparison(metrics)
    save_counterfactual(counter)

    summary = [
        "# Remediation summary",
        "",
        "The remediation produced an auditable 12-case table, a strong-baseline comparison, and controlled counterfactual axis checks.",
        "The key scientific result is negative: scalar readiness, the repaired two-axis mean, and the provenance baseline are all degenerate on the observed local corpus.",
        "The paper should therefore narrow its contribution to local case-level auditability and claim discipline, while treating the two-axis scheme as descriptive rather than validated as a predictor.",
        "",
        "Artifacts:",
        "- final_main_table.csv",
        "- final_provenance_appendix.csv",
        "- final_claim_ledger.json",
        "- figure_two_axis_map.svg",
        "- figure_baseline_comparison.svg",
        "- figure_counterfactual_separation.svg",
    ]
    (HERE / "remediation_summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    write_json(
        HERE / "results.json",
        {
            "status": "success",
            "case_count": int(len(audit)),
            "claim_status": "descriptive_negative_validation",
            "outputs": [
                "final_main_table.csv",
                "final_provenance_appendix.csv",
                "final_claim_ledger.json",
                "figure_two_axis_map.svg",
                "figure_baseline_comparison.svg",
                "figure_counterfactual_separation.svg",
                "remediation_summary.md",
            ],
        },
    )
    print(json.dumps({"status": "success", "case_count": int(len(audit))}))


if __name__ == "__main__":
    main()