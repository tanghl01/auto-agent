#!/usr/bin/env python3
"""Select at most one v2 shrinkage repair and apply the frozen gate."""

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
            row["method"],
        )
        for row in rows
    }
    errors = []
    if payload.get("status") != "ok":
        errors.append("run status is not ok")
    if payload.get("evidence_mode") != "exploratory_repair":
        errors.append("run is not labeled exploratory_repair")
    if len(rows) != EXPECTED_RECORDS:
        errors.append(f"expected {EXPECTED_RECORDS} records, found {len(rows)}")
    if len(keys) != len(rows):
        errors.append("duplicate repair keys")
    indexed = {
        (
            row["dataset"],
            row["regime"],
            row["missingness_rate"],
            row["model"],
            row["method"],
        ): row
        for row in rows
    }
    methods = sorted(
        {row["method"] for row in rows if row["method"] != "temperature_scaling"}
    )
    datasets = sorted({row["dataset"] for row in rows})
    method_results = []
    for method_index, method in enumerate(methods):
        dataset_results = []
        all_worst_differences = []
        for dataset_index, dataset in enumerate(datasets):
            worst_differences = []
            global_differences = []
            nll_differences = []
            for key, candidate in indexed.items():
                if key[0] != dataset or key[4] != method:
                    continue
                baseline = indexed[
                    (key[0], key[1], key[2], key[3], "temperature_scaling")
                ]
                worst_differences.append(
                    candidate["metrics"]["worst_pattern_ece"]
                    - baseline["metrics"]["worst_pattern_ece"]
                )
                global_differences.append(
                    candidate["metrics"]["ece"] - baseline["metrics"]["ece"]
                )
                nll_differences.append(
                    candidate["metrics"]["nll"] - baseline["metrics"]["nll"]
                )
            all_worst_differences.extend(worst_differences)
            dataset_results.append(
                {
                    "dataset": dataset,
                    "worst_pattern_ece_delta": bootstrap_interval(
                        worst_differences,
                        20260820 + 100 * method_index + dataset_index,
                    ),
                    "global_ece_delta": bootstrap_interval(
                        global_differences,
                        20261820 + 100 * method_index + dataset_index,
                    ),
                    "nll_delta": bootstrap_interval(
                        nll_differences,
                        20262820 + 100 * method_index + dataset_index,
                    ),
                    "improved_cells": sum(value < 0 for value in worst_differences),
                    "paired_cells": len(worst_differences),
                }
            )
        method_results.append(
            {
                "method": method,
                "pooled_mean_worst_pattern_ece_delta": mean(all_worst_differences),
                "dataset_results": dataset_results,
            }
        )
    selected = min(
        method_results, key=lambda row: row["pooled_mean_worst_pattern_ece_delta"]
    )
    improved_datasets = sum(
        row["worst_pattern_ece_delta"]["mean"] < 0
        for row in selected["dataset_results"]
    )
    global_safe = all(
        row["global_ece_delta"]["mean"] <= 0.01
        for row in selected["dataset_results"]
    )
    nll_safe = all(
        row["nll_delta"]["mean"] <= 0.02 for row in selected["dataset_results"]
    )
    gate_pass = not errors and improved_datasets >= 2 and global_safe and nll_safe
    return {
        "schema_version": "ara.missingness-calibration-repair-analysis.v2",
        "status": "invalid" if errors else "valid",
        "evidence_mode": "exploratory_repair",
        "errors": errors,
        "record_count": len(rows),
        "method_results": method_results,
        "selection": {
            "selected_method": selected["method"] if gate_pass else None,
            "gate_pass": gate_pass,
            "datasets_with_mean_worst_pattern_improvement": improved_datasets,
            "global_ece_safety_pass": global_safe,
            "nll_safety_pass": nll_safe,
            "interpretation": "The selected repair is eligible only for a frozen evaluation on new datasets. Pilot-set improvements are not confirmatory evidence.",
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
                "selection": result["selection"],
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0 if result["status"] == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())
