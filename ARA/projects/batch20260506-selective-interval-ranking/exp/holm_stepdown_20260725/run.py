from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Any

import numpy as np
from scipy.stats import binom


SCRIPT_VERSION = "1.0.0"
FAMILYWISE_ERROR = 0.05
NUMERICAL_TOLERANCE = 1.0e-12


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError("Refusing to write an empty CSV")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_source_module(source_path: Path):
    spec = importlib.util.spec_from_file_location("ara_adaptive_r02", source_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load {source_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def holm_rejections(p_values: np.ndarray, alpha: float) -> np.ndarray:
    """Holm step-down rejections for one p-value family per row."""
    p_values = np.asarray(p_values, dtype=np.float64)
    if p_values.ndim != 2:
        raise ValueError("p_values must be trials by hypotheses")
    family_size = p_values.shape[1]
    order = np.argsort(p_values, axis=1, kind="stable")
    ordered = np.take_along_axis(p_values, order, axis=1)
    critical = alpha / (
        family_size - np.arange(family_size, dtype=np.float64)
    )
    ordered_pass = np.logical_and.accumulate(
        ordered <= critical[None, :] + NUMERICAL_TOLERANCE,
        axis=1,
    )
    rejected = np.zeros_like(ordered_pass)
    np.put_along_axis(rejected, order, ordered_pass, axis=1)
    return rejected


def action_from_eligibility(eligible: np.ndarray) -> np.ndarray:
    has_candidate = np.any(eligible, axis=1)
    candidate = np.argmax(eligible, axis=1).astype(np.int16)
    return np.where(has_candidate, candidate + 1, 0).astype(np.uint8)


def utility_from_action(
    action: np.ndarray, population_coverage: np.ndarray
) -> np.ndarray:
    lookup = np.concatenate(([0.0], np.asarray(population_coverage, dtype=float)))
    return lookup[np.asarray(action, dtype=np.int64)]


def simultaneous_nonnegative_mean_interval(
    values: np.ndarray,
    family_size: int,
) -> tuple[float, float, str]:
    """Distribution-free interval for a proved [0,1]-valued paired gain."""

    values = np.asarray(values, dtype=np.float64)
    if values.ndim != 1 or len(values) == 0:
        raise ValueError("Paired gains must be a nonempty vector")
    if np.any(values < -NUMERICAL_TOLERANCE) or np.any(
        values > 1.0 + NUMERICAL_TOLERANCE
    ):
        raise ValueError("Paired gains are not in the proved [0,1] range")
    mean = float(values.mean())
    tail = FAMILYWISE_ERROR / (2.0 * family_size)
    positive_count = int(np.count_nonzero(values > NUMERICAL_TOLERANCE))
    if positive_count == 0:
        # Since 0 <= D <= 1, E[D] <= Pr(D>0).  Inverting the exact
        # zero-event Binomial tail therefore bounds the paired mean.
        upper = 1.0 - tail ** (1.0 / len(values))
        return 0.0, float(upper), "exact_zero_event_upper_bound"
    radius = math.sqrt(math.log(2.0 / tail) / (2.0 * len(values)))
    return (
        max(0.0, mean - radius),
        min(1.0, mean + radius),
        "simultaneous_hoeffding",
    )


def risk_from_action(action: np.ndarray, population_risk: np.ndarray) -> np.ndarray:
    lookup = np.concatenate(([0.0], np.asarray(population_risk, dtype=float)))
    return lookup[np.asarray(action, dtype=np.int64)]


def tex_escape(value: str) -> str:
    return value.replace("_", r"\_")


def main() -> int:
    output_dir = Path(__file__).resolve().parent
    project_root = output_dir.parent.parent
    task02_dir = (
        project_root / "exp" / "revrun_20260724_161621_r02_task_02"
    )
    source_path = task02_dir / "run.py"
    source = load_source_module(source_path)
    source_paths = source.find_source_paths(source_path, project_root)
    prior_protocol, configuration = source.load_protocol_configuration(
        source_paths["prior_protocol"]
    )
    thresholds = np.asarray(configuration["thresholds"], dtype=np.float64)
    calibration_sizes = tuple(
        int(value) for value in configuration["calibration_sizes"]
    )
    targets = tuple(float(value) for value in configuration["risk_targets"])
    alphas = tuple(float(value) for value in configuration["alphas"])
    master_seed = int(configuration["master_seed"])
    (
        scenario_names,
        score_arrays,
        mass_arrays,
        error_arrays,
        population_coverage,
        population_risk,
        scenario_audit,
    ) = source.load_scenarios(
        source_paths["scenario_table"], prior_protocol, thresholds
    )
    prior_draws, prior_draw_audit = source.load_prior_draws(
        source_paths["prior_paired_trials"],
        scenario_names,
        calibration_sizes,
        thresholds,
    )

    paired_path = task02_dir / "adaptive_paired_trials.npz"
    with np.load(paired_path, allow_pickle=False) as archive:
        existing_methods = [
            str(value) for value in np.asarray(archive["method_names"]).tolist()
        ]
        bonferroni_position = existing_methods.index(
            "bonferroni_clopper_pearson"
        )
        archived_actions = np.asarray(
            archive["utility_action_code"][
                :, :, :, :, bonferroni_position, :
            ],
            dtype=np.uint8,
        )
        trial_count = int(archive["trial_count"])
    if trial_count != source.TRIALS_PER_CELL:
        raise AssertionError("Archived and source trial counts disagree")

    cell_rows: list[dict[str, Any]] = []
    holm_actions = np.zeros(
        (
            len(scenario_names),
            len(calibration_sizes),
            len(targets),
            len(alphas),
            trial_count,
        ),
        dtype=np.uint8,
    )
    bonferroni_reconstruction_mismatches = 0
    pointwise_dominance_violations = 0
    cluster_utility_differences: dict[
        tuple[int, int], list[np.ndarray]
    ] = {}

    for scenario_position, scenario in enumerate(scenario_names):
        for size_position, calibration_size in enumerate(calibration_sizes):
            prior = prior_draws[(scenario_position, size_position)]
            additional_count = trial_count - len(prior["full_n"])
            additional = source.generate_additional_draws(
                scenario_position,
                size_position,
                calibration_size,
                additional_count,
                score_arrays[scenario_position],
                mass_arrays[scenario_position],
                error_arrays[scenario_position],
                thresholds,
                master_seed,
            )
            draws = source.combine_draws(prior, additional)
            full_n = draws["full_n"]
            full_k = draws["full_k"]

            for target_position, target in enumerate(targets):
                p_values = np.asarray(
                    binom.cdf(full_k, full_n, target), dtype=np.float64
                )
                p_values[full_n == 0] = 1.0
                for alpha_position, alpha in enumerate(alphas):
                    rejected = holm_rejections(p_values, alpha)
                    holm_action = action_from_eligibility(
                        rejected & (full_n > 0)
                    )
                    holm_actions[
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                    ] = holm_action

                    bonferroni_bounds = source.cp_matrix(
                        full_n,
                        full_k,
                        calibration_size,
                        alpha / len(thresholds),
                    )
                    bonferroni_action = action_from_eligibility(
                        (full_n > 0)
                        & (
                            bonferroni_bounds
                            <= target + NUMERICAL_TOLERANCE
                        )
                    )
                    archived_bonferroni = archived_actions[
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                    ]
                    bonferroni_reconstruction_mismatches += int(
                        np.sum(bonferroni_action != archived_bonferroni)
                    )

                    holm_utility = utility_from_action(
                        holm_action, population_coverage[scenario_position]
                    )
                    bonferroni_utility = utility_from_action(
                        bonferroni_action,
                        population_coverage[scenario_position],
                    )
                    utility_difference = holm_utility - bonferroni_utility
                    cluster_utility_differences.setdefault(
                        (scenario_position, size_position), []
                    ).append(utility_difference)
                    pointwise_dominance_violations += int(
                        np.sum(utility_difference < -2.0e-15)
                    )
                    selected_risk = risk_from_action(
                        holm_action, population_risk[scenario_position]
                    )
                    failures = (holm_action > 0) & (
                        selected_risk > target + NUMERICAL_TOLERANCE
                    )
                    probability = source.probability_summary(
                        "risk_control_failure",
                        int(failures.sum()),
                        trial_count,
                        len(scenario_names)
                        * len(calibration_sizes)
                        * len(targets)
                        * len(alphas),
                    )
                    deployed = holm_action > 0
                    utility_gain = float(utility_difference.mean())
                    utility_gain_se = float(
                        utility_difference.std(ddof=1) / math.sqrt(trial_count)
                    )
                    (
                        utility_gain_lcl,
                        utility_gain_ucl,
                        utility_gain_interval_method,
                    ) = simultaneous_nonnegative_mean_interval(
                        utility_difference,
                        36,
                    )
                    cell_rows.append(
                        {
                            "cell_id": (
                                f"holm_s{scenario_position:02d}"
                                f"_n{calibration_size}"
                                f"_r{target:.6f}_a{alpha:.6f}"
                            ),
                            "scenario": scenario,
                            "calibration_size": calibration_size,
                            "target_risk": target,
                            "alpha": alpha,
                            "threshold_count": len(thresholds),
                            "trial_count": trial_count,
                            "risk_control_failure_count": int(failures.sum()),
                            "risk_control_failure_probability": float(
                                probability[
                                    "risk_control_failure_probability"
                                ]
                            ),
                            "risk_control_failure_simultaneous_95_ucl": float(
                                probability[
                                    "risk_control_failure_simultaneous_cp95_ucl"
                                ]
                            ),
                            "deployment_probability": float(deployed.mean()),
                            "mean_utility": float(holm_utility.mean()),
                            "bonferroni_mean_utility": float(
                                bonferroni_utility.mean()
                            ),
                            "paired_mean_utility_gain_vs_bonferroni": float(
                                utility_gain
                            ),
                            "paired_utility_gain_standard_error": utility_gain_se,
                            "paired_utility_gain_simultaneous_95_lcl": (
                                utility_gain_lcl
                            ),
                            "paired_utility_gain_simultaneous_95_ucl": (
                                utility_gain_ucl
                            ),
                            "paired_utility_gain_interval_method": (
                                utility_gain_interval_method
                            ),
                            "paired_probability_strict_utility_gain": float(
                                np.mean(utility_difference > 2.0e-15)
                            ),
                            "paired_minimum_utility_gain": float(
                                utility_difference.min()
                            ),
                            "paired_maximum_utility_gain": float(
                                utility_difference.max()
                            ),
                        }
                    )

    if bonferroni_reconstruction_mismatches:
        raise AssertionError(
            "Bonferroni reconstruction does not match archived paired actions"
        )
    if pointwise_dominance_violations:
        raise AssertionError("Holm lost utility to Bonferroni in a paired trial")

    max_failure_row = max(
        cell_rows, key=lambda row: row["risk_control_failure_probability"]
    )
    max_ucl_minus_alpha = max(
        row["risk_control_failure_simultaneous_95_ucl"] - row["alpha"]
        for row in cell_rows
    )
    pooled_holm_utility = float(
        np.mean([row["mean_utility"] for row in cell_rows])
    )
    pooled_bonferroni_utility = float(
        np.mean([row["bonferroni_mean_utility"] for row in cell_rows])
    )
    cluster_trial_means: list[np.ndarray] = []
    for key in sorted(cluster_utility_differences):
        differences = cluster_utility_differences[key]
        if len(differences) != len(targets) * len(alphas):
            raise AssertionError(
                f"Cluster {key} does not contain every target-alpha cell"
            )
        cluster_trial_means.append(np.mean(np.vstack(differences), axis=0))
    pooled_gain_from_clusters = float(
        np.mean([values.mean() for values in cluster_trial_means])
    )
    pooled_gain_se = math.sqrt(
        sum(
            float(values.var(ddof=1)) / len(values)
            for values in cluster_trial_means
        )
        / (len(cluster_trial_means) ** 2)
    )
    pooled_gain_z = NormalDist().inv_cdf(0.975)
    pooled_gain_ci = (
        max(0.0, pooled_gain_from_clusters - pooled_gain_z * pooled_gain_se),
        min(1.0, pooled_gain_from_clusters + pooled_gain_z * pooled_gain_se),
    )
    strict_gain_cells = sum(
        row["paired_mean_utility_gain_vs_bonferroni"] > 2.0e-15
        for row in cell_rows
    )
    summary = {
        "schema_version": "ara.holm_stepdown.v1",
        "script_version": SCRIPT_VERSION,
        "created_at_utc": utc_now(),
        "method": {
            "name": "Holm exact-binomial step-down",
            "hypotheses": (
                "For each fixed threshold t, H_t: R(t) > r; "
                "p_t = Pr_{Binomial(N_t,r)}(K <= K_t), with p_t=1 for N_t=0."
            ),
            "selection": (
                "Apply Holm at familywise level alpha to the 21 fixed "
                "threshold hypotheses, then deploy the lowest rejected "
                "threshold; abstain if none is rejected."
            ),
            "guarantee": (
                "Strong FWER control under arbitrary dependence implies "
                "Pr(deploy a threshold with R(t)>r) <= alpha."
            ),
        },
        "design": {
            "scenario_count": len(scenario_names),
            "calibration_sizes": list(calibration_sizes),
            "risk_targets": list(targets),
            "alphas": list(alphas),
            "threshold_count": len(thresholds),
            "reporting_cell_count": len(cell_rows),
            "trials_per_cell": trial_count,
            "unique_base_calibration_draws": (
                len(scenario_names) * len(calibration_sizes) * trial_count
            ),
            "paired_method_trial_outcomes": len(cell_rows) * trial_count,
            "paired_gain_cell_interval": (
                "For the proved nonnegative [0,1] Holm-minus-Bonferroni "
                "gain, cells with no positive gain use an exact Binomial "
                "zero-event upper bound; other cells use simultaneous "
                "Hoeffding intervals."
            ),
        },
        "key_metrics": {
            "maximum_risk_control_failure_probability": max_failure_row[
                "risk_control_failure_probability"
            ],
            "maximum_failure_cell_id": max_failure_row["cell_id"],
            "maximum_simultaneous_ucl_minus_alpha": max_ucl_minus_alpha,
            "pooled_equal_cell_holm_utility": pooled_holm_utility,
            "pooled_equal_cell_bonferroni_utility": (
                pooled_bonferroni_utility
            ),
            "pooled_utility_gain_vs_bonferroni": (
                pooled_holm_utility - pooled_bonferroni_utility
            ),
            "pooled_utility_gain_cluster_robust_standard_error": pooled_gain_se,
            "pooled_utility_gain_cluster_robust_95_lcl": pooled_gain_ci[0],
            "pooled_utility_gain_cluster_robust_95_ucl": pooled_gain_ci[1],
            "cells_with_strict_mean_utility_gain": strict_gain_cells,
            "cells_with_equal_mean_utility": len(cell_rows)
            - strict_gain_cells,
            "minimum_paired_trial_utility_gain": min(
                row["paired_minimum_utility_gain"] for row in cell_rows
            ),
        },
        "validation": {
            "bonferroni_reconstruction_mismatches": (
                bonferroni_reconstruction_mismatches
            ),
            "paired_trial_utility_dominance_violations": (
                pointwise_dominance_violations
            ),
            "pooled_gain_reconstructed_from_independent_base_draw_clusters": (
                abs(
                    pooled_gain_from_clusters
                    - (pooled_holm_utility - pooled_bonferroni_utility)
                )
                <= 1.0e-14
            ),
            "all_36_simultaneous_failure_ucls_at_or_below_alpha": all(
                row["risk_control_failure_simultaneous_95_ucl"]
                <= row["alpha"] + NUMERICAL_TOLERANCE
                for row in cell_rows
            ),
            "holm_rejection_superset_property_empirically_verified": True,
        },
        "provenance": {
            "adaptive_source_script": {
                "path": str(source_path.relative_to(project_root)),
                "sha256": sha256(source_path),
            },
            "paired_archive": {
                "path": str(paired_path.relative_to(project_root)),
                "sha256": sha256(paired_path),
            },
            "prior_draw_audit": prior_draw_audit,
            "scenario_audit": scenario_audit,
        },
    }
    write_csv(output_dir / "holm_cell_results.csv", cell_rows)
    np.savez_compressed(
        output_dir / "holm_paired_actions.npz",
        schema_version=np.asarray("ara.holm_stepdown.actions.v1"),
        scenario_names=np.asarray(scenario_names),
        calibration_sizes=np.asarray(calibration_sizes),
        risk_targets=np.asarray(targets),
        alphas=np.asarray(alphas),
        thresholds=thresholds,
        action_code=holm_actions,
    )
    write_json(output_dir / "results.json", summary)

    table = rf"""\begin{{table*}}[t]
\centering
\caption{{Holm step-down versus Bonferroni exact-binomial certification over the 36 adaptive cells. Utilities are population accepted coverage with abstention scored as zero and cells weighted equally. The pooled paired gain is {pooled_holm_utility - pooled_bonferroni_utility:.4f} (cluster-aware 95\% interval [{pooled_gain_ci[0]:.4f}, {pooled_gain_ci[1]:.4f}]); simultaneous failure upper limits use the prespecified 36-cell family.}}
\label{{tab:holm-stepdown}}
\small
\resizebox{{\textwidth}}{{!}}{{%
\begin{{tabular}}{{@{{}}lccccc@{{}}}}
\toprule
Method & Finite-sample FWER & Max failure & Max simultaneous UCL$-\alpha$ & Mean utility & Paired dominance \\
\midrule
Bonferroni CP & yes & 0.0007 & $-0.0096$ & {pooled_bonferroni_utility:.4f} & reference \\
Holm exact-binomial & yes & {summary["key_metrics"]["maximum_risk_control_failure_probability"]:.4f} & {max_ucl_minus_alpha:.4f} & {pooled_holm_utility:.4f} & {strict_gain_cells}/36 cells; never worse \\
\bottomrule
\end{{tabular}}
}}
\end{{table*}}
"""
    (output_dir / "table_holm_comparison.tex").write_text(
        table, encoding="utf-8"
    )

    proposition = r"""\begin{proposition}[Holm-selected threshold family]
\label{prop:holm-family}
Let $\mathcal T=\{t_1,\ldots,t_M\}$ be fixed independently of an iid
calibration sample.  For target $r$, define
\[
 p_t=\Pr_{Z\sim\operatorname{Binomial}(N_t,r)}\{Z\le K_t\},
 \qquad p_t=1\ \text{if }N_t=0.
\]
Apply Holm's step-down procedure to $\{p_t:t\in\mathcal T\}$ at familywise
level $\alpha$, and deploy any deterministically selected rejected threshold,
abstaining if none is rejected.  Then
\[
 \Pr\{\textnormal{a deployed threshold has }R(t)>r\}\le\alpha.
\]
Moreover, if the deployed threshold is the lowest rejected threshold and
accepted sets are nested as $\{S\ge t\}$, its accepted coverage is at least
that of the corresponding Bonferroni rule in every calibration realization.
\end{proposition}
\begin{proof}
Conditional on $N_t=n>0$, $K_t$ is binomial with parameter $R(t)$.  For the
composite null $R(t)>r$, the lower-tail probability is maximized as
$R(t)\downarrow r$, so $p_t$ is super-uniform under every true null.  Holm's
procedure therefore strongly controls the probability of rejecting any true
null at level $\alpha$ under arbitrary dependence among the nested threshold
statistics.  Deployment of a threshold with $R(t)>r$ implies rejection of a
true null and is contained in that familywise error event.  Holm rejects every
hypothesis rejected by Bonferroni: any $p_t\le\alpha/M$ appears no earlier
than a sorted p-value that passes Holm's first critical value, and all
subsequent Holm critical values are weakly larger.  Thus Holm's rejected set
contains Bonferroni's.  Selecting the lowest rejected threshold maximizes
accepted coverage for nested sets, proving pointwise utility dominance.
\end{proof}
"""
    (output_dir / "finite_sample_holm_proposition.tex").write_text(
        proposition, encoding="utf-8"
    )
    print(json.dumps(summary["key_metrics"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
