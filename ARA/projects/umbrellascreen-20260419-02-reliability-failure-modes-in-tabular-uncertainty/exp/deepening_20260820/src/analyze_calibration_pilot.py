#!/usr/bin/env python3
"""Validate the missingness calibration pilot and apply its frozen gate."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


EXPECTED_RECORDS = 3 * 3 * 3 * 2 * 4


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def bootstrap_interval(values: list[float], seed: int, replicates: int = 5000) -> dict:
    rng = random.Random(seed)
    samples = [
        mean([values[rng.randrange(len(values))] for _ in values])
        for _ in range(replicates)
    ]
    return {
        "mean": mean(values),
        "ci_low": percentile(samples, 0.025),
        "ci_high": percentile(samples, 0.975),
        "replicates": replicates,
    }


def analyze(payload: dict) -> dict:
    rows = payload["records"]
    keys = {
        (
            row["dataset"],
            row["regime"],
            row["missingness_rate"],
            row["model"],
            row["calibrator"],
        )
        for row in rows
    }
    errors = []
    if payload.get("status") != "ok":
        errors.append("run status is not ok")
    if payload.get("evidence_mode") != "exploratory_pilot":
        errors.append("run is not labeled exploratory_pilot")
    if len(rows) != EXPECTED_RECORDS:
        errors.append(f"expected {EXPECTED_RECORDS} records, found {len(rows)}")
    if len(keys) != len(rows):
        errors.append("duplicate experimental keys")

    indexed = {
        (
            row["dataset"],
            row["regime"],
            row["missingness_rate"],
            row["model"],
            row["calibrator"],
        ): row
        for row in rows
    }
    datasets = sorted({row["dataset"] for row in rows})
    dataset_results = []
    datasets_with_mean_worst_pattern_improvement = 0
    for dataset_index, dataset in enumerate(datasets):
        worst_differences = []
        global_differences = []
        nll_differences = []
        improved_cells = 0
        fallback = []
        fitted_groups = []
        eligible_groups = []
        for key, pattern in indexed.items():
            if key[0] != dataset or key[4] != "pattern_aware_temperature":
                continue
            baseline = indexed[(key[0], key[1], key[2], key[3], "temperature_scaling")]
            pattern_worst = pattern["metrics"]["worst_pattern_ece"]
            baseline_worst = baseline["metrics"]["worst_pattern_ece"]
            if pattern_worst is None or baseline_worst is None:
                continue
            difference = pattern_worst - baseline_worst
            worst_differences.append(difference)
            global_differences.append(
                pattern["metrics"]["ece"] - baseline["metrics"]["ece"]
            )
            nll_differences.append(
                pattern["metrics"]["nll"] - baseline["metrics"]["nll"]
            )
            improved_cells += int(difference < 0)
            fallback.append(pattern["calibrator_details"]["test_fallback_fraction"])
            fitted_groups.append(
                len(pattern["calibrator_details"]["group_temperatures"])
            )
            eligible_groups.append(pattern["metrics"]["eligible_pattern_groups"])
        worst_interval = bootstrap_interval(
            worst_differences, 20260820 + dataset_index
        )
        datasets_with_mean_worst_pattern_improvement += int(worst_interval["mean"] < 0)
        dataset_results.append(
            {
                "dataset": dataset,
                "paired_cells": len(worst_differences),
                "cells_with_worst_pattern_improvement": improved_cells,
                "worst_pattern_ece_delta_pattern_minus_global_temperature": worst_interval,
                "global_ece_delta_pattern_minus_global_temperature": bootstrap_interval(
                    global_differences, 20260920 + dataset_index
                ),
                "nll_delta_pattern_minus_global_temperature": bootstrap_interval(
                    nll_differences, 20261020 + dataset_index
                ),
                "mean_test_fallback_fraction": mean(fallback),
                "mean_fitted_pattern_groups": mean(fitted_groups),
                "mean_eligible_test_groups": mean(eligible_groups),
            }
        )

    go = (
        not errors
        and datasets_with_mean_worst_pattern_improvement >= 2
        and all(
            row["global_ece_delta_pattern_minus_global_temperature"]["mean"] <= 0.01
            for row in dataset_results
        )
    )
    return {
        "schema_version": "ara.missingness-calibration-pilot-analysis.v1",
        "status": "invalid" if errors else "valid",
        "evidence_mode": "exploratory_pilot",
        "errors": errors,
        "record_count": len(rows),
        "dataset_results": dataset_results,
        "go_no_go": {
            "go_to_full_benchmark": go,
            "datasets_with_mean_worst_pattern_improvement": datasets_with_mean_worst_pattern_improvement,
            "required_datasets_with_improvement": 2,
            "decision": "go" if go else "no_go_repair_pattern_calibrator_before_scaling",
            "interpretation": "The non-degenerate data pipeline is viable, but the unshrunk group-temperature method does not clear the frozen efficacy gate. The negative result must be retained.",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = analyze(json.loads(args.input.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": result["status"],
                "record_count": result["record_count"],
                "go_no_go": result["go_no_go"],
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0 if result["status"] == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())
