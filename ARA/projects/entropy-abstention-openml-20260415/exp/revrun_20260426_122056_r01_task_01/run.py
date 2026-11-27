#!/usr/bin/env python3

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
import json
import math
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def safe_print(*args: object, **kwargs: object) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent.parent


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def find_candidate_roots(start: Path) -> List[Path]:
    roots = []
    for p in [start, start.parent, start.parent.parent]:
        if p.exists():
            roots.append(p)
    return roots


def discover_output_dirs() -> List[Path]:
    candidates = []
    for base in find_candidate_roots(ROOT):
        for name in ["task_02/outputs", "outputs", "task_01/outputs"]:
            p = base / name
            if p.exists() and p.is_dir():
                candidates.append(p)
    seen = set()
    uniq = []
    for p in candidates:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            uniq.append(rp)
    return uniq


def load_csv_header(path: Path) -> List[str]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        try:
            return next(reader)
        except StopIteration:
            return []


def load_csv_rows(path: Path, limit: Optional[int] = None) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        for i, row in enumerate(reader):
            rows.append(row)
            if limit is not None and i + 1 >= limit:
                break
        return rows


def parse_probability_columns(cols: List[str]) -> List[str]:
    prob_cols = [c for c in cols if c.startswith("prob_")]
    def sort_key(name: str) -> Tuple[int, str]:
        m = re.search(r"(\d+)(?:_(\d+))?$", name)
        if m:
            return (int(m.group(1)), name)
        return (10**9, name)
    return sorted(prob_cols, key=sort_key)


