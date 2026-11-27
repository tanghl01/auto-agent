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
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
PREDICTION_DIR = (
    PROJECT_ROOT
    / "exp"
    / "row_level_remediation_20260725"
    / "artifacts"
    / "predictions"
)
TASK01_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_01"
    / "run.py"
)
STRATIFIED_METRICS_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_01"
    / "artifacts"
    / "remediation"
    / "task_01"
    / "per_shift_replicate_metrics.csv"
)

ALPHA = 0.10
NOMINAL_COVERAGE = 0.90
BUDGETS = (0.005, 0.01, 0.02, 0.05, 0.10, 0.20)
N_REPLICATES = 100
SHRINKAGE_EFFECTIVE_SOURCE_N = 50
ROLE_NAMESPACE = "ara.outcome_blind_target_role.v1"
DRAW_NAMESPACE = "ara.outcome_blind_target_draw.v1"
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
TARGET_METHODS = (
    "target_recalibrated_split",
    "target_recalibrated_mondrian",
    "pooled_source_target_split",
    "pooled_source_target_mondrian",
    "shrinkage_source_target_split",
    "shrinkage_source_target_mondrian",
)
METHOD_LABELS = {
    "source_split": "Source split",
    "source_mondrian": "Source Mondrian",
    "target_recalibrated_split": "Target split",
    "target_recalibrated_mondrian": "Target Mondrian",
    "pooled_source_target_split": "Pooled split",
    "pooled_source_target_mondrian": "Pooled Mondrian",
    "shrinkage_source_target_split": "Shrinkage split",
    "shrinkage_source_target_mondrian": "Shrinkage Mondrian",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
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
        raise ValueError(f"Refusing to write empty CSV: {path}")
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


def load_task01() -> Any:
    specification = importlib.util.spec_from_file_location(
        "ara_public_shift_task01", TASK01_PATH
    )
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import Task 01 reference: {TASK01_PATH}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


def role_digest(dataset: str, shift: str, seed: int, row_id: str) -> bytes:
    payload = "\x1f".join(
        (ROLE_NAMESPACE, dataset, shift, str(seed), row_id)
    ).encode("utf-8")
    return hashlib.sha256(payload).digest()


def outcome_blind_roles(
    frame: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    source = frame.loc[frame["role"] == "source_calibration"].copy()
    original_pool = frame.loc[
        frame["role"] == "target_calibration_pool"
    ].copy()
    original_test = frame.loc[frame["role"] == "target_test"].copy()
    target = pd.concat((original_pool, original_test), ignore_index=True)
    if source.empty or original_pool.empty or original_test.empty:
        raise RuntimeError("Prediction file lacks a required role")
    if target["row_id"].duplicated().any():
        raise RuntimeError("Target union contains duplicate row IDs")
    dataset = str(target["dataset"].iloc[0])
    shift = str(target["shift"].iloc[0])
    seed = int(target["seed"].iloc[0])
    digests = [
        role_digest(dataset, shift, seed, str(row_id))
        for row_id in target["row_id"]
    ]
    order = sorted(
        range(len(target)),
        key=lambda index: (digests[index], str(target.iloc[index]["row_id"])),
    )
    pool_n = len(original_pool)
    pool_indices = np.asarray(order[:pool_n], dtype=np.int64)
    test_indices = np.asarray(order[pool_n:], dtype=np.int64)
    pool = target.iloc[pool_indices].reset_index(drop=True)
    test = target.iloc[test_indices].reset_index(drop=True)
    pool_ids = sorted(pool["row_id"].astype(str))
    test_ids = sorted(test["row_id"].astype(str))
    if set(pool_ids).intersection(test_ids):
        raise RuntimeError("Outcome-blind target roles overlap")
    audit = {
        "dataset": dataset,
        "shift": shift,
        "seed": seed,
        "assignment_namespace": ROLE_NAMESPACE,
        "assignment_uses_outcome": False,
        "target_union_n": int(len(target)),
        "target_pool_n": int(len(pool)),
        "target_test_n": int(len(test)),
        "original_pool_prevalence": float(original_pool["label"].mean()),
        "original_test_prevalence": float(original_test["label"].mean()),
        "blind_pool_prevalence": float(pool["label"].mean()),
        "blind_test_prevalence": float(test["label"].mean()),
        "blind_pool_test_prevalence_gap": abs(
            float(pool["label"].mean()) - float(test["label"].mean())
        ),
        "pool_row_ids_sha256": hashlib.sha256(
            "\x1f".join(pool_ids).encode("utf-8")
        ).hexdigest(),
        "test_row_ids_sha256": hashlib.sha256(
            "\x1f".join(test_ids).encode("utf-8")
        ).hexdigest(),
        "pool_test_overlap": 0,
    }
    return source.reset_index(drop=True), pool, test, audit


def arrays(frame: pd.DataFrame) -> dict[str, np.ndarray]:
    probability = frame["prob_1"].to_numpy(dtype=np.float64)
    return {
        "score0": probability,
        "score1": 1.0 - probability,
        "point_score": probability,
        "y": frame["label"].to_numpy(dtype=np.int8),
        "row_id": frame["row_id"].astype(str).to_numpy(),
    }


def subgroup_masks(
    test: pd.DataFrame,
) -> tuple[list[dict[str, Any]], dict[str, list[int]]]:
    specifications: list[dict[str, Any]] = []
    axes: dict[str, list[int]] = defaultdict(list)
    for column in sorted(
        name for name in test.columns if str(name).startswith("group_")
    ):
        values = test[column].astype("string").fillna("missing")
        for group_value, count in values.value_counts(dropna=False).items():
            if int(count) < 50:
                continue
            axes[column].append(len(specifications))
            specifications.append(
                {
                    "axis": column,
                    "value": str(group_value),
                    "n": int(count),
                    "mask": (values == group_value).to_numpy(dtype=bool),
                }
            )
    return specifications, dict(axes)


def deterministic_draw_seed(
    dataset: str,
    shift: str,
    seed: int,
    budget: float,
    replicate: int,
) -> int:
    payload = "\x1f".join(
        (
            DRAW_NAMESPACE,
            dataset,
            shift,
            str(seed),
            format(budget, ".12g"),
            str(replicate),
        )
    ).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


def interpolate_threshold(
    source_threshold: float,
    target_threshold: float,
    target_n: int,
) -> float:
    if not math.isfinite(target_threshold):
        return math.inf
    weight = target_n / (target_n + SHRINKAGE_EFFECTIVE_SOURCE_N)
    return (1.0 - weight) * source_threshold + weight * target_threshold


def aggregate_equal_dataset(frame: pd.DataFrame) -> pd.DataFrame:
    keys = ["dataset", "shift", "seed", "method", "budget_fraction"]
    within_seed = (
        frame.groupby(keys, observed=True, sort=False)[list(METRICS)]
        .mean()
        .reset_index()
    )
    within_shift = (
        within_seed.groupby(
            ["dataset", "shift", "method", "budget_fraction"],
            observed=True,
            sort=False,
        )[list(METRICS)]
        .mean()
        .reset_index()
    )
    within_dataset = (
        within_shift.groupby(
            ["dataset", "method", "budget_fraction"],
            observed=True,
            sort=False,
        )[list(METRICS)]
        .mean()
        .reset_index()
    )
    headline = (
        within_dataset.groupby(
            ["method", "budget_fraction"], observed=True, sort=False
        )[list(METRICS)]
        .mean()
        .reset_index()
    )
    return headline


def stratified_headline() -> pd.DataFrame:
    frame = pd.read_csv(STRATIFIED_METRICS_PATH)
    frame = frame.loc[
        frame["method"].isin(
            ("target_recalibrated_split", "target_recalibrated_mondrian")
        )
    ].copy()
    return aggregate_equal_dataset(frame)


def method_information_budget() -> list[dict[str, Any]]:
    return [
        {
            "method": "source_split / source_mondrian",
            "source_calibration_labels": "all fixed source-calibration labels",
            "target_labels": "0",
            "unlabeled_target_rows": "0",
            "finite_sample_claim": (
                "No transported target guarantee under source--target shift"
            ),
        },
        {
            "method": "target split / target Mondrian",
            "source_calibration_labels": "0 for threshold estimation",
            "target_labels": "n_f",
            "unlabeled_target_rows": "0",
            "finite_sample_claim": (
                "Target split validity under outcome-blind exchangeable role "
                "assignment; Mondrian validity is label-conditional"
            ),
        },
        {
            "method": "pooled source--target",
            "source_calibration_labels": "all fixed source-calibration labels",
            "target_labels": "n_f",
            "unlabeled_target_rows": "0",
            "finite_sample_claim": "Empirical comparator; no shift-robust guarantee",
        },
        {
            "method": "shrinkage source--target",
            "source_calibration_labels": "fixed source thresholds",
            "target_labels": "n_f",
            "unlabeled_target_rows": "0",
            "finite_sample_claim": "Empirical comparator; no exact guarantee",
        },
        {
            "method": "target-unlabeled covariate weighting (main benchmark)",
            "source_calibration_labels": "all fixed source-calibration labels",
            "target_labels": "0",
            "unlabeled_target_rows": "full target pool",
            "finite_sample_claim": (
                "Empirical estimated-weight comparator; overlap-gated"
            ),
        },
    ]


def latex_escape(text: str) -> str:
    return text.replace("_", r"\_")


def write_tables(
    headline: pd.DataFrame,
    protocol_comparison: pd.DataFrame,
) -> None:
    selected = headline.loc[
        headline["budget_fraction"].isin((0.005, 0.10))
        & headline["method"].isin(TARGET_METHODS)
    ].copy()
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{Outcome-blind target-role sensitivity and hybrid calibration "
        r"baselines under the equal-dataset estimand. Target calibration and "
        r"test roles are assigned by a label-independent hash before any "
        r"calibration draw.}",
        r"\label{tab:outcome-blind-hybrid}",
        r"\begin{tabular}{llrrrrr}",
        r"\toprule",
        r"Budget & Method & Coverage & Set size & Class gap & Min subgroup & Full set \\",
        r"\midrule",
    ]
    for budget in (0.005, 0.10):
        subset = selected.loc[selected["budget_fraction"] == budget]
        for method in TARGET_METHODS:
            row = subset.loc[subset["method"] == method].iloc[0]
            lines.append(
                f"{100 * budget:.1f}\\% & {METHOD_LABELS[method]} & "
                f"{row['coverage']:.3f} & {row['mean_set_size']:.3f} & "
                f"{row['class_coverage_gap']:.3f} & "
                f"{row['min_subgroup_coverage']:.3f} & "
                f"{row['full_set_rate']:.3f} \\\\"
            )
        if budget == 0.005:
            lines.append(r"\addlinespace")
    lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""])
    atomic_text(RUN_DIR / "table_outcome_blind_hybrid.tex", "\n".join(lines))

    comparison_lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{Sensitivity of target recalibration to target-role assignment. "
        r"Values are outcome-blind minus the original label-stratified protocol.}",
        r"\label{tab:role-assignment-sensitivity}",
        r"\begin{tabular}{lrrr}",
        r"\toprule",
        r"Method & Budget & \(\Delta\) coverage & \(\Delta\) set size \\",
        r"\midrule",
    ]
    for _, row in protocol_comparison.iterrows():
        if float(row["budget_fraction"]) not in (0.005, 0.10, 0.20):
            continue
        comparison_lines.append(
            f"{METHOD_LABELS[str(row['method'])]} & "
            f"{100 * float(row['budget_fraction']):.1f}\\% & "
            f"{float(row['delta_coverage']):+.4f} & "
            f"{float(row['delta_mean_set_size']):+.4f} \\\\"
        )
    comparison_lines.extend(
        [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    )
    atomic_text(
        RUN_DIR / "table_role_assignment_sensitivity.tex",
        "\n".join(comparison_lines),
    )

    budget_lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{Information available to each calibration strategy. "
        r"\(n_f\) is the labeled target budget.}",
        r"\label{tab:information-budgets}",
        r"\begin{tabular}{p{0.19\linewidth}p{0.23\linewidth}p{0.10\linewidth}p{0.14\linewidth}p{0.25\linewidth}}",
        r"\toprule",
        r"Method & Source labels & Target labels & Unlabeled target & Status \\",
        r"\midrule",
    ]
    for row in method_information_budget():
        budget_lines.append(
            "{} & {} & {} & {} & {} \\\\".format(
                latex_escape(str(row["method"])),
                latex_escape(str(row["source_calibration_labels"])),
                latex_escape(str(row["target_labels"])),
                latex_escape(str(row["unlabeled_target_rows"])),
                latex_escape(str(row["finite_sample_claim"])),
            )
        )
    budget_lines.extend(
        [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    )
    atomic_text(RUN_DIR / "table_information_budgets.tex", "\n".join(budget_lines))


def main() -> None:
    started = time.time()
    task01 = load_task01()
    prediction_paths = sorted(PREDICTION_DIR.glob("*__predictions.parquet"))
    if len(prediction_paths) != 60:
        raise RuntimeError(
            f"Expected 60 prediction files, observed {len(prediction_paths)}"
        )

    metric_rows: list[dict[str, Any]] = []
    role_audit: list[dict[str, Any]] = []
    draw_audit: list[dict[str, Any]] = []
    input_hashes: list[dict[str, str]] = []

    for pair_index, path in enumerate(prediction_paths, start=1):
        frame = pd.read_parquet(path)
        required = {"dataset", "shift", "seed", "row_id", "role", "label", "prob_1"}
        missing = required - set(frame.columns)
        if missing:
            raise RuntimeError(f"{path.name} lacks columns {sorted(missing)}")
        source_frame, pool_frame, test_frame, audit = outcome_blind_roles(frame)
        role_audit.append(audit)
        input_hashes.append(
            {
                "path": str(path.relative_to(PROJECT_ROOT)),
                "sha256": sha256_file(path),
            }
        )
        dataset = str(audit["dataset"])
        shift = str(audit["shift"])
        model_seed = int(audit["seed"])
        source = arrays(source_frame)
        pool = arrays(pool_frame)
        test = arrays(test_frame)
        subgroup_specs, subgroup_axes = subgroup_masks(test_frame)
        fixed_utility = (
            task01.auroc_score(test["y"], test["point_score"]),
            task01.average_precision_score(test["y"], test["point_score"]),
        )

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
            (
                "source_mondrian",
                source_q0,
                source_q1,
                source_evaluations[1],
            ),
        ):
            metric_rows.append(
                {
                    "dataset": dataset,
                    "shift": shift,
                    "seed": model_seed,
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
        for budget in BUDGETS:
            requested = max(1, int(math.floor(budget * target_domain_n + 0.5)))
            if requested > len(pool["y"]):
                raise RuntimeError(
                    f"Blind pool too small for budget {budget}: {path.name}"
                )
            thresholds: dict[str, tuple[list[float], list[float]]] = {
                method: ([], []) for method in TARGET_METHODS
            }
            calibration_counts: list[tuple[int, int]] = []
            draw_seeds: list[int] = []
            for replicate in range(N_REPLICATES):
                draw_seed = deterministic_draw_seed(
                    dataset, shift, model_seed, budget, replicate
                )
                draw_seeds.append(draw_seed)
                rng = np.random.default_rng(draw_seed)
                selected = rng.choice(
                    len(pool["y"]), size=requested, replace=False
                )
                selected_y = pool["y"][selected]
                counts = np.bincount(selected_y, minlength=2)
                calibration_counts.append((int(counts[0]), int(counts[1])))
                target_q, target_q0, target_q1 = task01.calibration_thresholds(
                    pool["score0"][selected],
                    pool["score1"][selected],
                    selected_y,
                )
                pooled_q, pooled_q0, pooled_q1 = task01.calibration_thresholds(
                    np.concatenate((source["score0"], pool["score0"][selected])),
                    np.concatenate((source["score1"], pool["score1"][selected])),
                    np.concatenate((source["y"], selected_y)),
                )
                shrink_q = interpolate_threshold(
                    source_q, target_q, requested
                )
                shrink_q0 = interpolate_threshold(
                    source_q0, target_q0, int(counts[0])
                )
                shrink_q1 = interpolate_threshold(
                    source_q1, target_q1, int(counts[1])
                )
                values = {
                    "target_recalibrated_split": (target_q, target_q),
                    "target_recalibrated_mondrian": (target_q0, target_q1),
                    "pooled_source_target_split": (pooled_q, pooled_q),
                    "pooled_source_target_mondrian": (pooled_q0, pooled_q1),
                    "shrinkage_source_target_split": (shrink_q, shrink_q),
                    "shrinkage_source_target_mondrian": (
                        shrink_q0,
                        shrink_q1,
                    ),
                }
                for method, (q0, q1) in values.items():
                    thresholds[method][0].append(q0)
                    thresholds[method][1].append(q1)

            flattened_q0 = np.concatenate(
                [
                    np.asarray(thresholds[method][0], dtype=np.float64)
                    for method in TARGET_METHODS
                ]
            )
            flattened_q1 = np.concatenate(
                [
                    np.asarray(thresholds[method][1], dtype=np.float64)
                    for method in TARGET_METHODS
                ]
            )
            evaluations = task01.evaluate_threshold_batch(
                test["score0"],
                test["score1"],
                test["y"],
                test["point_score"],
                flattened_q0,
                flattened_q1,
                subgroup_specs,
                subgroup_axes,
                fixed_utility,
            )
            for method_index, method in enumerate(TARGET_METHODS):
                for replicate in range(N_REPLICATES):
                    q0 = thresholds[method][0][replicate]
                    q1 = thresholds[method][1][replicate]
                    count0, count1 = calibration_counts[replicate]
                    evaluation = evaluations[
                        method_index * N_REPLICATES + replicate
                    ]
                    metric_rows.append(
                        {
                            "dataset": dataset,
                            "shift": shift,
                            "seed": model_seed,
                            "method": method,
                            "budget_fraction": budget,
                            "replicate": replicate,
                            "n_calibration": requested,
                            "n_calibration_class_0": count0,
                            "n_calibration_class_1": count1,
                            "qhat_0": q0,
                            "qhat_1": q1,
                            **evaluation,
                        }
                    )
            selected_id_hashes = []
            for replicate, draw_seed in enumerate(draw_seeds):
                rng = np.random.default_rng(draw_seed)
                selected = rng.choice(
                    len(pool["y"]), size=requested, replace=False
                )
                selected_ids = sorted(pool["row_id"][selected].astype(str))
                selected_id_hashes.append(
                    hashlib.sha256(
                        "\x1f".join(selected_ids).encode("utf-8")
                    ).hexdigest()
                )
            draw_audit.append(
                {
                    "dataset": dataset,
                    "shift": shift,
                    "seed": model_seed,
                    "budget_fraction": budget,
                    "target_domain_n": int(target_domain_n),
                    "blind_pool_n": int(len(pool["y"])),
                    "blind_test_n": int(len(test["y"])),
                    "requested_calibration_n": int(requested),
                    "replicate_count": N_REPLICATES,
                    "minimum_class_0_n": min(value[0] for value in calibration_counts),
                    "minimum_class_1_n": min(value[1] for value in calibration_counts),
                    "class_absent_draws": sum(
                        value[0] == 0 or value[1] == 0
                        for value in calibration_counts
                    ),
                    "draw_seed_sha256": hashlib.sha256(
                        np.asarray(draw_seeds, dtype=np.uint64).tobytes()
                    ).hexdigest(),
                    "selected_row_id_hashes_sha256": hashlib.sha256(
                        "\x1f".join(selected_id_hashes).encode("utf-8")
                    ).hexdigest(),
                }
            )
        print(
            f"[pair] {pair_index}/60 {dataset} {shift} seed={model_seed}",
            flush=True,
        )

    metrics_frame = pd.DataFrame(metric_rows)
    atomic_parquet(RUN_DIR / "outcome_blind_replicate_metrics.parquet", metrics_frame)
    atomic_csv(RUN_DIR / "outcome_blind_role_audit.csv", role_audit)
    atomic_csv(RUN_DIR / "outcome_blind_draw_audit.csv", draw_audit)

    headline = aggregate_equal_dataset(metrics_frame)
    headline_rows = headline.to_dict(orient="records")
    atomic_csv(RUN_DIR / "outcome_blind_equal_dataset_summary.csv", headline_rows)

    stratified = stratified_headline()
    blind_target = headline.loc[
        headline["method"].isin(
            ("target_recalibrated_split", "target_recalibrated_mondrian")
        )
    ]
    comparison = blind_target.merge(
        stratified,
        on=["method", "budget_fraction"],
        suffixes=("_blind", "_stratified"),
        validate="one_to_one",
    )
    for metric in METRICS:
        comparison[f"delta_{metric}"] = (
            comparison[f"{metric}_blind"] - comparison[f"{metric}_stratified"]
        )
    comparison_rows = comparison.to_dict(orient="records")
    atomic_csv(RUN_DIR / "target_role_protocol_comparison.csv", comparison_rows)
    information_rows = method_information_budget()
    atomic_csv(RUN_DIR / "method_information_budget.csv", information_rows)
    write_tables(headline, comparison)

    target_10 = headline.loc[
        (headline["method"] == "target_recalibrated_mondrian")
        & (np.isclose(headline["budget_fraction"], 0.10))
    ].iloc[0]
    smallest_target = headline.loc[
        (headline["method"] == "target_recalibrated_mondrian")
        & (np.isclose(headline["budget_fraction"], 0.005))
    ].iloc[0]
    best_smallest = headline.loc[
        np.isclose(headline["budget_fraction"], 0.005)
    ].sort_values(
        ["coverage_shortfall", "mean_set_size"], ascending=[True, True]
    ).iloc[0]
    results = {
        "schema_version": "ara.public_shift.outcome_blind_hybrid.v1",
        "status": "completed",
        "created_at_utc": utc_now(),
        "design": {
            "target_role_assignment": (
                "Within each existing target union, assign the original pool "
                "count to the smallest SHA-256 hashes of namespace, dataset, "
                "shift, model seed, and stable row ID; assign the remainder "
                "to test. Labels are not read by the assignment."
            ),
            "source_model_and_source_partition": (
                "Held fixed from the row-level remediation; only target pool/test "
                "roles are reassigned."
            ),
            "budgets": list(BUDGETS),
            "replicates_per_pair_budget": N_REPLICATES,
            "shrinkage_rule": (
                "Convex interpolation of source and target thresholds with "
                "target weight n_target/(n_target+50), applied marginally or "
                "within class; empirical comparator without exact validity claim."
            ),
        },
        "counts": {
            "prediction_files": len(prediction_paths),
            "shift_seed_pairs": len(role_audit),
            "target_draw_families": len(draw_audit),
            "target_calibration_draws": len(draw_audit) * N_REPLICATES,
            "replicate_metric_rows": len(metrics_frame),
            "zero_role_overlap_pairs": sum(
                int(row["pool_test_overlap"]) == 0 for row in role_audit
            ),
            "maximum_blind_pool_test_prevalence_gap": max(
                float(row["blind_pool_test_prevalence_gap"])
                for row in role_audit
            ),
        },
        "headline": {
            "target_mondrian_10pct": {
                metric: float(target_10[metric])
                for metric in (
                    "coverage",
                    "mean_set_size",
                    "class_coverage_gap",
                    "min_subgroup_coverage",
                    "full_set_rate",
                )
            },
            "target_mondrian_0_5pct": {
                metric: float(smallest_target[metric])
                for metric in (
                    "coverage",
                    "mean_set_size",
                    "class_coverage_gap",
                    "min_subgroup_coverage",
                    "full_set_rate",
                )
            },
            "smallest_budget_lexicographic_best": {
                "method": str(best_smallest["method"]),
                "coverage": float(best_smallest["coverage"]),
                "coverage_shortfall": float(
                    best_smallest["coverage_shortfall"]
                ),
                "mean_set_size": float(best_smallest["mean_set_size"]),
            },
        },
        "validation": {
            "role_assignment_declared_outcome_blind": all(
                not bool(row["assignment_uses_outcome"]) for row in role_audit
            ),
            "target_pool_test_disjoint": all(
                int(row["pool_test_overlap"]) == 0 for row in role_audit
            ),
            "all_expected_draws_present": len(draw_audit)
            == 60 * len(BUDGETS),
            "all_metrics_finite_except_permitted_subgroup_missing": bool(
                np.isfinite(
                    metrics_frame[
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
            "task01_reference_path": str(TASK01_PATH.relative_to(PROJECT_ROOT)),
            "task01_reference_sha256": sha256_file(TASK01_PATH),
            "stratified_metrics_path": str(
                STRATIFIED_METRICS_PATH.relative_to(PROJECT_ROOT)
            ),
            "stratified_metrics_sha256": sha256_file(STRATIFIED_METRICS_PATH),
            "input_prediction_files": input_hashes,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "runtime_seconds": time.time() - started,
            "command": (
                "python exp/outcome_blind_hybrid_20260725/run.py"
            ),
        },
        "outputs": [
            "outcome_blind_replicate_metrics.parquet",
            "outcome_blind_role_audit.csv",
            "outcome_blind_draw_audit.csv",
            "outcome_blind_equal_dataset_summary.csv",
            "target_role_protocol_comparison.csv",
            "method_information_budget.csv",
            "table_outcome_blind_hybrid.tex",
            "table_role_assignment_sensitivity.tex",
            "table_information_budgets.tex",
        ],
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(
        f"[done] metric_rows={len(metrics_frame)} "
        f"runtime={time.time() - started:.1f}s",
        flush=True,
    )


if __name__ == "__main__":
    main()
