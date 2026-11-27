from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import os
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
GENERATION_PROVENANCE_PATH = RUN_DIR / "generation_provenance.json"
TASK01_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_01"
    / "run.py"
)
OUTCOME_PATH = (
    PROJECT_ROOT / "exp" / "outcome_blind_hybrid_20260725" / "run.py"
)

ALPHAS = (0.05, 0.10, 0.20)
TARGET_BUDGET = 0.10
N_REPLICATES = 20
SOURCE_CAPS = (0, 25, 50, 100, 250, 500, 1000)
DRAW_NAMESPACE = "ara.multi_alpha_target_draw.v1"
SOURCE_ORDER_NAMESPACE = "ara.nested_source_borrowing_order.v1"
NO_SHIFT_NAMESPACE = "ara.source_domain_no_shift_control.v1"
METHODS = (
    "target_recalibrated_split",
    "target_recalibrated_mondrian",
    "nested_capped_source_mondrian",
)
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


def deterministic_seed(namespace: str, *parts: Any) -> int:
    payload = "\x1f".join((namespace, *(str(part) for part in parts))).encode(
        "utf-8"
    )
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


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
        with os.fdopen(
            descriptor, "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(
                handle, fieldnames=list(materialized[0])
            )
            writer.writeheader()
            writer.writerows(materialized)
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


def arrays(frame: pd.DataFrame) -> dict[str, np.ndarray]:
    probability = frame["prob_1"].to_numpy(dtype=np.float64)
    return {
        "score0": probability,
        "score1": 1.0 - probability,
        "point_score": probability,
        "y": frame["label"].to_numpy(dtype=np.int8),
        "row_id": frame["row_id"].astype(str).to_numpy(),
    }


def simple_coverage_size(
    score0: np.ndarray,
    score1: np.ndarray,
    labels: np.ndarray,
    q0: float,
    q1: float,
) -> tuple[float, float]:
    include0 = score0 <= q0
    include1 = score1 <= q1
    covered = np.where(labels == 0, include0, include1)
    set_size = include0.astype(np.int8) + include1.astype(np.int8)
    return float(covered.mean()), float(set_size.mean())


