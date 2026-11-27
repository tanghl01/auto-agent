from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import os
import platform
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
OUTCOME_PATH = (
    PROJECT_ROOT / "exp" / "outcome_blind_hybrid_20260725" / "run.py"
)
PREDICTION_DIR = (
    PROJECT_ROOT
    / "exp"
    / "row_level_remediation_20260725"
    / "artifacts"
    / "predictions"
)

ROLE_PARTITIONS = 10
TARGET_BUDGET = 0.10
N_REPLICATES = 100
ROLE_NAMESPACE_PREFIX = "ara.target_role_sensitivity.v1"
DRAW_NAMESPACE_PREFIX = "ara.target_draw_sensitivity.v1"
METHODS = (
    "target_recalibrated_split",
    "target_recalibrated_mondrian",
)


def load_module(name: str, path: Path) -> Any:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import {path}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[name] = module
    specification.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_target(path: Path) -> tuple[int, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    return descriptor, Path(name)


def atomic_json(path: Path, payload: Any) -> None:
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    materialized = list(rows)
    if not materialized:
        raise ValueError(f"Refusing to write an empty CSV: {path}")
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(materialized[0]))
            writer.writeheader()
            writer.writerows(materialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_text(path: Path, text: str) -> None:
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_parquet(path: Path, frame: pd.DataFrame) -> None:
    descriptor, temporary = atomic_target(path)
    os.close(descriptor)
    try:
        frame.to_parquet(
            temporary,
            index=False,
            compression="zstd",
            engine="pyarrow",
        )
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def evaluate_role_partition(
    frame: pd.DataFrame,
    role_index: int,
    outcome: Any,
    task01: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    outcome.ROLE_NAMESPACE = f"{ROLE_NAMESPACE_PREFIX}.{role_index:02d}"
    outcome.DRAW_NAMESPACE = f"{DRAW_NAMESPACE_PREFIX}.{role_index:02d}"
    _, pool_frame, test_frame, role_audit = outcome.outcome_blind_roles(frame)
    pool = outcome.arrays(pool_frame)
    test = outcome.arrays(test_frame)
    subgroup_specs, subgroup_axes = outcome.subgroup_masks(test_frame)
    fixed_utility = (
        task01.auroc_score(test["y"], test["point_score"]),
        task01.average_precision_score(test["y"], test["point_score"]),
    )
    dataset = str(role_audit["dataset"])
    shift = str(role_audit["shift"])
    seed = int(role_audit["seed"])
    target_domain_n = len(pool["y"]) + len(test["y"])
    requested = max(
        1, int(math.floor(TARGET_BUDGET * target_domain_n + 0.5))
    )
    split_q: list[float] = []
    mondrian_q0: list[float] = []
    mondrian_q1: list[float] = []
    class_counts: list[tuple[int, int]] = []
    for replicate in range(N_REPLICATES):
        draw_seed = outcome.deterministic_draw_seed(
            dataset, shift, seed, TARGET_BUDGET, replicate
        )
        selected = np.random.default_rng(draw_seed).choice(
            len(pool["y"]), size=requested, replace=False
        )
        selected_y = pool["y"][selected]
        counts = np.bincount(selected_y, minlength=2)
        class_counts.append((int(counts[0]), int(counts[1])))
        q, q0, q1 = task01.calibration_thresholds(
            pool["score0"][selected],
            pool["score1"][selected],
            selected_y,
        )
        split_q.append(q)
        mondrian_q0.append(q0)
        mondrian_q1.append(q1)

    q0_values = np.concatenate(
        (
            np.asarray(split_q, dtype=np.float64),
            np.asarray(mondrian_q0, dtype=np.float64),
        )
    )
    q1_values = np.concatenate(
        (
            np.asarray(split_q, dtype=np.float64),
            np.asarray(mondrian_q1, dtype=np.float64),
        )
    )
    evaluations = task01.evaluate_threshold_batch(
        test["score0"],
        test["score1"],
        test["y"],
        test["point_score"],
        q0_values,
        q1_values,
        subgroup_specs,
        subgroup_axes,
        fixed_utility,
    )
    rows: list[dict[str, Any]] = []
    for method_index, (method, method_q0, method_q1) in enumerate(
        (
            ("target_recalibrated_split", split_q, split_q),
            (
                "target_recalibrated_mondrian",
                mondrian_q0,
                mondrian_q1,
            ),
        )
    ):
        for replicate in range(N_REPLICATES):
            count0, count1 = class_counts[replicate]
            rows.append(
                {
                    "role_index": role_index,
                    "dataset": dataset,
                    "shift": shift,
                    "seed": seed,
                    "method": method,
                    "budget_fraction": TARGET_BUDGET,
                    "replicate": replicate,
                    "n_calibration": requested,
                    "n_calibration_class_0": count0,
                    "n_calibration_class_1": count1,
                    "qhat_0": method_q0[replicate],
                    "qhat_1": method_q1[replicate],
                    **evaluations[
                        method_index * N_REPLICATES + replicate
                    ],
                }
            )
    role_audit["role_index"] = role_index
    return rows, role_audit


def aggregate_by_role(
    metrics: pd.DataFrame, outcome: Any
) -> pd.DataFrame:
    outputs: list[pd.DataFrame] = []
    for role_index, subset in metrics.groupby("role_index", sort=True):
        summary = outcome.aggregate_equal_dataset(subset)
        summary["role_index"] = int(role_index)
        outputs.append(summary)
    return pd.concat(outputs, ignore_index=True)


def write_table(
    role_summary: pd.DataFrame,
    lineage: pd.DataFrame,
) -> None:
    display = {
        "target_recalibrated_split": "Target split",
        "target_recalibrated_mondrian": "Target Mondrian",
    }
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{Sensitivity to ten independently namespaced, outcome-blind "
        r"target pool/test partitions at the 10\% budget. Entries give the "
        r"mean and range across role partitions; calibration draws and model "
        r"seeds are held to the same protocol within each partition.}",
        r"\label{tab:role-randomization}",
        r"\begin{tabular}{lrrr}",
        r"\toprule",
        r"Method & Coverage & Set size & Lineage coverage \\",
        r"\midrule",
    ]
    for method in METHODS:
        subset = role_summary.loc[role_summary["method"] == method]
        lineage_row = lineage.loc[lineage["method"] == method].iloc[0]
        lines.append(
            f"{display[method]} & "
            f"{subset['coverage'].mean():.4f} "
            f"[{subset['coverage'].min():.4f}, {subset['coverage'].max():.4f}] & "
            f"{subset['mean_set_size'].mean():.4f} "
            f"[{subset['mean_set_size'].min():.4f}, "
            f"{subset['mean_set_size'].max():.4f}] & "
            f"{float(lineage_row['coverage']):.4f} \\\\"
        )
    lines.extend(
        [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    )
    atomic_text(
        RUN_DIR / "table_role_randomization.tex", "\n".join(lines)
    )


def main() -> int:
    started = time.time()
    outcome = load_module("ara_outcome_role_sensitivity", OUTCOME_PATH)
    task01 = outcome.load_task01()
    prediction_paths = sorted(PREDICTION_DIR.glob("*__predictions.parquet"))
    if len(prediction_paths) != 60:
        raise RuntimeError(
            f"Expected 60 prediction files, observed {len(prediction_paths)}"
        )
    rows: list[dict[str, Any]] = []
    role_audits: list[dict[str, Any]] = []
    input_hashes: list[dict[str, str]] = []
    for pair_index, path in enumerate(prediction_paths, start=1):
        frame = pd.read_parquet(path)
        input_hashes.append(
            {
                "path": str(path.relative_to(PROJECT_ROOT)),
                "sha256": sha256_file(path),
            }
        )
        for role_index in range(ROLE_PARTITIONS):
            role_rows, audit = evaluate_role_partition(
                frame, role_index, outcome, task01
            )
            rows.extend(role_rows)
            role_audits.append(audit)
        print(f"[pair] {pair_index}/60 {path.name}", flush=True)

    metrics = pd.DataFrame(rows)
    atomic_parquet(
        RUN_DIR / "role_randomization_replicate_metrics.parquet",
        metrics,
    )
    atomic_csv(RUN_DIR / "role_randomization_audit.csv", role_audits)
    role_summary = aggregate_by_role(metrics, outcome)
    atomic_csv(
        RUN_DIR / "role_randomization_equal_dataset_summary.csv",
        role_summary.to_dict(orient="records"),
    )
    lineage = outcome.stratified_headline()
    lineage = lineage.loc[
        lineage["method"].isin(METHODS)
        & np.isclose(lineage["budget_fraction"], TARGET_BUDGET)
    ].copy()
    write_table(role_summary, lineage)

    distribution_rows: list[dict[str, Any]] = []
    for method in METHODS:
        subset = role_summary.loc[role_summary["method"] == method]
        lineage_row = lineage.loc[lineage["method"] == method].iloc[0]
        row: dict[str, Any] = {
            "method": method,
            "role_partition_count": ROLE_PARTITIONS,
        }
        for metric in outcome.METRICS:
            values = subset[metric].to_numpy(dtype=float)
            row[f"{metric}_mean"] = float(np.nanmean(values))
            row[f"{metric}_sd_across_roles"] = float(
                np.nanstd(values, ddof=1)
            )
            row[f"{metric}_minimum"] = float(np.nanmin(values))
            row[f"{metric}_maximum"] = float(np.nanmax(values))
            row[f"{metric}_lineage"] = float(lineage_row[metric])
            row[f"delta_{metric}_minimum"] = float(
                np.nanmin(values - float(lineage_row[metric]))
            )
            row[f"delta_{metric}_maximum"] = float(
                np.nanmax(values - float(lineage_row[metric]))
            )
        distribution_rows.append(row)
    atomic_csv(
        RUN_DIR / "role_randomization_distribution.csv",
        distribution_rows,
    )

    mondrian = next(
        row
        for row in distribution_rows
        if row["method"] == "target_recalibrated_mondrian"
    )
    results = {
        "schema_version": "ara.public_shift.role_randomization.v1",
        "status": "completed",
        "design": {
            "independent_role_namespaces": ROLE_PARTITIONS,
            "pairs_per_namespace": 60,
            "target_budget": TARGET_BUDGET,
            "calibration_draws_per_pair_namespace": N_REPLICATES,
            "role_assignment": (
                "Smallest SHA-256 hashes of namespace, dataset, shift, model "
                "seed, and stable row ID receive the fixed target-pool count; "
                "labels, scores, and covariates are not read."
            ),
            "estimand": (
                "Within-draw mean, then seed, shift, dataset, and equal-dataset "
                "means; nonlinear gap metrics are formed within each draw "
                "before averaging."
            ),
        },
        "counts": {
            "prediction_files": len(prediction_paths),
            "role_assignment_pairs": len(role_audits),
            "target_calibration_draws": (
                len(role_audits) * N_REPLICATES
            ),
            "metric_rows": len(metrics),
        },
        "headline_target_mondrian": {
            "coverage_mean": mondrian["coverage_mean"],
            "coverage_range": [
                mondrian["coverage_minimum"],
                mondrian["coverage_maximum"],
            ],
            "coverage_sd_across_roles": mondrian[
                "coverage_sd_across_roles"
            ],
            "coverage_lineage": mondrian["coverage_lineage"],
            "coverage_delta_range_vs_lineage": [
                mondrian["delta_coverage_minimum"],
                mondrian["delta_coverage_maximum"],
            ],
            "mean_set_size_mean": mondrian["mean_set_size_mean"],
            "mean_set_size_range": [
                mondrian["mean_set_size_minimum"],
                mondrian["mean_set_size_maximum"],
            ],
        },
        "validation": {
            "all_role_assignments_outcome_blind": all(
                not bool(row["assignment_uses_outcome"])
                for row in role_audits
            ),
            "all_roles_disjoint": all(
                int(row["pool_test_overlap"]) == 0 for row in role_audits
            ),
            "all_expected_role_pairs": (
                len(role_audits) == 60 * ROLE_PARTITIONS
            ),
            "all_core_metrics_finite": bool(
                np.isfinite(
                    metrics[
                        [
                            "coverage",
                            "mean_set_size",
                            "class_0_coverage",
                            "class_1_coverage",
                            "auroc",
                            "auprc",
                        ]
                    ].to_numpy(dtype=float)
                ).all()
            ),
        },
        "provenance": {
            "script_sha256": sha256_file(SCRIPT_PATH),
            "outcome_analysis_sha256": sha256_file(OUTCOME_PATH),
            "input_prediction_files": input_hashes,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "runtime_seconds": time.time() - started,
            "command": (
                "python exp/role_randomization_sensitivity_20260725/run.py"
            ),
        },
        "outputs": [
            "role_randomization_replicate_metrics.parquet",
            "role_randomization_audit.csv",
            "role_randomization_equal_dataset_summary.csv",
            "role_randomization_distribution.csv",
            "table_role_randomization.tex",
        ],
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(json.dumps(results["headline_target_mondrian"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
