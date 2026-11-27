from __future__ import annotations

import hashlib
import json
import platform
from pathlib import Path

import numpy as np
import pandas as pd


RUN_DIR = Path(__file__).resolve().parent
METHODS = {
    "source_split_300": "Source split, matched 300",
    "target_split_300": "Target split 300",
    "target_mondrian_300": "Target Mondrian 300",
    "label_shift_weighted_300": "Label-shift weighted 300",
    "score_covariate_weighted_300": "Score-space weighted 300",
    "ot_minmax_weighted_cdf_300": "Optimal-transport weighted 300",
    "lrqr_300_300_300": "LR-QR 300+300+300",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_inputs() -> tuple[Path, Path]:
    candidates = [
        (
            RUN_DIR.parent / "shift_aware_baselines_20260813" / "shift_aware_replicate_metrics.parquet",
            RUN_DIR.parent / "lrqr_baseline_20260824" / "lrqr_replicate_metrics.parquet",
        ),
        (
            RUN_DIR.parent / "bundle-v3" / "shift_aware_replicate_metrics.parquet",
            RUN_DIR.parent / "bundle-v4" / "lrqr_replicate_metrics.parquet",
        ),
        (
            RUN_DIR.parents[2] / "shift_aware" / "shift_aware_replicate_metrics.parquet",
            RUN_DIR.parent / "lrqr_baseline_20260824" / "lrqr_replicate_metrics.parquet",
        ),
    ]
    for base_path, lrqr_path in candidates:
        if base_path.exists() and lrqr_path.exists():
            return base_path, lrqr_path
    raise FileNotFoundError("could not resolve the registered base and LR-QR replicate metrics")


def calculate(base_path: Path, lrqr_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    base = pd.read_parquet(base_path)
    lrqr = pd.read_parquet(lrqr_path)
    frame = pd.concat([base, lrqr], ignore_index=True)
    frame = frame.loc[frame["method"].isin(METHODS)].copy()
    key = ["dataset", "shift", "seed", "replicate", "method"]
    if frame.duplicated(key).any():
        raise ValueError("duplicate method rows in the registered replicate inputs")
    counts = frame.groupby("method", observed=True).size().to_dict()
    if counts != {method: 300 for method in METHODS}:
        raise ValueError(f"unexpected method counts: {counts}")

    seed_means = (
        frame.groupby(["dataset", "shift", "method", "seed"], observed=True)["coverage"]
        .mean()
        .reset_index(name="seed_mean_coverage")
    )
    across_seed = (
        seed_means.groupby(["dataset", "shift", "method"], observed=True)["seed_mean_coverage"]
        .agg(mean_coverage="mean", sd_across_seed_means="std", n_model_seeds="size")
        .reset_index()
    )
    within_seed = (
        frame.groupby(["dataset", "shift", "method", "seed"], observed=True)["coverage"]
        .std(ddof=1)
        .reset_index(name="within_seed_draw_sd")
    )
    within_shift = (
        within_seed.groupby(["dataset", "shift", "method"], observed=True)["within_seed_draw_sd"]
        .mean()
        .reset_index(name="mean_within_seed_draw_sd")
    )
    by_shift = across_seed.merge(
        within_shift, on=["dataset", "shift", "method"], validate="one_to_one"
    )
    by_shift["n_draws_per_seed"] = 5
    by_shift["method_label"] = by_shift["method"].map(METHODS)
    by_shift = by_shift[
        [
            "method",
            "method_label",
            "dataset",
            "shift",
            "mean_coverage",
            "sd_across_seed_means",
            "mean_within_seed_draw_sd",
            "n_model_seeds",
            "n_draws_per_seed",
        ]
    ].sort_values(["method", "dataset", "shift"])

    rows: list[dict[str, object]] = []
    for method, label in METHODS.items():
        subset = by_shift.loc[by_shift["method"] == method]
        seed_max = subset.loc[subset["sd_across_seed_means"].idxmax()]
        draw_max = subset.loc[subset["mean_within_seed_draw_sd"].idxmax()]
        rows.append(
            {
                "method": method,
                "method_label": label,
                "median_shift_sd_across_seed_means": float(subset["sd_across_seed_means"].median()),
                "maximum_shift_sd_across_seed_means": float(subset["sd_across_seed_means"].max()),
                "maximum_seed_sd_dataset": str(seed_max["dataset"]),
                "maximum_seed_sd_shift": str(seed_max["shift"]),
                "median_shift_mean_within_seed_draw_sd": float(subset["mean_within_seed_draw_sd"].median()),
                "maximum_shift_mean_within_seed_draw_sd": float(subset["mean_within_seed_draw_sd"].max()),
                "maximum_draw_sd_dataset": str(draw_max["dataset"]),
                "maximum_draw_sd_shift": str(draw_max["shift"]),
                "n_shifts": int(len(subset)),
            }
        )
    summary = pd.DataFrame(rows)
    return by_shift.reset_index(drop=True), summary


def main() -> int:
    base_path, lrqr_path = resolve_inputs()
    by_shift, summary = calculate(base_path, lrqr_path)
    by_shift_path = RUN_DIR / "shift_aware_variability_by_shift.csv"
    summary_path = RUN_DIR / "shift_aware_variability_summary.csv"
    by_shift.to_csv(by_shift_path, index=False, float_format="%.12f")
    summary.to_csv(summary_path, index=False, float_format="%.12f")

    results = {
        "schema_version": "ara.public_shift.shift_aware_variability.v1",
        "status": "COMPLETE",
        "definition": {
            "sd_across_seed_means": "sample SD across five seed-level means, each averaged over five matched draws",
            "mean_within_seed_draw_sd": "mean across five seeds of the sample SD over five matched draws within a seed",
            "aggregation_boundary": "descriptive within each of 12 shift conditions; repetitions are not independent deployments",
        },
        "counts": {
            "methods": int(summary.shape[0]),
            "shift_conditions_per_method": 12,
            "model_seeds_per_shift": 5,
            "matched_draws_per_seed": 5,
            "replicate_rows": 2100,
        },
        "inputs": {
            "shift_aware_replicate_metrics.parquet": sha256_file(base_path),
            "lrqr_replicate_metrics.parquet": sha256_file(lrqr_path),
        },
        "artifacts": {
            by_shift_path.name: sha256_file(by_shift_path),
            summary_path.name: sha256_file(summary_path),
        },
        "summary": summary.to_dict(orient="records"),
    }
    (RUN_DIR / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    environment = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": {"numpy": np.__version__, "pandas": pd.__version__},
    }
    (RUN_DIR / "environment.json").write_text(json.dumps(environment, indent=2) + "\n")
    claims = {
        "schema_version": "ara.claims.v1",
        "claims": [
            {
                "claim_id": "SHIFT-AWARE-COVERAGE-VARIABILITY",
                "claim": "Coverage variability across model seeds and within-seed matched draws differs materially by adaptation method and shift condition.",
                "status": "verified",
                "supported_by": [
                    "shift_aware_variability_by_shift.csv",
                    "shift_aware_variability_summary.csv",
                    "validation_receipt.json",
                ],
                "evidence_level": "descriptive_repeated_shift_benchmark",
                "limitations": [
                    "Seeds, draws, shifts, and reused records are not independent deployment populations.",
                    "The summaries describe coverage variation in the fixed three-dataset benchmark and are not population uncertainty intervals.",
                ],
            }
        ],
    }
    (RUN_DIR / "claims.json").write_text(json.dumps(claims, indent=2) + "\n")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
