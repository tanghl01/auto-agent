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
import pickle
import re
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


PRINT_ENABLED = True
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_.:#=+\-]+")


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
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_no}: {exc}") from exc
            if isinstance(parsed, dict):
                rows.append(parsed)
    return rows


def load_csv_schema(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        row_count = sum(1 for _ in reader)
    return {
        "path": str(path),
        "rows": row_count,
        "columns": fieldnames,
        "metric_columns": discover_prefixed_columns(fieldnames, ("risk_at_cov_", "coverage_", "threshold_", "delta_")),
    }


def discover_prefixed_columns(columns: Sequence[str], prefixes: Sequence[str]) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for prefix in prefixes:
        matches = sorted([column for column in columns if column.startswith(prefix)])
        if matches:
            found[prefix] = matches
    return found


def infer_paths(script_path: Path) -> Dict[str, Path]:
    task_dir = script_path.resolve().parent
    exp_dir = task_dir.parent
    return {
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "task_02_dir": exp_dir / "task_02",
        "task_03_dir": exp_dir / "task_03",
        "task_04_dir": exp_dir / "task_04",
    }


def normalize_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "" or stripped.lower() in {"nan", "none", "null"}:
            return None
        return stripped
    return value


def parse_float(value: Any) -> Optional[float]:
    value = normalize_value(value)
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except Exception:
        return None


def parse_metadata(value: Any) -> Dict[str, Any]:
    value = normalize_value(value)
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    text = str(value).strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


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


def tokenize(text: str) -> List[str]:
    return [token.lower() for token in TOKEN_PATTERN.findall(text)]


def token_set(text: str) -> set:
    return set(tokenize(text))


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def severity_gap(target_value: Optional[float], threshold_value: Optional[float], threshold_rule: Any) -> Optional[float]:
    if target_value is None or threshold_value is None:
        return None
    rule = normalize_text(threshold_rule).lower()
    if "below" in rule:
        return threshold_value - target_value
    if "above" in rule:
        return target_value - threshold_value
    return abs(target_value - threshold_value)


def build_structured_text(record: Dict[str, Any]) -> str:
    metadata = parse_metadata(record.get("metadata"))
    parts = [
        f"record_id={normalize_text(record.get('record_id'))}",
        f"memory_id={normalize_text(record.get('memory_id'))}",
        f"dataset={normalize_text(record.get('source_dataset'))}",
        f"domain={normalize_text(record.get('domain'))}",
        f"task_type={normalize_text(record.get('task_type'))}",
        f"setup={normalize_text(record.get('setup'))}",
        f"failure_mode={normalize_text(record.get('failure_mode'))}",
        f"causal_guess={normalize_text(record.get('causal_guess'))}",
        f"outcome={normalize_text(record.get('outcome'))}",
        f"reactivation_conditions={normalize_text(record.get('reactivation_conditions'))}",
        f"target_name={normalize_text(record.get('target_name'))}",
        f"target_value={normalize_text(record.get('target_value'))}",
        f"threshold_rule={normalize_text(record.get('threshold_rule'))}",
        f"threshold_value={normalize_text(record.get('threshold_value'))}",
        f"metadata={normalize_text(metadata)}",
    ]
    return " ; ".join(part for part in parts if not part.endswith("="))


def enrich_seed(seed: Dict[str, Any]) -> Dict[str, Any]:
    enriched = dict(seed)
    enriched["metadata"] = parse_metadata(seed.get("metadata"))
    enriched["text"] = build_structured_text(enriched)
    enriched["token_set"] = token_set(enriched["text"])
    enriched["target_value_num"] = parse_float(enriched.get("target_value"))
    enriched["threshold_value_num"] = parse_float(enriched.get("threshold_value"))
    enriched["severity_gap"] = severity_gap(
        enriched.get("target_value_num"),
        enriched.get("threshold_value_num"),
        enriched.get("threshold_rule"),
    )
    enriched["metadata_pair_set"] = {
        f"{str(k).strip().lower()}={normalize_text(v).lower()}"
        for k, v in sorted(enriched["metadata"].items(), key=lambda item: str(item[0]))
        if normalize_text(v)
    }
    return enriched


def build_query_from_baseline_prompt(prompt_row: Dict[str, Any]) -> Dict[str, Any]:
    prompt_value = prompt_row.get("prompt")
    prompt_text = prompt_value if isinstance(prompt_value, str) else normalize_text(prompt_value)
    marker = "Query task:\n"
    start = prompt_text.find(marker)
    if start < 0:
        raise ValueError(f"Missing query task block for {prompt_row.get('query_record_id')}")
    start += len(marker)
    end = prompt_text.find("\n\nRetrieved failures:\n", start)
    if end < 0:
        raise ValueError(f"Missing retrieved failures block for {prompt_row.get('query_record_id')}")
    query_json = prompt_text[start:end]
    parsed = json.loads(query_json)
    if not isinstance(parsed, dict):
        raise ValueError(f"Query task block is not an object for {prompt_row.get('query_record_id')}")
    parsed["record_id"] = parsed.get("record_id") or prompt_row.get("query_record_id")
    return parsed


class RetrievalIndex:
    def __init__(self, rows: Sequence[Dict[str, Any]]):
        self.rows = list(rows)
        self.idf: Dict[str, float] = {}
        self.doc_vectors: List[Dict[str, float]] = []
        self.doc_norms: List[float] = []

    @staticmethod
    def vector_norm(vector: Dict[str, float]) -> float:
        return math.sqrt(sum(value * value for value in vector.values()))

    def fit(self) -> None:
        tokenized_docs: List[List[str]] = []
        doc_freq = Counter()
        for row in self.rows:
            tokens = tokenize(row["text"])
            tokenized_docs.append(tokens)
            doc_freq.update(set(tokens))
        total_docs = max(len(tokenized_docs), 1)
        self.idf = {token: math.log((1.0 + total_docs) / (1.0 + freq)) + 1.0 for token, freq in doc_freq.items()}
        self.doc_vectors = []
        self.doc_norms = []
        for tokens in tokenized_docs:
            counts = Counter(tokens)
            vector = {token: count * self.idf.get(token, 1.0) for token, count in counts.items()}
            self.doc_vectors.append(vector)
            self.doc_norms.append(self.vector_norm(vector))

    def transform_query(self, text: str) -> Tuple[Dict[str, float], float]:
        counts = Counter(tokenize(text))
        vector = {token: count * self.idf.get(token, math.log(1.0 + len(self.rows) + 1.0)) for token, count in counts.items()}
        return vector, self.vector_norm(vector)

    @staticmethod
    def cosine_similarity(a: Dict[str, float], a_norm: float, b: Dict[str, float], b_norm: float) -> float:
        if a_norm <= 0.0 or b_norm <= 0.0:
            return 0.0
        if len(a) > len(b):
            a, b = b, a
        dot = 0.0
        for token, value in a.items():
            dot += value * b.get(token, 0.0)
        return dot / (a_norm * b_norm)

    def search(self, text: str, top_k: int = 20, exclude_record_id: Optional[str] = None) -> List[Dict[str, Any]]:
        query_vector, query_norm = self.transform_query(text)
        scored: List[Tuple[float, Dict[str, Any]]] = []
        for row, vector, norm in zip(self.rows, self.doc_vectors, self.doc_norms):
            if exclude_record_id and row.get("record_id") == exclude_record_id:
                continue
            score = self.cosine_similarity(query_vector, query_norm, vector, norm)
            scored.append((score, row))
        scored.sort(key=lambda item: item[0], reverse=True)
        results: List[Dict[str, Any]] = []
        for rank, (score, row) in enumerate(scored[:top_k], start=1):
            enriched = dict(row)
            enriched["retrieval_score"] = float(score)
            enriched["retrieval_rank"] = rank
            results.append(enriched)
        return results


class LearnedReranker:
    def __init__(self) -> None:
        self.is_fitted = False
        self.training_summary: Dict[str, Any] = {}
        self.weights: Dict[str, float] = {}

    def build_features(self, query: Dict[str, Any], candidate: Dict[str, Any], baseline_score: float) -> Dict[str, float]:
        query_metadata = parse_metadata(query.get("metadata"))
        candidate_metadata = parse_metadata(candidate.get("metadata"))
        query_tokens = token_set(build_query_text(query))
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
        query_gap = severity_gap(parse_float(query.get("target_value")), parse_float(query.get("threshold_value")), query.get("threshold_rule"))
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
            normalized_key = re.sub(r"[^a-z0-9]+", "_", str(key).strip().lower()).strip("_")
            if normalized_key:
                features[f"meta_candidate_{normalized_key}"] = float(numeric)
        for key, value in sorted(query_metadata.items(), key=lambda item: str(item[0])):
            numeric = parse_float(value)
            if numeric is None:
                continue
            normalized_key = re.sub(r"[^a-z0-9]+", "_", str(key).strip().lower()).strip("_")
            if normalized_key:
                features[f"meta_query_{normalized_key}"] = float(numeric)
        return features

    def fit(self, pair_rows: Sequence[Dict[str, Any]], candidate_lookup: Dict[str, Dict[str, Any]]) -> None:
        if not pair_rows:
            self.training_summary = {"status": "skipped", "reason": "no_pair_rows"}
            return
        feature_dicts: List[Dict[str, float]] = []
        labels: List[float] = []
        skipped = 0
        for row in pair_rows:
            candidate = candidate_lookup.get(normalize_text(row.get("candidate_record_id")))
            if candidate is None:
                skipped += 1
                continue
            query = extract_query_from_pair_row(row)
            feature_dicts.append(self.build_features(query, candidate, parse_float(row.get("baseline_score")) or 0.0))
            labels.append(parse_float(row.get("labels")) or 0.0)
        if len(feature_dicts) < 10:
            self.training_summary = {"status": "skipped", "reason": "insufficient_pairs", "usable_rows": len(feature_dicts), "skipped_rows": skipped}
            return
        feature_names = sorted({name for feature_dict in feature_dicts for name in feature_dict})
        feature_stats: Dict[str, Dict[str, float]] = {}
        label_mean = sum(labels) / len(labels)
        label_var = sum((label - label_mean) ** 2 for label in labels)
        for name in feature_names:
            values = [feature_dict.get(name, 0.0) for feature_dict in feature_dicts]
            value_mean = sum(values) / len(values)
            value_var = sum((value - value_mean) ** 2 for value in values)
            cov = sum((value - value_mean) * (label - label_mean) for value, label in zip(values, labels))
            weight = cov / math.sqrt(value_var * label_var) if value_var > 0.0 and label_var > 0.0 else 0.0
            feature_stats[name] = {"mean": value_mean, "std": math.sqrt(value_var / len(values)) if value_var > 0.0 else 0.0, "weight": weight}
        self.weights = {name: stats["weight"] for name, stats in feature_stats.items() if abs(stats["weight"]) > 1e-9}
        preds = []
        for feature_dict in feature_dicts:
            preds.append(self._score_from_features(feature_dict))
        mae = sum(abs(pred - label) for pred, label in zip(preds, labels)) / len(labels)
        pred_mean = sum(preds) / len(preds)
        pred_var = sum((pred - pred_mean) ** 2 for pred in preds)
        corr_num = sum((pred - pred_mean) * (label - label_mean) for pred, label in zip(preds, labels))
        corr_den = math.sqrt(pred_var * label_var) if pred_var > 0.0 and label_var > 0.0 else 0.0
        corr = corr_num / corr_den if corr_den > 0.0 else 0.0
        self.is_fitted = True
        self.training_summary = {
            "status": "fitted",
            "usable_rows": len(feature_dicts),
            "skipped_rows": skipped,
            "feature_count": len(self.weights),
            "train_mae": mae,
            "train_corr": corr,
        }

    def _score_from_features(self, feature_dict: Dict[str, float]) -> float:
        if not self.weights:
            return 0.0
        score = 0.0
        for name, weight in self.weights.items():
            score += weight * feature_dict.get(name, 0.0)
        return score

    def score(self, query: Dict[str, Any], candidate: Dict[str, Any], baseline_score: float) -> Optional[float]:
        if not self.is_fitted or not self.weights:
            return None
        feature_dict = self.build_features(query, candidate, baseline_score)
        return float(self._score_from_features(feature_dict))


def extract_query_from_pair_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "record_id": row.get("query_record_id"),
        "source_dataset": row.get("source_dataset"),
        "domain": row.get("domain"),
        "task_type": row.get("task_type"),
        "target_name": row.get("target_name"),
        "target_value": row.get("target_value"),
        "threshold_rule": row.get("threshold_rule"),
        "threshold_value": row.get("threshold_value"),
        "failure_mode": row.get("failure_mode"),
        "metadata": parse_metadata_from_textish_row(row.get("query_text")),
    }


