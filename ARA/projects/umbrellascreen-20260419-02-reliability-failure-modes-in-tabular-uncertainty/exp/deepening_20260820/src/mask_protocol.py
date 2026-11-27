#!/usr/bin/env python3
"""Deterministic missingness regimes and non-degeneracy diagnostics."""

from __future__ import annotations

import argparse
import json
import math

import numpy as np


def _sigmoid(values: np.ndarray) -> np.ndarray:
    positive = values >= 0
    output = np.empty_like(values, dtype=float)
    output[positive] = 1.0 / (1.0 + np.exp(-values[positive]))
    exp_values = np.exp(values[~positive])
    output[~positive] = exp_values / (1.0 + exp_values)
    return output


def _intercept_for_mean(logits: np.ndarray, target: float) -> float:
    lower, upper = -30.0, 30.0
    for _ in range(80):
        midpoint = (lower + upper) / 2.0
        if float(_sigmoid(logits + midpoint).mean()) < target:
            lower = midpoint
        else:
            upper = midpoint
    return (lower + upper) / 2.0


def generate_mask(
    features: np.ndarray, regime: str, rate: float, seed: int
) -> np.ndarray:
    """Return a boolean mask where True denotes a value to hide."""
    values = np.asarray(features, dtype=float)
    if values.ndim != 2 or min(values.shape) < 2:
        raise ValueError("features must be a two-dimensional matrix")
    if not 0.0 < rate < 0.8:
        raise ValueError("rate must lie in (0, 0.8)")
    rows, columns = values.shape
    rng = np.random.default_rng(seed)

    if regime == "mcar":
        mask = rng.random(values.shape) < rate
    elif regime == "mar":
        driver = np.nan_to_num(values[:, 0], nan=np.nanmedian(values[:, 0]))
        scale = float(np.std(driver)) or 1.0
        logits = (driver - float(np.mean(driver))) / scale
        intercept = _intercept_for_mean(logits, rate)
        row_probability = _sigmoid(logits + intercept)
        mask = rng.random(values.shape) < row_probability[:, None]
        mask[:, 0] = False
    elif regime == "structured":
        driver = np.nan_to_num(values[:, 0], nan=np.nanmedian(values[:, 0]))
        block_width = max(1, min(columns - 1, int(round(columns * 0.35))))
        row_fraction = min(0.95, rate * columns / block_width)
        selected_count = max(1, int(round(rows * row_fraction)))
        selected = np.argsort(driver)[-selected_count:]
        mask = np.zeros(values.shape, dtype=bool)
        midpoint = (selected_count + 1) // 2
        mask[selected[:midpoint], 1 : 1 + block_width] = True
        mask[selected[midpoint:], columns - block_width : columns] = True
    else:
        raise ValueError(f"unknown regime: {regime}")
    return mask


def describe_mask(mask: np.ndarray) -> dict:
    values = np.asarray(mask, dtype=bool)
    patterns, counts = np.unique(values, axis=0, return_counts=True)
    probabilities = counts / counts.sum()
    entropy = -math.fsum(float(p * math.log(p)) for p in probabilities if p > 0)
    normalized_entropy = entropy / math.log(len(counts)) if len(counts) > 1 else 0.0
    return {
        "rows": int(values.shape[0]),
        "columns": int(values.shape[1]),
        "fraction_missing": float(values.mean()),
        "unique_masks": int(patterns.shape[0]),
        "normalized_pattern_entropy": normalized_entropy,
        "largest_pattern_fraction": float(counts.max() / counts.sum()),
        "row_missing_count_variance": float(values.sum(axis=1).var()),
        "nondegenerate": bool(
            values.any()
            and patterns.shape[0] >= 2
            and normalized_entropy > 0.0
            and values.sum(axis=1).var() > 0.0
        ),
    }


def self_test(rows: int, columns: int, rate: float, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    features = rng.normal(size=(rows, columns))
    regimes = {}
    for offset, regime in enumerate(("mcar", "mar", "structured")):
        mask = generate_mask(features, regime, rate, seed + offset)
        regimes[regime] = describe_mask(mask)
    return {
        "status": "pass" if all(row["nondegenerate"] for row in regimes.values()) else "fail",
        "purpose": "pipeline_self_test_not_scientific_evidence",
        "regimes": regimes,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=600)
    parser.add_argument("--columns", type=int, default=12)
    parser.add_argument("--rate", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=20260820)
    args = parser.parse_args()
    result = self_test(args.rows, args.columns, args.rate, args.seed)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
