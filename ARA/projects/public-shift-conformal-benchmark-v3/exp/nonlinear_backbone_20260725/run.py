from __future__ import annotations

import csv
import gc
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

import lightgbm
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.pipeline import Pipeline


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
LAB_ROOT = Path(
    "/home/biostar/work/projects/lab/publishable_life_science_idea_screen"
)
GENERATOR_PATH = (
    PROJECT_ROOT
    / "exp"
    / "row_level_remediation_20260725"
    / "generate_row_level_predictions.py"
)
OUTCOME_PATH = (
    PROJECT_ROOT / "exp" / "outcome_blind_hybrid_20260725" / "run.py"
)
ELASTIC_SUMMARY_PATH = (
    PROJECT_ROOT
    / "exp"
    / "outcome_blind_hybrid_20260725"
    / "outcome_blind_equal_dataset_summary.csv"
)

PREDICTION_DIR = RUN_DIR / "artifacts" / "predictions"
RESULTS_PATH = RUN_DIR / "results.json"
METRICS_PATH = RUN_DIR / "nonlinear_replicate_metrics.parquet"
ROLE_AUDIT_PATH = RUN_DIR / "nonlinear_role_audit.csv"
PAIR_MANIFEST_PATH = RUN_DIR / "pair_manifest.json"

SEEDS = (0, 1, 2, 3, 4)
TARGET_BUDGET = 0.10
N_REPLICATES = 100
ROLE_NAMESPACE = "ara.nonlinear_lgbm.outcome_blind_role.v1"
DRAW_NAMESPACE = "ara.nonlinear_lgbm.target_draw.v1"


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


def make_lgbm_model(
    dataset: Any,
    seed: int,
    make_preprocessor: Any,
) -> Pipeline:
    classifier = LGBMClassifier(
        objective="binary",
        n_estimators=120,
        learning_rate=0.05,
        num_leaves=31,
        min_child_samples=50,
        subsample=0.80,
        colsample_bytree=0.80,
        reg_lambda=1.0,
        class_weight="balanced",
        random_state=seed,
        n_jobs=4,
        verbosity=-1,
        deterministic=True,
        force_col_wise=True,
    )
    return Pipeline(
        [
            ("preprocess", make_preprocessor(dataset)),
            ("model", classifier),
        ]
    )


