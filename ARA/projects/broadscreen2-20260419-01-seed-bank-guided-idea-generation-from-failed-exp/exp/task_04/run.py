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
import inspect
import importlib
import importlib.metadata as md
import json
import math
import os
import random
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return str(value)
    if isinstance(value, set):
        return sorted(value)
    return str(value)


def write_json_flexible(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True, default=json_default) + "\n", encoding="utf-8")


def discover_prefixed_columns(columns: Sequence[str], prefixes: Sequence[str]) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matches = sorted([col for col in columns if col.startswith(prefix)])
        if matches:
            found[prefix] = matches
    return found


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, default=json_default) + "\n")


def infer_task_paths(task_dir: Path) -> Dict[str, Path]:
    project_root = task_dir.parents[2]
    return {
        "task_dir": task_dir,
        "project_root": project_root,
        "task_01_dir": task_dir.parent / "task_01",
        "task_02_dir": task_dir.parent / "task_02",
        "task_03_dir": task_dir.parent / "task_03",
    }


def summarize_csv_schema(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        row_count = 0
        for _ in reader:
            row_count += 1
    return {
        "path": str(path),
        "rows": row_count,
        "columns": fieldnames,
        "metric_columns": discover_prefixed_columns(
            fieldnames,
            prefixes=("risk_at_cov_", "coverage_", "threshold_", "delta_"),
        ),
    }


def summarize_jsonl_schema(path: Path) -> Dict[str, Any]:
    rows = load_jsonl(path)
    key_set = set()
    for row in rows[:200]:
        if isinstance(row, dict):
            key_set.update(row.keys())
    return {
        "path": str(path),
        "rows": len(rows),
        "keys": sorted(key_set),
        "metric_columns": discover_prefixed_columns(
            sorted(key_set),
            prefixes=("risk_at_cov_", "coverage_", "threshold_", "delta_"),
        ),
    }


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.strip().split())
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, dict):
        parts = []
        for key in sorted(value.keys(), key=str):
            parts.append(f"{key}={normalize_text(value[key])}")
        return ", ".join(parts)
    if isinstance(value, (list, tuple, set)):
        return "; ".join(normalize_text(item) for item in value)
    return str(value)


def parse_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def parse_metadata(value: Any) -> Dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return {}
    return {}


def tokenize_overlap_text(value: str) -> set:
    tokens = []
    current = []
    for char in value.lower():
        if char.isalnum():
            current.append(char)
        else:
            if current:
                tokens.append("".join(current))
                current = []
    if current:
        tokens.append("".join(current))
    return {tok for tok in tokens if len(tok) > 1}


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def build_record_text(record: Dict[str, Any]) -> str:
    metadata = parse_metadata(record.get("metadata") or record.get("metadata_json"))
    parts = [
        f"record_id={normalize_text(record.get('record_id'))}",
        f"dataset={normalize_text(record.get('source_dataset'))}",
        f"domain={normalize_text(record.get('domain'))}",
        f"task_type={normalize_text(record.get('task_type'))}",
        f"entity={normalize_text(record.get('entity_text'))}",
        f"target_name={normalize_text(record.get('target_name'))}",
        f"target_value={normalize_text(record.get('target_value'))}",
        f"threshold_rule={normalize_text(record.get('threshold_rule'))}",
        f"threshold_value={normalize_text(record.get('threshold_value'))}",
        f"failure_mode={normalize_text(record.get('failure_mode') or record.get('failure_mode_hint'))}",
        f"outcome={normalize_text(record.get('outcome') or record.get('outcome_summary'))}",
        f"causal_guess={normalize_text(record.get('causal_guess'))}",
        f"reactivation_conditions={normalize_text(record.get('reactivation_conditions'))}",
        f"metadata={normalize_text(metadata)}",
    ]
    return " ; ".join([part for part in parts if not part.endswith("=")])


