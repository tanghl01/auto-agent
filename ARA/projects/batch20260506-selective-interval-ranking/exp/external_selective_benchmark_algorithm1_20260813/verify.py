from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta, binom


RUN_DIR = Path(__file__).resolve().parent
RISK_TARGET = 0.10
DELTA = 0.05


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def upper_lookup(maximum_n: int, error_level: float) -> np.ndarray:
    values = np.ones((maximum_n + 1, maximum_n + 1), dtype=float)
    for n in range(1, maximum_n + 1):
        for k in range(n):
            values[n, k] = beta.ppf(1.0 - error_level, k + 1, n - k)
    return values


def reconstruct_fixed(confidence, errors, thresholds):
    accepted = confidence[:, :, None] >= thresholds[None, None, :]
    n = accepted.sum(axis=1).astype(np.int16)
    k = (accepted & errors[:, :, None].astype(bool)).sum(axis=1).astype(np.int16)
    family = len(thresholds)
    bounds = upper_lookup(confidence.shape[1], DELTA / family)[n, k]
    feasible = (n > 0) & (bounds <= RISK_TARGET)
    bonf_has = feasible.any(axis=1)
    bonf_index = np.argmax(feasible, axis=1)
    p = np.asarray(binom.cdf(k, n, RISK_TARGET), dtype=float)
    p[n == 0] = 1.0
    order = np.argsort(p, axis=1, kind="stable")
    ordered = np.take_along_axis(p, order, axis=1)
    passes = ordered <= (DELTA / np.arange(family, 0, -1))[None, :]
    prefix = np.cumprod(passes.astype(np.uint8), axis=1).astype(bool)
    rejected = np.zeros_like(prefix)
    np.put_along_axis(rejected, order, prefix, axis=1)
    holm_has = rejected.any(axis=1)
    holm_index = np.argmax(rejected, axis=1)
    rows = np.arange(len(confidence))
    return {
        "bonferroni_clopper_pearson": {
            "deployed": bonf_has,
            "index": bonf_index,
            "threshold": thresholds[bonf_index],
            "bound": bounds[rows, bonf_index],
            "p": p[rows, bonf_index],
            "n": n[rows, bonf_index],
            "k": k[rows, bonf_index],
            "cost": np.full(len(confidence), family),
        },
        "holm_exact_binomial": {
            "deployed": holm_has,
            "index": holm_index,
            "threshold": thresholds[holm_index],
            "bound": np.ones(len(confidence)),
            "p": p[rows, holm_index],
            "n": n[rows, holm_index],
            "k": k[rows, holm_index],
            "cost": np.full(len(confidence), family),
        },
    }


def reconstruct_sgr(confidence, errors):
    """Reconstruct Algorithm 1 in complementary descending-rank coordinates."""

    trials, m = confidence.shape
    steps = int(math.ceil(math.log2(m)))
    bounds = upper_lookup(m, DELTA / steps)
    order = np.argsort(-confidence, axis=1, kind="stable")
    sorted_confidence = np.take_along_axis(confidence, order, axis=1)
    rank_low = np.ones(trials, dtype=np.int16)
    rank_high = np.full(trials, m, dtype=np.int16)
    rows = np.arange(trials)
    visited = np.zeros((trials, steps), dtype=np.float32)
    final_rank = np.zeros(trials, dtype=np.int16)
    final_bound = np.ones(trials)
    final_n = np.zeros(trials, dtype=np.int16)
    final_k = np.zeros(trials, dtype=np.int16)
    for step in range(steps):
        # Complementing the producer's ascending position changes ceil to
        # floor. Feasibility expands the accepted rank; infeasibility shrinks
        # it. This branch implementation is not imported from the producer.
        rank = (rank_low + rank_high) // 2
        threshold = sorted_confidence[rows, rank - 1]
        accepted = confidence >= threshold[:, None]
        n = accepted.sum(axis=1).astype(np.int16)
        k = (accepted & errors.astype(bool)).sum(axis=1).astype(np.int16)
        bound = bounds[n, k]
        feasible = bound < RISK_TARGET
        visited[:, step] = threshold
        final_rank = rank
        final_bound = bound
        final_n = n
        final_k = k
        rank_low = np.where(feasible, rank, rank_low)
        rank_high = np.where(feasible, rank_high, rank)
    return {
        "deployed": final_bound < RISK_TARGET,
        "threshold": visited[:, -1],
        "ascending_position": m - final_rank + 1,
        "bound": final_bound,
        "p": np.asarray(binom.cdf(final_k, final_n, RISK_TARGET), dtype=float),
        "n": final_n,
        "k": final_k,
        "cost": np.asarray([len(np.unique(row)) for row in visited]),
    }


