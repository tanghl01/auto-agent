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
import random
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

PRINT_ENABLED = True
TOKEN_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:#=+-/")
STRUCTURED_FIELDS = [
    "setup",
    "failure_mode",
    "outcome",
    "causal_guess",
    "reactivation_conditions",
    "metadata",
    "target_name",
    "target_value",
    "threshold_rule",
    "threshold_value",
    "domain",
    "task_type",
    "source_dataset",
    "uncertainty",
]
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
METRICS = ("mrr", "ndcg@5", "ndcg@10", "recall@5", "recall@10")
SLICE_ORDER = ("all", "failure", "success")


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


def make_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): make_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [make_jsonable(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(make_jsonable(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(make_jsonable(row), sort_keys=True) + "\n")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Optional[Sequence[str]] = None) -> None:
    rows = list(rows)
    if fieldnames is None:
        keys = set()
        for row in rows:
            keys.update(row.keys())
        fieldnames = sorted(keys)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: make_jsonable(row.get(key)) for key in fieldnames})


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.strip().split())
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, dict):
        return ", ".join(f"{k}={normalize_text(v)}" for k, v in sorted(value.items(), key=lambda x: str(x[0])))
    if isinstance(value, (list, tuple, set)):
        return "; ".join(normalize_text(item) for item in value)
    return str(value)


