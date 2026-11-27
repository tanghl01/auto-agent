#!/usr/bin/env python3
"""Materialize and audit the frozen three-dataset missingness masks."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.datasets import fetch_openml

from mask_protocol import describe_mask, generate_mask


HERE = Path(__file__).resolve().parents[1]
PROJECT = HERE.parents[1]
OLD_DATASETS = PROJECT / "exp/task_01/datasets"


def numeric_representation(features: np.ndarray) -> np.ndarray:
    values = np.asarray(features)
    try:
        return values.astype(float)
    except (TypeError, ValueError):
        encoded = np.empty(values.shape, dtype=float)
        for column in range(values.shape[1]):
            labels = sorted({str(value) for value in values[:, column]})
            mapping = {label: index for index, label in enumerate(labels)}
            encoded[:, column] = [mapping[str(value)] for value in values[:, column]]
        return encoded


def indices_digest(indices: list[int]) -> str:
    array = np.asarray(sorted(indices), dtype="<i8")
    return hashlib.sha256(array.tobytes()).hexdigest()


def load_splits(slug: str, rows: int) -> dict[str, list[int]]:
    payload = json.loads((OLD_DATASETS / slug / "splits.json").read_text(encoding="utf-8"))
    splits = {name: [int(index) for index in payload[name]] for name in ("train", "calibration", "test")}
    flattened = [index for values in splits.values() for index in values]
    if len(flattened) != len(set(flattened)):
        raise RuntimeError(f"overlapping split indices for {slug}")
    if set(flattened) != set(range(rows)):
        raise RuntimeError(f"split indices do not partition all rows for {slug}")
    return splits


def run() -> dict:
    config = json.loads((HERE / "pilot_config.json").read_text(encoding="utf-8"))
    datasets = []
    all_nondegenerate = True
    for dataset_spec in config["datasets"]:
        bunch = fetch_openml(
            data_id=dataset_spec["openml_id"],
            as_frame=False,
            parser="auto",
        )
        features = numeric_representation(bunch.data)
        targets = np.asarray(bunch.target)
        splits = load_splits(dataset_spec["slug"], len(features))
        mask_cells = []
        for split_offset, (split_name, indices) in enumerate(splits.items()):
            split_features = features[indices]
            for regime_offset, regime in enumerate(config["missingness_regimes"]):
                for rate_offset, rate in enumerate(config["missingness_rates"]):
                    seed = (
                        config["seed"]
                        + 10000 * split_offset
                        + 1000 * regime_offset
                        + 100 * rate_offset
                        + dataset_spec["openml_id"]
                    )
                    descriptor = describe_mask(
                        generate_mask(split_features, regime, rate, seed)
                    )
                    all_nondegenerate = all_nondegenerate and descriptor["nondegenerate"]
                    mask_cells.append(
                        {
                            "split": split_name,
                            "regime": regime,
                            "target_missing_fraction": rate,
                            "seed": seed,
                            **descriptor,
                        }
                    )
        datasets.append(
            {
                **dataset_spec,
                "rows": int(features.shape[0]),
                "columns": int(features.shape[1]),
                "classes": int(len(np.unique(targets))),
                "split_sizes": {name: len(indices) for name, indices in splits.items()},
                "split_index_sha256": {
                    name: indices_digest(indices) for name, indices in splits.items()
                },
                "mask_cells": mask_cells,
            }
        )
    return {
        "schema_version": "ara.missingness-mask-pilot-result.v1",
        "status": "pass" if all_nondegenerate else "fail",
        "evidence_mode": "exploratory_pilot",
        "all_mask_cells_nondegenerate": all_nondegenerate,
        "dataset_count": len(datasets),
        "mask_cell_count": sum(len(row["mask_cells"]) for row in datasets),
        "datasets": datasets,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "status": result["status"],
                "dataset_count": result["dataset_count"],
                "mask_cell_count": result["mask_cell_count"],
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
