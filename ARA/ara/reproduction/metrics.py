"""Recompute reported metrics from tabular evidence without running experiment code."""

import csv
import math
from pathlib import Path, PurePosixPath
from typing import Any

from ara.shared_fs import file_digest


METRICS = {"accuracy", "mae", "rmse"}
VERIFIER_VERSION = "ara.metric_recomputation.v1"
METRIC_TOLERANCE = 1e-8


def dataset_split_files(project_root: Path, split: Any) -> dict[str, Path]:
    if not isinstance(split, dict) or type(split.get("seed")) is not int or split["seed"] < 0:
        raise ValueError("dataset_split requires train and test CSV paths and a nonnegative integer seed.")
    paths = {}
    root = project_root.resolve()
    for partition in ("train", "test"):
        value = split.get(partition)
        if not isinstance(value, str) or "\\" in value or ":" in value:
            raise ValueError(f"Invalid {partition} dataset path.")
        relative = PurePosixPath(value)
        if relative.is_absolute() or ".." in relative.parts or relative.suffix.lower() != ".csv":
            raise ValueError(f"The {partition} dataset must be a project-relative CSV.")
        path = root / value
        if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
            raise ValueError(f"Missing or invalid {partition} dataset: {value}")
        paths[partition] = path
    if paths["train"].resolve() == paths["test"].resolve():
        raise ValueError("Training and test datasets must be separate files.")
    return paths


def dataset_identity(project_root: Path, split: dict) -> dict:
    files = dataset_split_files(project_root, split)
    return {
        "seed": split["seed"],
        **{name: split[name] for name in files},
        "sha256": {name: file_digest(path) for name, path in files.items()},
    }


def _read_by_id(path: Path, *columns: str) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        if len(set(headers)) != len(headers) or any(name not in headers for name in ("id", *columns)):
            raise ValueError(f"{path.name} must contain columns id, {', '.join(columns)}.")
        rows = {}
        for row in reader:
            key = (row.get("id") or "").strip()
            if not key or key in rows:
                raise ValueError(f"Empty or duplicate sample ID in {path.name} at row {reader.line_num}.")
            if None in row or any(not (row.get(column) or "").strip() for column in columns):
                raise ValueError(f"Invalid evidence row {reader.line_num} in {path.name}.")
            rows[key] = row
    if not rows:
        raise ValueError(f"Dataset {path.name} is empty.")
    return rows


def _aligned_predictions(project_root: Path, split: dict, evidence: Path):
    files = dataset_split_files(project_root, split)
    train = _read_by_id(files["train"])
    test = _read_by_id(files["test"], "actual")
    if train.keys() & test.keys():
        raise ValueError("Training and test sets overlap by sample ID.")
    predictions = _read_by_id(evidence, "predicted")
    if predictions.keys() != test.keys():
        missing = len(test.keys() - predictions.keys())
        unexpected = len(predictions.keys() - test.keys())
        raise ValueError(f"Prediction coverage mismatch: {missing} missing, {unexpected} unexpected samples.")
    for key, test_row in test.items():
        prediction = predictions[key]
        actual = test_row["actual"]
        if "actual" in prediction and prediction["actual"] != actual:
            raise ValueError("Prediction evidence contains a label that disagrees with the original test set.")
        yield actual, prediction["predicted"]


def metric_checks(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        raise ValueError("metric_checks must be a list.")
    checks = []
    keys = set()
    for check in raw:
        if not isinstance(check, dict):
            raise ValueError("Each metric check must be an object.")
        key, metric, evidence = (check.get(name) for name in ("result_key", "metric", "evidence"))
        if not isinstance(key, str) or not key.strip() or key in keys:
            raise ValueError("Metric checks require unique, nonempty result_key values.")
        if not isinstance(metric, str) or metric not in METRICS:
            raise ValueError(f"Unsupported metric for {key}: {metric!r}")
        if not isinstance(evidence, str) or "\\" in evidence or ":" in evidence:
            raise ValueError(f"Invalid metric evidence path for {key}.")
        path = PurePosixPath(evidence)
        if path.is_absolute() or path.suffix.lower() != ".csv" or any(part.startswith(".") for part in path.parts):
            raise ValueError(f"Metric evidence must be a task-relative CSV: {evidence!r}")
        if evidence != path.as_posix():
            raise ValueError(f"Metric evidence path must be canonical: {evidence!r}")
        checks.append({"result_key": key, "metric": metric, "evidence": evidence})
        keys.add(key)
    return checks


def recompute_metric(evidence: Path, metric: str) -> tuple[float, int]:
    with evidence.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or any(reader.fieldnames.count(key) != 1 for key in ("actual", "predicted")):
            raise ValueError(f"{evidence.name} must have one actual and one predicted column.")
        def values():
            for row in reader:
                actual, predicted = row["actual"], row["predicted"]
                if None in row or not actual or not predicted or not actual.strip() or not predicted.strip():
                    raise ValueError(f"Invalid metric evidence row {reader.line_num} in {evidence.name}.")
                yield actual, predicted
        return _compute(values(), metric)


def _compute(values, metric: str) -> tuple[float, int]:
    if metric not in METRICS:
        raise ValueError(f"Unsupported metric: {metric!r}")
    count = 0

    def contributions():
        nonlocal count
        for actual, predicted in values:
            count += 1
            if metric == "accuracy":
                yield float(actual == predicted)
                continue
            delta = abs(float(actual) - float(predicted))
            if not math.isfinite(delta):
                raise ValueError("Nonfinite metric evidence.")
            yield delta if metric == "mae" else delta ** 2

    total = math.fsum(contributions())
    if not count or not math.isfinite(total):
        raise ValueError("No valid metric value can be computed from the supplied evidence.")
    mean = total / count
    return (math.sqrt(mean) if metric == "rmse" else mean), count


def verify_task_metrics(
    task_dir: Path, checks: list[dict[str, str]], results: dict, *,
    project_root: Path | None = None, split: dict | None = None,
) -> list[dict[str, Any]]:
    verified = []
    for check in checks:
        key = check["result_key"]
        reported = results.get(key)
        if type(reported) not in {int, float} or not math.isfinite(reported):
            raise ValueError(f"results.json must report a finite number for {key}.")
        evidence = task_dir / check["evidence"]
        if evidence.is_symlink() or not evidence.resolve().is_relative_to(task_dir.resolve()) or not evidence.is_file():
            raise ValueError(f"Missing or invalid metric evidence: {check['evidence']}")
        if split is not None and project_root is not None:
            computed, count = _compute(_aligned_predictions(project_root, split, evidence), check["metric"])
        else:
            computed, count = recompute_metric(evidence, check["metric"])
        if not math.isclose(computed, reported, rel_tol=0, abs_tol=METRIC_TOLERANCE):
            raise ValueError(f"Metric {key} disagrees with its evidence: reported {reported}, recomputed {computed}.")
        verified.append({
            **check, "reported": reported, "computed": computed, "rows": count,
            "evidence_sha256": file_digest(evidence), "verifier": VERIFIER_VERSION,
        })
    return verified
