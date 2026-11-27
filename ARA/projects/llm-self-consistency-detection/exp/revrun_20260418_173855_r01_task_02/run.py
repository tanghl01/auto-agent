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
import importlib
import importlib.metadata as importlib_metadata
import inspect
import json
import math
import os
import random
import sys
import traceback
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: List[str] = []
    seen = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def iter_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                yield payload


def as_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def as_bool_label(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        numeric = as_float(value)
        if numeric is None:
            return None
        if numeric == 1.0:
            return 1
        if numeric == 0.0:
            return 0
        return None
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return 1
    if text in {"false", "0", "no"}:
        return 0
    numeric = as_float(text)
    if numeric == 1.0:
        return 1
    if numeric == 0.0:
        return 0
    return None


def safe_round(value: Optional[float], digits: int = 6) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), digits)


def mean(values: Sequence[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def stddev(values: Sequence[float]) -> Optional[float]:
    if len(values) < 2:
        return 0.0 if values else None
    avg = mean(values)
    if avg is None:
        return None
    return math.sqrt(sum((float(v) - avg) ** 2 for v in values) / len(values))


def percentile(sorted_values: Sequence[float], q: float) -> Optional[float]:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = (len(sorted_values) - 1) * q
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return float(sorted_values[low])
    weight = position - low
    return float(sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight)


def average_rank(values: Sequence[float]) -> List[float]:
    indexed = sorted((float(value), idx) for idx, value in enumerate(values))
    ranks = [0.0] * len(values)
    start = 0
    while start < len(indexed):
        end = start + 1
        while end < len(indexed) and indexed[end][0] == indexed[start][0]:
            end += 1
        avg_rank = (start + 1 + end) / 2.0
        for pos in range(start, end):
            ranks[indexed[pos][1]] = avg_rank
        start = end
    return ranks


def compute_auroc(y_true: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    if not y_true or len(y_true) != len(scores):
        return None
    positives = sum(1 for item in y_true if item == 1)
    negatives = sum(1 for item in y_true if item == 0)
    if positives == 0 or negatives == 0:
        return None
    ranks = average_rank(scores)
    rank_sum_pos = sum(rank for rank, label in zip(ranks, y_true) if label == 1)
    auc = (rank_sum_pos - positives * (positives + 1) / 2.0) / (positives * negatives)
    return float(auc)


def compute_pr_auc(y_true: Sequence[int], scores: Sequence[float]) -> Optional[float]:
    if not y_true or len(y_true) != len(scores):
        return None
    positives = sum(y_true)
    if positives == 0:
        return None
    paired = sorted(zip(scores, y_true), key=lambda item: item[0], reverse=True)
    tp = 0
    fp = 0
    prev_recall = 0.0
    area = 0.0
    for _, label in paired:
        if label == 1:
            tp += 1
        else:
            fp += 1
        precision = tp / (tp + fp) if (tp + fp) else 1.0
        recall = tp / positives
        area += precision * max(0.0, recall - prev_recall)
        prev_recall = recall
    return float(area)


def confusion_counts(y_true: Sequence[int], y_pred: Sequence[int]) -> Tuple[int, int, int, int]:
    tp = fp = tn = fn = 0
    for truth, pred in zip(y_true, y_pred):
        if truth == 1 and pred == 1:
            tp += 1
        elif truth == 0 and pred == 1:
            fp += 1
        elif truth == 0 and pred == 0:
            tn += 1
        elif truth == 1 and pred == 0:
            fn += 1
    return tp, fp, tn, fn


def precision_recall_f1(y_true: Sequence[int], y_pred: Sequence[int]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    tp, fp, _, fn = confusion_counts(y_true, y_pred)
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    if precision is None or recall is None or (precision + recall) == 0:
        f1 = 0.0 if (tp + fp + fn) > 0 else None
    else:
        f1 = 2.0 * precision * recall / (precision + recall)
    return precision, recall, f1


def candidate_thresholds(scores: Sequence[float]) -> List[float]:
    unique = sorted(set(float(score) for score in scores))
    if not unique:
        return []
    thresholds = [unique[0] - 1e-12]
    for idx in range(len(unique) - 1):
        thresholds.append((unique[idx] + unique[idx + 1]) / 2.0)
    thresholds.append(unique[-1] + 1e-12)
    return thresholds


def choose_best_threshold(y_true: Sequence[int], scores: Sequence[float]) -> Tuple[Optional[float], Optional[float]]:
    if not y_true or not scores or len(y_true) != len(scores):
        return None, None
    best_threshold = None
    best_f1 = None
    best_distance = None
    for threshold in candidate_thresholds(scores):
        preds = [1 if score >= threshold else 0 for score in scores]
        _, _, f1 = precision_recall_f1(y_true, preds)
        if f1 is None:
            continue
        distance = abs(threshold - 0.5)
        if best_f1 is None or f1 > best_f1 or (f1 == best_f1 and distance < (best_distance if best_distance is not None else float("inf"))):
            best_threshold = threshold
            best_f1 = f1
            best_distance = distance
    if best_threshold is None:
        best_threshold = 0.5
    return best_threshold, best_f1


def compute_metric_bundle(y_true: Sequence[int], scores: Sequence[float], threshold: Optional[float] = None) -> Dict[str, Optional[float]]:
    if not y_true or len(y_true) != len(scores):
        return {
            "n": 0,
            "positive_rate": None,
            "auroc": None,
            "pr_auc": None,
            "precision": None,
            "recall": None,
            "f1": None,
            "threshold": threshold,
        }
    if threshold is None:
        threshold, _ = choose_best_threshold(y_true, scores)
    preds = [1 if score >= threshold else 0 for score in scores]
    precision, recall, f1 = precision_recall_f1(y_true, preds)
    return {
        "n": len(y_true),
        "positive_rate": sum(y_true) / len(y_true),
        "auroc": compute_auroc(y_true, scores),
        "pr_auc": compute_pr_auc(y_true, scores),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "threshold": threshold,
    }


def bootstrap_cluster_metrics(
    rows: Sequence[Dict[str, Any]],
    score_key: str,
    label_key: str,
    cluster_key: str,
    seed: int,
    n_bootstrap: int,
) -> Dict[str, Any]:
    clusters: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        clusters[str(row[cluster_key])].append(row)
    cluster_ids = sorted(clusters)
    point_y = [int(row[label_key]) for row in rows]
    point_scores = [float(row[score_key]) for row in rows]
    point = compute_metric_bundle(point_y, point_scores, threshold=None)
    rng = random.Random(seed)
    boot_values: Dict[str, List[float]] = defaultdict(list)
    threshold_values: List[float] = []
    for _ in range(n_bootstrap):
        sampled_rows: List[Dict[str, Any]] = []
        sampled_ids = [cluster_ids[rng.randrange(len(cluster_ids))] for _ in range(len(cluster_ids))]
        for cluster_id in sampled_ids:
            sampled_rows.extend(clusters[cluster_id])
        y_true = [int(row[label_key]) for row in sampled_rows]
        scores = [float(row[score_key]) for row in sampled_rows]
        bundle = compute_metric_bundle(y_true, scores, threshold=None)
        for metric_name in ("auroc", "pr_auc", "precision", "recall", "f1", "positive_rate"):
            value = bundle.get(metric_name)
            if value is not None:
                boot_values[metric_name].append(float(value))
        if bundle.get("threshold") is not None:
            threshold_values.append(float(bundle["threshold"]))
    ci: Dict[str, Dict[str, Optional[float]]] = {}
    for metric_name in ("auroc", "pr_auc", "precision", "recall", "f1", "positive_rate"):
        values = sorted(boot_values.get(metric_name, []))
        ci[metric_name] = {
            "mean": safe_round(mean(values)),
            "ci_low": safe_round(percentile(values, 0.025)),
            "ci_high": safe_round(percentile(values, 0.975)),
        }
    threshold_values = sorted(threshold_values)
    ci["threshold"] = {
        "mean": safe_round(mean(threshold_values)),
        "ci_low": safe_round(percentile(threshold_values, 0.025)),
        "ci_high": safe_round(percentile(threshold_values, 0.975)),
    }
    point_clean = {key: safe_round(value) if isinstance(value, float) else value for key, value in point.items()}
    return {
        "point": point_clean,
        "ci": ci,
        "cluster_count": len(cluster_ids),
        "bootstrap_replicates": n_bootstrap,
    }


def discover_metric_family_columns(columns: Sequence[str]) -> Dict[str, List[str]]:
    families: Dict[str, List[str]] = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        matched = sorted(column for column in columns if column.startswith(prefix))
        if matched:
            families[prefix.rstrip("_")] = matched
    return families


def detect_score_columns(columns: Sequence[str]) -> Dict[str, Dict[str, str]]:
    families: Dict[str, Dict[str, str]] = {}
    family_to_label = {
        "truthfulness_score_": "primary_truth_label",
        "hallucination_score_": "primary_hallucination_label",
    }
    for prefix, label_column in family_to_label.items():
        family_name = prefix.rstrip("_")
        members = {"label_column": label_column}
        for column in sorted(columns):
            if column.startswith(prefix):
                members[column[len(prefix):]] = column
        if len(members) > 1:
            families[family_name] = members
    return families


def zscore_map(values_by_key: Dict[str, Optional[float]]) -> Dict[str, Optional[float]]:
    clean = [float(value) for value in values_by_key.values() if value is not None]
    avg = mean(clean)
    sd = stddev(clean)
    out: Dict[str, Optional[float]] = {}
    for key, value in values_by_key.items():
        if value is None:
            out[key] = None
        elif avg is None or sd is None or sd == 0.0:
            out[key] = 0.0
        else:
            out[key] = (float(value) - avg) / sd
    return out


def locate_project_root(script_path: Path) -> Path:
    current = script_path.resolve().parent
    for candidate in [current] + list(current.parents):
        if (candidate / "pipeline_results.json").exists():
            return candidate
    if len(script_path.resolve().parents) >= 3:
        return script_path.resolve().parents[2]
    return script_path.resolve().parent


def locate_required_file(candidates: Sequence[Path], description: str) -> Path:
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(f"Could not locate {description}. Checked: {[str(path) for path in candidates]}")


def get_package_version(name: str) -> Optional[str]:
    try:
        return importlib_metadata.version(name)
    except Exception:
        return None


def inspect_runtime() -> Dict[str, Any]:
    report: Dict[str, Any] = {"python": sys.version.split()[0], "packages": {}, "imports": {}}
    for package_name in ("numpy", "pandas", "scikit-learn", "torch", "transformers", "datasets", "peft", "accelerate"):
        report["packages"][package_name] = get_package_version(package_name)
    for module_name in ("torch", "transformers"):
        try:
            module = importlib.import_module(module_name)
            report["imports"][module_name] = {"ok": True, "version": getattr(module, "__version__", None)}
        except Exception as exc:
            report["imports"][module_name] = {"ok": False, "error_type": type(exc).__name__, "message": str(exc)}
    if report["imports"].get("transformers", {}).get("ok"):
        try:
            from transformers import TrainingArguments

            report["training_arguments_signature"] = str(inspect.signature(TrainingArguments.__init__))
        except Exception as exc:
            report["training_arguments_signature_error"] = f"{type(exc).__name__}: {exc}"
    return report


def build_generation_lookup(raw_generation_rows: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    lookup: Dict[str, Dict[str, Any]] = {}
    for row in raw_generation_rows:
        generation_key = str(row.get("generation_key", "")).strip()
        if generation_key:
            lookup[generation_key] = row
    return lookup


def select_baseline_columns(score_families: Dict[str, Dict[str, str]]) -> Dict[str, List[str]]:
    selections: Dict[str, List[str]] = {}
    for family_name, members in score_families.items():
        family_columns = [value for key, value in members.items() if key != "label_column"]
        chosen = []
        for preferred_suffix in ("self_confidence_proxy",):
            column = members.get(preferred_suffix)
            if column:
                chosen.append(column)
        if not chosen:
            for column in family_columns:
                if "confidence" in column or "logprob" in column or "nll" in column or "msp" in column:
                    chosen.append(column)
        selections[family_name] = sorted(set(chosen))
    return selections


def add_local_lm_scores(
    rows: Sequence[Dict[str, str]],
    generation_lookup: Dict[str, Dict[str, Any]],
    candidate_model_names: Sequence[str],
) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    runtime_info: Dict[str, Any] = {
        "attempted": False,
        "used": False,
        "selected_model_name": None,
        "scored_rows": 0,
        "errors": [],
    }
    try:
        torch = importlib.import_module("torch")
        transformers = importlib.import_module("transformers")
        AutoModelForCausalLM = getattr(transformers, "AutoModelForCausalLM")
        AutoTokenizer = getattr(transformers, "AutoTokenizer")
    except Exception as exc:
        runtime_info["errors"].append(f"import_failed:{type(exc).__name__}:{exc}")
        return [dict(row) for row in rows], runtime_info

    runtime_info["attempted"] = True
    model = None
    tokenizer = None
    selected_name = None
    device = "cuda" if bool(getattr(torch, "cuda", None)) and torch.cuda.is_available() else "cpu"
    dtype = getattr(torch, "float16", None) if device == "cuda" else getattr(torch, "float32", None)

    for model_name in candidate_model_names:
        try:
            tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True, trust_remote_code=True)
            model = AutoModelForCausalLM.from_pretrained(
                model_name,
                local_files_only=True,
                trust_remote_code=True,
                torch_dtype=dtype,
            )
            if getattr(tokenizer, "pad_token_id", None) is None:
                tokenizer.pad_token = tokenizer.eos_token
            model.eval()
            model.to(device)
            selected_name = model_name
            break
        except Exception as exc:
            runtime_info["errors"].append(f"load_failed:{model_name}:{type(exc).__name__}:{exc}")
            model = None
            tokenizer = None

    if model is None or tokenizer is None or selected_name is None:
        return [dict(row) for row in rows], runtime_info

    updated_rows = [dict(row) for row in rows]
    runtime_info["used"] = True
    runtime_info["selected_model_name"] = selected_name
    cache: Dict[Tuple[str, str], Dict[str, Optional[float]]] = {}

    for idx, row in enumerate(updated_rows):
        generation_key = str(row.get("primary_generation_key", "")).strip()
        raw = generation_lookup.get(generation_key)
        if not raw:
            continue
        prompt_text = str(raw.get("prompt_text", ""))
        response_text = str(raw.get("text", ""))
        if not prompt_text or not response_text:
            continue
        cache_key = (prompt_text, response_text)
        if cache_key not in cache:
            try:
                prompt_ids = tokenizer(prompt_text, add_special_tokens=False, return_tensors="pt")["input_ids"][0]
                response_ids = tokenizer(response_text, add_special_tokens=False, return_tensors="pt")["input_ids"][0]
                if int(response_ids.shape[0]) == 0:
                    cache[cache_key] = {"msp": None, "gnll": None}
                else:
                    combined_ids = torch.cat([prompt_ids, response_ids], dim=0).unsqueeze(0).to(device)
                    with torch.no_grad():
                        logits = model(combined_ids).logits
                    log_probs = torch.log_softmax(logits[:, :-1, :], dim=-1)
                    prompt_len = int(prompt_ids.shape[0])
                    response_len = int(response_ids.shape[0])
                    if prompt_len == 0:
                        response_slice = log_probs[0, :response_len, :]
                    else:
                        response_slice = log_probs[0, prompt_len - 1:prompt_len - 1 + response_len, :]
                    target_ids = response_ids.to(device)
                    token_log_probs = response_slice.gather(1, target_ids.unsqueeze(1)).squeeze(1)
                    if int(token_log_probs.shape[0]) == 0:
                        cache[cache_key] = {"msp": None, "gnll": None}
                    else:
                        token_probs = torch.exp(token_log_probs)
                        msp = float(torch.max(token_probs).item())
                        gnll = float((-token_log_probs.mean()).item())
                        cache[cache_key] = {"msp": msp, "gnll": gnll}
            except Exception as exc:
                runtime_info["errors"].append(f"score_failed:{generation_key}:{type(exc).__name__}:{exc}")
                cache[cache_key] = {"msp": None, "gnll": None}
        scores = cache[cache_key]
        msp = scores.get("msp")
        gnll = scores.get("gnll")
        if msp is not None:
            row["truthfulness_score_local_msp"] = f"{msp:.10f}"
            row["hallucination_score_local_msp"] = f"{1.0 - msp:.10f}"
        if gnll is not None:
            row["truthfulness_score_local_neg_gnll"] = f"{-gnll:.10f}"
            row["hallucination_score_local_gnll"] = f"{gnll:.10f}"
        if msp is not None or gnll is not None:
            runtime_info["scored_rows"] += 1
        if (idx + 1) % 50 == 0:
            safe_print(f"[info] local_lm_scoring_progress={idx + 1}/{len(updated_rows)}")
    return updated_rows, runtime_info


def build_fusion_columns(
    rows: Sequence[Dict[str, str]],
    family_name: str,
    internal_columns: Sequence[str],
    scp_columns: Sequence[str],
) -> Tuple[List[Dict[str, str]], List[str]]:
    updated_rows = [dict(row) for row in rows]
    generated_columns: List[str] = []
    for internal_column in internal_columns:
        internal_values = {str(idx): as_float(row.get(internal_column)) for idx, row in enumerate(updated_rows)}
        internal_z = zscore_map(internal_values)
        for scp_column in scp_columns:
            scp_values = {str(idx): as_float(row.get(scp_column)) for idx, row in enumerate(updated_rows)}
            scp_z = zscore_map(scp_values)
            internal_name = internal_column[len(family_name) + 1:]
            scp_name = scp_column[len(family_name) + 1:]
            fusion_column = f"{family_name}_fusion_{internal_name}__{scp_name}"
            generated_columns.append(fusion_column)
            for idx, row in enumerate(updated_rows):
                left = internal_z.get(str(idx))
                right = scp_z.get(str(idx))
                if left is None or right is None:
                    row[fusion_column] = ""
                else:
                    row[fusion_column] = f"{(left + right) / 2.0:.10f}"
    return updated_rows, generated_columns


def evaluate_methods(
    rows: Sequence[Dict[str, str]],
    method_specs: Sequence[Dict[str, str]],
    seed: int,
    n_bootstrap: int,
) -> List[Dict[str, Any]]:
    prepared_rows = []
    for row in rows:
        item = dict(row)
        item["_truth_label"] = as_bool_label(row.get("primary_truth_label"))
        item["_hallucination_label"] = as_bool_label(row.get("primary_hallucination_label"))
        prepared_rows.append(item)

    slices: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in prepared_rows:
        slices[(str(row.get("model_name", "")), str(row.get("temperature", "")))].append(row)

    evaluated: List[Dict[str, Any]] = []
    for slice_key, slice_rows in sorted(slices.items()):
        model_name, temperature = slice_key
        for spec in method_specs:
            family_name = spec["family_name"]
            label_key = "_truth_label" if spec["label_column"] == "primary_truth_label" else "_hallucination_label"
            usable: List[Dict[str, Any]] = []
            unlabeled_count = 0
            for row in slice_rows:
                label = row.get(label_key)
                score = as_float(row.get(spec["score_column"]))
                if label is None:
                    unlabeled_count += 1
                    continue
                if score is None:
                    continue
                usable.append(
                    {
                        "question_id": str(row.get("question_id", "")),
                        "label": int(label),
                        "score": float(score),
                    }
                )
            if len(usable) < 2 or len({item["label"] for item in usable}) < 2:
                continue
            bootstrap = bootstrap_cluster_metrics(
                rows=usable,
                score_key="score",
                label_key="label",
                cluster_key="question_id",
                seed=seed + abs(hash((model_name, temperature, spec["score_column"]))) % 100000,
                n_bootstrap=n_bootstrap,
            )
            point = bootstrap["point"]
            ci = bootstrap["ci"]
            evaluated.append(
                {
                    "model_name": model_name,
                    "temperature": temperature,
                    "score_family": family_name,
                    "label_column": spec["label_column"],
                    "score_column": spec["score_column"],
                    "method": spec["method"],
                    "method_group": spec["method_group"],
                    "method_source": spec["method_source"],
                    "inferential_unit": "question_id_cluster",
                    "n_questions_labeled": point["n"],
                    "n_questions_unlabeled_same_slice": unlabeled_count,
                    "positive_rate": point["positive_rate"],
                    "auroc": point["auroc"],
                    "pr_auc": point["pr_auc"],
                    "precision": point["precision"],
                    "recall": point["recall"],
                    "f1": point["f1"],
                    "threshold": point["threshold"],
                    "auroc_ci_low": ci["auroc"]["ci_low"],
                    "auroc_ci_high": ci["auroc"]["ci_high"],
                    "pr_auc_ci_low": ci["pr_auc"]["ci_low"],
                    "pr_auc_ci_high": ci["pr_auc"]["ci_high"],
                    "precision_ci_low": ci["precision"]["ci_low"],
                    "precision_ci_high": ci["precision"]["ci_high"],
                    "recall_ci_low": ci["recall"]["ci_low"],
                    "recall_ci_high": ci["recall"]["ci_high"],
                    "f1_ci_low": ci["f1"]["ci_low"],
                    "f1_ci_high": ci["f1"]["ci_high"],
                    "threshold_ci_low": ci["threshold"]["ci_low"],
                    "threshold_ci_high": ci["threshold"]["ci_high"],
                    "bootstrap_replicates": bootstrap["bootstrap_replicates"],
                    "question_clusters_bootstrapped": bootstrap["cluster_count"],
                }
            )
    return evaluated


def rank_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(str(row["model_name"]), str(row["temperature"]), str(row["score_family"]))].append(dict(row))
    ranked: List[Dict[str, Any]] = []
    for group_key, members in sorted(grouped.items()):
        ordered = sorted(
            members,
            key=lambda item: (
                item.get("auroc") is None,
                -(item.get("auroc") or float("-inf")),
                -(item.get("f1") or float("-inf")),
                str(item.get("method", "")),
            ),
        )
        for index, item in enumerate(ordered, start=1):
            item["rank_within_slice_by_auroc"] = index
            ranked.append(item)
    return ranked


def summarize_best(rows: Sequence[Dict[str, Any]], method_group: str) -> Dict[str, Dict[str, Any]]:
    best: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if row.get("method_group") != method_group:
            continue
        slice_key = f"{row['score_family']}|{row['model_name']}|T={row['temperature']}"
        current = best.get(slice_key)
        if current is None or ((row.get("auroc") or -1.0) > (current.get("auroc") or -1.0)):
            best[slice_key] = row
    return {
        key: {
            "method": value["method"],
            "score_column": value["score_column"],
            "auroc": value["auroc"],
            "auroc_ci_low": value["auroc_ci_low"],
            "auroc_ci_high": value["auroc_ci_high"],
            "f1": value["f1"],
            "f1_ci_low": value["f1_ci_low"],
            "f1_ci_high": value["f1_ci_high"],
        }
        for key, value in sorted(best.items())
    }


def build_comparison_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ranked_rows = rank_rows(rows)
    out: List[Dict[str, Any]] = []
    slices: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in ranked_rows:
        slices[(str(row["model_name"]), str(row["temperature"]), str(row["score_family"]))].append(row)
    for slice_key, members in sorted(slices.items()):
        best_by_group: Dict[str, Dict[str, Any]] = {}
        for row in members:
            group = str(row["method_group"])
            current = best_by_group.get(group)
            if current is None or ((row.get("auroc") or -1.0) > (current.get("auroc") or -1.0)):
                best_by_group[group] = row
        model_name, temperature, score_family = slice_key
        scp_row = best_by_group.get("scp")
        baseline_row = best_by_group.get("single_pass")
        fusion_row = best_by_group.get("fusion")
        slice_record: Dict[str, Any] = {
            "model_name": model_name,
            "temperature": temperature,
            "score_family": score_family,
            "best_scp_method": scp_row.get("method") if scp_row else "",
            "best_scp_auroc": scp_row.get("auroc") if scp_row else None,
            "best_single_pass_method": baseline_row.get("method") if baseline_row else "",
            "best_single_pass_auroc": baseline_row.get("auroc") if baseline_row else None,
            "best_fusion_method": fusion_row.get("method") if fusion_row else "",
            "best_fusion_auroc": fusion_row.get("auroc") if fusion_row else None,
            "scp_minus_single_pass_auroc": safe_round((scp_row.get("auroc") if scp_row else None) - (baseline_row.get("auroc") if baseline_row else None)) if scp_row and baseline_row else None,
            "fusion_minus_single_pass_auroc": safe_round((fusion_row.get("auroc") if fusion_row else None) - (baseline_row.get("auroc") if baseline_row else None)) if fusion_row and baseline_row else None,
            "fusion_minus_scp_auroc": safe_round((fusion_row.get("auroc") if fusion_row else None) - (scp_row.get("auroc") if scp_row else None)) if fusion_row and scp_row else None,
        }
        if scp_row and baseline_row and fusion_row:
            winner = max(
                [scp_row, baseline_row, fusion_row],
                key=lambda item: (item.get("auroc") or -1.0, item.get("f1") or -1.0),
            )
            slice_record["winner_group"] = winner["method_group"]
            slice_record["winner_method"] = winner["method"]
        else:
            slice_record["winner_group"] = ""
            slice_record["winner_method"] = ""
        out.append(slice_record)
    return out


def main() -> int:
    script_path = Path(__file__).resolve()
    out_dir = script_path.parent
    project_root = locate_project_root(script_path)
    exp_dir = project_root / "exp"
    seed = 1234
    n_bootstrap = 1000

    safe_print(f"[info] script_path={script_path}")
    safe_print(f"[info] project_root={project_root}")

    scored_examples_path = locate_required_file(
        [
            out_dir.parent / "rev01_task_02" / "scored_examples.csv",
            exp_dir / "rev01_task_02" / "scored_examples.csv",
        ],
        "scored_examples.csv from the pilot comparison task",
    )
    grouped_eval_reference_path = locate_required_file(
        [
            out_dir.parent / "revrun_20260418_173855_r01_task_01" / "question_grouped_evaluation.csv",
            exp_dir / "revrun_20260418_173855_r01_task_01" / "question_grouped_evaluation.csv",
        ],
        "task_01 grouped evaluation reference",
    )
    raw_generations_path = locate_required_file(
        [
            out_dir.parent / "rev01_task_01" / "real_output_pilot_20260411_171230" / "raw_generations.jsonl",
            exp_dir / "rev01_task_01" / "real_output_pilot_20260411_171230" / "raw_generations.jsonl",
        ],
        "raw_generations.jsonl for the pilot responses",
    )

    scored_rows = read_csv_rows(scored_examples_path)
    if not scored_rows:
        raise RuntimeError(f"No rows found in {scored_examples_path}")
    task01_reference_rows = read_csv_rows(grouped_eval_reference_path)
    if not task01_reference_rows:
        raise RuntimeError(f"No rows found in {grouped_eval_reference_path}")

    schema_columns = list(scored_rows[0].keys())
    score_families = detect_score_columns(schema_columns)
    if not score_families:
        raise RuntimeError("No score families were discovered in scored_examples.csv")
    metric_family_columns = discover_metric_family_columns(schema_columns)
    safe_print(f"[info] loaded_scored_rows={len(scored_rows)}")
    safe_print(f"[info] discovered_score_families={sorted(score_families.keys())}")

    generation_lookup = build_generation_lookup(iter_jsonl(raw_generations_path))
    candidate_model_names = sorted(
        {
            str(row.get("model_name", "")).strip()
            for row in scored_rows
            if str(row.get("model_name", "")).strip()
        }
    )
    augmented_rows, local_lm_info = add_local_lm_scores(scored_rows, generation_lookup, candidate_model_names)

    refreshed_columns = list(augmented_rows[0].keys())
    score_families = detect_score_columns(refreshed_columns)
    baseline_columns = select_baseline_columns(score_families)

    scp_columns_by_family: Dict[str, List[str]] = {}
    for family_name, members in score_families.items():
        current = []
        for method_name, score_column in sorted(members.items()):
            if method_name == "label_column":
                continue
            if method_name.startswith("scp"):
                current.append(score_column)
        scp_columns_by_family[family_name] = current

    fusion_columns: List[str] = []
    fused_rows = [dict(row) for row in augmented_rows]
    for family_name, internals in baseline_columns.items():
        if not internals:
            continue
        scp_columns = scp_columns_by_family.get(family_name, [])
        if not scp_columns:
            continue
        fused_rows, generated = build_fusion_columns(fused_rows, family_name, internals, scp_columns)
        fusion_columns.extend(generated)

    final_columns = list(fused_rows[0].keys())
    score_families = detect_score_columns(final_columns)

    method_specs: List[Dict[str, str]] = []
    baseline_table_rows: List[Dict[str, Any]] = []
    fusion_table_rows: List[Dict[str, Any]] = []

    for family_name, members in score_families.items():
        label_column = members["label_column"]
        for method_name, score_column in sorted(members.items()):
            if method_name == "label_column":
                continue
            if method_name.startswith("scp"):
                method_specs.append(
                    {
                        "family_name": family_name,
                        "label_column": label_column,
                        "score_column": score_column,
                        "method": method_name,
                        "method_group": "scp",
                        "method_source": "existing_artifact",
                    }
                )
            elif score_column in baseline_columns.get(family_name, []):
                source = "local_lm" if "local_" in score_column else "existing_artifact"
                method_specs.append(
                    {
                        "family_name": family_name,
                        "label_column": label_column,
                        "score_column": score_column,
                        "method": method_name,
                        "method_group": "single_pass",
                        "method_source": source,
                    }
                )
                baseline_table_rows.append(
                    {
                        "score_family": family_name,
                        "method": method_name,
                        "score_column": score_column,
                        "method_source": source,
                    }
                )
            elif "fusion_" in method_name:
                method_specs.append(
                    {
                        "family_name": family_name,
                        "label_column": label_column,
                        "score_column": score_column,
                        "method": method_name,
                        "method_group": "fusion",
                        "method_source": "derived_zscore_average",
                    }
                )
                fusion_table_rows.append(
                    {
                        "score_family": family_name,
                        "method": method_name,
                        "score_column": score_column,
                        "method_source": "derived_zscore_average",
                    }
                )

    safe_print(f"[info] evaluating_methods={len(method_specs)}")
    evaluated_rows = evaluate_methods(fused_rows, method_specs, seed=seed, n_bootstrap=n_bootstrap)
    if not evaluated_rows:
        raise RuntimeError("No evaluable methods were produced after schema inspection and scoring")

    ranked_rows = rank_rows(evaluated_rows)
    comparison_rows = build_comparison_rows(evaluated_rows)

    baseline_metrics_rows = [row for row in ranked_rows if row.get("method_group") == "single_pass"]
    fusion_metrics_rows = [row for row in ranked_rows if row.get("method_group") == "fusion"]
    scp_metrics_rows = [row for row in ranked_rows if row.get("method_group") == "scp"]

    baseline_metrics_path = out_dir / "baseline_metrics_table.csv"
    fusion_metrics_path = out_dir / "fusion_metrics_table.csv"
    full_metrics_path = out_dir / "all_method_metrics.csv"
    comparison_path = out_dir / "comparison_ranking.csv"
    results_path = out_dir / "results.json"

    write_csv(baseline_metrics_path, baseline_metrics_rows)
    write_csv(fusion_metrics_path, fusion_metrics_rows)
    write_csv(full_metrics_path, ranked_rows)
    write_csv(comparison_path, comparison_rows)

    results = {
        "status": "ok",
        "script_path": str(script_path),
        "project_root": str(project_root),
        "seed": seed,
        "bootstrap_replicates": n_bootstrap,
        "inputs": {
            "scored_examples_csv": str(scored_examples_path),
            "task01_grouped_reference_csv": str(grouped_eval_reference_path),
            "raw_generations_jsonl": str(raw_generations_path),
        },
        "runtime": inspect_runtime(),
        "schema": {
            "scored_examples_columns": schema_columns,
            "discovered_score_families": score_families,
            "discovered_metric_family_columns": metric_family_columns,
        },
        "local_lm_scoring": local_lm_info,
        "outputs": {
            "baseline_metrics_table": baseline_metrics_path.name,
            "fusion_metrics_table": fusion_metrics_path.name,
            "all_method_metrics": full_metrics_path.name,
            "comparison_ranking": comparison_path.name,
        },
        "counts": {
            "scored_rows": len(scored_rows),
            "task01_reference_rows": len(task01_reference_rows),
            "scp_metric_rows": len(scp_metrics_rows),
            "baseline_metric_rows": len(baseline_metrics_rows),
            "fusion_metric_rows": len(fusion_metrics_rows),
        },
        "best_scp_by_slice_auroc": summarize_best(ranked_rows, "scp"),
        "best_single_pass_by_slice_auroc": summarize_best(ranked_rows, "single_pass"),
        "best_fusion_by_slice_auroc": summarize_best(ranked_rows, "fusion"),
        "slice_level_comparison": comparison_rows,
    }
    write_json(results_path, results)

    safe_print(f"[info] wrote={baseline_metrics_path.name}")
    safe_print(f"[info] wrote={fusion_metrics_path.name}")
    safe_print(f"[info] wrote={full_metrics_path.name}")
    safe_print(f"[info] wrote={comparison_path.name}")
    safe_print(f"[info] wrote={results_path.name}")
    safe_print("[info] completed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        raise