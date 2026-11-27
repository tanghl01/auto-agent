"""Independent mechanical checks for the ESWA reliability-strengthening analyses."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
EXP = PROJECT_ROOT / "exp"
METRICS = (
    "coverage",
    "coverage_shortfall",
    "mean_set_size",
    "empty_set_rate",
    "singleton_rate",
    "full_set_rate",
    "class_0_coverage",
    "class_1_coverage",
    "class_coverage_gap",
    "min_subgroup_coverage",
    "max_subgroup_coverage",
    "max_subgroup_abs_deviation",
    "max_subgroup_coverage_gap",
    "auroc",
    "auprc",
    "prevalence",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def relative(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def compare_frame(
    observed: pd.DataFrame,
    expected: pd.DataFrame,
    keys: list[str],
    values: list[str],
    tolerance: float = 1.0e-12,
) -> tuple[bool, float]:
    merged = observed.merge(expected, on=keys, suffixes=("_observed", "_expected"), how="outer", indicator=True)
    if not merged["_merge"].eq("both").all():
        return False, math.inf
    maximum = 0.0
    for value in values:
        delta = np.abs(
            merged[f"{value}_observed"].to_numpy(dtype=float)
            - merged[f"{value}_expected"].to_numpy(dtype=float)
        )
        maximum = max(maximum, float(delta.max(initial=0.0)))
    return maximum <= tolerance, maximum


def aggregate_equal_dataset(frame: pd.DataFrame) -> pd.DataFrame:
    keys = ["dataset", "shift", "seed", "method", "budget_fraction"]
    within_seed = frame.groupby(keys, observed=True)[list(METRICS)].mean().reset_index()
    within_shift = within_seed.groupby(
        ["dataset", "shift", "method", "budget_fraction"], observed=True
    )[list(METRICS)].mean().reset_index()
    within_dataset = within_shift.groupby(
        ["dataset", "method", "budget_fraction"], observed=True
    )[list(METRICS)].mean().reset_index()
    return within_dataset.groupby(["method", "budget_fraction"], observed=True)[list(METRICS)].mean().reset_index()


def verify_results_artifacts(directory: Path, result: dict[str, Any]) -> list[str]:
    mismatches = []
    for name, record in result.get("artifacts", {}).items():
        path = directory / name
        if not path.is_file() or sha256_file(path) != record.get("sha256") or path.stat().st_size != record.get("size_bytes"):
            mismatches.append(name)
    return mismatches


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt")
    args = parser.parse_args()

    nonlinear_dir = EXP / "nonlinear_backbone_20260725"
    nonlinear_metrics = pd.read_parquet(nonlinear_dir / "nonlinear_replicate_metrics.parquet")
    nonlinear_summary = pd.read_csv(nonlinear_dir / "backbone_equal_dataset_summary.csv")
    nonlinear_audit = pd.read_csv(nonlinear_dir / "nonlinear_role_audit.csv")
    nonlinear_result = json.loads((nonlinear_dir / "results.json").read_text())
    reconstructed_nonlinear = aggregate_equal_dataset(nonlinear_metrics)
    observed_lgbm = nonlinear_summary.loc[nonlinear_summary["backbone"] == "LightGBM"]
    nonlinear_match, nonlinear_max_delta = compare_frame(
        observed_lgbm,
        reconstructed_nonlinear,
        ["method", "budget_fraction"],
        list(METRICS),
    )

    lrqr_base_dir = EXP / "lrqr_baseline_20260824"
    lrqr_sens_dir = EXP / "lrqr_boundary_sensitivity_20260824"
    lrqr_base_result = json.loads((lrqr_base_dir / "results.json").read_text())
    lrqr_sens_result = json.loads((lrqr_sens_dir / "results.json").read_text())
    lrqr_base_diag = pd.read_csv(lrqr_base_dir / "lrqr_diagnostics.csv")
    lrqr_sens_diag = pd.read_csv(lrqr_sens_dir / "lrqr_diagnostics.csv")
    lrqr_base_method = "lrqr_300_300_300"
    lrqr_sens_method = "lrqr_expanded_lower_grid_300_300_300"
    lrqr_base_headline = lrqr_base_result["headline"][lrqr_base_method]
    lrqr_sens_headline = lrqr_sens_result["headline"][lrqr_sens_method]
    base_grid = np.asarray(lrqr_base_result["design"]["lrqr"]["lambda_grid"], dtype=float)
    sens_grid = np.asarray(lrqr_sens_result["design"]["lrqr"]["lambda_grid"], dtype=float)

    ot_base_dir = EXP / "shift_aware_baselines_20260813"
    ot_sens_dir = EXP / "ot_setting_sensitivity_20260824"
    ot_base_result = json.loads((ot_base_dir / "results.json").read_text())
    ot_sens_result = json.loads((ot_sens_dir / "results.json").read_text())
    ot_method = "ot_minmax_weighted_cdf_300"
    ot_base = ot_base_result["headline"][ot_method]
    ot_sens = ot_sens_result["headline"][ot_method]
    ot_delta = {key: float(ot_sens[key] - ot_base[key]) for key in ("coverage", "mean_set_size", "class_coverage_gap")}

    selection_dir = EXP / "selection_priority_sensitivity_20260824"
    selection_result = json.loads((selection_dir / "results.json").read_text())
    selection_grid = pd.read_csv(selection_dir / "priority_grid.csv")
    winner_summary = pd.read_csv(selection_dir / "winner_summary.csv")
    reliability_wins = winner_summary.loc[
        (winner_summary["scope"] == "reliability_priority")
        & (winner_summary["method"] == "target_mondrian_300"),
        "wins",
    ]

    tracked_results = (
        (nonlinear_dir, nonlinear_result),
        (lrqr_base_dir, lrqr_base_result),
        (lrqr_sens_dir, lrqr_sens_result),
        (ot_base_dir, ot_base_result),
        (ot_sens_dir, ot_sens_result),
        (selection_dir, selection_result),
    )
    artifact_mismatches = {
        relative(directory): verify_results_artifacts(directory, result)
        for directory, result in tracked_results
    }
    artifact_mismatches = {key: value for key, value in artifact_mismatches.items() if value}

    checks = {
        "nonlinear_metric_rows_12120": len(nonlinear_metrics) == 12120,
        "nonlinear_role_rows_60": len(nonlinear_audit) == 60,
        "nonlinear_roles_outcome_blind": bool((~nonlinear_audit["assignment_uses_outcome"].astype(bool)).all()),
        "nonlinear_roles_disjoint": bool((nonlinear_audit["pool_test_overlap"] == 0).all()),
        "nonlinear_summary_reconstructed": nonlinear_match,
        "lrqr_original_all_selected_lower_endpoint": bool(np.allclose(lrqr_base_diag["selected_lambda"], base_grid.min())),
        "lrqr_grid_extends_sixteenfold_lower": math.isclose(float(sens_grid.min()), float(base_grid.min() / 16.0), rel_tol=1.0e-12),
        "lrqr_expanded_selections_within_grid": bool(
            all(
                np.min(np.abs(sens_grid - float(value))) <= 1.0e-12
                for value in lrqr_sens_diag["selected_lambda"]
            )
        ),
        "lrqr_expanded_not_all_same_selection": lrqr_sens_diag["selected_lambda"].nunique() > 1,
        "lrqr_three_initializations_represented": set(lrqr_sens_diag["selected_initial_beta"]) == {0.25, 1.0, 4.0},
        "ot_alternative_steps_and_rate": (
            ot_sens_result["design"]["ot"]["steps"] == 2000
            and math.isclose(ot_sens_result["design"]["ot"]["learning_rate"], 5.0e-4)
        ),
        "ot_alternative_validation_passed": all(ot_sens_result["validation"].values()),
        "ot_headline_coverage_delta_below_0_005": abs(ot_delta["coverage"]) < 0.005,
        "ot_headline_size_delta_below_0_01": abs(ot_delta["mean_set_size"]) < 0.01,
        "ot_headline_gap_delta_below_0_01": abs(ot_delta["class_coverage_gap"]) < 0.01,
        "selection_grid_286": len(selection_grid) == 286,
        "selection_reliability_grid_65": int(selection_grid["reliability_priority"].sum()) == 65,
        "selection_target_mondrian_wins_all_reliability_weights": len(reliability_wins) == 1 and int(reliability_wins.iloc[0]) == 65,
        "selection_feasibility_screen_unique": selection_result["headline"]["feasibility_screen_methods"] == ["target_mondrian_300"],
        "registered_artifact_hashes_match": not artifact_mismatches,
    }
    inputs = sorted(
        {
            nonlinear_dir / "run.py",
            nonlinear_dir / "nonlinear_replicate_metrics.parquet",
            nonlinear_dir / "nonlinear_role_audit.csv",
            nonlinear_dir / "backbone_equal_dataset_summary.csv",
            nonlinear_dir / "results.json",
            lrqr_base_dir / "results.json",
            lrqr_base_dir / "lrqr_diagnostics.csv",
            lrqr_sens_dir / "run.py",
            lrqr_sens_dir / "results.json",
            lrqr_sens_dir / "lrqr_diagnostics.csv",
            lrqr_sens_dir / "lrqr_cv_trace.csv",
            ot_base_dir / "results.json",
            ot_sens_dir / "run.py",
            ot_sens_dir / "results.json",
            ot_sens_dir / "ot_optimization_trace.csv",
            selection_dir / "run.py",
            selection_dir / "results.json",
            selection_dir / "criterion_summary.csv",
            selection_dir / "priority_grid.csv",
            selection_dir / "winner_summary.csv",
        },
        key=lambda path: relative(path),
    )
    receipt = {
        "schema_version": "ara.public_shift.eswa_reliability_validation.v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "artifact_mismatches": artifact_mismatches,
        "numerical_summary": {
            "nonlinear_summary_max_abs_delta": nonlinear_max_delta,
            "lightgbm_target_mondrian": nonlinear_result["headline"]["target_mondrian_10pct"]["LightGBM"],
            "elastic_target_mondrian": nonlinear_result["headline"]["target_mondrian_10pct"]["Elastic-net SGD"],
            "lrqr_original": lrqr_base_headline,
            "lrqr_expanded_lower_grid": lrqr_sens_headline,
            "lrqr_expanded_lambda_counts": {
                str(key): int(value)
                for key, value in lrqr_sens_diag["selected_lambda"].value_counts().sort_index().items()
            },
            "ot_alternative_minus_original": ot_delta,
            "selection_overall_target_mondrian_win_fraction": float(
                (selection_grid["winner"] == "target_mondrian_300").mean()
            ),
            "selection_reliability_target_mondrian_win_fraction": float(
                (selection_grid.loc[selection_grid["reliability_priority"], "winner"] == "target_mondrian_300").mean()
            ),
        },
        "inputs": [
            {"path": relative(path), "sha256": sha256_file(path), "size_bytes": path.stat().st_size}
            for path in inputs
        ],
    }
    text = json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.receipt:
        output = Path(args.receipt)
        if not output.is_absolute():
            output = PROJECT_ROOT / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
