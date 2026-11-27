from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


RUN_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = RUN_DIR.parents[1]
RUN_PATH = RUN_DIR / "run.py"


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


def close(left: float, right: float) -> bool:
    if math.isinf(left) or math.isinf(right):
        return left == right
    return bool(np.isclose(left, right, rtol=0.0, atol=1.0e-14))


def main() -> int:
    run = load_module("ara_verify_matched_borrowing", RUN_PATH)
    controls = load_module(
        "ara_verify_matched_controls", run.CONTROLS_PATH
    )
    task01 = load_module("ara_verify_matched_task01", run.TASK01_PATH)
    task01.ALPHA = run.ALPHA
    task01.NOMINAL_COVERAGE = 1.0 - run.ALPHA
    results = json.loads((RUN_DIR / "results.json").read_text())
    metrics = pd.read_parquet(RUN_DIR / "matched_replicate_metrics.parquet")
    draws = pd.read_csv(RUN_DIR / "draw_audit.csv")

    artifact_hash_mismatches = [
        name
        for name, record in results["artifacts"].items()
        if sha256_file(RUN_DIR / name) != str(record["sha256"])
    ]
    prediction_hash_mismatches: list[str] = []
    draw_hash_mismatches = 0
    threshold_mismatches = 0
    role_overlaps = 0
    coverage_formula_mismatches = 0
    provenance = json.loads(run.GENERATION_PROVENANCE_PATH.read_text())
    row_lookup = metrics.set_index(
        ["dataset", "shift", "seed", "replicate", "method"]
    )
    draw_lookup = draws.set_index(
        ["dataset", "shift", "seed", "replicate"]
    )
    for pair in provenance["pairs"]:
        path = run.PROJECT_ROOT / str(pair["prediction_path"])
        if sha256_file(path) != str(pair["prediction_sha256"]):
            prediction_hash_mismatches.append(str(pair["prediction_path"]))
        frame = pd.read_parquet(path)
        source_frame = frame.loc[
            frame["role"] == "source_calibration"
        ].reset_index(drop=True)
        pool_frame = frame.loc[
            frame["role"] == "target_calibration_pool"
        ].reset_index(drop=True)
        test_frame = frame.loc[frame["role"] == "target_test"].reset_index(
            drop=True
        )
        ids = [
            set(part["row_id"].astype(str))
            for part in (source_frame, pool_frame, test_frame)
        ]
        role_overlaps += sum(
            bool(ids[left].intersection(ids[right]))
            for left, right in ((0, 1), (0, 2), (1, 2))
        )
        dataset = str(frame["dataset"].iloc[0])
        shift = str(frame["shift"].iloc[0])
        seed = int(frame["seed"].iloc[0])
        source = controls.arrays(source_frame)
        pool = controls.arrays(pool_frame)
        test = controls.arrays(test_frame)
        source_q, source_q0, source_q1 = task01.calibration_thresholds(
            source["score0"], source["score1"], source["y"]
        )
        target_domain_n = len(pool["y"]) + len(test["y"])
        requested = max(
            1, int(math.floor(run.TARGET_BUDGET * target_domain_n + 0.5))
        )
        source_order = np.random.default_rng(
            run.deterministic_seed(
                run.SOURCE_ORDER_NAMESPACE, dataset, shift, seed
            )
        ).permutation(len(source["y"]))
        for replicate in range(run.N_REPLICATES):
            draw_seed = run.deterministic_seed(
                run.DRAW_NAMESPACE,
                dataset,
                shift,
                seed,
                run.TARGET_BUDGET,
                replicate,
            )
            selected_indices = np.random.default_rng(draw_seed).choice(
                len(pool["y"]), size=requested, replace=False
            )
            selected = {
                key: values[selected_indices] for key, values in pool.items()
            }
            selected_ids = sorted(selected["row_id"].astype(str))
            observed_draw = draw_lookup.loc[
                (dataset, shift, seed, replicate)
            ]
            expected_hash = hashlib.sha256(
                "\x1f".join(selected_ids).encode("utf-8")
            ).hexdigest()
            draw_hash_mismatches += int(
                expected_hash != str(observed_draw["selected_row_ids_sha256"])
                or int(observed_draw["draw_seed"]) != draw_seed
            )
            counts = np.bincount(selected["y"], minlength=2)
            count0, count1 = int(counts[0]), int(counts[1])
            target_q, target_q0, target_q1 = task01.calibration_thresholds(
                selected["score0"], selected["score1"], selected["y"]
            )
            pooled_q, pooled_q0, pooled_q1 = task01.calibration_thresholds(
                np.concatenate((source["score0"], selected["score0"])),
                np.concatenate((source["score1"], selected["score1"])),
                np.concatenate((source["y"], selected["y"])),
            )
            nested_q0, nested_q1, _, _ = (
                controls.nested_capped_source_threshold(
                    task01,
                    source,
                    selected,
                    source_order,
                    dataset=dataset,
                    shift=shift,
                    seed=seed,
                    alpha=run.ALPHA,
                    replicate=replicate,
                )
            )
            expected = {
                "source_split": (source_q, source_q),
                "source_mondrian": (source_q0, source_q1),
                "target_recalibrated_split": (target_q, target_q),
                "target_recalibrated_mondrian": (target_q0, target_q1),
                "pooled_source_target_split": (pooled_q, pooled_q),
                "pooled_source_target_mondrian": (pooled_q0, pooled_q1),
                "shrinkage_source_target_split": (
                    run.interpolate_threshold(source_q, target_q, requested),
                    run.interpolate_threshold(source_q, target_q, requested),
                ),
                "shrinkage_source_target_mondrian": (
                    run.interpolate_threshold(source_q0, target_q0, count0),
                    run.interpolate_threshold(source_q1, target_q1, count1),
                ),
                "nested_capped_source_mondrian": (nested_q0, nested_q1),
            }
            for method, (q0, q1) in expected.items():
                observed = row_lookup.loc[
                    (dataset, shift, seed, replicate, method)
                ]
                threshold_mismatches += int(
                    not close(float(observed["qhat_0"]), float(q0))
                    or not close(float(observed["qhat_1"]), float(q1))
                )
                include0 = test["score0"] <= q0
                include1 = test["score1"] <= q1
                covered = np.where(test["y"] == 0, include0, include1)
                size = include0.astype(np.int8) + include1.astype(np.int8)
                coverage_formula_mismatches += int(
                    not close(float(observed["coverage"]), float(covered.mean()))
                    or not close(
                        float(observed["mean_set_size"]), float(size.mean())
                    )
                )

    checks = {
        "artifact_hash_mismatches": artifact_hash_mismatches,
        "prediction_hash_mismatches": prediction_hash_mismatches,
        "role_overlaps": role_overlaps,
        "draw_hash_mismatches": draw_hash_mismatches,
        "threshold_mismatches": threshold_mismatches,
        "coverage_formula_mismatches": coverage_formula_mismatches,
        "metric_row_count": int(len(metrics)),
        "expected_metric_row_count": 60 * run.N_REPLICATES * len(run.METHODS),
        "method_set_matches": set(metrics["method"]) == set(run.METHODS),
    }
    passed = (
        not artifact_hash_mismatches
        and not prediction_hash_mismatches
        and role_overlaps == 0
        and draw_hash_mismatches == 0
        and threshold_mismatches == 0
        and coverage_formula_mismatches == 0
        and checks["metric_row_count"] == checks["expected_metric_row_count"]
        and checks["method_set_matches"]
    )
    receipt = {
        "schema_version": (
            "ara.public_shift.matched_borrowing_controls.validation.v1"
        ),
        "status": "PASS" if passed else "FAIL",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "inputs": {
            "results.json": sha256_file(RUN_DIR / "results.json"),
            "matched_replicate_metrics.parquet": sha256_file(
                RUN_DIR / "matched_replicate_metrics.parquet"
            ),
            "generation_provenance.json": sha256_file(
                run.GENERATION_PROVENANCE_PATH
            ),
        },
    }
    run.atomic_json(RUN_DIR / "validation_receipt.json", receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