def enrich_record(record: Dict[str, Any]) -> Dict[str, Any]:
    enriched = dict(record)
    enriched["metadata"] = parse_metadata(record.get("metadata") or record.get("metadata_json"))
    enriched["target_value_num"] = parse_float(record.get("target_value"))
    enriched["threshold_value_num"] = parse_float(record.get("threshold_value"))
    enriched["text"] = build_record_text(enriched)
    enriched["token_set"] = tokenize_overlap_text(enriched["text"])
    metadata_pairs = set()
    for key, value in sorted(enriched["metadata"].items(), key=lambda item: str(item[0])):
        metadata_pairs.add(f"{str(key).strip().lower()}={normalize_text(value).lower()}")
    enriched["metadata_pair_set"] = metadata_pairs
    return enriched


def load_structured_seed_bank(paths: Dict[str, Path]) -> List[Dict[str, Any]]:
    bank_path = paths["task_02_dir"] / "structured_failure_seed_bank.jsonl"
    rows = load_jsonl(bank_path)
    return [enrich_record(row) for row in rows]


def split_records(records: Sequence[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for record in records:
        split_name = normalize_text(record.get("split")).lower() or "unknown"
        grouped.setdefault(split_name, []).append(record)
    return grouped


def severity_gap(record: Dict[str, Any]) -> Optional[float]:
    target = record.get("target_value_num")
    threshold = record.get("threshold_value_num")
    if target is None or threshold is None:
        return None
    rule = normalize_text(record.get("threshold_rule")).lower()
    if "below" in rule:
        return max(0.0, threshold - target)
    if "above" in rule:
        return max(0.0, target - threshold)
    return abs(target - threshold)


def compute_proxy_utility(query: Dict[str, Any], candidate: Dict[str, Any]) -> Tuple[float, Dict[str, float]]:
    dataset_match = 1.0 if query.get("source_dataset") == candidate.get("source_dataset") else 0.0
    target_match = 1.0 if query.get("target_name") == candidate.get("target_name") else 0.0
    domain_match = 1.0 if query.get("domain") == candidate.get("domain") else 0.0
    task_match = 1.0 if query.get("task_type") == candidate.get("task_type") else 0.0
    failure_match = 1.0 if (query.get("failure_mode") or query.get("failure_mode_hint")) == (candidate.get("failure_mode") or candidate.get("failure_mode_hint")) else 0.0
    lexical_overlap = jaccard(query.get("token_set", set()), candidate.get("token_set", set()))
    metadata_overlap = jaccard(query.get("metadata_pair_set", set()), candidate.get("metadata_pair_set", set()))
    q_gap = severity_gap(query)
    c_gap = severity_gap(candidate)
    gap_similarity = 0.0
    if q_gap is not None and c_gap is not None:
        gap_similarity = 1.0 / (1.0 + abs(q_gap - c_gap))
    components = {
        "dataset_match": dataset_match,
        "target_match": target_match,
        "domain_match": domain_match,
        "task_match": task_match,
        "failure_mode_match": failure_match,
        "lexical_overlap": lexical_overlap,
        "metadata_overlap": metadata_overlap,
        "severity_gap_similarity": gap_similarity,
    }
    score = (
        0.20 * dataset_match
        + 0.12 * target_match
        + 0.12 * domain_match
        + 0.12 * task_match
        + 0.10 * failure_match
        + 0.16 * lexical_overlap
        + 0.10 * metadata_overlap
        + 0.08 * gap_similarity
    )
    return float(max(0.0, min(1.0, score))), components


def rankdata_desc(values: Sequence[float]) -> List[int]:
    order = sorted(range(len(values)), key=lambda idx: (-values[idx], idx))
    ranks = [0] * len(values)
    for rank, idx in enumerate(order, start=1):
        ranks[idx] = rank
    return ranks


def build_tfidf_retriever(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    sklearn_text = importlib.import_module("sklearn.feature_extraction.text")
    TfidfVectorizer = sklearn_text.TfidfVectorizer
    vectorizer = TfidfVectorizer(
        lowercase=True,
        strip_accents="unicode",
        ngram_range=(1, 2),
        min_df=1,
        max_features=50000,
    )
    matrix = vectorizer.fit_transform([record["text"] for record in records])
    return {"vectorizer": vectorizer, "matrix": matrix}


def retrieve_candidates(
    retriever: Dict[str, Any],
    records: Sequence[Dict[str, Any]],
    query_record: Dict[str, Any],
    top_k: int,
) -> List[Tuple[int, float]]:
    query_vec = retriever["vectorizer"].transform([query_record["text"]])
    scores = (retriever["matrix"] @ query_vec.T).toarray().ravel()
    ranked = sorted(range(len(records)), key=lambda idx: (-float(scores[idx]), idx))
    result: List[Tuple[int, float]] = []
    for idx in ranked:
        candidate = records[idx]
        if candidate.get("record_id") == query_record.get("record_id"):
            continue
        result.append((idx, float(scores[idx])))
        if len(result) >= top_k:
            break
    return result


def normalize_labels_per_query(rows: List[Dict[str, Any]]) -> None:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["query_record_id"]), []).append(row)
    for group_rows in grouped.values():
        values = [float(row["proxy_utility_raw"]) for row in group_rows]
        min_v = min(values)
        max_v = max(values)
        denom = max(max_v - min_v, 1e-8)
        for row in group_rows:
            row["labels"] = float((float(row["proxy_utility_raw"]) - min_v) / denom)


def build_examples(
    queries: Sequence[Dict[str, Any]],
    memory_bank: Sequence[Dict[str, Any]],
    retriever: Dict[str, Any],
    top_k: int,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    examples: List[Dict[str, Any]] = []
    ranking_rows: List[Dict[str, Any]] = []
    memory_by_index = list(memory_bank)
    for query in queries:
        retrieved = retrieve_candidates(retriever, memory_by_index, query, top_k=top_k)
        for rank, (candidate_idx, baseline_score) in enumerate(retrieved, start=1):
            candidate = memory_by_index[candidate_idx]
            proxy_score, components = compute_proxy_utility(query, candidate)
            row = {
                "query_record_id": query["record_id"],
                "candidate_record_id": candidate["record_id"],
                "query_text": query["text"],
                "candidate_text": candidate["text"],
                "text": f"Query: {query['text']} [SEP] Candidate: {candidate['text']}",
                "proxy_utility_raw": proxy_score,
                "baseline_score": float(baseline_score),
                "baseline_rank": rank,
                "split": query.get("split"),
                "source_dataset": query.get("source_dataset"),
                "target_name": query.get("target_name"),
                "domain": query.get("domain"),
                "task_type": query.get("task_type"),
                "label_components": components,
            }
            examples.append(row)
            ranking_rows.append(dict(row))
    normalize_labels_per_query(examples)
    normalize_labels_per_query(ranking_rows)
    return examples, ranking_rows


def sample_train_examples(rows: List[Dict[str, Any]], limit: int, seed: int) -> List[Dict[str, Any]]:
    if len(rows) <= limit:
        return rows
    rng = random.Random(seed)
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["query_record_id"]), []).append(row)
    keys = list(grouped.keys())
    rng.shuffle(keys)
    selected: List[Dict[str, Any]] = []
    while keys and len(selected) < limit:
        next_round = []
        for key in keys:
            bucket = grouped[key]
            if bucket:
                selected.append(bucket.pop(0))
            if bucket:
                next_round.append(key)
            if len(selected) >= limit:
                break
        keys = next_round
    return selected


