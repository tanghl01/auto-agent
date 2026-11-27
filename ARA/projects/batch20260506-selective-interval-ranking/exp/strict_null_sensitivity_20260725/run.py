from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from scipy import __version__ as scipy_version
from scipy.stats import beta, binom


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PRIMARY_RESULTS_PATH = (
    SCRIPT_PATH.parents[1]
    / "adaptive_selection_audit_20260725"
    / "results.json"
)

TARGET_RISK = 0.10
ALPHA = 0.05
TRIALS = 500_000
BATCH_SIZE = 50_000
BASE_SEED = 20260725
FAMILY_ERROR = 0.05
TOLERANCE = 1e-12


def configurations() -> list[dict[str, Any]]:
    primary = {
        "configuration": "primary_replication",
        "factor": "primary",
        "calibration_size": 250,
        "threshold_count": 21,
        "strict_null_gap": 0.0005,
        "score_geometry": "uniform",
    }
    variants = [
        {
            **primary,
            "configuration": f"thresholds_{count}",
            "factor": "threshold_count",
            "threshold_count": count,
        }
        for count in (5, 11, 41)
    ]
    variants.extend(
        {
            **primary,
            "configuration": f"calibration_{size}",
            "factor": "calibration_size",
            "calibration_size": size,
        }
        for size in (100, 500)
    )
    variants.extend(
        {
            **primary,
            "configuration": f"gap_{gap:.4f}",
            "factor": "strict_null_gap",
            "strict_null_gap": gap,
        }
        for gap in (0.001, 0.002, 0.005)
    )
    variants.extend(
        {
            **primary,
            "configuration": f"geometry_{geometry}",
            "factor": "score_geometry",
            "score_geometry": geometry,
        }
        for geometry in (
            "high_score_heavy",
            "low_score_heavy",
            "two_tail_clusters",
        )
    )
    output = [primary]
    seen = {
        (
            primary["calibration_size"],
            primary["threshold_count"],
            primary["strict_null_gap"],
            primary["score_geometry"],
        )
    }
    for row in variants:
        key = (
            row["calibration_size"],
            row["threshold_count"],
            row["strict_null_gap"],
            row["score_geometry"],
        )
        if key not in seen:
            output.append(row)
            seen.add(key)
    return output


def score_mass(count: int, geometry: str) -> np.ndarray:
    if geometry == "uniform":
        weights = np.ones(count, dtype=np.float64)
    elif geometry == "high_score_heavy":
        weights = np.arange(1, count + 1, dtype=np.float64)
    elif geometry == "low_score_heavy":
        weights = np.arange(count, 0, -1, dtype=np.float64)
    elif geometry == "two_tail_clusters":
        position = np.linspace(-1.0, 1.0, count)
        weights = 0.20 + np.abs(position) ** 2
    else:
        raise ValueError(f"Unknown score geometry: {geometry}")
    return weights / weights.sum()


def holm_any(p_values: np.ndarray, alpha: float) -> np.ndarray:
    # Holm rejects at least one null iff min_j p_j <= alpha/M.
    return np.min(p_values, axis=1) <= alpha / p_values.shape[1] + TOLERANCE


def fixed_sequence_any(p_values: np.ndarray, alpha: float) -> np.ndarray:
    return p_values[:, -1] <= alpha + TOLERANCE


def pilot_ordered_fixed_sequence_any(
    pilot_p_values: np.ndarray,
    validation_p_values: np.ndarray,
    alpha: float,
) -> np.ndarray:
    first = np.argmin(pilot_p_values, axis=1)
    first_validation = validation_p_values[
        np.arange(len(validation_p_values)), first
    ]
    return first_validation <= alpha + TOLERANCE


def seed_for(configuration: str) -> int:
    digest = hashlib.sha256(
        f"ara.strict-null-sensitivity.v1:{configuration}:{BASE_SEED}".encode()
    ).digest()
    return int.from_bytes(digest[:8], "little") % (2**32)


