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
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
TASK02_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_02"
    / "run.py"
)
OUTCOME_BLIND_PATH = (
    PROJECT_ROOT / "exp" / "outcome_blind_hybrid_20260725" / "run.py"
)
GENERATION_PROVENANCE_PATH = (
    PROJECT_ROOT
    / "exp"
    / "row_level_remediation_20260725"
    / "generation_provenance.json"
)
TASK02_BASELINE_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_02"
    / "artifacts"
    / "remediation"
    / "task_02"
    / "baseline_metrics.csv"
)
TASK02_OVERLAP_PATH = TASK02_BASELINE_PATH.with_name("overlap_diagnostics.csv")
TASK01_METRICS_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_01"
    / "artifacts"
    / "remediation"
    / "task_01"
    / "per_shift_replicate_metrics.csv"
)
SHIFT_AUDIT_PATH = (
    PROJECT_ROOT
    / "benchmark_release"
    / "public_health_shift_conformal_benchmark_v3"
    / "results"
    / "public_benchmark_shift_audit.csv"
)

ROLE_NAMESPACE = "ara.outcome_blind_target_role.v1"
WEIGHT_NAMESPACE = "ara.outcome_blind_coarsened_weighting.v1"
PAIR_KEYS = ("dataset", "shift", "seed")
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
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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


def load_module(name: str, path: Path) -> Any:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import {path}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[name] = module
    specification.loader.exec_module(module)
    return module


def canonical_pair(
    dataset: Any, shift: Any, seed: Any
) -> tuple[str, str, str]:
    return str(dataset), str(shift), str(int(seed))


def pair_index(frame: pd.DataFrame, method: str) -> dict[tuple[str, str, str], dict[str, Any]]:
    selected = frame.loc[frame["method"] == method]
    output: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in selected.to_dict("records"):
        key = canonical_pair(row["dataset"], row["shift"], row["seed"])
        if key in output:
            raise RuntimeError(f"Duplicate {method} row for {key}")
        output[key] = row
    return output


def overlap_index(frame: pd.DataFrame) -> dict[tuple[str, str, str], dict[str, Any]]:
    output: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in frame.to_dict("records"):
        key = canonical_pair(row["dataset"], row["shift"], row["seed"])
        if key in output:
            raise RuntimeError(f"Duplicate overlap row for {key}")
        output[key] = row
    return output


def attach_scores(frame: pd.DataFrame) -> pd.DataFrame:
    output = frame.copy()
    probability = output["prob_1"].to_numpy(dtype=np.float64)
    if np.any(~np.isfinite(probability)) or np.any(
        (probability < 0.0) | (probability > 1.0)
    ):
        raise RuntimeError("Invalid stored class-1 probability")
    output["score0"] = probability
    output["score1"] = 1.0 - probability
    return output


def load_pair(pair: dict[str, Any]) -> pd.DataFrame:
    prediction_path = PROJECT_ROOT / pair["prediction_path"]
    covariate_path = PROJECT_ROOT / pair["covariate_path"]
    predictions = pd.read_parquet(prediction_path)
    covariates = pd.read_parquet(covariate_path)
    keys = ["dataset", "shift", "seed", "row_id"]
    if len(predictions) != len(covariates):
        raise RuntimeError(f"Prediction/covariate row mismatch for {prediction_path}")
    for key in keys:
        if not predictions[key].equals(covariates[key]):
            raise RuntimeError(f"Prediction/covariate key mismatch in {key}")
    retained = list(pair["covariate_columns"])
    frame = pd.concat(
        [
            predictions.reset_index(drop=True),
            covariates[retained].reset_index(drop=True),
        ],
        axis=1,
    )
    if frame["row_id"].duplicated().any():
        raise RuntimeError("Stable row IDs are not unique within the pair")
    return attach_scores(frame)


def source_split_metric(
    task02: Any,
    dataset: str,
    shift: str,
    seed: str,
    source: pd.DataFrame,
    pool: pd.DataFrame,
    test: pd.DataFrame,
) -> dict[str, Any]:
    labels = source["label"].to_numpy(dtype=np.int8)
    scores = np.where(
        labels == 0,
        source["score0"].to_numpy(dtype=np.float64),
        source["score1"].to_numpy(dtype=np.float64),
    )
    threshold = task02.ordinary_threshold(scores)
    threshold_array = np.full(len(test), threshold, dtype=np.float64)
    include0 = test["score0"].to_numpy(dtype=np.float64) <= threshold
    include1 = test["score1"].to_numpy(dtype=np.float64) <= threshold
    return task02.method_metrics(
        "source_split",
        dataset,
        shift,
        seed,
        test["label"].to_numpy(dtype=np.int8),
        include0,
        include1,
        threshold_array,
        threshold_array,
        len(source),
        len(pool),
        False,
        None,
        True,
        "outcome_blind_reference",
    )