def parse_metadata_from_textish_row(text: Any) -> Dict[str, Any]:
    raw = normalize_text(text)
    marker = "metadata="
    index = raw.find(marker)
    if index < 0:
        return {}
    metadata_text = raw[index + len(marker):]
    if " ; " in metadata_text:
        metadata_text = metadata_text.split(" ; ", 1)[0]
    result: Dict[str, Any] = {}
    for item in metadata_text.split(","):
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        result[key.strip()] = value.strip()
    return result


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
        f"metadata={normalize_text(metadata)}",
    ]
    return " ; ".join(part for part in parts if not part.endswith("="))


def compact_seed(seed: Dict[str, Any], rerank_score: Optional[float]) -> Dict[str, Any]:
    compact = {
        "memory_id": seed.get("memory_id"),
        "record_id": seed.get("record_id"),
        "source_dataset": seed.get("source_dataset"),
        "domain": seed.get("domain"),
        "task_type": seed.get("task_type"),
        "failure_mode": seed.get("failure_mode"),
        "causal_guess": seed.get("causal_guess"),
        "outcome": seed.get("outcome"),
        "reactivation_conditions": seed.get("reactivation_conditions"),
        "target_name": seed.get("target_name"),
        "target_value": seed.get("target_value"),
        "threshold_rule": seed.get("threshold_rule"),
        "threshold_value": seed.get("threshold_value"),
        "metadata": seed.get("metadata"),
        "retrieval_score": seed.get("retrieval_score"),
        "rerank_score": rerank_score,
    }
    return compact