def require_module(name: str):
    return importlib.import_module(name)


def collect_environment() -> Dict[str, Any]:
    env = {
        "python_executable": sys.executable,
        "python_version": sys.version,
        "cwd": str(Path.cwd()),
        "package_versions": {},
        "cuda_available": False,
        "cuda_name": None,
        "import_status": {},
        "signatures": {},
    }
    packages = ["transformers", "datasets", "accelerate", "peft", "torch", "sklearn", "numpy", "pandas"]
    for package in packages:
        try:
            env["package_versions"][package] = md.version(package)
        except Exception:
            env["package_versions"][package] = None
    try:
        torch = require_module("torch")
        env["cuda_available"] = bool(torch.cuda.is_available())
        env["cuda_name"] = torch.cuda.get_device_name(0) if env["cuda_available"] else None
        env["signatures"]["torch.cuda.is_available"] = str(inspect.signature(torch.cuda.is_available))
    except Exception as exc:
        env["import_status"]["torch"] = f"import_failed: {exc}"
    try:
        transformers = require_module("transformers")
        env["signatures"]["transformers.TrainingArguments.__init__"] = str(inspect.signature(transformers.TrainingArguments.__init__))
    except Exception as exc:
        env["import_status"]["transformers"] = f"import_failed: {exc}"
    try:
        peft = require_module("peft")
        env["signatures"]["peft.LoraConfig.__init__"] = str(inspect.signature(peft.LoraConfig.__init__))
    except Exception as exc:
        env["import_status"]["peft"] = f"import_failed: {exc}"
    return env