def nested_capped_source_threshold(
    task01: Any,
    source: dict[str, np.ndarray],
    selected: dict[str, np.ndarray],
    source_order: np.ndarray,
    *,
    dataset: str,
    shift: str,
    seed: int,
    alpha: float,
    replicate: int,
) -> tuple[float, float, int, list[dict[str, Any]]]:
    selected_n = len(selected["y"])
    internal_seed = deterministic_seed(
        DRAW_NAMESPACE,
        dataset,
        shift,
        seed,
        alpha,
        replicate,
        "nested",
    )
    internal_order = np.random.default_rng(internal_seed).permutation(
        selected_n
    )
    validation_n = max(1, selected_n // 2)
    validation_indices = internal_order[:validation_n]
    calibration_indices = internal_order[validation_n:]
    if len(calibration_indices) == 0:
        calibration_indices = validation_indices[:1]
    candidates: list[dict[str, Any]] = []
    available_caps = sorted(
        {min(int(requested_cap), len(source_order)) for requested_cap in SOURCE_CAPS}
    )
    for cap in available_caps:
        source_indices = source_order[:cap]
        calibration_score0 = np.concatenate(
            (
                selected["score0"][calibration_indices],
                source["score0"][source_indices],
            )
        )
        calibration_score1 = np.concatenate(
            (
                selected["score1"][calibration_indices],
                source["score1"][source_indices],
            )
        )
        calibration_y = np.concatenate(
            (
                selected["y"][calibration_indices],
                source["y"][source_indices],
            )
        )
        _, q0, q1 = task01.calibration_thresholds(
            calibration_score0,
            calibration_score1,
            calibration_y,
        )
        coverage, mean_size = simple_coverage_size(
            selected["score0"][validation_indices],
            selected["score1"][validation_indices],
            selected["y"][validation_indices],
            q0,
            q1,
        )
        candidates.append(
            {
                "source_cap": cap,
                "internal_coverage": coverage,
                "internal_mean_set_size": mean_size,
                "feasible": coverage >= 1.0 - alpha,
            }
        )
    feasible = [row for row in candidates if row["feasible"]]
    if feasible:
        chosen = min(
            feasible,
            key=lambda row: (
                row["internal_mean_set_size"],
                row["source_cap"],
            ),
        )
    else:
        chosen = next(row for row in candidates if row["source_cap"] == 0)
    cap = int(chosen["source_cap"])
    source_indices = source_order[:cap]
    full_score0 = np.concatenate(
        (selected["score0"], source["score0"][source_indices])
    )
    full_score1 = np.concatenate(
        (selected["score1"], source["score1"][source_indices])
    )
    full_y = np.concatenate((selected["y"], source["y"][source_indices]))
    _, q0, q1 = task01.calibration_thresholds(
        full_score0,
        full_score1,
        full_y,
    )
    return float(q0), float(q1), cap, candidates


def aggregate_equal_dataset(
    frame: pd.DataFrame,
    extra_keys: list[str],
) -> pd.DataFrame:
    first = ["dataset", "shift", "seed", *extra_keys]
    within_seed = (
        frame.groupby(first, observed=True, sort=False)[list(METRICS)]
        .mean()
        .reset_index()
    )
    within_shift = (
        within_seed.groupby(
            ["dataset", "shift", *extra_keys],
            observed=True,
            sort=False,
        )[list(METRICS)]
        .mean()
        .reset_index()
    )
    within_dataset = (
        within_shift.groupby(
            ["dataset", *extra_keys],
            observed=True,
            sort=False,
        )[list(METRICS)]
        .mean()
        .reset_index()
    )
    return (
        within_dataset.groupby(
            extra_keys,
            observed=True,
            sort=False,
        )[list(METRICS)]
        .mean()
        .reset_index()
    )


def latex_table(
    no_shift_summary: pd.DataFrame,
    target_summary: pd.DataFrame,
) -> str:
    method_labels = {
        "source_split": "Source split",
        "source_mondrian": "Source Mondrian",
        "target_recalibrated_split": "Target split",
        "target_recalibrated_mondrian": "Target Mondrian",
        "nested_capped_source_mondrian": "Nested capped-source Mondrian",
    }
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{Outcome-blind in-domain controls and multi-level target "
        r"calibration at the 10\% labeled-target budget. The no-shift row "
        r"uses a source-domain pseudo-test split with exactly the target "
        r"calibration count. The nested borrowing rule selects a source cap "
        r"using an internal target split before evaluating the untouched "
        r"target test set.}",
        r"\label{tab:in-domain-multi-alpha}",
        r"\begin{tabular}{llrrrr}",
        r"\toprule",
        r"Domain & Method & Nominal & Coverage & Set size & Full set \\",
        r"\midrule",
    ]
    for row in no_shift_summary.itertuples(index=False):
        lines.append(
            "No shift & "
            f"{method_labels[str(row.method)]} & "
            f"{1.0 - float(row.alpha):.2f} & "
            f"{float(row.coverage):.3f} & "
            f"{float(row.mean_set_size):.3f} & "
            f"{float(row.full_set_rate):.3f} \\\\"
        )
    lines.append(r"\midrule")
    selected = target_summary.loc[
        target_summary["method"].isin(method_labels)
    ]
    for row in selected.itertuples(index=False):
        lines.append(
            "Shifted target & "
            f"{method_labels[str(row.method)]} & "
            f"{1.0 - float(row.alpha):.2f} & "
            f"{float(row.coverage):.3f} & "
            f"{float(row.mean_set_size):.3f} & "
            f"{float(row.full_set_rate):.3f} \\\\"
        )
    lines.extend(
        [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    )
    return "\n".join(lines)


def main() -> int:
    started = time.time()
    task01 = load_module("ara_public_shift_task01_controls", TASK01_PATH)
    outcome = load_module("ara_public_shift_outcome_controls", OUTCOME_PATH)
    provenance = json.loads(GENERATION_PROVENANCE_PATH.read_text())
    pairs = list(provenance["pairs"])
    if len(pairs) != 60:
        raise RuntimeError(f"Expected 60 pairs, observed {len(pairs)}")

    target_rows: list[dict[str, Any]] = []
    no_shift_rows: list[dict[str, Any]] = []
    selection_rows: list[dict[str, Any]] = []
    input_hashes: list[dict[str, str]] = []
    for pair_number, pair in enumerate(pairs, start=1):
        prediction_path = PROJECT_ROOT / str(pair["prediction_path"])
        frame = pd.read_parquet(prediction_path)
        source_frame = frame.loc[
            frame["role"] == "source_calibration"
        ].reset_index(drop=True)
        pool_frame = frame.loc[
            frame["role"] == "target_calibration_pool"
        ].reset_index(drop=True)
        test_frame = frame.loc[
            frame["role"] == "target_test"
        ].reset_index(drop=True)
        if source_frame.empty or pool_frame.empty or test_frame.empty:
            raise RuntimeError(f"Missing role in {prediction_path}")
        dataset = str(frame["dataset"].iloc[0])
        shift = str(frame["shift"].iloc[0])
        seed = int(frame["seed"].iloc[0])
        source = arrays(source_frame)
        pool = arrays(pool_frame)
        test = arrays(test_frame)
        subgroup_specs, subgroup_axes = outcome.subgroup_masks(test_frame)
        fixed_utility = (
            task01.auroc_score(test["y"], test["point_score"]),
            task01.average_precision_score(test["y"], test["point_score"]),
        )
        target_domain_n = len(pool["y"]) + len(test["y"])
        requested = max(
            1, int(math.floor(TARGET_BUDGET * target_domain_n + 0.5))
        )
        if requested > len(pool["y"]) or requested >= len(source["y"]):
            raise RuntimeError(
                f"Calibration budget cannot be matched for {prediction_path}"
            )
        source_order = np.random.default_rng(
            deterministic_seed(
                SOURCE_ORDER_NAMESPACE,
                dataset,
                shift,
                seed,
            )
        ).permutation(len(source["y"]))
        no_shift_order = np.random.default_rng(
            deterministic_seed(
                NO_SHIFT_NAMESPACE,
                dataset,
                shift,
                seed,
            )
        ).permutation(len(source["y"]))
        no_shift_calibration_indices = no_shift_order[:requested]
        no_shift_test_indices = no_shift_order[requested:]
        no_shift_test_frame = source_frame.iloc[
            no_shift_test_indices
        ].reset_index(drop=True)
        no_shift_test = arrays(no_shift_test_frame)
        no_shift_subgroups, no_shift_axes = outcome.subgroup_masks(
            no_shift_test_frame
        )
        no_shift_utility = (
            task01.auroc_score(
                no_shift_test["y"], no_shift_test["point_score"]
            ),
            task01.average_precision_score(
                no_shift_test["y"], no_shift_test["point_score"]
            ),
        )

        selected_by_replicate: list[np.ndarray] = []
        for replicate in range(N_REPLICATES):
            draw_seed = deterministic_seed(
                DRAW_NAMESPACE,
                dataset,
                shift,
                seed,
                TARGET_BUDGET,
                replicate,
            )
            selected_by_replicate.append(
                np.random.default_rng(draw_seed).choice(
                    len(pool["y"]),
                    size=requested,
                    replace=False,
                )
            )

        for alpha in ALPHAS:
            task01.ALPHA = float(alpha)
            task01.NOMINAL_COVERAGE = 1.0 - float(alpha)
            outcome.NOMINAL_COVERAGE = 1.0 - float(alpha)

            no_shift_q, no_shift_q0, no_shift_q1 = (
                task01.calibration_thresholds(
                    source["score0"][no_shift_calibration_indices],
                    source["score1"][no_shift_calibration_indices],
                    source["y"][no_shift_calibration_indices],
                )
            )
            no_shift_evaluations = task01.evaluate_threshold_batch(
                no_shift_test["score0"],
                no_shift_test["score1"],
                no_shift_test["y"],
                no_shift_test["point_score"],
                np.asarray([no_shift_q, no_shift_q0]),
                np.asarray([no_shift_q, no_shift_q1]),
                no_shift_subgroups,
                no_shift_axes,
                no_shift_utility,
            )
            for method, q0, q1, evaluation in (
                (
                    "source_split",
                    no_shift_q,
                    no_shift_q,
                    no_shift_evaluations[0],
                ),
                (
                    "source_mondrian",
                    no_shift_q0,
                    no_shift_q1,
                    no_shift_evaluations[1],
                ),
            ):
                no_shift_rows.append(
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "seed": seed,
                        "alpha": alpha,
                        "nominal_coverage": 1.0 - alpha,
                        "method": method,
                        "n_calibration": requested,
                        "n_test": len(no_shift_test["y"]),
                        "qhat_0": q0,
                        "qhat_1": q1,
                        **evaluation,
                    }
                )

            thresholds = {
                method: ([], []) for method in METHODS
            }
            class_counts: list[tuple[int, int]] = []
            selected_caps: list[int] = []
            for replicate, selected_indices in enumerate(
                selected_by_replicate
            ):
                selected = {
                    key: value[selected_indices]
                    for key, value in pool.items()
                }
                counts = np.bincount(selected["y"], minlength=2)
                class_counts.append((int(counts[0]), int(counts[1])))
                target_q, target_q0, target_q1 = (
                    task01.calibration_thresholds(
                        selected["score0"],
                        selected["score1"],
                        selected["y"],
                    )
                )
                borrow_q0, borrow_q1, cap, candidates = (
                    nested_capped_source_threshold(
                        task01,
                        source,
                        selected,
                        source_order,
                        dataset=dataset,
                        shift=shift,
                        seed=seed,
                        alpha=alpha,
                        replicate=replicate,
                    )
                )
                selected_caps.append(cap)
                for candidate in candidates:
                    selection_rows.append(
                        {
                            "dataset": dataset,
                            "shift": shift,
                            "seed": seed,
                            "alpha": alpha,
                            "replicate": replicate,
                            "n_target_labels": requested,
                            "candidate_source_cap": candidate["source_cap"],
                            "internal_coverage": candidate[
                                "internal_coverage"
                            ],
                            "internal_mean_set_size": candidate[
                                "internal_mean_set_size"
                            ],
                            "internal_feasible": candidate["feasible"],
                            "selected": (
                                candidate["source_cap"] == cap
                            ),
                        }
                    )
                values = {
                    "target_recalibrated_split": (target_q, target_q),
                    "target_recalibrated_mondrian": (
                        target_q0,
                        target_q1,
                    ),
                    "nested_capped_source_mondrian": (
                        borrow_q0,
                        borrow_q1,
                    ),
                }
                for method, (q0, q1) in values.items():
                    thresholds[method][0].append(q0)
                    thresholds[method][1].append(q1)

            flattened_q0 = np.concatenate(
                [
                    np.asarray(thresholds[method][0], dtype=np.float64)
                    for method in METHODS
                ]
            )
            flattened_q1 = np.concatenate(
                [
                    np.asarray(thresholds[method][1], dtype=np.float64)
                    for method in METHODS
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
            for method_position, method in enumerate(METHODS):
                for replicate in range(N_REPLICATES):
                    count0, count1 = class_counts[replicate]
                    target_rows.append(
                        {
                            "dataset": dataset,
                            "shift": shift,
                            "seed": seed,
                            "alpha": alpha,
                            "nominal_coverage": 1.0 - alpha,
                            "method": method,
                            "budget_fraction": TARGET_BUDGET,
                            "replicate": replicate,
                            "n_calibration": requested,
                            "n_calibration_class_0": count0,
                            "n_calibration_class_1": count1,
                            "selected_source_cap": (
                                selected_caps[replicate]
                                if method
                                == "nested_capped_source_mondrian"
                                else 0
                            ),
                            "qhat_0": thresholds[method][0][replicate],
                            "qhat_1": thresholds[method][1][replicate],
                            **evaluations[
                                method_position * N_REPLICATES + replicate
                            ],
                        }
                    )
        input_hashes.append(
            {
                "path": str(prediction_path.relative_to(PROJECT_ROOT)),
                "sha256": sha256_file(prediction_path),
            }
        )
        print(
            f"[{pair_number:02d}/60] {dataset} / {shift} / seed={seed}",
            flush=True,
        )

    target_frame = pd.DataFrame(target_rows)
    no_shift_frame = pd.DataFrame(no_shift_rows)
    target_summary = aggregate_equal_dataset(
        target_frame,
        ["method", "alpha"],
    )
    no_shift_summary = aggregate_equal_dataset(
        no_shift_frame,
        ["method", "alpha"],
    )
    atomic_parquet(RUN_DIR / "multi_alpha_target_metrics.parquet", target_frame)
    atomic_csv(
        RUN_DIR / "multi_alpha_equal_dataset_summary.csv",
        target_summary.to_dict("records"),
    )
    atomic_csv(RUN_DIR / "no_shift_control.csv", no_shift_rows)
    atomic_csv(
        RUN_DIR / "no_shift_equal_dataset_summary.csv",
        no_shift_summary.to_dict("records"),
    )
    atomic_csv(RUN_DIR / "nested_selection_audit.csv", selection_rows)
    table_text = latex_table(
        no_shift_summary,
        target_summary,
    )
    (RUN_DIR / "table_in_domain_multi_alpha.tex").write_text(
        table_text,
        encoding="utf-8",
    )

    selected = pd.DataFrame(selection_rows)
    selected = selected.loc[selected["selected"]].copy()
    cap_distribution = {
        str(int(cap)): int(count)
        for cap, count in Counter(
            selected["candidate_source_cap"].astype(int)
        ).items()
    }
    no_shift_deviation = (
        no_shift_summary["coverage"]
        - (1.0 - no_shift_summary["alpha"])
    )
    nested_summary = target_summary.loc[
        target_summary["method"] == "nested_capped_source_mondrian"
    ].set_index("alpha")
    mondrian_summary = target_summary.loc[
        target_summary["method"] == "target_recalibrated_mondrian"
    ].set_index("alpha")
    comparison = {
        format(alpha, ".2f"): {
            "nested_coverage": float(
                nested_summary.loc[alpha, "coverage"]
            ),
            "target_mondrian_coverage": float(
                mondrian_summary.loc[alpha, "coverage"]
            ),
            "nested_minus_target_mondrian_coverage": float(
                nested_summary.loc[alpha, "coverage"]
                - mondrian_summary.loc[alpha, "coverage"]
            ),
            "nested_mean_set_size": float(
                nested_summary.loc[alpha, "mean_set_size"]
            ),
            "target_mondrian_mean_set_size": float(
                mondrian_summary.loc[alpha, "mean_set_size"]
            ),
            "nested_minus_target_mondrian_set_size": float(
                nested_summary.loc[alpha, "mean_set_size"]
                - mondrian_summary.loc[alpha, "mean_set_size"]
            ),
        }
        for alpha in ALPHAS
    }
    validation = {
        "all_metrics_finite": bool(
            np.isfinite(
                target_frame[
                    ["coverage", "mean_set_size", "full_set_rate"]
                ].to_numpy(dtype=float)
            ).all()
        ),
        "all_no_shift_metrics_finite": bool(
            np.isfinite(
                no_shift_frame[
                    ["coverage", "mean_set_size", "full_set_rate"]
                ].to_numpy(dtype=float)
            ).all()
        ),
        "all_pairs_present": bool(
            target_frame[["dataset", "shift", "seed"]]
            .drop_duplicates()
            .shape[0]
            == 60
        ),
        "all_alpha_levels_present": bool(
            set(target_frame["alpha"]) == set(ALPHAS)
        ),
        "same_target_label_budget_across_methods": bool(
            target_frame.groupby(
                ["dataset", "shift", "seed", "alpha", "replicate"]
            )["n_calibration"].nunique().max()
            == 1
        ),
    }
    results = {
        "schema_version": "ara.public_shift.multi_alpha_controls.v1",
        "status": "completed" if all(validation.values()) else "failed",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "design": {
            "alpha_levels": list(ALPHAS),
            "target_budget": TARGET_BUDGET,
            "replicates_per_pair_alpha": N_REPLICATES,
            "pairs": 60,
            "target_role_protocol": (
                "feature- and outcome-blind PCG64 partition from generator"
            ),
            "no_shift_control": (
                "The already source-trained model is evaluated on an "
                "outcome-blind partition of its independent source "
                "calibration domain; calibration n exactly matches the "
                "target 10% budget for that pair."
            ),
            "nested_borrowing": {
                "candidate_source_caps": list(SOURCE_CAPS),
                "selection": (
                    "Split labeled target calibration rows internally; among "
                    "caps attaining nominal internal coverage choose the "
                    "smallest internal set size, breaking ties toward fewer "
                    "source labels; fall back to target-only."
                ),
                "final_fit": (
                    "Recompute class-conditional thresholds from all labeled "
                    "target calibration rows plus the selected outcome-blind "
                    "source prefix, then evaluate the untouched target test."
                ),
                "finite_sample_target_guarantee": False,
                "interpretation": (
                    "Nested empirical borrowing comparator, not a new "
                    "transport theorem."
                ),
            },
        },
        "no_shift": {
            "minimum_equal_dataset_coverage_minus_nominal": float(
                no_shift_deviation.min()
            ),
            "maximum_equal_dataset_coverage_minus_nominal": float(
                no_shift_deviation.max()
            ),
            "summary": no_shift_summary.to_dict("records"),
        },
        "nested_borrowing_vs_target_mondrian": comparison,
        "selected_source_cap_distribution": cap_distribution,
        "validation": validation,
        "counts": {
            "target_metric_rows": len(target_rows),
            "no_shift_metric_rows": len(no_shift_rows),
            "nested_candidate_rows": len(selection_rows),
        },
        "provenance": {
            "script_sha256": sha256_file(SCRIPT_PATH),
            "generation_provenance_path": str(
                GENERATION_PROVENANCE_PATH.relative_to(PROJECT_ROOT)
            ),
            "generation_provenance_sha256": sha256_file(
                GENERATION_PROVENANCE_PATH
            ),
            "task01_sha256": sha256_file(TASK01_PATH),
            "outcome_helper_sha256": sha256_file(OUTCOME_PATH),
            "input_prediction_hashes": input_hashes,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "runtime_seconds": time.time() - started,
            "command": (
                "python "
                "exp/source_role_outcome_blind_20260725/run_controls.py"
            ),
        },
        "outputs": [
            "multi_alpha_target_metrics.parquet",
            "multi_alpha_equal_dataset_summary.csv",
            "no_shift_control.csv",
            "no_shift_equal_dataset_summary.csv",
            "nested_selection_audit.csv",
            "table_in_domain_multi_alpha.tex",
        ],
    }
    atomic_json(RUN_DIR / "controls_results.json", results)
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0 if results["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
