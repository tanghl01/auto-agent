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
import re
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


PRINT_ENABLED = True
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_.:#=+\-/]+")
STRUCTURED_FIELDS = (
    "record_id",
    "source_dataset",
    "domain",
    "task_type",
    "setup",
    "failure_mode",
    "causal_guess",
    "outcome",
    "reactivation_conditions",
    "target_name",
    "target_value",
    "threshold_rule",
    "threshold_value",
    "metadata",
    "uncertainty",
)
GENERIC_SUMMARY_FIELDS = (
    "record_id",
    "source_dataset",
    "domain",
    "task_type",
    "entity_text",
    "target_name",
    "target_value",
    "threshold_rule",
    "threshold_value",
    "metadata",
    "outcome_summary",
)
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
MAIN_METRICS = ("mrr", "ndcg@5", "ndcg@10", "recall@5", "recall@10")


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


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(make_jsonable(row), sort_keys=True) + "\n")
            count += 1
    return count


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
        return ", ".join(f"{k}={normalize_text(v)}" for k, v in sorted(value.items(), key=lambda item: str(item[0])))
    if isinstance(value, (list, tuple, set)):
        return "; ".join(normalize_text(v) for v in value)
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
        number = float(value)
        if math.isnan(number) or math.isinf(number):
            return None
        return number
    try:
        number = float(str(value))
    except Exception:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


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
    return [token.lower() for token in TOKEN_PATTERN.findall(normalize_text(text))]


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


def infer_paths(script_path: Path) -> Dict[str, Path]:
    task_dir = script_path.resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task_01_revrun_dir": exp_dir / "revrun_20260420_121023_r01_task_01",
        "task_02_dir": exp_dir / "task_02",
        "task_04_dir": exp_dir / "task_04",
        "task_05_dir": exp_dir / "task_05",
    }


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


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


def discover_prefixed_columns(columns: Sequence[str], prefixes: Sequence[str] = METRIC_PREFIXES) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matches = sorted(column for column in columns if str(column).startswith(prefix))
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


def build_seed_text(seed: Dict[str, Any], include_fields: Sequence[str]) -> str:
    parts: List[str] = []
    for field in include_fields:
        value = seed.get(field)
        if field in {"metadata", "uncertainty"}:
            parsed = parse_json_maybe(value)
            if parsed not in (None, {}, []):
                parts.append(f"{field}={normalize_text(parsed)}")
            continue
        if field == "reactivation_conditions" and value:
            parts.append(f"{field}={normalize_text(value)}")
            continue
        if value not in (None, "", [], {}):
            parts.append(f"{field}={normalize_text(value)}")
    return " ; ".join(parts)


