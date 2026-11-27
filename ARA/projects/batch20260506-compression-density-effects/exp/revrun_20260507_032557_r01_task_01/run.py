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

import ast
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


TASK_DIR = Path(__file__).resolve().parent
EXP_DIR = TASK_DIR.parent
PROJECT_ROOT = TASK_DIR.parent.parent
RESULTS_PATH = TASK_DIR / "results.json"
REPRO_TABLE_PATH = TASK_DIR / "reproducibility_table.csv"
RECON_REPORT_PATH = TASK_DIR / "metric_reconciliation_report.json"
CLEAN_BASELINE_PATH = TASK_DIR / "cleaned_baseline_eval_table.csv"
RESEARCH_SEED_PATH = TASK_DIR / "research_seed.json"
TOLERANCE = 1e-6


def to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"na", "nan", "null", "none"}:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def round_or_none(value: Optional[float], digits: int = 12) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), digits)


def normalize_text(text: Any) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in str(text)).strip("_")


def normalize_metric_name(text: str) -> str:
    alias_map = {
        "auc": "auroc",
        "roc_auc": "auroc",
        "heldout_auc": "heldout_auroc",
        "mean_qa_delta": "mean_qa_delta_f1",
        "qa_delta": "qa_delta_f1",
        "qa_drop": "qa_drop_f1",
        "achieved_ratio": "mean_achieved_ratio",
        "realized_ratio": "realized_retention",
    }
    pieces = [piece for piece in normalize_text(text).split("_") if piece]
    normalized = "_".join(pieces)
    return alias_map.get(normalized, normalized)


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def read_csv(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    fieldnames: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def write_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, sort_keys=True)


def discover_files(root: Path) -> List[Path]:
    exts = {".csv", ".json", ".jsonl", ".parquet", ".npy", ".npz", ".tsv", ".txt", ".md", ".log"}
    files: List[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.name.startswith("."):
            continue
        if path.suffix.lower() in exts:
            files.append(path)
    return sorted(files)


def inspect_schema(path: Path) -> Dict[str, Any]:
    suffix = path.suffix.lower()
    info: Dict[str, Any] = {"path": str(path), "type": suffix.lstrip(".")}
    try:
        if suffix == ".csv":
            rows = read_csv(path)
            columns = list(rows[0].keys()) if rows else []
            info["columns"] = columns
            info["row_count"] = len(rows)
        elif suffix == ".json":
            obj = read_json(path)
            if isinstance(obj, dict):
                info["keys"] = sorted(obj.keys())
            elif isinstance(obj, list) and obj and isinstance(obj[0], dict):
                info["keys"] = sorted(obj[0].keys())
                info["row_count"] = len(obj)
        elif suffix == ".jsonl":
            rows = read_jsonl(path)
            keys = sorted({key for row in rows[:10] for key in row.keys()})
            info["keys"] = keys
            info["row_count"] = len(rows)
    except Exception as exc:
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


def discover_metric_columns(names: Iterable[str]) -> List[str]:
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    metricish = []
    for name in names:
        normalized = normalize_metric_name(name)
        if (
            any(normalized.startswith(prefix) for prefix in prefixes)
            or any(token in normalized for token in ("auroc", "rmse", "mae", "f1", "em", "ratio", "retention", "aic", "bic", "event"))
        ):
            metricish.append(name)
    return sorted(metricish)


def mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def rmse(y_true: Sequence[float], y_pred: Sequence[float]) -> Optional[float]:
    if not y_true or len(y_true) != len(y_pred):
        return None
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(y_true, y_pred)) / len(y_true))


def mae(y_true: Sequence[float], y_pred: Sequence[float]) -> Optional[float]:
    if not y_true or len(y_true) != len(y_pred):
        return None
    return sum(abs(a - b) for a, b in zip(y_true, y_pred)) / len(y_true)


def auroc_score(labels: Sequence[float], scores: Sequence[float]) -> Optional[float]:
    if not labels or len(labels) != len(scores):
        return None
    paired = [(float(score), int(label > 0)) for label, score in zip(labels, scores)]
    pos = sum(label for _, label in paired)
    neg = len(paired) - pos
    if pos == 0 or neg == 0:
        return None
    paired.sort(key=lambda item: item[0])
    rank_sum_pos = 0.0
    idx = 0
    n = len(paired)
    while idx < n:
        j = idx
        score = paired[idx][0]
        while j < n and paired[j][0] == score:
            j += 1
        avg_rank = (idx + 1 + j) / 2.0
        positives = sum(label for _, label in paired[idx:j])
        rank_sum_pos += positives * avg_rank
        idx = j
    return (rank_sum_pos - (pos * (pos + 1) / 2.0)) / (pos * neg)


