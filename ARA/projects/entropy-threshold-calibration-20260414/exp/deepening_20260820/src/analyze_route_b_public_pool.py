#!/usr/bin/env python3
"""Apply the frozen public-pool continuation gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = HERE / "route_b_public_pool_protocol_v3.json"


def mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def analyze(result: dict, protocol: dict) -> dict:
    cells = result["cells"]
    eligible = [
        row
        for row in cells
        if row["audit_fraction"] >= 0.25 and row["oracle_selected_count"] > 0
    ]
    reductions = [
        row["methods"]["iid_binomial_holm"]["mean_coverage_regret"]
        - row["methods"]["finite_holm"]["mean_coverage_regret"]
        for row in eligible
    ]
    macro_reduction = mean(reductions)
    improved_fraction = mean([float(value > 0) for value in reductions])
    repetitions = protocol["audit_replicates_per_cell"]
    total_audits = len(cells) * repetitions
    unsafe = sum(row["methods"]["finite_holm"]["unsafe_selections"] for row in cells)
    selections = sum(row["methods"]["finite_holm"]["selections"] for row in cells)
    dataset_summary = []
    for dataset in protocol["datasets"]:
        rows = [row for row in eligible if row["dataset"] == dataset]
        dataset_reductions = [
            row["methods"]["iid_binomial_holm"]["mean_coverage_regret"]
            - row["methods"]["finite_holm"]["mean_coverage_regret"]
            for row in rows
        ]
        dataset_summary.append(
            {
                "dataset": dataset,
                "eligible_cells": len(rows),
                "macro_mean_regret_reduction": mean(dataset_reductions)
                if rows
                else None,
                "fraction_cells_improved": mean(
                    [float(value > 0) for value in dataset_reductions]
                )
                if rows
                else None,
            }
        )
    positive_datasets = sum(
        row["macro_mean_regret_reduction"] is not None
        and row["macro_mean_regret_reduction"] > 0
        for row in dataset_summary
    )
    unsafe_probability = unsafe / total_audits
    selection_rate = selections / total_audits
    gate = protocol["go_no_go"]
    conditions = {
        "material_regret_reduction": (
            macro_reduction >= gate["minimum_macro_coverage_regret_reduction"]
        ),
        "eligible_cells_improved": (
            improved_fraction >= gate["minimum_fraction_of_eligible_cells_improved"]
        ),
        "datasets_positive": (
            positive_datasets >= gate["minimum_datasets_with_positive_mean_reduction"]
        ),
        "unsafe_selection_probability": (
            unsafe_probability <= gate["maximum_pooled_unsafe_selection_probability"]
        ),
        "selection_rate": selection_rate >= gate["minimum_pooled_selection_rate"],
    }
    return {
        "schema_version": "ara.finite-pool-public-analysis.v3",
        "status": "ok",
        "decision": "go" if all(conditions.values()) else "no_go",
        "conditions": conditions,
        "eligible_cells": len(eligible),
        "macro_coverage_regret_reduction": macro_reduction,
        "fraction_eligible_cells_improved": improved_fraction,
        "positive_datasets": positive_datasets,
        "pooled_finite_holm_unsafe_selection_probability": unsafe_probability,
        "pooled_finite_holm_selection_rate": selection_rate,
        "dataset_summary": dataset_summary,
        "interpretation": (
            "The public-pool development panel clears the frozen gate; a separately registered confirmatory panel may be designed."
            if all(conditions.values())
            else "The public-pool panel does not clear the frozen gate; confirmatory evidence and manuscript claims remain locked."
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
    args.output.write_text(json.dumps(analysis, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(analysis, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
