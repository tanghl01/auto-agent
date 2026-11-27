#!/usr/bin/env python3
"""Run the frozen exploratory calibration pilot on non-degenerate masks."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.datasets import fetch_openml
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler

from mask_protocol import describe_mask, generate_mask


HERE = Path(__file__).resolve().parents[1]
PROJECT = HERE.parents[1]
OLD_DATASETS = PROJECT / "exp/task_01/datasets"
EPSILON = 1e-12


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


def load_splits(slug: str, rows: int) -> dict[str, list[int]]:
    payload = json.loads((OLD_DATASETS / slug / "splits.json").read_text(encoding="utf-8"))
    splits = {name: [int(index) for index in payload[name]] for name in ("train", "calibration", "test")}
    flattened = [index for values in splits.values() for index in values]
    if len(flattened) != len(set(flattened)) or set(flattened) != set(range(rows)):
        raise RuntimeError(f"invalid frozen split for {slug}")
    return splits


def mask_seed(config: dict, data_id: int, split_name: str, regime: str, rate: float) -> int:
    split_offset = {"train": 0, "calibration": 1, "test": 2}[split_name]
    regime_offset = config["missingness_regimes"].index(regime)
    rate_offset = config["missingness_rates"].index(rate)
    return config["seed"] + 10000 * split_offset + 1000 * regime_offset + 100 * rate_offset + data_id


def masked(values: np.ndarray, mask: np.ndarray) -> np.ndarray:
    output = values.astype(float, copy=True)
    output[mask] = np.nan
    return output


def softmax(values: np.ndarray) -> np.ndarray:
    shifted = values - np.max(values, axis=1, keepdims=True)
    exponentiated = np.exp(shifted)
    return exponentiated / exponentiated.sum(axis=1, keepdims=True)


def probability_logits(probabilities: np.ndarray) -> np.ndarray:
    values = np.clip(probabilities, EPSILON, 1.0)
    return np.log(values)


def temperature_scale(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    return softmax(probability_logits(probabilities) / temperature)


def fit_temperature(probabilities: np.ndarray, labels: np.ndarray) -> float:
    logits = probability_logits(probabilities)

    def objective(log_temperature: float) -> float:
        scaled = softmax(logits / math.exp(log_temperature))
        return float(log_loss(labels, scaled, labels=np.arange(scaled.shape[1])))

    result = minimize_scalar(objective, bounds=(-3.0, 3.0), method="bounded")
    if not result.success:
        raise RuntimeError(f"temperature optimization failed: {result.message}")
    return float(math.exp(result.x))


def isotonic_scale(
    calibration_probabilities: np.ndarray,
    calibration_labels: np.ndarray,
    test_probabilities: np.ndarray,
) -> np.ndarray:
    columns = []
    for class_index in range(calibration_probabilities.shape[1]):
        binary = (calibration_labels == class_index).astype(float)
        if len(np.unique(binary)) < 2:
            columns.append(test_probabilities[:, class_index])
            continue
        calibrator = IsotonicRegression(out_of_bounds="clip")
        calibrator.fit(calibration_probabilities[:, class_index], binary)
        columns.append(calibrator.predict(test_probabilities[:, class_index]))
    output = np.column_stack(columns)
    row_sums = output.sum(axis=1, keepdims=True)
    zero_rows = row_sums[:, 0] <= EPSILON
    output[zero_rows] = 1.0 / output.shape[1]
    row_sums = output.sum(axis=1, keepdims=True)
    return output / row_sums


def pattern_groups(mask: np.ndarray) -> list[str]:
    rows, columns = mask.shape
    boundaries = np.linspace(0, columns, 4, dtype=int)
    groups = []
    for row in mask:
        fraction = float(row.mean())
        if fraction <= 0.05:
            severity = "none_or_trace"
        elif fraction <= 0.15:
            severity = "low"
        elif fraction <= 0.30:
            severity = "medium"
        else:
            severity = "high"
        counts = np.array(
            [row[boundaries[index] : boundaries[index + 1]].sum() for index in range(3)]
        )
        total = int(counts.sum())
        if total == 0:
            location = "none"
        elif float(counts.max() / total) >= 0.60:
            location = f"block_{int(np.argmax(counts))}"
        else:
            location = "mixed"
        groups.append(f"{severity}:{location}")
    return groups


def pattern_temperature_scale(
    calibration_probabilities: np.ndarray,
    calibration_labels: np.ndarray,
    calibration_groups: list[str],
    test_probabilities: np.ndarray,
    test_groups: list[str],
    minimum_support: int,
) -> tuple[np.ndarray, dict]:
    global_temperature = fit_temperature(calibration_probabilities, calibration_labels)
    fitted = {}
    for group in sorted(set(calibration_groups)):
        indices = np.array([value == group for value in calibration_groups])
        if int(indices.sum()) < minimum_support:
            continue
        if len(np.unique(calibration_labels[indices])) < 2:
            continue
        fitted[group] = fit_temperature(
            calibration_probabilities[indices], calibration_labels[indices]
        )
    output = np.empty_like(test_probabilities)
    for group in sorted(set(test_groups)):
        indices = np.array([value == group for value in test_groups])
        output[indices] = temperature_scale(
            test_probabilities[indices], fitted.get(group, global_temperature)
        )
    return output, {
        "global_temperature": global_temperature,
        "group_temperatures": fitted,
        "test_fallback_fraction": mean(
            [float(group not in fitted) for group in test_groups]
        ),
    }


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def expected_calibration_error(
    probabilities: np.ndarray, labels: np.ndarray, bins: int = 15
) -> float:
    confidence = probabilities.max(axis=1)
    predictions = probabilities.argmax(axis=1)
    correct = predictions == labels
    edges = np.linspace(0.0, 1.0, bins + 1)
    error = 0.0
    for index in range(bins):
        if index == bins - 1:
            selected = (confidence >= edges[index]) & (confidence <= edges[index + 1])
        else:
            selected = (confidence >= edges[index]) & (confidence < edges[index + 1])
        if selected.any():
            error += float(selected.mean()) * abs(
                float(correct[selected].mean()) - float(confidence[selected].mean())
            )
    return error


def multiclass_brier(probabilities: np.ndarray, labels: np.ndarray) -> float:
    one_hot = np.eye(probabilities.shape[1])[labels]
    return float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1)))


def group_metrics(
    probabilities: np.ndarray,
    labels: np.ndarray,
    groups: list[str],
    minimum_support: int,
) -> dict:
    output = {}
    for group in sorted(set(groups)):
        selected = np.array([value == group for value in groups])
        if int(selected.sum()) < minimum_support:
            continue
        output[group] = {
            "n": int(selected.sum()),
            "ece": expected_calibration_error(probabilities[selected], labels[selected]),
            "nll": float(
                log_loss(
                    labels[selected],
                    probabilities[selected],
                    labels=np.arange(probabilities.shape[1]),
                )
            ),
            "accuracy": float(
                accuracy_score(labels[selected], probabilities[selected].argmax(axis=1))
            ),
        }
    return output


def evaluate(
    probabilities: np.ndarray,
    labels: np.ndarray,
    groups: list[str],
    minimum_support: int,
    confidence_threshold: float,
) -> dict:
    per_group = group_metrics(probabilities, labels, groups, minimum_support)
    confidence = probabilities.max(axis=1)
    accepted = confidence >= confidence_threshold
    return {
        "accuracy": float(accuracy_score(labels, probabilities.argmax(axis=1))),
        "nll": float(
            log_loss(labels, probabilities, labels=np.arange(probabilities.shape[1]))
        ),
        "brier": multiclass_brier(probabilities, labels),
        "ece": expected_calibration_error(probabilities, labels),
        "selective_risk_at_nominal_0.8_coverage": float(
            np.mean(probabilities[accepted].argmax(axis=1) != labels[accepted])
        )
        if accepted.any()
        else None,
        "realized_selective_coverage": float(accepted.mean()),
        "calibration_selected_confidence_threshold": confidence_threshold,
        "eligible_pattern_groups": len(per_group),
        "worst_pattern_ece": max(
            (row["ece"] for row in per_group.values()), default=None
        ),
        "worst_pattern_nll": max(
            (row["nll"] for row in per_group.values()), default=None
        ),
        "pattern_metrics": per_group,
    }


def build_model(name: str, seed: int):
    if name == "logistic_regression":
        return make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            StandardScaler(),
            LogisticRegression(max_iter=1000, random_state=seed),
        )
    if name == "hist_gradient_boosting":
        return make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            HistGradientBoostingClassifier(
                max_iter=150,
                learning_rate=0.08,
                l2_regularization=1.0,
                random_state=seed,
            ),
        )
    raise ValueError(f"unknown model: {name}")


def load_checkpoint(path: Path | None, evidence_mode: str) -> list[dict]:
    if not path or not path.is_file():
        return []
    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if any(record.get("evidence_mode") != evidence_mode for record in records):
        raise RuntimeError("checkpoint evidence-mode mismatch")
    return records


def run(args: argparse.Namespace) -> dict:
    config = json.loads((HERE / "pilot_config.json").read_text(encoding="utf-8"))
    selected_datasets = config["datasets"][: args.max_datasets or None]
    evidence_mode = (
        "exploratory_pilot"
        if args.max_datasets is None
        else "pipeline_smoke_not_scientific_evidence"
    )
    partial = args.output.with_suffix(".partial.jsonl") if args.output else None
    records = load_checkpoint(partial, evidence_mode)
    completed = {
        (
            row["dataset"],
            row["regime"],
            row["missingness_rate"],
            row["model"],
            row["calibrator"],
        )
        for row in records
    }
    if partial:
        partial.parent.mkdir(parents=True, exist_ok=True)

    for dataset_spec in selected_datasets:
        print(f"[dataset] {dataset_spec['slug']}", flush=True)
        bunch = fetch_openml(
            data_id=dataset_spec["openml_id"], as_frame=False, parser="auto"
        )
        features = numeric_representation(bunch.data)
        labels = LabelEncoder().fit_transform(np.asarray(bunch.target).astype(str))
        splits = load_splits(dataset_spec["slug"], len(features))
        for regime in config["missingness_regimes"]:
            for rate in config["missingness_rates"]:
                split_masks = {
                    split_name: generate_mask(
                        features[indices],
                        regime,
                        rate,
                        mask_seed(
                            config,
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
                    raise RuntimeError(
                        f"degenerate mask: {dataset_spec['slug']} {regime} {rate}"
                    )
                masked_features = {
                    split_name: masked(features[indices], split_masks[split_name])
                    for split_name, indices in splits.items()
                }
                split_labels = {
                    split_name: labels[indices] for split_name, indices in splits.items()
                }
                calibration_groups = pattern_groups(split_masks["calibration"])
                test_groups = pattern_groups(split_masks["test"])
                for model_name in config["pilot_models"]:
                    if all(
                        (
                            dataset_spec["slug"],
                            regime,
                            rate,
                            model_name,
                            calibrator,
                        )
                        in completed
                        for calibrator in config["calibrators"]
                    ):
                        continue
                    model = build_model(model_name, config["seed"])
                    model.fit(masked_features["train"], split_labels["train"])
                    calibration_probabilities = model.predict_proba(
                        masked_features["calibration"]
                    )
                    test_probabilities = model.predict_proba(masked_features["test"])
                    global_temperature = fit_temperature(
                        calibration_probabilities, split_labels["calibration"]
                    )
                    calibration_isotonic = isotonic_scale(
                        calibration_probabilities,
                        split_labels["calibration"],
                        calibration_probabilities,
                    )
                    test_isotonic = isotonic_scale(
                        calibration_probabilities,
                        split_labels["calibration"],
                        test_probabilities,
                    )
                    calibration_pattern, pattern_details = pattern_temperature_scale(
                        calibration_probabilities,
                        split_labels["calibration"],
                        calibration_groups,
                        calibration_probabilities,
                        calibration_groups,
                        config["minimum_pattern_support"],
                    )
                    test_pattern, pattern_test_details = pattern_temperature_scale(
                        calibration_probabilities,
                        split_labels["calibration"],
                        calibration_groups,
                        test_probabilities,
                        test_groups,
                        config["minimum_pattern_support"],
                    )
                    calibrated = {
                        "uncalibrated": (
                            calibration_probabilities,
                            test_probabilities,
                            {},
                        ),
                        "temperature_scaling": (
                            temperature_scale(
                                calibration_probabilities, global_temperature
                            ),
                            temperature_scale(test_probabilities, global_temperature),
                            {"global_temperature": global_temperature},
                        ),
                        "isotonic_one_vs_rest": (
                            calibration_isotonic,
                            test_isotonic,
                            {},
                        ),
                        "pattern_aware_temperature": (
                            calibration_pattern,
                            test_pattern,
                            {
                                **pattern_details,
                                "test_fallback_fraction": pattern_test_details[
                                    "test_fallback_fraction"
                                ],
                            },
                        ),
                    }
                    for calibrator, (
                        calibrated_calibration_probabilities,
                        probabilities,
                        details,
                    ) in calibrated.items():
                        key = (
                            dataset_spec["slug"],
                            regime,
                            rate,
                            model_name,
                            calibrator,
                        )
                        if key in completed:
                            continue
                        record = {
                            "dataset": dataset_spec["slug"],
                            "openml_id": dataset_spec["openml_id"],
                            "regime": regime,
                            "missingness_rate": rate,
                            "model": model_name,
                            "calibrator": calibrator,
                            "calibration_rows": len(splits["calibration"]),
                            "test_rows": len(splits["test"]),
                            "minimum_pattern_support": config[
                                "minimum_pattern_support"
                            ],
                            "calibrator_details": details,
                            "metrics": evaluate(
                                probabilities,
                                split_labels["test"],
                                test_groups,
                                config["minimum_pattern_support"],
                                float(
                                    np.quantile(
                                        calibrated_calibration_probabilities.max(axis=1),
                                        0.20,
                                    )
                                ),
                            ),
                            "evidence_mode": evidence_mode,
                        }
                        records.append(record)
                        completed.add(key)
                        if partial:
                            with partial.open("a", encoding="utf-8") as handle:
                                handle.write(
                                    json.dumps(record, ensure_ascii=False) + "\n"
                                )
                    print(
                        f"[progress] records={len(records)} "
                        f"cell={dataset_spec['slug']}:{regime}:{rate}:{model_name}",
                        flush=True,
                    )
    return {
        "schema_version": "ara.missingness-calibration-pilot-result.v1",
        "status": "ok",
        "evidence_mode": evidence_mode,
        "record_count": len(records),
        "config": config,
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