def choose_checkpoint() -> str:
    env_choice = os.environ.get("SMALL_TRANSFORMER_CHECKPOINT", "").strip()
    if env_choice:
        return env_choice
    return "distilbert-base-uncased"


def pick_lora_targets(model: Any) -> List[str]:
    module_names = {name.split(".")[-1] for name, _ in model.named_modules()}
    candidates = ["q_lin", "k_lin", "v_lin", "out_lin", "query", "key", "value", "dense"]
    selected = [name for name in candidates if name in module_names]
    seen = set()
    ordered = []
    for name in selected:
        if name not in seen:
            ordered.append(name)
            seen.add(name)
    return ordered or ["q_lin", "v_lin"]


def build_training_arguments(transformers_module: Any, output_dir: str, use_fp16: bool, max_steps: int, seed: int) -> Any:
    signature = inspect.signature(transformers_module.TrainingArguments.__init__)
    kwargs: Dict[str, Any] = {
        "output_dir": output_dir,
        "per_device_train_batch_size": 8,
        "per_device_eval_batch_size": 16,
        "gradient_accumulation_steps": 2,
        "learning_rate": 2e-4,
        "weight_decay": 0.01,
        "num_train_epochs": 3.0,
        "max_steps": max_steps,
        "logging_steps": 10,
        "save_steps": max(25, max_steps // 2),
        "eval_steps": max(25, max_steps // 2),
        "save_total_limit": 2,
        "load_best_model_at_end": True,
        "metric_for_best_model": "eval_rmse",
        "greater_is_better": False,
        "remove_unused_columns": False,
        "report_to": "none",
        "seed": seed,
        "fp16": bool(use_fp16),
        "bf16": False,
        "do_train": True,
        "do_eval": True,
    }
    if "eval_strategy" in signature.parameters:
        kwargs["eval_strategy"] = "steps"
    elif "evaluation_strategy" in signature.parameters:
        kwargs["evaluation_strategy"] = "steps"
    if "save_strategy" in signature.parameters:
        kwargs["save_strategy"] = "steps"
    if "logging_strategy" in signature.parameters:
        kwargs["logging_strategy"] = "steps"
    if "dataloader_num_workers" in signature.parameters:
        kwargs["dataloader_num_workers"] = 0
    if "dataloader_pin_memory" in signature.parameters:
        kwargs["dataloader_pin_memory"] = True
    if "warmup_ratio" in signature.parameters:
        kwargs["warmup_ratio"] = 0.1
    if "label_names" in signature.parameters:
        kwargs["label_names"] = ["labels"]
    filtered = {key: value for key, value in kwargs.items() if key in signature.parameters}
    return transformers_module.TrainingArguments(**filtered)


def compute_regression_metrics(eval_pred: Any) -> Dict[str, float]:
    np = require_module("numpy")
    preds = eval_pred.predictions
    labels = eval_pred.label_ids
    preds = np.asarray(preds).reshape(-1)
    labels = np.asarray(labels).reshape(-1)
    mse = float(np.mean((preds - labels) ** 2))
    mae = float(np.mean(np.abs(preds - labels)))
    rmse = float(math.sqrt(mse))
    if len(preds) > 1:
        corr = float(np.corrcoef(preds, labels)[0, 1])
        if not math.isfinite(corr):
            corr = 0.0
    else:
        corr = 0.0
    return {"rmse": rmse, "mae": mae, "pearson": corr}


def dcg_at_k(labels: Sequence[float], scores: Sequence[float], k: int) -> float:
    order = sorted(range(len(scores)), key=lambda idx: (-scores[idx], idx))[:k]
    total = 0.0
    for rank, idx in enumerate(order, start=1):
        gain = float(labels[idx])
        total += (2.0 ** gain - 1.0) / math.log2(rank + 1.0)
    return total


def ndcg_at_k(labels: Sequence[float], scores: Sequence[float], k: int) -> float:
    actual = dcg_at_k(labels, scores, k)
    ideal = dcg_at_k(labels, labels, k)
    if ideal <= 0:
        return 0.0
    return actual / ideal


def average_precision(labels: Sequence[float], scores: Sequence[float]) -> float:
    binary = [1 if label >= 0.6 else 0 for label in labels]
    positives = sum(binary)
    if positives == 0:
        return 0.0
    order = sorted(range(len(scores)), key=lambda idx: (-scores[idx], idx))
    hits = 0
    total = 0.0
    for rank, idx in enumerate(order, start=1):
        if binary[idx]:
            hits += 1
            total += hits / rank
    return total / positives


def reciprocal_rank(labels: Sequence[float], scores: Sequence[float]) -> float:
    binary = [1 if label >= 0.6 else 0 for label in labels]
    order = sorted(range(len(scores)), key=lambda idx: (-scores[idx], idx))
    for rank, idx in enumerate(order, start=1):
        if binary[idx]:
            return 1.0 / rank
    return 0.0


def precision_at_k(labels: Sequence[float], scores: Sequence[float], k: int) -> float:
    binary = [1 if label >= 0.6 else 0 for label in labels]
    order = sorted(range(len(scores)), key=lambda idx: (-scores[idx], idx))[:k]
    if not order:
        return 0.0
    return sum(binary[idx] for idx in order) / len(order)


def evaluate_rankings(rows: List[Dict[str, Any]], score_key: str, ks: Sequence[int]) -> Dict[str, float]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["query_record_id"]), []).append(row)
    metrics: Dict[str, List[float]] = {"map": [], "mrr": []}
    for k in ks:
        metrics[f"ndcg@{k}"] = []
        metrics[f"precision@{k}"] = []
    for group_rows in grouped.values():
        labels = [float(row["labels"]) for row in group_rows]
        scores = [float(row[score_key]) for row in group_rows]
        metrics["map"].append(average_precision(labels, scores))
        metrics["mrr"].append(reciprocal_rank(labels, scores))
        for k in ks:
            metrics[f"ndcg@{k}"].append(ndcg_at_k(labels, scores, k))
            metrics[f"precision@{k}"].append(precision_at_k(labels, scores, k))
    return {key: float(sum(values) / max(len(values), 1)) for key, values in metrics.items()}