def simulate(configuration: dict[str, Any]) -> dict[str, Any]:
    n = int(configuration["calibration_size"])
    count = int(configuration["threshold_count"])
    gap = float(configuration["strict_null_gap"])
    risk = TARGET_RISK + gap
    mass = score_mass(count, str(configuration["score_geometry"]))
    probabilities = np.concatenate(((1.0 - risk) * mass, risk * mass))
    rng = np.random.default_rng(seed_for(str(configuration["configuration"])))
    method_counts = {
        "uncorrected_search": 0,
        "bonferroni": 0,
        "holm": 0,
        "fixed_sequence_high_to_low": 0,
        "pilot_ordered_fixed_sequence": 0,
    }
    fixed_counts = np.zeros(count, dtype=np.int64)
    completed = 0
    while completed < TRIALS:
        current = min(BATCH_SIZE, TRIALS - completed)
        draws = rng.multinomial(n, probabilities, size=current)
        pilot_n_total = n // 2
        validation_n_total = n - pilot_n_total
        pilot_draws = rng.multinomial(
            pilot_n_total, probabilities, size=current
        )
        validation_draws = rng.multinomial(
            validation_n_total, probabilities, size=current
        )
        total_by_bin = draws[:, :count] + draws[:, count:]
        errors_by_bin = draws[:, count:]
        accepted = np.cumsum(total_by_bin[:, ::-1], axis=1)[:, ::-1]
        errors = np.cumsum(errors_by_bin[:, ::-1], axis=1)[:, ::-1]
        p_values = np.asarray(
            binom.cdf(errors, accepted, TARGET_RISK), dtype=np.float64
        )
        p_values[accepted == 0] = 1.0
        pointwise = p_values <= ALPHA + TOLERANCE
        fixed_counts += pointwise.sum(axis=0)
        method_counts["uncorrected_search"] += int(
            np.any(pointwise, axis=1).sum()
        )
        family_cutoff = ALPHA / count
        method_counts["bonferroni"] += int(
            np.any(
                p_values <= family_cutoff + TOLERANCE,
                axis=1,
            ).sum()
        )
        method_counts["holm"] += int(holm_any(p_values, ALPHA).sum())
        method_counts["fixed_sequence_high_to_low"] += int(
            fixed_sequence_any(p_values, ALPHA).sum()
        )
        pilot_total_by_bin = pilot_draws[:, :count] + pilot_draws[:, count:]
        pilot_errors_by_bin = pilot_draws[:, count:]
        pilot_accepted = np.cumsum(
            pilot_total_by_bin[:, ::-1], axis=1
        )[:, ::-1]
        pilot_errors = np.cumsum(
            pilot_errors_by_bin[:, ::-1], axis=1
        )[:, ::-1]
        validation_total_by_bin = (
            validation_draws[:, :count] + validation_draws[:, count:]
        )
        validation_errors_by_bin = validation_draws[:, count:]
        validation_accepted = np.cumsum(
            validation_total_by_bin[:, ::-1], axis=1
        )[:, ::-1]
        validation_errors = np.cumsum(
            validation_errors_by_bin[:, ::-1], axis=1
        )[:, ::-1]
        pilot_p_values = np.asarray(
            binom.cdf(pilot_errors, pilot_accepted, TARGET_RISK),
            dtype=np.float64,
        )
        validation_p_values = np.asarray(
            binom.cdf(
                validation_errors,
                validation_accepted,
                TARGET_RISK,
            ),
            dtype=np.float64,
        )
        pilot_p_values[pilot_accepted == 0] = 1.0
        validation_p_values[validation_accepted == 0] = 1.0
        method_counts["pilot_ordered_fixed_sequence"] += int(
            pilot_ordered_fixed_sequence_any(
                pilot_p_values,
                validation_p_values,
                ALPHA,
            ).sum()
        )
        completed += current
    return {
        **configuration,
        "true_risk_for_every_threshold": risk,
        "trials": TRIALS,
        "seed": seed_for(str(configuration["configuration"])),
        "minimum_score_bin_mass": float(mass.min()),
        "maximum_score_bin_mass": float(mass.max()),
        "pilot_size": n // 2,
        "validation_size": n - n // 2,
        "method_counts": method_counts,
        "fixed_counts": fixed_counts.tolist(),
    }


def simultaneous_interval(
    successes: int, trials: int, family_size: int
) -> tuple[float, float]:
    tail = FAMILY_ERROR / (2.0 * family_size)
    lower = (
        0.0
        if successes == 0
        else float(beta.ppf(tail, successes, trials - successes + 1))
    )
    upper = (
        1.0
        if successes == trials
        else float(beta.ppf(1.0 - tail, successes + 1, trials - successes))
    )
    return lower, upper


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_target(path: Path) -> tuple[int, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    return tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )


