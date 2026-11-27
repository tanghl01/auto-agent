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
import importlib
import importlib.metadata as md
import inspect
import json
import math
import pickle
import re
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


REQUIRED_STRUCTURED_FIELDS = (
    "memory_id",
    "record_id",
    "split",
    "source_dataset",
    "domain",
    "task_type",
    "setup",
    "outcome",
    "failure_mode",
    "causal_guess",
    "reactivation_conditions",
    "uncertainty",
)

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_.:#=+-]+")


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def make_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): make_jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [make_jsonable(v) for v in value]
    if isinstance(value, tuple):
        return [make_jsonable(v) for v in value]
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(make_jsonable(payload), indent=2, sort_keys=True), encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8", newline="") as handle:
        for row in rows:
            handle.write(json.dumps(make_jsonable(row), sort_keys=True) + "\n")
            count += 1
    return count


def detect_environment() -> Dict[str, Any]:
    package_versions: Dict[str, str] = {}
    for pkg in ("numpy", "pandas", "scikit-learn", "torch", "transformers", "datasets", "accelerate", "peft"):
        try:
            package_versions[pkg] = md.version(pkg)
        except md.PackageNotFoundError:
            package_versions[pkg] = "missing"
    optional_modules: Dict[str, bool] = {}
    for mod in ("pandas", "numpy", "sklearn"):
        optional_modules[mod] = importlib.util.find_spec(mod) is not None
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
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "package_versions": package_versions,
        "optional_modules_available": optional_modules,
        "signatures": signatures,
        "cuda_available": cuda_available,
        "cuda_name": cuda_name,
    }


def infer_roots(script_path: Path) -> Dict[str, Path]:
    task_dir = script_path.resolve().parent
    exp_dir = task_dir.parent
    project_dir = exp_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "project_dir": project_dir,
    }


def resolve_task01_dir(exp_dir: Path) -> Path:
    candidates = [exp_dir / "task_01", exp_dir.parent / "task_01"]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Could not locate sibling task_01 directory required for task_02 inputs.")


def discover_split_files(task01_dir: Path) -> List[Tuple[str, Path]]:
    split_dir = task01_dir / "splits"
    candidates: List[Tuple[str, Path]] = []
    for split_name in ("train", "valid", "test"):
        csv_path = split_dir / f"{split_name}.csv"
        if csv_path.exists():
            candidates.append((split_name, csv_path))
            continue
        parquet_path = split_dir / f"{split_name}.parquet"
        if parquet_path.exists():
            candidates.append((split_name, parquet_path))
    if not candidates:
        raise FileNotFoundError("No split files found in task_01/splits.")
    return candidates


def discover_all_records_file(task01_dir: Path) -> Optional[Path]:
    csv_path = task01_dir / "normalized" / "all_records.csv"
    if csv_path.exists():
        return csv_path
    parquet_path = task01_dir / "normalized" / "all_records.parquet"
    if parquet_path.exists():
        return parquet_path
    return None


def try_import_pandas():
    spec = importlib.util.find_spec("pandas")
    if spec is None:
        return None
    import pandas as pd

    return pd