def metric_columns(prefix: str, row: dict[str, Any]) -> dict[str, Any]:
    return {f"{prefix}_{metric}": row[metric] for metric in METRICS}


def mean(values: Iterable[Any]) -> float:
    array = np.asarray(list(values), dtype=np.float64)
    return float(array.mean()) if len(array) else math.nan


def equal_dataset_mean(
    rows: list[dict[str, Any]], column: str
) -> float:
    by_dataset: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        by_dataset[str(row["dataset"])].append(float(row[column]))
    return mean(mean(values) for values in by_dataset.values())


def summarize_selected(
    rows: list[dict[str, Any]],
    eligibility_column: str,
    weighted_prefix: str,
    split_prefix: str,
    mondrian_prefix: str,
) -> dict[str, Any]:
    selected = [row for row in rows if bool(row[eligibility_column])]
    summary: dict[str, Any] = {
        "eligible_pairs": len(selected),
        "eligible_by_dataset": {
            dataset: sum(row["dataset"] == dataset for row in selected)
            for dataset in sorted({str(row["dataset"]) for row in rows})
        },
    }
    for metric in METRICS:
        weighted_column = f"{weighted_prefix}_{metric}"
        split_column = f"{split_prefix}_{metric}"
        mondrian_column = f"{mondrian_prefix}_{metric}"
        summary[f"weighted_{metric}_eligible_pair_mean"] = mean(
            row[weighted_column] for row in selected
        )
        summary[f"source_split_{metric}_same_pair_mean"] = mean(
            row[split_column] for row in selected
        )
        summary[f"source_mondrian_{metric}_same_pair_mean"] = mean(
            row[mondrian_column] for row in selected
        )
        summary[f"delta_{metric}_weighted_minus_source_split"] = mean(
            float(row[weighted_column]) - float(row[split_column])
            for row in selected
        )
        summary[f"delta_{metric}_weighted_minus_source_mondrian"] = mean(
            float(row[weighted_column]) - float(row[mondrian_column])
            for row in selected
        )
        summary[
            f"equal_dataset_delta_{metric}_weighted_minus_source_split"
        ] = equal_dataset_mean(
            [
                {
                    "dataset": row["dataset"],
                    "delta": float(row[weighted_column])
                    - float(row[split_column]),
                }
                for row in selected
            ],
            "delta",
        )
    return summary


