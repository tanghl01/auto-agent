#!/usr/bin/env python3
from __future__ import annotations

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
import inspect
import json
import math
import os
import random
import statistics
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=json_default) + "\n", encoding="utf-8")


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name) for name in fieldnames})


def try_import(module_name: str) -> Tuple[Optional[Any], Optional[str]]:
    try:
        module = importlib.import_module(module_name)
        return module, None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"


def percentile(values: Sequence[float], q: float) -> Optional[float]:
    clean = sorted(float(v) for v in values if v is not None and not math.isnan(float(v)))
    if not clean:
        return None
    if len(clean) == 1:
        return clean[0]
    q = min(1.0, max(0.0, q))
    pos = (len(clean) - 1) * q
    low = int(math.floor(pos))
    high = int(math.ceil(pos))
    if low == high:
        return clean[low]
    frac = pos - low
    return clean[low] * (1.0 - frac) + clean[high] * frac


def mean(values: Iterable[float]) -> Optional[float]:
    vals = [float(v) for v in values]
    return sum(vals) / len(vals) if vals else None


def sample_std(values: Iterable[float]) -> Optional[float]:
    vals = [float(v) for v in values]
    if len(vals) < 2:
        return 0.0 if vals else None
    return statistics.stdev(vals)


def softmax(logits: Sequence[float]) -> List[float]:
    mx = max(logits)
    exps = [math.exp(x - mx) for x in logits]
    denom = sum(exps) or 1.0
    return [x / denom for x in exps]


def accuracy_score(labels: Sequence[int], preds: Sequence[int]) -> Optional[float]:
    if not labels or len(labels) != len(preds):
        return None
    return sum(int(a == b) for a, b in zip(labels, preds)) / len(labels)


def macro_f1_score(labels: Sequence[int], preds: Sequence[int]) -> Optional[float]:
    if not labels or len(labels) != len(preds):
        return None
    classes = sorted(set(labels) | set(preds))
    f1s: List[float] = []
    for cls in classes:
        tp = sum(1 for y, p in zip(labels, preds) if y == cls and p == cls)
        fp = sum(1 for y, p in zip(labels, preds) if y != cls and p == cls)
        fn = sum(1 for y, p in zip(labels, preds) if y == cls and p != cls)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 0.0 if precision + recall == 0 else 2.0 * precision * recall / (precision + recall)
        f1s.append(f1)
    return sum(f1s) / len(f1s) if f1s else None


def brier_score_multiclass(labels: Sequence[int], probs: Sequence[Sequence[float]]) -> Optional[float]:
    if not labels or len(labels) != len(probs):
        return None
    total = 0.0
    for label, prob_vec in zip(labels, probs):
        row = 0.0
        for idx, prob in enumerate(prob_vec):
            target = 1.0 if idx == label else 0.0
            row += (float(prob) - target) ** 2
        total += row
    return total / len(labels)


def ece_score(labels: Sequence[int], preds: Sequence[int], confidences: Sequence[float], bins: int = 10) -> Optional[float]:
    if not labels or len(labels) != len(preds) or len(labels) != len(confidences):
        return None
    total = len(labels)
    ece = 0.0
    for bin_idx in range(bins):
        lo = bin_idx / bins
        hi = (bin_idx + 1) / bins
        indices = []
        for i, conf in enumerate(confidences):
            if (conf >= lo and conf < hi) or (bin_idx == bins - 1 and conf == 1.0):
                indices.append(i)
        if not indices:
            continue
        acc = sum(int(labels[i] == preds[i]) for i in indices) / len(indices)
        conf_mean = sum(confidences[i] for i in indices) / len(indices)
        ece += (len(indices) / total) * abs(acc - conf_mean)
    return ece


