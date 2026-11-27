import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import csv
import hashlib
import importlib.metadata as md
import inspect
import json
import math
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split


SEED = 42
MAX_TRAIN = 10_000
MAX_EVAL_TOTAL = 2_000
TRAIN_TARGET = 8_000
VALID_TARGET = 1_000
TEST_TARGET = 1_000
REQUEST_TIMEOUT_SECONDS = 60


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


@dataclass
class SourceConfig:
    name: str
    url: str
    domain: str
    task_type: str
    id_candidates: Sequence[str]
    text_candidates: Sequence[str]
    target_candidates: Sequence[str]
    metadata_candidates: Sequence[str]
    smiles_candidates: Sequence[str]
    failure_rule: str


PROJECT_ROOT = Path(__file__).resolve().parent


SOURCE_CONFIGS: List[SourceConfig] = [
    SourceConfig(
        name="delaney_esol",
        url="https://raw.githubusercontent.com/deepchem/deepchem/master/datasets/delaney-processed.csv",
        domain="chemistry",
        task_type="molecular_property",
        id_candidates=("Compound ID", "compound_id", "name", "id"),
        text_candidates=("smiles", "SMILES"),
        target_candidates=("measured log solubility in mols per litre", "measured log solubility in mols per litre "),
        metadata_candidates=("Molecular Weight", "Molecular Weight ", "Number of Rings", "Rotatable Bonds", "Aromatic Proportion"),
        smiles_candidates=("smiles", "SMILES"),
        failure_rule="target_below_threshold",
    ),
    SourceConfig(
        name="freesolv",
        url="https://raw.githubusercontent.com/deepchem/deepchem/master/datasets/SAMPL.csv",
        domain="chemistry",
        task_type="molecular_property",
        id_candidates=("iupac", "IUPAC", "cid", "compound_id", "name", "id"),
        text_candidates=("smiles", "SMILES"),
        target_candidates=("expt", "experimental value (kcal/mol)", "experimental"),
        metadata_candidates=("calc", "d_expt", "d_calc"),
        smiles_candidates=("smiles", "SMILES"),
        failure_rule="target_above_threshold",
    ),
    SourceConfig(
        name="lipophilicity",
        url="https://raw.githubusercontent.com/deepchem/deepchem/master/datasets/Lipophilicity.csv",
        domain="chemistry",
        task_type="molecular_property",
        id_candidates=("CMPD_CHEMBLID", "chembl_id", "compound_id", "id"),
        text_candidates=("smiles", "SMILES"),
        target_candidates=("exp", "target", "measured"),
        metadata_candidates=(),
        smiles_candidates=("smiles", "SMILES"),
        failure_rule="target_below_threshold",
    ),
]


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def detect_environment() -> Dict[str, Any]:
    versions: Dict[str, str] = {}
    for pkg in ("numpy", "pandas", "scikit-learn", "torch", "datasets", "transformers", "accelerate", "peft"):
        try:
            versions[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            versions[pkg] = "missing"
    signatures: Dict[str, str] = {}
    try:
        import torch

        signatures["torch.cuda.is_available"] = str(inspect.signature(torch.cuda.is_available))
        cuda_available = bool(torch.cuda.is_available())
        cuda_name = torch.cuda.get_device_name(0) if cuda_available else None
    except Exception:
        cuda_available = False
        cuda_name = None
    return {
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "package_versions": versions,
        "signatures": signatures,
        "cuda_available": cuda_available,
        "cuda_name": cuda_name,
        "project_root": str(PROJECT_ROOT),
    }


def fetch_csv(source: SourceConfig, cache_dir: Path) -> Path:
    ensure_dir(cache_dir)
    target_path = cache_dir / f"{source.name}.csv"
    if target_path.exists() and target_path.stat().st_size > 0:
        safe_print(f"[cache] Using cached source: {source.name}")
        return target_path
    safe_print(f"[download] Fetching {source.name} from {source.url}")
    request = Request(
        source.url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; dataset-prep/1.0)",
            "Accept": "text/csv,application/octet-stream;q=0.9,*/*;q=0.8",
        },
    )
    with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        content = response.read()
    target_path.write_bytes(content)
    return target_path


def read_source_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="latin1")


def find_first_present(columns: Sequence[str], candidates: Sequence[str]) -> Optional[str]:
    lower_map = {str(col).strip().lower(): str(col) for col in columns}
    for candidate in candidates:
        resolved = lower_map.get(candidate.strip().lower())
        if resolved is not None:
            return resolved
    return None