def main() -> int:
    started = time.time()
    task02 = load_module("ara_task02_outcome_blind_audit", TASK02_PATH)
    blind = load_module("ara_outcome_blind_role_reference", OUTCOME_BLIND_PATH)
    modules = task02.load_dependencies()

    provenance = json.loads(GENERATION_PROVENANCE_PATH.read_text())
    pairs = [
        pair
        for pair in provenance["pairs"]
        if str(pair["shift"]) != "pseudo_random"
    ]
    if len(pairs) != 60:
        raise RuntimeError(f"Expected 60 non-pseudo pairs, observed {len(pairs)}")

    baseline = pd.read_csv(TASK02_BASELINE_PATH)
    original_weighted = pair_index(baseline, "covariate_shift_weighted")
    original_mondrian = pair_index(baseline, "source_mondrian")
    original_overlap = overlap_index(pd.read_csv(TASK02_OVERLAP_PATH))
    task01 = pd.read_csv(TASK01_METRICS_PATH)
    original_split = pair_index(task01, "source_split")

    shift_audit = pd.read_csv(SHIFT_AUDIT_PATH)
    shift_audit = shift_audit.loc[
        shift_audit["shift_name"] != "pseudo_random"
    ].copy()
    structural = {
        (str(row.dataset), str(row.shift_name)): {
            "assignment_group": str(row.group_col),
            "source_assignment_values": str(row.source_values),
            "target_assignment_values": str(row.target_values),
            "defining_features": str(row.drop_defining_features),
            "assignment_support_intersection_empty": set(
                str(row.source_values).split(";")
            ).isdisjoint(set(str(row.target_values).split(";"))),
        }
        for row in shift_audit.itertuples(index=False)
    }
    if len(structural) != 12 or not all(
        row["assignment_support_intersection_empty"]
        for row in structural.values()
    ):
        raise RuntimeError("The 12 shift definitions are not structurally disjoint")

    dropped_by_shift = task02.dropped_features_by_shift(
        PROJECT_ROOT, modules
    )
    rows: list[dict[str, Any]] = []
    role_rows: list[dict[str, Any]] = []

    for pair_number, pair in enumerate(pairs, start=1):
        dataset = str(pair["dataset"])
        shift = str(pair["shift"])
        seed = str(int(pair["seed"]))
        key = (dataset, shift, seed)
        print(
            f"[{pair_number:02d}/60] {dataset} / {shift} / seed={seed}",
            flush=True,
        )
        frame = load_pair(pair)
        source, pool, test, role_audit = blind.outcome_blind_roles(frame)
        role_rows.append(role_audit)
        if role_audit["assignment_namespace"] != ROLE_NAMESPACE:
            raise RuntimeError("Unexpected outcome-blind role namespace")

        dropped = dropped_by_shift.get((dataset, shift), set())
        candidate_covariates = [
            column
            for column in pair["covariate_columns"]
            if task02.normalize_name(column) not in dropped
        ]
        training = pd.concat(
            [source[candidate_covariates], pool[candidate_covariates]],
            axis=0,
            ignore_index=True,
        )
        prepared, numeric, categorical = task02.infer_feature_types(
            training,
            candidate_covariates,
            set(pair["numeric_covariates"]),
            set(pair["categorical_covariates"]),
            modules,
        )
        retained = numeric + categorical
        source_covariates = prepared.iloc[: len(source)][retained].reset_index(
            drop=True
        )
        pool_covariates = prepared.iloc[len(source) :][retained].reset_index(
            drop=True
        )
        test_covariates = task02.prepare_test_features(
            test, retained, numeric, categorical, modules
        ).reset_index(drop=True)
        density = task02.cross_fitted_density_ratios(
            source_covariates,
            pool_covariates,
            test_covariates,
            numeric,
            categorical,
            task02.deterministic_seed(
                WEIGHT_NAMESPACE, dataset, shift, seed
            ),
            modules,
        )
        overlap = task02.overlap_diagnostic(
            dataset,
            shift,
            seed,
            density,
            len(source),
            len(pool),
            len(test),
            numeric,
            categorical,
        )
        weighted = task02.covariate_weighted_result(
            dataset,
            shift,
            seed,
            source,
            pool,
            test,
            density["source_weights"],
            density["test_weights"],
            bool(overlap["overlap_eligible"]),
        )["metric"]
        source_split = source_split_metric(
            task02, dataset, shift, seed, source, pool, test
        )
        source_mondrian = task02.source_mondrian_result(
            dataset, shift, seed, source, pool, test
        )["metric"]

        original_overlap_row = original_overlap[key]
        structural_row = structural[(dataset, shift)]
        row = {
            "dataset": dataset,
            "shift": shift,
            "seed": int(seed),
            "assignment_namespace": ROLE_NAMESPACE,
            "assignment_uses_outcome": False,
            "target_pool_test_overlap": role_audit["pool_test_overlap"],
            "blind_pool_prevalence": role_audit["blind_pool_prevalence"],
            "blind_test_prevalence": role_audit["blind_test_prevalence"],
            "blind_pool_test_prevalence_gap": role_audit[
                "blind_pool_test_prevalence_gap"
            ],
            "assignment_group": structural_row["assignment_group"],
            "source_assignment_values": structural_row[
                "source_assignment_values"
            ],
            "target_assignment_values": structural_row[
                "target_assignment_values"
            ],
            "defining_features_excluded": structural_row[
                "defining_features"
            ],
            "full_space_assignment_support_intersection_empty": structural_row[
                "assignment_support_intersection_empty"
            ],
            "coarsened_feature_count": len(retained),
            "blind_domain_auroc": overlap["domain_classifier_auroc"],
            "blind_effective_sample_size": overlap["effective_sample_size"],
            "blind_ess_fraction": overlap["ess_fraction"],
            "blind_maximum_normalized_weight": overlap[
                "maximum_normalized_weight"
            ],
            "blind_support_fraction": overlap["support_fraction"],
            "blind_overlap_eligible": bool(overlap["overlap_eligible"]),
            "original_overlap_eligible": bool(
                original_overlap_row["overlap_eligible"]
            ),
            **metric_columns("blind_weighted", weighted),
            **metric_columns("blind_source_split", source_split),
            **metric_columns("blind_source_mondrian", source_mondrian),
            **metric_columns("original_weighted", original_weighted[key]),
            **metric_columns("original_source_split", original_split[key]),
            **metric_columns(
                "original_source_mondrian", original_mondrian[key]
            ),
        }
        rows.append(row)
        del frame, source, pool, test, training, prepared

    if len(rows) != 60:
        raise RuntimeError("Outcome-blind weighting did not produce 60 pairs")
    stable_rows = [
        row
        for row in rows
        if row["blind_overlap_eligible"]
        and row["original_overlap_eligible"]
    ]
    role_checks = {
        "all_assignments_outcome_blind": all(
            not row["assignment_uses_outcome"] for row in rows
        ),
        "all_target_pool_test_disjoint": all(
            int(row["target_pool_test_overlap"]) == 0 for row in rows
        ),
        "all_12_shift_assignments_full_space_disjoint": (
            len(
                {
                    (row["dataset"], row["shift"])
                    for row in rows
                    if row[
                        "full_space_assignment_support_intersection_empty"
                    ]
                }
            )
            == 12
        ),
        "all_defining_features_excluded_from_ratio_model": all(
            bool(row["defining_features_excluded"]) for row in rows
        ),
    }
    summary = {
        "schema_version": "outcome-blind-coarsened-weighting-audit.v1",
        "status": "complete" if all(role_checks.values()) else "failed",
        "created_at_utc": utc_now(),
        "elapsed_seconds": time.time() - started,
        "scope": (
            "Empirical coarsened-feature weighting comparator; the deterministic "
            "assignment variable(s) are excluded and full-space density-ratio "
            "identification is not claimed."
        ),
        "role_namespace": ROLE_NAMESPACE,
        "weight_namespace": WEIGHT_NAMESPACE,
        "pairs": len(rows),
        "shifts": len({(row["dataset"], row["shift"]) for row in rows}),
        "role_checks": role_checks,
        "original_role_summary": summarize_selected(
            rows,
            "original_overlap_eligible",
            "original_weighted",
            "original_source_split",
            "original_source_mondrian",
        ),
        "outcome_blind_role_summary": summarize_selected(
            rows,
            "blind_overlap_eligible",
            "blind_weighted",
            "blind_source_split",
            "blind_source_mondrian",
        ),
        "eligibility_stability": {
            "eligible_under_both": len(stable_rows),
            "original_only": sum(
                row["original_overlap_eligible"]
                and not row["blind_overlap_eligible"]
                for row in rows
            ),
            "blind_only": sum(
                row["blind_overlap_eligible"]
                and not row["original_overlap_eligible"]
                for row in rows
            ),
            "ineligible_under_both": sum(
                not row["blind_overlap_eligible"]
                and not row["original_overlap_eligible"]
                for row in rows
            ),
            "on_stable_pairs_delta_coverage_weighted_minus_source_split": mean(
                row["blind_weighted_coverage"]
                - row["blind_source_split_coverage"]
                for row in stable_rows
            ),
            "on_stable_pairs_delta_set_size_weighted_minus_source_split": mean(
                row["blind_weighted_mean_set_size"]
                - row["blind_source_split_mean_set_size"]
                for row in stable_rows
            ),
        },
        "role_prevalence_audit": {
            "maximum_blind_pool_test_prevalence_gap": max(
                row["blind_pool_test_prevalence_gap"] for row in rows
            ),
            "mean_blind_pool_test_prevalence_gap": mean(
                row["blind_pool_test_prevalence_gap"] for row in rows
            ),
        },
        "implementation_check": {
            "equal_weight_equivalence": json.loads(
                (
                    TASK02_BASELINE_PATH.parent
                    / "implementation_checks.json"
                ).read_text()
            )["equal_weight_equivalence"]
        },
        "inputs": {
            "generation_provenance": {
                "path": str(GENERATION_PROVENANCE_PATH.relative_to(PROJECT_ROOT)),
                "sha256": sha256_file(GENERATION_PROVENANCE_PATH),
            },
            "task02_baseline_metrics": {
                "path": str(TASK02_BASELINE_PATH.relative_to(PROJECT_ROOT)),
                "sha256": sha256_file(TASK02_BASELINE_PATH),
            },
            "task02_overlap_diagnostics": {
                "path": str(TASK02_OVERLAP_PATH.relative_to(PROJECT_ROOT)),
                "sha256": sha256_file(TASK02_OVERLAP_PATH),
            },
            "task01_metrics": {
                "path": str(TASK01_METRICS_PATH.relative_to(PROJECT_ROOT)),
                "sha256": sha256_file(TASK01_METRICS_PATH),
            },
            "shift_audit": {
                "path": str(SHIFT_AUDIT_PATH.relative_to(PROJECT_ROOT)),
                "sha256": sha256_file(SHIFT_AUDIT_PATH),
            },
        },
        "outputs": {
            "pair_metrics": "pair_metrics.csv",
            "role_assignments": "role_assignments.csv",
        },
    }
    atomic_csv(RUN_DIR / "pair_metrics.csv", rows)
    atomic_csv(RUN_DIR / "role_assignments.csv", role_rows)
    atomic_json(RUN_DIR / "results.json", summary)
    print(json.dumps(summary, indent=2, sort_keys=True), flush=True)
    return 0 if summary["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
