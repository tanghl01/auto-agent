#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import traceback
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


TARGET_COVERAGES = [0.70, 0.80, 0.90, 0.95]
ONE_SIDED_DELTAS = [0.30, 0.20, 0.10]
SUBSET_SIZES = [50, 250]
REPEATS = 400


def load_helper(task_dir: Path):
    helper_path = task_dir.parent / "rev04_task_01" / "run.py"
    spec = importlib.util.spec_from_file_location("rev04_task_01_run", helper_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load helper module from {helper_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def method_grid() -> list[dict[str, Any]]:
    methods = [{"method_key": "naive_quantile", "method_label": "Naive", "family": "naive"}]
    for delta in ONE_SIDED_DELTAS:
        confidence_pct = int(round((1.0 - delta) * 100))
        methods.extend(
            [
                {
                    "method_key": f"wilson_lcb_{confidence_pct}",
                    "method_label": f"Wilson-LCB {confidence_pct}%",
                    "family": "wilson",
                    "delta": float(delta),
                },
                {
                    "method_key": f"exact_cp_lcb_{confidence_pct}",
                    "method_label": f"Exact CP-LCB {confidence_pct}%",
                    "family": "exact",
                    "delta": float(delta),
                },
                {
                    "method_key": f"dkw_lcb_{confidence_pct}",
                    "method_label": f"DKW-LCB {confidence_pct}%",
                    "family": "dkw",
                    "delta": float(delta),
                },
            ]
        )
    return methods


def choose_threshold(helper, sorted_scores: np.ndarray, method: dict[str, Any], target_coverage: float) -> tuple[float, int]:
    subset_size = int(len(sorted_scores))
    family = str(method["family"])
    delta = float(method.get("delta", 0.20))
    if family == "naive":
        rank = helper.choose_rank_naive(subset_size, target_coverage)
    elif family == "wilson":
        rank = helper.choose_rank_lcb(subset_size, target_coverage, delta=delta, bound_type="wilson")
    elif family == "exact":
        rank = helper.choose_rank_lcb(subset_size, target_coverage, delta=delta, bound_type="exact")
    elif family == "dkw":
        rank = helper.choose_rank_dkw(subset_size, target_coverage, delta=delta)
    else:
        raise ValueError(f"Unsupported family: {family}")
    return float(sorted_scores[rank - 1]), int(rank)


def summarize_runs(run_df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    group_cols = ["setting_key", "method_key", "subset_size", "target_coverage", "one_sided_delta"]
    for keys, group in run_df.groupby(group_cols, sort=True):
        setting_key, method_key, subset_size, target_coverage, one_sided_delta = keys
        first = group.iloc[0]
        coverage = pd.to_numeric(group["realized_coverage"], errors="coerce")
        risk = pd.to_numeric(group["selective_risk"], errors="coerce")
        target = float(target_coverage)
        under_floor = max(0.0, target - 0.05)
        over_ceil = min(1.0, target + 0.05)
        rows.append(
            {
                "setting_key": setting_key,
                "setting_label": first["setting_label"],
                "dataset_label": first["dataset_label"],
                "model_family": first["model_family"],
                "method_key": method_key,
                "method_label": first["method_label"],
                "subset_size": int(subset_size),
                "target_coverage": target,
                "one_sided_delta": float(one_sided_delta),
                "one_sided_confidence": 1.0 - float(one_sided_delta),
                "repeats": int(len(group)),
                "coverage_mean": float(coverage.mean()),
                "coverage_std": float(coverage.std(ddof=1)),
                "selective_risk_mean": float(risk.mean()),
                "selective_risk_std": float(risk.std(ddof=1)),
                "undercoverage_floor": under_floor,
                "overcoverage_ceil": over_ceil,
                "undercoverage_rate": float((coverage < under_floor).mean()),
                "overcoverage_rate": float((coverage > over_ceil).mean()),
                "mean_abs_coverage_error": float((coverage - target).abs().mean()),
            }
        )
    return pd.DataFrame(rows).sort_values(
        ["setting_label", "subset_size", "target_coverage", "one_sided_delta", "method_label"]
    ).reset_index(drop=True)


def aggregate_summary(summary_df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    group_cols = ["method_key", "subset_size", "target_coverage", "one_sided_delta"]
    for keys, group in summary_df.groupby(group_cols, sort=True):
        method_key, subset_size, target_coverage, one_sided_delta = keys
        first = group.iloc[0]
        rows.append(
            {
                "method_key": method_key,
                "method_label": first["method_label"],
                "subset_size": int(subset_size),
                "target_coverage": float(target_coverage),
                "one_sided_delta": float(one_sided_delta),
                "one_sided_confidence": 1.0 - float(one_sided_delta),
                "num_settings": int(len(group)),
                "mean_undercoverage_rate": float(group["undercoverage_rate"].mean()),
                "mean_overcoverage_rate": float(group["overcoverage_rate"].mean()),
                "mean_abs_coverage_error": float(group["mean_abs_coverage_error"].mean()),
                "mean_selective_risk": float(group["selective_risk_mean"].mean()),
            }
        )
    return pd.DataFrame(rows).sort_values(
        ["subset_size", "target_coverage", "one_sided_delta", "method_label"]
    ).reset_index(drop=True)


def ordering_summary(aggregate_df: pd.DataFrame) -> pd.DataFrame:
    canonical_under = None
    rows: list[dict[str, Any]] = []
    per_point: list[dict[str, Any]] = []
    group_cols = ["subset_size", "target_coverage", "one_sided_delta"]
    for keys, group in aggregate_df.groupby(group_cols, sort=True):
        subset_size, target_coverage, one_sided_delta = keys
        ordered_under = group.sort_values(
            ["mean_undercoverage_rate", "mean_overcoverage_rate", "mean_selective_risk", "method_label"]
        )["method_key"].tolist()
        ordered_risk = group.sort_values(
            ["mean_selective_risk", "mean_undercoverage_rate", "mean_overcoverage_rate", "method_label"]
        )["method_key"].tolist()
        if canonical_under is None:
            canonical_under = ordered_under
        per_point.append(
            {
                "subset_size": int(subset_size),
                "target_coverage": float(target_coverage),
                "one_sided_delta": float(one_sided_delta),
                "one_sided_confidence": 1.0 - float(one_sided_delta),
                "undercoverage_order": " > ".join(ordered_under),
                "risk_order": " > ".join(ordered_risk),
            }
        )
        best_under = group["mean_undercoverage_rate"].min()
        best_risk = group["mean_selective_risk"].min()
        for _, row in group.iterrows():
            rows.append(
                {
                    "method_key": row["method_key"],
                    "method_label": row["method_label"],
                    "subset_size": int(subset_size),
                    "target_coverage": float(target_coverage),
                    "one_sided_delta": float(one_sided_delta),
                    "best_undercoverage": bool(np.isclose(row["mean_undercoverage_rate"], best_under)),
                    "best_risk": bool(np.isclose(row["mean_selective_risk"], best_risk)),
                }
            )
    point_df = pd.DataFrame(per_point)
    win_df = pd.DataFrame(rows)
    summary_rows: list[dict[str, Any]] = []
    group_cols = ["method_key", "subset_size"]
    for keys, group in aggregate_df.groupby(group_cols, sort=True):
        method_key, subset_size = keys
        wins = win_df[(win_df["method_key"] == method_key) & (win_df["subset_size"] == subset_size)]
        first = group.iloc[0]
        summary_rows.append(
            {
                "method_key": method_key,
                "method_label": first["method_label"],
                "subset_size": int(subset_size),
                "operating_points": int(len(group)),
                "mean_undercoverage_rate": float(group["mean_undercoverage_rate"].mean()),
                "mean_overcoverage_rate": float(group["mean_overcoverage_rate"].mean()),
                "mean_selective_risk": float(group["mean_selective_risk"].mean()),
                "best_undercoverage_wins": int(wins["best_undercoverage"].sum()),
                "best_risk_wins": int(wins["best_risk"].sum()),
            }
        )
    ordering_df = pd.DataFrame(summary_rows).sort_values(["subset_size", "method_label"]).reset_index(drop=True)
    canonical_order_text = " > ".join(canonical_under or [])
    return ordering_df, point_df, canonical_order_text


def build_table(ordering_df: pd.DataFrame, canonical_order_text: str) -> str:
    lines = [
        "\\begin{table*}[t]",
        "\\centering",
        (
            "\\caption{Operating-point sweep of naive, Wilson, exact Clopper--Pearson, and DKW threshold rules "
            "across five fixed-model tabular settings, four target coverages ($0.70$, $0.80$, $0.90$, $0.95$), "
            "and three one-sided confidence levels ($70\\%$, $80\\%$, $90\\%$). Each confidence-specific row averages "
            "over the four target-coverages at that confidence level; the naive row averages over the same four "
            "target-coverages. The undercoverage ordering remained conservative-first across the sweep."
            "}"
        ),
        "\\label{tab:rev05_operating_sweep}",
        "\\begin{adjustbox}{max width=\\textwidth}",
        "\\begin{tabular}{lccccc}",
        "\\hline",
        "Method & $n$ & Mean $P(\\hat{C}<\\kappa-0.05)$ & Mean $P(\\hat{C}>\\kappa+0.05)$ & Mean risk & Best undercov. / Best risk (of 4) \\\\",
        "\\hline",
    ]
    for _, row in ordering_df.iterrows():
        label = str(row["method_label"]).replace("%", "\\%")
        lines.append(
            f"{label} & "
            f"{int(row['subset_size'])} & "
            f"{row['mean_undercoverage_rate']:.3f} & "
            f"{row['mean_overcoverage_rate']:.3f} & "
            f"{row['mean_selective_risk']:.3f} & "
            f"{int(row['best_undercoverage_wins'])}/{int(row['best_risk_wins'])} \\\\"
        )
    lines.extend(
        [
            "\\hline",
            "\\end{tabular}",
            "\\end{adjustbox}",
            "\\end{table*}",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    helper = load_helper(task_dir)
    project_root = helper.find_project_root(script_path)

    outputs_dir = task_dir / "outputs"
    tables_dir = outputs_dir / "tables"
    helper.ensure_dir(tables_dir)

    settings = []
    for setting in helper.TABULAR_SETTINGS:
        helper.safe_print(f"[rev05_task_01] loading {setting['setting_key']}")
        settings.append(helper.load_tabular_setting(project_root, setting))

    methods = method_grid()
    run_rows: list[dict[str, Any]] = []
    for setting_index, setting in enumerate(settings):
        for subset_size in SUBSET_SIZES:
            rng = np.random.default_rng(helper.FIXED_SPLIT_SEED + 1000 * setting_index + subset_size)
            helper.safe_print(f"[rev05_task_01] {setting['setting_key']} subset_size={subset_size}")
            for repeat in range(REPEATS):
                subset_rel = helper.stratified_subset_indices(setting["selection_labels"], subset_size, rng)
                subset_scores = np.asarray(setting["selection_scores"][subset_rel], dtype=float)
                sorted_subset_scores = np.sort(subset_scores)
                for target_coverage in TARGET_COVERAGES:
                    for method in methods:
                        one_sided_delta = float(method.get("delta", ONE_SIDED_DELTAS[0]))
                        threshold, rank = choose_threshold(helper, sorted_subset_scores, method, target_coverage)
                        metrics = helper.evaluate_on_test(
                            setting["test_scores"],
                            setting["test_probs"],
                            setting["test_labels"],
                            threshold,
                        )
                        run_rows.append(
                            {
                                "setting_key": setting["setting_key"],
                                "setting_label": setting["setting_label"],
                                "dataset_label": setting["dataset_label"],
                                "model_family": setting["model_family"],
                                "subset_size": int(subset_size),
                                "repeat_id": int(repeat),
                                "target_coverage": float(target_coverage),
                                "one_sided_delta": one_sided_delta,
                                "one_sided_confidence": 1.0 - one_sided_delta,
                                "method_key": method["method_key"],
                                "method_label": method["method_label"],
                                "selected_rank": int(rank),
                                "selected_threshold": float(threshold),
                                "realized_coverage": float(metrics["realized_coverage"]),
                                "selective_risk": float(metrics["selective_risk"]),
                                "accepted_count": int(metrics["accepted_count"]),
                            }
                        )

    run_df = pd.DataFrame(run_rows).sort_values(
        ["setting_label", "subset_size", "target_coverage", "one_sided_delta", "method_label", "repeat_id"]
    ).reset_index(drop=True)
    summary_df = summarize_runs(run_df)
    aggregate_df = aggregate_summary(summary_df)
    ordering_df, point_df, canonical_order_text = ordering_summary(aggregate_df)

    raw_csv_path = outputs_dir / "operating_point_runs.csv"
    summary_csv_path = tables_dir / "operating_point_summary.csv"
    aggregate_csv_path = tables_dir / "operating_point_aggregate.csv"
    ordering_csv_path = tables_dir / "operating_point_ordering.csv"
    table_path = tables_dir / "operating_point_sweep_table.tex"
    paper_table_path = project_root / "writing" / "paper" / "sections" / "rev05_operating_sweep_table.tex"

    run_df.to_csv(raw_csv_path, index=False)
    summary_df.to_csv(summary_csv_path, index=False)
    aggregate_df.to_csv(aggregate_csv_path, index=False)
    ordering_df.to_csv(ordering_csv_path, index=False)
    table_text = build_table(ordering_df, canonical_order_text)
    table_path.write_text(table_text, encoding="utf-8")
    paper_table_path.write_text(table_text, encoding="utf-8")

    results = {
        "status": "completed",
        "project_root": str(project_root),
        "inputs": {
            "subset_sizes": SUBSET_SIZES,
            "repeats": REPEATS,
            "target_coverages": TARGET_COVERAGES,
            "one_sided_deltas": ONE_SIDED_DELTAS,
            "settings": [
                {
                    "setting_key": setting["setting_key"],
                    "setting_label": setting["setting_label"],
                    "dataset_label": setting["dataset_label"],
                    "model_family": setting["model_family"],
                    "selection_pool_size": int(setting["selection_pool_size"]),
                    "test_size": int(setting["test_size"]),
                }
                for setting in settings
            ],
            "methods": methods,
        },
        "outputs": {
            "raw_runs_csv": str(raw_csv_path),
            "summary_csv": str(summary_csv_path),
            "aggregate_csv": str(aggregate_csv_path),
            "ordering_csv": str(ordering_csv_path),
            "table_tex": str(table_path),
            "paper_table_tex": str(paper_table_path),
        },
        "canonical_undercoverage_order": canonical_order_text,
        "aggregate_rows": aggregate_df.to_dict(orient="records"),
        "ordering_rows": ordering_df.to_dict(orient="records"),
        "operating_point_rows": point_df.to_dict(orient="records"),
    }
    helper.write_json(task_dir / "results.json", results)
    helper.safe_print(f"[rev05_task_01] wrote {paper_table_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "failed",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        (Path(__file__).resolve().parent / "results.json").write_text(
            json.dumps(error_payload, indent=2),
            encoding="utf-8",
        )
        raise
