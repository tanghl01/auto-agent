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
import math
import os
import sys
import traceback
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    df = pd.read_csv(path)
    safe_print(f"Loaded {path.name}: shape={df.shape}")
    return df


def existing_columns(df: pd.DataFrame, prefixes: list[str]) -> dict[str, list[str]]:
    discovered: dict[str, list[str]] = {}
    for prefix in prefixes:
        cols = sorted([col for col in df.columns if col.startswith(prefix)])
        discovered[prefix] = cols
    return discovered


def ensure_series(df: pd.DataFrame, column: str, default: Any = 0) -> pd.Series:
    if column in df.columns:
        return df[column]
    return pd.Series([default] * len(df), index=df.index)


def to_bool_series(df: pd.DataFrame, column: str, default: int = 0) -> pd.Series:
    series = pd.to_numeric(ensure_series(df, column, default), errors="coerce").fillna(default)
    return series.astype(int).eq(1)


def to_numeric_series(df: pd.DataFrame, column: str, default: float = np.nan) -> pd.Series:
    return pd.to_numeric(ensure_series(df, column, default), errors="coerce")


def pct_text(value: Any, digits: int = 1) -> str:
    if value is None or (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
        return "NA"
    return f"{100.0 * float(value):.{digits}f}"


def ci_text(mean: Any, low: Any, high: Any, digits: int = 1) -> str:
    if any(v is None or (isinstance(v, float) and math.isnan(v)) for v in [mean, low, high]):
        return "NA"
    return f"{pct_text(mean, digits)} [{pct_text(low, digits)}, {pct_text(high, digits)}]"


def discover_summary_metrics(df: pd.DataFrame) -> list[str]:
    metric_prefixes = ["support_rate_", "strict_support_rate_", "fabrication_rate_", "coverage_", "conditional_accuracy_given_emitted_"]
    metrics: list[str] = []
    for prefix in metric_prefixes:
        for suffix in ("mean", "ci_low", "ci_high"):
            candidate = f"{prefix}{suffix}"
            if candidate in df.columns:
                base = prefix[:-1]
                if base not in metrics:
                    metrics.append(base)
    return metrics


def make_main_table(main_df: pd.DataFrame) -> pd.DataFrame:
    desired = [
        ("support_rate", "Support rate"),
        ("strict_support_rate", "Strict support"),
        ("fabrication_rate", "Fabrication rate"),
        ("coverage", "Coverage"),
        ("conditional_accuracy_given_emitted", "Conditional accuracy"),
    ]
    rows: list[dict[str, Any]] = []
    for _, row in main_df.sort_values("display_regime").iterrows():
        out: dict[str, Any] = {
            "Regime": row.get("display_regime", row.get("regime", "unknown")),
            "Regime ID": row.get("regime", "unknown"),
            "Prompts": int(row["num_prompts"]) if "num_prompts" in row and pd.notna(row["num_prompts"]) else "",
            "Slots": int(row["slot_count"]) if "slot_count" in row and pd.notna(row["slot_count"]) else "",
        }
        for base, label in desired:
            mean_col = f"{base}_mean"
            low_col = f"{base}_ci_low"
            high_col = f"{base}_ci_high"
            if mean_col in main_df.columns and low_col in main_df.columns and high_col in main_df.columns:
                out[label] = ci_text(row.get(mean_col), row.get(low_col), row.get(high_col))
        rows.append(out)
    return pd.DataFrame(rows)


def make_robustness_table(main_df: pd.DataFrame, stress_df: pd.DataFrame) -> pd.DataFrame:
    original = main_df.copy()
    stress = stress_df.copy()
    if "condition" in stress.columns:
        stress = stress[stress["condition"].astype(str).eq("harder_pool")].copy()
    rename_original = {col: f"{col}_original" for col in original.columns if col not in {"regime", "display_regime"}}
    rename_harder = {col: f"{col}_harder" for col in stress.columns if col not in {"regime", "display_regime"}}
    original = original.rename(columns=rename_original)
    stress = stress.rename(columns=rename_harder)
    merged = original.merge(
        stress,
        on=["regime", "display_regime"],
        how="inner",
        suffixes=("_orig_unused", "_hard_unused"),
    )
    desired = [
        ("support_rate", "Support rate"),
        ("strict_support_rate", "Strict support"),
        ("fabrication_rate", "Fabrication rate"),
        ("coverage", "Coverage"),
        ("conditional_accuracy_given_emitted", "Conditional accuracy"),
    ]
    rows: list[dict[str, Any]] = []
    for _, row in merged.sort_values("display_regime").iterrows():
        out: dict[str, Any] = {
            "Regime": row.get("display_regime", row.get("regime", "unknown")),
            "Regime ID": row.get("regime", "unknown"),
        }
        for base, label in desired:
            om = row.get(f"{base}_mean_original")
            ol = row.get(f"{base}_ci_low_original")
            oh = row.get(f"{base}_ci_high_original")
            hm = row.get(f"{base}_mean_harder")
            hl = row.get(f"{base}_ci_low_harder")
            hh = row.get(f"{base}_ci_high_harder")
            if pd.notna(om) and pd.notna(ol) and pd.notna(oh):
                out[f"{label} (original)"] = ci_text(om, ol, oh)
            if pd.notna(hm) and pd.notna(hl) and pd.notna(hh):
                out[f"{label} (harder pool)"] = ci_text(hm, hl, hh)
            if pd.notna(om) and pd.notna(hm):
                out[f"Delta {label}"] = f"{100.0 * (float(hm) - float(om)):+.1f}"
        rows.append(out)
    return pd.DataFrame(rows)


def gather_per_example_frames(task01_dir: Path) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for path in sorted(task01_dir.glob("per_example_metrics_*.csv")):
        df = load_csv(path)
        if "regime" not in df.columns:
            stem = path.stem.replace("per_example_metrics_", "")
            df = df.assign(regime=stem)
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True, sort=False)


