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
import sys
import traceback
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def find_project_root(start: Path) -> Path:
    for candidate in [start.resolve(), *start.resolve().parents]:
        if candidate.name == "lora-rank-study" and candidate.parent.name == "projects":
            return candidate
    raise RuntimeError("Could not locate project root from __file__")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(read_text(path))


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({name: serialize_csv_value(row.get(name, "")) for name in fieldnames})


def serialize_csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True)
    return value


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalize_dataset(value: Any) -> str:
    text = normalize_text(value).lower().replace("-", "_")
    mapping = {
        "sst2": "sst2",
        "sst_2": "sst2",
        "sst-2": "sst2",
        "glue/sst2": "sst2",
    }
    return mapping.get(text, text)


def normalize_backbone(value: Any) -> str:
    return normalize_text(value).lower()


def normalize_method(value: Any) -> str:
    text = normalize_text(value).lower().replace("-", "_").replace(" ", "_")
    mapping = {
        "full_finetuning": "full_ft",
        "full_ft": "full_ft",
        "full_fine_tuning": "full_ft",
        "full": "full_ft",
        "finetuning": "full_ft",
        "lora_r4": "lora_r4",
        "lora": "lora_r4",
        "lora_rank_4": "lora_r4",
        "lora_rank4": "lora_r4",
        "adapter": "adapter",
        "adapters": "adapter",
        "adapter_tuning": "adapter",
        "prefix": "prefix",
        "prefix_tuning": "prefix",
    }
    return mapping.get(text, text)


def as_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    text = normalize_text(value)
    if not text:
        return None
    try:
        return int(float(text))
    except Exception:
        return None


def as_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = normalize_text(value)
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def find_first(mapping: Dict[str, Any], aliases: Sequence[str]) -> Any:
    lower = {str(k).lower(): v for k, v in mapping.items()}
    for alias in aliases:
        if alias.lower() in lower:
            return lower[alias.lower()]
    return None


def list_json_keys(payload: Any, limit: int = 200) -> List[str]:
    seen: List[str] = []

    def visit(node: Any) -> None:
        if len(seen) >= limit:
            return
        if isinstance(node, dict):
            for key, value in node.items():
                key_text = str(key)
                if key_text not in seen:
                    seen.append(key_text)
                visit(value)
        elif isinstance(node, list):
            for item in node[:50]:
                visit(item)

    visit(payload)
    return seen


def discover_metric_keys(rows: Sequence[Dict[str, Any]]) -> List[str]:
    excluded_exact = {
        "seed",
        "shot",
        "rank",
        "n",
        "n_shot",
        "n_per_class",
        "num_samples",
        "samples",
        "sample_count",
        "few_shot_size",
        "train_size",
        "test_size",
        "attempts",
        "completed",
        "failed",
        "failure_rate",
        "unique_ranks",
        "unique_n",
        "dataset",
        "method",
        "backbone",
        "backbone_tag",
        "model",
        "model_name",
        "split_hash",
        "config_hash",
        "status",
        "source_file",
        "source_type",
        "gold_tier",
        "diagnostic_only",
        "expected_split_hash",
        "expected_config_hash",
        "seed_consistent",
        "shot_consistent",
        "rank_consistent",
        "backbone_consistent",
        "config_hash_consistent",
        "split_hash_consistent",
    }
    exact_metric_names = {
        "accuracy",
        "acc",
        "eval_accuracy",
        "test_accuracy",
        "validation_accuracy",
        "f1",
        "f1_macro",
        "macro_f1",
        "eval_loss",
        "loss",
        "precision",
        "recall",
    }
    prefixes = ("accuracy", "acc", "eval_", "test_", "metric_", "f1", "loss", "precision", "recall")
    family_prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    keys = set()
    for row in rows:
        for key, value in row.items():
            key_l = str(key).lower()
            if key_l in excluded_exact:
                continue
            if as_float(value) is None:
                continue
            if key_l in exact_metric_names or key_l.startswith(family_prefixes) or key_l.startswith(prefixes):
                keys.add(str(key))
    return sorted(keys)