def summarize_numeric(values: List[float]) -> Dict[str, Any]:
    if not values:
        return {}
    values = [v for v in values if v is not None and not math.isnan(v)]
    if not values:
        return {}
    values_sorted = sorted(values)
    n = len(values_sorted)
    mean = sum(values_sorted) / n
    med = values_sorted[n // 2] if n % 2 else 0.5 * (values_sorted[n // 2 - 1] + values_sorted[n // 2])
    return {
        "min": values_sorted[0],
        "max": values_sorted[-1],
        "mean": mean,
        "median": med,
    }


def safe_float(x: Any) -> Optional[float]:
    try:
        if x is None or x == "":
            return None
        return float(x)
    except Exception:
        return None


@dataclass
class ArtifactRecord:
    dataset_slug: str
    dataset_name: str = ""
    data_id: Optional[int] = None
    model_name: str = ""
    split_name: str = ""
    prediction_csv: Optional[Path] = None
    score_csv: Optional[Path] = None
    outputs_npz: Optional[Path] = None
    log_json: Optional[Path] = None
    n_rows: Optional[int] = None
    header: List[str] = field(default_factory=list)
    prob_columns: List[str] = field(default_factory=list)
    has_row_index: bool = False
    has_true_label: bool = False
    has_pred_label: bool = False
    has_probabilities: bool = False
    has_scores: bool = False
    row_index_unique: Optional[bool] = None
    probability_row_sum_min: Optional[float] = None
    probability_row_sum_max: Optional[float] = None
    label_mismatch_count: Optional[int] = None
    validation_status: str = "unknown"
    issues: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


def inspect_prediction_csv(path: Path) -> Dict[str, Any]:
    rows = load_csv_rows(path)
    header = load_csv_header(path)
    prob_cols = parse_probability_columns(header)
    has_row_index = "row_index" in header
    has_true_label = "true_label" in header or "true_label_index" in header
    has_pred_label = "pred_label" in header or "pred_label_index" in header
    sums = []
    label_mismatches = 0
    row_indices = []
    for row in rows:
        if "row_index" in row and row["row_index"] not in ("", None):
            row_indices.append(row["row_index"])
        if "true_label_index" in row and "pred_label_index" in row:
            if row["true_label_index"] != row["pred_label_index"]:
                label_mismatches += 1
        elif "true_label" in row and "pred_label" in row:
            if row["true_label"] != row["pred_label"]:
                label_mismatches += 1
        if prob_cols:
            probs = [safe_float(row.get(c)) for c in prob_cols]
            if all(v is not None for v in probs):
                sums.append(sum(probs))  # type: ignore[arg-type]
    unique = None
    if row_indices:
        unique = len(set(row_indices)) == len(row_indices)
    return {
        "n_rows": len(rows),
        "header": header,
        "prob_columns": prob_cols,
        "has_row_index": has_row_index,
        "has_true_label": has_true_label,
        "has_pred_label": has_pred_label,
        "has_probabilities": bool(prob_cols),
        "row_index_unique": unique,
        "probability_row_sum_min": min(sums) if sums else None,
        "probability_row_sum_max": max(sums) if sums else None,
        "label_mismatch_count": label_mismatches if rows else None,
    }


def inspect_scores_csv(path: Path) -> Dict[str, Any]:
    header = load_csv_header(path)
    rows = load_csv_rows(path)
    metrics = {}
    for h in header:
        vals = []
        for row in rows:
            v = safe_float(row.get(h))
            if v is not None:
                vals.append(v)
        if vals:
            metrics[h] = summarize_numeric(vals)
    return {"header": header, "n_rows": len(rows), "metrics": metrics}


def inspect_model_log(path: Path) -> Dict[str, Any]:
    try:
        return read_json(path)
    except Exception as e:
        return {"_error": str(e)}


def validate_run(rec: ArtifactRecord) -> None:
    if not rec.prediction_csv or not rec.prediction_csv.exists():
        rec.issues.append("missing_prediction_csv")
    if rec.prediction_csv and rec.prediction_csv.exists():
        try:
            pred = inspect_prediction_csv(rec.prediction_csv)
            rec.n_rows = pred["n_rows"]
            rec.header = pred["header"]
            rec.prob_columns = pred["prob_columns"]
            rec.has_row_index = pred["has_row_index"]
            rec.has_true_label = pred["has_true_label"]
            rec.has_pred_label = pred["has_pred_label"]
            rec.has_probabilities = pred["has_probabilities"]
            rec.row_index_unique = pred["row_index_unique"]
            rec.probability_row_sum_min = pred["probability_row_sum_min"]
            rec.probability_row_sum_max = pred["probability_row_sum_max"]
            rec.label_mismatch_count = pred["label_mismatch_count"]
            if not rec.has_row_index:
                rec.issues.append("missing_row_index")
            if not rec.has_true_label:
                rec.issues.append("missing_true_label")
            if not rec.has_pred_label:
                rec.issues.append("missing_pred_label")
            if not rec.has_probabilities:
                rec.issues.append("missing_probability_columns")
            if rec.row_index_unique is False:
                rec.issues.append("row_index_not_unique")
            if rec.probability_row_sum_min is not None and (abs(rec.probability_row_sum_min - 1.0) > 1e-3 or abs(rec.probability_row_sum_max - 1.0) > 1e-3):
                rec.issues.append("probabilities_do_not_sum_to_one")
        except Exception as e:
            rec.issues.append(f"prediction_parse_error:{e}")
    if rec.score_csv and rec.score_csv.exists():
        try:
            score = inspect_scores_csv(rec.score_csv)
            rec.has_scores = True
            rec.metadata["score_header"] = score["header"]
            rec.metadata["score_metrics"] = score["metrics"]
        except Exception as e:
            rec.issues.append(f"score_parse_error:{e}")
    if rec.log_json and rec.log_json.exists():
        rec.metadata["model_log"] = inspect_model_log(rec.log_json)
    if rec.prediction_csv and rec.score_csv and rec.prediction_csv.exists() and rec.score_csv.exists():
        rec.validation_status = "ok" if not rec.issues else "partial"
    elif rec.prediction_csv and rec.prediction_csv.exists():
        rec.validation_status = "partial" if not rec.issues else "broken"
    else:
        rec.validation_status = "broken"


def infer_from_path(path: Path) -> Optional[ArtifactRecord]:
    parts = path.parts
    if "outputs" not in parts:
        return None
    idx = parts.index("outputs")
    if len(parts) < idx + 4:
        return None
    dataset_slug = parts[idx + 1]
    model_name = parts[idx + 2]
    category = parts[idx + 3]
    if category not in {"predictions", "scores"}:
        return None
    split_name = path.stem.replace("_predictions", "").replace("_scores", "").replace("_outputs", "")
    rec = ArtifactRecord(dataset_slug=dataset_slug, model_name=model_name, split_name=split_name)
    if category == "predictions":
        if path.suffix == ".csv":
            rec.prediction_csv = path
        elif path.suffix == ".npz":
            rec.outputs_npz = path
    elif category == "scores" and path.suffix == ".csv":
        rec.score_csv = path
    return rec


def collect_artifacts(roots: List[Path]) -> Dict[Tuple[str, str, str], ArtifactRecord]:
    records: Dict[Tuple[str, str, str], ArtifactRecord] = {}
    for root in roots:
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix not in {".csv", ".json", ".npz"}:
                continue
            rec = infer_from_path(path)
            if rec is None:
                continue
            key = (rec.dataset_slug, rec.model_name, rec.split_name)
            if key not in records:
                records[key] = rec
            existing = records[key]
            if rec.prediction_csv:
                existing.prediction_csv = rec.prediction_csv
            if rec.score_csv:
                existing.score_csv = rec.score_csv
            if rec.outputs_npz:
                existing.outputs_npz = rec.outputs_npz
            log_path = path.parent.parent / "logs" / "model_log.json"
            if log_path.exists():
                existing.log_json = log_path
    return records


def attach_dataset_metadata(records: Dict[Tuple[str, str, str], ArtifactRecord]) -> Dict[str, Any]:
    dataset_meta = {}
    manifest_paths = []
    for candidate in [ROOT, ROOT.parent, ROOT.parent.parent]:
        for path in candidate.rglob("manifest.json"):
            manifest_paths.append(path)
    for path in manifest_paths:
        try:
            obj = read_json(path)
        except Exception:
            continue
        if isinstance(obj, dict) and "datasets" in obj:
            for ds in obj.get("datasets", []):
                slug = ds.get("dataset_slug")
                if slug:
                    dataset_meta[slug] = ds
    for rec in records.values():
        ds = dataset_meta.get(rec.dataset_slug, {})
        rec.dataset_name = ds.get("dataset_name", rec.dataset_slug)
        rec.data_id = ds.get("data_id")
        rec.metadata["dataset_manifest"] = ds
    return {"dataset_meta": dataset_meta, "manifest_paths": [str(p) for p in manifest_paths]}


def make_research_seeds(records: List[ArtifactRecord]) -> List[Dict[str, Any]]:
    seeds = []
    for rec in records:
        trigger = None
        if rec.probability_row_sum_min is not None and (abs(rec.probability_row_sum_min - 1.0) > 1e-3 or abs(rec.probability_row_sum_max - 1.0) > 1e-3):
            trigger = "probabilities_do_not_sum_to_one"
        elif rec.row_index_unique is False:
            trigger = "duplicate_row_index"
        elif rec.label_mismatch_count not in (None, 0):
            trigger = "predicted_labels_do_not_match_true_labels"
        if trigger:
            seeds.append({
                "title": f"Artifact integrity issue for {rec.dataset_slug}/{rec.model_name}/{rec.split_name}",
                "summary": "Stored prediction artifacts do not satisfy one or more expected consistency checks, which may indicate a broken run, truncated export, or schema drift.",
                "seed_type": "artifact_integrity_break",
                "trigger": trigger,
                "follow_up_questions": [
                    "Did the original run export both prediction CSVs and score CSVs for this split?",
                    "Was the probability tensor exported with the same row ordering as the labels?",
                    "Did any postprocessing step alter the number of rows or class columns?",
                ],
                "tags": ["artifacts", "validation", "inventory"],
                "confidence": 0.9,
                "evidence_paths": [str(p) for p in [rec.prediction_csv, rec.score_csv, rec.log_json] if p],
            })
    return seeds


def main() -> int:
    safe_print("Scanning experiment artifacts...")
    roots = discover_output_dirs()
    if not roots:
        safe_print("No output roots found.")
    else:
        safe_print("Roots:", ", ".join(str(r) for r in roots))
    records = collect_artifacts(roots)
    meta = attach_dataset_metadata(records)
    for rec in records.values():
        validate_run(rec)
    recs = sorted(records.values(), key=lambda r: (r.dataset_slug, r.model_name, r.split_name))

    inventory_rows = []
    usable_runs = []
    for rec in recs:
        inventory_rows.append({
            "dataset_slug": rec.dataset_slug,
            "dataset_name": rec.dataset_name,
            "data_id": rec.data_id,
            "model_name": rec.model_name,
            "split_name": rec.split_name,
            "validation_status": rec.validation_status,
            "n_rows": rec.n_rows,
            "has_probabilities": rec.has_probabilities,
            "has_row_index": rec.has_row_index,
            "has_true_label": rec.has_true_label,
            "has_pred_label": rec.has_pred_label,
            "row_index_unique": rec.row_index_unique,
            "probability_row_sum_min": rec.probability_row_sum_min,
            "probability_row_sum_max": rec.probability_row_sum_max,
            "prediction_csv": str(rec.prediction_csv) if rec.prediction_csv else "",
            "score_csv": str(rec.score_csv) if rec.score_csv else "",
            "outputs_npz": str(rec.outputs_npz) if rec.outputs_npz else "",
            "log_json": str(rec.log_json) if rec.log_json else "",
            "issues": ";".join(rec.issues),
        })
        if rec.validation_status == "ok" and rec.prediction_csv and rec.has_probabilities and rec.has_true_label and rec.has_row_index:
            usable_runs.append({
                "dataset_slug": rec.dataset_slug,
                "dataset_name": rec.dataset_name,
                "data_id": rec.data_id,
                "model_name": rec.model_name,
                "split_name": rec.split_name,
                "prediction_csv": str(rec.prediction_csv),
                "score_csv": str(rec.score_csv) if rec.score_csv else "",
                "outputs_npz": str(rec.outputs_npz) if rec.outputs_npz else "",
                "log_json": str(rec.log_json) if rec.log_json else "",
                "n_rows": rec.n_rows,
                "probability_columns": rec.prob_columns,
            })

    inventory_csv = ROOT / "inventory.csv"
    usable_json = ROOT / "usable_runs.json"
    inventory_json = ROOT / "inventory.json"
    write_csv(inventory_csv, inventory_rows, list(inventory_rows[0].keys()) if inventory_rows else [
        "dataset_slug", "dataset_name", "data_id", "model_name", "split_name", "validation_status"
    ])
    write_json(usable_json, usable_runs)
    write_json(inventory_json, {
        "artifacts_indexed": len(inventory_rows),
        "usable_runs": len(usable_runs),
        "records": inventory_rows,
    })

    status_counts = defaultdict(int)
    for row in inventory_rows:
        status_counts[row["validation_status"]] += 1

    broken = [row for row in inventory_rows if row["validation_status"] != "ok"]
    research_seeds = make_research_seeds([records[(r["dataset_slug"], r["model_name"], r["split_name"])] for r in broken if (r["dataset_slug"], r["model_name"], r["split_name"]) in records])
    if research_seeds:
        write_json(ROOT / "research_seeds.json", research_seeds)

    results = {
        "status": "success",
        "project_root": str(PROJECT_ROOT),
        "script_dir": str(ROOT),
        "artifact_roots": [str(r) for r in roots],
        "indexed_artifacts": len(inventory_rows),
        "usable_runs": len(usable_runs),
        "status_counts": dict(status_counts),
        "outputs": {
            "inventory_csv": str(inventory_csv),
            "inventory_json": str(inventory_json),
            "usable_runs_json": str(usable_json),
        },
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
        results["research_seed_count"] = len(research_seeds)
    write_json(ROOT / "results.json", results)
    safe_print(f"Indexed {len(inventory_rows)} artifact runs; usable={len(usable_runs)}.")
    if research_seeds:
        safe_print(f"Saved {len(research_seeds)} research seed(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())