def abstract_rank_path(m: int, maximum_feasible_rank: int) -> list[int]:
    low = 1
    high = m
    output: list[int] = []
    for _ in range(math.ceil(math.log2(m))):
        rank = (low + high) // 2
        output.append(rank)
        if rank <= maximum_feasible_rank:
            low = rank
        else:
            high = rank
    return output


def geometry_regressions() -> dict[str, bool]:
    return {
        "all_feasible_path": abstract_rank_path(8, 8) == [4, 6, 7],
        "all_infeasible_path": abstract_rank_path(8, 0) == [4, 2, 1],
        "mixed_boundary_path": abstract_rank_path(8, 5) == [4, 6, 5],
        "complementary_positions": [8 - rank + 1 for rank in (4, 6, 5)]
        == [5, 3, 4],
    }


def test_metrics(confidence, errors, threshold, deployed):
    if not deployed:
        return 0, 0, 0.0, 0.0, False
    mask = confidence >= threshold
    n = int(mask.sum())
    k = int(errors[mask].sum())
    risk = k / n if n else 0.0
    coverage = n / len(confidence)
    return n, k, risk, coverage, risk > RISK_TARGET


def main() -> int:
    results = json.loads((RUN_DIR / "results.json").read_text())
    trials = pd.read_parquet(RUN_DIR / "external_trial_metrics.parquet")
    with np.load(RUN_DIR / "external_score_tensors.npz", allow_pickle=False) as tensor:
        datasets = tensor["cell_dataset"].astype(str)
        models = tensor["cell_model"].astype(str)
        scores = tensor["cell_score"].astype(str)
        sizes = tensor["calibration_sizes"].astype(int)
        draws = tensor["draw_confidence"]
        draw_errors = tensor["draw_error"]
        test_values = tensor["test_confidence"]
        test_errors = tensor["test_error"]
        test_lengths = tensor["test_length"].astype(int)
        thresholds_all = tensor["fixed_thresholds"]
        threshold_counts = tensor["fixed_threshold_count"].astype(int)

    mismatch = {
        "missing_rows": 0,
        "deployed": 0,
        "threshold": 0,
        "ascending_position": 0,
        "bound": 0,
        "p_value": 0,
        "calibration_count": 0,
        "testing_cost": 0,
        "test_count": 0,
        "test_metric": 0,
        "test_violation": 0,
    }
    for cell in range(len(datasets)):
        test_n = test_lengths[cell]
        test_confidence = test_values[cell, :test_n]
        test_error = test_errors[cell, :test_n]
        thresholds = thresholds_all[cell, : threshold_counts[cell]]
        for size_position, size in enumerate(sizes):
            confidence = draws[cell, size_position, :, :size]
            errors = draw_errors[cell, size_position, :, :size]
            methods = reconstruct_fixed(confidence, errors, thresholds)
            methods["sample_induced_sgr"] = reconstruct_sgr(confidence, errors)
            for method, expected in methods.items():
                selected = trials.loc[
                    (trials["cell_position"] == cell)
                    & (trials["calibration_size"] == size)
                    & (trials["method"] == method)
                ].sort_values("replicate")
                if len(selected) != len(confidence):
                    mismatch["missing_rows"] += abs(len(selected) - len(confidence))
                    continue
                for replicate, row in enumerate(selected.itertuples(index=False)):
                    deployed = bool(expected["deployed"][replicate])
                    threshold = float(expected["threshold"][replicate])
                    if bool(row.deployed) != deployed:
                        mismatch["deployed"] += 1
                    if not np.isclose(row.selected_threshold, threshold, rtol=0, atol=1e-7):
                        mismatch["threshold"] += 1
                    expected_position = (
                        int(expected["ascending_position"][replicate])
                        if method == "sample_induced_sgr"
                        else -1
                    )
                    if row.search_final_ascending_position != expected_position:
                        mismatch["ascending_position"] += 1
                    if not np.isclose(
                        row.calibration_bound,
                        expected["bound"][replicate],
                        rtol=0,
                        atol=1e-12,
                    ):
                        mismatch["bound"] += 1
                    if not np.isclose(
                        row.calibration_p_value,
                        expected["p"][replicate],
                        rtol=0,
                        atol=1e-12,
                    ):
                        mismatch["p_value"] += 1
                    if (
                        row.calibration_accepted_n != expected["n"][replicate]
                        or row.calibration_error_n != expected["k"][replicate]
                    ):
                        mismatch["calibration_count"] += 1
                    if row.hypotheses_or_unique_visits != expected["cost"][replicate]:
                        mismatch["testing_cost"] += 1
                    n, k, risk, coverage, violation = test_metrics(
                        test_confidence, test_error, threshold, deployed
                    )
                    if row.test_accepted_n != n or row.test_error_n != k:
                        mismatch["test_count"] += 1
                    if not (
                        np.isclose(row.test_risk, risk, rtol=0, atol=1e-14)
                        and np.isclose(row.test_coverage, coverage, rtol=0, atol=1e-14)
                    ):
                        mismatch["test_metric"] += 1
                    if bool(row.test_risk_exceeds_target) != violation:
                        mismatch["test_violation"] += 1

    regenerated = (
        trials.assign(
            deployed_test_risk=trials["test_risk"].where(
                trials["deployed"], np.nan
            )
        )
        .groupby(
            ["dataset", "model", "score", "calibration_size", "method"],
            observed=True,
            sort=False,
        )
        .agg(
            trials=("replicate", "size"),
            deployment_probability=("deployed", "mean"),
            empirical_test_violation_probability=("test_risk_exceeds_target", "mean"),
            mean_test_coverage=("test_coverage", "mean"),
            mean_test_risk_with_abstention_zero=("test_risk", "mean"),
            mean_test_risk_among_deployments=("deployed_test_risk", "mean"),
            mean_hypotheses_or_unique_visits=("hypotheses_or_unique_visits", "mean"),
        )
        .reset_index()
    )
    saved_summary = pd.read_csv(RUN_DIR / "external_cell_summary.csv")
    key = ["dataset", "model", "score", "calibration_size", "method"]
    merged = regenerated.merge(saved_summary, on=key, suffixes=("_new", "_saved"))
    summary_difference = 0.0
    for column in (
        "deployment_probability",
        "empirical_test_violation_probability",
        "mean_test_coverage",
        "mean_test_risk_with_abstention_zero",
        "mean_test_risk_among_deployments",
        "mean_hypotheses_or_unique_visits",
    ):
        summary_difference = max(
            summary_difference,
            float(np.max(np.abs(merged[f"{column}_new"] - merged[f"{column}_saved"]))),
        )
    artifact_hashes_match = all(
        sha256_file(RUN_DIR / record["path"]) == record["sha256"]
        for record in results["artifacts"].values()
    )
    regressions = geometry_regressions()
    passed = (
        artifact_hashes_match
        and all(regressions.values())
        and sum(mismatch.values()) == 0
        and len(merged) == 162
        and summary_difference < 1.0e-14
    )
    receipt = {
        "schema_version": "ara.external_selective_benchmark_algorithm1.validation.v2",
        "status": "pass" if passed else "fail",
        "verifier_sha256": sha256_file(Path(__file__).resolve()),
        "checks": {
            "artifact_hashes_match": artifact_hashes_match,
            "geometry_regressions": regressions,
            "mismatches": mismatch,
            "summary_rows": len(merged),
            "maximum_summary_absolute_difference": summary_difference,
        },
        "independence": "all selections and test metrics reconstructed from stored derived confidence/error tensors in a complementary descending-rank coordinate without importing producer functions or retraining models",
    }
    (RUN_DIR / "validation_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