def evaluate_prediction_frame(
    frame: pd.DataFrame,
    outcome: Any,
    task01: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    outcome.ROLE_NAMESPACE = ROLE_NAMESPACE
    outcome.DRAW_NAMESPACE = DRAW_NAMESPACE
    source_frame, pool_frame, test_frame, role_audit = (
        outcome.outcome_blind_roles(frame)
    )
    source = outcome.arrays(source_frame)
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
    rows: list[dict[str, Any]] = []

    source_q, source_q0, source_q1 = task01.calibration_thresholds(
        source["score0"], source["score1"], source["y"]
    )
    source_evaluations = task01.evaluate_threshold_batch(
        test["score0"],
        test["score1"],
        test["y"],
        test["point_score"],
        np.asarray([source_q, source_q0]),
        np.asarray([source_q, source_q1]),
        subgroup_specs,
        subgroup_axes,
        fixed_utility,
    )
    for method, q0, q1, evaluation in (
        ("source_split", source_q, source_q, source_evaluations[0]),
        ("source_mondrian", source_q0, source_q1, source_evaluations[1]),
    ):
        rows.append(
            {
                "dataset": dataset,
                "shift": shift,
                "seed": seed,
                "method": method,
                "budget_fraction": 0.0,
                "replicate": -1,
                "n_calibration": int(len(source["y"])),
                "n_calibration_class_0": int((source["y"] == 0).sum()),
                "n_calibration_class_1": int((source["y"] == 1).sum()),
                "qhat_0": q0,
                "qhat_1": q1,
                **evaluation,
            }
        )

    target_domain_n = len(pool["y"]) + len(test["y"])
    requested = max(
        1, int(math.floor(TARGET_BUDGET * target_domain_n + 0.5))
    )
    q_split: list[float] = []
    q0_mondrian: list[float] = []
    q1_mondrian: list[float] = []
    counts: list[tuple[int, int]] = []
    for replicate in range(N_REPLICATES):
        draw_seed = outcome.deterministic_draw_seed(
            dataset, shift, seed, TARGET_BUDGET, replicate
        )
        rng = np.random.default_rng(draw_seed)
        selected = rng.choice(len(pool["y"]), size=requested, replace=False)
        selected_y = pool["y"][selected]
        class_counts = np.bincount(selected_y, minlength=2)
        counts.append((int(class_counts[0]), int(class_counts[1])))
        q, q0, q1 = task01.calibration_thresholds(
            pool["score0"][selected],
            pool["score1"][selected],
            selected_y,
        )
        q_split.append(q)
        q0_mondrian.append(q0)
        q1_mondrian.append(q1)

    all_q0 = np.concatenate(
        (
            np.asarray(q_split, dtype=np.float64),
            np.asarray(q0_mondrian, dtype=np.float64),
        )
    )
    all_q1 = np.concatenate(
        (
            np.asarray(q_split, dtype=np.float64),
            np.asarray(q1_mondrian, dtype=np.float64),
        )
    )
    evaluations = task01.evaluate_threshold_batch(
        test["score0"],
        test["score1"],
        test["y"],
        test["point_score"],
        all_q0,
        all_q1,
        subgroup_specs,
        subgroup_axes,
        fixed_utility,
    )
    for method_index, (method, q0_values, q1_values) in enumerate(
        (
            ("target_recalibrated_split", q_split, q_split),
            (
                "target_recalibrated_mondrian",
                q0_mondrian,
                q1_mondrian,
            ),
        )
    ):
        for replicate in range(N_REPLICATES):
            count0, count1 = counts[replicate]
            rows.append(
                {
                    "dataset": dataset,
                    "shift": shift,
                    "seed": seed,
                    "method": method,
                    "budget_fraction": TARGET_BUDGET,
                    "replicate": replicate,
                    "n_calibration": requested,
                    "n_calibration_class_0": count0,
                    "n_calibration_class_1": count1,
                    "qhat_0": q0_values[replicate],
                    "qhat_1": q1_values[replicate],
                    **evaluations[
                        method_index * N_REPLICATES + replicate
                    ],
                }
            )
    return rows, role_audit


def write_backbone_table(comparison: pd.DataFrame) -> None:
    display = {
        "source_split": "Source split",
        "source_mondrian": "Source Mondrian",
        "target_recalibrated_split": "Target split, 10\\%",
        "target_recalibrated_mondrian": "Target Mondrian, 10\\%",
    }
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{Outcome-blind predictive-backbone sensitivity under the "
        r"equal-dataset estimand. Both pipelines use the same source splits, "
        r"target-role hashes, target-label draws, and least-ambiguous "
        r"probability score.}",
        r"\label{tab:nonlinear-backbone}",
        r"\begin{tabular}{llrrrrr}",
        r"\toprule",
        r"Backbone & Method & Coverage & Set size & Class gap & AUROC & AUPRC \\",
        r"\midrule",
    ]
    for backbone in ("Elastic-net SGD", "LightGBM"):
        subset = comparison.loc[comparison["backbone"] == backbone]
        for method in display:
            row = subset.loc[subset["method"] == method].iloc[0]
            lines.append(
                f"{backbone} & {display[method]} & "
                f"{float(row['coverage']):.3f} & "
                f"{float(row['mean_set_size']):.3f} & "
                f"{float(row['class_coverage_gap']):.3f} & "
                f"{float(row['auroc']):.3f} & "
                f"{float(row['auprc']):.3f} \\\\"
            )
        if backbone == "Elastic-net SGD":
            lines.append(r"\addlinespace")
    lines.extend(
        [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    )
    atomic_text(RUN_DIR / "table_nonlinear_backbone.tex", "\n".join(lines))


def main() -> int:
    started = time.time()
    sys.path.insert(0, str(LAB_ROOT))
    generator = load_module("ara_row_generator", GENERATOR_PATH)
    outcome = load_module("ara_outcome_blind", OUTCOME_PATH)
    task01 = outcome.load_task01()
    from scripts.run_large_scale_conformal import (
        get_shift_split,
        make_preprocessor,
    )
    from scripts.run_public_shift_benchmark_v2 import (
        prepare_brfss_multiyear,
        prepare_nhanes_multicycle,
        prepare_uci_with_pseudo,
    )

    constructors = {
        "brfss": lambda: prepare_brfss_multiyear(max_rows_per_year=60_000),
        "nhanes": prepare_nhanes_multicycle,
        "uci": prepare_uci_with_pseudo,
    }
    metric_rows: list[dict[str, Any]] = []
    role_rows: list[dict[str, Any]] = []
    pair_records: list[dict[str, Any]] = []
    pair_index = 0
    for short_name, constructor in constructors.items():
        dataset = generator.attach_stable_ids(constructor())
        numeric_covariates, categorical_covariates = (
            generator.selected_covariates(dataset)
        )
        for shift_specification in dataset.shifts:
            if shift_specification.name == "pseudo_random":
                continue
            for seed in SEEDS:
                pair_index += 1
                stem = (
                    f"{dataset.name}__{shift_specification.name}"
                    f"__seed_{seed}__predictions.parquet"
                )
                prediction_path = PREDICTION_DIR / stem
                fit_seconds = 0.0
                if prediction_path.is_file():
                    prediction_frame = pd.read_parquet(prediction_path)
                    action = "resume"
                else:
                    split = get_shift_split(
                        dataset, shift_specification, seed
                    )
                    if split is None:
                        raise RuntimeError(
                            f"Invalid shift split: {dataset.name}, "
                            f"{shift_specification.name}, {seed}"
                        )
                    model = make_lgbm_model(
                        dataset, seed, make_preprocessor
                    )
                    fit_started = time.time()
                    model.fit(split["X_train"], split["y_train"])
                    fit_seconds = time.time() - fit_started
                    prediction_frame, _, _, _ = generator.role_frames(
                        dataset,
                        split,
                        model,
                        shift_specification.name,
                        seed,
                        numeric_covariates,
                        categorical_covariates,
                    )
                    prediction_frame["backbone"] = "lightgbm"
                    generator.write_parquet_atomic(
                        prediction_frame, prediction_path
                    )
                    action = "fit"
                    del split, model
                    gc.collect()

                pair_metrics, role_audit = evaluate_prediction_frame(
                    prediction_frame, outcome, task01
                )
                metric_rows.extend(pair_metrics)
                role_rows.append(role_audit)
                pair_records.append(
                    {
                        "dataset": dataset.name,
                        "shift": shift_specification.name,
                        "seed": seed,
                        "prediction_path": str(
                            prediction_path.relative_to(PROJECT_ROOT)
                        ),
                        "prediction_sha256": sha256_file(prediction_path),
                        "row_count": int(len(prediction_frame)),
                        "action": action,
                        "fit_seconds": fit_seconds,
                    }
                )
                print(
                    f"[{pair_index}/60] {action} {dataset.name}/"
                    f"{shift_specification.name}/seed={seed} "
                    f"fit={fit_seconds:.1f}s",
                    flush=True,
                )
                del prediction_frame
                gc.collect()
        del dataset
        gc.collect()

    metrics = pd.DataFrame(metric_rows)
    atomic_parquet(METRICS_PATH, metrics)
    atomic_csv(ROLE_AUDIT_PATH, role_rows)
    atomic_json(
        PAIR_MANIFEST_PATH,
        {
            "schema_version": "ara.public_shift.nonlinear_pairs.v1",
            "pair_count": len(pair_records),
            "pairs": pair_records,
        },
    )
    nonlinear = outcome.aggregate_equal_dataset(metrics)
    nonlinear["backbone"] = "LightGBM"
    elastic = pd.read_csv(ELASTIC_SUMMARY_PATH)
    elastic = elastic.loc[
        (
            elastic["method"].isin(("source_split", "source_mondrian"))
            & np.isclose(elastic["budget_fraction"], 0.0)
        )
        | (
            elastic["method"].isin(
                (
                    "target_recalibrated_split",
                    "target_recalibrated_mondrian",
                )
            )
            & np.isclose(elastic["budget_fraction"], TARGET_BUDGET)
        )
    ].copy()
    elastic["backbone"] = "Elastic-net SGD"
    nonlinear_selected = nonlinear.loc[
        (
            nonlinear["method"].isin(("source_split", "source_mondrian"))
            & np.isclose(nonlinear["budget_fraction"], 0.0)
        )
        | (
            nonlinear["method"].isin(
                (
                    "target_recalibrated_split",
                    "target_recalibrated_mondrian",
                )
            )
            & np.isclose(
                nonlinear["budget_fraction"], TARGET_BUDGET
            )
        )
    ].copy()
    comparison = pd.concat(
        (elastic, nonlinear_selected), ignore_index=True, sort=False
    )
    comparison_columns = [
        "backbone",
        "method",
        "budget_fraction",
        *outcome.METRICS,
    ]
    comparison = comparison[comparison_columns]
    atomic_csv(
        RUN_DIR / "backbone_equal_dataset_summary.csv",
        comparison.to_dict(orient="records"),
    )
    write_backbone_table(comparison)

    target_rows = comparison.loc[
        comparison["method"] == "target_recalibrated_mondrian"
    ].set_index("backbone")
    source_rows = comparison.loc[
        comparison["method"] == "source_split"
    ].set_index("backbone")
    results = {
        "schema_version": "ara.public_shift.nonlinear_backbone.v1",
        "status": "completed",
        "design": {
            "backbone": (
                "LightGBM with 120 trees, 31 leaves, learning rate .05, "
                "one-hot preprocessing shared with the SGD workflow"
            ),
            "comparison_backbone": "elastic-net SGD logistic",
            "source_training_and_partition": "identical benchmark protocol",
            "target_role_assignment": ROLE_NAMESPACE,
            "target_budget": TARGET_BUDGET,
            "calibration_draws_per_pair": N_REPLICATES,
            "score": "least-ambiguous binary probability nonconformity",
            "estimand": "equal weight over BRFSS, NHANES, and UCI",
        },
        "counts": {
            "pairs": len(pair_records),
            "metric_rows": len(metrics),
            "role_assignments": len(role_rows),
            "target_calibration_draws": len(role_rows) * N_REPLICATES,
            "zero_target_role_overlaps": sum(
                int(row["pool_test_overlap"]) == 0 for row in role_rows
            ),
        },
        "headline": {
            "source_split": {
                backbone: {
                    metric: float(source_rows.loc[backbone, metric])
                    for metric in (
                        "coverage",
                        "mean_set_size",
                        "class_coverage_gap",
                        "auroc",
                        "auprc",
                    )
                }
                for backbone in source_rows.index
            },
            "target_mondrian_10pct": {
                backbone: {
                    metric: float(target_rows.loc[backbone, metric])
                    for metric in (
                        "coverage",
                        "mean_set_size",
                        "class_coverage_gap",
                        "min_subgroup_coverage",
                        "full_set_rate",
                        "auroc",
                        "auprc",
                    )
                }
                for backbone in target_rows.index
            },
        },
        "validation": {
            "pair_count_is_60": len(pair_records) == 60,
            "all_role_assignments_outcome_blind": all(
                not bool(row["assignment_uses_outcome"])
                for row in role_rows
            ),
            "all_target_roles_disjoint": all(
                int(row["pool_test_overlap"]) == 0 for row in role_rows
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
            "generator_sha256": sha256_file(GENERATOR_PATH),
            "outcome_analysis_sha256": sha256_file(OUTCOME_PATH),
            "elastic_summary_sha256": sha256_file(
                ELASTIC_SUMMARY_PATH
            ),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "lightgbm": lightgbm.__version__,
            "runtime_seconds": time.time() - started,
            "command": (
                "python exp/nonlinear_backbone_20260725/run.py"
            ),
        },
        "outputs": [
            "artifacts/predictions/*.parquet",
            "nonlinear_replicate_metrics.parquet",
            "nonlinear_role_audit.csv",
            "pair_manifest.json",
            "backbone_equal_dataset_summary.csv",
            "table_nonlinear_backbone.tex",
        ],
    }
    atomic_json(RESULTS_PATH, results)
    print(json.dumps(results["headline"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