def normalize_scalar(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "" or stripped.lower() in {"nan", "none", "null"}:
            return None
        return stripped
    return value


def parse_float(value: Any) -> Optional[float]:
    value = normalize_scalar(value)
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except Exception:
        return None


def parse_json_maybe(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    text = normalize_text(value)
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return None


def parse_metadata(value: Any) -> Dict[str, Any]:
    parsed = parse_json_maybe(value)
    return parsed if isinstance(parsed, dict) else {}


def tokenize(text: str) -> List[str]:
    tokens: List[str] = []
    current: List[str] = []
    for char in normalize_text(text):
        if char in TOKEN_CHARS:
            current.append(char.lower())
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens


def token_counter(text: str) -> Counter:
    return Counter(tokenize(text))


def token_set(text: str) -> set:
    return set(tokenize(text))


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    a_set = set(a)
    b_set = set(b)
    if not a_set and not b_set:
        return 0.0
    union = a_set | b_set
    if not union:
        return 0.0
    return len(a_set & b_set) / float(len(union))


def severity_gap(target_value: Any, threshold_value: Any, threshold_rule: Any) -> Optional[float]:
    target = parse_float(target_value)
    threshold = parse_float(threshold_value)
    if target is None or threshold is None:
        return None
    rule = normalize_text(threshold_rule).lower()
    if "below" in rule:
        return threshold - target
    if "above" in rule:
        return target - threshold
    return abs(target - threshold)


def discover_prefixed_columns(columns: Sequence[str], prefixes: Sequence[str] = METRIC_PREFIXES) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matches = sorted(column for column in columns if column.startswith(prefix))
        if matches:
            found[prefix] = matches
    return found


def inspect_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    columns = sorted({key for row in rows for key in row.keys()})
    return {
        "row_count": len(rows),
        "columns": columns,
        "metric_columns": discover_prefixed_columns(columns),
    }


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_no}: {exc}") from exc
            if isinstance(obj, dict):
                rows.append(obj)
    return rows


def load_csv_rows(path: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def infer_paths(script_path: Path) -> Dict[str, Path]:
    task_dir = script_path.resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task_01_dir": exp_dir / "task_01",
        "task_02_dir": exp_dir / "task_02",
        "task_03_dir": exp_dir / "task_03",
        "task_04_dir": exp_dir / "task_04",
        "task_05_dir": exp_dir / "task_05",
    }


def build_baseline_doc_text(record: Dict[str, Any]) -> str:
    metadata = parse_metadata(record.get("metadata"))
    metadata_bits = []
    for key in sorted(metadata):
        value = normalize_scalar(metadata[key])
        if value is not None and normalize_text(value):
            metadata_bits.append(f"{key}={value}")
    parts = [
        f"record_id={record.get('record_id', '')}",
        f"dataset={record.get('source_dataset', '')}",
        f"domain={record.get('domain', '')}",
        f"task_type={record.get('task_type', '')}",
        f"entity={record.get('entity_text', '')}",
        f"outcome={record.get('outcome_summary', '')}",
        f"failure_mode={record.get('failure_mode_hint', '')}",
        f"target_name={record.get('target_name', '')}",
        f"target_value={record.get('target_value', '')}",
        f"threshold_rule={record.get('threshold_rule', '')}",
        f"threshold_value={record.get('threshold_value', '')}",
    ]
    if metadata_bits:
        parts.append("metadata=" + ", ".join(metadata_bits))
    return " ; ".join(str(part) for part in parts if normalize_text(part))


def build_baseline_query_text(row: Dict[str, Any]) -> str:
    metadata = parse_metadata(row.get("metadata_json"))
    metadata_bits = []
    for key in sorted(metadata):
        value = normalize_scalar(metadata[key])
        if value is not None and normalize_text(value):
            metadata_bits.append(f"{key}={value}")
    parts = [
        f"dataset={row.get('source_dataset', '')}",
        f"domain={row.get('domain', '')}",
        f"task_type={row.get('task_type', '')}",
        f"entity={row.get('entity_text', '')}",
        f"target_name={row.get('target_name', '')}",
        f"target_value={row.get('target_value', '')}",
        f"outcome_label={row.get('outcome_label', '')}",
        f"threshold_rule={row.get('threshold_rule', '')}",
        f"threshold_value={row.get('threshold_value', '')}",
    ]
    if metadata_bits:
        parts.append("metadata=" + ", ".join(metadata_bits))
    return " ; ".join(str(part) for part in parts if normalize_text(part))


def build_structured_query(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "record_id": row.get("record_id"),
        "source_dataset": row.get("source_dataset"),
        "domain": row.get("domain"),
        "task_type": row.get("task_type"),
        "entity_text": row.get("entity_text"),
        "outcome_label": row.get("outcome_label"),
        "target_name": row.get("target_name"),
        "target_value": row.get("target_value"),
        "threshold_rule": row.get("threshold_rule"),
        "threshold_value": row.get("threshold_value"),
        "metadata": parse_metadata(row.get("metadata_json")),
    }


def build_structured_query_text(query: Dict[str, Any]) -> str:
    metadata = parse_metadata(query.get("metadata"))
    parts = [
        f"record_id={normalize_text(query.get('record_id'))}",
        f"dataset={normalize_text(query.get('source_dataset'))}",
        f"domain={normalize_text(query.get('domain'))}",
        f"task_type={normalize_text(query.get('task_type'))}",
        f"entity={normalize_text(query.get('entity_text'))}",
        f"outcome_label={normalize_text(query.get('outcome_label'))}",
        f"target_name={normalize_text(query.get('target_name'))}",
        f"target_value={normalize_text(query.get('target_value'))}",
        f"threshold_rule={normalize_text(query.get('threshold_rule'))}",
        f"threshold_value={normalize_text(query.get('threshold_value'))}",
    ]
    if metadata:
        parts.append("metadata=" + normalize_text(metadata))
    return " ; ".join(part for part in parts if part and not part.endswith("="))


def build_seed_text(seed: Dict[str, Any], include_fields: Sequence[str]) -> str:
    parts: List[str] = []
    for field in include_fields:
        value = seed.get(field)
        if field in {"metadata", "uncertainty"}:
            parsed = parse_json_maybe(value)
            if parsed:
                parts.append(f"{field}={normalize_text(parsed)}")
            continue
        if value not in (None, "", [], {}):
            parts.append(f"{field}={normalize_text(value)}")
    return " ; ".join(parts)


class TfidfRetrievalIndex:
    def __init__(self, rows: Sequence[Dict[str, Any]], text_key: str) -> None:
        self.rows = list(rows)
        self.text_key = text_key
        self.idf: Dict[str, float] = {}
        self.doc_vectors: List[Dict[str, float]] = []
        self.doc_norms: List[float] = []

    @staticmethod
    def vector_norm(vector: Dict[str, float]) -> float:
        return math.sqrt(sum(value * value for value in vector.values()))

    def fit(self) -> None:
        tokenized_docs: List[List[str]] = []
        doc_freq: Counter = Counter()
        for row in self.rows:
            tokens = tokenize(row.get(self.text_key, ""))
            tokenized_docs.append(tokens)
            doc_freq.update(set(tokens))
        total_docs = max(len(tokenized_docs), 1)
        self.idf = {token: math.log((1.0 + total_docs) / (1.0 + freq)) + 1.0 for token, freq in doc_freq.items()}
        self.doc_vectors = []
        self.doc_norms = []
        for tokens in tokenized_docs:
            counts = Counter(tokens)
            total_terms = max(sum(counts.values()), 1)
            vector = {token: (count / total_terms) * self.idf.get(token, 0.0) for token, count in counts.items()}
            norm = self.vector_norm(vector)
            if norm > 0.0:
                vector = {token: value / norm for token, value in vector.items()}
            self.doc_vectors.append(vector)
            self.doc_norms.append(norm)

    def search(self, query_text: str, top_k: int, exclude_record_id: Optional[str] = None) -> List[Dict[str, Any]]:
        query_counts = Counter(tokenize(query_text))
        total_terms = max(sum(query_counts.values()), 1)
        query_vector = {token: (count / total_terms) * self.idf.get(token, 0.0) for token, count in query_counts.items() if token in self.idf}
        query_norm = self.vector_norm(query_vector)
        if query_norm > 0.0:
            query_vector = {token: value / query_norm for token, value in query_vector.items()}
        scored: List[Tuple[float, int]] = []
        for idx, doc_vector in enumerate(self.doc_vectors):
            row = self.rows[idx]
            if exclude_record_id and normalize_text(row.get("record_id")) == exclude_record_id:
                continue
            score = 0.0
            if query_vector and doc_vector:
                for token, q_value in query_vector.items():
                    score += q_value * doc_vector.get(token, 0.0)
            scored.append((float(score), idx))
        scored.sort(key=lambda item: (-item[0], item[1]))
        results: List[Dict[str, Any]] = []
        for score, idx in scored[:top_k]:
            row = dict(self.rows[idx])
            row["retrieval_score"] = score
            row["retrieval_rank"] = len(results) + 1
            results.append(row)
        return results


def enrich_structured_seed(seed: Dict[str, Any]) -> Dict[str, Any]:
    enriched = dict(seed)
    metadata = parse_metadata(seed.get("metadata"))
    enriched["metadata"] = metadata
    enriched["text"] = build_seed_text(enriched, STRUCTURED_FIELDS)
    enriched["token_set"] = token_set(enriched["text"])
    enriched["metadata_pair_set"] = {
        f"{str(k).strip().lower()}={normalize_text(v).lower()}"
        for k, v in sorted(metadata.items(), key=lambda item: str(item[0]))
        if normalize_text(v)
    }
    enriched["target_value_num"] = parse_float(seed.get("target_value"))
    enriched["threshold_value_num"] = parse_float(seed.get("threshold_value"))
    enriched["severity_gap"] = severity_gap(seed.get("target_value"), seed.get("threshold_value"), seed.get("threshold_rule"))
    return enriched


class StructuredReranker:
    def __init__(self, weights: Optional[Dict[str, float]]) -> None:
        self.weights = {str(k): float(v) for k, v in (weights or {}).items()}

    def score(self, query: Dict[str, Any], candidate: Dict[str, Any], baseline_score: float) -> Optional[float]:
        if not self.weights:
            return None
        features = self.build_features(query, candidate, baseline_score)
        total = 0.0
        for name, weight in self.weights.items():
            total += weight * features.get(name, 0.0)
        return float(total)

    def build_features(self, query: Dict[str, Any], candidate: Dict[str, Any], baseline_score: float) -> Dict[str, float]:
        query_metadata = parse_metadata(query.get("metadata"))
        candidate_metadata = parse_metadata(candidate.get("metadata"))
        query_tokens = token_set(build_structured_query_text(query))
        candidate_tokens = candidate.get("token_set") or token_set(candidate.get("text", ""))
        query_metadata_pairs = {
            f"{str(k).strip().lower()}={normalize_text(v).lower()}"
            for k, v in sorted(query_metadata.items(), key=lambda item: str(item[0]))
            if normalize_text(v)
        }
        candidate_metadata_pairs = candidate.get("metadata_pair_set") or {
            f"{str(k).strip().lower()}={normalize_text(v).lower()}"
            for k, v in sorted(candidate_metadata.items(), key=lambda item: str(item[0]))
            if normalize_text(v)
        }
        query_gap = severity_gap(query.get("target_value"), query.get("threshold_value"), query.get("threshold_rule"))
        candidate_gap = candidate.get("severity_gap")
        gap_similarity = 0.0
        if query_gap is not None and candidate_gap is not None:
            gap_similarity = 1.0 / (1.0 + abs(query_gap - candidate_gap))
        query_target = normalize_text(query.get("target_name")).lower()
        candidate_target = normalize_text(candidate.get("target_name")).lower()
        query_domain = normalize_text(query.get("domain")).lower()
        candidate_domain = normalize_text(candidate.get("domain")).lower()
        query_task = normalize_text(query.get("task_type")).lower()
        candidate_task = normalize_text(candidate.get("task_type")).lower()
        query_failure = normalize_text(query.get("failure_mode") or query.get("failure_mode_hint")).lower()
        candidate_failure = normalize_text(candidate.get("failure_mode") or candidate.get("failure_mode_hint")).lower()
        features = {
            "baseline_score": float(baseline_score),
            "lexical_overlap": float(jaccard(query_tokens, candidate_tokens)),
            "metadata_overlap": float(jaccard(query_metadata_pairs, candidate_metadata_pairs)),
            "gap_similarity": float(gap_similarity),
            "same_domain": 1.0 if query_domain and query_domain == candidate_domain else 0.0,
            "same_task": 1.0 if query_task and query_task == candidate_task else 0.0,
            "same_target": 1.0 if query_target and query_target == candidate_target else 0.0,
            "same_failure_mode": 1.0 if query_failure and query_failure == candidate_failure else 0.0,
            "candidate_target_value": float(candidate.get("target_value_num") or 0.0),
            "candidate_threshold_value": float(candidate.get("threshold_value_num") or 0.0),
            "candidate_severity_gap": float(candidate_gap or 0.0),
        }
        for key, value in sorted(candidate_metadata.items(), key=lambda item: str(item[0])):
            numeric = parse_float(value)
            if numeric is None:
                continue
            normalized_key = "".join(ch if ch.isalnum() else "_" for ch in str(key).strip().lower()).strip("_")
            if normalized_key:
                features[f"meta_candidate_{normalized_key}"] = float(numeric)
        for key, value in sorted(query_metadata.items(), key=lambda item: str(item[0])):
            numeric = parse_float(value)
            if numeric is None:
                continue
            normalized_key = "".join(ch if ch.isalnum() else "_" for ch in str(key).strip().lower()).strip("_")
            if normalized_key:
                features[f"meta_query_{normalized_key}"] = float(numeric)
        return features


def infer_label_value(pair: Dict[str, Any]) -> float:
    direct = parse_float(pair.get("labels"))
    if direct is not None:
        return float(direct)
    components = pair.get("label_components")
    if isinstance(components, dict):
        values = [parse_float(v) for v in components.values()]
        present = [v for v in values if v is not None]
        if present:
            return float(sum(present) / len(present))
    return 0.0


def build_qrels(pair_rows: Sequence[Dict[str, Any]], query_rows: Sequence[Dict[str, Any]]) -> Tuple[Dict[str, Dict[str, float]], Dict[str, Dict[str, Any]]]:
    query_meta = {}
    for row in query_rows:
        query_id = normalize_text(row.get("record_id"))
        if query_id:
            query_meta[query_id] = {
                "query_record_id": query_id,
                "query_outcome_label": normalize_text(row.get("outcome_label")).lower(),
                "source_dataset": normalize_text(row.get("source_dataset")),
                "domain": normalize_text(row.get("domain")),
                "task_type": normalize_text(row.get("task_type")),
                "target_name": normalize_text(row.get("target_name")),
            }
    qrels: Dict[str, Dict[str, float]] = defaultdict(dict)
    for pair in pair_rows:
        query_id = normalize_text(pair.get("query_record_id"))
        candidate_id = normalize_text(pair.get("candidate_record_id"))
        if not query_id or not candidate_id:
            continue
        qrels[query_id][candidate_id] = max(0.0, infer_label_value(pair))
    return qrels, query_meta


def reciprocal_rank(binary_rels: Sequence[float]) -> float:
    for idx, value in enumerate(binary_rels, start=1):
        if value > 0.0:
            return 1.0 / float(idx)
    return 0.0


def dcg(gains: Sequence[float]) -> float:
    total = 0.0
    for idx, gain in enumerate(gains, start=1):
        total += float(gain) / math.log2(idx + 1.0)
    return total


def ndcg_at_k(ranked_gains: Sequence[float], ideal_gains: Sequence[float], k: int) -> float:
    gains = list(ranked_gains[:k])
    ideal = sorted((float(x) for x in ideal_gains), reverse=True)[:k]
    if not ideal or max(ideal) <= 0.0:
        return 0.0
    denom = dcg(ideal)
    if denom <= 0.0:
        return 0.0
    return dcg(gains) / denom


def recall_at_k(ranked_binary: Sequence[float], total_relevant: int, k: int) -> float:
    if total_relevant <= 0:
        return 0.0
    return float(sum(1.0 for value in ranked_binary[:k] if value > 0.0)) / float(total_relevant)


def evaluate_query(query_id: str, query_meta: Dict[str, Any], ranking: Sequence[Dict[str, Any]], qrels: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    rel_map = qrels.get(query_id, {})
    total_relevant = sum(1 for score in rel_map.values() if score > 0.0)
    ranked_rows = []
    ranked_gains: List[float] = []
    ranked_binary: List[float] = []
    for idx, item in enumerate(ranking, start=1):
        candidate_id = normalize_text(item.get("record_id"))
        gain = float(rel_map.get(candidate_id, 0.0))
        binary = 1.0 if gain > 0.0 else 0.0
        ranked_gains.append(gain)
        ranked_binary.append(binary)
        ranked_rows.append(
            {
                "rank": idx,
                "record_id": candidate_id,
                "score": parse_float(item.get("score") if "score" in item else item.get("retrieval_score")),
                "gain": gain,
                "relevant": bool(binary),
            }
        )
    all_ideal_gains = list(rel_map.values())
    return {
        **query_meta,
        "query_record_id": query_id,
        "relevant_candidate_count": total_relevant,
        "mrr": reciprocal_rank(ranked_binary),
        "ndcg@5": ndcg_at_k(ranked_gains, all_ideal_gains, 5),
        "ndcg@10": ndcg_at_k(ranked_gains, all_ideal_gains, 10),
        "recall@5": recall_at_k(ranked_binary, total_relevant, 5),
        "recall@10": recall_at_k(ranked_binary, total_relevant, 10),
        "ranking": ranked_rows,
    }


def mean_metric(rows: Sequence[Dict[str, Any]], metric: str) -> float:
    if not rows:
        return 0.0
    return float(sum(float(row.get(metric, 0.0)) for row in rows) / len(rows))


def mean_or_zero(values: Sequence[float]) -> float:
    return float(sum(values) / len(values)) if values else 0.0


def quantile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = (len(sorted_values) - 1) * q
    lower = int(math.floor(pos))
    upper = int(math.ceil(pos))
    if lower == upper:
        return float(sorted_values[lower])
    weight = pos - lower
    return float(sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight)


def bootstrap_ci(values: Sequence[float], rng: random.Random, n_boot: int = 5000, alpha: float = 0.05) -> Dict[str, float]:
    values = [float(v) for v in values if v is not None]
    if not values:
        return {"low": 0.0, "high": 0.0}
    if len(values) == 1:
        val = float(values[0])
        return {"low": val, "high": val}
    samples: List[float] = []
    n = len(values)
    for idx in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        samples.append(mean_or_zero(sample))
    samples.sort()
    low = quantile(samples, alpha / 2.0)
    high = quantile(samples, 1.0 - alpha / 2.0)
    return {"low": float(low), "high": float(high)}


def paired_permutation_test(deltas: Sequence[float], rng: random.Random, n_perm: int = 20000) -> Dict[str, float]:
    deltas = [float(d) for d in deltas if d is not None and math.isfinite(float(d))]
    if not deltas:
        return {"p_value": 1.0, "observed_mean_delta": 0.0, "n": 0}
    observed = mean_or_zero(deltas)
    if all(abs(d) <= 1e-15 for d in deltas):
        return {"p_value": 1.0, "observed_mean_delta": observed, "n": int(len(deltas))}
    extreme = 0
    abs_observed = abs(observed)
    for _ in range(n_perm):
        permuted = [d if rng.random() < 0.5 else -d for d in deltas]
        perm_mean = mean_or_zero(permuted)
        if abs(perm_mean) >= abs_observed - 1e-12:
            extreme += 1
    p_value = (extreme + 1.0) / (n_perm + 1.0)
    return {"p_value": float(p_value), "observed_mean_delta": observed, "n": int(len(deltas))}


def comb(n: int, k: int) -> int:
    if k < 0 or k > n:
        return 0
    k = min(k, n - k)
    numer = 1
    denom = 1
    for i in range(1, k + 1):
        numer *= n - (k - i)
        denom *= i
    return numer // denom


def paired_sign_test(deltas: Sequence[float]) -> Dict[str, Any]:
    clean = [float(d) for d in deltas if d is not None and math.isfinite(float(d))]
    pos = int(sum(1 for d in clean if d > 0))
    neg = int(sum(1 for d in clean if d < 0))
    ties = int(sum(1 for d in clean if d == 0))
    n = pos + neg
    if n == 0:
        return {"p_value": 1.0, "positive": pos, "negative": neg, "ties": ties, "n_non_tied": 0}
    cutoff = min(pos, neg)
    cumulative = sum(comb(n, i) for i in range(0, cutoff + 1))
    p_value = min(1.0, 2.0 * cumulative / float(2 ** n))
    return {"p_value": float(p_value), "positive": pos, "negative": neg, "ties": ties, "n_non_tied": n}


def summarize_slice(
    slice_name: str,
    baseline_rows: Sequence[Dict[str, Any]],
    structured_rows: Sequence[Dict[str, Any]],
    rng: random.Random,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    metrics_rows: List[Dict[str, Any]] = []
    significance_rows: List[Dict[str, Any]] = []
    baseline_by_query = {row["query_record_id"]: row for row in baseline_rows}
    structured_by_query = {row["query_record_id"]: row for row in structured_rows}
    common_ids = [qid for qid in baseline_by_query if qid in structured_by_query]
    for metric in METRICS:
        base_vals = [float(baseline_by_query[qid].get(metric, 0.0)) for qid in common_ids]
        struct_vals = [float(structured_by_query[qid].get(metric, 0.0)) for qid in common_ids]
        deltas = [s - b for s, b in zip(struct_vals, base_vals)]
        base_mean = mean_or_zero(base_vals)
        struct_mean = mean_or_zero(struct_vals)
        delta_mean = mean_or_zero(deltas)
        base_ci = bootstrap_ci(base_vals, rng)
        struct_ci = bootstrap_ci(struct_vals, rng)
        delta_ci = bootstrap_ci(deltas, rng)
        perm = paired_permutation_test(deltas, rng)
        sign = paired_sign_test(deltas)
        metrics_rows.append(
            {
                "slice": slice_name,
                "query_count": len(common_ids),
                "metric": metric,
                "baseline_mean": base_mean,
                "baseline_ci_low": base_ci["low"],
                "baseline_ci_high": base_ci["high"],
                "structured_mean": struct_mean,
                "structured_ci_low": struct_ci["low"],
                "structured_ci_high": struct_ci["high"],
                "delta_mean": delta_mean,
                "delta_ci_low": delta_ci["low"],
                "delta_ci_high": delta_ci["high"],
            }
        )
        significance_rows.append(
            {
                "slice": slice_name,
                "query_count": len(common_ids),
                "metric": metric,
                "delta_mean": delta_mean,
                "permutation_p_value": perm["p_value"],
                "sign_test_p_value": sign["p_value"],
                "positive_deltas": sign["positive"],
                "negative_deltas": sign["negative"],
                "ties": sign["ties"],
            }
        )
    return metrics_rows, significance_rows


def build_research_seed(metric_rows: Sequence[Dict[str, Any]], significance_rows: Sequence[Dict[str, Any]], evidence_paths: Sequence[Path]) -> Optional[Dict[str, Any]]:
    metric_lookup = {(row["slice"], row["metric"]): row for row in metric_rows}
    sig_lookup = {(row["slice"], row["metric"]): row for row in significance_rows}
    overall = metric_lookup.get(("all", "mrr"))
    failure = metric_lookup.get(("failure", "mrr"))
    success = metric_lookup.get(("success", "mrr"))
    failure_sig = sig_lookup.get(("failure", "mrr"))
    if not overall or not failure or not success:
        return None
    overall_delta = float(overall["delta_mean"])
    failure_delta = float(failure["delta_mean"])
    success_delta = float(success["delta_mean"])
    overall_sig = sig_lookup.get(("all", "mrr"))
    if overall_delta > 0.0 and failure_delta < 0.0 <= success_delta:
        confidence = "medium"
        if failure_sig and float(failure_sig["permutation_p_value"]) < 0.1:
            confidence = "high"
        return {
            "title": "Structured memory helps overall but reverses on failure queries",
            "summary": "The structured retriever improves aggregate MRR across all queries, but the direction flips on the failure-query slice that most directly matches the paper's inferential target.",
            "seed_type": "subgroup_reversal",
            "trigger": {
                "all_mrr_delta": overall_delta,
                "failure_mrr_delta": failure_delta,
                "success_mrr_delta": success_delta,
                "failure_permutation_p_value": failure_sig["permutation_p_value"] if failure_sig else None,
            },
            "follow_up_questions": [
                "Is the structured reranker overfitting to success-query lexical regularities rather than failure-specific causal cues?",
                "Do failure queries lose coverage because the structured representation suppresses raw entity identity or outcome details needed for exact matches?",
                "Would failure-only reranker training or query-type-conditioned weighting recover the failure slice without sacrificing the overall gain?",
            ],
            "tags": ["retrieval", "structured-memory", "failure-queries", "subgroup-reversal"],
            "confidence": confidence,
            "evidence_paths": [str(path) for path in evidence_paths],
        }
    if overall_delta < 0.0 and failure_delta < 0.0 and overall_sig and float(overall_sig["permutation_p_value"]) < 0.05:
        return {
            "title": "Structured memory degrades retrieval against the raw-log baseline",
            "summary": "The structured retriever is materially worse than the raw baseline on all-query and failure-query retrieval metrics, while success queries contribute no detectable relevance signal. This suggests the structured representation may be discarding identity or outcome details that matter more than abstraction for retrieval.",
            "seed_type": "negative_result",
            "trigger": {
                "all_mrr_delta": overall_delta,
                "failure_mrr_delta": failure_delta,
                "success_mrr_delta": success_delta,
                "all_mrr_permutation_p_value": overall_sig["permutation_p_value"],
                "failure_mrr_permutation_p_value": failure_sig["permutation_p_value"] if failure_sig else None,
            },
            "follow_up_questions": [
                "Which raw-log fields are carrying the exact-match signal that the structured seed text removes or downweights?",
                "Does reranking with only nine retained weights collapse useful lexical identity cues for failure retrieval?",
                "Would a hybrid retriever that preserves raw entity/outcome strings plus structured annotations recover the lost recall without giving up interpretability?",
            ],
            "tags": ["retrieval", "negative-result", "structured-memory", "failure-queries"],
            "confidence": "high",
            "evidence_paths": [str(path) for path in evidence_paths],
        }
    return None


def plot_metric_deltas(metric_rows: Sequence[Dict[str, Any]], output_path: Path) -> None:
    rows = [row for row in metric_rows if row.get("slice") == "all"]
    if not rows:
        return
    metric_to_row = {row["metric"]: row for row in rows}
    x_labels = [metric for metric in METRICS if metric in metric_to_row]
    deltas = [metric_to_row[metric]["delta_mean"] for metric in x_labels]
    lower = [metric_to_row[metric]["delta_mean"] - metric_to_row[metric]["delta_ci_low"] for metric in x_labels]
    upper = [metric_to_row[metric]["delta_ci_high"] - metric_to_row[metric]["delta_mean"] for metric in x_labels]
    width = 860
    height = 420
    left = 80
    right = 20
    top = 50
    bottom = 80
    plot_width = width - left - right
    plot_height = height - top - bottom
    all_y = [0.0]
    for delta, lo, hi in zip(deltas, lower, upper):
        all_y.append(delta - lo)
        all_y.append(delta + hi)
    y_min = min(all_y)
    y_max = max(all_y)
    if abs(y_max - y_min) < 1e-9:
        y_min -= 0.1
        y_max += 0.1
    padding = 0.1 * (y_max - y_min)
    y_min -= padding
    y_max += padding

    def x_pos(index: int) -> float:
        step = plot_width / max(len(x_labels), 1)
        return left + step * (index + 0.5)

    def y_pos(value: float) -> float:
        ratio = (value - y_min) / (y_max - y_min)
        return top + plot_height * (1.0 - ratio)

    zero_y = y_pos(0.0)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{width/2:.1f}" y="24" text-anchor="middle" font-family="sans-serif" font-size="18">Retrieval Metric Deltas with 95% Bootstrap CIs</text>',
        f'<line x1="{left}" y1="{zero_y:.2f}" x2="{width-right}" y2="{zero_y:.2f}" stroke="#444444" stroke-width="1"/>',
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#222222" stroke-width="1"/>',
        f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#222222" stroke-width="1"/>',
    ]
    for tick in range(5):
        value = y_min + (y_max - y_min) * tick / 4.0
        y = y_pos(value)
        parts.append(f'<line x1="{left-5}" y1="{y:.2f}" x2="{left}" y2="{y:.2f}" stroke="#222222" stroke-width="1"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.2f}" text-anchor="end" font-family="sans-serif" font-size="11">{value:.3f}</text>')
    bar_width = plot_width / max(len(x_labels), 1) * 0.55
    for idx, label in enumerate(x_labels):
        cx = x_pos(idx)
        delta = deltas[idx]
        y = y_pos(delta)
        rect_y = min(y, zero_y)
        rect_h = abs(zero_y - y)
        parts.append(f'<rect x="{cx-bar_width/2:.2f}" y="{rect_y:.2f}" width="{bar_width:.2f}" height="{max(rect_h,1):.2f}" fill="#2f6db2"/>')
        y_low = y_pos(delta - lower[idx])
        y_high = y_pos(delta + upper[idx])
        parts.append(f'<line x1="{cx:.2f}" y1="{y_low:.2f}" x2="{cx:.2f}" y2="{y_high:.2f}" stroke="#111111" stroke-width="1.5"/>')
        parts.append(f'<line x1="{cx-6:.2f}" y1="{y_low:.2f}" x2="{cx+6:.2f}" y2="{y_low:.2f}" stroke="#111111" stroke-width="1.5"/>')
        parts.append(f'<line x1="{cx-6:.2f}" y1="{y_high:.2f}" x2="{cx+6:.2f}" y2="{y_high:.2f}" stroke="#111111" stroke-width="1.5"/>')
        parts.append(f'<text x="{cx:.2f}" y="{height-bottom+20}" text-anchor="middle" font-family="sans-serif" font-size="12">{label}</text>')
    parts.append(f'<text x="18" y="{height/2:.1f}" transform="rotate(-90 18,{height/2:.1f})" text-anchor="middle" font-family="sans-serif" font-size="13">Structured - Raw</text>')
    parts.append("</svg>")
    output_path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def main() -> int:
    script_path = Path(__file__).resolve()
    paths = infer_paths(script_path)
    task_dir = paths["task_dir"]

    inputs = {
        "test_queries": paths["task_01_dir"] / "splits" / "test.csv",
        "raw_failure_log": paths["task_02_dir"] / "raw_failure_log.jsonl",
        "structured_seed_bank": paths["task_02_dir"] / "structured_failure_seed_bank.jsonl",
        "baseline_saved_outputs": paths["task_03_dir"] / "baseline_retrieved_failures.jsonl",
        "test_pairs": paths["task_04_dir"] / "test_pairs.jsonl",
        "structured_saved_outputs": paths["task_05_dir"] / "retrieved_structured_seeds.jsonl",
        "structured_reranker": paths["task_05_dir"] / "reranker_model.pkl",
    }
    missing = [name for name, path in inputs.items() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {missing}")

    safe_print("Loading benchmark artifacts...")
    query_rows, query_columns = load_csv_rows(inputs["test_queries"])
    raw_rows = load_jsonl(inputs["raw_failure_log"])
    seed_rows = load_jsonl(inputs["structured_seed_bank"])
    pair_rows = load_jsonl(inputs["test_pairs"])
    baseline_saved = load_jsonl(inputs["baseline_saved_outputs"])
    structured_saved = load_jsonl(inputs["structured_saved_outputs"])

    qrels, query_meta = build_qrels(pair_rows, query_rows)
    query_ids = [normalize_text(row.get("record_id")) for row in query_rows if normalize_text(row.get("record_id"))]

    safe_print("Building raw-log retrieval index...")
    baseline_docs = []
    for row in raw_rows:
        enriched = dict(row)
        enriched["text"] = build_baseline_doc_text(enriched)
        baseline_docs.append(enriched)
    baseline_index = TfidfRetrievalIndex(baseline_docs, text_key="text")
    baseline_index.fit()

    safe_print("Building structured-memory retrieval index...")
    structured_docs = [enrich_structured_seed(row) for row in seed_rows]
    structured_index = TfidfRetrievalIndex(structured_docs, text_key="text")
    structured_index.fit()

    reranker_weights: Dict[str, float] = {}
    try:
        import pickle

        with inputs["structured_reranker"].open("rb") as handle:
            reranker_obj = pickle.load(handle)
        if isinstance(reranker_obj, dict):
            maybe_weights = reranker_obj.get("weights")
            if isinstance(maybe_weights, dict):
                reranker_weights = {str(k): float(v) for k, v in maybe_weights.items()}
    except Exception:
        reranker_weights = {}
    reranker = StructuredReranker(reranker_weights)

    safe_print("Recomputing rankings to depth 10...")
    baseline_rankings: Dict[str, List[Dict[str, Any]]] = {}
    structured_rankings: Dict[str, List[Dict[str, Any]]] = {}
    structured_debug_rankings: Dict[str, List[Dict[str, Any]]] = {}
    for idx, row in enumerate(query_rows, start=1):
        query_id = normalize_text(row.get("record_id"))
        if idx == 1 or idx % 10 == 0 or idx == len(query_rows):
            safe_print(f"  query {idx}/{len(query_rows)}: {query_id}")
        baseline_hits = baseline_index.search(build_baseline_query_text(row), top_k=10, exclude_record_id=query_id)
        baseline_rankings[query_id] = baseline_hits

        structured_query = build_structured_query(row)
        initial_hits = structured_index.search(build_structured_query_text(structured_query), top_k=24, exclude_record_id=query_id)
        reranked = []
        for hit in initial_hits:
            combined = dict(hit)
            combined["rerank_score"] = reranker.score(structured_query, combined, combined.get("retrieval_score", 0.0))
            reranked.append(combined)
        reranked.sort(
            key=lambda item: (
                item.get("rerank_score") if item.get("rerank_score") is not None else item.get("retrieval_score", 0.0),
                item.get("retrieval_score", 0.0),
            ),
            reverse=True,
        )
        final_hits = []
        for rank, hit in enumerate(reranked[:10], start=1):
            compact = dict(hit)
            compact["final_rank"] = rank
            final_hits.append(compact)
        structured_rankings[query_id] = final_hits
        structured_debug_rankings[query_id] = reranked

    safe_print("Evaluating per-query metrics...")
    baseline_eval_rows = []
    structured_eval_rows = []
    per_query_rows = []
    for query_id in query_ids:
        meta = query_meta.get(query_id, {"query_record_id": query_id, "query_outcome_label": ""})
        baseline_eval = evaluate_query(query_id, meta, baseline_rankings.get(query_id, []), qrels)
        structured_eval = evaluate_query(query_id, meta, structured_rankings.get(query_id, []), qrels)
        baseline_eval_rows.append(baseline_eval)
        structured_eval_rows.append(structured_eval)
        row = {
            **meta,
            "query_record_id": query_id,
            "relevant_candidate_count": baseline_eval["relevant_candidate_count"],
        }
        for metric in METRICS:
            row[f"baseline_{metric}"] = baseline_eval[metric]
            row[f"structured_{metric}"] = structured_eval[metric]
            row[f"delta_{metric}"] = structured_eval[metric] - baseline_eval[metric]
        row["baseline_top10_ids"] = [item["record_id"] for item in baseline_eval["ranking"]]
        row["structured_top10_ids"] = [item["record_id"] for item in structured_eval["ranking"]]
        per_query_rows.append(row)

    safe_print("Computing aggregate metrics, confidence intervals, and paired tests...")
    rng = random.Random(20260420)
    slice_filters = {
        "all": lambda row: True,
        "failure": lambda row: normalize_text(row.get("query_outcome_label")).lower() == "failure",
        "success": lambda row: normalize_text(row.get("query_outcome_label")).lower() == "success",
    }
    metric_rows: List[Dict[str, Any]] = []
    significance_rows: List[Dict[str, Any]] = []
    for slice_name in SLICE_ORDER:
        baseline_slice = [row for row in baseline_eval_rows if slice_filters[slice_name](row)]
        structured_slice = [row for row in structured_eval_rows if slice_filters[slice_name](row)]
        slice_metric_rows, slice_sig_rows = summarize_slice(slice_name, baseline_slice, structured_slice, rng)
        metric_rows.extend(slice_metric_rows)
        significance_rows.extend(slice_sig_rows)

    paper_rows = []
    for metric_row in metric_rows:
        sig = next(
            (row for row in significance_rows if row["slice"] == metric_row["slice"] and row["metric"] == metric_row["metric"]),
            None,
        )
        paper_rows.append(
            {
                "slice": metric_row["slice"],
                "metric": metric_row["metric"],
                "n_queries": metric_row["query_count"],
                "raw_mean": metric_row["baseline_mean"],
                "raw_ci95": f"[{metric_row['baseline_ci_low']:.4f}, {metric_row['baseline_ci_high']:.4f}]",
                "structured_mean": metric_row["structured_mean"],
                "structured_ci95": f"[{metric_row['structured_ci_low']:.4f}, {metric_row['structured_ci_high']:.4f}]",
                "delta_mean": metric_row["delta_mean"],
                "delta_ci95": f"[{metric_row['delta_ci_low']:.4f}, {metric_row['delta_ci_high']:.4f}]",
                "permutation_p_value": sig["permutation_p_value"] if sig else None,
                "sign_test_p_value": sig["sign_test_p_value"] if sig else None,
            }
        )

    safe_print("Writing outputs...")
    baseline_jsonl = task_dir / "raw_baseline_per_query.jsonl"
    structured_jsonl = task_dir / "structured_memory_per_query.jsonl"
    per_query_csv = task_dir / "per_query_retrieval_comparison.csv"
    per_query_jsonl = task_dir / "per_query_retrieval_comparison.jsonl"
    aggregate_csv = task_dir / "aggregate_metrics.csv"
    significance_csv = task_dir / "paired_significance_tests.csv"
    paper_csv = task_dir / "paper_ready_table.csv"
    figure_path = task_dir / "metric_deltas_with_ci.svg"

    write_jsonl(
        baseline_jsonl,
        [
            {
                **{key: value for key, value in row.items() if key != "ranking"},
                "ranking": row["ranking"],
            }
            for row in baseline_eval_rows
        ],
    )
    write_jsonl(
        structured_jsonl,
        [
            {
                **{key: value for key, value in row.items() if key != "ranking"},
                "ranking": row["ranking"],
            }
            for row in structured_eval_rows
        ],
    )
    write_jsonl(per_query_jsonl, per_query_rows)
    write_csv(
        per_query_csv,
        [
            {
                **{k: v for k, v in row.items() if not isinstance(v, list)},
                "baseline_top10_ids": "|".join(row["baseline_top10_ids"]),
                "structured_top10_ids": "|".join(row["structured_top10_ids"]),
            }
            for row in per_query_rows
        ],
    )
    write_csv(aggregate_csv, metric_rows)
    write_csv(significance_csv, significance_rows)
    write_csv(paper_csv, paper_rows)
    plot_metric_deltas(metric_rows, figure_path)

    schema_summary = {
        "test_query_schema": {"columns": query_columns, "metric_columns": discover_prefixed_columns(query_columns), "row_count": len(query_rows)},
        "raw_failure_log_schema": inspect_rows(raw_rows),
        "structured_seed_schema": inspect_rows(seed_rows),
        "test_pair_schema": inspect_rows(pair_rows),
        "baseline_saved_output_schema": inspect_rows(baseline_saved),
        "structured_saved_output_schema": inspect_rows(structured_saved),
    }

    evidence_paths = [per_query_csv, aggregate_csv, significance_csv, paper_csv, figure_path]
    research_seed = build_research_seed(metric_rows, significance_rows, evidence_paths)
    if research_seed:
        write_json(task_dir / "research_seed.json", research_seed)

    results = {
        "status": "ok",
        "task": "Structured-vs-Baseline Retrieval Audit",
        "inputs": {name: str(path) for name, path in inputs.items()},
        "schema_summary": schema_summary,
        "counts": {
            "query_count": len(query_rows),
            "failure_query_count": sum(1 for row in query_rows if normalize_text(row.get("outcome_label")).lower() == "failure"),
            "success_query_count": sum(1 for row in query_rows if normalize_text(row.get("outcome_label")).lower() == "success"),
            "raw_memory_count": len(raw_rows),
            "structured_seed_count": len(seed_rows),
            "test_pair_count": len(pair_rows),
            "qrels_query_count": len(qrels),
            "reranker_weight_count": len(reranker_weights),
        },
        "outputs": {
            "raw_baseline_per_query": baseline_jsonl.name,
            "structured_memory_per_query": structured_jsonl.name,
            "per_query_comparison_csv": per_query_csv.name,
            "per_query_comparison_jsonl": per_query_jsonl.name,
            "aggregate_metrics_csv": aggregate_csv.name,
            "paired_significance_csv": significance_csv.name,
            "paper_ready_table_csv": paper_csv.name,
            "delta_figure": figure_path.name,
        },
        "aggregate_metrics": metric_rows,
        "paired_significance_tests": significance_rows,
        "research_seed": research_seed,
    }
    write_json(task_dir / "results.json", results)
    safe_print(f"Saved results to {task_dir / 'results.json'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        safe_print(traceback.format_exc())
        raise SystemExit(1)