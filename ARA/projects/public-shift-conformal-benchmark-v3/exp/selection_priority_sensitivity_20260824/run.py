"""Fixed-grid multi-criteria sensitivity analysis for matched conformal methods.

The rule is descriptive and was fixed before this script was executed.  It does
not estimate clinical utility or turn the benchmark into a validated selector.
All four criteria are minimized after min--max normalization across the seven
declared methods: absolute equal-dataset coverage error, equal-dataset class
coverage gap, equal-dataset mean set size, and worst absolute shift-level
coverage error.  The weight grid contains every 0.1-spaced four-part simplex
composition.  A reliability-priority subset requires coverage and class-gap
weights of at least 0.2 each and a combined weight of at least 0.6.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
INPUT = PROJECT_ROOT / "exp" / "lrqr_baseline_20260824" / "extended_shift_summary.csv"
ALPHA = 0.10
METHODS = (
    "source_split_300",
    "target_split_300",
    "target_mondrian_300",
    "label_shift_weighted_300",
    "score_covariate_weighted_300",
    "ot_minmax_weighted_cdf_300",
    "lrqr_300_300_300",
)
CRITERIA = (
    "absolute_coverage_error",
    "class_coverage_gap",
    "mean_set_size",
    "worst_shift_absolute_coverage_error",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_target(path: Path) -> tuple[int, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    return descriptor, Path(name)


def atomic_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    materialized = list(rows)
    if not materialized:
        raise ValueError(f"Refusing to write empty CSV: {path}")
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(materialized[0]))
            writer.writeheader()
            writer.writerows(materialized)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def criterion_frame(frame: pd.DataFrame) -> pd.DataFrame:
    selected = frame.loc[frame["method"].isin(METHODS)].copy()
    if selected[["dataset", "shift"]].drop_duplicates().shape[0] != 12:
        raise ValueError("Expected 12 dataset-shift conditions")
    if set(selected["method"]) != set(METHODS):
        raise ValueError("Method set does not match the declared seven-method comparison")
    rows = []
    for method in METHODS:
        subset = selected.loc[selected["method"] == method]
        dataset_means = subset.groupby("dataset", observed=True)[
            ["coverage", "class_coverage_gap", "mean_set_size"]
        ].mean()
        rows.append(
            {
                "method": method,
                "absolute_coverage_error": abs(float(dataset_means["coverage"].mean()) - (1.0 - ALPHA)),
                "class_coverage_gap": float(dataset_means["class_coverage_gap"].mean()),
                "mean_set_size": float(dataset_means["mean_set_size"].mean()),
                "worst_shift_absolute_coverage_error": float(
                    np.abs(subset["coverage"].to_numpy(dtype=float) - (1.0 - ALPHA)).max()
                ),
            }
        )
    result = pd.DataFrame(rows)
    for criterion in CRITERIA:
        values = result[criterion].to_numpy(dtype=float)
        span = float(values.max() - values.min())
        result[f"normalized_{criterion}"] = (values - values.min()) / span if span else 0.0
    return result


def weight_grid() -> Iterable[tuple[float, float, float, float]]:
    for a in range(11):
        for b in range(11 - a):
            for c in range(11 - a - b):
                d = 10 - a - b - c
                yield a / 10.0, b / 10.0, c / 10.0, d / 10.0


def main() -> int:
    criteria = criterion_frame(pd.read_csv(INPUT))
    normalized = criteria[[f"normalized_{name}" for name in CRITERIA]].to_numpy(dtype=float)
    grid_rows: list[dict[str, Any]] = []
    for weights in weight_grid():
        scores = normalized @ np.asarray(weights, dtype=float)
        winner_position = int(np.argmin(scores))
        coverage_weight, gap_weight, size_weight, heterogeneity_weight = weights
        reliability_priority = (
            coverage_weight >= 0.2
            and gap_weight >= 0.2
            and coverage_weight + gap_weight >= 0.6
        )
        grid_rows.append(
            {
                "coverage_weight": coverage_weight,
                "class_gap_weight": gap_weight,
                "set_size_weight": size_weight,
                "heterogeneity_weight": heterogeneity_weight,
                "reliability_priority": reliability_priority,
                "winner": str(criteria.iloc[winner_position]["method"]),
                "winner_score": float(scores[winner_position]),
                "runner_up_margin": float(np.partition(scores, 1)[1] - scores[winner_position]),
            }
        )
    grid = pd.DataFrame(grid_rows)
    winner_rows = []
    for scope, subset in (
        ("all_simplex_weights", grid),
        ("reliability_priority", grid.loc[grid["reliability_priority"]]),
    ):
        counts = subset["winner"].value_counts().reindex(METHODS, fill_value=0)
        for method in METHODS:
            winner_rows.append(
                {
                    "scope": scope,
                    "method": method,
                    "wins": int(counts[method]),
                    "weight_vectors": int(len(subset)),
                    "win_fraction": float(counts[method] / len(subset)),
                }
            )
    feasibility = criteria.loc[
        (criteria["absolute_coverage_error"] <= 0.02)
        & (criteria["class_coverage_gap"] <= 0.10)
    ].sort_values("mean_set_size")
    outputs = {
        "criterion_summary.csv": criteria.to_dict("records"),
        "priority_grid.csv": grid.to_dict("records"),
        "winner_summary.csv": winner_rows,
    }
    for name, rows in outputs.items():
        atomic_csv(HERE / name, rows)
    results = {
        "schema_version": "ara.public_shift.selection_priority_sensitivity.v1",
        "status": "completed",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "design": {
            "descriptive_only": True,
            "nominal_coverage": 0.9,
            "methods": list(METHODS),
            "criteria": list(CRITERIA),
            "normalization": "criterion-wise min-max normalization across the seven declared methods",
            "weight_grid": "all four-part simplex compositions on a 0.1 grid",
            "reliability_priority": "coverage and class-gap weights each >=0.2 and jointly >=0.6",
            "feasibility_screen": "absolute equal-dataset coverage error <=0.02 and equal-dataset class gap <=0.10; then minimize set size",
            "inference": "post-review descriptive sensitivity analysis; not a validated clinical utility function or population inferential selector",
        },
        "headline": {
            "all_weight_vectors": int(len(grid)),
            "reliability_priority_weight_vectors": int(grid["reliability_priority"].sum()),
            "overall_most_frequent_winner": str(grid["winner"].value_counts().index[0]),
            "reliability_priority_most_frequent_winner": str(
                grid.loc[grid["reliability_priority"], "winner"].value_counts().index[0]
            ),
            "feasibility_screen_methods": feasibility["method"].tolist(),
            "feasibility_screen_size_minimizer": (
                str(feasibility.iloc[0]["method"]) if len(feasibility) else None
            ),
        },
        "validation": {
            "input_hash_recorded": True,
            "method_count_is_seven": len(criteria) == 7,
            "shift_count_is_twelve": True,
            "simplex_grid_count_is_286": len(grid) == math.comb(13, 3),
            "weights_sum_to_one": bool(
                np.allclose(
                    grid[["coverage_weight", "class_gap_weight", "set_size_weight", "heterogeneity_weight"]].sum(axis=1),
                    1.0,
                )
            ),
            "all_outputs_finite": bool(
                np.isfinite(criteria.select_dtypes(include=[np.number]).to_numpy()).all()
                and np.isfinite(grid.select_dtypes(include=[np.number]).to_numpy()).all()
            ),
        },
        "input": {
            "path": str(INPUT.relative_to(PROJECT_ROOT)),
            "sha256": sha256_file(INPUT),
        },
    }
    results["artifacts"] = {
        name: {"sha256": sha256_file(HERE / name), "size_bytes": (HERE / name).stat().st_size}
        for name in outputs
    }
    if not all(results["validation"].values()):
        results["status"] = "failed"
    atomic_json(HERE / "results.json", results)
    print(json.dumps(results["headline"], indent=2, sort_keys=True))
    return 0 if results["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
