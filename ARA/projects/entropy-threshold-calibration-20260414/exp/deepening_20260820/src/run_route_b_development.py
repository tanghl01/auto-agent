#!/usr/bin/env python3
"""Run the frozen development grid for exact finite-pool risk certification."""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.stats import binom

from finite_pool_selective import (
    ThresholdAudit,
    holm_rejections,
    select_bonferroni,
    select_fixed_sequence,
    select_holm,
)


HERE = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = HERE / "route_b_development_protocol_v2.json"


@functools.lru_cache(maxsize=None)
def binomial_unsafe_p_value(errors: int, audited: int, risk_target: float) -> float:
    if audited == 0:
        return 1.0
    return float(binom.cdf(errors, audited, risk_target))


def select_iid_binomial_holm(
    audits: list[ThresholdAudit], risk_target: float, alpha: float
) -> int | None:
    p_values = [
        binomial_unsafe_p_value(
            row.observed_errors, row.accepted_audited, risk_target
        )
        for row in audits
    ]
    rejected = holm_rejections(p_values, alpha)
    return max(rejected, key=lambda index: audits[index].accepted_pool, default=None)


def error_probabilities(profile: str, ranks: np.ndarray) -> np.ndarray:
    if profile == "smooth":
        return 0.01 + 0.18 * ranks**2
    if profile == "cliff":
        return np.where(ranks <= 0.55, 0.015, 0.22)
    if profile == "nonmonotone_pocket":
        return np.where(
            (ranks >= 0.35) & (ranks <= 0.50),
            0.24,
            np.where(ranks > 0.80, 0.05, 0.015),
        )
    raise ValueError(f"unknown profile: {profile}")


def thresholds_for_pool(pool_size: int, grid: list[float]) -> list[int]:
    return sorted({max(1, min(pool_size, math.ceil(value * pool_size))) for value in grid})


def audit_counts(
    errors: np.ndarray, sample: np.ndarray, thresholds: list[int]
) -> list[ThresholdAudit]:
    sampled = np.zeros(len(errors), dtype=np.int8)
    sampled[sample] = 1
    sampled_errors = sampled * errors
    cumulative_audited = np.cumsum(sampled)
    cumulative_errors = np.cumsum(sampled_errors)
    return [
        ThresholdAudit(
            accepted_pool=threshold,
            accepted_audited=int(cumulative_audited[threshold - 1]),
            observed_errors=int(cumulative_errors[threshold - 1]),
        )
        for threshold in thresholds
    ]


def run_cell(
    errors: np.ndarray,
    thresholds: list[int],
    audit_size: int,
    risk_target: float,
    alpha: float,
    repetitions: int,
    rng: np.random.Generator,
) -> dict:
    cumulative_errors = np.cumsum(errors)
    true_risks = {
        threshold: float(cumulative_errors[threshold - 1] / threshold)
        for threshold in thresholds
    }
    safe = [threshold for threshold in thresholds if true_risks[threshold] <= risk_target]
    oracle = max(safe, default=0)
    selectors = {
        "finite_holm": select_holm,
        "iid_binomial_holm": select_iid_binomial_holm,
        "finite_bonferroni": select_bonferroni,
        "finite_fixed_sequence": select_fixed_sequence,
    }
    selected_counts = {name: [] for name in selectors}
    unsafe = {name: 0 for name in selectors}
    for _ in range(repetitions):
        sample = rng.choice(len(errors), size=audit_size, replace=False)
        audits = audit_counts(errors, sample, thresholds)
        for name, selector in selectors.items():
            selected_index = selector(audits, risk_target, alpha)
            selected = thresholds[selected_index] if selected_index is not None else 0
            selected_counts[name].append(selected)
            unsafe[name] += bool(selected and true_risks[selected] > risk_target)
    methods = {}
    for name in selectors:
        values = np.asarray(selected_counts[name], dtype=float)
        regret = oracle - values
        methods[name] = {
            "selections": int(np.sum(values > 0)),
            "selection_rate": float(np.mean(values > 0)),
            "unsafe_selections": unsafe[name],
            "unsafe_selection_probability": unsafe[name] / repetitions,
            "mean_selected_count": float(np.mean(values)),
            "mean_selected_coverage": float(np.mean(values / len(errors))),
            "mean_coverage_regret_count": float(np.mean(regret)),
            "mean_coverage_regret": float(np.mean(regret / len(errors))),
            "selected_count_histogram": {
                str(key): value
                for key, value in sorted(Counter(map(int, values)).items())
            },
        }
    paired = np.asarray(selected_counts["finite_holm"]) - np.asarray(
        selected_counts["iid_binomial_holm"]
    )
    return {
        "oracle_selected_count": oracle,
        "oracle_coverage": oracle / len(errors),
        "true_risks": {str(key): value for key, value in true_risks.items()},
        "methods": methods,
        "finite_minus_iid_selected_count_mean": float(np.mean(paired)),
        "finite_beats_iid_fraction": float(np.mean(paired > 0)),
        "finite_ties_iid_fraction": float(np.mean(paired == 0)),
    }


def run(protocol: dict) -> dict:
    seed_sequence = np.random.SeedSequence(protocol["seed"])
    total_cells = (
        len(protocol["pool_sizes"])
        * len(protocol["audit_fractions"])
        * len(protocol["error_profiles"])
        * len(protocol["risk_targets"])
        * protocol["pool_replicates"]
    )
    child_seeds = iter(seed_sequence.spawn(total_cells * 2))
    cells = []
    for pool_size in protocol["pool_sizes"]:
        ranks = (np.arange(pool_size) + 0.5) / pool_size
        thresholds = thresholds_for_pool(
            pool_size, protocol["threshold_coverage_grid"]
        )
        for audit_fraction in protocol["audit_fractions"]:
            audit_size = int(round(pool_size * audit_fraction))
            for profile in protocol["error_profiles"]:
                probabilities = error_probabilities(profile, ranks)
                for risk_target in protocol["risk_targets"]:
                    for pool_replicate in range(protocol["pool_replicates"]):
                        pool_rng = np.random.default_rng(next(child_seeds))
                        audit_rng = np.random.default_rng(next(child_seeds))
                        errors = pool_rng.binomial(1, probabilities).astype(np.int8)
                        result = run_cell(
                            errors,
                            thresholds,
                            audit_size,
                            risk_target,
                            protocol["familywise_alpha"],
                            protocol["audit_replicates_per_pool"],
                            audit_rng,
                        )
                        cells.append(
                            {
                                "pool_size": pool_size,
                                "audit_fraction": audit_fraction,
                                "audit_size": audit_size,
                                "profile": profile,
                                "risk_target": risk_target,
                                "pool_replicate": pool_replicate,
                                "pool_error_count": int(errors.sum()),
                                "pool_error_rate": float(errors.mean()),
                                **result,
                            }
                        )
                        print(
                            f"[progress] {len(cells)}/{total_cells} "
                            f"N={pool_size} f={audit_fraction} profile={profile} "
                            f"r={risk_target} rep={pool_replicate}",
                            flush=True,
                        )
    return {
        "schema_version": "ara.finite-pool-development-result.v2",
        "status": "ok",
        "evidence_mode": "frozen_development_not_confirmatory",
        "protocol_sha256": hashlib.sha256(PROTOCOL_PATH.read_bytes()).hexdigest(),
        "cell_count": len(cells),
        "audit_runs_per_method": len(cells)
        * protocol["audit_replicates_per_pool"],
        "cells": cells,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    result = run(protocol)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "cells": result["cell_count"], "output": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
