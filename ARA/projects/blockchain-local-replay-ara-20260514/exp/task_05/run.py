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
        raise FileNotFoundError(f"required input missing: {path}")
    return pd.read_csv(path)


def read_json(task: str, name: str) -> dict:
    path = EXP_DIR / task / name
    if not path.exists():
        raise FileNotFoundError(f"required input missing: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_bar(df: pd.DataFrame, x: str, y: str, title: str, ylabel: str, output: str) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.bar(df[x].astype(str), pd.to_numeric(df[y], errors="coerce").fillna(0), color="#2f6f73")
    ax.set_title(title)
    ax.set_xlabel("")
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.25)
    ax.tick_params(axis="x", rotation=20)
    fig.tight_layout()
    fig.savefig(TASK_DIR / output, dpi=180)
    plt.close(fig)


def main() -> None:
    cases = read_csv("task_01", "normalized_cases.csv")
    ladder = read_csv("task_02", "table_evidence_ladder.csv")
    contrast = read_csv("task_03", "three_case_contrast_table.csv")
    blocker_freq = read_csv("task_04", "blocker_frequency_table.csv")
    interpretation_changes = read_csv("task_04", "case_interpretation_changes.csv")
    metrics = read_json("task_04", "incremental_value_metrics.json")

    final = cases.copy()
    if "case_id" in interpretation_changes.columns:
        wanted = [
            "case_id",
            "baseline_l1_state",
            "harness_present",
            "archive_backed_replay",
            "evidentiary_ceiling",
            "outcome_class",
            "l1_interpretation",
            "l2_interpretation",
            "l3_interpretation",
            "interpretation_changed_l1_to_l3",
            "first_failure_locus",
            "rule_id",
        ]
        final = final.merge(
            interpretation_changes[[c for c in wanted if c in interpretation_changes.columns]],
            on="case_id",
            how="left",
        )

    if "evidentiary_ceiling" in final.columns:
        final["final_evidence_level"] = final["evidentiary_ceiling"].fillna("L1")
    else:
        final["final_evidence_level"] = "L1"
    final["paper_ready_claim"] = final["final_evidence_level"].astype(str).map(
        {
            "L1": "metadata-consistency evidence only",
            "L2": "replay harness is present but not archive-verified",
            "L3": "archive-backed replay verification",
        }
    ).fillna("metadata-consistency evidence only")
    final.sort_values(["final_evidence_level", "case_id"], inplace=True)

    final.to_csv(TASK_DIR / "final_case_evidence_table.csv", index=False)
    ladder.to_csv(TASK_DIR / "archive_evidence_ladder_table.csv", index=False)
    contrast.to_csv(TASK_DIR / "archive_three_case_contrast_table.csv", index=False)

    level_counts = final["final_evidence_level"].astype(str).value_counts().rename_axis("level").reset_index(name="case_count")
    level_counts["sort_key"] = level_counts["level"].map({"L1": 1, "L2": 2, "L3": 3}).fillna(99)
    level_counts = level_counts.sort_values("sort_key").drop(columns=["sort_key"])
    save_bar(level_counts, "level", "case_count", "Cases by final evidence level", "Case count", "figure_counts_by_evidence_level.png")

    transition_counts = (
        final.groupby(["metadata_status", "final_evidence_level"], dropna=False)
        .size()
        .reset_index(name="case_count")
        .sort_values(["metadata_status", "final_evidence_level"])
    )
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    pivot = transition_counts.pivot_table(
        index="metadata_status",
        columns="final_evidence_level",
        values="case_count",
        fill_value=0,
        aggfunc="sum",
    )
    pivot.plot(kind="bar", stacked=True, ax=ax, color=["#7a9e7e", "#d19c4c", "#5b7fb9"])
    ax.set_title("Metadata status to final evidence level")
    ax.set_xlabel("")
    ax.set_ylabel("Case count")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(TASK_DIR / "figure_implemented_case_transitions.png", dpi=180)
    plt.close(fig)

    count_col = "case_count" if "case_count" in blocker_freq.columns else blocker_freq.columns[-1]
    blocker_plot = blocker_freq.copy()
    blocker_plot[count_col] = pd.to_numeric(blocker_plot[count_col], errors="coerce").fillna(0)
    blocker_plot = blocker_plot.sort_values(count_col, ascending=False).head(10)
    save_bar(blocker_plot, "blocker", count_col, "Replay blocker distribution", "Case count", "figure_blocker_type_comparison.png")

    summary = {
        "success": True,
        "status": "success",
        "case_count": int(len(final)),
        "evidence_level_counts": {str(k): int(v) for k, v in zip(level_counts["level"], level_counts["case_count"])},
        "implemented_case_count": int(final.get("has_replay_test", pd.Series(dtype=bool)).fillna(False).astype(bool).sum()),
        "verified_case_count": int(final.get("verified", pd.Series(dtype=bool)).fillna(False).astype(bool).sum()),
        "metrics": metrics,
        "outputs": [
            "final_case_evidence_table.csv",
            "archive_evidence_ladder_table.csv",
            "archive_three_case_contrast_table.csv",
            "figure_counts_by_evidence_level.png",
            "figure_implemented_case_transitions.png",
            "figure_blocker_type_comparison.png",
            "results_summary.json",
            "claim_traceability.json",
        ],
    }
    (TASK_DIR / "results_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (TASK_DIR / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    traceability = {
        "claims": [
            {
                "claim": "The evidence ladder separates metadata-only readiness, harness availability, and archive-backed replay verification.",
                "supporting_artifacts": ["task_02/table_evidence_ladder.csv", "task_05/archive_evidence_ladder_table.csv"],
            },
            {
                "claim": "Final case classifications are derived from normalized local replay artifacts and deterministic comparison tables.",
                "supporting_artifacts": ["task_01/normalized_cases.csv", "task_04/case_interpretation_changes.csv", "task_05/final_case_evidence_table.csv"],
            },
            {
                "claim": "Replay blockers are summarized without network, RPC, model download, or training.",
                "supporting_artifacts": ["task_04/blocker_frequency_table.csv", "task_05/figure_blocker_type_comparison.png"],
            },
        ],
        "consistency_checks": {
            "level_count_sum_matches_cases": int(level_counts["case_count"].sum()) == int(len(final)),
            "all_expected_figures_written": all(
                (TASK_DIR / name).exists()
                for name in [
                    "figure_counts_by_evidence_level.png",
                    "figure_implemented_case_transitions.png",
                    "figure_blocker_type_comparison.png",
                ]
            ),
        },
    }
    (TASK_DIR / "claim_traceability.json").write_text(json.dumps(traceability, indent=2), encoding="utf-8")
    print(json.dumps({"success": True, "case_count": len(final), "outputs": summary["outputs"]}))


if __name__ == "__main__":
    main()