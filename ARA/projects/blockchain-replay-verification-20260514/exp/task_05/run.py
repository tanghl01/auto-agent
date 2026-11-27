from __future__ import annotations

import json
import warnings
from pathlib import Path

warnings.simplefilter("ignore", FutureWarning)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


TASK_DIR = Path(__file__).resolve().parent
EXP_DIR = TASK_DIR.parent


def read_csv(task: str, name: str) -> pd.DataFrame:
    path = EXP_DIR / task / name
    if not path.exists():
        raise FileNotFoundError(f"missing input: {path}")
    return pd.read_csv(path)


def read_json(task: str, name: str) -> dict:
    path = EXP_DIR / task / name
    if not path.exists():
        raise FileNotFoundError(f"missing input: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    baseline = read_csv("task_02", "baseline_labels.csv")
    baseline_metrics = read_json("task_02", "baseline_metrics.json")
    taxonomy = read_csv("task_03", "taxonomy_labels.csv")
    taxonomy_evidence = read_json("task_03", "taxonomy_evidence.json")
    repairs = read_csv("task_04", "repair_actions.csv")
    consistency = read_csv("task_04", "consistency_audit.csv")

    table = baseline.merge(
        taxonomy[["case_id", "taxonomy_label", "matched_rule_precedence", "implementation_status"]],
        on="case_id",
        how="left",
    ).merge(
        repairs[["case_id", "next_step_label"]],
        on="case_id",
        how="left",
    ).merge(
        consistency[["case_id", "consistency_status", "wording_constraint", "rationale"]],
        on="case_id",
        how="left",
    )
    table["taxonomy_label"] = table["taxonomy_label"].fillna("unclassified")
    table["implementation_status"] = table["implementation_status"].fillna("unknown")
    table["next_step_label"] = table["next_step_label"].fillna("inspect_case")
    table["consistency_status"] = table["consistency_status"].fillna("not_audited")
    table["is_verified"] = table["current_replay_status"].astype(str).str.lower().eq("verified")
    table["has_specific_action"] = table["next_step_label"].astype(str).str.len() > 0
    table.to_csv(TASK_DIR / "replay_evidence_table.csv", index=False)

    blocker_summary = (
        table.groupby(["chain", "implementation_status", "taxonomy_label", "next_step_label"], dropna=False)
        .agg(
            case_count=("case_id", "count"),
            verified_count=("is_verified", "sum"),
            consistent_count=("consistency_status", lambda s: int((s.astype(str) == "consistent").sum())),
        )
        .reset_index()
        .sort_values(["case_count", "chain", "taxonomy_label"], ascending=[False, True, True])
    )
    blocker_summary.to_csv(TASK_DIR / "blocker_summary_table.csv", index=False)

    baseline_specific = int(baseline["detailed_next_action"].astype(str).nunique())
    taxonomy_specific = int(table["next_step_label"].astype(str).nunique())
    consistency_rate = float((table["consistency_status"].astype(str) == "consistent").mean()) if len(table) else 0.0
    coverage_rate = float(table["taxonomy_label"].ne("unclassified").mean()) if len(table) else 0.0
    verified_count = int(table["is_verified"].sum())

    final_metrics = {
        "success": True,
        "status": "success",
        "case_count": int(len(table)),
        "verified_count": verified_count,
        "coverage_rate": coverage_rate,
        "consistency_rate": consistency_rate,
        "baseline_action_specificity": baseline_specific,
        "taxonomy_action_specificity": taxonomy_specific,
        "specificity_gain": int(taxonomy_specific - baseline_specific),
        "taxonomy_label_counts": {str(k): int(v) for k, v in table["taxonomy_label"].value_counts().items()},
        "next_step_counts": {str(k): int(v) for k, v in table["next_step_label"].value_counts().items()},
        "baseline_metrics": baseline_metrics,
        "taxonomy_evidence_keys": sorted(taxonomy_evidence.keys()) if isinstance(taxonomy_evidence, dict) else [],
    }
    (TASK_DIR / "final_metrics.json").write_text(json.dumps(final_metrics, indent=2), encoding="utf-8")

    stage_counts = [
        ("shortlisted", len(table)),
        ("taxonomy covered", int(table["taxonomy_label"].ne("unclassified").sum())),
        ("consistent audit", int((table["consistency_status"].astype(str) == "consistent").sum())),
        ("verified replay", verified_count),
    ]
    fig, ax = plt.subplots(figsize=(9.0, 4.8))
    ax.bar([s[0] for s in stage_counts], [s[1] for s in stage_counts], color=["#4c78a8", "#59a14f", "#f28e2b", "#8cd17d"])
    ax.set_ylabel("Case count")
    ax.set_title("Replay verification taxonomy flow")
    ax.grid(axis="y", alpha=0.25)
    for idx, (_, value) in enumerate(stage_counts):
        ax.text(idx, value + 0.15, str(value), ha="center", va="bottom", fontsize=10)
    fig.tight_layout()
    fig.savefig(TASK_DIR / "replay_taxonomy_flow.png", dpi=220)
    plt.close(fig)

    exemplars = {}
    for slug in ["euler-finance", "bonqdao-allianceblock", "lendf-me"]:
        rows = table[table["canonical_slug"].astype(str).eq(slug)]
        if rows.empty:
            continue
        row = rows.iloc[0].to_dict()
        exemplars[slug] = {
            "name": row.get("canonical_name"),
            "chain": row.get("chain"),
            "taxonomy_label": row.get("taxonomy_label"),
            "next_step_label": row.get("next_step_label"),
            "consistency_status": row.get("consistency_status"),
            "rationale": row.get("rationale"),
        }
    (TASK_DIR / "case_exemplars.json").write_text(json.dumps(exemplars, indent=2), encoding="utf-8")

    claim_lines = [
        "# Evidence-specific paper claim rewrites",
        "",
        f"- The taxonomy covered {final_metrics['coverage_rate']:.0%} of the local replay corpus ({final_metrics['case_count']} cases).",
        f"- It produced {final_metrics['taxonomy_action_specificity']} distinct remediation actions versus {final_metrics['baseline_action_specificity']} baseline action groups.",
        f"- The consistency audit marked {final_metrics['consistency_rate']:.0%} of cases as consistent with local replay evidence.",
        f"- Verified replay should be claimed only for {verified_count} case(s); the remaining cases require harness, archive-state, or chain-specific follow-up.",
    ]
    (TASK_DIR / "paper_claim_rewrites.md").write_text("\n".join(claim_lines) + "\n", encoding="utf-8")

    results = {
        **final_metrics,
        "outputs": [
            "final_metrics.json",
            "replay_evidence_table.csv",
            "blocker_summary_table.csv",
            "replay_taxonomy_flow.png",
            "case_exemplars.json",
            "paper_claim_rewrites.md",
        ],
    }
    (TASK_DIR / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({"success": True, "case_count": len(table), "verified_count": verified_count}))


if __name__ == "__main__":
    main()
