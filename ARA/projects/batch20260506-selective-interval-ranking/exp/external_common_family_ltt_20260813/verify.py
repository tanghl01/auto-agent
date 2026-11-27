from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta, binom


RUN_DIR = Path(__file__).resolve().parent
SOURCE_DIR = RUN_DIR.parent / "external_selective_benchmark_algorithm1_20260813"
SOURCE_TENSOR = SOURCE_DIR / "external_score_tensors.npz"
SOURCE_TRIALS = SOURCE_DIR / "external_trial_metrics.parquet"
RISK_TARGET = 0.10
DELTA = 0.05
METHODS = (
    "bonferroni_clopper_pearson",
    "holm_exact_binomial",
    "fixed_sequence_high_to_low",
    "pilot_ordered_fixed_sequence",
    "sgr_fixed_grid_empirical",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def counts(confidence, errors, thresholds):
    n = np.zeros((len(confidence), len(thresholds)), dtype=np.int16)
    k = np.zeros_like(n)
    for column, threshold in enumerate(thresholds):
        mask = confidence >= threshold
        n[:, column] = mask.sum(axis=1)
        k[:, column] = (mask & errors.astype(bool)).sum(axis=1)
    return n, k


def exact_p(n, k):
    output = np.ones(n.shape, dtype=float)
    positive = n > 0
    output[positive] = binom.cdf(k[positive], n[positive], RISK_TARGET)
    return output


def upper_bound(n: int, k: int, error_level: float) -> float:
    if n <= 0 or k >= n:
        return 1.0
    return float(beta.ppf(1.0 - error_level, k + 1, n - k))


def first_rejected(rejected):
    deployed = rejected.any(axis=1)
    index = np.argmax(rejected, axis=1).astype(np.int16)
    return deployed, index


def stopped_cost(passes):
    output = np.full(len(passes), passes.shape[1], dtype=np.int16)
    for row in range(len(passes)):
        failed = np.flatnonzero(~passes[row])
        if len(failed):
            output[row] = int(failed[0] + 1)
    return output


def reconstruct_fixed(confidence, errors, thresholds):
    trials, m = confidence.shape
    family = len(thresholds)
    row = np.arange(trials)
    n, k = counts(confidence, errors, thresholds)
    p = exact_p(n, k)

    bonf_rejected = (n > 0) & (p <= DELTA / family)
    bonf_deployed, bonf_index = first_rejected(bonf_rejected)

    holm_order = np.argsort(p, axis=1, kind="stable")
    holm_ordered_p = np.take_along_axis(p, holm_order, axis=1)
    holm_pass = holm_ordered_p <= (DELTA / np.arange(family, 0, -1))[None, :]
    holm_prefix = np.logical_and.accumulate(holm_pass, axis=1)
    holm_rejected = np.zeros_like(holm_prefix)
    np.put_along_axis(holm_rejected, holm_order, holm_prefix, axis=1)
    holm_deployed, holm_index = first_rejected(holm_rejected)

    fixed_order = np.arange(family - 1, -1, -1)
    fixed_ordered_p = p[:, fixed_order]
    fixed_pass = fixed_ordered_p <= DELTA
    fixed_prefix = np.logical_and.accumulate(fixed_pass, axis=1)
    fixed_rejected = np.zeros_like(fixed_prefix)
    fixed_rejected[:, fixed_order] = fixed_prefix
    fixed_deployed, fixed_index = first_rejected(fixed_rejected)

    pilot_size = m // 2
    pilot_n, pilot_k = counts(
        confidence[:, :pilot_size], errors[:, :pilot_size], thresholds
    )
    validation_n, validation_k = counts(
        confidence[:, pilot_size:], errors[:, pilot_size:], thresholds
    )
    pilot_p = exact_p(pilot_n, pilot_k)
    validation_p = exact_p(validation_n, validation_k)
    pilot_order = np.argsort(pilot_p, axis=1, kind="stable")
    pilot_ordered_p = np.take_along_axis(validation_p, pilot_order, axis=1)
    pilot_pass = pilot_ordered_p <= DELTA
    pilot_prefix = np.logical_and.accumulate(pilot_pass, axis=1)
    pilot_rejected = np.zeros_like(pilot_prefix)
    np.put_along_axis(pilot_rejected, pilot_order, pilot_prefix, axis=1)
    pilot_deployed, pilot_index = first_rejected(pilot_rejected)

    def bounds(index, current_n, current_k, level):
        return np.asarray(
            [
                upper_bound(
                    int(current_n[i, index[i]]),
                    int(current_k[i, index[i]]),
                    level,
                )
                for i in range(trials)
            ]
        )

    return {
        "bonferroni_clopper_pearson": {
            "deployed": bonf_deployed,
            "index": bonf_index,
            "bound": bounds(bonf_index, n, k, DELTA / family),
            "p": p[row, bonf_index],
            "n": n[row, bonf_index],
            "k": k[row, bonf_index],
            "cost": np.full(trials, family),
            "pilot_first": np.full(trials, -1),
        },
        "holm_exact_binomial": {
            "deployed": holm_deployed,
            "index": holm_index,
            "bound": np.ones(trials),
            "p": p[row, holm_index],
            "n": n[row, holm_index],
            "k": k[row, holm_index],
            "cost": np.full(trials, family),
            "pilot_first": np.full(trials, -1),
        },
        "fixed_sequence_high_to_low": {
            "deployed": fixed_deployed,
            "index": fixed_index,
            "bound": bounds(fixed_index, n, k, DELTA),
            "p": p[row, fixed_index],
            "n": n[row, fixed_index],
            "k": k[row, fixed_index],
            "cost": stopped_cost(fixed_pass),
            "pilot_first": np.full(trials, -1),
        },
        "pilot_ordered_fixed_sequence": {
            "deployed": pilot_deployed,
            "index": pilot_index,
            "bound": bounds(pilot_index, validation_n, validation_k, DELTA),
            "p": validation_p[row, pilot_index],
            "n": validation_n[row, pilot_index],
            "k": validation_k[row, pilot_index],
            "cost": stopped_cost(pilot_pass),
            "pilot_first": pilot_order[:, 0],
        },
    }


def reconstruct_grid_sgr(confidence, errors, thresholds):
    """Use complementary descending rank and p-value feasibility."""

    trials, m = confidence.shape
    family = len(thresholds)
    steps = max(1, int(math.ceil(math.log2(family))))
    n, k = counts(confidence, errors, thresholds)
    p = exact_p(n, k)
    rank_low = np.ones(trials, dtype=np.int16)
    rank_high = np.full(trials, family, dtype=np.int16)
    final_index = np.zeros(trials, dtype=np.int16)
    visited = np.zeros((trials, steps), dtype=np.int16)
    rows = np.arange(trials)
    for step in range(steps):
        rank = (rank_low + rank_high) // 2
        index = family - rank
        feasible = p[rows, index] < DELTA / steps
        visited[:, step] = index
        final_index = index
        rank_low = np.where(feasible, rank, rank_low)
        rank_high = np.where(feasible, rank_high, rank)
    final_n = n[rows, final_index]
    final_k = k[rows, final_index]
    final_bound = np.asarray(
        [
            upper_bound(int(final_n[i]), int(final_k[i]), DELTA / steps)
            for i in range(trials)
        ]
    )
    return {
        "deployed": p[rows, final_index] < DELTA / steps,
        "index": final_index,
        "bound": final_bound,
        "p": p[rows, final_index],
        "n": final_n,
        "k": final_k,
        "cost": np.asarray([len(np.unique(path)) for path in visited]),
        "pilot_first": np.full(trials, -1),
    }


def abstract_producer_path(family, largest_infeasible_index):
    lower, upper = 0, family - 1
    output = []
    for _ in range(max(1, math.ceil(math.log2(family)))):
        index = (lower + upper + 1) // 2
        output.append(index)
        if index > largest_infeasible_index:
            upper = index
        else:
            lower = index
    return output


def abstract_complement_path(family, largest_infeasible_index):
    low, high = 1, family
    output = []
    for _ in range(max(1, math.ceil(math.log2(family)))):
        rank = (low + high) // 2
        index = family - rank
        output.append(index)
        if index > largest_infeasible_index:
            low = rank
        else:
            high = rank
    return output


def evaluate(confidence, errors, threshold, deployed):
    if not deployed:
        return 0, 0, 0.0, 0.0, False
    mask = confidence >= threshold
    n = int(mask.sum())
    k = int(errors[mask].sum())
    risk = k / n if n else 0.0
    return n, k, risk, n / len(confidence), risk > RISK_TARGET


def main() -> int:
    results = json.loads((RUN_DIR / "results.json").read_text())
    trials = pd.read_parquet(RUN_DIR / "common_family_trial_metrics.parquet")
    with np.load(SOURCE_TENSOR, allow_pickle=False) as tensor:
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
        "index": 0,
        "threshold": 0,
        "bound": 0,
        "p_value": 0,
        "calibration_count": 0,
        "testing_cost": 0,
        "pilot_order": 0,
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
            methods["sgr_fixed_grid_empirical"] = reconstruct_grid_sgr(
                confidence, errors, thresholds
            )
            for method in METHODS:
                expected = methods[method]
                selected = trials.loc[
                    (trials["cell_position"] == cell)
                    & (trials["calibration_size"] == size)
                    & (trials["method"] == method)
                ].sort_values("replicate")
                if len(selected) != len(confidence):
                    mismatch["missing_rows"] += abs(len(selected) - len(confidence))
                    continue
                for replicate, observed in enumerate(selected.itertuples(index=False)):
                    deployed = bool(expected["deployed"][replicate])
                    index = int(expected["index"][replicate])
                    threshold = float(thresholds[index])
                    if bool(observed.deployed) != deployed:
                        mismatch["deployed"] += 1
                    if observed.selected_threshold_index != index:
                        mismatch["index"] += 1
                    if not np.isclose(
                        observed.selected_threshold, threshold, rtol=0, atol=1e-7
                    ):
                        mismatch["threshold"] += 1
                    if not np.isclose(
                        observed.calibration_bound,
                        expected["bound"][replicate],
                        rtol=0,
                        atol=1e-12,
                    ):
                        mismatch["bound"] += 1
                    if not np.isclose(
                        observed.calibration_p_value,
                        expected["p"][replicate],
                        rtol=0,
                        atol=1e-12,
                    ):
                        mismatch["p_value"] += 1
                    if (
                        observed.calibration_accepted_n != expected["n"][replicate]
                        or observed.calibration_error_n != expected["k"][replicate]
                    ):
                        mismatch["calibration_count"] += 1
                    if observed.hypotheses_or_unique_visits != expected["cost"][replicate]:
                        mismatch["testing_cost"] += 1
                    if observed.pilot_order_first_index != expected["pilot_first"][replicate]:
                        mismatch["pilot_order"] += 1
                    n, k, risk, coverage, violation = evaluate(
                        test_confidence, test_error, threshold, deployed
                    )
                    if observed.test_accepted_n != n or observed.test_error_n != k:
                        mismatch["test_count"] += 1
                    if not (
                        np.isclose(observed.test_risk, risk, rtol=0, atol=1e-14)
                        and np.isclose(
                            observed.test_coverage, coverage, rtol=0, atol=1e-14
                        )
                    ):
                        mismatch["test_metric"] += 1
                    if bool(observed.test_risk_exceeds_target) != violation:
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
    saved = pd.read_csv(RUN_DIR / "common_family_cell_summary.csv")
    key = ["dataset", "model", "score", "calibration_size", "method"]
    merged = regenerated.merge(saved, on=key, suffixes=("_new", "_saved"))
    summary_difference = 0.0
    for column in (
        "deployment_probability",
        "empirical_test_violation_probability",
        "mean_test_coverage",
        "mean_test_risk_with_abstention_zero",
        "mean_test_risk_among_deployments",
        "mean_hypotheses_or_unique_visits",
    ):
        values = np.abs(merged[f"{column}_new"] - merged[f"{column}_saved"])
        finite = values[np.isfinite(values)]
        if len(finite):
            summary_difference = max(summary_difference, float(finite.max()))

    prior = pd.read_parquet(SOURCE_TRIALS)
    prior = prior.loc[
        prior["method"].isin(
            ["bonferroni_clopper_pearson", "holm_exact_binomial"]
        )
    ].sort_values(["cell_position", "calibration_size", "method", "replicate"])
    current = trials.loc[
        trials["method"].isin(
            ["bonferroni_clopper_pearson", "holm_exact_binomial"]
        )
    ].sort_values(["cell_position", "calibration_size", "method", "replicate"])
    lineage_columns = (
        "deployed",
        "selected_threshold",
        "calibration_p_value",
        "calibration_accepted_n",
        "calibration_error_n",
        "test_accepted_n",
        "test_error_n",
        "test_risk",
        "test_coverage",
        "test_risk_exceeds_target",
    )
    lineage_match = len(prior) == len(current) and all(
        np.array_equal(
            prior[column].to_numpy(), current[column].to_numpy(), equal_nan=True
        )
        for column in lineage_columns
    )
    artifact_hashes_match = all(
        sha256_file(RUN_DIR / record["path"]) == record["sha256"]
        for record in results["artifacts"].values()
    )
    geometry = {
        "all_feasible": abstract_producer_path(8, -1)
        == abstract_complement_path(8, -1),
        "all_infeasible": abstract_producer_path(8, 7)
        == abstract_complement_path(8, 7),
        "mixed_boundary": abstract_producer_path(8, 4)
        == abstract_complement_path(8, 4),
    }
    passed = (
        artifact_hashes_match
        and lineage_match
        and all(geometry.values())
        and sum(mismatch.values()) == 0
        and len(merged) == 270
        and summary_difference < 1.0e-14
    )
    receipt = {
        "schema_version": "ara.external_common_family_ltt.validation.v1",
        "status": "pass" if passed else "fail",
        "verifier_sha256": sha256_file(Path(__file__).resolve()),
        "checks": {
            "artifact_hashes_match": artifact_hashes_match,
            "fixed_method_lineage_exact": lineage_match,
            "complementary_geometry_regressions": geometry,
            "mismatches": mismatch,
            "summary_rows": len(merged),
            "maximum_summary_absolute_difference": summary_difference,
        },
        "independence": "all five methods and test metrics were reconstructed directly from the frozen score/error tensor; Bonferroni and fixed-grid SGR feasibility use exact-binomial p-values rather than the producer's vectorized Clopper--Pearson decisions, and grid search uses the complementary descending-rank coordinate",
    }
    (RUN_DIR / "validation_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
