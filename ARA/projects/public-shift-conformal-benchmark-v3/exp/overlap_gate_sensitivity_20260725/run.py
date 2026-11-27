from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import platform
import tempfile
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
TASK01_METRICS = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_01"
    / "artifacts"
    / "remediation"
    / "task_01"
    / "per_shift_replicate_metrics.csv"
)
TASK02_ROOT = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_02"
    / "artifacts"
    / "remediation"
    / "task_02"
)
OVERLAP_PATH = TASK02_ROOT / "overlap_diagnostics.csv"
BASELINE_PATH = TASK02_ROOT / "baseline_metrics.csv"
SHIFT_AUDIT_PATH = (
    PROJECT_ROOT
    / "benchmark_release"
    / "public_health_shift_conformal_benchmark_v3"
    / "results"
    / "public_benchmark_shift_audit.csv"
)

ESS_FRACTIONS = (0.02, 0.05, 0.10, 0.20)
MAX_NORMALIZED_WEIGHTS = (0.02, 0.05, 0.10)
SUPPORT_MINIMA = (0.80, 0.90, 0.95)
ESS_ABSOLUTE_MINIMUM = 100.0
CURRENT_GATE = (0.10, 0.05, 0.90)
PAIR_KEYS = ["dataset", "shift", "seed"]
METRICS = (
    "coverage",
    "mean_set_size",
    "class_coverage_gap",
    "full_set_rate",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_target(path: Path) -> tuple[int, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    return descriptor, Path(name)


def atomic_json(path: Path, payload: Any) -> None:
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    materialized = list(rows)
    if not materialized:
        raise ValueError(f"Refusing to write an empty CSV: {path}")
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(materialized[0]))
            writer.writeheader()
            writer.writerows(materialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_text(path: Path, text: str) -> None:
    descriptor, temporary = atomic_target(path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def load_pair_table() -> tuple[pd.DataFrame, pd.DataFrame]:
    overlap = pd.read_csv(OVERLAP_PATH)
    baseline = pd.read_csv(BASELINE_PATH)
    weighted = baseline.loc[
        baseline["method"] == "covariate_shift_weighted",
        [*PAIR_KEYS, *METRICS],
    ].rename(columns={metric: f"weighted_{metric}" for metric in METRICS})
    source_mondrian = baseline.loc[
        baseline["method"] == "source_mondrian",
        [*PAIR_KEYS, *METRICS],
    ].rename(
        columns={metric: f"source_mondrian_{metric}" for metric in METRICS}
    )
    task01 = pd.read_csv(
        TASK01_METRICS,
        usecols=["method", *PAIR_KEYS, *METRICS],
    )
    source_split = task01.loc[
        task01["method"] == "source_split",
        [*PAIR_KEYS, *METRICS],
    ].rename(
        columns={metric: f"source_split_{metric}" for metric in METRICS}
    )
    pairs = overlap.merge(weighted, on=PAIR_KEYS, validate="one_to_one")
    pairs = pairs.merge(
        source_split, on=PAIR_KEYS, validate="one_to_one"
    )
    pairs = pairs.merge(
        source_mondrian, on=PAIR_KEYS, validate="one_to_one"
    )
    if len(pairs) != 60:
        raise RuntimeError(f"Expected 60 merged pairs, observed {len(pairs)}")
    return pairs, overlap


def gate_mask(
    pairs: pd.DataFrame,
    ess_fraction: float,
    maximum_weight: float,
    support_minimum: float,
) -> pd.Series:
    ess_required = np.maximum(
        ESS_ABSOLUTE_MINIMUM,
        ess_fraction * pairs["n_source_calibration"].to_numpy(dtype=float),
    )
    return pd.Series(
        (
            pairs["effective_sample_size"].to_numpy(dtype=float)
            >= ess_required
        )
        & (
            pairs["maximum_normalized_weight"].to_numpy(dtype=float)
            <= maximum_weight
        )
        & (
            pairs["support_fraction"].to_numpy(dtype=float)
            >= support_minimum
        ),
        index=pairs.index,
    )


def summarize_gate(
    pairs: pd.DataFrame,
    ess_fraction: float,
    maximum_weight: float,
    support_minimum: float,
) -> dict[str, Any]:
    mask = gate_mask(
        pairs, ess_fraction, maximum_weight, support_minimum
    )
    selected = pairs.loc[mask]
    row: dict[str, Any] = {
        "ess_fraction_minimum": ess_fraction,
        "ess_absolute_minimum": ESS_ABSOLUTE_MINIMUM,
        "maximum_normalized_weight_limit": maximum_weight,
        "support_fraction_minimum": support_minimum,
        "eligible_pairs": int(mask.sum()),
        "eligible_fraction": float(mask.mean()),
    }
    for dataset, count in (
        selected.groupby("dataset", observed=True).size().items()
    ):
        row[f"eligible_{dataset}"] = int(count)
    for metric in METRICS:
        row[f"weighted_{metric}_eligible_pair_mean"] = (
            float(selected[f"weighted_{metric}"].mean())
            if len(selected)
            else math.nan
        )
        for control in ("source_split", "source_mondrian"):
            difference = (
                selected[f"weighted_{metric}"]
                - selected[f"{control}_{metric}"]
            )
            row[
                f"delta_{metric}_weighted_minus_{control}"
            ] = float(difference.mean()) if len(selected) else math.nan
    return row


def write_table(rows: list[dict[str, Any]]) -> None:
    selected_settings = [
        (0.02, 0.05, 0.90),
        (0.05, 0.05, 0.90),
        (0.10, 0.05, 0.90),
        (0.20, 0.05, 0.90),
        (0.10, 0.02, 0.90),
        (0.10, 0.10, 0.90),
        (0.10, 0.05, 0.80),
        (0.10, 0.05, 0.95),
    ]
    lookup = {
        (
            float(row["ess_fraction_minimum"]),
            float(row["maximum_normalized_weight_limit"]),
            float(row["support_fraction_minimum"]),
        ): row
        for row in rows
    }
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{Projected-overlap gate sensitivity using the already "
        r"estimated three-fold logistic coarsened-feature odds. Each row "
        r"changes only the "
        r"eligibility rule; weighted and source controls are averaged on "
        r"exactly the same eligible shift--seed pairs. The prespecified "
        r"primary gate is marked by \(\dagger\).}",
        r"\label{tab:overlap-gate-sensitivity}",
        r"\begin{tabular}{rrrrrr}",
        r"\toprule",
        r"ESS frac. & Max norm. weight & Support & Eligible & "
        r"\(\Delta\) coverage & \(\Delta\) set size \\",
        r"\midrule",
    ]
    for setting in selected_settings:
        row = lookup[setting]
        marker = r"\(\dagger\)" if setting == CURRENT_GATE else ""
        lines.append(
            f"{setting[0]:.2f}{marker} & {setting[1]:.2f} & "
            f"{setting[2]:.2f} & {int(row['eligible_pairs'])}/60 & "
            f"{float(row['delta_coverage_weighted_minus_source_split']):+.3f} & "
            f"{float(row['delta_mean_set_size_weighted_minus_source_split']):+.3f} \\\\"
        )
    lines.extend(
        [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    )
    atomic_text(
        RUN_DIR / "table_overlap_gate_sensitivity.tex",
        "\n".join(lines),
    )


def main() -> int:
    pairs, overlap = load_pair_table()
    rows = [
        summarize_gate(pairs, ess, maximum_weight, support)
        for ess in ESS_FRACTIONS
        for maximum_weight in MAX_NORMALIZED_WEIGHTS
        for support in SUPPORT_MINIMA
    ]
    atomic_csv(RUN_DIR / "gate_grid_summary.csv", rows)
    seed_columns = [
        *PAIR_KEYS,
        "n_source_calibration",
        "n_target_calibration_pool",
        "n_target_test",
        "n_domain_features",
        "domain_classifier_auroc",
        "effective_sample_size",
        "ess_fraction",
        "maximum_normalized_weight",
        "support_fraction",
        "overlap_eligible",
    ]
    atomic_csv(
        RUN_DIR / "seed_level_overlap_diagnostics.csv",
        overlap[seed_columns].to_dict(orient="records"),
    )
    shift_audit = pd.read_csv(SHIFT_AUDIT_PATH)
    feature_rows = shift_audit[
        [
            "dataset",
            "shift_name",
            "drop_defining_features",
            "source_n",
            "target_n",
            "source_positive_prevalence",
            "target_positive_prevalence",
        ]
    ].to_dict(orient="records")
    atomic_csv(RUN_DIR / "shift_feature_exclusion_audit.csv", feature_rows)
    write_table(rows)

    current = next(
        row
        for row in rows
        if (
            float(row["ess_fraction_minimum"]),
            float(row["maximum_normalized_weight_limit"]),
            float(row["support_fraction_minimum"]),
        )
        == CURRENT_GATE
    )
    eligibility_counts = [int(row["eligible_pairs"]) for row in rows]
    coverage_deltas = [
        float(row["delta_coverage_weighted_minus_source_split"])
        for row in rows
        if int(row["eligible_pairs"]) > 0
    ]
    size_deltas = [
        float(row["delta_mean_set_size_weighted_minus_source_split"])
        for row in rows
        if int(row["eligible_pairs"]) > 0
    ]
    results = {
        "schema_version": "ara.public_shift.overlap_gate_sensitivity.v1",
        "status": "completed",
        "design": {
            "ess_fraction_minima": list(ESS_FRACTIONS),
            "ess_absolute_minimum": ESS_ABSOLUTE_MINIMUM,
            "maximum_normalized_weight_limits": list(
                MAX_NORMALIZED_WEIGHTS
            ),
            "support_fraction_minima": list(SUPPORT_MINIMA),
            "grid_size": len(rows),
            "current_gate": {
                "ess_fraction": CURRENT_GATE[0],
                "maximum_normalized_weight": CURRENT_GATE[1],
                "support_fraction": CURRENT_GATE[2],
            },
            "comparison_estimand": (
                "Unweighted mean over exactly the shift-seed pairs eligible "
                "under each gate; not the equal-dataset headline estimand."
            ),
            "weights": (
                "Existing three-fold cross-fitted logistic density ratios; "
                "this experiment changes eligibility only, not fitted weights."
            ),
        },
        "headline": {
            "current_gate": current,
            "eligible_pair_count_range_over_grid": [
                min(eligibility_counts),
                max(eligibility_counts),
            ],
            "paired_coverage_delta_range": [
                min(coverage_deltas),
                max(coverage_deltas),
            ],
            "paired_set_size_delta_range": [
                min(size_deltas),
                max(size_deltas),
            ],
        },
        "validation": {
            "merged_pair_count": len(pairs),
            "seed_diagnostic_count": len(overlap),
            "current_gate_reproduces_archived_eligibility": bool(
                np.array_equal(
                    gate_mask(pairs, *CURRENT_GATE).to_numpy(dtype=bool),
                    pairs["overlap_eligible"].to_numpy(dtype=bool),
                )
            ),
            "all_weighted_and_control_metrics_finite": bool(
                np.isfinite(
                    pairs[
                        [
                            f"{prefix}_{metric}"
                            for prefix in (
                                "weighted",
                                "source_split",
                                "source_mondrian",
                            )
                            for metric in METRICS
                        ]
                    ].to_numpy(dtype=float)
                ).all()
            ),
        },
        "provenance": {
            "script_sha256": sha256_file(SCRIPT_PATH),
            "overlap_sha256": sha256_file(OVERLAP_PATH),
            "baseline_sha256": sha256_file(BASELINE_PATH),
            "task01_metrics_sha256": sha256_file(TASK01_METRICS),
            "shift_audit_sha256": sha256_file(SHIFT_AUDIT_PATH),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "command": (
                "python exp/overlap_gate_sensitivity_20260725/run.py"
            ),
        },
        "outputs": [
            "gate_grid_summary.csv",
            "seed_level_overlap_diagnostics.csv",
            "shift_feature_exclusion_audit.csv",
            "table_overlap_gate_sensitivity.tex",
        ],
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(json.dumps(results["headline"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