def build_ranked_output(rows: List[Dict[str, Any]], score_key: str, split_name: str, top_k: int) -> List[Dict[str, Any]]:
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["query_record_id"]), []).append(row)
    output_rows: List[Dict[str, Any]] = []
    for query_id, group_rows in sorted(grouped.items()):
        ranked = sorted(group_rows, key=lambda item: (-float(item[score_key]), item["candidate_record_id"]))[:top_k]
        output_rows.append(
            {
                "split": split_name,
                "query_record_id": query_id,
                "top_retrieved": [
                    {
                        "candidate_record_id": row["candidate_record_id"],
                        "predicted_score": float(row[score_key]),
                        "proxy_label": float(row["labels"]),
                        "baseline_score": float(row["baseline_score"]),
                        "baseline_rank": int(row["baseline_rank"]),
                        "label_components": row["label_components"],
                    }
                    for row in ranked
                ],
            }
        )
    return output_rows


def create_research_seed_if_needed(
    valid_baseline: Dict[str, float],
    valid_reranked: Dict[str, float],
    output_paths: Dict[str, Path],
) -> Optional[Dict[str, Any]]:
    delta = valid_reranked.get("ndcg@5", 0.0) - valid_baseline.get("ndcg@5", 0.0)
    if delta >= -0.03:
        return None
    seed = {
        "title": "Proxy-utility LoRA reranker underperforms sparse retrieval on validation",
        "summary": "A learned reranker trained on heuristic utility labels reduced validation NDCG@5 relative to the raw TF-IDF retrieval baseline, suggesting the proxy label design may overfit superficial similarity instead of follow-up usefulness.",
        "seed_type": "broken_assumption",
        "trigger": {
            "validation_ndcg_at_5_baseline": valid_baseline.get("ndcg@5"),
            "validation_ndcg_at_5_reranked": valid_reranked.get("ndcg@5"),
            "delta": delta,
        },
        "follow_up_questions": [
            "Do proxy labels based on metadata overlap conflict with what actually improves downstream hypothesis generation quality?",
            "Would pairwise listwise supervision from generation success or citation overlap produce a different ranking signal?",
            "Is the reranker failing only for low-severity failures or for cross-dataset retrievals?",
        ],
        "tags": ["reranking", "proxy-labels", "negative-result", "retrieval"],
        "confidence": 0.67,
        "evidence_paths": [str(output_paths["results_json"]), str(output_paths["valid_rankings"])],
    }
    return seed


