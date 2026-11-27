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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


SCHEMA_VERSION = "ara.public_shift.matched_borrowing_controls.v1"
ALPHA = 0.10
TARGET_BUDGET = 0.10
N_REPLICATES = 20
SHRINKAGE_EFFECTIVE_SOURCE_N = 50

SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
REFERENCE_DIR = PROJECT_ROOT / "exp" / "source_role_outcome_blind_20260725"
CONTROLS_PATH = REFERENCE_DIR / "run_controls.py"
GENERATION_PROVENANCE_PATH = REFERENCE_DIR / "generation_provenance.json"
TASK01_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_01"
    / "run.py"
)
OUTCOME_PATH = (
    PROJECT_ROOT / "exp" / "outcome_blind_hybrid_20260725" / "run.py"
)

METHODS = (
    "source_split",
    "source_mondrian",
    "target_recalibrated_split",
    "target_recalibrated_mondrian",
    "pooled_source_target_split",
    "pooled_source_target_mondrian",
    "shrinkage_source_target_split",
    "shrinkage_source_target_mondrian",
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
DRAW_NAMESPACE = "ara.multi_alpha_target_draw.v1"
SOURCE_ORDER_NAMESPACE = "ara.nested_source_borrowing_order.v1"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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
            writer = csv.DictWriter(handle, fieldnames=list(materialized[0]))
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


def interpolate_threshold(
    source_threshold: float,
    target_threshold: float,
    target_n: int,
) -> float:
    if not math.isfinite(target_threshold):
        return math.inf
    weight = target_n / (target_n + SHRINKAGE_EFFECTIVE_SOURCE_N)
    return (1.0 - weight) * source_threshold + weight * target_threshold


def aggregate_levels(frame: pd.DataFrame) -> tuple[pd.DataFrame, ...]:
    within_seed = (
        frame.groupby(
            ["dataset", "shift", "seed", "method"],
            observed=True,
            sort=False,
        )[list(METRICS)]
        .mean()
        .reset_index()
    )
    within_shift = (
        within_seed.groupby(
            ["dataset", "shift", "method"],
            observed=True,
            sort=False,
        )[list(METRICS)]
        .mean()
        .reset_index()
    )
    within_dataset = (
        within_shift.groupby(
            ["dataset", "method"], observed=True, sort=False
        )[list(METRICS)]
        .mean()
        .reset_index()
    )
    equal_dataset = (
        within_dataset.groupby(["method"], observed=True, sort=False)[
            list(METRICS)
        ]
        .mean()
        .reset_index()
    )
    return within_seed, within_shift, within_dataset, equal_dataset


def method_information(
    method: str,
    source_n: int,
    target_n: int,
    selected_cap: int,
) -> tuple[int, int, str]:
    if method in {"source_split", "source_mondrian"}:
        return source_n, 0, "none_under_target_shift"
    if method in {
        "target_recalibrated_split",
        "target_recalibrated_mondrian",
    }:
        guarantee = (
            "target_marginal_exchangeability"
            if method == "target_recalibrated_split"
            else "target_class_conditional_exchangeability"
        )
        return 0, target_n, guarantee
    if method == "nested_capped_source_mondrian":
        return selected_cap, target_n, "none_after_empirical_cap_selection"
    return source_n, target_n, "none_for_source_target_borrowing"


def main() -> int:
    started = time.time()
    controls = load_module("ara_matched_borrowing_controls", CONTROLS_PATH)
    task01 = load_module("ara_matched_borrowing_task01", TASK01_PATH)
    outcome = load_module("ara_matched_borrowing_outcome", OUTCOME_PATH)
    task01.ALPHA = ALPHA
    task01.NOMINAL_COVERAGE = 1.0 - ALPHA
    outcome.NOMINAL_COVERAGE = 1.0 - ALPHA

    provenance = json.loads(GENERATION_PROVENANCE_PATH.read_text())
    pairs = list(provenance["pairs"])
    if len(pairs) != 60:
        raise RuntimeError(f"Expected 60 shift-seed pairs, observed {len(pairs)}")

    metric_rows: list[dict[str, Any]] = []
    selection_rows: list[dict[str, Any]] = []
    draw_rows: list[dict[str, Any]] = []
    input_hashes: list[dict[str, str]] = []
    for pair_position, pair in enumerate(pairs, start=1):
        prediction_path = PROJECT_ROOT / str(pair["prediction_path"])
        if sha256_file(prediction_path) != str(pair["prediction_sha256"]):
            raise RuntimeError(f"Prediction hash mismatch: {prediction_path}")
        frame = pd.read_parquet(prediction_path)
        source_frame = frame.loc[
            frame["role"] == "source_calibration"
        ].reset_index(drop=True)
        pool_frame = frame.loc[
            frame["role"] == "target_calibration_pool"
        ].reset_index(drop=True)
        test_frame = frame.loc[frame["role"] == "target_test"].reset_index(
            drop=True
        )
        if source_frame.empty or pool_frame.empty or test_frame.empty:
            raise RuntimeError(f"Missing declared role in {prediction_path}")
        role_ids = [
            set(part["row_id"].astype(str))
            for part in (source_frame, pool_frame, test_frame)
        ]
        if any(
            role_ids[left].intersection(role_ids[right])
            for left, right in ((0, 1), (0, 2), (1, 2))
        ):
            raise RuntimeError(f"Role overlap in {prediction_path}")

        dataset = str(frame["dataset"].iloc[0])
        shift = str(frame["shift"].iloc[0])
        model_seed = int(frame["seed"].iloc[0])
        source = controls.arrays(source_frame)
        pool = controls.arrays(pool_frame)
        test = controls.arrays(test_frame)
        subgroup_specs, subgroup_axes = outcome.subgroup_masks(test_frame)
        fixed_utility = (
            task01.auroc_score(test["y"], test["point_score"]),
            task01.average_precision_score(test["y"], test["point_score"]),
        )
        source_q, source_q0, source_q1 = task01.calibration_thresholds(
            source["score0"], source["score1"], source["y"]
        )
        target_domain_n = len(pool["y"]) + len(test["y"])
        requested = max(
            1, int(math.floor(TARGET_BUDGET * target_domain_n + 0.5))
        )
        if requested > len(pool["y"]):
            raise RuntimeError(f"Target pool too small in {prediction_path}")
        source_order = np.random.default_rng(
            deterministic_seed(
                SOURCE_ORDER_NAMESPACE, dataset, shift, model_seed
            )
        ).permutation(len(source["y"]))

        thresholds: dict[str, tuple[list[float], list[float]]] = {
            method: ([], []) for method in METHODS
        }
        target_class_counts: list[tuple[int, int]] = []
        selected_caps: list[int] = []
        for replicate in range(N_REPLICATES):
            draw_seed = deterministic_seed(
                DRAW_NAMESPACE,
                dataset,
                shift,
                model_seed,
                TARGET_BUDGET,
                replicate,
            )
            selected_indices = np.random.default_rng(draw_seed).choice(
                len(pool["y"]), size=requested, replace=False
            )
            selected = {
                key: values[selected_indices] for key, values in pool.items()
            }
            counts = np.bincount(selected["y"], minlength=2)
            count0, count1 = int(counts[0]), int(counts[1])
            target_class_counts.append((count0, count1))
            target_q, target_q0, target_q1 = task01.calibration_thresholds(
                selected["score0"], selected["score1"], selected["y"]
            )
            pooled_q, pooled_q0, pooled_q1 = task01.calibration_thresholds(
                np.concatenate((source["score0"], selected["score0"])),
                np.concatenate((source["score1"], selected["score1"])),
                np.concatenate((source["y"], selected["y"])),
            )
            nested_q0, nested_q1, cap, candidates = (
                controls.nested_capped_source_threshold(
                    task01,
                    source,
                    selected,
                    source_order,
                    dataset=dataset,
                    shift=shift,
                    seed=model_seed,
                    alpha=ALPHA,
                    replicate=replicate,
                )
            )
            selected_caps.append(int(cap))
            for candidate in candidates:
                selection_rows.append(
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "seed": model_seed,
                        "replicate": replicate,
                        "candidate_source_cap": int(
                            candidate["source_cap"]
                        ),
                        "internal_coverage": float(
                            candidate["internal_coverage"]
                        ),
                        "internal_mean_set_size": float(
                            candidate["internal_mean_set_size"]
                        ),
                        "internal_feasible": bool(candidate["feasible"]),
                        "selected": int(candidate["source_cap"]) == int(cap),
                    }
                )
            values = {
                "source_split": (source_q, source_q),
                "source_mondrian": (source_q0, source_q1),
                "target_recalibrated_split": (target_q, target_q),
                "target_recalibrated_mondrian": (target_q0, target_q1),
                "pooled_source_target_split": (pooled_q, pooled_q),
                "pooled_source_target_mondrian": (pooled_q0, pooled_q1),
                "shrinkage_source_target_split": (
                    interpolate_threshold(source_q, target_q, requested),
                    interpolate_threshold(source_q, target_q, requested),
                ),
                "shrinkage_source_target_mondrian": (
                    interpolate_threshold(source_q0, target_q0, count0),
                    interpolate_threshold(source_q1, target_q1, count1),
                ),
                "nested_capped_source_mondrian": (nested_q0, nested_q1),
            }
            for method, (q0, q1) in values.items():
                thresholds[method][0].append(float(q0))
                thresholds[method][1].append(float(q1))
            selected_ids = sorted(selected["row_id"].astype(str))
            draw_rows.append(
                {
                    "dataset": dataset,
                    "shift": shift,
                    "seed": model_seed,
                    "replicate": replicate,
                    "draw_seed": draw_seed,
                    "n_target_labels": requested,
                    "n_target_class_0": count0,
                    "n_target_class_1": count1,
                    "selected_row_ids_sha256": hashlib.sha256(
                        "\x1f".join(selected_ids).encode("utf-8")
                    ).hexdigest(),
                }
            )

        flattened_q0 = np.concatenate(
            [np.asarray(thresholds[method][0]) for method in METHODS]
        )
        flattened_q1 = np.concatenate(
            [np.asarray(thresholds[method][1]) for method in METHODS]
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
        source_counts = np.bincount(source["y"], minlength=2)
        for method_position, method in enumerate(METHODS):
            for replicate in range(N_REPLICATES):
                count0, count1 = target_class_counts[replicate]
                cap = selected_caps[replicate]
                source_used, target_used, guarantee = method_information(
                    method, len(source["y"]), requested, cap
                )
                metric_rows.append(
                    {
                        "dataset": dataset,
                        "shift": shift,
                        "seed": model_seed,
                        "method": method,
                        "alpha": ALPHA,
                        "nominal_coverage": 1.0 - ALPHA,
                        "budget_fraction": TARGET_BUDGET,
                        "replicate": replicate,
                        "n_source_labels_available": len(source["y"]),
                        "n_source_labels_used": source_used,
                        "n_target_labels_used": target_used,
                        "n_target_class_0": count0,
                        "n_target_class_1": count1,
                        "n_source_class_0": int(source_counts[0]),
                        "n_source_class_1": int(source_counts[1]),
                        "selected_source_cap": (
                            cap
                            if method == "nested_capped_source_mondrian"
                            else 0
                        ),
                        "target_validity_scope": guarantee,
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
            f"[{pair_position:02d}/60] {dataset} / {shift} / seed={model_seed}",
            flush=True,
        )

    metrics_frame = pd.DataFrame(metric_rows)
    _, shift_frame, dataset_frame, equal_dataset = aggregate_levels(
        metrics_frame
    )
    expected_rows = 60 * N_REPLICATES * len(METHODS)
    if len(metrics_frame) != expected_rows:
        raise RuntimeError(
            f"Expected {expected_rows} metric rows, observed {len(metrics_frame)}"
        )

    pivot = shift_frame.pivot(
        index=["dataset", "shift"], columns="method", values="coverage"
    )
    repair = pd.DataFrame(index=pivot.index).reset_index()
    repair["target_split_minus_source_split"] = (
        pivot["target_recalibrated_split"] - pivot["source_split"]
    ).to_numpy()
    repair["target_mondrian_minus_source_mondrian"] = (
        pivot["target_recalibrated_mondrian"] - pivot["source_mondrian"]
    ).to_numpy()
    for method in (
        "pooled_source_target_mondrian",
        "shrinkage_source_target_mondrian",
        "nested_capped_source_mondrian",
    ):
        repair[f"{method}_minus_source_mondrian"] = (
            pivot[method] - pivot["source_mondrian"]
        ).to_numpy()
        repair[f"{method}_minus_target_mondrian"] = (
            pivot[method] - pivot["target_recalibrated_mondrian"]
        ).to_numpy()

    lodo_rows: list[dict[str, Any]] = []
    for excluded in sorted(dataset_frame["dataset"].unique()):
        remaining = dataset_frame.loc[dataset_frame["dataset"] != excluded]
        summary = remaining.groupby("method", observed=True)[list(METRICS)].mean()
        lodo_rows.append(
            {
                "excluded_dataset": excluded,
                "target_split_minus_source_split_coverage": float(
                    summary.loc["target_recalibrated_split", "coverage"]
                    - summary.loc["source_split", "coverage"]
                ),
                "target_mondrian_minus_source_mondrian_coverage": float(
                    summary.loc[
                        "target_recalibrated_mondrian", "coverage"
                    ]
                    - summary.loc["source_mondrian", "coverage"]
                ),
                "target_mondrian_minus_source_mondrian_set_size": float(
                    summary.loc[
                        "target_recalibrated_mondrian", "mean_set_size"
                    ]
                    - summary.loc["source_mondrian", "mean_set_size"]
                ),
            }
        )

    outputs = {
        "matched_replicate_metrics.parquet": metrics_frame,
        "matched_shift_summary.csv": shift_frame,
        "matched_equal_dataset_summary.csv": equal_dataset,
        "paired_repair_by_shift.csv": repair,
        "nested_selection_audit.csv": pd.DataFrame(selection_rows),
        "draw_audit.csv": pd.DataFrame(draw_rows),
        "leave_one_dataset_out.csv": pd.DataFrame(lodo_rows),
    }
    for name, value in outputs.items():
        path = RUN_DIR / name
        if name.endswith(".parquet"):
            atomic_parquet(path, value)
        else:
            atomic_csv(path, value.to_dict("records"))

    mondrian_repairs = repair["target_mondrian_minus_source_mondrian"]
    split_repairs = repair["target_split_minus_source_split"]
    equal_lookup = equal_dataset.set_index("method")
    validation = {
        "all_input_hashes_match": True,
        "all_source_pool_test_roles_disjoint": True,
        "all_60_shift_seed_pairs_present": int(
            metrics_frame[["dataset", "shift", "seed"]]
            .drop_duplicates()
            .shape[0]
        )
        == 60,
        "all_12_dataset_shift_conditions_present": int(
            metrics_frame[["dataset", "shift"]].drop_duplicates().shape[0]
        )
        == 12,
        "all_nine_methods_present": set(metrics_frame["method"]) == set(METHODS),
        "all_20_replicates_present": set(metrics_frame["replicate"])
        == set(range(N_REPLICATES)),
        "all_metrics_finite": bool(
            np.isfinite(metrics_frame[list(METRICS)].to_numpy(dtype=float)).all()
        ),
        "target_label_budget_matched": int(
            metrics_frame.loc[
                metrics_frame["n_target_labels_used"] > 0
            ].groupby(["dataset", "shift", "seed", "replicate"])[
                "n_target_labels_used"
            ].nunique().max()
        )
        == 1,
        "no_pooled_shift_level_hypothesis_test": True,
    }
    artifact_records = {
        name: {
            "path": name,
            "sha256": sha256_file(RUN_DIR / name),
            "size_bytes": (RUN_DIR / name).stat().st_size,
        }
        for name in outputs
    }
    results = {
        "schema_version": SCHEMA_VERSION,
        "status": "completed" if all(validation.values()) else "failed",
        "created_at_utc": utc_now(),
        "design": {
            "alpha": ALPHA,
            "target_budget_fraction": TARGET_BUDGET,
            "replicates_per_shift_seed": N_REPLICATES,
            "dataset_shift_conditions": 12,
            "model_refit": False,
            "prediction_lineage": (
                "all methods use the same feature- and outcome-blind source fit, "
                "source calibration role, target calibration pool, and untouched "
                "target test role generated by source_role_outcome_blind_20260725"
            ),
            "target_draws": (
                "the identical deterministic target subset is used by every "
                "target-calibrated or source-target borrowing method within a "
                "shift-seed-replicate"
            ),
            "shrinkage_rule": (
                "convex threshold interpolation with target weight "
                "n_target/(n_target+50), applied marginally or by class"
            ),
            "nested_rule": (
                "internal target split selects among source caps "
                "0,25,50,100,250,500,1000 before refitting on all selected "
                "target labels and the selected source prefix"
            ),
            "inference": (
                "descriptive benchmark aggregation; shifts are not treated as "
                "independent deployments and no pooled shift-level p-value is used"
            ),
        },
        "headline": {
            "equal_dataset": {
                method: {
                    "coverage": float(equal_lookup.loc[method, "coverage"]),
                    "mean_set_size": float(
                        equal_lookup.loc[method, "mean_set_size"]
                    ),
                    "class_coverage_gap": float(
                        equal_lookup.loc[method, "class_coverage_gap"]
                    ),
                }
                for method in METHODS
            },
            "target_mondrian_minus_source_mondrian": {
                "negative_shift_count": int((mondrian_repairs < 0.0).sum()),
                "condition_count": int(len(mondrian_repairs)),
                "minimum_shift_repair": float(mondrian_repairs.min()),
                "maximum_shift_repair": float(mondrian_repairs.max()),
                "equal_dataset_repair": float(
                    equal_lookup.loc[
                        "target_recalibrated_mondrian", "coverage"
                    ]
                    - equal_lookup.loc["source_mondrian", "coverage"]
                ),
                "equal_dataset_set_size_change": float(
                    equal_lookup.loc[
                        "target_recalibrated_mondrian", "mean_set_size"
                    ]
                    - equal_lookup.loc["source_mondrian", "mean_set_size"]
                ),
            },
            "target_split_minus_source_split": {
                "negative_shift_count": int((split_repairs < 0.0).sum()),
                "condition_count": int(len(split_repairs)),
                "minimum_shift_repair": float(split_repairs.min()),
                "maximum_shift_repair": float(split_repairs.max()),
                "equal_dataset_repair": float(
                    equal_lookup.loc[
                        "target_recalibrated_split", "coverage"
                    ]
                    - equal_lookup.loc["source_split", "coverage"]
                ),
            },
            "leave_one_dataset_out": lodo_rows,
        },
        "validation": validation,
        "counts": {
            "metric_rows": len(metrics_frame),
            "selection_candidate_rows": len(selection_rows),
            "draw_rows": len(draw_rows),
        },
        "artifacts": artifact_records,
        "provenance": {
            "script_sha256": sha256_file(SCRIPT_PATH),
            "generation_provenance_path": str(
                GENERATION_PROVENANCE_PATH.relative_to(PROJECT_ROOT)
            ),
            "generation_provenance_sha256": sha256_file(
                GENERATION_PROVENANCE_PATH
            ),
            "controls_helper_path": str(CONTROLS_PATH.relative_to(PROJECT_ROOT)),
            "controls_helper_sha256": sha256_file(CONTROLS_PATH),
            "task01_path": str(TASK01_PATH.relative_to(PROJECT_ROOT)),
            "task01_sha256": sha256_file(TASK01_PATH),
            "outcome_helper_path": str(OUTCOME_PATH.relative_to(PROJECT_ROOT)),
            "outcome_helper_sha256": sha256_file(OUTCOME_PATH),
            "input_prediction_hashes": input_hashes,
            "python": sys.version,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "runtime_seconds": time.time() - started,
            "command": (
                "python exp/matched_borrowing_controls_20260813/run.py"
            ),
        },
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(json.dumps(results["headline"], indent=2, sort_keys=True))
    return 0 if results["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
