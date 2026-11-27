#!/usr/bin/env python3
"""Apply the frozen material-gain gate to Route B development results."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = HERE / "route_b_development_protocol_v2.json"


def mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def analyze(result: dict, protocol: dict) -> dict:
    cells = result["cells"]
    high_fraction = [row for row in cells if row["audit_fraction"] >= 0.25]
    regret_reductions = [
        row["methods"]["iid_binomial_holm"]["mean_coverage_regret"]
        - row["methods"]["finite_holm"]["mean_coverage_regret"]
        for row in high_fraction
    ]
    improved = [value > 0 for value in regret_reductions]
    total_audits = len(cells) * protocol["audit_replicates_per_pool"]
    unsafe = sum(row["methods"]["finite_holm"]["unsafe_selections"] for row in cells)
    selections = sum(row["methods"]["finite_holm"]["selections"] for row in cells)
    macro_reduction = mean(regret_reductions)
    improved_fraction = mean([float(value) for value in improved])
    unsafe_probability = unsafe / total_audits
    selection_rate = selections / total_audits
    gate = protocol["go_no_go"]
    conditions = {
        "material_coverage_regret_reduction": (
            macro_reduction
            >= gate[
                "minimum_macro_coverage_regret_reduction_at_audit_fraction_ge_0.25"
            ]
        ),
        "cellwise_improvement_fraction": (
            improved_fraction
            >= gate["minimum_fraction_of_high_fraction_cells_with_lower_mean_regret"]
        ),
        "unsafe_selection_probability": (
            unsafe_probability
            <= gate["maximum_pooled_unsafe_selection_probability"]
        ),
        "selection_rate": selection_rate >= gate["minimum_pooled_selection_rate"],
    }
    grouped = []
    for audit_fraction in protocol["audit_fractions"]:
        rows = [row for row in cells if row["audit_fraction"] == audit_fraction]
        grouped.append(
            {
                "audit_fraction": audit_fraction,
                "cells": len(rows),
                "finite_holm_mean_regret": mean(
                    [row["methods"]["finite_holm"]["mean_coverage_regret"] for row in rows]
                ),
                "iid_holm_mean_regret": mean(
                    [row["methods"]["iid_binomial_holm"]["mean_coverage_regret"] for row in rows]
                ),
                "mean_regret_reduction": mean(
                    [
                        row["methods"]["iid_binomial_holm"]["mean_coverage_regret"]
                        - row["methods"]["finite_holm"]["mean_coverage_regret"]
                        for row in rows
                    ]
                ),
                "finite_holm_selection_rate": mean(
                    [row["methods"]["finite_holm"]["selection_rate"] for row in rows]
                ),
                "finite_holm_unsafe_probability": mean(
                    [
                        row["methods"]["finite_holm"]["unsafe_selection_probability"]
                        for row in rows
                    ]
                ),
            }
        )
    method_summary = {}
    for method in protocol["methods"]:
        method_summary[method] = {
            "macro_mean_coverage_regret": mean(
                [row["methods"][method]["mean_coverage_regret"] for row in cells]
            ),
            "pooled_selection_rate": (
                sum(row["methods"][method]["selections"] for row in cells)
                / total_audits
            ),
            "pooled_unsafe_selection_probability": (
                sum(row["methods"][method]["unsafe_selections"] for row in cells)
                / total_audits
            ),
        }
    gain_strata = {}
    dimensions = {
        "pool_size": protocol["pool_sizes"],
        "profile": list(protocol["error_profiles"]),
        "risk_target": protocol["risk_targets"],
    }
    for dimension, values in dimensions.items():
        rows_for_dimension = []
        for value in values:
            rows = [row for row in high_fraction if row[dimension] == value]
            reductions = [
                row["methods"]["iid_binomial_holm"]["mean_coverage_regret"]
                - row["methods"]["finite_holm"]["mean_coverage_regret"]
                for row in rows
            ]
            rows_for_dimension.append(
                {
                    dimension: value,
                    "cells": len(rows),
                    "macro_mean_regret_reduction": mean(reductions),
                    "fraction_cells_improved": mean(
                        [float(reduction > 0) for reduction in reductions]
                    ),
                }
            )
        gain_strata[dimension] = rows_for_dimension
    return {
        "schema_version": "ara.finite-pool-development-analysis.v2",
        "status": "ok",
        "decision": "go" if all(conditions.values()) else "no_go",
        "conditions": conditions,
        "macro_coverage_regret_reduction_at_audit_fraction_ge_0.25": macro_reduction,
        "fraction_of_high_fraction_cells_with_lower_mean_regret": improved_fraction,
        "pooled_finite_holm_unsafe_selection_probability": unsafe_probability,
        "pooled_finite_holm_selection_rate": selection_rate,
        "method_summary": method_summary,
        "audit_fraction_summary": grouped,
        "primary_gain_strata_at_audit_fraction_ge_0.25": gain_strata,
        "interpretation": (
            "Route B clears the frozen development gate; a separately frozen public-data benchmark may be designed."
            if all(conditions.values())
            else "Route B does not clear the frozen development gate; do not unlock a public-data or confirmatory benchmark."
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
