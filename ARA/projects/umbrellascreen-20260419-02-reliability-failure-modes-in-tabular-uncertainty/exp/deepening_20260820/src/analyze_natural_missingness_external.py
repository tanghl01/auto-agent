#!/usr/bin/env python3
"""Apply the frozen go/no-go rule to natural-missingness external results."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = HERE / "natural_missingness_external_protocol_v3.json"


def mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def macro_dataset_mean(rows: list[dict], key: str) -> float:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["dataset"]].append(row[key])
    return mean([mean(values) for values in grouped.values()])


def analyze(result: dict, protocol: dict) -> dict:
    selected_name = protocol["method"]["selected"]
    indexed = {
        (row["dataset"], row["seed"], row["model"], row["method"]): row
        for row in result["records"]
    }
    comparisons = []
    for key, selected in indexed.items():
        dataset, seed, model, method = key
        if method != selected_name:
            continue
        global_row = indexed[(dataset, seed, model, "temperature_scaling")]
        identifiable = bool(
            selected["fitted_noncomplete_group_count"] > 0
            and selected["eligible_noncomplete_test_groups"]
        )
        comparisons.append(
            {
                "dataset": dataset,
                "seed": seed,
                "model": model,
                "identifiable": identifiable,
                "worst_pattern_ece_delta": (
                    selected["metrics"]["worst_pattern_ece"]
                    - global_row["metrics"]["worst_pattern_ece"]
                ),
                "global_ece_delta": (
                    selected["metrics"]["ece"] - global_row["metrics"]["ece"]
                ),
                "nll_delta": (
                    selected["metrics"]["nll"] - global_row["metrics"]["nll"]
                ),
                "brier_delta": (
                    selected["metrics"]["brier"]
                    - global_row["metrics"]["brier"]
                ),
                "selected_fallback_fraction": selected["calibrator_details"].get(
                    "test_fallback_fraction"
                ),
            }
        )
    identifiable = [row for row in comparisons if row["identifiable"]]
    by_dataset = defaultdict(list)
    for row in identifiable:
        by_dataset[row["dataset"]].append(row)
    dataset_summaries = []
    for dataset, rows in sorted(by_dataset.items()):
        dataset_summaries.append(
            {
                "dataset": dataset,
                "identifiable_cells": len(rows),
                "mean_worst_pattern_ece_delta": mean(
                    [row["worst_pattern_ece_delta"] for row in rows]
                ),
                "mean_global_ece_delta": mean(
                    [row["global_ece_delta"] for row in rows]
                ),
                "mean_nll_delta": mean([row["nll_delta"] for row in rows]),
                "mean_brier_delta": mean([row["brier_delta"] for row in rows]),
            }
        )
    gate = protocol["go_no_go"]
    identifiable_dataset_count = len(dataset_summaries)
    primary_delta = (
        mean([row["mean_worst_pattern_ece_delta"] for row in dataset_summaries])
        if dataset_summaries
        else None
    )
    improved_count = sum(
        row["mean_worst_pattern_ece_delta"] < 0 for row in dataset_summaries
    )
    improved_fraction = (
        improved_count / identifiable_dataset_count
        if identifiable_dataset_count
        else 0.0
    )
    global_ece_delta = macro_dataset_mean(comparisons, "global_ece_delta")
    nll_delta = macro_dataset_mean(comparisons, "nll_delta")
    conditions = {
        "minimum_identifiable_datasets": (
            identifiable_dataset_count >= gate["minimum_identifiable_datasets"]
        ),
        "practically_relevant_primary_improvement": bool(
            primary_delta is not None
            and primary_delta
            <= -gate[
                "minimum_practically_relevant_worst_pattern_ece_improvement"
            ]
        ),
        "dataset_improvement_fraction": (
            improved_fraction
            >= gate[
                "minimum_fraction_of_identifiable_datasets_with_mean_improvement"
            ]
        ),
        "global_ece_noninferiority": (
            global_ece_delta <= gate["global_ece_noninferiority_tolerance"]
        ),
        "nll_noninferiority": (
            nll_delta <= gate["nll_noninferiority_tolerance"]
        ),
    }
    decision = "go" if all(conditions.values()) else "no_go"
    return {
        "schema_version": "ara.missingness-natural-external-analysis.v3",
        "status": "ok",
        "evidence_mode": result["evidence_mode"],
        "decision": decision,
        "conditions": conditions,
        "identifiable_dataset_count": identifiable_dataset_count,
        "identifiable_datasets": sorted(by_dataset),
        "datasets_with_mean_improvement": improved_count,
        "fraction_of_identifiable_datasets_with_mean_improvement": improved_fraction,
        "macro_mean_worst_pattern_ece_delta": primary_delta,
        "macro_mean_global_ece_delta": global_ece_delta,
        "macro_mean_nll_delta": nll_delta,
        "dataset_summaries": dataset_summaries,
        "comparisons": comparisons,
        "interpretation": (
            "The frozen selected method passed every predeclared condition."
            if decision == "go"
            else "The frozen selected method did not pass every predeclared condition; method-superiority claims remain prohibited."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result_bytes = args.input.read_bytes()
    result = json.loads(result_bytes)
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    analysis = analyze(result, protocol)
    analysis["result_sha256"] = hashlib.sha256(result_bytes).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "decision": analysis["decision"],
                "identifiable_datasets": analysis["identifiable_datasets"],
                "primary_delta": analysis["macro_mean_worst_pattern_ece_delta"],
                "conditions": analysis["conditions"],
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
