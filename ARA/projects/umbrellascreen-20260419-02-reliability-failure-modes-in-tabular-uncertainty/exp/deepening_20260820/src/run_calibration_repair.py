#!/usr/bin/env python3
"""Evaluate the frozen partial-pooling repair after the v1 no-go result."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from sklearn.datasets import fetch_openml
from sklearn.preprocessing import LabelEncoder

from run_calibration_pilot import (
    HERE,
    build_model,
    describe_mask,
    evaluate,
    fit_temperature,
    generate_mask,
    load_splits,
    mask_seed,
    masked,
    numeric_representation,
    pattern_groups,
    temperature_scale,
)


def fit_group_temperatures(
    probabilities: np.ndarray,
    labels: np.ndarray,
    groups: list[str],
    minimum_support: int,
) -> tuple[float, dict[str, dict]]:
    global_temperature = fit_temperature(probabilities, labels)
    fitted = {}
    for group in sorted(set(groups)):
        selected = np.array([value == group for value in groups])
        support = int(selected.sum())
        if support < minimum_support or len(np.unique(labels[selected])) < 2:
            continue
        fitted[group] = {
            "support": support,
            "unshrunk_temperature": fit_temperature(
                probabilities[selected], labels[selected]
            ),
        }
    return global_temperature, fitted


def apply_shrunk_temperature(
    probabilities: np.ndarray,
    groups: list[str],
    global_temperature: float,
    fitted: dict[str, dict],
    prior_effective_sample_size: int,
) -> tuple[np.ndarray, dict]:
    output = np.empty_like(probabilities)
    fallback = 0
    temperatures = {}
    for group in sorted(set(groups)):
        selected = np.array([value == group for value in groups])
        if group not in fitted:
            temperature = global_temperature
            fallback += int(selected.sum())
        else:
            support = fitted[group]["support"]
            weight = support / (support + prior_effective_sample_size)
            temperature = math.exp(
                weight * math.log(fitted[group]["unshrunk_temperature"])
                + (1.0 - weight) * math.log(global_temperature)
            )
            temperatures[group] = {
                **fitted[group],
                "shrinkage_weight": weight,
                "shrunk_temperature": temperature,
            }
        output[selected] = temperature_scale(probabilities[selected], temperature)
    return output, {
        "global_temperature": global_temperature,
        "prior_effective_sample_size": prior_effective_sample_size,
        "group_temperatures": temperatures,
        "fallback_fraction": fallback / len(groups),
    }


def run(args: argparse.Namespace) -> dict:
    v1_config = json.loads((HERE / "pilot_config.json").read_text(encoding="utf-8"))
    repair_config = json.loads(
        (HERE / "repair_protocol_v2.json").read_text(encoding="utf-8")
    )
    selected_datasets = v1_config["datasets"][: args.max_datasets or None]
    evidence_mode = (
        "exploratory_repair"
        if args.max_datasets is None
        else "pipeline_smoke_not_scientific_evidence"
    )
    methods = ["temperature_scaling"] + [
        row["name"] for row in repair_config["new_methods"]
    ]
    strengths = {
        row["name"]: row["prior_effective_sample_size"]
        for row in repair_config["new_methods"]
    }
    partial = args.output.with_suffix(".partial.jsonl")
    records = []
    if partial.is_file():
        records = [
            json.loads(line)
            for line in partial.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if any(record.get("evidence_mode") != evidence_mode for record in records):
            raise RuntimeError("checkpoint evidence-mode mismatch")
    completed = {
        (
            row["dataset"],
            row["regime"],
            row["missingness_rate"],
            row["model"],
            row["method"],
        )
        for row in records
    }
    partial.parent.mkdir(parents=True, exist_ok=True)

    for dataset_spec in selected_datasets:
        print(f"[dataset] {dataset_spec['slug']}", flush=True)
        bunch = fetch_openml(
            data_id=dataset_spec["openml_id"], as_frame=False, parser="auto"
        )
        features = numeric_representation(bunch.data)
        labels = LabelEncoder().fit_transform(np.asarray(bunch.target).astype(str))
        splits = load_splits(dataset_spec["slug"], len(features))
        for regime in v1_config["missingness_regimes"]:
            for rate in v1_config["missingness_rates"]:
                split_masks = {
                    split_name: generate_mask(
                        features[indices],
                        regime,
                        rate,
                        mask_seed(
                            v1_config,
                            dataset_spec["openml_id"],
                            split_name,
                            regime,
                            rate,
                        ),
                    )
                    for split_name, indices in splits.items()
                }
                if not all(
                    describe_mask(value)["nondegenerate"]
                    for value in split_masks.values()
                ):
                    raise RuntimeError("v2 mask differs from the passing v1 mask")
                masked_features = {
                    split_name: masked(features[indices], split_masks[split_name])
                    for split_name, indices in splits.items()
                }
                split_labels = {
                    split_name: labels[indices] for split_name, indices in splits.items()
                }
                calibration_groups = pattern_groups(split_masks["calibration"])
                test_groups = pattern_groups(split_masks["test"])
                for model_name in v1_config["pilot_models"]:
                    if all(
                        (
                            dataset_spec["slug"],
                            regime,
                            rate,
                            model_name,
                            method,
                        )
                        in completed
                        for method in methods
                    ):
                        continue
                    model = build_model(model_name, v1_config["seed"])
                    model.fit(masked_features["train"], split_labels["train"])
                    calibration_probabilities = model.predict_proba(
                        masked_features["calibration"]
                    )
                    test_probabilities = model.predict_proba(masked_features["test"])
                    global_temperature, fitted = fit_group_temperatures(
                        calibration_probabilities,
                        split_labels["calibration"],
                        calibration_groups,
                        v1_config["minimum_pattern_support"],
                    )
                    method_probabilities = {
                        "temperature_scaling": (
                            temperature_scale(
                                calibration_probabilities, global_temperature
                            ),
                            temperature_scale(test_probabilities, global_temperature),
                            {"global_temperature": global_temperature},
                        )
                    }
                    for method, strength in strengths.items():
                        calibration_scaled, calibration_details = apply_shrunk_temperature(
                            calibration_probabilities,
                            calibration_groups,
                            global_temperature,
                            fitted,
                            strength,
                        )
                        test_scaled, test_details = apply_shrunk_temperature(
                            test_probabilities,
                            test_groups,
                            global_temperature,
                            fitted,
                            strength,
                        )
                        method_probabilities[method] = (
                            calibration_scaled,
                            test_scaled,
                            {
                                **calibration_details,
                                "test_fallback_fraction": test_details[
                                    "fallback_fraction"
                                ],
                            },
                        )
                    for method, (
                        calibration_scaled,
                        test_scaled,
                        details,
                    ) in method_probabilities.items():
                        key = (
                            dataset_spec["slug"],
                            regime,
                            rate,
                            model_name,
                            method,
                        )
                        if key in completed:
                            continue
                        threshold = float(
                            np.quantile(calibration_scaled.max(axis=1), 0.20)
                        )
                        record = {
                            "dataset": dataset_spec["slug"],
                            "openml_id": dataset_spec["openml_id"],
                            "regime": regime,
                            "missingness_rate": rate,
                            "model": model_name,
                            "method": method,
                            "calibrator_details": details,
                            "metrics": evaluate(
                                test_scaled,
                                split_labels["test"],
                                test_groups,
                                v1_config["minimum_pattern_support"],
                                threshold,
                            ),
                            "evidence_mode": evidence_mode,
                        }
                        records.append(record)
                        completed.add(key)
                        with partial.open("a", encoding="utf-8") as handle:
                            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                    print(
                        f"[progress] records={len(records)} "
                        f"cell={dataset_spec['slug']}:{regime}:{rate}:{model_name}",
                        flush=True,
                    )
    return {
        "schema_version": "ara.missingness-calibration-repair-result.v2",
        "status": "ok",
        "evidence_mode": evidence_mode,
        "record_count": len(records),
        "repair_protocol": repair_config,
        "records": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-datasets", type=int)
    args = parser.parse_args()
    result = run(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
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
