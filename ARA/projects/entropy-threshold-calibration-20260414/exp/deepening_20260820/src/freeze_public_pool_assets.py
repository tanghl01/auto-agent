#!/usr/bin/env python3
"""Freeze a label-independent subset of existing public prediction pools."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd


HERE = Path(__file__).resolve().parents[1]
PROJECT = HERE.parents[1]
PREDICTIONS = PROJECT / "exp/task_02/outputs/predictions"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inspect(path: Path) -> dict:
    frame = pd.read_csv(path)
    required = {
        "row_index",
        "y_true",
        "entropy_bits",
        "class_label",
        "probability",
    }
    if not required.issubset(frame.columns):
        raise RuntimeError(f"missing columns in {path}")
    positive = frame.loc[frame["class_label"] == 1].copy()
    if len(frame) != 2 * len(positive):
        raise RuntimeError(f"expected two long-format class rows per item: {path}")
    if positive["row_index"].nunique() != len(positive):
        raise RuntimeError(f"duplicate item IDs after positive-class projection: {path}")
    return {
        "path": str(path.relative_to(PROJECT)),
        "sha256": sha256(path),
        "long_rows": len(frame),
        "pool_items": len(positive),
        "dataset": str(positive["dataset"].iloc[0]),
        "split_id": str(positive["split_id"].iloc[0]),
        "model_family": str(positive["model_family"].iloc[0]),
        "calibration_method": str(positive["calibration_method"].iloc[0]),
        "row_id_min": int(positive["row_index"].min()),
        "row_id_max": int(positive["row_index"].max()),
        "projection_rule": "Keep class_label==1; predicted label is probability>=0.5; error is predicted_label!=y_true; sort by entropy_bits ascending with row_index as deterministic tie-breaker.",
    }


def main() -> int:
    entries = []
    for dataset in ("adult_income", "default_credit_card_clients"):
        split_dirs = sorted(path for path in (PREDICTIONS / dataset).iterdir() if path.is_dir())[:10]
        if len(split_dirs) != 10:
            raise RuntimeError(f"expected ten selected split directories for {dataset}")
        for split_dir in split_dirs:
            for model in (
                "logistic_regression",
                "gradient_boosted_trees",
                "random_forest",
            ):
                path = split_dir / model / "temperature/test_predictions.csv.gz"
                entries.append(inspect(path))
    entries.append(inspect(PROJECT / "exp/task_03/temperature_test_predictions.csv.gz"))
    payload = {
        "schema_version": "ara.finite-pool-public-assets.v1",
        "frozen_on": "2026-08-20",
        "selection_rule": "Lexicographically first ten existing split IDs for each of the two tabular datasets, all three existing model families, plus the sole frozen Rotten Tomatoes DistilBERT pool. The rule does not inspect outcomes.",
        "entry_count": len(entries),
        "entries": entries,
    }
    output = HERE / "route_b_public_pool_assets_v1.json"
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "entries": len(entries), "output": str(output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
