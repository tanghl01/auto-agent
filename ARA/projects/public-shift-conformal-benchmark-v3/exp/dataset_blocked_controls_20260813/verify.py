from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    root = Path(__file__).resolve().parent
    results_path = root / "results.json"
    result = json.loads(results_path.read_text(encoding="utf-8"))
    pair = pd.read_csv(root / "primary_pair_metrics.csv")
    shift = pd.read_csv(root / "primary_shift_metrics.csv")
    dataset = pd.read_csv(root / "primary_dataset_metrics.csv")
    leave_one_out = pd.read_csv(root / "leave_one_dataset_out.csv")
    multi = pd.read_csv(root / "multi_alpha_dataset_summary.csv")
    metric_columns = [
        column
        for column in pair.columns
        if column not in {"dataset", "shift", "seed"}
    ]
    rebuilt_shift = (
        pair.groupby(["dataset", "shift"], as_index=False, sort=True)[
            metric_columns
        ]
        .mean()
        .sort_values(["dataset", "shift"], ignore_index=True)
    )
    rebuilt_dataset = (
        rebuilt_shift.groupby("dataset", as_index=False, sort=True)[metric_columns]
        .mean()
        .sort_values("dataset", ignore_index=True)
    )
    numeric_dataset_difference = float(
        np.max(
            np.abs(
                rebuilt_dataset[metric_columns].to_numpy()
                - dataset[metric_columns].to_numpy()
            )
        )
    )
    numeric_shift_difference = float(
        np.max(
            np.abs(
                rebuilt_shift[metric_columns].to_numpy()
                - shift[metric_columns].to_numpy()
            )
        )
    )
    rebuilt_equal = {
        column: float(rebuilt_dataset[column].mean()) for column in metric_columns
    }
    stored_equal = result["key_metrics"]["equal_dataset_primary"]
    equal_differences = {
        column: abs(rebuilt_equal[column] - float(stored_equal[column]))
        for column in metric_columns
    }
    output_hash_mismatches = [
        filename
        for filename, metadata in result["outputs"].items()
        if sha256(root / filename) != metadata["sha256"]
    ]
    expected_nominal = 1.0 - multi["alpha"].to_numpy()
    nominal_difference = float(
        np.max(np.abs(expected_nominal - multi["nominal_coverage"].to_numpy()))
    )
    checks = {
        "pair_rows": len(pair),
        "shift_rows": len(shift),
        "dataset_rows": len(dataset),
        "leave_one_out_rows": len(leave_one_out),
        "multi_alpha_rows": len(multi),
        "maximum_rebuilt_shift_metric_difference": numeric_shift_difference,
        "maximum_rebuilt_dataset_metric_difference": numeric_dataset_difference,
        "maximum_rebuilt_equal_dataset_metric_difference": max(
            equal_differences.values()
        ),
        "maximum_nominal_alpha_identity_difference": nominal_difference,
        "output_hash_mismatches": output_hash_mismatches,
        "repair_positive_in_all_datasets": bool(
            (
                dataset[
                    "target_repair_coverage_change_vs_shifted_source"
                ]
                > 0.0
            ).all()
        ),
        "repair_positive_in_all_leave_one_out_rows": bool(
            (
                leave_one_out[
                    "target_repair_coverage_change_vs_shifted_source"
                ]
                > 0.0
            ).all()
        ),
    }
    passed = (
        checks["pair_rows"] == 60
        and checks["shift_rows"] == 12
        and checks["dataset_rows"] == 3
        and checks["leave_one_out_rows"] == 3
        and checks["multi_alpha_rows"] == 24
        and numeric_shift_difference < 2.0e-15
        and numeric_dataset_difference < 2.0e-15
        and checks["maximum_rebuilt_equal_dataset_metric_difference"] < 2.0e-15
        and nominal_difference < 2.0e-15
        and not output_hash_mismatches
        and checks["repair_positive_in_all_datasets"]
        and checks["repair_positive_in_all_leave_one_out_rows"]
    )
    receipt = {
        "schema_version": "ara.public_shift.dataset_blocked_controls.validation.v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if passed else "FAIL",
        "checks": checks,
        "inputs": {
            path.name: sha256(path)
            for path in (
                results_path,
                root / "primary_pair_metrics.csv",
                root / "primary_shift_metrics.csv",
                root / "primary_dataset_metrics.csv",
                root / "leave_one_dataset_out.csv",
                root / "multi_alpha_dataset_summary.csv",
            )
        },
    }
    receipt_path = root / "validation_receipt.json"
    receipt_path.write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