def read_csv_rows(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_rows(path: Path) -> List[Dict[str, Any]]:
    if path.suffix.lower() == ".csv":
        return read_csv_rows(path)
    if path.suffix.lower() == ".parquet":
        pd = try_import_pandas()
        if pd is None:
            raise RuntimeError(f"Parquet input {path} requires pandas, but pandas is not available.")
        frame = pd.read_parquet(path)
        return frame.to_dict(orient="records")
    raise ValueError(f"Unsupported table format: {path}")


def collect_metric_columns(columns: Sequence[str]) -> Dict[str, List[str]]:
    metric_prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    metric_columns: Dict[str, List[str]] = {}
    for prefix in metric_prefixes:
        matches = sorted([col for col in columns if str(col).startswith(prefix)])
        if matches:
            metric_columns[prefix] = matches
    return metric_columns


def parse_metadata(value: Any) -> Dict[str, Any]:
    if value is None:
        return {}
    text = str(value).strip()
    if not text:
        return {}
    try:
        obj = json.loads(text)
    except Exception:
        return {}
    if not isinstance(obj, dict):
        return {}
    return obj


def maybe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        number = float(text)
    except Exception:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def to_int_flag(value: Any) -> int:
    number = maybe_float(value)
    if number is None:
        return 0
    return int(number)


def classify_failure_mode(target_value: Optional[float], threshold_value: Optional[float], metadata: Dict[str, Any]) -> str:
    molecular_weight = maybe_float(metadata.get("Molecular Weight"))
    ring_count = maybe_float(metadata.get("Number of Rings"))
    if target_value is not None and threshold_value is not None:
        gap = threshold_value - target_value
        if gap >= 3.0:
            return "severe_underperformance"
        if gap >= 1.0:
            return "clear_underperformance"
    if molecular_weight is not None and molecular_weight >= 350:
        return "size_limited_failure"
    if ring_count is not None and ring_count >= 4:
        return "structural_complexity_failure"
    return "threshold_miss"


def infer_causal_guess(target_value: Optional[float], threshold_value: Optional[float], metadata: Dict[str, Any]) -> str:
    molecular_weight = maybe_float(metadata.get("Molecular Weight"))
    ring_count = maybe_float(metadata.get("Number of Rings"))
    gap = None if target_value is None or threshold_value is None else threshold_value - target_value
    reasons: List[str] = []
    if molecular_weight is not None and molecular_weight >= 300:
        reasons.append("high molecular weight")
    if ring_count is not None and ring_count >= 3:
        reasons.append("multiple ring structures")
    if gap is not None and gap >= 2.0:
        reasons.append("a large miss below the decision threshold")
    if not reasons:
        return "Weak evidence only; likely a threshold-sensitive failure with limited causal support in metadata."
    return "Likely driven by " + " and ".join(reasons) + "."


def infer_reactivation_conditions(metadata: Dict[str, Any], threshold_rule: str, threshold_value: Optional[float]) -> List[str]:
    molecular_weight = maybe_float(metadata.get("Molecular Weight"))
    ring_count = maybe_float(metadata.get("Number of Rings"))
    conditions: List[str] = []
    if threshold_rule:
        if threshold_value is None:
            conditions.append(f"Re-check under an updated success rule related to {threshold_rule}.")
        else:
            conditions.append(f"Re-test if conditions can move performance above the threshold of {threshold_value:.3f}.")
    if molecular_weight is not None and molecular_weight >= 300:
        conditions.append("Test lower-weight analogs or interventions that improve transport/solvation.")
    if ring_count is not None and ring_count >= 3:
        conditions.append("Test analogs with reduced ring complexity or added flexibility/polar functionality.")
    if not conditions:
        conditions.append("Re-test under altered conditions or with a nearby analog to probe threshold sensitivity.")
    return conditions


def infer_uncertainty(metadata: Dict[str, Any], target_value: Optional[float], threshold_value: Optional[float]) -> Dict[str, Any]:
    evidence_count = sum(1 for value in metadata.values() if value not in (None, "", []))
    gap = None if target_value is None or threshold_value is None else abs(target_value - threshold_value)
    level = "high"
    if evidence_count >= 2:
        level = "medium"
    if evidence_count >= 2 and gap is not None and gap >= 1.5:
        level = "low"
    rationale = f"Derived from {evidence_count} metadata fields"
    if gap is not None:
        rationale += f" and a threshold gap of {gap:.3f}"
    rationale += "."
    return {"level": level, "rationale": rationale}


def build_setup_text(row: Dict[str, Any], metadata: Dict[str, Any]) -> str:
    parts = [
        f"dataset={row.get('source_dataset', '')}",
        f"domain={row.get('domain', '')}",
        f"task={row.get('task_type', '')}",
        f"entity_type={row.get('entity_type', '')}",
    ]
    entity_text = str(row.get("entity_text", "")).strip()
    if entity_text:
        parts.append(f"entity={entity_text}")
    if metadata:
        parts.append("metadata=" + ", ".join(f"{key}={metadata[key]}" for key in sorted(metadata)))
    return "; ".join(parts)


def build_outcome_text(row: Dict[str, Any], target_value: Optional[float], threshold_value: Optional[float]) -> str:
    target_name = row.get("target_name", "target")
    parts = [f"{target_name}={target_value}" if target_value is not None else f"{target_name}=unknown"]
    parts.append(f"outcome_label={row.get('outcome_label', 'failure')}")
    if threshold_value is not None:
        parts.append(f"threshold={threshold_value}")
    return "; ".join(parts)


def build_retrieval_text(raw_record: Dict[str, Any], structured_record: Dict[str, Any]) -> str:
    pieces = [
        str(raw_record.get("record_id", "")),
        str(raw_record.get("source_dataset", "")),
        str(raw_record.get("domain", "")),
        str(raw_record.get("task_type", "")),
        str(raw_record.get("entity_text", "")),
        str(raw_record.get("outcome_summary", "")),
        str(structured_record.get("failure_mode", "")),
        str(structured_record.get("causal_guess", "")),
        " ".join(structured_record.get("reactivation_conditions", [])),
    ]
    return " | ".join(piece for piece in pieces if piece)


def tokenize(text: str) -> List[str]:
    return [token.lower() for token in TOKEN_PATTERN.findall(text)]


def build_failure_records(rows: List[Dict[str, Any]], split_name: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    raw_records: List[Dict[str, Any]] = []
    structured_records: List[Dict[str, Any]] = []
    validation_errors: List[str] = []
    for row in rows:
        if to_int_flag(row.get("failure_label")) != 1:
            continue
        metadata = parse_metadata(row.get("metadata_json"))
        target_value = maybe_float(row.get("target_value"))
        threshold_value = maybe_float(row.get("threshold_value"))
        failure_mode = classify_failure_mode(target_value, threshold_value, metadata)
        causal_guess = infer_causal_guess(target_value, threshold_value, metadata)
        reactivation_conditions = infer_reactivation_conditions(metadata, str(row.get("threshold_rule", "")), threshold_value)
        uncertainty = infer_uncertainty(metadata, target_value, threshold_value)
        raw_record = {
            "memory_id": f"raw::{row['record_id']}",
            "record_id": row["record_id"],
            "split": split_name,
            "source_dataset": row.get("source_dataset"),
            "source_url": row.get("source_url"),
            "domain": row.get("domain"),
            "task_type": row.get("task_type"),
            "entity_text": row.get("entity_text"),
            "entity_type": row.get("entity_type"),
            "smiles": row.get("smiles"),
            "target_name": row.get("target_name"),
            "target_value": target_value,
            "threshold_rule": row.get("threshold_rule"),
            "threshold_value": threshold_value,
            "outcome_label": row.get("outcome_label"),
            "metadata": metadata,
            "failure_mode_hint": failure_mode,
            "outcome_summary": build_outcome_text(row, target_value, threshold_value),
        }
        structured_record = {
            "memory_id": f"seed::{row['record_id']}",
            "record_id": row["record_id"],
            "split": split_name,
            "source_dataset": row.get("source_dataset"),
            "domain": row.get("domain"),
            "task_type": row.get("task_type"),
            "setup": build_setup_text(row, metadata),
            "outcome": build_outcome_text(row, target_value, threshold_value),
            "failure_mode": failure_mode,
            "causal_guess": causal_guess,
            "reactivation_conditions": reactivation_conditions,
            "uncertainty": uncertainty,
            "target_name": row.get("target_name"),
            "target_value": target_value,
            "threshold_rule": row.get("threshold_rule"),
            "threshold_value": threshold_value,
            "metadata": metadata,
        }
        missing = [field for field in REQUIRED_STRUCTURED_FIELDS if structured_record.get(field) in (None, "", [])]
        if missing:
            validation_errors.append(f"{row['record_id']}: missing required fields {missing}")
        raw_records.append(raw_record)
        structured_records.append(structured_record)
    return raw_records, structured_records, validation_errors


def build_retrieval_index(structured_records: List[Dict[str, Any]], raw_records: List[Dict[str, Any]], output_dir: Path) -> Dict[str, Any]:
    raw_by_id = {record["record_id"]: record for record in raw_records}
    items: List[Dict[str, Any]] = []
    doc_freq: Counter[str] = Counter()
    term_freqs: Dict[str, Counter[str]] = {}
    for structured in structured_records:
        raw = raw_by_id[structured["record_id"]]
        text = build_retrieval_text(raw, structured)
        tokens = tokenize(text)
        counts = Counter(tokens)
        term_freqs[structured["memory_id"]] = counts
        for token in counts:
            doc_freq[token] += 1
        items.append(
            {
                "memory_id": structured["memory_id"],
                "record_id": structured["record_id"],
                "split": structured["split"],
                "text": text,
                "token_count": len(tokens),
            }
        )
    total_docs = len(items)
    vocabulary = sorted(doc_freq)
    idf = {token: math.log((1 + total_docs) / (1 + doc_freq[token])) + 1.0 for token in vocabulary}
    norms: Dict[str, float] = {}
    weighted_terms: Dict[str, Dict[str, float]] = {}
    inverted_index: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
    for item in items:
        memory_id = item["memory_id"]
        counts = term_freqs[memory_id]
        weights: Dict[str, float] = {}
        norm_sq = 0.0
        for token, tf in counts.items():
            weight = float(tf) * idf[token]
            weights[token] = weight
            norm_sq += weight * weight
            inverted_index[token].append((memory_id, weight))
        weighted_terms[memory_id] = weights
        norms[memory_id] = math.sqrt(norm_sq) if norm_sq > 0 else 1.0
    metadata = {
        "index_type": "manual_tfidf_inverted_index",
        "item_count": total_docs,
        "fields_indexed": ["record_id", "source_dataset", "domain", "task_type", "entity_text", "outcome_summary", "failure_mode", "causal_guess", "reactivation_conditions"],
        "items": items,
        "idf": idf,
        "doc_norms": norms,
        "inverted_index": {token: postings for token, postings in sorted(inverted_index.items())},
    }
    with (output_dir / "memory_index.pkl").open("wb") as handle:
        pickle.dump(metadata, handle)
    write_json(output_dir / "memory_index_metadata.json", metadata)
    return metadata


def mean(values: List[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def quantile(values: List[float], q: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return ordered[low]
    fraction = position - low
    return ordered[low] * (1.0 - fraction) + ordered[high] * fraction


def summarize_failure_patterns(structured_records: List[Dict[str, Any]], raw_records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    raw_by_id = {record["record_id"]: record for record in raw_records}
    ring_low: List[float] = []
    ring_high: List[float] = []
    mw_values: List[float] = []
    severity_by_weight: List[Tuple[float, float]] = []
    for structured in structured_records:
        raw = raw_by_id[structured["record_id"]]
        metadata = raw.get("metadata", {})
        target_value = maybe_float(raw.get("target_value"))
        ring_count = maybe_float(metadata.get("Number of Rings"))
        molecular_weight = maybe_float(metadata.get("Molecular Weight"))
        if target_value is not None and ring_count is not None:
            if ring_count <= 1:
                ring_low.append(target_value)
            if ring_count >= 4:
                ring_high.append(target_value)
        if molecular_weight is not None and target_value is not None:
            mw_values.append(molecular_weight)
            severity_by_weight.append((molecular_weight, target_value))
    seeds: List[Dict[str, Any]] = []
    if len(ring_low) >= 10 and len(ring_high) >= 10:
        ring_gap = mean(ring_low) - mean(ring_high)
        if ring_gap is not None and ring_gap >= 1.5:
            seeds.append(
                {
                    "title": "High-ring failures are markedly more severe",
                    "summary": "Failed compounds with many rings sit much farther below the threshold than low-ring failures, suggesting structural complexity may intensify failure severity rather than just failure frequency.",
                    "seed_type": "subgroup_effect",
                    "trigger": f"Mean target gap between <=1 ring and >=4 rings is {ring_gap:.3f}.",
                    "follow_up_questions": [
                        "Does ring count remain predictive after accounting for molecular weight?",
                        "Can ring-simplifying edits rescue near-threshold failures more often than other edits?",
                    ],
                    "tags": ["failure_memory", "chemistry", "structural_complexity"],
                    "confidence": "medium",
                    "evidence_paths": ["structured_failure_seed_bank.jsonl", "raw_failure_log.jsonl"],
                }
            )
    if len(severity_by_weight) >= 20:
        q1 = quantile(mw_values, 0.25)
        q3 = quantile(mw_values, 0.75)
        if q1 is not None and q3 is not None and q3 > q1:
            light = [target for weight, target in severity_by_weight if weight <= q1]
            heavy = [target for weight, target in severity_by_weight if weight >= q3]
            if len(light) >= 10 and len(heavy) >= 10:
                weight_gap = mean(light) - mean(heavy)
                if weight_gap is not None and weight_gap >= 1.5:
                    seeds.append(
                        {
                            "title": "Heavy failed compounds appear disproportionately severe",
                            "summary": "Failed compounds in the top molecular-weight quartile have substantially worse target values than those in the bottom quartile, consistent with size-linked limitations.",
                            "seed_type": "negative_result_pattern",
                            "trigger": f"Mean target gap between low- and high-weight failed quartiles is {weight_gap:.3f}.",
                            "follow_up_questions": [
                                "Is the effect robust after stratifying by ring count?",
                                "Would lower-weight analog proposals outperform other rescue strategies?",
                            ],
                            "tags": ["failure_memory", "chemistry", "molecular_weight"],
                            "confidence": "medium",
                            "evidence_paths": ["structured_failure_seed_bank.jsonl", "raw_failure_log.jsonl"],
                        }
                    )
    return seeds


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    results_path = task_dir / "results.json"
    try:
        roots = infer_roots(Path(__file__))
        task01_dir = resolve_task01_dir(roots["exp_dir"])
        split_files = discover_split_files(task01_dir)
        all_records_path = discover_all_records_file(task01_dir)
        environment = detect_environment()

        safe_print(f"[info] task_dir={task_dir}")
        safe_print(f"[info] task01_dir={task01_dir}")

        combined_rows: List[Dict[str, Any]] = []
        split_row_counts: Dict[str, int] = {}
        input_schema: Dict[str, Any] = {"splits": {}, "all_records": None}
        for split_name, path in split_files:
            safe_print(f"[load] split={split_name} path={path}")
            rows = load_rows(path)
            if not rows:
                raise ValueError(f"Loaded zero rows from {path}")
            for row in rows:
                row["split"] = split_name
            combined_rows.extend(rows)
            split_row_counts[split_name] = len(rows)
            columns = list(rows[0].keys())
            input_schema["splits"][split_name] = {
                "path": str(path.resolve()),
                "rows": len(rows),
                "columns": columns,
                "metric_columns": collect_metric_columns(columns),
            }

        required_input_cols = {"record_id", "source_dataset", "domain", "task_type", "entity_text", "target_name", "target_value", "outcome_label", "failure_label", "threshold_rule", "threshold_value", "metadata_json"}
        discovered_columns = set(combined_rows[0].keys())
        missing_input_cols = sorted(required_input_cols - discovered_columns)
        if missing_input_cols:
            raise ValueError(f"Missing required input columns: {missing_input_cols}")

        if all_records_path is not None:
            all_rows = load_rows(all_records_path)
            if all_rows:
                all_columns = list(all_rows[0].keys())
                input_schema["all_records"] = {
                    "path": str(all_records_path.resolve()),
                    "rows": len(all_rows),
                    "columns": all_columns,
                    "metric_columns": collect_metric_columns(all_columns),
                }

        raw_records_all: List[Dict[str, Any]] = []
        structured_records_all: List[Dict[str, Any]] = []
        validation_errors: List[str] = []
        failures_by_split: Dict[str, int] = {}

        grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for row in combined_rows:
            grouped[row["split"]].append(row)

        for split_name in sorted(grouped):
            raw_records, structured_records, errors = build_failure_records(grouped[split_name], split_name)
            raw_records_all.extend(raw_records)
            structured_records_all.extend(structured_records)
            validation_errors.extend(errors)
            failures_by_split[split_name] = len(raw_records)
            safe_print(f"[build] split={split_name} failed_records={len(raw_records)}")

        raw_path = task_dir / "raw_failure_log.jsonl"
        structured_path = task_dir / "structured_failure_seed_bank.jsonl"
        raw_count = write_jsonl(raw_path, raw_records_all)
        structured_count = write_jsonl(structured_path, structured_records_all)
        retrieval_index_metadata = build_retrieval_index(structured_records_all, raw_records_all, task_dir)

        failure_record_ids = {str(row["record_id"]) for row in combined_rows if to_int_flag(row.get("failure_label")) == 1}
        raw_record_ids = {str(row["record_id"]) for row in raw_records_all}
        structured_record_ids = {str(row["record_id"]) for row in structured_records_all}
        missing_field_counts: Dict[str, int] = {}
        for field in REQUIRED_STRUCTURED_FIELDS:
            missing_field_counts[field] = sum(1 for row in structured_records_all if row.get(field) in (None, "", []))

        coverage = {
            "failed_input_records": len(failure_record_ids),
            "raw_failure_log_records": raw_count,
            "structured_failure_seed_records": structured_count,
            "raw_missing_record_ids": sorted(failure_record_ids - raw_record_ids),
            "structured_missing_record_ids": sorted(failure_record_ids - structured_record_ids),
            "unexpected_raw_record_ids": sorted(raw_record_ids - failure_record_ids),
            "unexpected_structured_record_ids": sorted(structured_record_ids - failure_record_ids),
        }

        failure_mode_counts = dict(Counter(row["failure_mode"] for row in structured_records_all))
        research_seeds = summarize_failure_patterns(structured_records_all, raw_records_all)
        if len(research_seeds) == 1:
            write_json(task_dir / "research_seed.json", research_seeds[0])
        elif len(research_seeds) > 1:
            write_json(task_dir / "research_seeds.json", research_seeds)

        results = {
            "status": "ok" if not validation_errors and not coverage["raw_missing_record_ids"] and not coverage["structured_missing_record_ids"] else "warning",
            "task": "failure_memory_construction",
            "project_root": str(roots["project_dir"]),
            "task_dir": str(task_dir),
            "inputs": {
                "task01_dir": str(task01_dir),
                "split_row_counts": split_row_counts,
                "failures_by_split": failures_by_split,
                "input_schema": input_schema,
            },
            "outputs": {
                "raw_failure_log_jsonl": str(raw_path.resolve()),
                "structured_failure_seed_bank_jsonl": str(structured_path.resolve()),
                "memory_index_metadata_json": str((task_dir / "memory_index_metadata.json").resolve()),
                "memory_index_pkl": str((task_dir / "memory_index.pkl").resolve()),
            },
            "metrics": {
                "coverage": coverage,
                "structured_schema": {
                    "required_fields": list(REQUIRED_STRUCTURED_FIELDS),
                    "missing_field_counts": missing_field_counts,
                    "validation_errors": validation_errors,
                    "schema_ok": not validation_errors and all(count == 0 for count in missing_field_counts.values()),
                },
                "failure_mode_counts": failure_mode_counts,
                "retrieval_index": {
                    "index_type": retrieval_index_metadata["index_type"],
                    "item_count": retrieval_index_metadata["item_count"],
                    "fields_indexed": retrieval_index_metadata["fields_indexed"],
                },
            },
            "environment": environment,
        }
        if research_seeds:
            results["research_seeds"] = research_seeds
        write_json(results_path, results)
        safe_print(f"[done] raw={raw_count} structured={structured_count} results={results_path}")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "task": "failure_memory_construction",
            "task_dir": str(task_dir),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, error_payload)
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())