def prepare_failure_frame(df: pd.DataFrame, default_condition: str) -> pd.DataFrame:
    out = df.copy()
    if out.empty:
        return out
    if "condition" not in out.columns:
        out["condition"] = default_condition
    out["regime"] = ensure_series(out, "regime", "unknown").astype(str)
    out["display_regime"] = ensure_series(out, "display_regime", out["regime"]).astype(str)
    out["domain"] = ensure_series(out, "domain", "all").astype(str)
    out["domain_display"] = ensure_series(out, "domain_display", out["domain"]).astype(str)
    out["label"] = ensure_series(out, "label", "unknown").astype(str)
    out["reference_id"] = ensure_series(out, "reference_id", "").fillna("").astype(str)
    out["fabricated_bool"] = to_bool_series(out, "fabricated_flag", 0) | out["label"].str.lower().eq("fabricated")
    out["unsupported_bool"] = to_bool_series(out, "unsupported_flag", 0) | out["label"].str.lower().eq("unsupported")
    out["partial_bool"] = out["label"].str.lower().eq("partial")
    out["abstained_bool"] = to_bool_series(out, "abstained_flag", 0) | out["label"].str.lower().eq("abstained")
    out["used_metadata_bool"] = ensure_series(out, "used_metadata", False).fillna(False).astype(bool)
    out["used_passages_bool"] = ensure_series(out, "used_passages", False).fillna(False).astype(bool)
    out["candidate_rank_num"] = to_numeric_series(out, "candidate_rank")
    out["evidence_score_num"] = to_numeric_series(out, "evidence_score")
    out["nonexistent_reference"] = (
        out["fabricated_bool"]
        & (
            out["reference_id"].eq("")
            | out["reference_id"].str.contains("fabricated", case=False, na=False)
            | out["candidate_rank_num"].fillna(-1).ge(9999)
        )
    )
    out["metadata_mismatch"] = (
        (out["fabricated_bool"] | out["unsupported_bool"])
        & out["used_metadata_bool"]
        & ~out["used_passages_bool"]
    )
    out["plausible_unsupported"] = (
        (out["fabricated_bool"] | out["unsupported_bool"] | out["partial_bool"])
        & ~out["nonexistent_reference"]
        & ~out["metadata_mismatch"]
    )
    out["failure_type"] = np.select(
        [
            out["abstained_bool"],
            out["nonexistent_reference"],
            out["metadata_mismatch"],
            out["plausible_unsupported"],
        ],
        [
            "abstained",
            "nonexistent reference",
            "metadata mismatch",
            "plausible-but-unsupported citation",
        ],
        default="supported / no failure",
    )
    return out


