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
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


PRINT_ENABLED = True
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_.:#=+\-/]+")
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")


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


def discover_prefixed_columns(columns: Sequence[str], prefixes: Sequence[str] = METRIC_PREFIXES) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matches = sorted(col for col in columns if col.startswith(prefix))
        if matches:
            found[prefix] = matches
    return found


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


def load_csv_rows(path: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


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
    if value is None:
        return None
    text = str(value).strip()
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
    return [tok.lower() for tok in TOKEN_PATTERN.findall(normalize_text(text))]


def token_set(text: str) -> set:
    return set(tokenize(text))


def token_counter(text: str) -> Counter:
    return Counter(tokenize(text))


def jaccard_tokens(a: Iterable[str], b: Iterable[str]) -> float:
    a_set = set(a)
    b_set = set(b)
    if not a_set and not b_set:
        return 0.0
    union = a_set | b_set
    if not union:
        return 0.0
    return len(a_set & b_set) / float(len(union))


def cosine_counters(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    numer = 0.0
    for key, value in a.items():
        numer += value * b.get(key, 0.0)
    if numer <= 0.0:
        return 0.0
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    denom = norm_a * norm_b
    if denom <= 0.0:
        return 0.0
    return numer / denom


def mean_safe(values: Sequence[Optional[float]]) -> Optional[float]:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None
    return sum(vals) / len(vals)


def median_safe(values: Sequence[Optional[float]]) -> Optional[float]:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None
    return float(median(vals))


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


def rank_discount(rank: int) -> float:
    return 1.0 / math.log2(rank + 1.0)


def ndcg_from_gains(gains: Sequence[float]) -> float:
    if not gains:
        return 0.0
    dcg = sum(gain * rank_discount(idx + 1) for idx, gain in enumerate(gains))
    ideal = sorted(gains, reverse=True)
    idcg = sum(gain * rank_discount(idx + 1) for idx, gain in enumerate(ideal))
    if idcg <= 0.0:
        return 0.0
    return dcg / idcg


def approx_token_count(text: str) -> int:
    return len(tokenize(text))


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


def first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def build_baseline_query_text(query: Dict[str, Any]) -> str:
    return normalize_text(query.get("query_text") or query.get("text"))


def build_seed_text(seed: Dict[str, Any], include_fields: Sequence[str]) -> str:
    parts: List[str] = []
    for field in include_fields:
        if field == "metadata":
            metadata = seed.get("metadata")
            if isinstance(metadata, dict) and metadata:
                parts.append("metadata=" + normalize_text(metadata))
        elif field == "uncertainty":
            uncertainty = seed.get("uncertainty")
            if isinstance(uncertainty, dict) and uncertainty:
                parts.append("uncertainty=" + normalize_text(uncertainty))
        else:
            value = seed.get(field)
            if value not in (None, "", [], {}):
                parts.append(f"{field}={normalize_text(value)}")
    return " ; ".join(parts)


def structured_query_text_from_test_row(row: Dict[str, Any]) -> str:
    metadata = parse_metadata(row.get("metadata_json"))
    parts = [
        f"dataset={normalize_text(row.get('source_dataset'))}",
        f"domain={normalize_text(row.get('domain'))}",
        f"task_type={normalize_text(row.get('task_type'))}",
        f"entity={normalize_text(row.get('entity_text'))}",
        f"target_name={normalize_text(row.get('target_name'))}",
        f"target_value={normalize_text(row.get('target_value'))}",
        f"outcome_label={normalize_text(row.get('outcome_label'))}",
        f"threshold_rule={normalize_text(row.get('threshold_rule'))}",
        f"threshold_value={normalize_text(row.get('threshold_value'))}",
    ]
    if metadata:
        parts.append("metadata=" + normalize_text(metadata))
    return " ; ".join(part for part in parts if part and not part.endswith("="))


class BM25Index:
    def __init__(self, docs: Sequence[str], ids: Sequence[str], rows: Sequence[Dict[str, Any]]) -> None:
        self.docs = list(docs)
        self.ids = list(ids)
        self.rows = list(rows)
        self.avg_len = 0.0
        self.doc_lens: List[int] = []
        self.doc_term_freqs: List[Counter] = []
        self.doc_freq: Counter = Counter()
        self.idf: Dict[str, float] = {}
        self.id_to_idx = {doc_id: idx for idx, doc_id in enumerate(self.ids)}
        self._fit()

    def _fit(self) -> None:
        total_len = 0
        for text in self.docs:
            counts = token_counter(text)
            self.doc_term_freqs.append(counts)
            doc_len = sum(counts.values())
            self.doc_lens.append(doc_len)
            total_len += doc_len
            self.doc_freq.update(counts.keys())
        doc_count = max(len(self.docs), 1)
        self.avg_len = total_len / float(doc_count)
        for term, freq in self.doc_freq.items():
            self.idf[term] = math.log(1.0 + (doc_count - freq + 0.5) / (freq + 0.5))

    def score(self, query_text: str, top_k: int = 5, k1: float = 1.5, b: float = 0.75) -> List[Tuple[str, float, Dict[str, Any]]]:
        query_terms = tokenize(query_text)
        if not query_terms:
            return []
        scores: Dict[int, float] = defaultdict(float)
        unique_terms = set(query_terms)
        for term in unique_terms:
            idf = self.idf.get(term)
            if idf is None:
                continue
            for idx, tf in enumerate(self.doc_term_freqs):
                freq = tf.get(term, 0)
                if freq <= 0:
                    continue
                doc_len = self.doc_lens[idx]
                denom = freq + k1 * (1.0 - b + b * (doc_len / self.avg_len if self.avg_len else 0.0))
                scores[idx] += idf * ((freq * (k1 + 1.0)) / denom)
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:top_k]
        return [(self.ids[idx], score, self.rows[idx]) for idx, score in ranked]


def infer_positive_label(pair: Dict[str, Any]) -> float:
    labels = pair.get("labels")
    value = parse_float(labels)
    if value is not None:
        return value
    components = pair.get("label_components")
    if not isinstance(components, dict):
        return 0.0
    values = [parse_float(v) for v in components.values()]
    vals = [v for v in values if v is not None]
    if not vals:
        return 0.0
    return sum(vals) / len(vals)


def inspect_schema_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    columns = sorted({key for row in rows for key in row.keys()})
    return {
        "columns": columns,
        "metric_columns": discover_prefixed_columns(columns),
        "row_count": len(rows),
    }


def build_pair_indices(test_pairs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    by_query: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    query_meta: Dict[str, Dict[str, Any]] = {}
    positive_counts: Dict[str, int] = defaultdict(int)
    for pair in test_pairs:
        query_id = normalize_text(pair.get("query_record_id"))
        candidate_id = normalize_text(pair.get("candidate_record_id"))
        label_value = infer_positive_label(pair)
        proxy_utility = parse_float(pair.get("proxy_utility_raw"))
        if proxy_utility is None:
            proxy_utility = label_value
        enriched = dict(pair)
        enriched["_label_value"] = label_value
        enriched["_proxy_utility"] = proxy_utility
        enriched["_candidate_tokens"] = token_counter(normalize_text(pair.get("candidate_text")))
        by_query[query_id].append(enriched)
        if label_value > 0:
            positive_counts[query_id] += 1
        if query_id not in query_meta:
            query_meta[query_id] = {
                "query_record_id": query_id,
                "query_text": normalize_text(pair.get("query_text")),
                "source_dataset": normalize_text(pair.get("source_dataset")),
                "domain": normalize_text(pair.get("domain")),
                "task_type": normalize_text(pair.get("task_type")),
                "target_name": normalize_text(pair.get("target_name")),
            }
    by_query_candidate = {
        query_id: {normalize_text(row.get("candidate_record_id")): row for row in rows}
        for query_id, rows in by_query.items()
    }
    return {
        "by_query": by_query,
        "by_query_candidate": by_query_candidate,
        "query_meta": query_meta,
        "positive_counts": positive_counts,
    }


def evaluate_ranked_candidates(
    query_id: str,
    ranked_candidate_ids: Sequence[str],
    pair_index: Dict[str, Any],
    candidate_limit: int = 5,
) -> Dict[str, Any]:
    candidate_rows = pair_index["by_query_candidate"].get(query_id, {})
    ranked_rows: List[Dict[str, Any]] = []
    gains: List[float] = []
    binary_gains: List[float] = []
    first_positive_rank: Optional[int] = None
    for rank, candidate_id in enumerate(list(ranked_candidate_ids)[:candidate_limit], start=1):
        row = candidate_rows.get(normalize_text(candidate_id))
        proxy_utility = None
        label_value = 0.0
        if row:
            proxy_utility = row.get("_proxy_utility")
            label_value = row.get("_label_value", 0.0)
        gains.append(max(proxy_utility or 0.0, 0.0))
        binary_gains.append(1.0 if label_value > 0 else 0.0)
        if first_positive_rank is None and label_value > 0:
            first_positive_rank = rank
        ranked_rows.append(
            {
                "rank": rank,
                "candidate_record_id": candidate_id,
                "proxy_utility_raw": proxy_utility,
                "label_value": label_value,
            }
        )
    all_candidates = list(candidate_rows.values())
    ideal_gains = sorted([max(row.get("_proxy_utility") or 0.0, 0.0) for row in all_candidates], reverse=True)[:candidate_limit]
    ideal_binary = sorted([1.0 if row.get("_label_value", 0.0) > 0 else 0.0 for row in all_candidates], reverse=True)[:candidate_limit]
    ndcg_proxy = 0.0
    if ideal_gains:
        dcg = sum(g * rank_discount(idx + 1) for idx, g in enumerate(gains))
        idcg = sum(g * rank_discount(idx + 1) for idx, g in enumerate(ideal_gains))
        ndcg_proxy = (dcg / idcg) if idcg > 0 else 0.0
    ndcg_binary = 0.0
    if ideal_binary:
        dcg = sum(g * rank_discount(idx + 1) for idx, g in enumerate(binary_gains))
        idcg = sum(g * rank_discount(idx + 1) for idx, g in enumerate(ideal_binary))
        ndcg_binary = (dcg / idcg) if idcg > 0 else 0.0
    return {
        "query_record_id": query_id,
        "retrieval_top1_label": binary_gains[0] if binary_gains else 0.0,
        "retrieval_top1_proxy_utility": gains[0] if gains else 0.0,
        "retrieval_mean_proxy_utility_at_k": mean_safe(gains) or 0.0,
        "retrieval_positive_rate_at_k": mean_safe(binary_gains) or 0.0,
        "retrieval_mrr": (1.0 / first_positive_rank) if first_positive_rank else 0.0,
        "retrieval_ndcg_proxy_at_k": ndcg_proxy,
        "retrieval_ndcg_binary_at_k": ndcg_binary,
        "ranked_candidates": ranked_rows,
    }


def score_hypothesis_against_pairs(hypothesis_text: str, candidate_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    hypothesis_tokens = token_counter(hypothesis_text)
    if not candidate_rows:
        return {
            "utility_proxy": 0.0,
            "best_candidate_record_id": None,
            "best_overlap": 0.0,
            "weighted_overlap": 0.0,
        }
    weighted_scores: List[Tuple[float, Dict[str, Any], float]] = []
    for row in candidate_rows:
        overlap = cosine_counters(hypothesis_tokens, row.get("_candidate_tokens", Counter()))
        utility = max(row.get("_proxy_utility") or 0.0, 0.0)
        label = row.get("_label_value", 0.0)
        weighted = overlap * (0.7 * utility + 0.3 * label)
        weighted_scores.append((weighted, row, overlap))
    best_weighted, best_row, best_overlap = max(weighted_scores, key=lambda item: item[0])
    weighted_mean = sum(item[0] for item in weighted_scores) / float(len(weighted_scores))
    return {
        "utility_proxy": best_weighted,
        "best_candidate_record_id": normalize_text(best_row.get("candidate_record_id")),
        "best_overlap": best_overlap,
        "weighted_overlap": weighted_mean,
    }


def novelty_score(
    hypothesis_text: str,
    retrieval_texts: Sequence[str],
    peer_hypothesis_texts: Sequence[str],
) -> Dict[str, Any]:
    hypothesis_tokens = token_set(hypothesis_text)
    max_retrieval_sim = max([jaccard_tokens(hypothesis_tokens, token_set(text)) for text in retrieval_texts] or [0.0])
    other_peer_texts = [text for text in peer_hypothesis_texts if normalize_text(text) and normalize_text(text) != normalize_text(hypothesis_text)]
    max_peer_sim = max([jaccard_tokens(hypothesis_tokens, token_set(text)) for text in other_peer_texts] or [0.0])
    novelty = max(0.0, 1.0 - max(max_retrieval_sim, max_peer_sim))
    return {
        "novelty_proxy": novelty,
        "max_retrieval_similarity": max_retrieval_sim,
        "max_peer_similarity": max_peer_sim,
    }


def aggregate_metric_rows(rows: Sequence[Dict[str, Any]], value_keys: Sequence[str]) -> Dict[str, Optional[float]]:
    result: Dict[str, Optional[float]] = {}
    for key in value_keys:
        values = [parse_float(row.get(key)) for row in rows]
        clean = [v for v in values if v is not None]
        result[f"{key}_mean"] = mean_safe(clean)
        result[f"{key}_median"] = median_safe(clean)
    return result


def summarize_system_rows(system_name: str, rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    metrics = aggregate_metric_rows(
        rows,
        [
            "utility_proxy",
            "novelty_proxy",
            "retrieval_top1_label",
            "retrieval_top1_proxy_utility",
            "retrieval_mean_proxy_utility_at_k",
            "retrieval_positive_rate_at_k",
            "retrieval_mrr",
            "retrieval_ndcg_proxy_at_k",
            "retrieval_ndcg_binary_at_k",
            "budget_tokens",
            "utility_per_1k_tokens",
            "retrieval_proxy_per_1k_tokens",
        ],
    )
    return {
        "system": system_name,
        "query_count": len({normalize_text(row.get("query_record_id")) for row in rows}),
        "hypothesis_count": len(rows),
        **metrics,
    }


def generate_bar_svg(
    path: Path,
    title: str,
    rows: Sequence[Dict[str, Any]],
    label_key: str,
    value_key: str,
    width: int = 800,
    height: int = 420,
) -> None:
    rows = list(rows)
    if not rows:
        path.write_text("<svg xmlns='http://www.w3.org/2000/svg'></svg>\n", encoding="utf-8")
        return
    labels = [normalize_text(row.get(label_key)) for row in rows]
    values = [parse_float(row.get(value_key)) or 0.0 for row in rows]
    max_value = max(values) if values else 1.0
    if max_value <= 0:
        max_value = 1.0
    margin_left = 170
    margin_top = 50
    margin_bottom = 40
    plot_width = width - margin_left - 30
    bar_gap = 18
    bar_height = max(18, int((height - margin_top - margin_bottom - bar_gap * (len(rows) - 1)) / max(len(rows), 1)))
    actual_height = margin_top + margin_bottom + len(rows) * bar_height + (len(rows) - 1) * bar_gap
    svg_lines = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{actual_height}' viewBox='0 0 {width} {actual_height}'>",
        "<style>",
        "text { font-family: Arial, sans-serif; fill: #222; }",
        ".title { font-size: 20px; font-weight: bold; }",
        ".label { font-size: 13px; }",
        ".value { font-size: 12px; }",
        "</style>",
        f"<text x='20' y='28' class='title'>{escape_xml(title)}</text>",
        f"<line x1='{margin_left}' y1='{margin_top - 10}' x2='{margin_left}' y2='{actual_height - margin_bottom + 5}' stroke='#444' stroke-width='1'/>",
    ]
    palette = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#17becf"]
    for idx, (label, value) in enumerate(zip(labels, values)):
        y = margin_top + idx * (bar_height + bar_gap)
        bar_w = (value / max_value) * plot_width
        color = palette[idx % len(palette)]
        svg_lines.append(f"<text x='10' y='{y + bar_height - 4}' class='label'>{escape_xml(label)}</text>")
        svg_lines.append(f"<rect x='{margin_left}' y='{y}' width='{bar_w:.2f}' height='{bar_height}' fill='{color}' opacity='0.85'/>")
        svg_lines.append(f"<text x='{margin_left + bar_w + 8:.2f}' y='{y + bar_height - 4}' class='value'>{value:.4f}</text>")
    svg_lines.append("</svg>")
    path.write_text("\n".join(svg_lines) + "\n", encoding="utf-8")


def generate_scatter_svg(
    path: Path,
    title: str,
    rows: Sequence[Dict[str, Any]],
    x_key: str,
    y_key: str,
    system_key: str = "system",
    width: int = 800,
    height: int = 500,
) -> None:
    points = []
    for row in rows:
        x = parse_float(row.get(x_key))
        y = parse_float(row.get(y_key))
        if x is None or y is None:
            continue
        points.append((x, y, normalize_text(row.get(system_key)) or "system"))
    if not points:
        path.write_text("<svg xmlns='http://www.w3.org/2000/svg'></svg>\n", encoding="utf-8")
        return
    min_x = min(x for x, _, _ in points)
    max_x = max(x for x, _, _ in points)
    min_y = min(y for _, y, _ in points)
    max_y = max(y for _, y, _ in points)
    if min_x == max_x:
        max_x = min_x + 1.0
    if min_y == max_y:
        max_y = min_y + 1.0
    left = 70
    right = 20
    top = 50
    bottom = 60
    plot_w = width - left - right
    plot_h = height - top - bottom
    palette_map = {"baseline": "#1f77b4", "structured": "#d62728"}
    svg = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' viewBox='0 0 {width} {height}'>",
        "<style>",
        "text { font-family: Arial, sans-serif; fill: #222; }",
        ".title { font-size: 20px; font-weight: bold; }",
        ".axis { font-size: 12px; }",
        "</style>",
        f"<text x='20' y='28' class='title'>{escape_xml(title)}</text>",
        f"<line x1='{left}' y1='{top + plot_h}' x2='{left + plot_w}' y2='{top + plot_h}' stroke='#444' stroke-width='1'/>",
        f"<line x1='{left}' y1='{top}' x2='{left}' y2='{top + plot_h}' stroke='#444' stroke-width='1'/>",
        f"<text x='{left + plot_w / 2:.1f}' y='{height - 18}' class='axis'>{escape_xml(x_key)}</text>",
        f"<text x='10' y='{top + plot_h / 2:.1f}' class='axis' transform='rotate(-90, 10, {top + plot_h / 2:.1f})'>{escape_xml(y_key)}</text>",
    ]
    for x, y, system in points:
        px = left + ((x - min_x) / (max_x - min_x)) * plot_w
        py = top + plot_h - ((y - min_y) / (max_y - min_y)) * plot_h
        color = palette_map.get(system, "#555555")
        svg.append(f"<circle cx='{px:.2f}' cy='{py:.2f}' r='5' fill='{color}' opacity='0.8'/>")
    svg.append("</svg>")
    path.write_text("\n".join(svg) + "\n", encoding="utf-8")


def escape_xml(text: str) -> str:
    return (
        normalize_text(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def build_retrieval_texts_baseline(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[str]]:
    result: Dict[str, List[str]] = defaultdict(list)
    for row in rows:
        query = row.get("query", {})
        query_id = normalize_text(query.get("record_id"))
        for item in row.get("top_retrieved", []) or []:
            bits = [
                normalize_text(item.get("record_id")),
                normalize_text(item.get("outcome_summary")),
                normalize_text(item.get("failure_mode_hint")),
                normalize_text(item.get("target_name")),
                normalize_text(item.get("metadata")),
            ]
            result[query_id].append(" ; ".join(bit for bit in bits if bit))
    return result


def build_retrieval_texts_structured(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[str]]:
    result: Dict[str, List[str]] = defaultdict(list)
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[normalize_text(row.get("query_record_id"))].append(row)
    for query_id, query_rows in grouped.items():
        query_rows = sorted(query_rows, key=lambda row: parse_float(row.get("final_rank")) or 10**9)
        for row in query_rows:
            seed = row.get("seed") or {}
            bits = [
                normalize_text(seed.get("record_id")),
                normalize_text(seed.get("failure_mode")),
                normalize_text(seed.get("outcome")),
                normalize_text(seed.get("causal_guess")),
                normalize_text(seed.get("metadata")),
                normalize_text(seed.get("reactivation_conditions")),
            ]
            result[query_id].append(" ; ".join(bit for bit in bits if bit))
    return result


def prepare_system_rows(
    system_name: str,
    hypothesis_rows: Sequence[Dict[str, Any]],
    pair_index: Dict[str, Any],
    retrieval_eval_by_query: Dict[str, Dict[str, Any]],
    retrieval_texts_by_query: Dict[str, List[str]],
    peer_hypotheses_by_query: Dict[str, List[str]],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for row in hypothesis_rows:
        query_id = normalize_text(row.get("query_record_id"))
        statement = normalize_text(row.get("statement"))
        rationale = normalize_text(row.get("rationale"))
        candidate_rows = pair_index["by_query"].get(query_id, [])
        utility = score_hypothesis_against_pairs(statement, candidate_rows)
        novelty = novelty_score(statement, retrieval_texts_by_query.get(query_id, []), peer_hypotheses_by_query.get(query_id, []))
        retrieval_metrics = retrieval_eval_by_query.get(query_id, {})
        budget_text = " ".join(
            [
                statement,
                rationale,
                normalize_text(row.get("retrieved_record_ids")),
                normalize_text(row.get("retrieved_scores")),
            ]
        )
        budget_tokens = approx_token_count(budget_text)
        utility_per_1k = (utility["utility_proxy"] * 1000.0 / budget_tokens) if budget_tokens > 0 else None
        retrieval_per_1k = (
            (parse_float(retrieval_metrics.get("retrieval_mean_proxy_utility_at_k")) or 0.0) * 1000.0 / budget_tokens
            if budget_tokens > 0
            else None
        )
        rows.append(
            {
                "system": system_name,
                "query_record_id": query_id,
                "hypothesis_id": row.get("hypothesis_id"),
                "statement": statement,
                "rationale": rationale,
                "utility_proxy": utility["utility_proxy"],
                "best_candidate_record_id": utility["best_candidate_record_id"],
                "best_overlap": utility["best_overlap"],
                "weighted_overlap": utility["weighted_overlap"],
                "novelty_proxy": novelty["novelty_proxy"],
                "max_retrieval_similarity": novelty["max_retrieval_similarity"],
                "max_peer_similarity": novelty["max_peer_similarity"],
                "budget_tokens": budget_tokens,
                "utility_per_1k_tokens": utility_per_1k,
                "retrieval_proxy_per_1k_tokens": retrieval_per_1k,
                **retrieval_metrics,
            }
        )
    return rows


def create_ablation_configs(seed_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    all_fields = sorted({key for row in seed_rows for key in row.keys()})
    preferred_fields = [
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
    include_all = [field for field in preferred_fields if field in all_fields]
    if not include_all:
        include_all = [field for field in all_fields if field not in {"memory_id", "record_id", "split"}]
    configs = [{"ablation": "full_structured", "include_fields": include_all}]
    removable = ["setup", "failure_mode", "outcome", "causal_guess", "reactivation_conditions", "metadata", "uncertainty"]
    for field in removable:
        if field in include_all:
            configs.append(
                {
                    "ablation": f"drop_{field}",
                    "include_fields": [item for item in include_all if item != field],
                }
            )
    for only_field in ["setup", "metadata", "outcome", "causal_guess"]:
        if only_field in include_all:
            configs.append({"ablation": f"{only_field}_only", "include_fields": [only_field]})
    return configs


def evaluate_ablation_configs(
    seed_rows: Sequence[Dict[str, Any]],
    test_rows: Sequence[Dict[str, Any]],
    pair_index: Dict[str, Any],
    top_k: int = 5,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    configs = create_ablation_configs(seed_rows)
    per_query_rows: List[Dict[str, Any]] = []
    summary_rows: List[Dict[str, Any]] = []
    test_queries = {}
    for row in test_rows:
        query_id = normalize_text(row.get("record_id"))
        test_queries[query_id] = row
    for config in configs:
        safe_print(f"[ablation] evaluating {config['ablation']} with fields={config['include_fields']}")
        docs = []
        ids = []
        doc_rows = []
        for seed in seed_rows:
            doc_text = build_seed_text(seed, config["include_fields"])
            if not doc_text.strip():
                continue
            docs.append(doc_text)
            ids.append(normalize_text(seed.get("record_id")))
            doc_rows.append(seed)
        index = BM25Index(docs, ids, doc_rows)
        query_metrics: List[Dict[str, Any]] = []
        for query_id, row in test_queries.items():
            query_text = structured_query_text_from_test_row(row)
            ranked = index.score(query_text, top_k=top_k)
            ranked_ids = [doc_id for doc_id, _, _ in ranked]
            metrics = evaluate_ranked_candidates(query_id, ranked_ids, pair_index, candidate_limit=top_k)
            metrics["ablation"] = config["ablation"]
            metrics["fields_used"] = ",".join(config["include_fields"])
            query_metrics.append(metrics)
            per_query_rows.append(metrics)
        summary = summarize_system_rows(config["ablation"], query_metrics)
        summary["fields_used"] = ",".join(config["include_fields"])
        summary_rows.append(summary)
    return summary_rows, per_query_rows


def maybe_extract_research_seed(
    baseline_summary: Dict[str, Any],
    structured_summary: Dict[str, Any],
    ablation_summary_rows: Sequence[Dict[str, Any]],
    output_paths: Dict[str, str],
) -> Optional[Dict[str, Any]]:
    base_retrieval = parse_float(baseline_summary.get("retrieval_ndcg_proxy_at_k_mean")) or 0.0
    struct_retrieval = parse_float(structured_summary.get("retrieval_ndcg_proxy_at_k_mean")) or 0.0
    base_utility = parse_float(baseline_summary.get("utility_proxy_mean")) or 0.0
    struct_utility = parse_float(structured_summary.get("utility_proxy_mean")) or 0.0
    best_ablation = None
    worst_ablation = None
    if ablation_summary_rows:
        best_ablation = max(ablation_summary_rows, key=lambda row: parse_float(row.get("retrieval_ndcg_proxy_at_k_mean")) or -1.0)
        worst_ablation = min(ablation_summary_rows, key=lambda row: parse_float(row.get("retrieval_ndcg_proxy_at_k_mean")) or 10.0)
    surprising = False
    summary = ""
    trigger: Dict[str, Any] = {}
    tags: List[str] = []
    if struct_retrieval + 1e-12 < base_retrieval and struct_utility + 1e-12 >= base_utility:
        surprising = True
        summary = "Structured memory improved downstream hypothesis utility despite lower retrieval relevance than the lexical baseline, suggesting abstraction may help generation even when ranked evidence looks weaker."
        trigger = {
            "baseline_retrieval_ndcg_proxy_at_k": base_retrieval,
            "structured_retrieval_ndcg_proxy_at_k": struct_retrieval,
            "baseline_utility_proxy": base_utility,
            "structured_utility_proxy": struct_utility,
        }
        tags = ["negative-result", "retrieval-generation-mismatch", "structured-memory"]
    elif best_ablation and worst_ablation:
        best_name = normalize_text(best_ablation.get("system"))
        worst_name = normalize_text(worst_ablation.get("system"))
        best_score = parse_float(best_ablation.get("retrieval_ndcg_proxy_at_k_mean")) or 0.0
        worst_score = parse_float(worst_ablation.get("retrieval_ndcg_proxy_at_k_mean")) or 0.0
        if best_name.endswith("_only") and best_score > struct_retrieval + 1e-6:
            surprising = True
            summary = "A single structured field outperformed the full structured representation for retrieval quality, suggesting the extra fields may be diluting the useful signal."
            trigger = {
                "full_structured_retrieval_ndcg_proxy_at_k": struct_retrieval,
                "best_single_field_ablation": best_name,
                "best_single_field_score": best_score,
                "worst_ablation": worst_name,
                "worst_ablation_score": worst_score,
            }
            tags = ["broken-assumption", "field-ablation", "representation-dilution"]
    if not surprising:
        return None
    return {
        "title": "Structured memory exposes a non-obvious tradeoff",
        "summary": summary,
        "seed_type": "negative_result",
        "trigger": trigger,
        "follow_up_questions": [
            "Does reranking recover the same pattern across other datasets or only this ESOL setting?",
            "Which field interactions are helpful versus distractive for generation and retrieval separately?",
            "Would a field-aware query encoder beat concatenated lexical representations?",
        ],
        "tags": tags,
        "confidence": 0.73,
        "evidence_paths": sorted(output_paths.values()),
    }


def main() -> int:
    script_path = Path(__file__).resolve()
    paths = infer_paths(script_path)
    out_dir = paths["task_dir"]
    safe_print("[load] resolving upstream artifacts")

    baseline_hyp_path = first_existing([paths["task_03_dir"] / "baseline_hypotheses.jsonl"])
    baseline_retrieval_path = first_existing([paths["task_03_dir"] / "baseline_retrieved_failures.jsonl"])
    structured_hyp_path = first_existing([paths["task_05_dir"] / "structured_memory_hypotheses.jsonl"])
    structured_retrieval_path = first_existing([paths["task_05_dir"] / "retrieved_structured_seeds.jsonl"])
    traces_path = first_existing([paths["task_05_dir"] / "per_query_generation_traces.jsonl"])
    structured_seed_bank_path = first_existing([paths["task_02_dir"] / "structured_failure_seed_bank.jsonl"])
    test_pairs_path = first_existing([paths["task_04_dir"] / "test_pairs.jsonl"])
    test_csv_path = first_existing([paths["task_01_dir"] / "splits" / "test.csv"])

    required = {
        "baseline_hypotheses": baseline_hyp_path,
        "baseline_retrieval": baseline_retrieval_path,
        "structured_hypotheses": structured_hyp_path,
        "structured_retrieval": structured_retrieval_path,
        "traces": traces_path,
        "structured_seed_bank": structured_seed_bank_path,
        "test_pairs": test_pairs_path,
        "test_csv": test_csv_path,
    }
    missing = [name for name, path in required.items() if path is None]
    if missing:
        raise FileNotFoundError(f"Missing required inputs: {missing}")

    baseline_hypotheses = load_jsonl(baseline_hyp_path)
    baseline_retrieval = load_jsonl(baseline_retrieval_path)
    structured_hypotheses = load_jsonl(structured_hyp_path)
    structured_retrieval = load_jsonl(structured_retrieval_path)
    traces = load_jsonl(traces_path)
    structured_seeds = load_jsonl(structured_seed_bank_path)
    test_pairs = load_jsonl(test_pairs_path)
    test_rows, test_csv_columns = load_csv_rows(test_csv_path)
    safe_print(f"[load] baseline hypotheses={len(baseline_hypotheses)} structured hypotheses={len(structured_hypotheses)}")
    safe_print(f"[load] test pairs={len(test_pairs)} structured seeds={len(structured_seeds)}")

    schema_summary = {
        "baseline_hypotheses": inspect_schema_rows(baseline_hypotheses),
        "baseline_retrieval": inspect_schema_rows(baseline_retrieval),
        "structured_hypotheses": inspect_schema_rows(structured_hypotheses),
        "structured_retrieval": inspect_schema_rows(structured_retrieval),
        "traces": inspect_schema_rows(traces),
        "structured_seed_bank": inspect_schema_rows(structured_seeds),
        "test_pairs": inspect_schema_rows(test_pairs),
        "test_csv": {
            "columns": test_csv_columns,
            "metric_columns": discover_prefixed_columns(test_csv_columns),
            "row_count": len(test_rows),
        },
    }

    pair_index = build_pair_indices(test_pairs)
    baseline_retrieval_eval_by_query: Dict[str, Dict[str, Any]] = {}
    for row in baseline_retrieval:
        query = row.get("query") or {}
        query_id = normalize_text(query.get("record_id"))
        ranked_ids = [normalize_text(item.get("record_id")) for item in (row.get("top_retrieved") or [])]
        baseline_retrieval_eval_by_query[query_id] = evaluate_ranked_candidates(query_id, ranked_ids, pair_index, candidate_limit=5)

    structured_retrieval_grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in structured_retrieval:
        structured_retrieval_grouped[normalize_text(row.get("query_record_id"))].append(row)
    structured_retrieval_eval_by_query: Dict[str, Dict[str, Any]] = {}
    for query_id, rows in structured_retrieval_grouped.items():
        rows = sorted(rows, key=lambda item: parse_float(item.get("final_rank")) or 10**9)
        ranked_ids = [normalize_text((row.get("seed") or {}).get("record_id")) for row in rows]
        metrics = evaluate_ranked_candidates(query_id, ranked_ids, pair_index, candidate_limit=5)
        rerank_scores = [parse_float(row.get("rerank_score")) for row in rows]
        retrieval_scores = [parse_float(row.get("retrieval_score")) for row in rows]
        metrics["mean_rerank_score"] = mean_safe(rerank_scores)
        metrics["mean_retrieval_score"] = mean_safe(retrieval_scores)
        structured_retrieval_eval_by_query[query_id] = metrics

    baseline_peer_hypotheses: Dict[str, List[str]] = defaultdict(list)
    for row in baseline_hypotheses:
        baseline_peer_hypotheses[normalize_text(row.get("query_record_id"))].append(normalize_text(row.get("statement")))
    structured_peer_hypotheses: Dict[str, List[str]] = defaultdict(list)
    for row in structured_hypotheses:
        structured_peer_hypotheses[normalize_text(row.get("query_record_id"))].append(normalize_text(row.get("statement")))

    baseline_retrieval_texts = build_retrieval_texts_baseline(baseline_retrieval)
    structured_retrieval_texts = build_retrieval_texts_structured(structured_retrieval)

    safe_print("[score] computing system-level hypothesis and retrieval metrics")
    baseline_rows = prepare_system_rows(
        "baseline",
        baseline_hypotheses,
        pair_index,
        baseline_retrieval_eval_by_query,
        baseline_retrieval_texts,
        baseline_peer_hypotheses,
    )
    structured_rows = prepare_system_rows(
        "structured",
        structured_hypotheses,
        pair_index,
        structured_retrieval_eval_by_query,
        structured_retrieval_texts,
        structured_peer_hypotheses,
    )

    baseline_summary = summarize_system_rows("baseline", baseline_rows)
    structured_summary = summarize_system_rows("structured", structured_rows)

    common_queries = sorted(
        set(normalize_text(row.get("query_record_id")) for row in baseline_rows)
        & set(normalize_text(row.get("query_record_id")) for row in structured_rows)
    )
    per_query_system_summary: List[Dict[str, Any]] = []
    for query_id in common_queries:
        base_query_rows = [row for row in baseline_rows if normalize_text(row.get("query_record_id")) == query_id]
        struct_query_rows = [row for row in structured_rows if normalize_text(row.get("query_record_id")) == query_id]
        base_best_utility = max([parse_float(row.get("utility_proxy")) or 0.0 for row in base_query_rows] or [0.0])
        struct_best_utility = max([parse_float(row.get("utility_proxy")) or 0.0 for row in struct_query_rows] or [0.0])
        base_best_novelty = max([parse_float(row.get("novelty_proxy")) or 0.0 for row in base_query_rows] or [0.0])
        struct_best_novelty = max([parse_float(row.get("novelty_proxy")) or 0.0 for row in struct_query_rows] or [0.0])
        row = {
            "query_record_id": query_id,
            "baseline_best_utility": base_best_utility,
            "structured_best_utility": struct_best_utility,
            "delta_best_utility": struct_best_utility - base_best_utility,
            "baseline_best_novelty": base_best_novelty,
            "structured_best_novelty": struct_best_novelty,
            "delta_best_novelty": struct_best_novelty - base_best_novelty,
            "baseline_retrieval_ndcg_proxy_at_k": parse_float(baseline_retrieval_eval_by_query.get(query_id, {}).get("retrieval_ndcg_proxy_at_k")) or 0.0,
            "structured_retrieval_ndcg_proxy_at_k": parse_float(structured_retrieval_eval_by_query.get(query_id, {}).get("retrieval_ndcg_proxy_at_k")) or 0.0,
        }
        per_query_system_summary.append(row)

    safe_print("[ablation] running structured-field ablations")
    ablation_summary_rows, ablation_per_query_rows = evaluate_ablation_configs(structured_seeds, test_rows, pair_index, top_k=5)

    metric_summary_rows = [baseline_summary, structured_summary]
    comparison_row = {
        "system": "structured_minus_baseline",
        "query_count": len(common_queries),
        "hypothesis_count": len(structured_rows) - len(baseline_rows),
    }
    for key in set(baseline_summary.keys()) | set(structured_summary.keys()):
        if key in {"system", "query_count", "hypothesis_count"}:
            continue
        base_val = parse_float(baseline_summary.get(key))
        struct_val = parse_float(structured_summary.get(key))
        if base_val is not None and struct_val is not None:
            comparison_row[key] = struct_val - base_val
    metric_summary_rows.append(comparison_row)

    output_paths = {
        "metric_summary_csv": str(out_dir / "metric_summary.csv"),
        "system_hypothesis_metrics_csv": str(out_dir / "system_hypothesis_metrics.csv"),
        "per_query_system_comparison_csv": str(out_dir / "per_query_system_comparison.csv"),
        "ablation_summary_csv": str(out_dir / "ablation_results.csv"),
        "ablation_per_query_csv": str(out_dir / "ablation_per_query.csv"),
        "report_table_systems_csv": str(out_dir / "report_table_systems.csv"),
        "report_table_ablations_csv": str(out_dir / "report_table_ablations.csv"),
        "figure_system_metrics_svg": str(out_dir / "figure_system_metrics.svg"),
        "figure_budget_vs_utility_svg": str(out_dir / "figure_budget_vs_utility.svg"),
        "figure_ablations_svg": str(out_dir / "figure_ablations.svg"),
    }

    safe_print("[write] saving tables and figures")
    write_csv(out_dir / "metric_summary.csv", metric_summary_rows)
    write_csv(out_dir / "system_hypothesis_metrics.csv", baseline_rows + structured_rows)
    write_csv(out_dir / "per_query_system_comparison.csv", per_query_system_summary)
    write_csv(out_dir / "ablation_results.csv", ablation_summary_rows)
    write_csv(out_dir / "ablation_per_query.csv", ablation_per_query_rows)

    report_table_systems = []
    for row in metric_summary_rows[:2]:
        report_table_systems.append(
            {
                "system": row["system"],
                "utility_proxy_mean": row.get("utility_proxy_mean"),
                "novelty_proxy_mean": row.get("novelty_proxy_mean"),
                "retrieval_ndcg_proxy_at_k_mean": row.get("retrieval_ndcg_proxy_at_k_mean"),
                "retrieval_mrr_mean": row.get("retrieval_mrr_mean"),
                "utility_per_1k_tokens_mean": row.get("utility_per_1k_tokens_mean"),
            }
        )
    report_table_ablations = sorted(
        [
            {
                "ablation": row.get("system"),
                "fields_used": row.get("fields_used"),
                "retrieval_ndcg_proxy_at_k_mean": row.get("retrieval_ndcg_proxy_at_k_mean"),
                "retrieval_mrr_mean": row.get("retrieval_mrr_mean"),
                "retrieval_top1_proxy_utility_mean": row.get("retrieval_top1_proxy_utility_mean"),
            }
            for row in ablation_summary_rows
        ],
        key=lambda row: parse_float(row.get("retrieval_ndcg_proxy_at_k_mean")) or -1.0,
        reverse=True,
    )
    write_csv(out_dir / "report_table_systems.csv", report_table_systems)
    write_csv(out_dir / "report_table_ablations.csv", report_table_ablations)

    generate_bar_svg(
        out_dir / "figure_system_metrics.svg",
        "System Comparison: Utility",
        [
            {"label": "baseline", "value": baseline_summary.get("utility_proxy_mean")},
            {"label": "structured", "value": structured_summary.get("utility_proxy_mean")},
            {"label": "baseline retrieval", "value": baseline_summary.get("retrieval_ndcg_proxy_at_k_mean")},
            {"label": "structured retrieval", "value": structured_summary.get("retrieval_ndcg_proxy_at_k_mean")},
        ],
        label_key="label",
        value_key="value",
    )
    generate_scatter_svg(
        out_dir / "figure_budget_vs_utility.svg",
        "Budget Efficiency by Hypothesis",
        baseline_rows + structured_rows,
        x_key="budget_tokens",
        y_key="utility_proxy",
        system_key="system",
    )
    generate_bar_svg(
        out_dir / "figure_ablations.svg",
        "Structured Field Ablations: Retrieval NDCG@5",
        [
            {"label": row.get("system"), "value": row.get("retrieval_ndcg_proxy_at_k_mean")}
            for row in sorted(
                ablation_summary_rows,
                key=lambda item: parse_float(item.get("retrieval_ndcg_proxy_at_k_mean")) or -1.0,
                reverse=True,
            )
        ],
        label_key="label",
        value_key="value",
        height=max(420, 70 + 38 * len(ablation_summary_rows)),
    )

    research_seed = maybe_extract_research_seed(
        baseline_summary=baseline_summary,
        structured_summary=structured_summary,
        ablation_summary_rows=ablation_summary_rows,
        output_paths=output_paths,
    )
    if research_seed is not None:
        write_json(out_dir / "research_seed.json", research_seed)
        output_paths["research_seed_json"] = str(out_dir / "research_seed.json")

    results = {
        "status": "ok",
        "task": "final_metrics_and_ablation_analysis",
        "inputs": {name: str(path) for name, path in required.items()},
        "schema_summary": schema_summary,
        "system_summaries": {
            "baseline": baseline_summary,
            "structured": structured_summary,
            "structured_minus_baseline": comparison_row,
        },
        "ablation_summary_top": report_table_ablations[:5],
        "counts": {
            "baseline_hypothesis_rows": len(baseline_rows),
            "structured_hypothesis_rows": len(structured_rows),
            "common_query_count": len(common_queries),
            "test_pair_count": len(test_pairs),
            "structured_seed_count": len(structured_seeds),
            "ablation_count": len(ablation_summary_rows),
        },
        "outputs": output_paths,
        "research_seed": research_seed,
    }
    write_json(out_dir / "results.json", results)
    safe_print("[done] analysis complete")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise