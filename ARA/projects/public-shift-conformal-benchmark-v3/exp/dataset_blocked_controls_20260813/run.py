from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


SCHEMA_VERSION = "ara.public_shift.dataset_blocked_controls.v1"
PRIMARY_ALPHA = 0.10
PRIMARY_BUDGET = 0.10
EXPECTED_DATASETS = 3
EXPECTED_SHIFTS = 12
EXPECTED_PAIRS = 60
EXPECTED_SEEDS_PER_SHIFT = 5
EXPECTED_TARGET_REPLICATES = 20
TOLERANCE = 1.0e-12


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_csv(path: Path, frame: pd.DataFrame) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(temporary, index=False)
    temporary.replace(path)


def pair_key(frame: pd.DataFrame) -> pd.Series:
    return (
        frame["dataset"].astype(str)
        + "::"
        + frame["shift"].astype(str)
        + "::"
        + frame["seed"].astype(str)
    )


def equal_hierarchy_average(
    frame: pd.DataFrame, metric_columns: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    shift_level = (
        frame.groupby(["dataset", "shift"], as_index=False, sort=True)[
            metric_columns
        ]
        .mean()
        .sort_values(["dataset", "shift"], ignore_index=True)
    )
    dataset_level = (
        shift_level.groupby("dataset", as_index=False, sort=True)[metric_columns]
        .mean()
        .sort_values("dataset", ignore_index=True)
    )
    return shift_level, dataset_level


def main() -> int:
    started_at = utc_now()
    timer = time.monotonic()
    run_dir = Path(__file__).resolve().parent
    project_root = run_dir.parents[1]
    source_dir = project_root / "exp" / "source_role_outcome_blind_20260725"
    input_paths = {
        "in_domain_controls": source_dir / "no_shift_control.csv",
        "shift_pair_metrics": source_dir / "pair_metrics.csv",
        "multi_alpha_target_metrics": source_dir
        / "multi_alpha_target_metrics.parquet",
        "role_assignments": source_dir / "role_assignments.csv",
        "role_assignment_audit": source_dir / "role_assignment_audit.csv",
        "source_results": source_dir / "results.json",
    }
    for label, path in input_paths.items():
        if not path.is_file():
            raise FileNotFoundError(f"Missing {label}: {path}")

    controls = pd.read_csv(input_paths["in_domain_controls"])
    shifted = pd.read_csv(input_paths["shift_pair_metrics"])
    target = pd.read_parquet(input_paths["multi_alpha_target_metrics"])
    roles = pd.read_csv(input_paths["role_assignments"])
    role_audit = pd.read_csv(input_paths["role_assignment_audit"])
    keys = ["dataset", "shift", "seed"]

    required_shifted = {
        *keys,
        "assignment_uses_outcome",
        "target_pool_test_overlap",
        "blind_source_split_coverage",
        "blind_source_split_mean_set_size",
    }
    if not required_shifted.issubset(shifted.columns):
        raise KeyError(
            f"Shift metrics lack {sorted(required_shifted - set(shifted.columns))}"
        )
    if len(shifted) != EXPECTED_PAIRS or shifted.duplicated(keys).any():
        raise AssertionError("Expected exactly 60 unique shift--seed pairs")
    if shifted["dataset"].nunique() != EXPECTED_DATASETS:
        raise AssertionError("Expected three datasets")
    if shifted[["dataset", "shift"]].drop_duplicates().shape[0] != EXPECTED_SHIFTS:
        raise AssertionError("Expected 12 dataset-specific shifts")
    seed_counts = shifted.groupby(["dataset", "shift"])["seed"].nunique()
    if not (seed_counts == EXPECTED_SEEDS_PER_SHIFT).all():
        raise AssertionError("Every shift must have five model seeds")
    if shifted["assignment_uses_outcome"].astype(bool).any():
        raise AssertionError("Shifted target role assignment reads outcomes")
    if (shifted["target_pool_test_overlap"].astype(int) != 0).any():
        raise AssertionError("Shifted target pool and test roles overlap")
    if roles["assignment_uses_outcome"].astype(bool).any():
        raise AssertionError("Registered target role assignment reads outcomes")
    if (roles["pool_test_overlap"].astype(int) != 0).any():
        raise AssertionError("Registered target roles overlap")
    if role_audit["assignment_uses_outcome"].astype(bool).any():
        raise AssertionError("Source/target audit contains outcome-aware assignment")
    if role_audit["assignment_uses_features"].astype(bool).any():
        raise AssertionError("Source/target audit contains feature-aware assignment")
    if (role_audit["role_overlap"].astype(int) != 0).any():
        raise AssertionError("Source/target audit contains role overlap")

    control_primary = controls.loc[
        np.isclose(controls["alpha"], PRIMARY_ALPHA)
        & (controls["method"] == "source_split"),
        keys + ["coverage", "mean_set_size"],
    ].rename(
        columns={
            "coverage": "in_domain_control_coverage",
            "mean_set_size": "in_domain_control_mean_set_size",
        }
    )
    if len(control_primary) != EXPECTED_PAIRS or control_primary.duplicated(keys).any():
        raise AssertionError("Primary in-domain control is not one row per pair")
    shifted_primary = shifted.loc[
        :,
        keys
        + [
            "blind_source_split_coverage",
            "blind_source_split_mean_set_size",
        ],
    ].rename(
        columns={
            "blind_source_split_coverage": "shifted_source_coverage",
            "blind_source_split_mean_set_size": "shifted_source_mean_set_size",
        }
    )
    target_primary_rows = target.loc[
        np.isclose(target["alpha"], PRIMARY_ALPHA)
        & np.isclose(target["budget_fraction"], PRIMARY_BUDGET)
        & (target["method"] == "target_recalibrated_mondrian")
    ].copy()
    replicate_counts = target_primary_rows.groupby(keys)["replicate"].nunique()
    if len(replicate_counts) != EXPECTED_PAIRS:
        raise AssertionError("Primary target metrics do not cover all 60 pairs")
    if not (replicate_counts == EXPECTED_TARGET_REPLICATES).all():
        raise AssertionError("Each target pair must have 20 calibration replicates")
    target_primary = (
        target_primary_rows.groupby(keys, as_index=False, sort=True)[
            ["coverage", "mean_set_size"]
        ]
        .mean()
        .rename(
            columns={
                "coverage": "shifted_target_mondrian_coverage",
                "mean_set_size": "shifted_target_mondrian_mean_set_size",
            }
        )
    )
    pair_metrics = control_primary.merge(
        shifted_primary, on=keys, how="inner", validate="one_to_one"
    ).merge(target_primary, on=keys, how="inner", validate="one_to_one")
    if len(pair_metrics) != EXPECTED_PAIRS:
        raise AssertionError("Matched primary merge lost shift--seed pairs")
    pair_metrics["source_shift_coverage_change_vs_control"] = (
        pair_metrics["shifted_source_coverage"]
        - pair_metrics["in_domain_control_coverage"]
    )
    pair_metrics["target_repair_coverage_change_vs_shifted_source"] = (
        pair_metrics["shifted_target_mondrian_coverage"]
        - pair_metrics["shifted_source_coverage"]
    )
    pair_metrics["target_coverage_change_vs_control"] = (
        pair_metrics["shifted_target_mondrian_coverage"]
        - pair_metrics["in_domain_control_coverage"]
    )
    pair_metrics["target_repair_set_size_change_vs_shifted_source"] = (
        pair_metrics["shifted_target_mondrian_mean_set_size"]
        - pair_metrics["shifted_source_mean_set_size"]
    )
    metric_columns = [column for column in pair_metrics if column not in keys]
    shift_level, dataset_level = equal_hierarchy_average(
        pair_metrics, metric_columns
    )

    leave_one_out_rows: list[dict[str, Any]] = []
    for omitted_dataset in dataset_level["dataset"]:
        retained = dataset_level.loc[dataset_level["dataset"] != omitted_dataset]
        row: dict[str, Any] = {
            "omitted_dataset": omitted_dataset,
            "retained_dataset_count": len(retained),
        }
        for metric in metric_columns:
            row[metric] = float(retained[metric].mean())
        leave_one_out_rows.append(row)
    leave_one_out = pd.DataFrame(leave_one_out_rows)

    control_multi = controls.loc[
        controls["method"] == "source_mondrian",
        keys + ["alpha", "nominal_coverage", "coverage", "mean_set_size"],
    ].copy()
    control_multi["context"] = "exchangeable_in_domain_source_mondrian"
    target_multi = target.loc[
        np.isclose(target["budget_fraction"], PRIMARY_BUDGET)
        & (target["method"] == "target_recalibrated_mondrian"),
        keys + ["alpha", "nominal_coverage", "coverage", "mean_set_size"],
    ].copy()
    target_multi = target_multi.groupby(
        keys + ["alpha", "nominal_coverage"], as_index=False, sort=True
    )[["coverage", "mean_set_size"]].mean()
    target_multi["context"] = "shifted_target_mondrian_10pct"
    multi = pd.concat([control_multi, target_multi], ignore_index=True)
    shift_multi = (
        multi.groupby(
            ["context", "dataset", "shift", "alpha", "nominal_coverage"],
            as_index=False,
            sort=True,
        )[["coverage", "mean_set_size"]]
        .mean()
    )
    dataset_multi = (
        shift_multi.groupby(
            ["context", "dataset", "alpha", "nominal_coverage"],
            as_index=False,
            sort=True,
        )[["coverage", "mean_set_size"]]
        .mean()
    )
    dataset_multi["coverage_minus_nominal"] = (
        dataset_multi["coverage"] - dataset_multi["nominal_coverage"]
    )
    equal_multi = (
        dataset_multi.groupby(
            ["context", "alpha", "nominal_coverage"],
            as_index=False,
            sort=True,
        )[["coverage", "mean_set_size", "coverage_minus_nominal"]]
        .mean()
    )
    equal_multi.insert(1, "dataset", "equal_dataset_average")
    multi_summary = pd.concat([dataset_multi, equal_multi], ignore_index=True)
    multi_summary = multi_summary.sort_values(
        ["context", "alpha", "dataset"], ignore_index=True
    )

    pair_path = run_dir / "primary_pair_metrics.csv"
    shift_path = run_dir / "primary_shift_metrics.csv"
    dataset_path = run_dir / "primary_dataset_metrics.csv"
    leave_one_out_path = run_dir / "leave_one_dataset_out.csv"
    multi_path = run_dir / "multi_alpha_dataset_summary.csv"
    atomic_csv(pair_path, pair_metrics)
    atomic_csv(shift_path, shift_level)
    atomic_csv(dataset_path, dataset_level)
    atomic_csv(leave_one_out_path, leave_one_out)
    atomic_csv(multi_path, multi_summary)

    equal_dataset = {
        metric: float(dataset_level[metric].mean()) for metric in metric_columns
    }
    result = {
        "schema_version": SCHEMA_VERSION,
        "created_at_utc": utc_now(),
        "started_at_utc": started_at,
        "runtime_seconds": time.monotonic() - timer,
        "design": {
            "primary_alpha": PRIMARY_ALPHA,
            "primary_nominal_coverage": 1.0 - PRIMARY_ALPHA,
            "primary_target_budget_fraction": PRIMARY_BUDGET,
            "dataset_count": int(pair_metrics["dataset"].nunique()),
            "shift_count": int(
                pair_metrics[["dataset", "shift"]].drop_duplicates().shape[0]
            ),
            "shift_seed_pair_count": len(pair_metrics),
            "seeds_per_shift": EXPECTED_SEEDS_PER_SHIFT,
            "target_calibration_replicates_per_pair": EXPECTED_TARGET_REPLICATES,
            "aggregation_order": (
                "target calibration replicates within shift-seed pair; seeds "
                "within dataset-specific shift; shifts within dataset; equal "
                "weight across the three datasets"
            ),
            "inferential_scope": (
                "descriptive dataset-blocked sensitivity; no p-values treat "
                "seeds, repeated calibration draws, or shifts as independent "
                "samples from a larger dataset population"
            ),
        },
        "key_metrics": {
            "equal_dataset_primary": equal_dataset,
            "leave_one_dataset_out": {
                "source_shift_coverage_change_vs_control_range": [
                    float(
                        leave_one_out[
                            "source_shift_coverage_change_vs_control"
                        ].min()
                    ),
                    float(
                        leave_one_out[
                            "source_shift_coverage_change_vs_control"
                        ].max()
                    ),
                ],
                "target_repair_coverage_change_vs_shifted_source_range": [
                    float(
                        leave_one_out[
                            "target_repair_coverage_change_vs_shifted_source"
                        ].min()
                    ),
                    float(
                        leave_one_out[
                            "target_repair_coverage_change_vs_shifted_source"
                        ].max()
                    ),
                ],
                "target_coverage_change_vs_control_range": [
                    float(
                        leave_one_out[
                            "target_coverage_change_vs_control"
                        ].min()
                    ),
                    float(
                        leave_one_out[
                            "target_coverage_change_vs_control"
                        ].max()
                    ),
                ],
                "target_repair_set_size_change_vs_shifted_source_range": [
                    float(
                        leave_one_out[
                            "target_repair_set_size_change_vs_shifted_source"
                        ].min()
                    ),
                    float(
                        leave_one_out[
                            "target_repair_set_size_change_vs_shifted_source"
                        ].max()
                    ),
                ],
            },
            "multi_alpha_equal_dataset": multi_summary.loc[
                multi_summary["dataset"] == "equal_dataset_average"
            ].to_dict(orient="records"),
        },
        "validation": {
            "expected_pair_count": len(pair_metrics) == EXPECTED_PAIRS,
            "expected_shift_count": (
                shift_level[["dataset", "shift"]].drop_duplicates().shape[0]
                == EXPECTED_SHIFTS
            ),
            "expected_dataset_count": len(dataset_level) == EXPECTED_DATASETS,
            "all_role_assignments_outcome_blind": bool(
                not roles["assignment_uses_outcome"].astype(bool).any()
                and not role_audit["assignment_uses_outcome"].astype(bool).any()
            ),
            "all_role_assignments_feature_blind": bool(
                not role_audit["assignment_uses_features"].astype(bool).any()
            ),
            "all_relevant_roles_disjoint": bool(
                (roles["pool_test_overlap"].astype(int) == 0).all()
                and (role_audit["role_overlap"].astype(int) == 0).all()
            ),
            "target_repair_positive_in_each_dataset": bool(
                (
                    dataset_level[
                        "target_repair_coverage_change_vs_shifted_source"
                    ]
                    > 0.0
                ).all()
            ),
            "target_repair_positive_in_each_leave_one_out_analysis": bool(
                (
                    leave_one_out[
                        "target_repair_coverage_change_vs_shifted_source"
                    ]
                    > 0.0
                ).all()
            ),
            "all_multi_alpha_rows_finite": bool(
                np.isfinite(
                    multi_summary[
                        [
                            "coverage",
                            "mean_set_size",
                            "coverage_minus_nominal",
                        ]
                    ].to_numpy()
                ).all()
            ),
        },
        "provenance": {
            label: {
                "path": str(path.relative_to(project_root)),
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
            }
            for label, path in input_paths.items()
        },
        "outputs": {
            path.name: {"sha256": sha256(path), "bytes": path.stat().st_size}
            for path in (
                pair_path,
                shift_path,
                dataset_path,
                leave_one_out_path,
                multi_path,
            )
        },
        "environment": {
            "python": platform.python_version(),
            "pandas": importlib.metadata.version("pandas"),
            "numpy": importlib.metadata.version("numpy"),
            "pyarrow": importlib.metadata.version("pyarrow"),
            "platform": platform.platform(),
            "executable": Path(sys.executable).name,
        },
    }
    results_path = run_dir / "results.json"
    results_path.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(result["key_metrics"], indent=2, sort_keys=True))
    print(f"runtime_seconds={result['runtime_seconds']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
