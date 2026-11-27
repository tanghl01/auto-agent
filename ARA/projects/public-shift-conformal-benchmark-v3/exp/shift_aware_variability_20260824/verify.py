from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


RUN_DIR = Path(__file__).resolve().parent
METHODS = [
    "source_split_300",
    "target_split_300",
    "target_mondrian_300",
    "label_shift_weighted_300",
    "score_covariate_weighted_300",
    "ot_minmax_weighted_cdf_300",
    "lrqr_300_300_300",
]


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
    raise FileNotFoundError("could not resolve registered replicate inputs")


def reconstruct(base_path: Path, lrqr_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = pd.concat([pd.read_parquet(base_path), pd.read_parquet(lrqr_path)], ignore_index=True)
    frame = frame.loc[frame["method"].isin(METHODS)].copy()
    seed = (
        frame.groupby(["dataset", "shift", "method", "seed"], observed=True)["coverage"]
        .mean()
        .reset_index(name="seed_mean_coverage")
    )
    across = (
        seed.groupby(["dataset", "shift", "method"], observed=True)["seed_mean_coverage"]
        .agg(mean_coverage="mean", sd_across_seed_means=lambda values: values.std(ddof=1), n_model_seeds="size")
        .reset_index()
    )
    within = (
        frame.groupby(["dataset", "shift", "method", "seed"], observed=True)["coverage"]
        .agg(lambda values: values.std(ddof=1))
        .reset_index(name="within_seed_draw_sd")
        .groupby(["dataset", "shift", "method"], observed=True)["within_seed_draw_sd"]
        .mean()
        .reset_index(name="mean_within_seed_draw_sd")
    )
    by_shift = across.merge(within, on=["dataset", "shift", "method"], validate="one_to_one")
    by_shift["n_draws_per_seed"] = 5
    saved = pd.read_csv(RUN_DIR / "shift_aware_variability_by_shift.csv")
    labels = saved[["method", "method_label"]].drop_duplicates()
    by_shift = by_shift.merge(labels, on="method", validate="many_to_one")
    by_shift = by_shift[saved.columns].sort_values(["method", "dataset", "shift"]).reset_index(drop=True)

    rows: list[dict[str, object]] = []
    for method in METHODS:
        subset = by_shift.loc[by_shift["method"] == method]
        seed_max = subset.loc[subset["sd_across_seed_means"].idxmax()]
        draw_max = subset.loc[subset["mean_within_seed_draw_sd"].idxmax()]
        rows.append(
            {
                "method": method,
                "method_label": str(subset.iloc[0]["method_label"]),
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
    return by_shift, pd.DataFrame(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-receipt", action="store_true")
    args = parser.parse_args()
    base_path, lrqr_path = resolve_inputs()
    expected_shift, expected_summary = reconstruct(base_path, lrqr_path)
    observed_shift = pd.read_csv(RUN_DIR / "shift_aware_variability_by_shift.csv")
    observed_summary = pd.read_csv(RUN_DIR / "shift_aware_variability_summary.csv")
    numeric_shift = ["mean_coverage", "sd_across_seed_means", "mean_within_seed_draw_sd"]
    numeric_summary = [
        "median_shift_sd_across_seed_means",
        "maximum_shift_sd_across_seed_means",
        "median_shift_mean_within_seed_draw_sd",
        "maximum_shift_mean_within_seed_draw_sd",
    ]
    key_shift = ["method", "dataset", "shift"]
    key_summary = ["method"]
    left_shift = observed_shift.sort_values(key_shift).reset_index(drop=True)
    right_shift = expected_shift.sort_values(key_shift).reset_index(drop=True)
    left_summary = observed_summary.sort_values(key_summary).reset_index(drop=True)
    right_summary = expected_summary.sort_values(key_summary).reset_index(drop=True)
    structure_mismatches = int(left_shift.drop(columns=numeric_shift).astype(str).equals(right_shift.drop(columns=numeric_shift).astype(str)) is False)
    structure_mismatches += int(left_summary.drop(columns=numeric_summary).astype(str).equals(right_summary.drop(columns=numeric_summary).astype(str)) is False)
    numeric_mismatches = 0
    for column in numeric_shift:
        numeric_mismatches += int(((left_shift[column] - right_shift[column]).abs() > 5e-12).sum())
    for column in numeric_summary:
        numeric_mismatches += int(((left_summary[column] - right_summary[column]).abs() > 5e-12).sum())
    results = json.loads((RUN_DIR / "results.json").read_text())
    input_hash_mismatches = int(results["inputs"]["shift_aware_replicate_metrics.parquet"] != sha256_file(base_path))
    input_hash_mismatches += int(results["inputs"]["lrqr_replicate_metrics.parquet"] != sha256_file(lrqr_path))
    artifact_hash_mismatches = [
        name for name, digest in results["artifacts"].items() if digest != sha256_file(RUN_DIR / name)
    ]
    checks = {
        "input_hash_mismatches": input_hash_mismatches,
        "artifact_hash_mismatches": artifact_hash_mismatches,
        "structure_mismatches": structure_mismatches,
        "numeric_mismatches": numeric_mismatches,
        "methods": int(observed_summary.shape[0]),
        "shift_rows": int(observed_shift.shape[0]),
    }
    passed = not input_hash_mismatches and not artifact_hash_mismatches and not structure_mismatches and not numeric_mismatches and checks["methods"] == 7 and checks["shift_rows"] == 84
    receipt = {
        "schema_version": "ara.public_shift.shift_aware_variability_verification.v1",
        "status": "PASS" if passed else "FAIL",
        "scope": "Independent reconstruction of per-shift coverage variation across five seed means and within each seed's five matched draws.",
        "checks": checks,
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    if args.write_receipt:
        (RUN_DIR / "validation_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