def metric_from_predictions(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    labels: List[int] = []
    preds: List[int] = []
    record_ids: List[Any] = []
    prob_rows: List[List[float]] = []
    confidences: List[float] = []
    label_name_cols = sorted(k for k in rows[0].keys() if k.startswith("label_name_")) if rows else []
    prob_cols = sorted(k for k in rows[0].keys() if k.startswith("prob_")) if rows else []
    logit_cols = sorted(k for k in rows[0].keys() if k.startswith("logit_")) if rows else []
    for row in rows:
        if "label" not in row or "prediction" not in row:
            continue
        label = int(row["label"])
        pred = int(row["prediction"])
        labels.append(label)
        preds.append(pred)
        record_ids.append(row.get("record_id"))
        probs: Optional[List[float]] = None
        if prob_cols:
            try:
                probs = [float(row[col]) for col in prob_cols]
            except Exception:
                probs = None
        elif logit_cols:
            try:
                probs = softmax([float(row[col]) for col in logit_cols])
            except Exception:
                probs = None
        if probs is not None:
            prob_rows.append(probs)
            confidences.append(max(probs))
    metrics: Dict[str, Any] = {
        "num_examples": len(labels),
        "accuracy": accuracy_score(labels, preds),
        "macro_f1": macro_f1_score(labels, preds),
        "record_ids": record_ids,
        "has_probabilities": bool(prob_rows) and len(prob_rows) == len(labels),
        "schema": {
            "columns": sorted(rows[0].keys()) if rows else [],
            "probability_columns": prob_cols,
            "logit_columns": logit_cols,
            "label_name_columns": label_name_cols,
        },
    }
    if prob_rows and len(prob_rows) == len(labels):
        metrics["brier_score"] = brier_score_multiclass(labels, prob_rows)
        metrics["ece"] = ece_score(labels, preds, confidences)
    return metrics


def flatten_metrics(prefix: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    flat: Dict[str, Any] = {}
    for key, value in payload.items():
        if isinstance(value, dict):
            for subkey, subvalue in value.items():
                flat[f"{prefix}{key}_{subkey}"] = subvalue
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def ensure_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except Exception:
        return None


def ensure_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except Exception:
        return None


class Analyzer:
    def __init__(self, task_dir: Path) -> None:
        self.task_dir = task_dir
        self.project_root = task_dir.resolve().parents[1]
        self.exp_dir = self.project_root / "exp"
        self.outputs_dir = task_dir
        self.errors: List[Dict[str, Any]] = []
        self.warnings: List[str] = []
        self.environment = self.inspect_environment()
        self.master_rows: List[Dict[str, Any]] = []
        self.prediction_store: Dict[str, Dict[Any, Dict[str, Any]]] = {}
        self.research_seeds: List[Dict[str, Any]] = []

    def inspect_environment(self) -> Dict[str, Any]:
        env: Dict[str, Any] = {
            "python_executable": sys.executable,
            "python_version": sys.version,
            "cwd": str(Path.cwd()),
            "available_modules": {},
            "api_signatures": {},
        }
        for name in ["numpy", "pandas", "matplotlib", "sklearn", "statsmodels", "torch"]:
            module, error = try_import(name)
            env["available_modules"][name] = {
                "available": module is not None,
                "version": getattr(module, "__version__", None) if module is not None else None,
                "error": error,
            }
        statsmodels_api = None
        if env["available_modules"]["statsmodels"]["available"]:
            statsmodels_api, _ = try_import("statsmodels.api")
        if statsmodels_api is not None and hasattr(statsmodels_api, "MixedLM"):
            try:
                env["api_signatures"]["statsmodels.MixedLM.from_formula"] = str(
                    inspect.signature(statsmodels_api.MixedLM.from_formula)
                )
            except Exception as exc:
                env["api_signatures"]["statsmodels.MixedLM.from_formula"] = f"unavailable: {exc}"
        return env

    def add_error(self, stage: str, path: Optional[Path], exc: BaseException) -> None:
        self.errors.append(
            {
                "stage": stage,
                "path": str(path) if path else None,
                "error_type": type(exc).__name__,
                "message": str(exc),
            }
        )

    def run(self) -> None:
        safe_print("Discovering artifacts...")
        baseline_rows = self.load_baselines()
        lora_rows = self.load_task3_lora(training_mode="lora")
        rslora_rows = self.load_task4_rslora(training_mode="rslora")
        self.master_rows = baseline_rows + lora_rows + rslora_rows
        safe_print(f"Loaded {len(self.master_rows)} total runs.")

        metric_families = self.discover_metric_families()
        master_path = self.outputs_dir / "master_results_table.csv"
        summary_path = self.outputs_dir / "summary_by_condition.csv"
        bootstrap_path = self.outputs_dir / "paired_bootstrap_rank_comparisons.csv"
        regression_path = self.outputs_dir / "mixed_effects_results.json"
        figure_frontier = self.outputs_dir / "rank_performance_frontier.svg"
        figure_reversal = self.outputs_dir / "rank_reversal_comparisons.svg"

        self.write_master_table(master_path)
        summary_rows = self.write_summary_table(summary_path)
        bootstrap_rows = self.compute_bootstrap_comparisons(bootstrap_path)
        regression_results = self.fit_regression()
        write_json(regression_path, regression_results)
        self.generate_frontier_figure(summary_rows, figure_frontier)
        self.generate_rank_comparison_figure(bootstrap_rows, figure_reversal)
        self.maybe_extract_research_seeds(bootstrap_rows)

        conclusion = self.build_conclusion(summary_rows, bootstrap_rows, regression_results)
        results = {
            "status": "ok" if self.master_rows else "partial",
            "project_root": str(self.project_root),
            "task_dir": str(self.task_dir),
            "environment": self.environment,
            "warnings": self.warnings,
            "errors": self.errors,
            "artifact_counts": {
                "baseline_runs": len(baseline_rows),
                "lora_runs": len(lora_rows),
                "rslora_runs": len(rslora_rows),
                "master_rows": len(self.master_rows),
                "paired_bootstrap_rows": len(bootstrap_rows),
            },
            "discovered_metric_families": metric_families,
            "table_paths": {
                "master_results_table": str(master_path.relative_to(self.outputs_dir)),
                "summary_by_condition": str(summary_path.relative_to(self.outputs_dir)),
                "paired_bootstrap_rank_comparisons": str(bootstrap_path.relative_to(self.outputs_dir)),
                "mixed_effects_results": str(regression_path.relative_to(self.outputs_dir)),
            },
            "figure_paths": {
                "rank_performance_frontier": str(figure_frontier.relative_to(self.outputs_dir)),
                "rank_reversal_comparisons": str(figure_reversal.relative_to(self.outputs_dir)),
            },
            "conclusion": conclusion,
            "research_seeds": self.research_seeds or None,
        }
        write_json(self.outputs_dir / "results.json", results)
        if self.research_seeds:
            if len(self.research_seeds) == 1:
                write_json(self.outputs_dir / "research_seed.json", self.research_seeds[0])
            else:
                write_json(self.outputs_dir / "research_seeds.json", self.research_seeds)
        safe_print("Analysis complete.")

    def load_baselines(self) -> List[Dict[str, Any]]:
        safe_print("Loading baseline runs...")
        baseline_csv = self.exp_dir / "task_02" / "artifacts" / "baseline_runs.csv"
        rows: List[Dict[str, Any]] = []
        for csv_row in read_csv_rows(baseline_csv):
            row: Dict[str, Any] = {
                "source_task": "task_02",
                "run_family": "baseline",
                "training_mode": csv_row.get("mode"),
                "adapter_type": "baseline",
                "dataset": csv_row.get("dataset"),
                "dataset_slug": csv_row.get("dataset_slug"),
                "examples_per_class": ensure_int(csv_row.get("examples_per_class")),
                "draw_id": ensure_int(csv_row.get("draw_id")),
                "seed": ensure_int(csv_row.get("seed")),
                "rank": 0,
                "backbone": "roberta-base",
                "backbone_slug": "roberta_base",
                "mode": csv_row.get("mode"),
            }
            for key, value in csv_row.items():
                if key in {"dataset", "dataset_slug", "examples_per_class", "draw_id", "seed", "mode"}:
                    continue
                row[key] = ensure_float(value)
            metrics_path = (
                self.exp_dir
                / "task_02"
                / "artifacts"
                / "runs"
                / row["dataset_slug"]
                / f"epc_{row['examples_per_class']:03d}"
                / f"draw_{row['draw_id']:02d}"
                / str(row["mode"])
                / "metrics.json"
            )
            test_pred_path = metrics_path.parent / "test_predictions.jsonl"
            valid_pred_path = metrics_path.parent / "validation_predictions.jsonl"
            row["metrics_path"] = str(metrics_path.relative_to(self.project_root)) if metrics_path.exists() else None
            row["test_predictions_path"] = str(test_pred_path.relative_to(self.project_root)) if test_pred_path.exists() else None
            row["validation_predictions_path"] = str(valid_pred_path.relative_to(self.project_root)) if valid_pred_path.exists() else None
            if metrics_path.exists():
                try:
                    payload = read_json(metrics_path)
                    row.update(flatten_metrics("", {"training": payload.get("training", {})}))
                except Exception as exc:
                    self.add_error("baseline_metrics_read", metrics_path, exc)
            self.attach_prediction_metrics(row, "test", test_pred_path)
            self.attach_prediction_metrics(row, "validation", valid_pred_path)
            rows.append(row)
        return rows

    def load_task3_lora(self, training_mode: str) -> List[Dict[str, Any]]:
        safe_print("Loading LoRA runs...")
        root = self.exp_dir / "task_03" / "artifacts" / "runs"
        rows: List[Dict[str, Any]] = []
        for metrics_path in sorted(root.glob("*/*/*/*/metrics.json")):
            try:
                payload = read_json(metrics_path)
                row = self.normalize_adapter_run(payload, metrics_path, source_task="task_03", training_mode=training_mode, adapter_type="lora")
                rows.append(row)
            except Exception as exc:
                self.add_error("task3_metrics_parse", metrics_path, exc)
        return rows

    def load_task4_rslora(self, training_mode: str) -> List[Dict[str, Any]]:
        safe_print("Loading rsLoRA runs...")
        root = self.exp_dir / "task_04" / "artifacts" / "runs"
        rows: List[Dict[str, Any]] = []
        if not root.exists():
            self.warnings.append("task_04 artifacts/runs directory is missing; rsLoRA analyses will be skipped.")
            return rows
        for metrics_path in sorted(root.glob("*/*/*/*/metrics.json")):
            try:
                payload = read_json(metrics_path)
                row = self.normalize_adapter_run(payload, metrics_path, source_task="task_04", training_mode=training_mode, adapter_type="rslora")
                rows.append(row)
            except Exception as exc:
                self.add_error("task4_metrics_parse", metrics_path, exc)
        if not rows:
            self.warnings.append("No rsLoRA metrics.json files were found under task_04/artifacts/runs.")
        return rows

    def normalize_adapter_run(
        self,
        payload: Dict[str, Any],
        metrics_path: Path,
        source_task: str,
        training_mode: str,
        adapter_type: str,
    ) -> Dict[str, Any]:
        row: Dict[str, Any] = {
            "source_task": source_task,
            "run_family": "adapter",
            "training_mode": training_mode,
            "adapter_type": adapter_type,
            "dataset": payload.get("dataset"),
            "dataset_slug": payload.get("dataset_slug"),
            "examples_per_class": ensure_int(payload.get("examples_per_class")),
            "draw_id": ensure_int(payload.get("draw_id")),
            "seed": ensure_int(payload.get("seed")),
            "rank": ensure_int(payload.get("rank")),
            "backbone": payload.get("model_name", "roberta-base"),
            "backbone_slug": str(payload.get("model_name", "roberta-base")).replace("-", "_"),
            "metrics_path": str(metrics_path.relative_to(self.project_root)),
        }
        row.update(flatten_metrics("", {"validation": payload.get("validation_metrics", {})}))
        row.update(flatten_metrics("", {"test": payload.get("test_metrics", {})}))
        for key in [
            "matched_compute_units",
            "resolved_matched_max_steps",
            "actual_update_steps",
            "trainable_parameters",
            "trainable_fraction",
            "wall_clock_seconds",
            "effective_batch_size",
            "learning_rate",
            "weight_decay",
            "nominal_epochs",
            "test_examples",
            "validation_examples",
            "slice_train_examples",
        ]:
            row[key] = payload.get(key)
        artifacts = payload.get("artifacts", {})
        test_pred_path = self.resolve_relative_artifact(artifacts.get("test_predictions"), metrics_path.parent)
        valid_pred_path = self.resolve_relative_artifact(artifacts.get("validation_predictions"), metrics_path.parent)
        row["test_predictions_path"] = str(test_pred_path.relative_to(self.project_root)) if test_pred_path and test_pred_path.exists() else None
        row["validation_predictions_path"] = str(valid_pred_path.relative_to(self.project_root)) if valid_pred_path and valid_pred_path.exists() else None
        self.attach_prediction_metrics(row, "test", test_pred_path)
        self.attach_prediction_metrics(row, "validation", valid_pred_path)
        return row

    def resolve_relative_artifact(self, path_value: Any, fallback_dir: Path) -> Optional[Path]:
        if not path_value:
            return None
        candidate = Path(str(path_value))
        if candidate.is_absolute():
            return candidate
        project_candidate = self.project_root / candidate
        if project_candidate.exists():
            return project_candidate
        fallback_candidate = fallback_dir / candidate.name
        if fallback_candidate.exists():
            return fallback_candidate
        exp_candidate = self.exp_dir / candidate
        if exp_candidate.exists():
            return exp_candidate
        return project_candidate

    def attach_prediction_metrics(self, row: Dict[str, Any], split: str, pred_path: Optional[Path]) -> None:
        if pred_path is None or not pred_path.exists():
            return
        try:
            records = read_jsonl(pred_path)
            computed = metric_from_predictions(records)
            for key in ["accuracy", "macro_f1", "brier_score", "ece", "num_examples"]:
                value = computed.get(key)
                if value is not None:
                    row[f"{split}_{key}_recomputed"] = value
                    row.setdefault(f"{split}_{key}", value)
            pred_key = self.run_key(row, split)
            self.prediction_store[pred_key] = {
                record.get("record_id"): record for record in records if "record_id" in record
            }
            row[f"{split}_prediction_schema"] = computed.get("schema", {})
        except Exception as exc:
            self.add_error(f"{split}_prediction_parse", pred_path, exc)

    def run_key(self, row: Dict[str, Any], split: str) -> str:
        return "|".join(
            [
                str(row.get("dataset_slug")),
                str(row.get("examples_per_class")),
                str(row.get("draw_id")),
                str(row.get("backbone")),
                str(row.get("training_mode")),
                str(row.get("rank")),
                split,
            ]
        )

    def discover_metric_families(self) -> Dict[str, List[str]]:
        prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_", "test_", "validation_"]
        columns = sorted({key for row in self.master_rows for key in row.keys()})
        discovered: Dict[str, List[str]] = {}
        for prefix in prefixes:
            matches = sorted(col for col in columns if col.startswith(prefix))
            if matches:
                discovered[prefix] = matches
        return discovered

    def write_master_table(self, path: Path) -> None:
        all_fields = sorted({field for row in self.master_rows for field in row.keys()})
        serializable_rows: List[Dict[str, Any]] = []
        for row in self.master_rows:
            clean = {}
            for key in all_fields:
                value = row.get(key)
                if isinstance(value, (dict, list)):
                    clean[key] = json.dumps(value, sort_keys=True, default=json_default)
                else:
                    clean[key] = value
            serializable_rows.append(clean)
        write_csv(path, serializable_rows, all_fields)

    def write_summary_table(self, path: Path) -> List[Dict[str, Any]]:
        groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = defaultdict(list)
        for row in self.master_rows:
            key = (
                row.get("dataset_slug"),
                row.get("backbone"),
                row.get("examples_per_class"),
                row.get("training_mode"),
                row.get("rank"),
            )
            groups[key].append(row)
        metric_names = sorted(
            {
                key
                for row in self.master_rows
                for key in row.keys()
                if key.startswith(("test_", "validation_"))
                and not key.endswith("_path")
                and not key.endswith("_schema")
                and isinstance(row.get(key), (int, float))
            }
        )
        summary_rows: List[Dict[str, Any]] = []
        for key, rows in sorted(groups.items()):
            out = {
                "dataset_slug": key[0],
                "backbone": key[1],
                "examples_per_class": key[2],
                "training_mode": key[3],
                "rank": key[4],
                "n_runs": len(rows),
            }
            for metric in metric_names:
                values = [float(row[metric]) for row in rows if isinstance(row.get(metric), (int, float))]
                if values:
                    out[f"{metric}_mean"] = mean(values)
                    out[f"{metric}_std"] = sample_std(values)
            summary_rows.append(out)
        fields = sorted({field for row in summary_rows for field in row.keys()})
        write_csv(path, summary_rows, fields)
        return summary_rows

    def compute_bootstrap_comparisons(self, path: Path) -> List[Dict[str, Any]]:
        safe_print("Running paired bootstrap comparisons...")
        rows_by_condition: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = defaultdict(list)
        for row in self.master_rows:
            if row.get("training_mode") not in {"lora", "rslora"}:
                continue
            rows_by_condition[
                (
                    row.get("dataset_slug"),
                    row.get("examples_per_class"),
                    row.get("draw_id"),
                    row.get("backbone"),
                    row.get("training_mode"),
                )
            ].append(row)
        comparisons: List[Dict[str, Any]] = []
        rng = random.Random(20260507)
        for key, rows in sorted(rows_by_condition.items()):
            by_rank = {int(row["rank"]): row for row in rows if row.get("rank") is not None}
            ranks = sorted(by_rank.keys())
            for i, low_rank in enumerate(ranks):
                for high_rank in ranks[i + 1 :]:
                    low = by_rank[low_rank]
                    high = by_rank[high_rank]
                    result = self.bootstrap_two_runs(low, high, rng)
                    if result is None:
                        continue
                    result.update(
                        {
                            "dataset_slug": key[0],
                            "examples_per_class": key[1],
                            "draw_id": key[2],
                            "backbone": key[3],
                            "training_mode": key[4],
                            "rank_low": low_rank,
                            "rank_high": high_rank,
                        }
                    )
                    comparisons.append(result)
        fields = sorted({field for row in comparisons for field in row.keys()}) if comparisons else [
            "dataset_slug",
            "examples_per_class",
            "draw_id",
            "backbone",
            "training_mode",
            "rank_low",
            "rank_high",
            "n_paired_examples",
            "metric",
            "delta_mean",
            "ci_low",
            "ci_high",
            "prob_low_beats_high",
        ]
        write_csv(path, comparisons, fields)
        return comparisons

    def bootstrap_two_runs(self, low: Dict[str, Any], high: Dict[str, Any], rng: random.Random) -> Optional[Dict[str, Any]]:
        low_store = self.prediction_store.get(self.run_key(low, "test"))
        high_store = self.prediction_store.get(self.run_key(high, "test"))
        if not low_store or not high_store:
            return None
        shared_ids = sorted(set(low_store) & set(high_store))
        if not shared_ids:
            return None
        labels: List[int] = []
        low_correct: List[int] = []
        high_correct: List[int] = []
        for rid in shared_ids:
            low_row = low_store[rid]
            high_row = high_store[rid]
            if "label" not in low_row or "prediction" not in low_row or "prediction" not in high_row:
                continue
            label = int(low_row["label"])
            labels.append(label)
            low_correct.append(int(int(low_row["prediction"]) == label))
            high_correct.append(int(int(high_row["prediction"]) == label))
        if not labels:
            return None
        deltas: List[float] = []
        n = len(labels)
        for _ in range(2000):
            idxs = [rng.randrange(n) for _ in range(n)]
            dl = sum(low_correct[i] for i in idxs) / n
            dh = sum(high_correct[i] for i in idxs) / n
            deltas.append(dl - dh)
        delta_mean = sum(low_correct) / n - sum(high_correct) / n
        wins = sum(1 for d in deltas if d > 0) / len(deltas)
        return {
            "metric": "accuracy",
            "n_paired_examples": n,
            "delta_mean": delta_mean,
            "ci_low": percentile(deltas, 0.025),
            "ci_high": percentile(deltas, 0.975),
            "prob_low_beats_high": wins,
        }

    def fit_regression(self) -> Dict[str, Any]:
        safe_print("Fitting regression...")
        if self.environment["available_modules"]["statsmodels"]["available"]:
            return self.fit_regression_statsmodels()
        self.warnings.append("statsmodels is unavailable; using a fixed-effects OLS fallback instead of MixedLM.")
        return self.fit_regression_fallback()

    def fit_regression_statsmodels(self) -> Dict[str, Any]:
        try:
            pd, _ = try_import("pandas")
            smf, _ = try_import("statsmodels.formula.api")
            if pd is None or smf is None:
                raise RuntimeError("pandas or statsmodels.formula.api could not be imported.")
            rows = []
            for row in self.master_rows:
                if row.get("training_mode") not in {"lora", "rslora"}:
                    continue
                value = row.get("test_accuracy_recomputed", row.get("test_accuracy"))
                if not isinstance(value, (int, float)):
                    continue
                rows.append(
                    {
                        "test_accuracy": float(value),
                        "rank": float(row.get("rank") or 0),
                        "log_rank": math.log2(max(1.0, float(row.get("rank") or 1))),
                        "training_mode": row.get("training_mode"),
                        "dataset_slug": row.get("dataset_slug"),
                        "examples_per_class": float(row.get("examples_per_class") or 0),
                        "draw_group": f"{row.get('dataset_slug')}::{row.get('draw_id')}",
                    }
                )
            if not rows:
                return {"method": "statsmodels_mixedlm", "status": "skipped", "reason": "no adapter rows"}
            df = pd.DataFrame(rows)
            model = smf.mixedlm(
                "test_accuracy ~ log_rank + C(training_mode) + C(dataset_slug) + examples_per_class",
                data=df,
                groups=df["draw_group"],
            )
            fit = model.fit(reml=False, method="lbfgs", maxiter=200, disp=False)
            return {
                "method": "statsmodels_mixedlm",
                "status": "ok",
                "n_rows": len(rows),
                "formula": "test_accuracy ~ log_rank + C(training_mode) + C(dataset_slug) + examples_per_class",
                "groups": "draw_group",
                "params": {str(k): float(v) for k, v in fit.params.items()},
                "pvalues": {str(k): float(v) for k, v in fit.pvalues.items()},
                "bse": {str(k): float(v) for k, v in fit.bse.items()},
                "aic": float(fit.aic) if fit.aic is not None else None,
                "bic": float(fit.bic) if fit.bic is not None else None,
                "converged": bool(getattr(fit, "converged", False)),
            }
        except Exception as exc:
            self.add_error("statsmodels_mixedlm", None, exc)
            self.warnings.append("statsmodels MixedLM failed; falling back to fixed-effects OLS.")
            return self.fit_regression_fallback()

    def fit_regression_fallback(self) -> Dict[str, Any]:
        rows = []
        for row in self.master_rows:
            if row.get("training_mode") not in {"lora", "rslora"}:
                continue
            y = row.get("test_accuracy_recomputed", row.get("test_accuracy"))
            if not isinstance(y, (int, float)):
                continue
            rows.append(row)
        if not rows:
            return {"method": "fixed_effects_ols_fallback", "status": "skipped", "reason": "no adapter rows"}
        datasets = sorted({str(row.get("dataset_slug")) for row in rows})
        modes = sorted({str(row.get("training_mode")) for row in rows})
        feature_names = ["intercept", "log_rank", "examples_per_class"]
        feature_names.extend(f"dataset[{name}]" for name in datasets[1:])
        feature_names.extend(f"mode[{name}]" for name in modes[1:])
        x: List[List[float]] = []
        y: List[float] = []
        for row in rows:
            cur = [1.0, math.log2(max(1.0, float(row.get("rank") or 1))), float(row.get("examples_per_class") or 0)]
            cur.extend(1.0 if row.get("dataset_slug") == name else 0.0 for name in datasets[1:])
            cur.extend(1.0 if row.get("training_mode") == name else 0.0 for name in modes[1:])
            x.append(cur)
            y.append(float(row.get("test_accuracy_recomputed", row.get("test_accuracy"))))
        beta = solve_normal_equation(x, y)
        preds = [sum(beta[j] * row[j] for j in range(len(beta))) for row in x]
        resid = [yy - pp for yy, pp in zip(y, preds)]
        sse = sum(r * r for r in resid)
        sst = sum((yy - (sum(y) / len(y))) ** 2 for yy in y)
        return {
            "method": "fixed_effects_ols_fallback",
            "status": "ok",
            "n_rows": len(rows),
            "feature_names": feature_names,
            "coefficients": {name: beta[i] for i, name in enumerate(feature_names)},
            "r_squared": None if sst == 0 else 1.0 - sse / sst,
            "notes": [
                "statsmodels was unavailable in the interpreter used by python run.py",
                "this is an unpooled fixed-effects OLS approximation, not a true mixed-effects model",
            ],
        }

    def generate_frontier_figure(self, summary_rows: List[Dict[str, Any]], path: Path) -> None:
        plot_rows = [
            row
            for row in summary_rows
            if row.get("training_mode") in {"lora", "rslora"}
            and isinstance(row.get("rank"), int)
            and isinstance(row.get("test_accuracy_mean"), (int, float))
        ]
        datasets = sorted({str(row["dataset_slug"]) for row in plot_rows})
        width = 1100
        height = 350 * max(1, len(datasets))
        pad = 70
        lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="#fffdf8"/>',
            '<text x="40" y="36" font-size="22" font-family="Helvetica, Arial, sans-serif" fill="#1f2937">Rank-performance frontiers</text>',
        ]
        colors = {"lora": "#0f766e", "rslora": "#b45309"}
        for d_idx, dataset in enumerate(datasets):
            top = d_idx * 350 + 60
            rows = [row for row in plot_rows if row["dataset_slug"] == dataset]
            if not rows:
                continue
            xs = sorted({int(row["rank"]) for row in rows})
            ys = [float(row["test_accuracy_mean"]) for row in rows]
            y_min = min(ys)
            y_max = max(ys)
            if y_min == y_max:
                y_min -= 0.01
                y_max += 0.01
            x0, x1 = pad, width - 60
            y0, y1 = top + 240, top + 20
            lines.append(f'<text x="{pad}" y="{top}" font-size="18" font-family="Helvetica, Arial, sans-serif" fill="#111827">{dataset}</text>')
            lines.append(f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" stroke="#9ca3af" stroke-width="1"/>')
            lines.append(f'<line x1="{x0}" y1="{y1}" x2="{x0}" y2="{y0}" stroke="#9ca3af" stroke-width="1"/>')
            for tick in range(5):
                frac = tick / 4
                yv = y_min + (y_max - y_min) * frac
                yp = y0 - frac * (y0 - y1)
                lines.append(f'<line x1="{x0}" y1="{yp:.1f}" x2="{x1}" y2="{yp:.1f}" stroke="#f3f4f6" stroke-width="1"/>')
                lines.append(f'<text x="{x0-10}" y="{yp+4:.1f}" text-anchor="end" font-size="11" font-family="Helvetica, Arial, sans-serif" fill="#6b7280">{yv:.3f}</text>')
            for mode in ["lora", "rslora"]:
                subset = sorted([row for row in rows if row["training_mode"] == mode], key=lambda r: (r["rank"], r["examples_per_class"]))
                if not subset:
                    continue
                point_strings = []
                for row in subset:
                    xv = math.log2(max(1, int(row["rank"])))
                    xmin = math.log2(max(1, min(xs)))
                    xmax = math.log2(max(1, max(xs)))
                    xfrac = 0.5 if xmin == xmax else (xv - xmin) / (xmax - xmin)
                    yfrac = (float(row["test_accuracy_mean"]) - y_min) / (y_max - y_min)
                    xp = x0 + xfrac * (x1 - x0)
                    yp = y0 - yfrac * (y0 - y1)
                    point_strings.append(f"{xp:.1f},{yp:.1f}")
                    lines.append(f'<circle cx="{xp:.1f}" cy="{yp:.1f}" r="4" fill="{colors[mode]}"/>')
                    lines.append(f'<text x="{xp:.1f}" y="{y0+18}" text-anchor="middle" font-size="11" font-family="Helvetica, Arial, sans-serif" fill="#4b5563">r{int(row["rank"])}</text>')
                if len(point_strings) >= 2:
                    lines.append(f'<polyline fill="none" stroke="{colors[mode]}" stroke-width="2.5" points="{" ".join(point_strings)}"/>')
        lines.append('<rect x="820" y="12" width="240" height="32" rx="6" fill="#f8fafc" stroke="#e5e7eb"/>')
        lines.append('<line x1="838" y1="28" x2="868" y2="28" stroke="#0f766e" stroke-width="3"/>')
        lines.append('<text x="876" y="32" font-size="13" font-family="Helvetica, Arial, sans-serif" fill="#111827">LoRA</text>')
        lines.append('<line x1="930" y1="28" x2="960" y2="28" stroke="#b45309" stroke-width="3"/>')
        lines.append('<text x="968" y="32" font-size="13" font-family="Helvetica, Arial, sans-serif" fill="#111827">rsLoRA</text>')
        lines.append("</svg>")
        path.write_text("\n".join(lines), encoding="utf-8")

    def generate_rank_comparison_figure(self, bootstrap_rows: List[Dict[str, Any]], path: Path) -> None:
        rows = [row for row in bootstrap_rows if row.get("metric") == "accuracy"]
        width = 1000
        row_h = 28
        height = max(180, 100 + row_h * max(1, len(rows)))
        x_left, x_right = 140, width - 80
        lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<rect width="100%" height="100%" fill="#ffffff"/>',
            '<text x="30" y="34" font-size="22" font-family="Helvetica, Arial, sans-serif" fill="#111827">Paired rank-reversal comparisons</text>',
        ]
        if not rows:
            lines.append('<text x="30" y="80" font-size="14" font-family="Helvetica, Arial, sans-serif" fill="#6b7280">No paired comparisons were available from the current artifact set.</text>')
            lines.append("</svg>")
            path.write_text("\n".join(lines), encoding="utf-8")
            return
        deltas = [float(row["delta_mean"]) for row in rows if row.get("delta_mean") is not None]
        lo = min(float(row["ci_low"]) for row in rows if row.get("ci_low") is not None)
        hi = max(float(row["ci_high"]) for row in rows if row.get("ci_high") is not None)
        lo = min(lo, -0.01)
        hi = max(hi, 0.01)
        zero_x = x_left + (0 - lo) / (hi - lo) * (x_right - x_left)
        lines.append(f'<line x1="{zero_x:.1f}" y1="60" x2="{zero_x:.1f}" y2="{height-30}" stroke="#d1d5db" stroke-width="2"/>')
        for i, row in enumerate(rows):
            y = 80 + i * row_h
            label = f"{row['dataset_slug']} epc={row['examples_per_class']} draw={row['draw_id']} {row['training_mode']} r{row['rank_low']}-r{row['rank_high']}"
            ci_low = float(row["ci_low"])
            ci_high = float(row["ci_high"])
            delta = float(row["delta_mean"])
            x1 = x_left + (ci_low - lo) / (hi - lo) * (x_right - x_left)
            x2 = x_left + (ci_high - lo) / (hi - lo) * (x_right - x_left)
            xm = x_left + (delta - lo) / (hi - lo) * (x_right - x_left)
            color = "#0f766e" if delta > 0 else "#991b1b"
            lines.append(f'<text x="30" y="{y+4}" font-size="11" font-family="Helvetica, Arial, sans-serif" fill="#374151">{label}</text>')
            lines.append(f'<line x1="{x1:.1f}" y1="{y}" x2="{x2:.1f}" y2="{y}" stroke="{color}" stroke-width="2.5"/>')
            lines.append(f'<circle cx="{xm:.1f}" cy="{y}" r="4" fill="{color}"/>')
        lines.append("</svg>")
        path.write_text("\n".join(lines), encoding="utf-8")

    def maybe_extract_research_seeds(self, bootstrap_rows: List[Dict[str, Any]]) -> None:
        strong = [
            row for row in bootstrap_rows
            if row.get("ci_low") is not None
            and float(row["ci_low"]) > 0.0
            and float(row.get("delta_mean", 0.0)) >= 0.03
            and int(row.get("rank_low", 0)) < int(row.get("rank_high", 0))
        ]
        for row in strong:
            self.research_seeds.append(
                {
                    "title": f"Lower LoRA rank beats higher rank on {row['dataset_slug']} at epc={row['examples_per_class']}",
                    "summary": (
                        f"Paired bootstrap on shared test records found rank {row['rank_low']} outperforming rank "
                        f"{row['rank_high']} by {float(row['delta_mean']):.3f} accuracy points "
                        f"with a 95% CI of [{float(row['ci_low']):.3f}, {float(row['ci_high']):.3f}]."
                    ),
                    "seed_type": "subgroup_reversal",
                    "trigger": "Low-rank adapter achieved a statistically positive paired advantage over a higher-rank adapter.",
                    "follow_up_questions": [
                        "Does this reversal persist across more slice draws and additional backbones?",
                        "Is the effect explained by optimization instability at matched compute rather than rank itself?",
                        "Does rsLoRA preserve or remove the same reversal on the identical slice?"
                    ],
                    "tags": ["lora", "rank-reversal", "few-shot", "matched-compute"],
                    "confidence": "medium",
                    "evidence_paths": [
                        "paired_bootstrap_rank_comparisons.csv",
                        "rank_reversal_comparisons.svg",
                        "master_results_table.csv",
                    ],
                }
            )

    def build_conclusion(
        self,
        summary_rows: List[Dict[str, Any]],
        bootstrap_rows: List[Dict[str, Any]],
        regression_results: Dict[str, Any],
    ) -> Dict[str, Any]:
        lora_summaries = [row for row in summary_rows if row.get("training_mode") == "lora"]
        best_low = []
        for row in bootstrap_rows:
            if row.get("training_mode") != "lora":
                continue
            delta = row.get("delta_mean")
            if delta is None:
                continue
            best_low.append(row)
        positive = [row for row in best_low if float(row["delta_mean"]) > 0]
        conclusive = [row for row in positive if row.get("ci_low") is not None and float(row["ci_low"]) > 0]
        rslora_present = any(row.get("training_mode") == "rslora" for row in summary_rows)
        if conclusive:
            headline = "Low-rank LoRA outperformed at least one higher-rank LoRA condition under matched compute in the available paired comparisons."
        elif positive:
            headline = "The available paired comparisons weakly favor some lower-rank LoRA conditions, but the current evidence is not uniformly conclusive."
        else:
            headline = "The available artifact set does not support a claim that lower-rank LoRA beats higher-rank LoRA under matched compute."
        if not rslora_present:
            rslora_note = "rsLoRA artifacts were not present in this checkout, so the script could not evaluate whether rsLoRA changes the conclusion."
        else:
            rslora_note = "rsLoRA artifacts were present and were included in the same summaries and model fits."
        return {
            "headline": headline,
            "rslora_note": rslora_note,
            "paired_comparison_count": len(bootstrap_rows),
            "conclusive_low_rank_wins": len(conclusive),
            "regression_method": regression_results.get("method"),
            "regression_status": regression_results.get("status"),
        }


def transpose(matrix: Sequence[Sequence[float]]) -> List[List[float]]:
    return [list(col) for col in zip(*matrix)]


def matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> List[List[float]]:
    bt = transpose(b)
    out: List[List[float]] = []
    for row in a:
        out_row = []
        for col in bt:
            out_row.append(sum(float(x) * float(y) for x, y in zip(row, col)))
        out.append(out_row)
    return out


def solve_linear_system(a: List[List[float]], b: List[float]) -> List[float]:
    n = len(a)
    aug = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise RuntimeError("Singular matrix in regression fallback.")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        denom = aug[col][col]
        aug[col] = [value / denom for value in aug[col]]
        for row in range(n):
            if row == col:
                continue
            factor = aug[row][col]
            aug[row] = [cur - factor * piv for cur, piv in zip(aug[row], aug[col])]
    return [aug[i][-1] for i in range(n)]


def solve_normal_equation(x: List[List[float]], y: List[float]) -> List[float]:
    xt = transpose(x)
    xtx = matmul(xt, x)
    xty = [sum(float(a) * float(b) for a, b in zip(col, y)) for col in xt]
    ridge = 1e-8
    for i in range(len(xtx)):
        xtx[i][i] += ridge
    return solve_linear_system(xtx, xty)


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    analyzer = Analyzer(task_dir)
    try:
        analyzer.run()
        return 0
    except Exception as exc:
        analyzer.add_error("fatal", None, exc)
        failure = {
            "status": "error",
            "project_root": str(analyzer.project_root),
            "task_dir": str(task_dir),
            "environment": analyzer.environment,
            "errors": analyzer.errors + [
                {
                    "stage": "fatal_traceback",
                    "path": None,
                    "error_type": type(exc).__name__,
                    "message": "".join(traceback.format_exception(exc)),
                }
            ],
        }
        write_json(task_dir / "results.json", failure)
        safe_print(f"Fatal error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())