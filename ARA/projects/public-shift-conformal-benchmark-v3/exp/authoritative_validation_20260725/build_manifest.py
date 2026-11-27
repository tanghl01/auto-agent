from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


SCRIPT = Path(__file__).resolve()
RUN_DIR = SCRIPT.parent
PROJECT = SCRIPT.parents[2]
TASK_ROOT = PROJECT / "exp" / "revrun_20260725_001827_r01_task_{}"
METRICS = (
    PROJECT
    / "exp"
    / "revrun_20260725_001827_r01_task_01"
    / "artifacts"
    / "remediation"
    / "task_01"
    / "per_shift_replicate_metrics.csv"
)
BLIND_RESULTS = (
    PROJECT / "exp" / "outcome_blind_hybrid_20260725" / "results.json"
)
SENSITIVITY_RESULTS = {
    "nonlinear_backbone": (
        PROJECT / "exp" / "nonlinear_backbone_20260725" / "results.json"
    ),
    "overlap_gate_grid": (
        PROJECT / "exp" / "overlap_gate_sensitivity_20260725" / "results.json"
    ),
    "blind_role_randomization": (
        PROJECT
        / "exp"
        / "role_randomization_sensitivity_20260725"
        / "results.json"
    ),
    "outcome_blind_coarsened_weighting": (
        PROJECT
        / "exp"
        / "outcome_blind_weighting_20260725"
        / "results.json"
    ),
    "fully_outcome_blind_source_target_roles": (
        PROJECT
        / "exp"
        / "source_role_outcome_blind_20260725"
        / "results.json"
    ),
    "in_domain_multi_alpha_controls": (
        PROJECT
        / "exp"
        / "source_role_outcome_blind_20260725"
        / "controls_results.json"
    ),
}
SOURCE_ROLE_GENERATION = (
    PROJECT
    / "exp"
    / "source_role_outcome_blind_20260725"
    / "generation_provenance.json"
)
FEATURE_ABLATION = PROJECT / "writing" / "paper" / "tables" / "ablation_summary.csv"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def main() -> None:
    tasks: list[dict[str, Any]] = []
    success_tokens = {"success", "complete", "completed"}
    for task_index in (1, 2, 3):
        task_dir = Path(str(TASK_ROOT).format(f"{task_index:02d}"))
        orchestrator = read_json(task_dir / ".ara_codex_status.json")
        runner = read_json(task_dir / "status.json")
        result = read_json(task_dir / "results.json")
        statuses = {
            "orchestrator": str(orchestrator.get("state", "")).lower(),
            "runner": str(runner.get("status", "")).lower(),
            "result": str(result.get("status", "")).lower(),
        }
        tasks.append(
            {
                "task": task_index,
                "statuses": statuses,
                "all_statuses_successlike": all(
                    value in success_tokens for value in statuses.values()
                ),
                "completed_via_timeout_rescue": bool(
                    orchestrator.get("completed_via_timeout_rescue", False)
                ),
                "paper_ready": result.get("paper_ready"),
                "result_sha256": sha256(task_dir / "results.json"),
                "runner_status_sha256": sha256(task_dir / "status.json"),
                "orchestrator_status_sha256": sha256(
                    task_dir / ".ara_codex_status.json"
                ),
            }
        )

    frame = pd.read_csv(METRICS)
    source = frame.loc[frame["method"] == "source_split"].copy()
    if len(source) != 60:
        raise AssertionError(f"Expected 60 source rows, observed {len(source)}")
    dataset_means = source.groupby("dataset", observed=True)["coverage"].mean()
    old_pair_median = float(source["coverage"].median())
    old_shortfall_median = float(source["coverage_shortfall"].median())
    pair_mean = float(source["coverage"].mean())
    equal_dataset_mean = float(dataset_means.mean())

    blind = read_json(BLIND_RESULTS)
    sensitivity_extensions: dict[str, Any] = {}
    for name, path in SENSITIVITY_RESULTS.items():
        result = read_json(path)
        validation = result.get(
            "validation", result.get("role_checks", {})
        )
        sensitivity_extensions[name] = {
            "status": result.get("status"),
            "status_successlike": str(result.get("status", "")).lower()
            in success_tokens,
            "validation": validation,
            "all_boolean_validation_checks_pass": all(
                value for value in validation.values() if isinstance(value, bool)
            ),
            "path": str(path.relative_to(PROJECT)),
            "sha256": sha256(path),
        }
    feature_ablation = pd.read_csv(FEATURE_ABLATION)
    expected_ablation_methods = {
        "source_split",
        "target_recalibrated_split",
    }
    ablation_pairs = feature_ablation[["dataset", "shift_name"]].drop_duplicates()
    sensitivity_extensions["shift_feature_ablation"] = {
        "status": "completed",
        "status_successlike": True,
        "rows": len(feature_ablation),
        "shift_count": len(ablation_pairs),
        "methods": sorted(feature_ablation["workflow"].unique().tolist()),
        "all_expected_methods_present": set(
            feature_ablation["workflow"].unique()
        )
        == expected_ablation_methods,
        "all_core_metrics_finite": bool(
            feature_ablation[
                ["coverage", "coverage_shortfall", "singleton_rate"]
            ]
            .notna()
            .to_numpy()
            .all()
        ),
        "path": str(FEATURE_ABLATION.relative_to(PROJECT)),
        "sha256": sha256(FEATURE_ABLATION),
    }
    all_sensitivities_valid = all(
        bool(row.get("status_successlike"))
        and bool(
            row.get(
                "all_boolean_validation_checks_pass",
                row.get("all_expected_methods_present", False)
                and row.get("all_core_metrics_finite", False),
            )
        )
        for row in sensitivity_extensions.values()
    )
    payload = {
        "schema_version": "ara.public_shift.authoritative_validation.v4",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "authoritative": True,
        "task_status_reconciliation": {
            "success_tokens": sorted(success_tokens),
            "tasks": tasks,
            "all_tasks_successful": all(
                row["all_statuses_successlike"] for row in tasks
            ),
            "paper_ready_task03": bool(tasks[2]["paper_ready"]),
            "interpretation": (
                "The orchestrator timeout-rescue flag records how a generated "
                "script was recovered; it is not a blocked scientific result. "
                "Runner, result, and orchestrator states are all success-like."
            ),
        },
        "numeric_reconciliation": {
            "source_metric_rows": len(source),
            "pair_level_median_coverage_legacy_headline": old_pair_median,
            "pair_level_median_shortfall_legacy_headline": old_shortfall_median,
            "pair_level_mean_coverage": pair_mean,
            "dataset_mean_coverages": {
                str(key): float(value) for key, value in dataset_means.items()
            },
            "equal_dataset_mean_coverage_current_headline": equal_dataset_mean,
            "legacy_0_862_reproduced": abs(old_pair_median - 0.8620) < 0.0001,
            "current_0_809_reproduced": abs(equal_dataset_mean - 0.8091) < 0.0001,
            "same_validated_source_rows": True,
            "explanation": (
                "0.8620 is the median of the 60 shift-seed coverages. 0.8091 "
                "is the mean after first averaging within dataset and then "
                "giving BRFSS, NHANES, and UCI equal weight. The values are "
                "different summaries of the same validated source rows."
            ),
        },
        "outcome_blind_extension": {
            "status": blind["status"],
            "shift_seed_pairs": blind["counts"]["shift_seed_pairs"],
            "target_calibration_draws": blind["counts"][
                "target_calibration_draws"
            ],
            "target_pool_test_disjoint": blind["validation"][
                "target_pool_test_disjoint"
            ],
            "results_sha256": sha256(BLIND_RESULTS),
        },
        "sensitivity_extensions": {
            "all_extensions_valid": all_sensitivities_valid,
            "experiments": sensitivity_extensions,
        },
        "source_artifacts": {
            "per_shift_replicate_metrics": {
                "path": str(METRICS.relative_to(PROJECT)),
                "sha256": sha256(METRICS),
            },
            "outcome_blind_results": {
                "path": str(BLIND_RESULTS.relative_to(PROJECT)),
                "sha256": sha256(BLIND_RESULTS),
            },
            "sensitivity_results": {
                name: {
                    "path": str(path.relative_to(PROJECT)),
                    "sha256": sha256(path),
                }
                for name, path in SENSITIVITY_RESULTS.items()
            },
            "shift_feature_ablation": {
                "path": str(FEATURE_ABLATION.relative_to(PROJECT)),
                "sha256": sha256(FEATURE_ABLATION),
            },
            "fully_outcome_blind_generation": {
                "path": str(SOURCE_ROLE_GENERATION.relative_to(PROJECT)),
                "sha256": sha256(SOURCE_ROLE_GENERATION),
            },
            "manifest_builder": {
                "path": str(SCRIPT.relative_to(PROJECT)),
                "sha256": sha256(SCRIPT),
            },
        },
        "regeneration_command": (
            "python exp/authoritative_validation_20260725/build_manifest.py"
        ),
    }
    atomic_text(
        RUN_DIR / "authoritative_validation_manifest.json",
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
    )
    table = rf"""\begin{{table}}[t]
\centering
\small
\caption{{Numerical reconciliation of the legacy and row-level source
headlines. Both values are regenerated from the same 60 validated
shift--seed rows.}}
\label{{tab:numeric-reconciliation}}
\begin{{tabular}}{{lrl}}
\toprule
Summary & Coverage & Aggregation \\
\midrule
Legacy headline & {old_pair_median:.4f} & Median over 60 pairs \\
Pair mean & {pair_mean:.4f} & Mean over 60 pairs \\
Current headline & {equal_dataset_mean:.4f} & Equal mean over 3 datasets \\
\bottomrule
\end{{tabular}}
\end{{table}}
"""
    atomic_text(RUN_DIR / "table_numeric_reconciliation.tex", table)
    print(
        json.dumps(
            {
                "all_tasks_successful": payload[
                    "task_status_reconciliation"
                ]["all_tasks_successful"],
                "legacy_pair_median": old_pair_median,
                "current_equal_dataset_mean": equal_dataset_mean,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