def atomic_json(path: Path, payload: Any) -> None:
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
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
        raise ValueError("Refusing to write an empty sensitivity table")
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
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


def atomic_text(path: Path, value: str) -> None:
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_table(rows: list[dict[str, Any]]) -> None:
    uncorrected = [
        row for row in rows if row["method"] == "uncorrected_search"
    ]
    labels = {
        "primary_replication": "Primary replication",
        "thresholds_5": r"\(M=5\)",
        "thresholds_11": r"\(M=11\)",
        "thresholds_41": r"\(M=41\)",
        "calibration_100": r"\(n=100\)",
        "calibration_500": r"\(n=500\)",
        "gap_0.0010": r"gap \(=.001\)",
        "gap_0.0020": r"gap \(=.002\)",
        "gap_0.0050": r"gap \(=.005\)",
        "geometry_high_score_heavy": "High-score heavy",
        "geometry_low_score_heavy": "Low-score heavy",
        "geometry_two_tail_clusters": "Two-tail clusters",
    }
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{One-factor sensitivity of the strict-null construction. "
        r"Every nested threshold remains unsafe.  Intervals are simultaneous "
        r"over every procedure and fixed-threshold record in the full grid.}",
        r"\label{tab:strict-null-sensitivity}",
        r"\begin{tabular}{lrrrrr}",
        r"\toprule",
        r"Variant & \(n\) & \(M\) & risk gap & Search failure & Simultaneous 95\% interval \\",
        r"\midrule",
    ]
    for row in uncorrected:
        lines.append(
            f"{labels[str(row['configuration'])]} & "
            f"{int(row['calibration_size'])} & "
            f"{int(row['threshold_count'])} & "
            f"{float(row['strict_null_gap']):.4f} & "
            f"{float(row['failure_probability']):.4f} & "
            f"[{float(row['simultaneous_cp95_lower']):.4f}, "
            f"{float(row['simultaneous_cp95_upper']):.4f}] \\\\"
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table*}",
            "",
        ]
    )
    atomic_text(
        RUN_DIR / "table_strict_null_sensitivity.tex", "\n".join(lines)
    )