def summarize_failure_table(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    grouped = (
        df.groupby(group_cols + ["failure_type"], dropna=False)
        .size()
        .rename("count")
        .reset_index()
    )
    totals = grouped.groupby(group_cols, dropna=False)["count"].transform("sum")
    grouped["share_within_group"] = np.where(totals.gt(0), grouped["count"] / totals, np.nan)
    grouped["share_within_group_pct"] = grouped["share_within_group"].map(lambda x: pct_text(x) if pd.notna(x) else "NA")
    return grouped.sort_values(group_cols + ["count", "failure_type"], ascending=[True] * len(group_cols) + [False, True])


def make_tradeoff_figure(main_df: pd.DataFrame, stress_df: pd.DataFrame, output_path: Path) -> pd.DataFrame:
    original = main_df.copy()
    original["condition"] = "original"
    stress = stress_df.copy()
    if "condition" in stress.columns:
        stress = stress[stress["condition"].astype(str).eq("harder_pool")].copy()
    else:
        stress["condition"] = "harder_pool"
    combined = pd.concat([original, stress], ignore_index=True, sort=False)
    required = ["support_rate_mean", "fabrication_rate_mean", "coverage_mean"]
    missing = [col for col in required if col not in combined.columns]
    if missing:
        safe_print(f"Skipping figure; missing columns: {missing}")
        return combined
    fig, ax = plt.subplots(figsize=(9.5, 6.5))
    markers = {"original": "o", "harder_pool": "s"}
    colors = {
        "Passage-aware verification": "#1f77b4",
        "Intrinsic self-verification": "#d62728",
        "Metadata-aware verification": "#2ca02c",
        "Retrieval-only": "#9467bd",
        "Rerank + support enforcement": "#ff7f0e",
    }
    for regime, sub in combined.groupby("display_regime", dropna=False):
        sub = sub.sort_values("condition")
        color = colors.get(str(regime), "#4c4c4c")
        for _, row in sub.iterrows():
            x = 100.0 * float(row["fabrication_rate_mean"])
            y = 100.0 * float(row["support_rate_mean"])
            size = 250 + 900 * float(row.get("coverage_mean", 0.0))
            marker = markers.get(str(row.get("condition", "original")), "o")
            ax.scatter(x, y, s=size, c=color, marker=marker, alpha=0.8, edgecolors="black", linewidths=0.7)
            ax.annotate(
                f"{row.get('regime', regime)} ({row.get('condition', 'original')})",
                (x, y),
                textcoords="offset points",
                xytext=(6, 4),
                fontsize=8,
            )
        if len(sub) >= 2:
            ax.plot(
                100.0 * sub["fabrication_rate_mean"].astype(float),
                100.0 * sub["support_rate_mean"].astype(float),
                color=color,
                linewidth=1.1,
                alpha=0.55,
            )
    ax.set_xlabel("Fabrication rate (%)")
    ax.set_ylabel("Support rate (%)")
    ax.set_title("Support-fabrication tradeoff across original and harder-pool regimes")
    ax.grid(True, alpha=0.25, linestyle="--")
    coverage_values = sorted({round(float(x), 2) for x in combined["coverage_mean"].dropna().tolist()})
    legend_sizes = coverage_values[:: max(1, len(coverage_values) // 3)] if coverage_values else [0.5, 0.75, 0.9]
    handles = [
        ax.scatter([], [], s=250 + 900 * cov, c="#999999", edgecolors="black", alpha=0.5, label=f"coverage {100*cov:.0f}%")
        for cov in legend_sizes[:3]
    ]
    handles.extend(
        [
            ax.scatter([], [], s=140, marker="o", c="#666666", edgecolors="black", label="original"),
            ax.scatter([], [], s=140, marker="s", c="#666666", edgecolors="black", label="harder pool"),
        ]
    )
    ax.legend(handles=handles, loc="lower left", frameon=True, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    return combined


def make_claim_audit(main_df: pd.DataFrame, paired_df: pd.DataFrame, robustness_summary: dict[str, Any]) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    support_rows = paired_df[
        paired_df["metric"].astype(str).eq("support_rate")
        & paired_df["regime_a"].astype(str).eq("evidence_aware")
        & paired_df["significant_at_0_05"].astype(bool)
    ].copy()
    if not support_rows.empty:
        comparators = ", ".join(sorted(support_rows["display_regime_b"].astype(str).unique()))
        records.append(
            {
                "claim": "Passage-aware verification improves support rate over weaker original-pool baselines.",
                "status": "confirmatory",
                "basis": f"Paired tests significant against {comparators}.",
            }
        )
    fab_rows = paired_df[
        paired_df["metric"].astype(str).eq("fabrication_rate")
        & paired_df["regime_a"].astype(str).eq("evidence_aware")
        & paired_df["significant_at_0_05"].astype(bool)
        & paired_df["effect_size"].astype(float).lt(0)
    ].copy()
    if not fab_rows.empty:
        records.append(
            {
                "claim": "Passage-aware verification reduces fabrication rate relative to weaker original-pool baselines.",
                "status": "confirmatory",
                "basis": "Negative paired differences with Holm-adjusted significance.",
            }
        )
    coverage_rows = paired_df[
        paired_df["metric"].astype(str).eq("coverage")
        & paired_df["regime_a"].astype(str).eq("evidence_aware")
    ].copy()
    if not coverage_rows.empty:
        significant = coverage_rows["significant_at_0_05"].astype(bool).any()
        records.append(
            {
                "claim": "Coverage gains should be treated as descriptive rather than claimed as reliable improvements.",
                "status": "descriptive" if not significant else "confirmatory",
                "basis": "No significant coverage differences in paired tests." if not significant else "Coverage tests were significant.",
            }
        )
    harder_pool_top = None
    if not main_df.empty and "display_regime" in main_df.columns:
        harder_pool_top = robustness_summary.get("conclusion", "")
        records.append(
            {
                "claim": "Under the harder pool, recommendations should be benchmark-conditional rather than universal.",
                "status": "descriptive",
                "basis": str(harder_pool_top) or "Robustness summary recommends condition-specific interpretation.",
            }
        )
    records.append(
        {
            "claim": "The harder-pool comparison broadens scope but does not by itself establish new inferential wins without paired stress tests.",
            "status": "descriptive",
            "basis": "Harder-pool table is available, but no matched significance file was provided for that setting.",
        }
    )
    return pd.DataFrame(records)


def save_table(df: pd.DataFrame, csv_path: Path, tex_path: Path) -> None:
    df.to_csv(csv_path, index=False)
    latex_df = df.fillna("NA")
    tex_path.write_text(
        latex_df.to_latex(index=False, escape=False, na_rep="NA"),
        encoding="utf-8",
    )


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = task_dir
    for parent in task_dir.parents:
        if (parent / "exp").exists() and parent.name != "exp":
            project_root = parent
            break
    task01_dir = task_dir.parent / "revrun_20260418_165315_r01_task_01"
    task02_dir = task_dir.parent / "revrun_20260418_165315_r01_task_02"
    results_path = task_dir / "results.json"
    safe_print("Resolving artifact locations from script path.")
    safe_print(f"Task directory: {task_dir}")
    safe_print(f"Project root: {project_root}")
    safe_print(f"Task 01 directory: {task01_dir}")
    safe_print(f"Task 02 directory: {task02_dir}")

    try:
        safe_print("Loading task 01 and task 02 outputs.")
        main_df = load_csv(task01_dir / "reconciled_main_results.csv")
        paired_df = load_csv(task01_dir / "paired_significance.csv")
        bootstrap_df = load_csv(task01_dir / "bootstrap_ci_summary.csv")
        stress_df = load_csv(task02_dir / "comparison_table.csv")
        stress_predictions = load_csv(task02_dir / "combined_predictions_under_stress.csv")
        harder_pool_df = load_csv(task02_dir / "harder_pool_definition.csv")
        all_per_example = gather_per_example_frames(task01_dir)

        safe_print("Inspecting schemas and discovering available metric families.")
        schema_summary = {
            "main_columns": list(main_df.columns),
            "stress_columns": list(stress_df.columns),
            "paired_columns": list(paired_df.columns),
            "bootstrap_columns": list(bootstrap_df.columns),
            "per_example_columns": list(all_per_example.columns),
            "stress_prediction_columns": list(stress_predictions.columns),
            "harder_pool_columns": list(harder_pool_df.columns),
            "metric_families_main": existing_columns(main_df, ["support_rate_", "strict_support_rate_", "fabrication_rate_", "coverage_", "conditional_accuracy_given_emitted_"]),
            "metric_families_stress": existing_columns(stress_df, ["support_rate_", "strict_support_rate_", "fabrication_rate_", "coverage_", "conditional_accuracy_given_emitted_"]),
            "discovered_main_metrics": discover_summary_metrics(main_df),
            "discovered_stress_metrics": discover_summary_metrics(stress_df),
        }

        safe_print("Building publication-ready tables.")
        main_table = make_main_table(main_df)
        robustness_table = make_robustness_table(main_df, stress_df)
        save_table(main_table, task_dir / "final_main_table.csv", task_dir / "final_main_table.tex")
        save_table(robustness_table, task_dir / "harder_pool_robustness_table.csv", task_dir / "harder_pool_robustness_table.tex")

        safe_print("Deriving failure-type breakdowns.")
        prepared_main = prepare_failure_frame(all_per_example, default_condition="original")
        prepared_stress = prepare_failure_frame(stress_predictions, default_condition="harder_pool")
        failure_input = pd.concat([prepared_main, prepared_stress], ignore_index=True, sort=False)
        failure_overall = summarize_failure_table(failure_input, ["condition", "display_regime"])
        failure_by_domain = summarize_failure_table(failure_input, ["condition", "display_regime", "domain_display"])
        save_table(failure_overall, task_dir / "failure_type_breakdown.csv", task_dir / "failure_type_breakdown.tex")
        save_table(failure_by_domain, task_dir / "failure_type_breakdown_by_domain.csv", task_dir / "failure_type_breakdown_by_domain.tex")

        safe_print("Rendering tradeoff figure.")
        combined_tradeoff = make_tradeoff_figure(main_df, stress_df, task_dir / "support_fabrication_tradeoff.png")

        safe_print("Preparing claim audit.")
        robustness_summary_path = task02_dir / "robustness_summary.json"
        robustness_summary = json.loads(robustness_summary_path.read_text(encoding="utf-8")) if robustness_summary_path.exists() else {}
        claim_audit = make_claim_audit(main_df, paired_df, robustness_summary)
        claim_audit.to_csv(task_dir / "claim_audit.csv", index=False)
        write_json(task_dir / "claim_audit.json", {"claims": claim_audit.to_dict(orient="records")})
        claim_lines = [
            f"- [{row['status']}] {row['claim']} Basis: {row['basis']}"
            for row in claim_audit.to_dict(orient="records")
        ]
        (task_dir / "claim_audit_summary.txt").write_text("\n".join(claim_lines) + "\n", encoding="utf-8")

        safe_print("Writing summary metrics.")
        results = {
            "status": "ok",
            "project_root": str(project_root),
            "task_dir": str(task_dir),
            "task01_dir": str(task01_dir),
            "task02_dir": str(task02_dir),
            "schema_summary": schema_summary,
            "artifacts": {
                "final_main_table_csv": "final_main_table.csv",
                "final_main_table_tex": "final_main_table.tex",
                "harder_pool_robustness_table_csv": "harder_pool_robustness_table.csv",
                "harder_pool_robustness_table_tex": "harder_pool_robustness_table.tex",
                "failure_type_breakdown_csv": "failure_type_breakdown.csv",
                "failure_type_breakdown_tex": "failure_type_breakdown.tex",
                "failure_type_breakdown_by_domain_csv": "failure_type_breakdown_by_domain.csv",
                "failure_type_breakdown_by_domain_tex": "failure_type_breakdown_by_domain.tex",
                "claim_audit_csv": "claim_audit.csv",
                "claim_audit_json": "claim_audit.json",
                "claim_audit_summary_txt": "claim_audit_summary.txt",
                "tradeoff_figure_png": "support_fabrication_tradeoff.png",
            },
            "key_metrics": {
                "num_main_regimes": int(len(main_df)),
                "num_stress_rows": int(len(stress_df)),
                "num_failure_rows_original": int(len(prepared_main)),
                "num_failure_rows_harder_pool": int(len(prepared_stress)),
                "harder_pool_mean_size": float(pd.to_numeric(harder_pool_df.get("pool_size"), errors="coerce").dropna().mean()) if "pool_size" in harder_pool_df.columns else None,
                "main_table_rows": int(len(main_table)),
                "robustness_table_rows": int(len(robustness_table)),
                "failure_overall_rows": int(len(failure_overall)),
                "failure_by_domain_rows": int(len(failure_by_domain)),
                "claim_audit_rows": int(len(claim_audit)),
            },
            "tradeoff_points": combined_tradeoff[
                [col for col in ["condition", "regime", "display_regime", "support_rate_mean", "fabrication_rate_mean", "coverage_mean", "conditional_accuracy_given_emitted_mean"] if col in combined_tradeoff.columns]
            ].to_dict(orient="records"),
        }
        write_json(results_path, results)
        safe_print("Analysis completed successfully.")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, error_payload)
        safe_print(f"Analysis failed: {type(exc).__name__}: {exc}")
        safe_print(error_payload["traceback"])
        return 1


if __name__ == "__main__":
    raise SystemExit(main())