def choose_hypothesis_templates(query: Dict[str, Any], seeds: Sequence[Dict[str, Any]]) -> List[Tuple[str, str]]:
    metadata = parse_metadata(query.get("metadata"))
    target_name = normalize_text(query.get("target_name")) or "the assay"
    entity_text = normalize_text(query.get("entity_text")) or normalize_text(query.get("record_id"))
    query_gap = severity_gap(parse_float(query.get("target_value")), parse_float(query.get("threshold_value")), query.get("threshold_rule"))
    seed_weights: List[float] = []
    seed_rings: List[float] = []
    severe_count = 0
    threshold_miss_count = 0
    for seed in seeds:
        seed_metadata = parse_metadata(seed.get("metadata"))
        weight = parse_float(seed_metadata.get("Molecular Weight"))
        rings = parse_float(seed_metadata.get("Number of Rings"))
        if weight is not None:
            seed_weights.append(weight)
        if rings is not None:
            seed_rings.append(rings)
        if normalize_text(seed.get("failure_mode")).lower() == "severe_underperformance":
            severe_count += 1
        if normalize_text(seed.get("failure_mode")).lower() == "threshold_miss":
            threshold_miss_count += 1
    templates: List[Tuple[str, str]] = []
    query_weight = parse_float(metadata.get("Molecular Weight"))
    query_rings = parse_float(metadata.get("Number of Rings"))
    if query_weight is not None and (query_weight >= 280 or (seed_weights and mean(seed_weights) >= 280)):
        templates.append((
            f"For {entity_text}, test lower-molecular-weight analogs or formulation changes to improve {target_name}.",
            "Retrieved structured failures cluster around high molecular weight, pointing to transport or solvation limits rather than isolated noise.",
        ))
    if query_rings is not None and (query_rings >= 3 or (seed_rings and mean(seed_rings) >= 3.0)):
        templates.append((
            f"For {entity_text}, reduce ring complexity or add flexible/polar substituents and re-measure {target_name}.",
            "The structured neighborhood repeatedly shows multi-ring failures, which is consistent with rigidity-driven or low-solvation failure mechanisms.",
        ))
    if query_gap is not None and query_gap <= 1.5:
        templates.append((
            f"For {entity_text}, run a threshold-focused rescue study near the decision boundary with small condition changes and replicate measurements.",
            f"The query sits only {query_gap:.3f} from the decision threshold in the failure direction, so a modest intervention could plausibly flip the outcome.",
        ))
    if severe_count >= max(2, len(seeds) // 2):
        templates.append((
            f"For {entity_text}, prioritize mechanism-changing interventions rather than small tuning changes before the next {target_name} assay.",
            "Several top structured seeds are severe misses, which weakens the assumption that incremental tuning alone will rescue this case.",
        ))
    templates.append((
        f"For {entity_text}, compare its nearest structured failures by metadata and test the simplest shared modification in a small follow-up panel.",
        "The retrieved seed neighborhood provides a concrete empirical pattern that can be converted into a targeted follow-up screen.",
    ))
    if threshold_miss_count >= max(2, len(seeds) // 2):
        templates.append((
            f"For {entity_text}, focus follow-up experiments on calibration-sensitive settings where threshold-miss failures can be separated from genuinely hard failures.",
            "Many retrieved seeds are threshold misses, suggesting the local regime may be sensitive to modest calibration or assay-condition changes.",
        ))
    deduped: List[Tuple[str, str]] = []
    seen = set()
    for statement, rationale in templates:
        if statement not in seen:
            deduped.append((statement, rationale))
            seen.add(statement)
        if len(deduped) >= 3:
            break
    return deduped[:2]


def build_prompt(query: Dict[str, Any], structured_seeds: Sequence[Dict[str, Any]]) -> str:
    compact = [compact_seed(seed, seed.get("rerank_score")) for seed in structured_seeds]
    return (
        "You are generating follow-up experimental hypotheses from prior failed experiments.\n"
        "Return 2 concise candidate hypotheses as plain text bullet lines.\n"
        "Each hypothesis should propose a specific follow-up direction that could explain or rescue the observed outcome.\n"
        "Query task:\n"
        f"{json.dumps(make_jsonable(query), sort_keys=True)}\n\n"
        "Retrieved structured seeds:\n"
        f"{json.dumps(make_jsonable(compact), sort_keys=True)}\n"
    )


def parse_baseline_statements(rows: Sequence[Dict[str, Any]]) -> Dict[str, List[str]]:
    grouped: Dict[str, List[str]] = defaultdict(list)
    for row in rows:
        record_id = normalize_text(row.get("query_record_id"))
        statement = normalize_text(row.get("statement"))
        if record_id and statement:
            grouped[record_id].append(statement)
    return grouped


def distinct_from_baseline(generated: Sequence[str], baseline: Sequence[str]) -> bool:
    generated_norm = {normalize_text(item).lower() for item in generated if normalize_text(item)}
    baseline_norm = {normalize_text(item).lower() for item in baseline if normalize_text(item)}
    if not generated_norm:
        return False
    return generated_norm != baseline_norm


def summarize_retrieval_shift(structured_rows: Sequence[Dict[str, Any]], baseline_prompt_row: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    baseline_ids: List[str] = []
    if baseline_prompt_row:
        prompt_value = baseline_prompt_row.get("prompt")
        prompt = prompt_value if isinstance(prompt_value, str) else normalize_text(prompt_value)
        marker = "\n\nRetrieved failures:\n"
        index = prompt.find(marker)
        if index >= 0:
            raw = prompt[index + len(marker):]
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    for item in parsed:
                        if isinstance(item, dict):
                            baseline_ids.append(normalize_text(item.get("record_id")))
            except Exception:
                baseline_ids = []
    structured_ids = [normalize_text(row.get("record_id")) for row in structured_rows]
    overlap = sorted(set(structured_ids) & set(baseline_ids))
    return {
        "structured_ids": structured_ids,
        "baseline_ids": baseline_ids,
        "overlap_count": len(overlap),
        "overlap_ids": overlap,
    }


def maybe_build_research_seed(results_summary: Dict[str, Any], per_query: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    contradiction_queries = [
        row for row in per_query
        if row.get("query_outcome_label") == "success" and row.get("retrieved_failure_modes") and row.get("generated_hypotheses_count", 0) > 0
    ]
    if not contradiction_queries:
        return None
    example = contradiction_queries[0]
    if results_summary.get("success_query_count", 0) <= 0:
        return None
    fraction = len(contradiction_queries) / max(results_summary["success_query_count"], 1)
    if fraction < 0.25:
        return None
    return {
        "title": "Structured failure memory spills over onto success queries",
        "summary": (
            "A substantial share of success-labeled queries still retrieve failure-heavy neighborhoods and induce follow-up failure-rescue hypotheses. "
            "This suggests the structured memory can ignore outcome polarity when similarity is dominated by metadata or scaffold overlap."
        ),
        "seed_type": "broken_assumption",
        "trigger": f"{len(contradiction_queries)} of {results_summary['success_query_count']} success queries retrieved structured failures and generated rescue-style hypotheses.",
        "follow_up_questions": [
            "Should retrieval be conditioned on outcome label or desired intervention type before generation?",
            "Does polarity-aware reranking improve usefulness without reducing coverage on true failure queries?",
            "Are metadata fields overpowering outcome semantics in the current similarity function?",
        ],
        "tags": ["structured-memory", "retrieval", "outcome-polarity", "hypothesis-generation"],
        "confidence": 0.68,
        "evidence_paths": [
            "per_query_generation_traces.jsonl",
            "retrieved_structured_seeds.jsonl",
            "results.json",
        ],
    }


def main() -> int:
    script_path = Path(__file__).resolve()
    paths = infer_paths(script_path)
    task_dir = paths["task_dir"]
    results_path = task_dir / "results.json"
    retrieved_path = task_dir / "retrieved_structured_seeds.jsonl"
    traces_path = task_dir / "per_query_generation_traces.jsonl"
    hypotheses_path = task_dir / "structured_memory_hypotheses.jsonl"
    index_dump_path = task_dir / "structured_seed_retrieval_index.pkl"
    reranker_dump_path = task_dir / "reranker_model.pkl"

    try:
        safe_print("Loading artifacts...")
        structured_seed_bank_path = paths["task_02_dir"] / "structured_failure_seed_bank.jsonl"
        baseline_prompts_path = paths["task_03_dir"] / "baseline_generation_prompts_and_responses.jsonl"
        baseline_hypotheses_path = paths["task_03_dir"] / "baseline_hypotheses.jsonl"
        task04_dir = paths["task_04_dir"]

        if not structured_seed_bank_path.exists():
            raise FileNotFoundError(f"Missing structured seed bank: {structured_seed_bank_path}")
        if not baseline_prompts_path.exists():
            raise FileNotFoundError(f"Missing baseline prompts: {baseline_prompts_path}")
        if not baseline_hypotheses_path.exists():
            raise FileNotFoundError(f"Missing baseline hypotheses: {baseline_hypotheses_path}")

        structured_seed_rows = [enrich_seed(row) for row in load_jsonl(structured_seed_bank_path)]
        baseline_prompt_rows = load_jsonl(baseline_prompts_path)
        baseline_hypothesis_rows = load_jsonl(baseline_hypotheses_path)
        baseline_hypotheses_by_query = parse_baseline_statements(baseline_hypothesis_rows)
        baseline_prompt_by_query = {
            normalize_text(row.get("query_record_id")): row
            for row in baseline_prompt_rows
            if normalize_text(row.get("query_record_id"))
        }

        query_rows = [build_query_from_baseline_prompt(row) for row in baseline_prompt_rows]
        safe_print(f"Loaded {len(structured_seed_rows)} structured seeds and {len(query_rows)} test queries.")

        schema_summary = {
            "structured_seed_bank": {
                "path": str(structured_seed_bank_path),
                "rows": len(structured_seed_rows),
                "keys": sorted({key for row in structured_seed_rows[:200] for key in row.keys()}),
                "metric_columns": discover_prefixed_columns(
                    sorted({key for row in structured_seed_rows[:200] for key in row.keys()}),
                    ("risk_at_cov_", "coverage_", "threshold_", "delta_"),
                ),
            },
            "baseline_prompts": {
                "path": str(baseline_prompts_path),
                "rows": len(baseline_prompt_rows),
                "keys": sorted({key for row in baseline_prompt_rows[:200] for key in row.keys()}),
                "metric_columns": discover_prefixed_columns(
                    sorted({key for row in baseline_prompt_rows[:200] for key in row.keys()}),
                    ("risk_at_cov_", "coverage_", "threshold_", "delta_"),
                ),
            },
            "baseline_hypotheses": {
                "path": str(baseline_hypotheses_path),
                "rows": len(baseline_hypothesis_rows),
                "keys": sorted({key for row in baseline_hypothesis_rows[:200] for key in row.keys()}),
                "metric_columns": discover_prefixed_columns(
                    sorted({key for row in baseline_hypothesis_rows[:200] for key in row.keys()}),
                    ("risk_at_cov_", "coverage_", "threshold_", "delta_"),
                ),
            },
        }

        pair_rows: List[Dict[str, Any]] = []
        pair_schemas: Dict[str, Any] = {}
        for split_name in ("train", "valid", "test"):
            pair_path = task04_dir / f"{split_name}_pairs.jsonl"
            if pair_path.exists():
                rows = load_jsonl(pair_path)
                pair_rows.extend(rows)
                pair_schemas[split_name] = {
                    "path": str(pair_path),
                    "rows": len(rows),
                    "keys": sorted({key for row in rows[:200] for key in row.keys()}),
                    "metric_columns": discover_prefixed_columns(
                        sorted({key for row in rows[:200] for key in row.keys()}),
                        ("risk_at_cov_", "coverage_", "threshold_", "delta_"),
                    ),
                }
        if pair_schemas:
            schema_summary["reranker_pairs"] = pair_schemas

        retrieval_index = RetrievalIndex(structured_seed_rows)
        retrieval_index.fit()
        with index_dump_path.open("wb") as handle:
            pickle.dump({"seed_count": len(structured_seed_rows), "idf_size": len(retrieval_index.idf)}, handle)

        reranker = LearnedReranker()
        candidate_lookup = {normalize_text(row.get("record_id")): row for row in structured_seed_rows}
        if pair_rows:
            safe_print(f"Fitting lightweight reranker from {len(pair_rows)} pair rows...")
            reranker.fit(pair_rows, candidate_lookup)
        else:
            reranker.training_summary = {"status": "skipped", "reason": "no_reranker_pair_artifacts"}
        with reranker_dump_path.open("wb") as handle:
            pickle.dump({"training_summary": reranker.training_summary, "weights": reranker.weights}, handle)

        retrieved_rows: List[Dict[str, Any]] = []
        trace_rows: List[Dict[str, Any]] = []
        hypothesis_rows: List[Dict[str, Any]] = []
        per_query_metrics: List[Dict[str, Any]] = []

        safe_print("Generating structured-memory hypotheses...")
        for index, query in enumerate(query_rows, start=1):
            query_record_id = normalize_text(query.get("record_id"))
            safe_print(f"[{index}/{len(query_rows)}] {query_record_id}")
            query_text = build_query_text(query)
            initial_hits = retrieval_index.search(query_text, top_k=24, exclude_record_id=query_record_id)

            reranked_hits: List[Dict[str, Any]] = []
            for hit in initial_hits:
                rerank_score = reranker.score(query, hit, hit.get("retrieval_score", 0.0))
                combined = dict(hit)
                combined["rerank_score"] = rerank_score
                reranked_hits.append(combined)
            reranked_hits.sort(
                key=lambda row: (
                    row.get("rerank_score") if row.get("rerank_score") is not None else row.get("retrieval_score", 0.0),
                    row.get("retrieval_score", 0.0),
                ),
                reverse=True,
            )
            final_hits = reranked_hits[:5]

            for final_rank, hit in enumerate(final_hits, start=1):
                row = {
                    "query_record_id": query_record_id,
                    "query_outcome_label": normalize_text(query.get("outcome_label")).lower(),
                    "final_rank": final_rank,
                    "retrieval_rank": hit.get("retrieval_rank"),
                    "retrieval_score": hit.get("retrieval_score"),
                    "rerank_score": hit.get("rerank_score"),
                    "seed": compact_seed(hit, hit.get("rerank_score")),
                }
                retrieved_rows.append(row)

            prompt = build_prompt(query, final_hits)
            chosen = choose_hypothesis_templates(query, final_hits)
            statements = [statement for statement, _ in chosen]
            rationales = [rationale for _, rationale in chosen]
            baseline_statements = baseline_hypotheses_by_query.get(query_record_id, [])
            is_distinct = distinct_from_baseline(statements, baseline_statements)
            retrieval_shift = summarize_retrieval_shift(final_hits, baseline_prompt_by_query.get(query_record_id))

            for hyp_id, (statement, rationale) in enumerate(chosen, start=1):
                hypothesis_rows.append({
                    "query_record_id": query_record_id,
                    "hypothesis_id": hyp_id,
                    "domain": query.get("domain"),
                    "task_type": query.get("task_type"),
                    "source_dataset": query.get("source_dataset"),
                    "generator_backend": "structured_template",
                    "generator_model_name": "template-followup-v1",
                    "statement": statement,
                    "rationale": rationale,
                    "retrieved_record_ids": [normalize_text(hit.get("record_id")) for hit in final_hits],
                    "retrieved_scores": [hit.get("rerank_score") if hit.get("rerank_score") is not None else hit.get("retrieval_score") for hit in final_hits],
                })

            trace_rows.append({
                "query_record_id": query_record_id,
                "query": query,
                "query_text": query_text,
                "prompt": prompt,
                "baseline_hypotheses": baseline_statements,
                "generated_hypotheses": statements,
                "generated_rationales": rationales,
                "retrieval_shift": retrieval_shift,
                "selected_structured_seeds": [compact_seed(hit, hit.get("rerank_score")) for hit in final_hits],
                "reranker_used": reranker.is_fitted,
                "distinct_from_baseline": is_distinct,
            })
            per_query_metrics.append({
                "query_record_id": query_record_id,
                "query_outcome_label": normalize_text(query.get("outcome_label")).lower(),
                "generated_hypotheses_count": len(statements),
                "distinct_from_baseline": is_distinct,
                "retrieved_failure_modes": [normalize_text(hit.get("failure_mode")).lower() for hit in final_hits],
                "retrieval_overlap_with_baseline": retrieval_shift["overlap_count"],
            })

        write_jsonl(retrieved_path, retrieved_rows)
        write_jsonl(traces_path, trace_rows)
        write_jsonl(hypotheses_path, hypothesis_rows)

        distinct_query_count = sum(1 for row in per_query_metrics if row["distinct_from_baseline"])
        success_query_count = sum(1 for row in per_query_metrics if row["query_outcome_label"] == "success")
        failure_query_count = sum(1 for row in per_query_metrics if row["query_outcome_label"] == "failure")
        all_generated = all(row["generated_hypotheses_count"] > 0 for row in per_query_metrics)

        results = {
            "status": "ok",
            "task": "structured_memory_hypothesis_experiment",
            "paths": {
                "retrieved_structured_seeds": str(retrieved_path.name),
                "per_query_generation_traces": str(traces_path.name),
                "structured_memory_hypotheses": str(hypotheses_path.name),
                "index_dump": str(index_dump_path.name),
                "reranker_dump": str(reranker_dump_path.name),
            },
            "counts": {
                "structured_seed_count": len(structured_seed_rows),
                "query_count": len(query_rows),
                "retrieved_rows": len(retrieved_rows),
                "hypothesis_rows": len(hypothesis_rows),
                "trace_rows": len(trace_rows),
                "failure_query_count": failure_query_count,
                "success_query_count": success_query_count,
            },
            "metrics": {
                "all_queries_generated_hypotheses": all_generated,
                "distinct_from_baseline_query_count": distinct_query_count,
                "distinct_from_baseline_rate": distinct_query_count / max(len(query_rows), 1),
                "mean_generated_hypotheses_per_query": len(hypothesis_rows) / max(len(query_rows), 1),
                "mean_retrieval_overlap_with_baseline": (
                    sum(row["retrieval_overlap_with_baseline"] for row in per_query_metrics) / len(per_query_metrics)
                    if per_query_metrics else 0.0
                ),
            },
            "success_criteria": {
                "generated_for_all_test_queries": all_generated,
                "produced_distinct_outputs_from_baseline": distinct_query_count > 0,
            },
            "reranker": reranker.training_summary,
            "schema_summary": schema_summary,
            "per_query_metrics": per_query_metrics[:50],
        }

        research_seed = maybe_build_research_seed(
            {
                "success_query_count": success_query_count,
            },
            per_query_metrics,
        )
        if research_seed is not None:
            research_seed_path = task_dir / "research_seed.json"
            write_json(research_seed_path, research_seed)
            results["research_seed"] = research_seed
            results["paths"]["research_seed"] = str(research_seed_path.name)

        write_json(results_path, results)
        safe_print(f"Finished. Wrote {results_path.name}")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, error_payload)
        safe_print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())