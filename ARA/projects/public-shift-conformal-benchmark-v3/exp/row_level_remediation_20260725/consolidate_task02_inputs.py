from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq


SCRIPT_PATH = Path(__file__).resolve()
RUN_ROOT = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
MANIFEST_PATH = RUN_ROOT / "remediation_inputs.json"
TASK01_AUDIT_PATH = (
    PROJECT_ROOT
    / "exp"
    / "revrun_20260725_001827_r01_task_01"
    / "artifacts"
    / "remediation"
    / "task_01"
    / "artifact_audit.json"
)
OUTPUT_ROOT = RUN_ROOT / "artifacts" / "task02_integrated"
PROVENANCE_PATH = RUN_ROOT / "task02_consolidation_provenance.json"
KEY_COLUMNS = ["dataset", "shift", "seed", "row_id"]
PREDICTION_COLUMNS = KEY_COLUMNS + [
    "role",
    "setting",
    "label",
    "prob_1",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(temporary, path)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_table_atomic(table: pa.Table, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    pq.write_table(
        table,
        temporary,
        compression="zstd",
        use_dictionary=True,
        write_statistics=True,
    )
    os.replace(temporary, path)


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    pairs = manifest["pairs"]
    datasets = sorted({str(pair["dataset"]) for pair in pairs})
    integrated_artifacts: list[dict[str, Any]] = []
    provenance_rows: list[dict[str, Any]] = []
    for dataset in datasets:
        dataset_pairs = sorted(
            [pair for pair in pairs if str(pair["dataset"]) == dataset],
            key=lambda pair: (str(pair["shift"]), int(pair["seed"])),
        )
        prediction_tables: list[pa.Table] = []
        covariate_tables: list[pa.Table] = []
        numeric = list(dataset_pairs[0]["numeric_covariates"])
        categorical = list(dataset_pairs[0]["categorical_covariates"])
        covariates = numeric + categorical
        for pair in dataset_pairs:
            if pair["numeric_covariates"] != numeric:
                raise RuntimeError(f"Numeric covariate drift within {dataset}")
            if pair["categorical_covariates"] != categorical:
                raise RuntimeError(f"Categorical covariate drift within {dataset}")
            prediction = pq.read_table(
                PROJECT_ROOT / pair["prediction_path"],
                columns=PREDICTION_COLUMNS,
            )
            covariate = pq.read_table(
                PROJECT_ROOT / pair["covariate_path"],
                columns=KEY_COLUMNS + covariates,
            )
            if prediction.num_rows != covariate.num_rows:
                raise RuntimeError(f"Row-count mismatch for {dataset}/{pair['shift']}")
            for key in KEY_COLUMNS:
                if not prediction[key].equals(covariate[key]):
                    raise RuntimeError(
                        f"Stable-key mismatch for {dataset}/{pair['shift']}/{key}"
                    )
            prediction_tables.append(prediction)
            covariate_tables.append(covariate.select(covariates))
        predictions = pa.concat_tables(prediction_tables)
        covariate_values = pa.concat_tables(covariate_tables)
        integrated = pa.table(
            [
                *[predictions[column] for column in PREDICTION_COLUMNS],
                *[covariate_values[column] for column in covariates],
            ],
            names=PREDICTION_COLUMNS + covariates,
        )
        output_path = OUTPUT_ROOT / f"{dataset}__task02_integrated.parquet"
        write_table_atomic(integrated, output_path)
        relative_path = str(output_path.relative_to(PROJECT_ROOT))
        entry = {
            "path": relative_path,
            "dataset": dataset,
            "artifact_role": "task_02_integrated_row_level_input",
            "selected": True,
            "validated": True,
            "selected_reason": "lossless_dataset_level_consolidation",
            "row_count": int(integrated.num_rows),
            "sha256": sha256_file(output_path),
            "covariate_columns": covariates,
            "numeric_covariates": numeric,
            "categorical_covariates": categorical,
            "probability_definition": (
                "fixed health-outcome model P(Y=1|X); P(Y=0|X)=1-p"
            ),
        }
        integrated_artifacts.append(entry)
        provenance_rows.append(
            {
                **entry,
                "source_pair_count": len(dataset_pairs),
                "source_prediction_paths": [
                    pair["prediction_path"] for pair in dataset_pairs
                ],
                "source_covariate_paths": [
                    pair["covariate_path"] for pair in dataset_pairs
                ],
            }
        )
        print(
            f"[consolidated] dataset={dataset} rows={integrated.num_rows} "
            f"columns={integrated.num_columns}",
            flush=True,
        )

    audit = json.loads(TASK01_AUDIT_PATH.read_text(encoding="utf-8"))
    audit["task_02_integrated_artifacts"] = integrated_artifacts
    audit["task_02_consolidation"] = {
        "created_at_utc": utc_now(),
        "lossless": True,
        "sample_or_feature_reduction": False,
        "stable_keys_verified_before_column_binding": True,
        "dataset_component_count": len(integrated_artifacts),
        "provenance_path": str(PROVENANCE_PATH),
    }
    atomic_json(TASK01_AUDIT_PATH, audit)
    atomic_json(
        PROVENANCE_PATH,
        {
            "schema_version": "ara.public_shift.task02_consolidation.v1",
            "created_at_utc": utc_now(),
            "lossless": True,
            "sample_or_feature_reduction": False,
            "artifacts": provenance_rows,
        },
    )
    print(f"[done] artifacts={len(integrated_artifacts)}", flush=True)


if __name__ == "__main__":
    main()
