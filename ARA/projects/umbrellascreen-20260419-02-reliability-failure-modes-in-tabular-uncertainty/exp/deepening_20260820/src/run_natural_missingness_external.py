#!/usr/bin/env python3
"""Run the frozen one-time external evaluation on naturally missing UCI data."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler

from mask_protocol import describe_mask
from run_calibration_pilot import evaluate, pattern_groups, temperature_scale
from run_calibration_repair import apply_shrunk_temperature, fit_group_temperatures


HERE = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = HERE / "natural_missingness_external_protocol_v3.json"


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def load_dataset(spec: dict) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, dict]:
    raw = urlopen(spec["source_url"], timeout=60).read()
    actual_hash = sha256_bytes(raw)
    if actual_hash != spec["expected_sha256"]:
        raise RuntimeError(
            f"source hash mismatch for {spec['slug']}: {actual_hash}"
        )
    frame = pd.read_csv(io.BytesIO(raw))
    if len(frame) != spec["expected_rows"]:
        raise RuntimeError(
            f"row-count mismatch for {spec['slug']}: {len(frame)}"
        )
    target = frame.pop(spec["target"])
    for column in spec["drop_features"]:
        frame = frame.drop(columns=column)
    labels_text = target.astype(str)
    if spec["slug"] == "adult":
        labels_text = labels_text.str.strip().str.removesuffix(".")
    labels = LabelEncoder().fit_transform(labels_text)
    if len(np.unique(labels)) < 2:
        raise RuntimeError(f"target is degenerate for {spec['slug']}")
    mask = frame.isna().to_numpy(dtype=bool)
    metadata = {
        "source_sha256": actual_hash,
        "rows": len(frame),
        "features_after_frozen_exclusions": frame.shape[1],
        "classes": int(len(np.unique(labels))),
        "natural_missing_cells": int(mask.sum()),
        "rows_with_natural_missingness": int(mask.any(axis=1).sum()),
        "natural_missing_fraction": float(mask.mean()),
        "full_mask_diagnostics": describe_mask(mask),
        "missing_by_feature": {
            column: int(count)
            for column, count in frame.isna().sum().items()
            if int(count) > 0
        },
    }
    return frame, labels, mask, metadata


def frozen_split(labels: np.ndarray, seed: int) -> dict[str, np.ndarray]:
    indices = np.arange(len(labels))
    train_calibration, test = train_test_split(
        indices,
        test_size=0.2,
        random_state=seed,
        stratify=labels,
    )
    train, calibration = train_test_split(
        train_calibration,
        test_size=0.25,
        random_state=seed + 1,
        stratify=labels[train_calibration],
    )
    output = {
        "train": np.sort(train),
        "calibration": np.sort(calibration),
        "test": np.sort(test),
    }
    flattened = np.concatenate(list(output.values()))
    if len(flattened) != len(set(flattened)) or set(flattened) != set(indices):
        raise RuntimeError("invalid split partition")
    return output


def build_model(frame: pd.DataFrame, name: str, seed: int) -> Pipeline:
    numeric = frame.select_dtypes(include=[np.number]).columns.tolist()
    categorical = [column for column in frame.columns if column not in numeric]
    numeric_steps = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    if name == "logistic_regression":
        numeric_steps.append(("scale", StandardScaler()))
    transformers = []
    if numeric:
        transformers.append(("numeric", Pipeline(numeric_steps), numeric))
    if categorical:
        transformers.append(
            (
                "categorical",
                Pipeline(
                    [
                        (
                            "impute",
                            SimpleImputer(
                                strategy="constant", fill_value="__MISSING__"
                            ),
                        ),
                        (
                            "one_hot",
                            OneHotEncoder(
                                handle_unknown="ignore", sparse_output=False
                            ),
                        ),
                    ]
                ),
                categorical,
            )
        )
    preprocessor = ColumnTransformer(
        transformers=transformers,
        sparse_threshold=0.0,
    )
    if name == "logistic_regression":
        classifier = LogisticRegression(max_iter=1500, random_state=seed)
    elif name == "hist_gradient_boosting":
        classifier = HistGradientBoostingClassifier(
            max_iter=150,
            learning_rate=0.08,
            l2_regularization=1.0,
            random_state=seed,
        )
    else:
        raise ValueError(f"unknown model: {name}")
    return Pipeline([("preprocess", preprocessor), ("classifier", classifier)])


def group_counts(groups: list[str]) -> dict[str, int]:
    return dict(sorted(Counter(groups).items()))


def run(args: argparse.Namespace) -> dict:
    protocol_bytes = PROTOCOL_PATH.read_bytes()
    protocol = json.loads(protocol_bytes)
    selected_datasets = protocol["datasets"][: args.max_datasets or None]
    selected_seeds = protocol["splits"]["seeds"][: args.max_seeds or None]
    evidence_mode = (
        "frozen_external_validation"
        if args.max_datasets is None and args.max_seeds is None
        else "pipeline_smoke_not_scientific_evidence"
    )
    partial = args.output.with_suffix(".partial.jsonl")
    records = []
    if partial.is_file():
        records = [
            json.loads(line)
            for line in partial.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if any(row["evidence_mode"] != evidence_mode for row in records):
            raise RuntimeError("partial checkpoint evidence-mode mismatch")
    completed = {
        (row["dataset"], row["seed"], row["model"], row["method"])
        for row in records
    }
    dataset_metadata = {}
    partial.parent.mkdir(parents=True, exist_ok=True)

    for spec in selected_datasets:
        print(f"[dataset] {spec['slug']}", flush=True)
        frame, labels, full_mask, metadata = load_dataset(spec)
        dataset_metadata[spec["slug"]] = metadata
        for seed in selected_seeds:
            splits = frozen_split(labels, seed)
            split_masks = {
                name: full_mask[indices] for name, indices in splits.items()
            }
            calibration_groups = pattern_groups(split_masks["calibration"])
            test_groups = pattern_groups(split_masks["test"])
            split_diagnostics = {
                name: {
                    **describe_mask(mask),
                    "group_counts": group_counts(pattern_groups(mask)),
                }
                for name, mask in split_masks.items()
            }
            for model_name in protocol["models"]:
                methods = [
                    "uncalibrated",
                    "temperature_scaling",
                    "unshrunk_pattern_temperature",
                    protocol["method"]["selected"],
                ]
                if all(
                    (spec["slug"], seed, model_name, method) in completed
                    for method in methods
                ):
                    continue
                model = build_model(frame.iloc[splits["train"]], model_name, seed)
                model.fit(frame.iloc[splits["train"]], labels[splits["train"]])
                calibration_probabilities = model.predict_proba(
                    frame.iloc[splits["calibration"]]
                )
                test_probabilities = model.predict_proba(frame.iloc[splits["test"]])
                global_temperature, fitted = fit_group_temperatures(
                    calibration_probabilities,
                    labels[splits["calibration"]],
                    calibration_groups,
                    protocol["method"]["minimum_calibration_support_per_group"],
                )
                global_calibration = temperature_scale(
                    calibration_probabilities, global_temperature
                )
                global_test = temperature_scale(test_probabilities, global_temperature)
                unshrunk_calibration, unshrunk_calibration_details = (
                    apply_shrunk_temperature(
                        calibration_probabilities,
                        calibration_groups,
                        global_temperature,
                        fitted,
                        0,
                    )
                )
                unshrunk_test, unshrunk_test_details = apply_shrunk_temperature(
                    test_probabilities,
                    test_groups,
                    global_temperature,
                    fitted,
                    0,
                )
                selected_calibration, selected_calibration_details = (
                    apply_shrunk_temperature(
                        calibration_probabilities,
                        calibration_groups,
                        global_temperature,
                        fitted,
                        protocol["method"]["prior_effective_sample_size"],
                    )
                )
                selected_test, selected_test_details = apply_shrunk_temperature(
                    test_probabilities,
                    test_groups,
                    global_temperature,
                    fitted,
                    protocol["method"]["prior_effective_sample_size"],
                )
                fitted_noncomplete = sum(
                    group != "none_or_trace:none" for group in fitted
                )
                method_outputs = {
                    "uncalibrated": (
                        calibration_probabilities,
                        test_probabilities,
                        {},
                    ),
                    "temperature_scaling": (
                        global_calibration,
                        global_test,
                        {"global_temperature": global_temperature},
                    ),
                    "unshrunk_pattern_temperature": (
                        unshrunk_calibration,
                        unshrunk_test,
                        {
                            **unshrunk_calibration_details,
                            "test_fallback_fraction": unshrunk_test_details[
                                "fallback_fraction"
                            ],
                        },
                    ),
                    protocol["method"]["selected"]: (
                        selected_calibration,
                        selected_test,
                        {
                            **selected_calibration_details,
                            "test_fallback_fraction": selected_test_details[
                                "fallback_fraction"
                            ],
                        },
                    ),
                }
                for method, (
                    calibration_scaled,
                    test_scaled,
                    details,
                ) in method_outputs.items():
                    key = (spec["slug"], seed, model_name, method)
                    if key in completed:
                        continue
                    metrics = evaluate(
                        test_scaled,
                        labels[splits["test"]],
                        test_groups,
                        protocol["method"][
                            "minimum_calibration_support_per_group"
                        ],
                        float(np.quantile(calibration_scaled.max(axis=1), 0.20)),
                    )
                    noncomplete_test_groups = [
                        group
                        for group in metrics["pattern_metrics"]
                        if group != "none_or_trace:none"
                    ]
                    record = {
                        "dataset": spec["slug"],
                        "uci_id": spec["uci_id"],
                        "source_sha256": metadata["source_sha256"],
                        "seed": seed,
                        "model": model_name,
                        "method": method,
                        "train_rows": len(splits["train"]),
                        "calibration_rows": len(splits["calibration"]),
                        "test_rows": len(splits["test"]),
                        "split_diagnostics": split_diagnostics,
                        "fitted_noncomplete_group_count": fitted_noncomplete,
                        "eligible_noncomplete_test_groups": noncomplete_test_groups,
                        "calibrator_details": details,
                        "metrics": metrics,
                        "evidence_mode": evidence_mode,
                    }
                    records.append(record)
                    completed.add(key)
                    with partial.open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                print(
                    f"[progress] records={len(records)} "
                    f"cell={spec['slug']}:{seed}:{model_name}",
                    flush=True,
                )
    return {
        "schema_version": "ara.missingness-natural-external-result.v3",
        "status": "ok",
        "evidence_mode": evidence_mode,
        "protocol_sha256": sha256_bytes(protocol_bytes),
        "record_count": len(records),
        "dataset_metadata": dataset_metadata,
        "records": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-datasets", type=int)
    parser.add_argument("--max-seeds", type=int)
    args = parser.parse_args()
    result = run(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": result["status"],
                "evidence_mode": result["evidence_mode"],
                "record_count": result["record_count"],
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