def find_first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def aggregate_baseline_per_example(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[str, str, float], List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        dataset = str(row.get("dataset", "")).strip()
        method = str(row.get("method", row.get("control", ""))).strip()
        ratio = to_float(row.get("requested_budget_ratio", row.get("nominal_ratio")))
        if not dataset or not method or ratio is None:
            continue
        grouped[(dataset, method, ratio)].append(row)
    output: List[Dict[str, Any]] = []
    for (dataset, method, ratio), bucket in sorted(grouped.items()):
        achieved = [x for x in (to_float(r.get("achieved_reader_visible_length_ratio", r.get("realized_ratio"))) for r in bucket) if x is not None]
        budget_error = [x for x in (to_float(r.get("budget_error_abs")) for r in bucket) if x is not None]
        overlap = [x for x in (to_float(r.get("overlap_recall_vs_source")) for r in bucket) if x is not None]
        f1_vals = [x for x in (to_float(r.get("f1")) for r in bucket) if x is not None]
        delta_f1_vals = [x for x in (to_float(r.get("qa_score_delta_f1")) for r in bucket) if x is not None]
        runtime_vals = [x for x in (to_float(r.get("runtime_seconds", r.get("latency_seconds"))) for r in bucket) if x is not None]
        valid_flags = [str(r.get("valid_output", "")).strip().lower() == "true" for r in bucket if "valid_output" in r]
        output.append(
            {
                "dataset": dataset,
                "method": method,
                "requested_budget_ratio": round_or_none(ratio),
                "n_examples": len(bucket),
                "mean_achieved_ratio": round_or_none(mean(achieved)),
                "mean_budget_error_abs": round_or_none(mean(budget_error)),
                "mean_overlap_recall_vs_source": round_or_none(mean(overlap)),
                "downstream_f1_mean": round_or_none(mean(f1_vals)),
                "downstream_qa_delta_f1_mean": round_or_none(mean(delta_f1_vals)),
                "runtime_seconds_mean": round_or_none(mean(runtime_vals)),
                "qa_metrics_available": bool(f1_vals),
                "valid_output_rate": round_or_none(mean([1.0 if flag else 0.0 for flag in valid_flags])) if valid_flags else None,
            }
        )
    return output


def load_model_comparison_rows(path: Path) -> List[Dict[str, Any]]:
    rows = read_csv(path)
    output: List[Dict[str, Any]] = []
    for row in rows:
        cleaned = dict(row)
        for key in list(cleaned.keys()):
            if key == "fold_summaries" and cleaned[key]:
                try:
                    cleaned[key] = ast.literal_eval(cleaned[key])
                except Exception:
                    pass
            else:
                numeric = to_float(cleaned[key])
                if numeric is not None:
                    cleaned[key] = numeric
        output.append(cleaned)
    return output


def build_metric_claims(
    claim_summary: Dict[str, Any],
    predictor_comparison_rows: Sequence[Dict[str, Any]],
    model_comparison_rows: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    claims: List[Dict[str, Any]] = []
    for claim in claim_summary.get("claims", []):
        claim_id = claim.get("claim_id", "")
        claim_text = claim.get("claim_text", "")
        evidence = claim.get("evidence", {})
        status = claim.get("status", "")
        if claim_id == "general_predictor_superiority":
            for model_name, metrics in evidence.items():
                if isinstance(metrics, dict) and "heldout_auroc" in metrics:
                    for metric_name in ("heldout_auroc", "heldout_rmse"):
                        if metric_name in metrics:
                            claims.append(
                                {
                                    "claim_id": claim_id,
                                    "claim_text": claim_text,
                                    "claim_status": status,
                                    "section": "discussion",
                                    "context": model_name,
                                    "metric_name": metric_name,
                                    "reported_value": to_float(metrics.get(metric_name)),
                                    "source_hint": "predictor_comparison_or_model_comparison",
                                }
                            )
        elif claim_id == "benchmark_conditional_guidance":
            for dataset, models in evidence.items():
                if not isinstance(models, dict):
                    continue
                for model_name, metrics in models.items():
                    if not isinstance(metrics, dict):
                        continue
                    for metric_name in ("auroc", "mae", "rmse"):
                        if metric_name in metrics:
                            claims.append(
                                {
                                    "claim_id": claim_id,
                                    "claim_text": claim_text,
                                    "claim_status": status,
                                    "section": "abstract_or_table1",
                                    "context": f"{dataset}:{model_name}",
                                    "metric_name": metric_name,
                                    "reported_value": to_float(metrics.get(metric_name)),
                                    "source_hint": "model_comparison_fold_summaries",
                                }
                            )
        elif claim_id == "method_budget_adherence":
            for item in evidence.get("leaders_by_budget", []):
                context = f"{item.get('dataset')}:{item.get('method')}:{item.get('requested_budget_ratio')}"
                for metric_name in ("mean_budget_error_abs", "mean_qa_delta_f1"):
                    if metric_name in item:
                        claims.append(
                            {
                                "claim_id": claim_id,
                                "claim_text": claim_text,
                                "claim_status": status,
                                "section": "table1_or_discussion",
                                "context": context,
                                "metric_name": metric_name,
                                "reported_value": to_float(item.get(metric_name)),
                                "source_hint": "baseline_comparison_or_budget_summary",
                            }
                        )
    predictor_by_id = {str(row.get("predictor_id")): row for row in predictor_comparison_rows}
    if "realized_only" in predictor_by_id and "nominal_only" in predictor_by_id:
        for predictor_id in ("nominal_only", "realized_only"):
            row = predictor_by_id[predictor_id]
            for metric_name in ("heldout_auroc", "heldout_mae", "heldout_rmse", "adjusted_r_squared"):
                if to_float(row.get(metric_name)) is not None:
                    claims.append(
                        {
                            "claim_id": "table1_predictor_core",
                            "claim_text": "Core baseline predictor table values.",
                            "claim_status": "table",
                            "section": "table1",
                            "context": predictor_id,
                            "metric_name": metric_name,
                            "reported_value": to_float(row.get(metric_name)),
                            "source_hint": "predictor_comparison",
                        }
                    )
    return claims


def reconcile_claim(
    claim: Dict[str, Any],
    predictor_comparison_path: Optional[Path],
    predictor_comparison_rows: Sequence[Dict[str, Any]],
    model_comparison_path: Optional[Path],
    model_comparison_rows: Sequence[Dict[str, Any]],
    baseline_comparison_path: Optional[Path],
    baseline_comparison_rows: Sequence[Dict[str, Any]],
    recomputed_baseline_rows: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    claim_id = claim["claim_id"]
    context = claim["context"]
    metric_name = claim["metric_name"]
    reported_value = to_float(claim["reported_value"])
    reconciled_value: Optional[float] = None
    artifact_path: Optional[str] = None
    recomputation_status = "not_attempted"
    reason = ""

    if claim_id in {"general_predictor_superiority", "table1_predictor_core"}:
        for row in predictor_comparison_rows:
            if str(row.get("predictor_id")) == context:
                reconciled_value = to_float(row.get(metric_name))
                artifact_path = str(predictor_comparison_path) if predictor_comparison_path else None
                recomputation_status = "artifact_lookup"
                break
    elif claim_id == "benchmark_conditional_guidance":
        parts = context.split(":")
        if len(parts) == 2:
            dataset, model_name = parts
            for row in model_comparison_rows:
                if str(row.get("model")) != model_name:
                    continue
                folds = row.get("fold_summaries")
                if not isinstance(folds, list):
                    continue
                for fold in folds:
                    if str(fold.get("held_out_dataset")) == dataset:
                        reconciled_value = to_float(fold.get(metric_name))
                        artifact_path = str(model_comparison_path) if model_comparison_path else None
                        recomputation_status = "artifact_lookup"
                        break
    elif claim_id == "method_budget_adherence":
        parts = context.split(":")
        if len(parts) == 3:
            dataset, method, ratio_text = parts
            ratio = to_float(ratio_text)
            for row in recomputed_baseline_rows:
                row_ratio = to_float(row.get("requested_budget_ratio"))
                if row.get("dataset") == dataset and row.get("method") == method and row_ratio == ratio:
                    if metric_name == "mean_qa_delta_f1":
                        reconciled_value = to_float(row.get("downstream_qa_delta_f1_mean"))
                    else:
                        reconciled_value = to_float(row.get(metric_name))
                    artifact_path = str(find_first_existing([baseline_comparison_path] if baseline_comparison_path else [])) if baseline_comparison_path else None
                    recomputation_status = "recomputed_from_per_example"
                    break
            if reconciled_value is None:
                for row in baseline_comparison_rows:
                    row_ratio = to_float(row.get("requested_budget_ratio"))
                    if row.get("dataset") == dataset and row.get("method") == method and row_ratio == ratio:
                        mapped_metric = "downstream_qa_delta_f1_mean" if metric_name == "mean_qa_delta_f1" else metric_name
                        reconciled_value = to_float(row.get(mapped_metric))
                        artifact_path = str(baseline_comparison_path) if baseline_comparison_path else None
                        recomputation_status = "artifact_lookup"
                        break

    abs_diff = None if reported_value is None or reconciled_value is None else abs(reported_value - reconciled_value)
    if reported_value is None:
        match_status = "missing_reported_value"
        reason = "Claim has no numeric reported value."
    elif reconciled_value is None:
        match_status = "unresolved"
        reason = "No matching artifact-backed value was found for this claim context."
    elif abs_diff <= TOLERANCE:
        match_status = "matched"
    else:
        match_status = "mismatched"
        reason = f"Absolute difference {abs_diff:.12g} exceeds tolerance {TOLERANCE}."

    return {
        "claim_id": claim_id,
        "claim_status": claim.get("claim_status"),
        "section": claim.get("section"),
        "context": context,
        "metric_name": metric_name,
        "normalized_metric_name": normalize_metric_name(metric_name),
        "reported_value": round_or_none(reported_value),
        "reconciled_value": round_or_none(reconciled_value),
        "abs_diff": round_or_none(abs_diff),
        "tolerance": TOLERANCE,
        "match_status": match_status,
        "artifact_path": artifact_path or "",
        "recomputation_status": recomputation_status,
        "reason": reason,
        "source_hint": claim.get("source_hint", ""),
    }


def build_cleaned_baseline_eval_table(model_comparison_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for row in model_comparison_rows:
        model = str(row.get("model"))
        if model not in {"nominal_only", "realized_only"}:
            continue
        clean = {
            "model": model,
            "predictors": row.get("predictors", ""),
            "n_rows": row.get("n_rows", ""),
            "adjusted_r_squared": round_or_none(to_float(row.get("adjusted_r_squared"))),
            "heldout_rmse": round_or_none(to_float(row.get("heldout_rmse"))),
            "heldout_mae": round_or_none(to_float(row.get("heldout_mae"))),
            "heldout_auroc": round_or_none(to_float(row.get("heldout_auroc"))),
            "regression_aic": round_or_none(to_float(row.get("regression_aic"))),
            "regression_bic": round_or_none(to_float(row.get("regression_bic"))),
            "classification_aic": round_or_none(to_float(row.get("classification_aic"))),
            "classification_bic": round_or_none(to_float(row.get("classification_bic"))),
        }
        folds = row.get("fold_summaries")
        if isinstance(folds, list):
            for fold in folds:
                dataset = str(fold.get("held_out_dataset", "")).strip()
                if dataset:
                    prefix = f"heldout_{dataset}"
                    clean[f"{prefix}_rmse"] = round_or_none(to_float(fold.get("rmse")))
                    clean[f"{prefix}_mae"] = round_or_none(to_float(fold.get("mae")))
                    clean[f"{prefix}_auroc"] = round_or_none(to_float(fold.get("auroc")))
        rows.append(clean)
    return rows


def maybe_build_research_seed(
    reconciled_rows: Sequence[Dict[str, Any]],
    model_comparison_rows: Sequence[Dict[str, Any]],
    model_comparison_path: Optional[Path],
) -> Optional[Dict[str, Any]]:
    combined = next((row for row in model_comparison_rows if str(row.get("model")) == "combined"), None)
    nominal = next((row for row in model_comparison_rows if str(row.get("model")) == "nominal_only"), None)
    realized = next((row for row in model_comparison_rows if str(row.get("model")) == "realized_only"), None)
    if not combined or not nominal or not realized:
        return None
    combined_rmse = to_float(combined.get("heldout_rmse"))
    nominal_rmse = to_float(nominal.get("heldout_rmse"))
    realized_rmse = to_float(realized.get("heldout_rmse"))
    combined_adj = to_float(combined.get("adjusted_r_squared"))
    if None in {combined_rmse, nominal_rmse, realized_rmse, combined_adj}:
        return None
    if combined_adj > max(to_float(nominal.get("adjusted_r_squared")) or -1e9, to_float(realized.get("adjusted_r_squared")) or -1e9) and combined_rmse > max(nominal_rmse, realized_rmse) * 2.0:
        return {
            "title": "Combined predictor instability despite better in-sample fit",
            "summary": "The combined model has the highest adjusted R-squared but a much worse held-out RMSE than either single-feature baseline, indicating likely overfitting or scale instability in the richer feature set.",
            "seed_type": "contradiction",
            "trigger": {
                "combined_adjusted_r_squared": round_or_none(combined_adj),
                "combined_heldout_rmse": round_or_none(combined_rmse),
                "nominal_only_heldout_rmse": round_or_none(nominal_rmse),
                "realized_only_heldout_rmse": round_or_none(realized_rmse),
            },
            "follow_up_questions": [
                "Does the combined feature block require feature scaling or regularization?",
                "Is the failure concentrated in one held-out dataset or one feature family?",
                "Would nested model selection remove the contradiction between fit and generalization?"
            ],
            "tags": ["overfitting", "model_selection", "reproducibility"],
            "confidence": "medium",
            "evidence_paths": [str(model_comparison_path) if model_comparison_path else "", str(REPRO_TABLE_PATH)],
        }
    return None


def main() -> int:
    safe_print("Indexing local artifacts...")
    all_files = discover_files(EXP_DIR)
    schema_index = [inspect_schema(path) for path in all_files]

    claim_summary_path = find_first_existing([EXP_DIR / "revrun_20260507_014007_r01_task_03" / "claim_summary.json"])
    predictor_comparison_path = find_first_existing([EXP_DIR / "revrun_20260507_014007_r01_task_03" / "predictor_comparison.csv"])
    baseline_comparison_path = find_first_existing([EXP_DIR / "revrun_20260507_014007_r01_task_03" / "baseline_comparison.csv"])
    baseline_per_example_path = find_first_existing([EXP_DIR / "revrun_20260507_014007_r01_task_02" / "baseline_per_example_results.jsonl"])
    model_comparison_path = find_first_existing([EXP_DIR / "task_05" / "model_comparison.csv"])
    analysis_table_path = find_first_existing([EXP_DIR / "task_05" / "analysis_table.csv"])

    missing_inputs = [
        name
        for name, path in [
            ("claim_summary", claim_summary_path),
            ("predictor_comparison", predictor_comparison_path),
            ("baseline_comparison", baseline_comparison_path),
            ("baseline_per_example", baseline_per_example_path),
            ("model_comparison", model_comparison_path),
        ]
        if path is None
    ]

    if missing_inputs:
        payload = {
            "status": "error",
            "message": "Required input artifacts are missing.",
            "missing_inputs": missing_inputs,
            "task_dir": str(TASK_DIR),
            "project_root": str(PROJECT_ROOT),
        }
        write_json(RESULTS_PATH, payload)
        safe_print("Missing required inputs:", ", ".join(missing_inputs))
        return 1

    safe_print("Loading manuscript claim references and artifact tables...")
    claim_summary = read_json(claim_summary_path)
    predictor_comparison_rows = read_csv(predictor_comparison_path)
    baseline_comparison_rows = read_csv(baseline_comparison_path)
    baseline_per_example_rows = read_jsonl(baseline_per_example_path)
    model_comparison_rows = load_model_comparison_rows(model_comparison_path)

    recomputed_baseline_rows = aggregate_baseline_per_example(baseline_per_example_rows)
    claims = build_metric_claims(claim_summary, predictor_comparison_rows, model_comparison_rows)

    safe_print("Reconciling headline metrics against concrete artifacts...")
    reconciled_rows = [
        reconcile_claim(
            claim,
            predictor_comparison_path,
            predictor_comparison_rows,
            model_comparison_path,
            model_comparison_rows,
            baseline_comparison_path,
            baseline_comparison_rows,
            recomputed_baseline_rows,
        )
        for claim in claims
    ]
    write_csv(REPRO_TABLE_PATH, reconciled_rows)

    match_counts = defaultdict(int)
    for row in reconciled_rows:
        match_counts[row["match_status"]] += 1

    cleaned_baseline_rows = build_cleaned_baseline_eval_table(model_comparison_rows)
    write_csv(CLEAN_BASELINE_PATH, cleaned_baseline_rows)

    research_seed = maybe_build_research_seed(reconciled_rows, model_comparison_rows, model_comparison_path)
    if research_seed:
        write_json(RESEARCH_SEED_PATH, research_seed)

    metric_families = defaultdict(list)
    for item in schema_index:
        names = item.get("columns", []) or item.get("keys", [])
        for metric_name in discover_metric_columns(names):
            normalized = normalize_metric_name(metric_name)
            for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
                if normalized.startswith(prefix):
                    metric_families[prefix.rstrip("_")].append(metric_name)
    for key in list(metric_families.keys()):
        metric_families[key] = sorted(set(metric_families[key]))

    report = {
        "status": "ok",
        "project_root": str(PROJECT_ROOT),
        "task_dir": str(TASK_DIR),
        "inputs": {
            "claim_summary": str(claim_summary_path),
            "predictor_comparison": str(predictor_comparison_path),
            "baseline_comparison": str(baseline_comparison_path),
            "baseline_per_example": str(baseline_per_example_path),
            "model_comparison": str(model_comparison_path),
            "analysis_table": str(analysis_table_path) if analysis_table_path else "",
        },
        "artifact_index": {
            "n_files_indexed": len(all_files),
            "n_schema_inspected": len(schema_index),
        },
        "headline_claims_total": len(claims),
        "match_counts": dict(sorted(match_counts.items())),
        "matched_claims": [row for row in reconciled_rows if row["match_status"] == "matched"],
        "mismatched_claims": [row for row in reconciled_rows if row["match_status"] == "mismatched"],
        "unresolved_claims": [row for row in reconciled_rows if row["match_status"] in {"unresolved", "missing_reported_value"}],
        "discovered_metric_families": dict(sorted(metric_families.items())),
        "outputs": {
            "reproducibility_table_csv": str(REPRO_TABLE_PATH.name),
            "metric_reconciliation_report_json": str(RECON_REPORT_PATH.name),
            "cleaned_baseline_eval_table_csv": str(CLEAN_BASELINE_PATH.name),
            "results_json": str(RESULTS_PATH.name),
            "research_seed_json": str(RESEARCH_SEED_PATH.name) if research_seed else "",
        },
    }
    write_json(RECON_REPORT_PATH, report)

    results = {
        "status": "ok",
        "task": "artifact_audit_and_reproducibility_reconciliation",
        "project_root": str(PROJECT_ROOT),
        "task_dir": str(TASK_DIR),
        "key_metrics": {
            "headline_claims_total": len(claims),
            "matched": match_counts.get("matched", 0),
            "mismatched": match_counts.get("mismatched", 0),
            "unresolved": match_counts.get("unresolved", 0) + match_counts.get("missing_reported_value", 0),
            "clean_baseline_models": [row.get("model") for row in cleaned_baseline_rows],
        },
        "inputs": report["inputs"],
        "outputs": report["outputs"],
        "research_seed": research_seed,
    }
    write_json(RESULTS_PATH, results)

    safe_print(f"Wrote {REPRO_TABLE_PATH.name}")
    safe_print(f"Wrote {RECON_REPORT_PATH.name}")
    safe_print(f"Wrote {CLEAN_BASELINE_PATH.name}")
    safe_print(f"Wrote {RESULTS_PATH.name}")
    if research_seed:
        safe_print(f"Wrote {RESEARCH_SEED_PATH.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        safe_print("Interrupted.")
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "message": f"{type(exc).__name__}: {exc}",
            "task_dir": str(TASK_DIR),
            "project_root": str(PROJECT_ROOT),
        }
        try:
            write_json(RESULTS_PATH, error_payload)
        except Exception:
            pass
        safe_print(error_payload["message"])
        raise