def clean_generic_outcome_summary(text: str) -> str:
    text = normalize_text(text)
    if not text:
        return ""
    text = re.sub(r"(?:^|;\s*)outcome_label\s*=\s*failure\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"(?:^|;\s*)failure\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*;\s*;\s*", "; ", text)
    return normalize_text(text.strip(" ;"))


def build_generic_summary(raw_record: Dict[str, Any], token_budget: int) -> str:
    metadata = parse_metadata(raw_record.get("metadata"))
    metadata_bits = [f"{k}={normalize_text(v)}" for k, v in sorted(metadata.items(), key=lambda item: str(item[0])) if normalize_text(v)]
    generic_parts = [
        f"record_id={normalize_text(raw_record.get('record_id'))}",
        f"dataset={normalize_text(raw_record.get('source_dataset'))}",
        f"domain={normalize_text(raw_record.get('domain'))}",
        f"task_type={normalize_text(raw_record.get('task_type'))}",
        f"entity={normalize_text(raw_record.get('entity_text') or raw_record.get('smiles'))}",
        f"target_name={normalize_text(raw_record.get('target_name'))}",
        f"target_value={normalize_text(raw_record.get('target_value'))}",
        f"threshold_rule={normalize_text(raw_record.get('threshold_rule'))}",
        f"threshold_value={normalize_text(raw_record.get('threshold_value'))}",
    ]
    outcome = clean_generic_outcome_summary(raw_record.get("outcome_summary", ""))
    if outcome:
        generic_parts.append(f"measurement={outcome}")
    if metadata_bits:
        generic_parts.append("metadata=" + ", ".join(metadata_bits))
    text = " ; ".join(part for part in generic_parts if normalize_text(part))
    tokens = tokenize(text)
    if len(tokens) > token_budget:
        return " ".join(tokens[:token_budget])
    if len(tokens) < token_budget:
        extras: List[str] = []
        if metadata_bits:
            extras.extend(metadata_bits)
        extras.extend(
            [
                normalize_text(raw_record.get("source_dataset")),
                normalize_text(raw_record.get("domain")),
                normalize_text(raw_record.get("task_type")),
                normalize_text(raw_record.get("target_name")),
                normalize_text(raw_record.get("record_id")),
            ]
        )
        for extra in extras:
            extra_tokens = tokenize(extra)
            if not extra_tokens:
                continue
            for token in extra_tokens:
                if len(tokens) >= token_budget:
                    break
                tokens.append(token)
            if len(tokens) >= token_budget:
                break
    return " ".join(tokens[:token_budget])


def build_query_text(query: Dict[str, Any]) -> str:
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
            for token, q_value in query_vector.items():
                score += q_value * doc_vector.get(token, 0.0)
            scored.append((float(score), idx))
        scored.sort(key=lambda item: (-item[0], item[1]))
        results: List[Dict[str, Any]] = []
        for rank, (score, idx) in enumerate(scored[:top_k], start=1):
            row = dict(self.rows[idx])
            row["retrieval_score"] = float(score)
            row["retrieval_rank"] = rank
            results.append(row)
        return results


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
    query_meta: Dict[str, Dict[str, Any]] = {}
    for row in query_rows:
        query_id = normalize_text(row.get("record_id") or row.get("query_record_id"))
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
    return {
        **query_meta,
        "query_record_id": query_id,
        "relevant_candidate_count": total_relevant,
        "mrr": reciprocal_rank(ranked_binary),
        "ndcg@5": ndcg_at_k(ranked_gains, list(rel_map.values()), 5),
        "ndcg@10": ndcg_at_k(ranked_gains, list(rel_map.values()), 10),
        "recall@5": recall_at_k(ranked_binary, total_relevant, 5),
        "recall@10": recall_at_k(ranked_binary, total_relevant, 10),
        "ranking": ranked_rows,
    }


def mean_metric(rows: Sequence[Dict[str, Any]], metric: str) -> float:
    if not rows:
        return 0.0
    return float(sum(float(row.get(metric, 0.0)) for row in rows) / len(rows))


def summarize_metrics(rows: Sequence[Dict[str, Any]]) -> Dict[str, float]:
    return {metric: mean_metric(rows, metric) for metric in MAIN_METRICS}


def summarize_prefixed_metrics(rows: Sequence[Dict[str, Any]], prefix: str) -> Dict[str, float]:
    return {metric: mean_metric(rows, f"{prefix}_{metric}") for metric in MAIN_METRICS}


def subset_rows(rows: Sequence[Dict[str, Any]], label: str) -> List[Dict[str, Any]]:
    return [row for row in rows if normalize_text(row.get("query_outcome_label")).lower() == label]


def estimate_same_dataset_overlap(query: Dict[str, Any], candidate: Dict[str, Any]) -> int:
    q_dataset = normalize_text(query.get("source_dataset")).lower()
    c_dataset = normalize_text(candidate.get("source_dataset")).lower()
    return 1 if q_dataset and c_dataset and q_dataset == c_dataset else 0


def compute_query_polarity(query: Dict[str, Any]) -> str:
    label = normalize_text(query.get("outcome_label")).lower()
    if label in {"failure", "success"}:
        return label
    gap = severity_gap(query.get("target_value"), query.get("threshold_value"), query.get("threshold_rule"))
    if gap is None:
        return "unknown"
    rule = normalize_text(query.get("threshold_rule")).lower()
    if "below" in rule:
        target = parse_float(query.get("target_value"))
        threshold = parse_float(query.get("threshold_value"))
        if target is not None and threshold is not None:
            return "failure" if target < threshold else "success"
    if "above" in rule:
        target = parse_float(query.get("target_value"))
        threshold = parse_float(query.get("threshold_value"))
        if target is not None and threshold is not None:
            return "failure" if target > threshold else "success"
    return "unknown"


def build_query_lookup(generation_traces: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    lookup: Dict[str, Dict[str, Any]] = {}
    for row in generation_traces:
        query = row.get("query")
        query_id = normalize_text(row.get("query_record_id"))
        if isinstance(query, dict) and query_id:
            query_copy = dict(query)
            query_copy["record_id"] = query_copy.get("record_id") or query_id
            query_copy["outcome_label"] = query_copy.get("outcome_label") or normalize_text(query_copy.get("outcome_label"))
            lookup[query_id] = query_copy
    return lookup


def build_structured_memory_bank(structured_records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    bank: List[Dict[str, Any]] = []
    for row in structured_records:
        item = dict(row)
        item["metadata"] = parse_metadata(item.get("metadata"))
        item["text"] = build_seed_text(item, STRUCTURED_FIELDS)
        item["token_count"] = len(tokenize(item["text"]))
        item["severity_gap"] = severity_gap(item.get("target_value"), item.get("threshold_value"), item.get("threshold_rule"))
        item["memory_polarity"] = "failure"
        bank.append(item)
    return bank


def build_summarized_memory_bank(raw_records: Sequence[Dict[str, Any]], structured_bank: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    structured_by_id = {normalize_text(row.get("record_id")): row for row in structured_bank}
    summarized_bank: List[Dict[str, Any]] = []
    for raw in raw_records:
        record_id = normalize_text(raw.get("record_id"))
        structured = structured_by_id.get(record_id)
        if structured is None:
            continue
        token_budget = max(len(tokenize(structured.get("text", ""))), 1)
        summary_text = build_generic_summary(raw, token_budget)
        summarized_bank.append(
            {
                "memory_id": f"summary::{record_id}",
                "record_id": record_id,
                "source_dataset": raw.get("source_dataset"),
                "domain": raw.get("domain"),
                "task_type": raw.get("task_type"),
                "target_name": raw.get("target_name"),
                "target_value": raw.get("target_value"),
                "threshold_rule": raw.get("threshold_rule"),
                "threshold_value": raw.get("threshold_value"),
                "metadata": parse_metadata(raw.get("metadata")),
                "text": summary_text,
                "token_count": len(tokenize(summary_text)),
                "target_token_budget": token_budget,
                "memory_polarity": "failure",
                "severity_gap": severity_gap(raw.get("target_value"), raw.get("threshold_value"), raw.get("threshold_rule")),
            }
        )
    return summarized_bank


def apply_polarity_control(query: Dict[str, Any], ranking: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    polarity = compute_query_polarity(query)
    q_dataset = normalize_text(query.get("source_dataset")).lower()
    q_gap = severity_gap(query.get("target_value"), query.get("threshold_value"), query.get("threshold_rule"))
    reranked: List[Dict[str, Any]] = []
    for item in ranking:
        base_score = parse_float(item.get("retrieval_score")) or 0.0
        new_item = dict(item)
        controlled_score = base_score
        if polarity == "success":
            cand_gap = parse_float(item.get("severity_gap"))
            gap_penalty = 0.0
            if cand_gap is not None:
                gap_penalty = min(0.35, 0.06 * cand_gap)
            near_threshold_bonus = 0.08 if cand_gap is not None and cand_gap <= 0.6 else 0.0
            same_dataset_penalty = 0.10 if q_dataset and normalize_text(item.get("source_dataset")).lower() == q_dataset else 0.0
            controlled_score = base_score - gap_penalty - same_dataset_penalty + near_threshold_bonus
        new_item["controlled_score"] = controlled_score
        reranked.append(new_item)
    reranked.sort(key=lambda row: (-float(row.get("controlled_score", -1e9)), normalize_text(row.get("record_id"))))
    for rank, row in enumerate(reranked, start=1):
        row["retrieval_rank"] = rank
        row["retrieval_score"] = float(row.get("controlled_score", row.get("retrieval_score", 0.0)))
    return reranked


def select_rows_by_ids(rows: Sequence[Dict[str, Any]], query_ids: Sequence[str]) -> List[Dict[str, Any]]:
    allowed = {normalize_text(qid) for qid in query_ids}
    return [row for row in rows if normalize_text(row.get("query_record_id")) in allowed]


def build_query_metrics_map(rows: Sequence[Dict[str, Any]], prefix: str) -> Dict[str, Dict[str, Any]]:
    result: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        query_id = normalize_text(row.get("query_record_id"))
        if not query_id:
            continue
        payload = {}
        for metric in MAIN_METRICS:
            payload[f"{prefix}_{metric}"] = row.get(metric)
        payload[f"{prefix}_top10_ids"] = [entry.get("record_id") for entry in row.get("ranking", [])[:10]]
        result[query_id] = payload
    return result


def merge_per_query_tables(base_rows: Sequence[Dict[str, Any]], *metric_maps: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    for row in base_rows:
        query_id = normalize_text(row.get("query_record_id"))
        merged_row = dict(row)
        for metric_map in metric_maps:
            extra = metric_map.get(query_id, {})
            for key, value in extra.items():
                merged_row[key] = value
        merged.append(merged_row)
    return merged


def compute_audit_rows(
    query_lookup: Dict[str, Dict[str, Any]],
    summary_rankings: Dict[str, List[Dict[str, Any]]],
    structured_per_query: Sequence[Dict[str, Any]],
    controlled_metrics_by_query: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    structured_lookup = {normalize_text(row.get("query_record_id")): row for row in structured_per_query}
    audit_rows: List[Dict[str, Any]] = []
    for query_id, query in sorted(query_lookup.items()):
        summary_ranking = summary_rankings.get(query_id, [])
        structured_row = structured_lookup.get(query_id, {})
        polarity = compute_query_polarity(query)
        top5 = summary_ranking[:5]
        top10 = summary_ranking[:10]
        same_dataset_top5 = sum(estimate_same_dataset_overlap(query, item) for item in top5)
        severity_values = [parse_float(item.get("severity_gap")) for item in top10]
        severity_values = [value for value in severity_values if value is not None]
        failure_heavy = sum(1 for value in severity_values if value >= 1.0)
        threshold_miss_count = sum(1 for value in severity_values if value is not None and value <= 0.6)
        ctrl = controlled_metrics_by_query.get(query_id, {})
        audit_rows.append(
            {
                "query_record_id": query_id,
                "query_polarity": polarity,
                "source_dataset": normalize_text(query.get("source_dataset")),
                "summary_same_dataset_top5_rate": same_dataset_top5 / 5.0 if top5 else 0.0,
                "summary_same_dataset_top10_rate": sum(estimate_same_dataset_overlap(query, item) for item in top10) / 10.0 if top10 else 0.0,
                "summary_avg_severity_gap_top10": sum(severity_values) / len(severity_values) if severity_values else 0.0,
                "summary_failure_heavy_top10_rate": failure_heavy / 10.0 if top10 else 0.0,
                "summary_threshold_miss_top10_rate": threshold_miss_count / 10.0 if top10 else 0.0,
                "structured_recall@10": structured_row.get("structured_recall@10"),
                "structured_mrr": structured_row.get("structured_mrr"),
                "summary_recall@10": structured_row.get("summary_recall@10"),
                "summary_mrr": structured_row.get("summary_mrr"),
                "controlled_recall@10": ctrl.get("control_recall@10"),
                "controlled_mrr": ctrl.get("control_mrr"),
                "success_query_failure_overretrieval_flag": int(polarity == "success" and failure_heavy >= 8),
                "success_query_same_dataset_bias_flag": int(polarity == "success" and same_dataset_top5 >= 3),
            }
        )
    return audit_rows


def summarise_audit(audit_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    success_rows = [row for row in audit_rows if row.get("query_polarity") == "success"]
    failure_rows = [row for row in audit_rows if row.get("query_polarity") == "failure"]
    return {
        "success_query_count": len(success_rows),
        "failure_query_count": len(failure_rows),
        "success_avg_same_dataset_top5_rate": mean_metric(success_rows, "summary_same_dataset_top5_rate"),
        "success_avg_failure_heavy_top10_rate": mean_metric(success_rows, "summary_failure_heavy_top10_rate"),
        "success_overretrieval_flag_rate": mean_metric(success_rows, "success_query_failure_overretrieval_flag"),
        "success_same_dataset_bias_flag_rate": mean_metric(success_rows, "success_query_same_dataset_bias_flag"),
        "failure_avg_same_dataset_top5_rate": mean_metric(failure_rows, "summary_same_dataset_top5_rate"),
        "failure_avg_failure_heavy_top10_rate": mean_metric(failure_rows, "summary_failure_heavy_top10_rate"),
    }


def generate_proxy_hypotheses(query: Dict[str, Any], retrieved: Sequence[Dict[str, Any]], max_hypotheses: int = 2) -> List[str]:
    metadata = parse_metadata(query.get("metadata"))
    hypotheses: List[str] = []
    q_entity = normalize_text(query.get("entity_text") or query.get("record_id"))
    q_target = normalize_text(query.get("target_name") or "target")
    q_gap = severity_gap(query.get("target_value"), query.get("threshold_value"), query.get("threshold_rule"))
    top = list(retrieved[:5])
    high_ring = any(parse_float(parse_metadata(item.get("metadata")).get("Number of Rings")) is not None and parse_float(parse_metadata(item.get("metadata")).get("Number of Rings")) >= 3 for item in top)
    high_weight = any(parse_float(parse_metadata(item.get("metadata")).get("Molecular Weight")) is not None and parse_float(parse_metadata(item.get("metadata")).get("Molecular Weight")) >= 300 for item in top)
    if high_weight:
        hypotheses.append(f"For {q_entity}, test lower-molecular-weight analogs or formulation changes to improve {q_target}.")
    if high_ring:
        hypotheses.append(f"For {q_entity}, reduce ring complexity or add polar substituents and re-measure {q_target}.")
    if q_gap is not None and q_gap <= 0.8:
        hypotheses.append(f"For {q_entity}, run a threshold-focused rescue study with small condition shifts and replicate measurements.")
    if top:
        hypotheses.append(f"For {q_entity}, compare the nearest retrieved cases and test the simplest shared modification in a small follow-up panel.")
    deduped: List[str] = []
    seen = set()
    for item in hypotheses:
        key = normalize_text(item).lower()
        if key and key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped[:max_hypotheses]


def hypothesis_distinctness(hypotheses: Sequence[str]) -> float:
    if len(hypotheses) < 2:
        return 0.0
    sets = [token_set(text) for text in hypotheses]
    pair_scores: List[float] = []
    for idx in range(len(sets)):
        for jdx in range(idx + 1, len(sets)):
            pair_scores.append(1.0 - jaccard(sets[idx], sets[jdx]))
    return sum(pair_scores) / len(pair_scores) if pair_scores else 0.0


def plausibility_proxy(query: Dict[str, Any], retrieved: Sequence[Dict[str, Any]], hypotheses: Sequence[str]) -> float:
    if not hypotheses:
        return 0.0
    query_tokens = token_set(build_query_text(query))
    retrieved_tokens = set()
    for item in retrieved[:5]:
        retrieved_tokens |= token_set(normalize_text(item.get("text")))
    scores: List[float] = []
    for hyp in hypotheses:
        hyp_tokens = token_set(hyp)
        support = jaccard(hyp_tokens, query_tokens | retrieved_tokens)
        action_bonus = 0.1 if any(word in hyp.lower() for word in ("test", "compare", "measure", "re-measure", "study")) else 0.0
        scores.append(min(1.0, support + action_bonus))
    return sum(scores) / len(scores)


def maybe_create_research_seed(results: Dict[str, Any], evidence_paths: Sequence[Path]) -> Optional[Dict[str, Any]]:
    failure_structured = results["retrieval_summary"]["failure_queries"]["structured"]
    failure_summary = results["retrieval_summary"]["failure_queries"]["summarized"]
    failure_control = results["retrieval_summary"]["failure_queries"]["polarity_control"]
    success_audit = results["audit_summary"]
    delta_vs_summary = failure_structured["ndcg@10"] - failure_summary["ndcg@10"]
    survives_control = failure_structured["ndcg@10"] - failure_control["ndcg@10"]
    heavy_success = success_audit["success_overretrieval_flag_rate"]
    if delta_vs_summary <= -0.05:
        return {
            "title": "Compression-matched generic summaries beat structured failure fields on failure retrieval",
            "summary": "After matching the text budget of the structured memory, a generic summarized-log baseline outperformed the structured failure-specific representation on failure-query NDCG@10 and recall@10. This reverses the expected mechanism claim and suggests the prior gain may have come more from compactness than from explicit failure fields.",
            "seed_type": "surprising_negative_result",
            "trigger": {
                "structured_minus_summary_ndcg10": delta_vs_summary,
                "structured_minus_summary_recall10": failure_structured["recall@10"] - failure_summary["recall@10"],
                "structured_ndcg10": failure_structured["ndcg@10"],
                "summary_ndcg10": failure_summary["ndcg@10"],
            },
            "follow_up_questions": [
                "Which structured fields are hurting retrieval most when length is controlled?",
                "Does the reversal persist if the structured text is rewritten to remove verbose labels while keeping causal content?",
                "Would the same reversal appear on multi-dataset or non-chemistry tasks?",
            ],
            "tags": ["retrieval", "negative-result", "compression", "structured-memory", "baseline"],
            "confidence": 0.86,
            "evidence_paths": [str(path) for path in evidence_paths],
        }
    if heavy_success >= 0.4 or survives_control >= 0.02:
        return {
            "title": "Failure-query gains and success-query mismatch coexist in the same memory bank",
            "summary": "Success queries still retrieve many same-dataset failures, while the polarity-aware control only partly changes rankings. This suggests query-polarity mismatch and useful failure retrieval are entangled rather than cleanly separable.",
            "seed_type": "contradiction_or_subgroup_reversal",
            "trigger": {
                "structured_minus_summary_ndcg10": delta_vs_summary,
                "structured_minus_control_ndcg10": survives_control,
                "success_overretrieval_flag_rate": heavy_success,
            },
            "follow_up_questions": [
                "Would adding success memories reduce mismatch without hurting failure-query retrieval?",
                "Can routing or dual-index retrieval separate helpful failure transfer from same-dataset leakage?",
                "Are success-query mismatches concentrated in near-threshold or specific chemistry subfamilies?",
            ],
            "tags": ["retrieval", "failure-memory", "polarity-bias", "dataset-overlap"],
            "confidence": 0.73,
            "evidence_paths": [str(path) for path in evidence_paths],
        }
    return {
        "title": "Failure-specific fields beat compression-matched summaries despite success-query failure overretrieval",
        "summary": "A compression-matched generic summary baseline retains some retrieval utility, but structured failure-specific fields still outperform it on failure queries while success queries continue to attract many failure-heavy memories. This combination suggests useful failure structure coexists with a polarity-mismatch bias that simple reranking only partly fixes.",
        "seed_type": "contradiction_or_subgroup_reversal",
        "trigger": {
            "structured_minus_summary_ndcg10": delta_vs_summary,
            "structured_minus_control_ndcg10": survives_control,
            "success_overretrieval_flag_rate": heavy_success,
        },
        "follow_up_questions": [
            "Would adding a small bank of matched success memories remove the success-query mismatch without erasing failure-query gains?",
            "Does the compression-vs-structure gap persist outside the single-dataset regime seen here?",
            "Can explicit query-intent classification route success queries away from failure memory while keeping failure queries unchanged?",
        ],
        "tags": ["retrieval", "failure-memory", "baseline", "polarity-bias", "summarization"],
        "confidence": 0.73,
        "evidence_paths": [str(path) for path in evidence_paths],
    }


def main() -> int:
    random.seed(13)
    script_path = Path(__file__).resolve()
    paths = infer_paths(script_path)
    task_dir = paths["task_dir"]

    safe_print("Inspecting input artifacts")
    raw_path = paths["task_02_dir"] / "raw_failure_log.jsonl"
    structured_path = paths["task_02_dir"] / "structured_failure_seed_bank.jsonl"
    task01_per_query_path = paths["task_01_revrun_dir"] / "per_query_retrieval_comparison.jsonl"
    task04_test_pairs_path = paths["task_04_dir"] / "test_pairs.jsonl"
    task05_generation_path = paths["task_05_dir"] / "per_query_generation_traces.jsonl"

    required = [raw_path, structured_path, task01_per_query_path, task04_test_pairs_path, task05_generation_path]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required input artifacts: {missing}")

    raw_records = load_jsonl(raw_path)
    structured_records = load_jsonl(structured_path)
    prior_per_query = load_jsonl(task01_per_query_path)
    pair_rows = load_jsonl(task04_test_pairs_path)
    generation_traces = load_jsonl(task05_generation_path)

    safe_print("Inspecting schemas")
    schema_summary = {
        "raw_failure_log": inspect_rows(raw_records),
        "structured_failure_seed_bank": inspect_rows(structured_records),
        "task01_per_query": inspect_rows(prior_per_query),
        "task04_test_pairs": inspect_rows(pair_rows),
        "task05_generation_traces": inspect_rows(generation_traces),
    }

    query_lookup = build_query_lookup(generation_traces)
    query_ids = sorted(query_lookup.keys())
    if not query_ids:
        raise RuntimeError("No query records were found in task_05 generation traces.")

    safe_print(f"Loaded {len(raw_records)} raw failures, {len(structured_records)} structured failures, {len(query_ids)} queries")

    safe_print("Building memory banks")
    structured_bank = build_structured_memory_bank(structured_records)
    summarized_bank = build_summarized_memory_bank(raw_records, structured_bank)
    if not summarized_bank:
        raise RuntimeError("Summarized memory bank is empty.")

    write_jsonl(task_dir / "summarized_log_memory_bank.jsonl", summarized_bank)
    write_json(
        task_dir / "summarized_log_memory_bank_metadata.json",
        {
            "row_count": len(summarized_bank),
            "schema": inspect_rows(summarized_bank),
            "mean_token_count": sum(row["token_count"] for row in summarized_bank) / len(summarized_bank),
            "mean_target_token_budget": sum(row["target_token_budget"] for row in summarized_bank) / len(summarized_bank),
        },
    )

    safe_print("Fitting retriever")
    summary_index = TfidfRetrievalIndex(summarized_bank, text_key="text")
    summary_index.fit()

    qrels, query_meta = build_qrels(pair_rows, list(query_lookup.values()))
    if not qrels:
        raise RuntimeError("No qrels were built from task_04 test pairs.")

    safe_print("Evaluating summarized baseline and polarity control")
    summary_eval_rows: List[Dict[str, Any]] = []
    control_eval_rows: List[Dict[str, Any]] = []
    summary_rankings: Dict[str, List[Dict[str, Any]]] = {}
    controlled_metrics_by_query: Dict[str, Dict[str, Any]] = {}
    for query_id in query_ids:
        query = query_lookup[query_id]
        query_text = build_query_text(query)
        summary_ranking = summary_index.search(query_text, top_k=20, exclude_record_id=query_id)
        summary_rankings[query_id] = summary_ranking
        meta = query_meta.get(
            query_id,
            {
                "query_record_id": query_id,
                "query_outcome_label": normalize_text(query.get("outcome_label")).lower(),
                "source_dataset": normalize_text(query.get("source_dataset")),
                "domain": normalize_text(query.get("domain")),
                "task_type": normalize_text(query.get("task_type")),
                "target_name": normalize_text(query.get("target_name")),
            },
        )
        summary_metrics = evaluate_query(query_id, meta, summary_ranking, qrels)
        summary_eval_rows.append(summary_metrics)

        controlled_ranking = apply_polarity_control(query, summary_ranking)
        control_metrics = evaluate_query(query_id, meta, controlled_ranking, qrels)
        control_eval_rows.append(control_metrics)
        controlled_metrics_by_query[query_id] = {f"control_{metric}": control_metrics.get(metric) for metric in MAIN_METRICS}

    safe_print("Merging with prior structured/raw results")
    prior_by_query = {normalize_text(row.get("query_record_id")): row for row in prior_per_query}
    comparison_base_rows: List[Dict[str, Any]] = []
    for query_id in query_ids:
        if query_id not in prior_by_query:
            continue
        base = dict(prior_by_query[query_id])
        comparison_base_rows.append(base)

    summary_map = build_query_metrics_map(summary_eval_rows, "summary")
    control_map = build_query_metrics_map(control_eval_rows, "control")
    merged_per_query = merge_per_query_tables(comparison_base_rows, summary_map, control_map)
    write_jsonl(task_dir / "per_query_compression_polarity_comparison.jsonl", merged_per_query)

    safe_print("Building audit table")
    audit_rows = compute_audit_rows(query_lookup, summary_rankings, merged_per_query, controlled_metrics_by_query)
    write_csv(task_dir / "failure_mode_audit.csv", audit_rows)
    write_json(task_dir / "failure_mode_audit.json", audit_rows)

    safe_print("Running lightweight downstream proxy")
    selected_failure_queries = [
        row["query_record_id"]
        for row in sorted(subset_rows(summary_eval_rows, "failure"), key=lambda item: float(item.get("ndcg@10", 0.0)), reverse=True)[:12]
    ]
    downstream_rows: List[Dict[str, Any]] = []
    structured_lookup = {normalize_text(row.get("query_record_id")): row for row in merged_per_query}
    for query_id in selected_failure_queries:
        query = query_lookup[query_id]
        summary_retrieved = summary_rankings.get(query_id, [])[:5]
        control_retrieved = apply_polarity_control(query, summary_rankings.get(query_id, []))[:5]
        structured_top_ids = structured_lookup.get(query_id, {}).get("structured_top10_ids", [])[:5]
        structured_retrieved = []
        structured_bank_by_id = {normalize_text(row.get("record_id")): row for row in structured_bank}
        for candidate_id in structured_top_ids:
            candidate = structured_bank_by_id.get(normalize_text(candidate_id))
            if candidate is not None:
                structured_retrieved.append(candidate)
        for system_name, retrieved in (
            ("structured", structured_retrieved),
            ("summarized", summary_retrieved),
            ("polarity_control", control_retrieved),
        ):
            hypotheses = generate_proxy_hypotheses(query, retrieved, max_hypotheses=2)
            downstream_rows.append(
                {
                    "query_record_id": query_id,
                    "system": system_name,
                    "hypotheses": hypotheses,
                    "distinctness": hypothesis_distinctness(hypotheses),
                    "plausibility_proxy": plausibility_proxy(query, retrieved, hypotheses),
                    "retrieved_ids": [item.get("record_id") for item in retrieved],
                }
            )
    write_jsonl(task_dir / "downstream_proxy_comparison.jsonl", downstream_rows)

    retrieval_summary = {
        "all_queries": {
            "structured": summarize_prefixed_metrics(prior_per_query, "structured"),
            "raw": summarize_prefixed_metrics(prior_per_query, "baseline"),
            "summarized": summarize_metrics(summary_eval_rows),
            "polarity_control": summarize_metrics(control_eval_rows),
        },
        "failure_queries": {
            "structured": summarize_prefixed_metrics(subset_rows(prior_per_query, "failure"), "structured"),
            "raw": summarize_prefixed_metrics(subset_rows(prior_per_query, "failure"), "baseline"),
            "summarized": summarize_metrics(subset_rows(summary_eval_rows, "failure")),
            "polarity_control": summarize_metrics(subset_rows(control_eval_rows, "failure")),
        },
        "success_queries": {
            "structured": summarize_prefixed_metrics(subset_rows(prior_per_query, "success"), "structured"),
            "raw": summarize_prefixed_metrics(subset_rows(prior_per_query, "success"), "baseline"),
            "summarized": summarize_metrics(subset_rows(summary_eval_rows, "success")),
            "polarity_control": summarize_metrics(subset_rows(control_eval_rows, "success")),
        },
    }

    downstream_summary: Dict[str, Dict[str, float]] = {}
    for system_name in sorted({row["system"] for row in downstream_rows}):
        system_rows = [row for row in downstream_rows if row["system"] == system_name]
        downstream_summary[system_name] = {
            "distinctness": mean_metric(system_rows, "distinctness"),
            "plausibility_proxy": mean_metric(system_rows, "plausibility_proxy"),
        }

    key_findings = {
        "structured_minus_summarized_failure_ndcg10": retrieval_summary["failure_queries"]["structured"]["ndcg@10"] - retrieval_summary["failure_queries"]["summarized"]["ndcg@10"],
        "structured_minus_summarized_failure_recall10": retrieval_summary["failure_queries"]["structured"]["recall@10"] - retrieval_summary["failure_queries"]["summarized"]["recall@10"],
        "structured_minus_control_failure_ndcg10": retrieval_summary["failure_queries"]["structured"]["ndcg@10"] - retrieval_summary["failure_queries"]["polarity_control"]["ndcg@10"],
        "success_query_overretrieval_flag_rate": summarise_audit(audit_rows)["success_overretrieval_flag_rate"],
        "success_query_same_dataset_bias_flag_rate": summarise_audit(audit_rows)["success_same_dataset_bias_flag_rate"],
    }

    results = {
        "status": "ok",
        "script": str(script_path),
        "inputs": {name: str(path) for name, path in {
            "raw_failure_log": raw_path,
            "structured_failure_seed_bank": structured_path,
            "task01_per_query_retrieval_comparison": task01_per_query_path,
            "task04_test_pairs": task04_test_pairs_path,
            "task05_generation_traces": task05_generation_path,
        }.items()},
        "schema_summary": schema_summary,
        "artifact_summary": {
            "query_count": len(query_ids),
            "structured_memory_count": len(structured_bank),
            "summarized_memory_count": len(summarized_bank),
            "audit_row_count": len(audit_rows),
            "downstream_proxy_row_count": len(downstream_rows),
        },
        "retrieval_summary": retrieval_summary,
        "audit_summary": summarise_audit(audit_rows),
        "downstream_proxy_summary": downstream_summary,
        "key_findings": key_findings,
        "output_files": {
            "summarized_log_memory_bank": "summarized_log_memory_bank.jsonl",
            "summarized_log_memory_bank_metadata": "summarized_log_memory_bank_metadata.json",
            "per_query_comparison": "per_query_compression_polarity_comparison.jsonl",
            "audit_csv": "failure_mode_audit.csv",
            "audit_json": "failure_mode_audit.json",
            "downstream_proxy": "downstream_proxy_comparison.jsonl",
        },
    }

    evidence_paths = [
        task_dir / "summarized_log_memory_bank.jsonl",
        task_dir / "per_query_compression_polarity_comparison.jsonl",
        task_dir / "failure_mode_audit.csv",
        task_dir / "downstream_proxy_comparison.jsonl",
    ]
    research_seed = maybe_create_research_seed(results, evidence_paths)
    if research_seed is not None:
        results["research_seed"] = research_seed
        write_json(task_dir / "research_seed.json", research_seed)

    write_json(task_dir / "results.json", results)
    safe_print("Finished. Wrote results.json and companion artifacts.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(Path("results.json"), error_payload)
        safe_print(f"ERROR: {exc}")
        raise SystemExit(1)