def sanitize_scalar(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        if math.isnan(float(value)):
            return None
        return float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return str(value)


def make_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): make_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [make_jsonable(item) for item in value]
    if isinstance(value, tuple):
        return [make_jsonable(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        if math.isnan(float(value)):
            return None
        return float(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    return value


def choose_stratify_labels(df: pd.DataFrame, column: str) -> Optional[pd.Series]:
    if column not in df.columns:
        return None
    labels = df[column]
    if labels.nunique(dropna=False) < 2:
        return None
    counts = labels.value_counts(dropna=False)
    if counts.min() < 2:
        return None
    return labels


def safe_train_test_split(
    df: pd.DataFrame,
    *,
    train_size: Optional[int] = None,
    test_size: Optional[int] = None,
    random_state: int,
    stratify_col: Optional[str] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    stratify = choose_stratify_labels(df, stratify_col) if stratify_col else None
    try:
        return train_test_split(
            df,
            train_size=train_size,
            test_size=test_size,
            random_state=random_state,
            shuffle=True,
            stratify=stratify,
        )
    except ValueError:
        return train_test_split(
            df,
            train_size=train_size,
            test_size=test_size,
            random_state=random_state,
            shuffle=True,
            stratify=None,
        )


def build_record_id(source_name: str, raw_id: Any, text_value: str, target_value: Any) -> str:
    if raw_id is not None and raw_id != "":
        return f"{source_name}:{raw_id}"
    digest = hashlib.sha256(f"{source_name}|{text_value}|{target_value}".encode("utf-8")).hexdigest()[:16]
    return f"{source_name}:{digest}"


def derive_threshold(series: pd.Series, rule: str) -> float:
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        raise ValueError("No numeric target values available to derive threshold")
    if rule == "target_below_threshold":
        return float(numeric.median())
    if rule == "target_above_threshold":
        return float(numeric.median())
    raise ValueError(f"Unsupported failure rule: {rule}")


def normalize_source(df: pd.DataFrame, source: SourceConfig) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    original_columns = [str(col) for col in df.columns]
    text_col = find_first_present(df.columns, source.text_candidates)
    target_col = find_first_present(df.columns, source.target_candidates)
    id_col = find_first_present(df.columns, source.id_candidates)
    smiles_col = find_first_present(df.columns, source.smiles_candidates)
    metadata_cols = [col for col in original_columns if find_first_present([col], source.metadata_candidates) is not None]
    if text_col is None or target_col is None:
        raise ValueError(
            f"Required columns missing for source {source.name}: text_col={text_col}, target_col={target_col}, columns={original_columns}"
        )

    working = df.copy()
    working[text_col] = working[text_col].astype(str).str.strip()
    working[target_col] = pd.to_numeric(working[target_col], errors="coerce")
    working = working.loc[(working[text_col] != "") & working[target_col].notna()].copy()
    if working.empty:
        raise ValueError(f"No usable rows after cleaning {source.name}")

    threshold = derive_threshold(working[target_col], source.failure_rule)
    if source.failure_rule == "target_below_threshold":
        working["failure_label"] = (working[target_col] < threshold).astype(int)
    elif source.failure_rule == "target_above_threshold":
        working["failure_label"] = (working[target_col] > threshold).astype(int)
    else:
        raise ValueError(f"Unsupported failure rule: {source.failure_rule}")

    normalized_rows: List[Dict[str, Any]] = []
    for row in working.to_dict(orient="records"):
        row_dict = dict(row)
        raw_id = row_dict.get(id_col) if id_col else None
        text_value = str(row_dict[text_col]).strip()
        target_value = row_dict[target_col]
        metadata = {col: sanitize_scalar(row_dict.get(col)) for col in metadata_cols}
        is_failure = bool(row_dict["failure_label"])
        record = {
            "record_id": build_record_id(source.name, raw_id, text_value, target_value),
            "source_dataset": source.name,
            "source_url": source.url,
            "domain": source.domain,
            "task_type": source.task_type,
            "entity_text": text_value,
            "entity_type": "smiles" if smiles_col and text_col == smiles_col else "text",
            "smiles": text_value if smiles_col and text_col == smiles_col else None,
            "target_name": target_col,
            "target_value": float(target_value),
            "outcome_label": "failure" if is_failure else "success",
            "success_label": int(not is_failure),
            "failure_label": int(is_failure),
            "threshold_rule": source.failure_rule,
            "threshold_value": float(threshold),
            "metadata_json": json.dumps(metadata, sort_keys=True),
        }
        normalized_rows.append(record)

    normalized = pd.DataFrame(normalized_rows)
    normalized = normalized.drop_duplicates(subset=["record_id"]).reset_index(drop=True)
    schema_info = {
        "source_name": source.name,
        "source_url": source.url,
        "rows_raw": int(len(df)),
        "rows_clean": int(len(normalized)),
        "columns_raw": original_columns,
        "text_column": text_col,
        "target_column": target_col,
        "id_column": id_col,
        "metadata_columns": metadata_cols,
        "failure_rule": source.failure_rule,
        "threshold_value": float(threshold),
        "label_counts": normalized["outcome_label"].value_counts(dropna=False).to_dict(),
    }
    return normalized, schema_info


def cap_dataset_size(df: pd.DataFrame, max_rows: int, seed: int) -> pd.DataFrame:
    if len(df) <= max_rows:
        return df.reset_index(drop=True)
    sampled, _ = safe_train_test_split(
        df,
        train_size=max_rows,
        random_state=seed,
        stratify_col="failure_label",
    )
    return sampled.reset_index(drop=True)


def bounded_split(df: pd.DataFrame, seed: int) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if df.empty:
        raise ValueError("Cannot split an empty dataset")

    df = cap_dataset_size(df, TRAIN_TARGET + VALID_TARGET + TEST_TARGET, seed)
    total = len(df)
    valid_size = min(VALID_TARGET, max(1, total // 10))
    test_size = min(TEST_TARGET, max(1, total // 10))
    train_size = total - valid_size - test_size

    if train_size <= 0:
        raise ValueError(f"Dataset too small to split after capping: total={total}")

    if train_size > MAX_TRAIN:
        train_size = MAX_TRAIN
    eval_total = total - train_size
    if eval_total > MAX_EVAL_TOTAL:
        overflow = eval_total - MAX_EVAL_TOTAL
        reducible = min(overflow, max(0, valid_size - 1))
        valid_size -= reducible
        overflow -= reducible
        reducible = min(overflow, max(0, test_size - 1))
        test_size -= reducible
        overflow -= reducible
        train_size = total - valid_size - test_size
        if overflow > 0 and train_size > 1:
            train_size = max(1, train_size - overflow)
    total = train_size + valid_size + test_size
    df = df.iloc[:total].reset_index(drop=True)

    train_df, temp_df = safe_train_test_split(
        df,
        train_size=train_size,
        random_state=seed,
        stratify_col="failure_label",
    )

    if len(temp_df) != valid_size + test_size:
        raise ValueError("Split accounting mismatch")

    if len(temp_df) == 0:
        return train_df.reset_index(drop=True), temp_df.copy(), temp_df.copy()

    if valid_size == 0:
        valid_df = temp_df.iloc[0:0].copy()
        test_df = temp_df.copy()
    elif test_size == 0:
        valid_df = temp_df.copy()
        test_df = temp_df.iloc[0:0].copy()
    else:
        valid_df, test_df = safe_train_test_split(
            temp_df,
            train_size=valid_size,
            random_state=seed,
            stratify_col="failure_label",
        )
    return train_df.reset_index(drop=True), valid_df.reset_index(drop=True), test_df.reset_index(drop=True)


def validate_schema(df: pd.DataFrame, schema_columns: Sequence[str]) -> Dict[str, Any]:
    missing = [col for col in schema_columns if col not in df.columns]
    null_rates = {col: float(df[col].isna().mean()) for col in schema_columns if col in df.columns}
    duplicate_record_ids = int(df["record_id"].duplicated().sum()) if "record_id" in df.columns else None
    return {
        "schema_ok": not missing,
        "missing_columns": missing,
        "null_rates": null_rates,
        "duplicate_record_ids": duplicate_record_ids,
    }


def write_dataframe_outputs(df: pd.DataFrame, stem: str, output_dir: Path) -> Dict[str, str]:
    ensure_dir(output_dir)
    csv_path = output_dir / f"{stem}.csv"
    df.to_csv(csv_path, index=False, quoting=csv.QUOTE_MINIMAL)
    written = {"csv": str(csv_path)}
    try:
        parquet_path = output_dir / f"{stem}.parquet"
        df.to_parquet(parquet_path, index=False)
        written["parquet"] = str(parquet_path)
    except Exception as exc:
        written["parquet_error"] = f"{type(exc).__name__}: {exc}"
    return written


def detect_research_seed(df: pd.DataFrame, per_source_stats: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if df.empty or "source_dataset" not in df.columns:
        return None
    summary = (
        df.groupby("source_dataset", dropna=False)["failure_label"]
        .agg(["mean", "count"])
        .rename(columns={"mean": "failure_rate", "count": "n"})
        .reset_index()
    )
    if len(summary) < 2:
        return None
    if summary["failure_rate"].max() - summary["failure_rate"].min() < 0.30:
        return None
    high = summary.sort_values("failure_rate", ascending=False).iloc[0].to_dict()
    low = summary.sort_values("failure_rate", ascending=True).iloc[0].to_dict()
    return {
        "title": "Failure labels vary sharply across public chemistry datasets after unified normalization",
        "summary": (
            f"After applying one common record schema and median-based label derivation, "
            f"{high['source_dataset']} shows a failure rate of {high['failure_rate']:.3f} "
            f"while {low['source_dataset']} is at {low['failure_rate']:.3f}. "
            f"This suggests label semantics are strongly dataset-dependent even before modeling."
        ),
        "seed_type": "broken_assumption",
        "trigger": "Cross-dataset failure-rate gap exceeded 0.30 after normalization",
        "follow_up_questions": [
            "Does the gap persist if labels are derived from domain-specific thresholds instead of medians?",
            "Are metadata covariates shifting enough to explain the apparent failure-rate inversion?",
            "Would a model trained on one source miscalibrate badly on another because of label construction?",
        ],
        "tags": ["chemistry", "dataset_shift", "labeling", "negative_result"],
        "confidence": 0.62,
        "evidence_paths": ["normalized/all_records.csv", "results.json"],
    }


def main() -> int:
    np.random.seed(SEED)
    output_normalized = PROJECT_ROOT / "normalized"
    output_splits = PROJECT_ROOT / "splits"
    output_cache = PROJECT_ROOT / "downloads"
    ensure_dir(output_normalized)
    ensure_dir(output_splits)
    ensure_dir(output_cache)

    results: Dict[str, Any] = {
        "status": "started",
        "seed": SEED,
        "environment": detect_environment(),
        "sources_attempted": [],
        "sources_loaded": [],
        "source_errors": [],
        "artifacts": {},
    }

    unified_frames: List[pd.DataFrame] = []
    source_summaries: List[Dict[str, Any]] = []

    for source in SOURCE_CONFIGS:
        results["sources_attempted"].append(source.name)
        try:
            csv_path = fetch_csv(source, output_cache)
            raw_df = read_source_csv(csv_path)
            safe_print(f"[inspect] {source.name}: rows={len(raw_df)} cols={list(map(str, raw_df.columns))}")
            normalized_df, summary = normalize_source(raw_df, source)
            written = write_dataframe_outputs(normalized_df, source.name, output_normalized)
            summary["artifacts"] = written
            unified_frames.append(normalized_df)
            source_summaries.append(summary)
            results["sources_loaded"].append(source.name)
            safe_print(f"[ok] {source.name}: cleaned_rows={len(normalized_df)}")
        except (HTTPError, URLError, TimeoutError, ValueError, OSError, pd.errors.ParserError) as exc:
            error_message = f"{type(exc).__name__}: {exc}"
            results["source_errors"].append({"source": source.name, "error": error_message})
            safe_print(f"[warn] Failed to load {source.name}: {error_message}")
        except Exception as exc:
            error_message = f"{type(exc).__name__}: {exc}"
            results["source_errors"].append(
                {"source": source.name, "error": error_message, "traceback": traceback.format_exc(limit=3)}
            )
            safe_print(f"[warn] Unexpected failure for {source.name}: {error_message}")

    if not unified_frames:
        results["status"] = "failed"
        results["error"] = "No datasets could be downloaded and normalized"
        (PROJECT_ROOT / "results.json").write_text(
            json.dumps(make_jsonable(results), indent=2, sort_keys=True), encoding="utf-8"
        )
        return 1

    unified = pd.concat(unified_frames, ignore_index=True)
    unified = unified.drop_duplicates(subset=["record_id"]).reset_index(drop=True)

    expected_schema = [
        "record_id",
        "source_dataset",
        "source_url",
        "domain",
        "task_type",
        "entity_text",
        "entity_type",
        "smiles",
        "target_name",
        "target_value",
        "outcome_label",
        "success_label",
        "failure_label",
        "threshold_rule",
        "threshold_value",
        "metadata_json",
    ]
    validation = validate_schema(unified, expected_schema)
    if not validation["schema_ok"]:
        results["status"] = "failed"
        results["schema_validation"] = validation
        (PROJECT_ROOT / "results.json").write_text(
            json.dumps(make_jsonable(results), indent=2, sort_keys=True), encoding="utf-8"
        )
        return 1

    unified_artifacts = write_dataframe_outputs(unified, "all_records", output_normalized)
    train_df, valid_df, test_df = bounded_split(unified, SEED)
    split_artifacts = {
        "train": write_dataframe_outputs(train_df, "train", output_splits),
        "valid": write_dataframe_outputs(valid_df, "valid", output_splits),
        "test": write_dataframe_outputs(test_df, "test", output_splits),
    }

    schema_spec = {
        "version": 1,
        "primary_key": "record_id",
        "columns": [
            {"name": "record_id", "dtype": "string", "description": "Unique normalized experiment record id"},
            {"name": "source_dataset", "dtype": "string", "description": "Origin dataset identifier"},
            {"name": "source_url", "dtype": "string", "description": "Public download URL used for the source"},
            {"name": "domain", "dtype": "string", "description": "High-level domain such as chemistry or materials"},
            {"name": "task_type", "dtype": "string", "description": "Task family inferred from the source"},
            {"name": "entity_text", "dtype": "string", "description": "Primary experiment or molecule representation"},
            {"name": "entity_type", "dtype": "string", "description": "Representation type for entity_text"},
            {"name": "smiles", "dtype": "string", "description": "SMILES string when available"},
            {"name": "target_name", "dtype": "string", "description": "Observed measurement column name from the source"},
            {"name": "target_value", "dtype": "float64", "description": "Observed numeric measurement"},
            {"name": "outcome_label", "dtype": "string", "description": "Success/failure label after normalization"},
            {"name": "success_label", "dtype": "int64", "description": "Binary success indicator"},
            {"name": "failure_label", "dtype": "int64", "description": "Binary failure indicator"},
            {"name": "threshold_rule", "dtype": "string", "description": "Rule used to derive failure labels"},
            {"name": "threshold_value", "dtype": "float64", "description": "Numeric threshold used by threshold_rule"},
            {"name": "metadata_json", "dtype": "string", "description": "Serialized metadata fields carried through normalization"},
        ],
        "validation": validation,
    }
    schema_path = PROJECT_ROOT / "schema_spec.json"
    schema_path.write_text(json.dumps(make_jsonable(schema_spec), indent=2, sort_keys=True), encoding="utf-8")

    split_summary = {}
    for name, split_df in (("train", train_df), ("valid", valid_df), ("test", test_df)):
        split_summary[name] = {
            "rows": int(len(split_df)),
            "failure_rate": float(split_df["failure_label"].mean()) if len(split_df) else None,
            "sources": split_df["source_dataset"].value_counts().to_dict(),
        }

    research_seed = detect_research_seed(unified, source_summaries)
    if research_seed is not None:
        seed_path = PROJECT_ROOT / "research_seed.json"
        seed_path.write_text(json.dumps(make_jsonable(research_seed), indent=2, sort_keys=True), encoding="utf-8")
        results["research_seed"] = research_seed
        results["artifacts"]["research_seed"] = str(seed_path)

    results["status"] = "ok"
    results["schema_validation"] = validation
    results["source_summaries"] = source_summaries
    results["dataset_summary"] = {
        "total_rows": int(len(unified)),
        "failure_rate": float(unified["failure_label"].mean()),
        "sources": unified["source_dataset"].value_counts().to_dict(),
    }
    results["split_summary"] = split_summary
    results["artifacts"].update(
        {
            "normalized": unified_artifacts,
            "splits": split_artifacts,
            "schema_spec": str(schema_path),
        }
    )

    results_path = PROJECT_ROOT / "results.json"
    results_path.write_text(json.dumps(make_jsonable(results), indent=2, sort_keys=True), encoding="utf-8")
    safe_print("[done] Wrote normalized datasets, splits, schema_spec.json, and results.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        safe_print("[abort] Interrupted by user")
        raise
    except Exception as exc:
        payload = {
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
            "project_root": str(PROJECT_ROOT),
        }
        try:
            (PROJECT_ROOT / "results.json").write_text(
                json.dumps(make_jsonable(payload), indent=2, sort_keys=True), encoding="utf-8"
            )
        except Exception:
            pass
        safe_print(f"[fatal] {payload['error']}")
        raise SystemExit(1)