def main() -> None:
    start_time = time.time()
    task_dir = Path(__file__).resolve().parent
    paths = infer_task_paths(task_dir)
    output_paths = {
        "results_json": task_dir / "results.json",
        "research_seed_json": task_dir / "research_seed.json",
        "research_seeds_json": task_dir / "research_seeds.json",
        "train_pairs": task_dir / "train_pairs.jsonl",
        "valid_pairs": task_dir / "valid_pairs.jsonl",
        "test_pairs": task_dir / "test_pairs.jsonl",
        "valid_rankings": task_dir / "ranked_retrieval_validation.jsonl",
        "test_rankings": task_dir / "ranked_retrieval_test.jsonl",
        "adapter_dir": task_dir / "lora_adapter",
        "checkpoint_dir": task_dir / "checkpoints",
    }
    seed = 42
    random.seed(seed)

    base_results: Dict[str, Any] = {
        "task": "Train a utility reranker on real records",
        "status": "running",
        "task_dir": str(task_dir),
        "project_root": str(paths["project_root"]),
        "inputs": {},
        "outputs": {},
        "metrics": {},
        "environment": collect_environment(),
        "schemas": {},
        "notes": [],
    }

    try:
        safe_print("Loading real structured failure records...")
        structured_records = load_structured_seed_bank(paths)
        split_map = split_records(structured_records)
        base_results["schemas"]["structured_failure_seed_bank"] = summarize_jsonl_schema(paths["task_02_dir"] / "structured_failure_seed_bank.jsonl")
        for split_name in ("train", "valid", "test"):
            csv_path = paths["task_01_dir"] / "splits" / f"{split_name}.csv"
            if csv_path.exists():
                base_results["schemas"][f"task_01_{split_name}_csv"] = summarize_csv_schema(csv_path)
        base_results["inputs"]["records_by_split"] = {key: len(value) for key, value in split_map.items()}
        if not split_map.get("train") or not split_map.get("valid") or not split_map.get("test"):
            raise RuntimeError(f"Expected non-empty train/valid/test splits, found: {base_results['inputs']['records_by_split']}")

        safe_print("Building self-contained TF-IDF baseline retriever...")
        retriever = build_tfidf_retriever(structured_records)

        safe_print("Generating proxy utility labels from real record fields...")
        train_rows, _ = build_examples(split_map["train"], structured_records, retriever, top_k=20)
        valid_rows, _ = build_examples(split_map["valid"], structured_records, retriever, top_k=20)
        test_rows, _ = build_examples(split_map["test"], structured_records, retriever, top_k=20)
        train_rows = sample_train_examples(train_rows, limit=10000, seed=seed)
        write_jsonl(output_paths["train_pairs"], train_rows)
        write_jsonl(output_paths["valid_pairs"], valid_rows)
        write_jsonl(output_paths["test_pairs"], test_rows)
        base_results["inputs"]["pair_counts"] = {
            "train": len(train_rows),
            "valid": len(valid_rows),
            "test": len(test_rows),
        }

        valid_baseline = evaluate_rankings(valid_rows, "baseline_score", ks=(1, 3, 5, 10))
        test_baseline = evaluate_rankings(test_rows, "baseline_score", ks=(1, 3, 5, 10))
        base_results["metrics"]["baseline_validation"] = valid_baseline
        base_results["metrics"]["baseline_test"] = test_baseline

        required = ["numpy", "datasets", "torch", "transformers", "peft", "accelerate", "sklearn"]
        missing = []
        for package in required:
            try:
                require_module(package)
            except Exception as exc:
                missing.append(f"{package}: {exc}")
        if missing:
            raise RuntimeError("Required ML packages are unavailable in the current python runtime: " + " | ".join(missing))

        np = require_module("numpy")
        torch = require_module("torch")
        datasets_module = require_module("datasets")
        transformers = require_module("transformers")
        peft = require_module("peft")

        base_results["environment"]["cuda_available_runtime_check"] = bool(torch.cuda.is_available())
        base_results["environment"]["cuda_name_runtime_check"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None

        checkpoint_name = choose_checkpoint()
        base_results["inputs"]["checkpoint_name"] = checkpoint_name
        safe_print(f"Loading tokenizer and model from checkpoint: {checkpoint_name}")

        tokenizer = transformers.AutoTokenizer.from_pretrained(checkpoint_name)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token if tokenizer.eos_token is not None else tokenizer.unk_token
        model = transformers.AutoModelForSequenceClassification.from_pretrained(
            checkpoint_name,
            num_labels=1,
            problem_type="regression",
        )
        if getattr(model.config, "pad_token_id", None) is None and getattr(tokenizer, "pad_token_id", None) is not None:
            model.config.pad_token_id = tokenizer.pad_token_id

        lora_targets = pick_lora_targets(model)
        base_results["inputs"]["lora_target_modules"] = lora_targets
        lora_kwargs = {
            "task_type": peft.TaskType.SEQ_CLS,
            "r": 8,
            "lora_alpha": 16,
            "lora_dropout": 0.1,
            "bias": "none",
            "target_modules": lora_targets,
        }
        lora_sig = inspect.signature(peft.LoraConfig.__init__)
        filtered_lora_kwargs = {key: value for key, value in lora_kwargs.items() if key in lora_sig.parameters}
        lora_config = peft.LoraConfig(**filtered_lora_kwargs)
        model = peft.get_peft_model(model, lora_config)
        if hasattr(model, "print_trainable_parameters"):
            model.print_trainable_parameters()

        Dataset = datasets_module.Dataset

        def to_dataset(rows: List[Dict[str, Any]]) -> Any:
            return Dataset.from_list(
                [
                    {
                        "query_record_id": row["query_record_id"],
                        "candidate_record_id": row["candidate_record_id"],
                        "query_text": row["query_text"],
                        "candidate_text": row["candidate_text"],
                        "labels": float(row["labels"]),
                    }
                    for row in rows
                ]
            )

        train_ds = to_dataset(train_rows)
        valid_ds = to_dataset(valid_rows)
        test_ds = to_dataset(test_rows)

        def tokenize_batch(batch: Dict[str, List[Any]]) -> Dict[str, Any]:
            return tokenizer(
                batch["query_text"],
                batch["candidate_text"],
                truncation=True,
                padding="max_length",
                max_length=256,
            )

        train_ds = train_ds.map(tokenize_batch, batched=True, desc="Tokenizing train")
        valid_ds = valid_ds.map(tokenize_batch, batched=True, desc="Tokenizing valid")
        test_ds = test_ds.map(tokenize_batch, batched=True, desc="Tokenizing test")

        max_steps = min(300, max(50, math.ceil(len(train_rows) / 16)))
        use_fp16 = bool(torch.cuda.is_available())
        training_args = build_training_arguments(
            transformers_module=transformers,
            output_dir=str(output_paths["checkpoint_dir"]),
            use_fp16=use_fp16,
            max_steps=max_steps,
            seed=seed,
        )
        base_results["inputs"]["max_steps"] = max_steps
        base_results["inputs"]["fp16"] = use_fp16

        data_collator = transformers.DataCollatorWithPadding(tokenizer=tokenizer, pad_to_multiple_of=8 if use_fp16 else None)
        trainer = transformers.Trainer(
            model=model,
            args=training_args,
            train_dataset=train_ds,
            eval_dataset=valid_ds,
            tokenizer=tokenizer,
            data_collator=data_collator,
            compute_metrics=compute_regression_metrics,
        )

        safe_print("Starting LoRA training...")
        train_result = trainer.train()
        eval_metrics = trainer.evaluate(eval_dataset=valid_ds)
        test_regression_metrics = trainer.evaluate(eval_dataset=test_ds, metric_key_prefix="test")

        output_paths["adapter_dir"].mkdir(parents=True, exist_ok=True)
        model.save_pretrained(str(output_paths["adapter_dir"]))
        tokenizer.save_pretrained(str(output_paths["adapter_dir"]))

        safe_print("Scoring validation and test retrieval lists with the trained reranker...")
        valid_predictions = trainer.predict(valid_ds)
        test_predictions = trainer.predict(test_ds)
        valid_scores = np.asarray(valid_predictions.predictions).reshape(-1).tolist()
        test_scores = np.asarray(test_predictions.predictions).reshape(-1).tolist()

        for row, pred in zip(valid_rows, valid_scores):
            row["predicted_score"] = float(pred)
        for row, pred in zip(test_rows, test_scores):
            row["predicted_score"] = float(pred)

        valid_reranked = evaluate_rankings(valid_rows, "predicted_score", ks=(1, 3, 5, 10))
        test_reranked = evaluate_rankings(test_rows, "predicted_score", ks=(1, 3, 5, 10))
        valid_lift = {key: float(valid_reranked.get(key, 0.0) - valid_baseline.get(key, 0.0)) for key in valid_reranked}
        test_lift = {key: float(test_reranked.get(key, 0.0) - test_baseline.get(key, 0.0)) for key in test_reranked}

        valid_rankings = build_ranked_output(valid_rows, "predicted_score", split_name="valid", top_k=10)
        test_rankings = build_ranked_output(test_rows, "predicted_score", split_name="test", top_k=10)
        write_jsonl(output_paths["valid_rankings"], valid_rankings)
        write_jsonl(output_paths["test_rankings"], test_rankings)

        research_seed = create_research_seed_if_needed(valid_baseline, valid_reranked, output_paths)
        if research_seed is not None:
            write_json(output_paths["research_seed_json"], research_seed)
            base_results["research_seed"] = research_seed

        base_results["outputs"] = {
            "lora_adapter_dir": str(output_paths["adapter_dir"]),
            "validation_rankings": str(output_paths["valid_rankings"]),
            "test_rankings": str(output_paths["test_rankings"]),
            "train_pairs": str(output_paths["train_pairs"]),
            "valid_pairs": str(output_paths["valid_pairs"]),
            "test_pairs": str(output_paths["test_pairs"]),
        }
        base_results["metrics"]["train"] = dict(train_result.metrics)
        base_results["metrics"]["validation_regression"] = dict(eval_metrics)
        base_results["metrics"]["test_regression"] = dict(test_regression_metrics)
        base_results["metrics"]["validation_reranked"] = valid_reranked
        base_results["metrics"]["test_reranked"] = test_reranked
        base_results["metrics"]["validation_lift_over_baseline"] = valid_lift
        base_results["metrics"]["test_lift_over_baseline"] = test_lift
        base_results["status"] = "success"
        base_results["success"] = bool(valid_lift.get("ndcg@5", 0.0) > 0.0)

    except Exception as exc:
        base_results["status"] = "failed"
        base_results["error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        safe_print(f"ERROR: {exc}")
    finally:
        base_results["runtime_seconds"] = round(time.time() - start_time, 3)
        write_json_flexible(output_paths["results_json"], base_results)
        safe_print(f"Wrote results to {output_paths['results_json']}")


if __name__ == "__main__":
    main()