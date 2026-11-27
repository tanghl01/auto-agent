#!/usr/bin/env python3
"""Evaluate exact finite-pool certification on frozen public prediction pools."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binom, hypergeom


HERE = Path(__file__).resolve().parents[1]
PROJECT = HERE.parents[1]
PROTOCOL_PATH = HERE / "route_b_public_pool_protocol_v3.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_pool(entry: dict) -> tuple[np.ndarray, np.ndarray]:
    path = PROJECT / entry["path"]
    if sha256(path) != entry["sha256"]:
        raise RuntimeError(f"artifact hash mismatch: {path}")
    frame = pd.read_csv(path)
    frame = frame.loc[frame["class_label"] == 1].copy()
    if len(frame) != entry["pool_items"] or frame["row_index"].nunique() != len(frame):
        raise RuntimeError(f"invalid positive-class projection: {path}")
    frame = frame.sort_values(["entropy_bits", "row_index"], kind="mergesort")
    probabilities = frame["probability"].to_numpy(dtype=float)
    labels = frame["y_true"].to_numpy(dtype=int)
    errors = ((probabilities >= 0.5).astype(int) != labels).astype(np.int8)
    scores = frame["entropy_bits"].to_numpy(dtype=float)
    return errors, scores


def tie_closed_thresholds(scores: np.ndarray, grid: list[float]) -> list[int]:
    thresholds = []
    for fraction in grid:
        nominal = max(1, min(len(scores), math.ceil(fraction * len(scores))))
        boundary = scores[nominal - 1]
        closed = int(np.searchsorted(scores, boundary, side="right"))
        thresholds.append(closed)
    return sorted(set(thresholds))


def holm_selected_counts(p_values: np.ndarray, thresholds: np.ndarray, alpha: float) -> np.ndarray:
    output = np.zeros(len(p_values), dtype=int)
    for row_index, row in enumerate(p_values):
        order = np.lexsort((np.arange(len(row)), row))
        rejected = []
        for rank, index in enumerate(order):
            if row[index] < alpha / (len(row) - rank):
                rejected.append(index)
            else:
                break
        if rejected:
            output[row_index] = int(np.max(thresholds[rejected]))
    return output


def summarize_selected(
    selected: np.ndarray,
    true_risks: dict[int, float],
    oracle: int,
    pool_size: int,
    risk_target: float,
) -> dict:
    unsafe = sum(
        bool(value and true_risks[int(value)] > risk_target)
        for value in selected
    )
    regrets = oracle - selected
    return {
        "selections": int(np.sum(selected > 0)),
        "selection_rate": float(np.mean(selected > 0)),
        "unsafe_selections": unsafe,
        "unsafe_selection_probability": unsafe / len(selected),
        "mean_selected_count": float(np.mean(selected)),
        "mean_selected_coverage": float(np.mean(selected / pool_size)),
        "mean_coverage_regret_count": float(np.mean(regrets)),
        "mean_coverage_regret": float(np.mean(regrets / pool_size)),
        "selected_count_histogram": {
            str(key): value
            for key, value in sorted(Counter(map(int, selected)).items())
        },
    }


def run_cell_vectorized(
    errors: np.ndarray,
    thresholds_list: list[int],
    audit_size: int,
    risk_target: float,
    alpha: float,
    repetitions: int,
    rng: np.random.Generator,
) -> dict:
    thresholds = np.asarray(thresholds_list, dtype=int)
    cumulative_errors = np.cumsum(errors)
    true_risk_array = cumulative_errors[thresholds - 1] / thresholds
    true_risks = {
        int(threshold): float(risk)
        for threshold, risk in zip(thresholds, true_risk_array, strict=True)
    }
    safe = thresholds[true_risk_array <= risk_target]
    oracle = int(np.max(safe)) if len(safe) else 0

    accepted_audited = np.zeros((repetitions, len(thresholds)), dtype=int)
    observed_errors = np.zeros_like(accepted_audited)
    for repetition in range(repetitions):
        sample = rng.choice(len(errors), size=audit_size, replace=False)
        sampled = np.zeros(len(errors), dtype=np.int8)
        sampled[sample] = 1
        accepted_audited[repetition] = np.cumsum(sampled)[thresholds - 1]
        observed_errors[repetition] = np.cumsum(sampled * errors)[thresholds - 1]

    pool_matrix = np.broadcast_to(thresholds, accepted_audited.shape)
    first_unsafe = np.broadcast_to(
        np.floor(risk_target * thresholds).astype(int) + 1,
        accepted_audited.shape,
    )
    feasible_min = np.maximum(first_unsafe, observed_errors)
    feasible_max = pool_matrix - (accepted_audited - observed_errors)
    finite_p = np.zeros_like(accepted_audited, dtype=float)
    feasible = feasible_min <= feasible_max
    finite_p[feasible] = hypergeom.cdf(
        observed_errors[feasible],
        pool_matrix[feasible],
        feasible_min[feasible],
        accepted_audited[feasible],
    )
    iid_p = binom.cdf(observed_errors, accepted_audited, risk_target)

    selections = {
        "finite_holm": holm_selected_counts(finite_p, thresholds, alpha),
        "iid_binomial_holm": holm_selected_counts(iid_p, thresholds, alpha),
    }
    bonferroni_mask = finite_p < alpha / len(thresholds)
    selections["finite_bonferroni"] = np.max(
        np.where(bonferroni_mask, thresholds[None, :], 0), axis=1
    )
    fixed = np.zeros(repetitions, dtype=int)
    for repetition, row in enumerate(finite_p < alpha):
        first_failure = int(np.argmax(~row)) if not np.all(row) else len(row)
        if first_failure > 0:
            fixed[repetition] = thresholds[first_failure - 1]
    selections["finite_fixed_sequence"] = fixed

    methods = {
        name: summarize_selected(
            values, true_risks, oracle, len(errors), risk_target
        )
        for name, values in selections.items()
    }
    paired = selections["finite_holm"] - selections["iid_binomial_holm"]
    return {
        "oracle_selected_count": oracle,
        "oracle_coverage": oracle / len(errors),
        "true_risks": {str(key): value for key, value in true_risks.items()},
        "methods": methods,
        "finite_minus_iid_selected_count_mean": float(np.mean(paired)),
        "finite_beats_iid_fraction": float(np.mean(paired > 0)),
        "finite_ties_iid_fraction": float(np.mean(paired == 0)),
    }


def run(protocol: dict, assets: dict) -> dict:
    total_cells = (
        len(assets["entries"])
        * len(protocol["audit_fractions"])
        * len(protocol["risk_targets"])
    )
    seeds = iter(np.random.SeedSequence(protocol["seed"]).spawn(total_cells))
    cells = []
    for pool_index, entry in enumerate(assets["entries"]):
        errors, scores = load_pool(entry)
        thresholds = tie_closed_thresholds(
            scores, protocol["threshold_coverage_grid"]
        )
        for audit_fraction in protocol["audit_fractions"]:
            audit_size = int(round(len(errors) * audit_fraction))
            for risk_target in protocol["risk_targets"]:
                rng = np.random.default_rng(next(seeds))
                result = run_cell_vectorized(
                    errors,
                    thresholds,
                    audit_size,
                    risk_target,
                    protocol["familywise_alpha"],
                    protocol["audit_replicates_per_cell"],
                    rng,
                )
                cells.append(
                    {
                        "pool_index": pool_index,
                        "dataset": entry["dataset"],
                        "split_id": entry["split_id"],
                        "model_family": entry["model_family"],
                        "artifact_sha256": entry["sha256"],
                        "pool_size": len(errors),
                        "pool_error_count": int(errors.sum()),
                        "pool_error_rate": float(errors.mean()),
                        "threshold_count_after_tie_closure": len(thresholds),
                        "audit_fraction": audit_fraction,
                        "audit_size": audit_size,
                        "risk_target": risk_target,
                        **result,
                    }
                )
                print(
                    f"[progress] {len(cells)}/{total_cells} "
                    f"dataset={entry['dataset']} split={entry['split_id']} "
                    f"model={entry['model_family']} f={audit_fraction} r={risk_target}",
                    flush=True,
                )
    return {
        "schema_version": "ara.finite-pool-public-result.v3",
        "status": "ok",
        "evidence_mode": "frozen_public_development_not_confirmatory",
        "protocol_sha256": hashlib.sha256(PROTOCOL_PATH.read_bytes()).hexdigest(),
        "asset_manifest_sha256": hashlib.sha256(
            (HERE / protocol["asset_manifest"]).read_bytes()
        ).hexdigest(),
        "cell_count": len(cells),
        "audit_runs_per_method": len(cells)
        * protocol["audit_replicates_per_cell"],
        "cells": cells,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    asset_path = HERE / protocol["asset_manifest"]
    if hashlib.sha256(asset_path.read_bytes()).hexdigest() != protocol["asset_manifest_sha256"]:
        raise RuntimeError("asset manifest hash mismatch")
    assets = json.loads(asset_path.read_text(encoding="utf-8"))
    result = run(protocol, assets)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "cells": result["cell_count"], "output": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