def main() -> int:
    started = time.time()
    simulations: list[dict[str, Any]] = []
    configs = configurations()
    for index, configuration in enumerate(configs, start=1):
        print(
            f"[{index:02d}/{len(configs)}] "
            f"{configuration['configuration']}",
            flush=True,
        )
        simulations.append(simulate(configuration))
    family_size = sum(
        len(simulation["method_counts"]) + len(simulation["fixed_counts"])
        for simulation in simulations
    )
    rows: list[dict[str, Any]] = []
    for simulation in simulations:
        shared = {
            key: value
            for key, value in simulation.items()
            if key not in {"method_counts", "fixed_counts"}
        }
        fixed_probabilities = [
            count / TRIALS for count in simulation["fixed_counts"]
        ]
        for method, count in simulation["method_counts"].items():
            lower, upper = simultaneous_interval(
                int(count), TRIALS, family_size
            )
            rows.append(
                {
                    **shared,
                    "record_type": "adaptive_procedure",
                    "method": method,
                    "threshold_index": "",
                    "failure_count": count,
                    "failure_probability": count / TRIALS,
                    "simultaneous_cp95_lower": lower,
                    "simultaneous_cp95_upper": upper,
                    "maximum_fixed_threshold_failure_probability": max(
                        fixed_probabilities
                    ),
                }
            )
        for threshold_index, count in enumerate(
            simulation["fixed_counts"]
        ):
            lower, upper = simultaneous_interval(
                int(count), TRIALS, family_size
            )
            rows.append(
                {
                    **shared,
                    "record_type": "fixed_threshold",
                    "method": "pointwise_clopper_pearson",
                    "threshold_index": threshold_index,
                    "failure_count": count,
                    "failure_probability": count / TRIALS,
                    "simultaneous_cp95_lower": lower,
                    "simultaneous_cp95_upper": upper,
                    "maximum_fixed_threshold_failure_probability": max(
                        fixed_probabilities
                    ),
                }
            )
    adaptive_rows = [
        row for row in rows if row["record_type"] == "adaptive_procedure"
    ]
    search_rows = [
        row for row in adaptive_rows if row["method"] == "uncorrected_search"
    ]
    fixed_rows = [
        row for row in rows if row["record_type"] == "fixed_threshold"
    ]
    corrected_rows = [
        row
        for row in adaptive_rows
        if row["method"] in {
            "bonferroni",
            "holm",
            "fixed_sequence_high_to_low",
            "pilot_ordered_fixed_sequence",
        }
    ]
    primary_archive = json.loads(PRIMARY_RESULTS_PATH.read_text())
    primary_probability = float(
        primary_archive["counterexample"][
            "uncorrected_search_failure_probability"
        ]
    )
    replication_probability = next(
        float(row["failure_probability"])
        for row in search_rows
        if row["configuration"] == "primary_replication"
    )
    validation = {
        "configuration_count": len(configs),
        "all_nested_thresholds_strictly_unsafe": all(
            row["true_risk_for_every_threshold"] > TARGET_RISK
            for row in rows
        ),
        "all_fixed_threshold_simultaneous_ucls_below_alpha": all(
            float(row["simultaneous_cp95_upper"]) < ALPHA
            for row in fixed_rows
        ),
        "all_corrected_procedure_simultaneous_ucls_below_alpha": all(
            float(row["simultaneous_cp95_upper"]) < ALPHA
            for row in corrected_rows
        ),
        "holm_and_bonferroni_family_events_identical": all(
            next(
                row["failure_count"]
                for row in adaptive_rows
                if row["configuration"] == configuration["configuration"]
                and row["method"] == "holm"
            )
            == next(
                row["failure_count"]
                for row in adaptive_rows
                if row["configuration"] == configuration["configuration"]
                and row["method"] == "bonferroni"
            )
            for configuration in configs
        ),
        "primary_replication_agrees_with_2m_archive_within_0_003": abs(
            replication_probability - primary_probability
        )
        <= 0.003,
    }
    results = {
        "schema_version": "ara.strict-null-sensitivity.v1",
        "status": "completed" if all(validation.values()) else "failed",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "design": {
            "target_risk": TARGET_RISK,
            "alpha": ALPHA,
            "trials_per_configuration": TRIALS,
            "configuration_count": len(configs),
            "simultaneous_interval_family_size": family_size,
            "score_error_independence": True,
            "one_factor_changes_from_primary": True,
            "pilot_ordering_rule": (
                "ascending exact-binomial p-value on an independent half; "
                "fixed-sequence testing on the other half"
            ),
        },
        "search_summary": {
            "minimum_failure_probability": min(
                float(row["failure_probability"]) for row in search_rows
            ),
            "maximum_failure_probability": max(
                float(row["failure_probability"]) for row in search_rows
            ),
            "configurations_with_simultaneous_lower_above_alpha": sum(
                float(row["simultaneous_cp95_lower"]) > ALPHA
                for row in search_rows
            ),
            "configuration_count": len(search_rows),
        },
        "corrected_summary": {
            method: {
                "maximum_failure_probability": max(
                    float(row["failure_probability"])
                    for row in corrected_rows
                    if row["method"] == method
                ),
                "maximum_simultaneous_upper": max(
                    float(row["simultaneous_cp95_upper"])
                    for row in corrected_rows
                    if row["method"] == method
                ),
            }
            for method in sorted(
                {str(row["method"]) for row in corrected_rows}
            )
        },
        "validation": validation,
        "primary_replication": {
            "sensitivity_probability": replication_probability,
            "two_million_trial_archive_probability": primary_probability,
            "absolute_difference": abs(
                replication_probability - primary_probability
            ),
        },
        "provenance": {
            "primary_results_path": str(PRIMARY_RESULTS_PATH),
            "primary_results_sha256": sha256_file(PRIMARY_RESULTS_PATH),
            "script_sha256": sha256_file(SCRIPT_PATH),
            "numpy": np.__version__,
            "scipy": scipy_version,
            "runtime_seconds": time.time() - started,
            "command": (
                "python exp/strict_null_sensitivity_20260725/run.py"
            ),
        },
        "outputs": [
            "strict_null_sensitivity.csv",
            "table_strict_null_sensitivity.tex",
        ],
    }
    atomic_csv(RUN_DIR / "strict_null_sensitivity.csv", rows)
    write_table(rows)
    atomic_json(RUN_DIR / "results.json", results)
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0 if results["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
