"""Recompute reported metrics from tabular evidence without running experiment code."""

import csv
import math
from pathlib import Path, PurePosixPath
from typing import Any

from ara.shared_fs import file_digest


METRICS = {"accuracy", "mae", "rmse"}
VERIFIER_VERSION = "ara.metric_recomputation.v1"
METRIC_TOLERANCE = 1e-8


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
        count = 0

        def contributions():
            nonlocal count
            for row in reader:
                actual, predicted = row["actual"], row["predicted"]
                if None in row or not actual or not predicted or not actual.strip() or not predicted.strip():
                    raise ValueError(f"Invalid metric evidence row {reader.line_num} in {evidence.name}.")
                count += 1
                if metric == "accuracy":
                    yield float(actual == predicted)
                    continue
                actual_value, predicted_value = float(actual), float(predicted)
                delta = abs(actual_value - predicted_value)
                if not math.isfinite(delta):
                    raise ValueError(f"Nonfinite metric evidence at row {reader.line_num} in {evidence.name}.")
                yield delta if metric == "mae" else delta ** 2

        if metric not in METRICS:
            raise ValueError(f"Unsupported metric: {metric!r}")
        total = math.fsum(contributions())
    if not count or not math.isfinite(total):
        raise ValueError(f"No valid metric value can be computed from {evidence.name}.")
    mean = total / count
    return (math.sqrt(mean) if metric == "rmse" else mean), count


def verify_task_metrics(task_dir: Path, checks: list[dict[str, str]], results: dict) -> list[dict[str, Any]]:
    verified = []
    for check in checks:
        key = check["result_key"]
        reported = results.get(key)
        if type(reported) not in {int, float} or not math.isfinite(reported):
            raise ValueError(f"results.json must report a finite number for {key}.")
        evidence = task_dir / check["evidence"]
        if evidence.is_symlink() or not evidence.resolve().is_relative_to(task_dir.resolve()) or not evidence.is_file():
            raise ValueError(f"Missing or invalid metric evidence: {check['evidence']}")
        computed, count = recompute_metric(evidence, check["metric"])
        if not math.isclose(computed, reported, rel_tol=0, abs_tol=METRIC_TOLERANCE):
            raise ValueError(f"Metric {key} disagrees with its evidence: reported {reported}, recomputed {computed}.")
        verified.append({
            **check, "reported": reported, "computed": computed, "rows": count,
            "evidence_sha256": file_digest(evidence), "verifier": VERIFIER_VERSION,
        })
    return verified