def choose_primary_metric(metric_keys: Sequence[str]) -> Optional[str]:
    preferred = [
        "accuracy",
        "eval_accuracy",
        "test_accuracy",
        "acc",
        "validation_accuracy",
        "macro_f1",
        "f1_macro",
        "f1",
        "eval_loss",
        "loss",
    ]
    lower_to_original = {key.lower(): key for key in metric_keys}
    for name in preferred:
        if name in lower_to_original:
            return lower_to_original[name]
    if metric_keys:
        return metric_keys[0]
    return None


def normal_95_ci(values: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    if not values:
        return None, None
    if len(values) == 1:
        return values[0], values[0]
    mu = mean(values)
    sd = stdev(values)
    half_width = 1.96 * sd / math.sqrt(len(values))
    return mu - half_width, mu + half_width


def summarize_values(values: Sequence[float]) -> Dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "mean": None,
            "std": None,
            "ci95_low": None,
            "ci95_high": None,
        }
    ci_low, ci_high = normal_95_ci(values)
    return {
        "count": len(values),
        "mean": mean(values),
        "std": 0.0 if len(values) == 1 else stdev(values),
        "ci95_low": ci_low,
        "ci95_high": ci_high,
    }


def read_csv_rows(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def read_jsonl_rows(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                rows.append(item)
    return rows


def iter_record_dicts(payload: Any) -> Iterable[Dict[str, Any]]:
    if isinstance(payload, dict):
        yield payload
        for value in payload.values():
            yield from iter_record_dicts(value)
    elif isinstance(payload, list):
        for item in payload:
            yield from iter_record_dicts(item)


def collect_artifact_files(exp_root: Path, exclude_dirs: Optional[Sequence[Path]] = None) -> List[Path]:
    paths: List[Path] = []
    exclude_resolved = {path.resolve() for path in (exclude_dirs or [])}
    for pattern in ("*.json", "*.jsonl", "*.csv"):
        for path in exp_root.rglob(pattern):
            resolved = path.resolve()
            if any(parent == excluded for parent in [resolved.parent, *resolved.parents] for excluded in exclude_resolved):
                continue
            paths.append(resolved)
    return sorted({path for path in paths if path.is_file()})


def discover_canonical_manifest(task_dir: Path, exp_root: Path) -> Path:
    sibling = task_dir.parent / task_dir.name.replace("_task_02", "_task_01") / "canonical_grid_manifest.csv"
    if sibling.exists():
        return sibling
    candidates = sorted(exp_root.glob("revrun_*_r01_task_01/canonical_grid_manifest.csv"))
    if candidates:
        return candidates[-1]
    raise FileNotFoundError("Could not locate canonical_grid_manifest.csv")


def parse_canonical_targets(rows: Sequence[Dict[str, Any]], dataset: str, backbone: str, rank: int) -> List[Dict[str, Any]]:
    targets: List[Dict[str, Any]] = []
    for row in rows:
        if normalize_dataset(row.get("dataset")) != dataset:
            continue
        if normalize_backbone(row.get("backbone_tag")) != backbone:
            continue
        if normalize_method(row.get("method")) != "lora_r4":
            continue
        if as_int(row.get("rank")) != rank:
            continue
        targets.append(
            {
                "dataset": dataset,
                "shot": as_int(row.get("shot")),
                "seed": as_int(row.get("seed")),
                "rank": rank,
                "backbone": backbone,
                "expected_split_hash": normalize_text(row.get("split_hash")),
                "expected_config_hash": normalize_text(row.get("config_hash")),
                "canonical_status": normalize_text(row.get("status")),
                "canonical_error_mode": normalize_text(row.get("error_mode")),
                "canonical_error_message": normalize_text(row.get("error_message")),
                "canonical_artifact_ids": normalize_text(row.get("artifact_ids")),
                "canonical_artifact_tasks": normalize_text(row.get("artifact_tasks")),
                "canonical_recoverability": normalize_text(row.get("recoverability")),
            }
        )
    targets.sort(key=lambda item: ((item["shot"] or -1), (item["seed"] or -1)))
    return targets


def candidate_from_row(row: Dict[str, Any], path: Path, source_type: str) -> Optional[Dict[str, Any]]:
    dataset = normalize_dataset(find_first(row, ["dataset", "dataset_name", "name"]))
    method = normalize_method(find_first(row, ["method", "method_name"]))
    backbone = normalize_backbone(find_first(row, ["backbone", "backbone_tag", "model", "model_name"]))
    seed = as_int(find_first(row, ["seed", "random_seed", "data_seed"]))
    shot = as_int(find_first(row, ["shot", "n", "n_per_class", "n_shot", "few_shot_size"]))
    rank = as_int(find_first(row, ["rank", "lora_r", "r"]))
    split_hash = normalize_text(find_first(row, ["split_hash", "split_digest"]))
    config_hash = normalize_text(find_first(row, ["config_hash", "config_digest"]))
    status = normalize_text(find_first(row, ["status", "state"]))

    lowered_text = json.dumps(row, sort_keys=True).lower()
    if not dataset and "sst2" in lowered_text:
        dataset = "sst2"
    if not method:
        for key in ("full_finetuning", "lora_r4", "adapter", "prefix_tuning"):
            if key in lowered_text:
                method = normalize_method(key)
                break
    if method == "lora_r4" and rank is None:
        if "lora_r4" in lowered_text or '"target_lora_r": 4' in lowered_text:
            rank = 4

    metric_keys = discover_metric_keys([row])
    metrics = {key: as_float(row.get(key)) for key in metric_keys if as_float(row.get(key)) is not None}

    if not any([dataset, method, seed is not None, shot is not None, rank is not None, metrics, split_hash, config_hash]):
        return None

    return {
        "dataset": dataset,
        "method": method,
        "backbone": backbone,
        "seed": seed,
        "shot": shot,
        "rank": rank,
        "split_hash": split_hash,
        "config_hash": config_hash,
        "status": status,
        "metrics": metrics,
        "raw": row,
        "source_file": str(path),
        "source_type": source_type,
    }


def extract_candidates(files: Sequence[Path]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    schema_notes: Dict[str, Any] = {}
    for path in files:
        rel_note = str(path)
        try:
            if path.suffix.lower() == ".csv":
                rows = read_csv_rows(path)
                schema_notes[rel_note] = {
                    "type": "csv",
                    "columns": sorted(rows[0].keys()) if rows else [],
                    "row_count": len(rows),
                }
                for row in rows:
                    candidate = candidate_from_row(row, path, "csv")
                    if candidate is not None:
                        candidates.append(candidate)
            elif path.suffix.lower() == ".jsonl":
                rows = read_jsonl_rows(path)
                schema_notes[rel_note] = {
                    "type": "jsonl",
                    "columns": sorted(rows[0].keys()) if rows else [],
                    "row_count": len(rows),
                }
                for row in rows:
                    candidate = candidate_from_row(row, path, "jsonl")
                    if candidate is not None:
                        candidates.append(candidate)
            elif path.suffix.lower() == ".json":
                payload = read_json(path)
                schema_notes[rel_note] = {
                    "type": "json",
                    "keys": list_json_keys(payload),
                }
                for row in iter_record_dicts(payload):
                    candidate = candidate_from_row(row, path, "json")
                    if candidate is not None:
                        candidates.append(candidate)
        except Exception as exc:
            schema_notes[rel_note] = {"type": path.suffix.lower().lstrip("."), "error": str(exc)}
    return candidates, schema_notes


def score_candidate(
    candidate: Dict[str, Any],
    method: str,
    target: Dict[str, Any],
    canonical_shots: Sequence[int],
    canonical_seeds: Sequence[int],
) -> Tuple[int, Dict[str, Any]]:
    notes = {
        "dataset_match": candidate.get("dataset") == target["dataset"],
        "method_match": candidate.get("method") == method,
        "backbone_match": candidate.get("backbone") == target["backbone"],
        "seed_match": candidate.get("seed") == target["seed"],
        "shot_match": candidate.get("shot") == target["shot"],
        "rank_match": candidate.get("rank") == target["rank"] if method == "lora_r4" else True,
        "has_metrics": bool(candidate.get("metrics")),
        "split_hash_match": candidate.get("split_hash") == target["expected_split_hash"] if candidate.get("split_hash") else False,
        "config_hash_match": candidate.get("config_hash") == target["expected_config_hash"] if candidate.get("config_hash") else False,
        "seed_in_canonical_set": candidate.get("seed") in canonical_seeds if candidate.get("seed") is not None else False,
        "shot_in_canonical_set": candidate.get("shot") in canonical_shots if candidate.get("shot") is not None else False,
    }
    score = 0
    score += 50 if notes["dataset_match"] else 0
    score += 40 if notes["method_match"] else 0
    score += 20 if notes["backbone_match"] else 0
    score += 30 if notes["seed_match"] else 0
    score += 30 if notes["shot_match"] else 0
    score += 20 if notes["rank_match"] else 0
    score += 25 if notes["has_metrics"] else 0
    score += 10 if notes["split_hash_match"] else 0
    score += 10 if notes["config_hash_match"] else 0
    if candidate.get("method") and candidate.get("method") != method:
        score -= 100
    if candidate.get("dataset") and candidate.get("dataset") != target["dataset"]:
        score -= 100
    return score, notes


def choose_best_candidate(
    method: str,
    target: Dict[str, Any],
    candidates: Sequence[Dict[str, Any]],
    canonical_shots: Sequence[int],
    canonical_seeds: Sequence[int],
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    best: Optional[Dict[str, Any]] = None
    best_notes: Dict[str, Any] = {}
    best_score = -1
    for candidate in candidates:
        score, notes = score_candidate(candidate, method, target, canonical_shots, canonical_seeds)
        if score > best_score:
            best = candidate
            best_notes = notes
            best_score = score
    return best, best_notes


def build_row(
    method: str,
    target: Dict[str, Any],
    candidate: Optional[Dict[str, Any]],
    notes: Dict[str, Any],
    primary_metric: Optional[str],
) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "dataset": target["dataset"],
        "shot": target["shot"],
        "seed": target["seed"],
        "rank": target["rank"],
        "method": method,
        "backbone": target["backbone"],
        "expected_split_hash": target["expected_split_hash"],
        "expected_config_hash": target["expected_config_hash"],
        "canonical_status": target["canonical_status"],
        "canonical_error_mode": target["canonical_error_mode"],
        "canonical_error_message": target["canonical_error_message"],
        "canonical_artifact_ids": target["canonical_artifact_ids"],
        "canonical_artifact_tasks": target["canonical_artifact_tasks"],
        "canonical_recoverability": target["canonical_recoverability"],
        "source_file": "",
        "source_type": "",
        "status": "missing",
        "diagnostic_only": True,
        "gold_tier": False,
        "seed_consistent": False,
        "shot_consistent": False,
        "rank_consistent": method != "lora_r4",
        "backbone_consistent": False,
        "split_hash_consistent": False,
        "config_hash_consistent": False,
        "primary_metric_name": primary_metric or "",
        "primary_metric_value": "",
        "available_metric_keys": "",
        "split_hash": "",
        "config_hash": "",
    }
    if candidate is None:
        row["status"] = "unrecoverable"
        row["omission_reason"] = "no_matching_artifact_row"
        return row

    row["source_file"] = candidate.get("source_file", "")
    row["source_type"] = candidate.get("source_type", "")
    row["status"] = candidate.get("status") or ("candidate" if candidate.get("metrics") else "artifact_without_metrics")
    row["seed_consistent"] = bool(notes.get("seed_match"))
    row["shot_consistent"] = bool(notes.get("shot_match"))
    row["rank_consistent"] = bool(notes.get("rank_match"))
    row["backbone_consistent"] = bool(notes.get("backbone_match"))
    row["split_hash_consistent"] = bool(notes.get("split_hash_match"))
    row["config_hash_consistent"] = bool(notes.get("config_hash_match"))
    row["split_hash"] = candidate.get("split_hash", "")
    row["config_hash"] = candidate.get("config_hash", "")
    row["available_metric_keys"] = "|".join(sorted(candidate.get("metrics", {}).keys()))
    row["diagnostic_only"] = not (
        candidate.get("metrics")
        and notes.get("seed_match")
        and notes.get("shot_match")
        and notes.get("backbone_match")
        and (method != "lora_r4" or notes.get("rank_match"))
        and notes.get("split_hash_match")
        and notes.get("config_hash_match")
    )
    row["gold_tier"] = not row["diagnostic_only"]
    row["omission_reason"] = "" if candidate.get("metrics") else "missing_seed_metric"
    if primary_metric and primary_metric in candidate.get("metrics", {}):
        row["primary_metric_value"] = candidate["metrics"][primary_metric]
    for key, value in sorted(candidate.get("metrics", {}).items()):
        row[key] = value
    return row


def summarize_rows(rows: Sequence[Dict[str, Any]], requested_methods: Sequence[str], primary_metric: Optional[str]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "row_count": len(rows),
        "primary_metric": primary_metric,
        "methods": {},
        "pairwise_deltas_vs_lora_r4": {},
    }
    metric_keys = discover_metric_keys(rows)
    by_method: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_method[row["method"]].append(row)
    for method in requested_methods:
        method_rows = by_method.get(method, [])
        summary["methods"][method] = {
            "rows": len(method_rows),
            "gold_tier_rows": sum(1 for row in method_rows if row.get("gold_tier")),
            "diagnostic_only_rows": sum(1 for row in method_rows if row.get("diagnostic_only")),
            "metrics": {},
        }
        for key in metric_keys:
            values = [as_float(row.get(key)) for row in method_rows]
            clean = [value for value in values if value is not None]
            summary["methods"][method]["metrics"][key] = summarize_values(clean)

    lora_rows = {
        (row["shot"], row["seed"]): row
        for row in rows
        if row["method"] == "lora_r4" and not row.get("diagnostic_only")
    }
    for method in requested_methods:
        if method == "lora_r4":
            continue
        deltas_for_method: Dict[str, Any] = {}
        method_rows = {
            (row["shot"], row["seed"]): row
            for row in rows
            if row["method"] == method and not row.get("diagnostic_only")
        }
        for key in metric_keys:
            deltas: List[float] = []
            for pair_key, base_row in lora_rows.items():
                other_row = method_rows.get(pair_key)
                if other_row is None:
                    continue
                base_value = as_float(base_row.get(key))
                other_value = as_float(other_row.get(key))
                if base_value is None or other_value is None:
                    continue
                deltas.append(other_value - base_value)
            deltas_for_method[key] = summarize_values(deltas)
        summary["pairwise_deltas_vs_lora_r4"][method] = deltas_for_method
    return summary


def build_omission_report(
    rows: Sequence[Dict[str, Any]],
    requested_methods: Sequence[str],
    canonical_targets: Sequence[Dict[str, Any]],
    schema_notes: Dict[str, Any],
) -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "comparative_framing_supported": True,
        "dataset": "sst2",
        "backbone": "distilbert-base-uncased",
        "required_methods": list(requested_methods),
        "canonical_target_count_per_method": len(canonical_targets),
        "methods": {},
        "schema_inspection": {
            "inspected_file_count": len(schema_notes),
            "examples": dict(list(schema_notes.items())[:20]),
        },
    }
    for method in requested_methods:
        method_rows = [row for row in rows if row["method"] == method]
        gold_rows = [row for row in method_rows if row.get("gold_tier")]
        diag_rows = [row for row in method_rows if row.get("diagnostic_only")]
        reasons = sorted({normalize_text(row.get("omission_reason")) for row in method_rows if normalize_text(row.get("omission_reason"))})
        report["methods"][method] = {
            "required_seed_rows": len(canonical_targets),
            "recovered_gold_tier_rows": len(gold_rows),
            "recovered_diagnostic_rows": len(diag_rows),
            "recoverable": len(gold_rows) == len(canonical_targets) and len(canonical_targets) > 0,
            "omission_reasons": reasons,
            "example_rows": method_rows[:5],
        }
        if not report["methods"][method]["recoverable"]:
            report["comparative_framing_supported"] = False
    if not canonical_targets:
        report["comparative_framing_supported"] = False
        report["fatal_issue"] = "No canonical SST-2 LoRA rank-4 targets were found in the manifest."
    return report


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    project_root = find_project_root(Path(__file__).resolve())
    exp_root = project_root / "exp"
    outputs_dir = task_dir
    requested_methods = ["full_ft", "lora_r4", "adapter", "prefix"]
    canonical_backbone = "distilbert-base-uncased"
    canonical_dataset = "sst2"
    canonical_rank = 4

    results_json_path = outputs_dir / "results.json"
    slice_csv_path = outputs_dir / "sst2_control_slice.csv"
    gold_csv_path = outputs_dir / "gold_tier_rows.csv"
    summary_json_path = outputs_dir / "sst2_control_summary.json"
    omission_json_path = outputs_dir / "comparative_omission_report.json"

    try:
        safe_print("Locating canonical manifest and local artifacts...")
        canonical_manifest_path = discover_canonical_manifest(task_dir, exp_root)
        canonical_rows = read_csv_rows(canonical_manifest_path)
        safe_print(f"Canonical manifest: {canonical_manifest_path}")
        safe_print(f"Canonical manifest columns: {sorted(canonical_rows[0].keys()) if canonical_rows else []}")

        canonical_targets = parse_canonical_targets(
            canonical_rows,
            dataset=canonical_dataset,
            backbone=canonical_backbone,
            rank=canonical_rank,
        )
        canonical_shots = sorted({row["shot"] for row in canonical_targets if row.get("shot") is not None})
        canonical_seeds = sorted({row["seed"] for row in canonical_targets if row.get("seed") is not None})
        safe_print(f"Canonical SST-2 targets: {len(canonical_targets)} rows across shots={canonical_shots} seeds={canonical_seeds}")

        artifact_files = collect_artifact_files(exp_root, exclude_dirs=[outputs_dir])
        safe_print(f"Inspecting {len(artifact_files)} artifact files for candidate control rows...")
        candidates, schema_notes = extract_candidates(artifact_files)
        safe_print(f"Extracted {len(candidates)} candidate records from local artifacts")

        sst2_candidates = [
            candidate
            for candidate in candidates
            if candidate.get("dataset") == canonical_dataset or "sst2" in json.dumps(candidate.get("raw", {})).lower()
        ]
        safe_print(f"SST-2 candidate records: {len(sst2_candidates)}")

        all_candidate_rows: List[Dict[str, Any]] = []
        provisional_rows: List[Dict[str, Any]] = []
        for target in canonical_targets:
            for method in requested_methods:
                best, notes = choose_best_candidate(method, target, sst2_candidates, canonical_shots, canonical_seeds)
                provisional_rows.append(build_row(method, target, best, notes, primary_metric=None))
                if best is not None:
                    all_candidate_rows.append(best)

        metric_keys = discover_metric_keys(provisional_rows)
        metric_keys_sorted = sorted(
            metric_keys,
            key=lambda key: (
                0 if key.lower() in {"accuracy", "eval_accuracy", "test_accuracy", "acc"} else 1,
                0 if key.lower().startswith(("risk_at_cov_", "coverage_", "threshold_", "delta_")) else 1,
                key,
            ),
        )
        primary_metric = choose_primary_metric(metric_keys_sorted)

        final_rows: List[Dict[str, Any]] = []
        for target in canonical_targets:
            for method in requested_methods:
                best, notes = choose_best_candidate(method, target, sst2_candidates, canonical_shots, canonical_seeds)
                final_rows.append(build_row(method, target, best, notes, primary_metric=primary_metric))

        fieldnames = [
            "dataset",
            "shot",
            "seed",
            "rank",
            "method",
            "backbone",
            "status",
            "diagnostic_only",
            "gold_tier",
            "primary_metric_name",
            "primary_metric_value",
            "expected_split_hash",
            "split_hash",
            "split_hash_consistent",
            "expected_config_hash",
            "config_hash",
            "config_hash_consistent",
            "seed_consistent",
            "shot_consistent",
            "rank_consistent",
            "backbone_consistent",
            "available_metric_keys",
            "canonical_status",
            "canonical_error_mode",
            "canonical_error_message",
            "canonical_artifact_ids",
            "canonical_artifact_tasks",
            "canonical_recoverability",
            "omission_reason",
            "source_type",
            "source_file",
        ]
        for key in metric_keys_sorted:
            if key not in fieldnames:
                fieldnames.append(key)

        write_csv(slice_csv_path, final_rows, fieldnames)
        gold_rows = [row for row in final_rows if row.get("gold_tier")]
        write_csv(gold_csv_path, gold_rows, fieldnames)

        summary = summarize_rows(gold_rows, requested_methods, primary_metric)
        summary["canonical_manifest"] = str(canonical_manifest_path)
        summary["canonical_target_count"] = len(canonical_targets)
        summary["canonical_shots"] = canonical_shots
        summary["canonical_seeds"] = canonical_seeds
        summary["metric_keys_discovered"] = metric_keys_sorted
        write_json(summary_json_path, summary)

        omission_report = build_omission_report(final_rows, requested_methods, canonical_targets, schema_notes)
        if omission_report["comparative_framing_supported"]:
            if omission_json_path.exists():
                omission_json_path.unlink()
        else:
            write_json(omission_json_path, omission_report)

        results = {
            "status": "ok",
            "project_root": str(project_root),
            "exp_root": str(exp_root),
            "canonical_manifest": str(canonical_manifest_path),
            "artifacts_inspected": len(artifact_files),
            "candidate_records": len(candidates),
            "sst2_candidate_records": len(sst2_candidates),
            "canonical_target_rows": len(canonical_targets),
            "requested_methods": requested_methods,
            "primary_metric": primary_metric,
            "metric_keys_discovered": metric_keys_sorted,
            "outputs": {
                "sst2_control_slice_csv": str(slice_csv_path),
                "sst2_control_summary_json": str(summary_json_path),
                "gold_tier_rows_csv": str(gold_csv_path),
                "comparative_omission_report_json": str(omission_json_path) if omission_json_path.exists() else None,
            },
            "gold_tier_row_count": len(gold_rows),
            "diagnostic_row_count": sum(1 for row in final_rows if row.get("diagnostic_only")),
            "comparative_framing_supported": omission_report["comparative_framing_supported"],
        }
        write_json(results_json_path, results)

        safe_print(f"Wrote {slice_csv_path.name}, {gold_csv_path.name}, {summary_json_path.name}, and results.json")
        if omission_json_path.exists():
            safe_print(f"Wrote omission report: {omission_json_path.name}")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_json_path, error_payload)
        safe_print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())