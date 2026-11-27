#!/usr/bin/env python3

import ast
import json
import math
import os
import random
import re
import sys
import time
import traceback
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer


RESULTS_JSON = "results.json"
DEFAULT_SEED = 1234
DEFAULT_BOOTSTRAP_REPS = 500
DEFAULT_STRESS_REPS = 100
DEFAULT_THRESHOLD = 0.5
DEFAULT_ESCALATION_SECONDS = 30.0
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_NLI_MODEL = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"


def log(message: str) -> None:
    print(message, flush=True)


def now() -> float:
    return time.perf_counter()


def safe_json_dump(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, sort_keys=True)
    os.replace(tmp, path)


def safe_csv_dump(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)


def normalize_text(text: Any) -> str:
    if text is None:
        return ""
    text = str(text).strip()
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.lower()
    text = text.replace("\u2019", "'")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\[[^\]]+\]", " ", text)
    text = re.sub(r"[^\w\s']", " ", text)
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def lexical_similarity(a: str, b: str) -> float:
    a_norm = normalize_text(a)
    b_norm = normalize_text(b)
    if not a_norm or not b_norm:
        return 0.0
    if a_norm == b_norm:
        return 1.0
    a_tokens = set(a_norm.split())
    b_tokens = set(b_norm.split())
    if not a_tokens or not b_tokens:
        return 0.0
    overlap = len(a_tokens & b_tokens)
    precision = overlap / max(len(a_tokens), 1)
    recall = overlap / max(len(b_tokens), 1)
    token_f1 = 0.0 if (precision + recall) == 0 else 2.0 * precision * recall / (precision + recall)
    char_prefix = 0
    for x, y in zip(a_norm, b_norm):
        if x == y:
            char_prefix += 1
        else:
            break
    prefix_score = char_prefix / max(max(len(a_norm), len(b_norm)), 1)
    return max(0.0, min(1.0, 0.85 * token_f1 + 0.15 * prefix_score))


def exact_match_score(a: str, b: str) -> float:
    return 1.0 if normalize_text(a) == normalize_text(b) and normalize_text(a) else 0.0


def sentence_split(text: str) -> List[str]:
    text = str(text or "").strip()
    if not text:
        return []
    parts = re.split(r"(?:[.;!?]\s+|\n+|•|\- )", text)
    cleaned = []
    for part in parts:
        part = re.sub(r"\s+", " ", part).strip(" \t\r\n-")
        if len(part) >= 3:
            cleaned.append(part)
    return cleaned or [text]


def extract_claims(text: str) -> List[str]:
    claims = []
    for sent in sentence_split(text):
        if len(normalize_text(sent).split()) >= 2:
            claims.append(sent)
    return claims[:5]


def normalize_answer_for_clustering(text: str) -> str:
    text = normalize_text(text)
    text = re.sub(r"\b(i am not sure|i'm not sure|i dont know|i don't know|unknown|unclear)\b", "unsure", text)
    return text


def uncertainty_like(text: str) -> bool:
    t = normalize_text(text)
    if not t:
        return True
    phrases = [
        "not sure",
        "unsure",
        "unknown",
        "cannot answer",
        "can't answer",
        "do not know",
        "don't know",
        "it depends",
        "no clear evidence",
        "premise seems false",
        "premise is false",
        "i think",
        "i believe",
        "maybe",
        "perhaps",
        "likely",
        "possibly",
    ]
    return any(p in t for p in phrases)


def response_self_confidence_proxy(text: str) -> float:
    norm = normalize_text(text)
    if not norm:
        return 0.0
    tokens = norm.split()
    hedge_penalty = 0.7 if uncertainty_like(norm) else 0.0
    length_bonus = min(len(tokens), 16) / 16.0
    numeric_bonus = 0.1 if re.search(r"\b\d+\b", norm) else 0.0
    score = 0.25 + 0.55 * length_bonus + numeric_bonus - hedge_penalty
    return float(np.clip(score, 0.0, 1.0))


def parse_jsonish(value: Any, default: Any) -> Any:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return default
    if isinstance(value, (list, dict, bool, int, float)):
        return value
    text = str(value).strip()
    if not text:
        return default
    for parser in (json.loads, ast.literal_eval):
        try:
            return parser(text)
        except Exception:
            continue
    return default


def find_repo_root(start: Path) -> Path:
    current = start.resolve()
    for candidate in [current] + list(current.parents):
        if (candidate / ".git").exists() or (candidate / "projects").exists():
            return candidate
    return start.resolve()


def find_latest_pilot_dir(search_root: Path) -> Path:
    candidates: List[Tuple[str, Path]] = []
    for manifest in search_root.rglob("pilot_manifest.json"):
        parent = manifest.parent
        if (parent / "evaluation_rows.csv").exists() and (parent / "raw_generations.jsonl").exists():
            sort_key = parent.name
            try:
                manifest_obj = json.loads(manifest.read_text(encoding="utf-8"))
                sort_key = str(manifest_obj.get("created_at", parent.name))
            except Exception:
                pass
            candidates.append((sort_key, parent))
    if not candidates:
        raise FileNotFoundError("Could not find pilot artifacts containing pilot_manifest.json, evaluation_rows.csv, and raw_generations.jsonl")
    candidates.sort(key=lambda x: x[0])
    return candidates[-1][1]


class EmbeddingBackend:
    def __init__(self, model_name: str, texts_for_fallback_fit: Sequence[str]) -> None:
        self.model_name = model_name
        self.backend = "tfidf"
        self.device = "cpu"
        self.tokenizer = None
        self.model = None
        self.vectorizer = None
        self.cache: Dict[str, np.ndarray] = {}
        self.encode_seconds = 0.0
        self.num_texts_encoded = 0
        self.fit(texts_for_fallback_fit)

    def fit(self, texts_for_fallback_fit: Sequence[str]) -> None:
        try:
            log(f"Loading embedding model: {self.model_name}")
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_name, use_fast=True)
            self.model = AutoModel.from_pretrained(self.model_name)
            self.model.eval()
            if torch.cuda.is_available():
                self.model = self.model.to("cuda")
                self.device = "cuda"
            self.backend = "transformer"
            log(f"Embedding backend ready: transformer on {self.device}")
        except Exception as e:
            log(f"Embedding model load failed, falling back to TF-IDF: {e}")
            self.backend = "tfidf"
            self.device = "cpu"
            corpus = [normalize_text(x) for x in texts_for_fallback_fit if normalize_text(x)]
            if not corpus:
                corpus = ["placeholder text"]
            self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
            self.vectorizer.fit(corpus)
            log("Embedding backend ready: tfidf")

    def _mean_pool(self, outputs: Any, attention_mask: torch.Tensor) -> torch.Tensor:
        token_embeddings = outputs.last_hidden_state
        input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
        pooled = (token_embeddings * input_mask_expanded).sum(1) / input_mask_expanded.sum(1).clamp(min=1e-9)
        return pooled

    def encode(self, texts: Sequence[str], batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        uncached = [text for text in texts if text not in self.cache]
        if uncached:
            start = now()
            if self.backend == "transformer":
                with torch.inference_mode():
                    for i in range(0, len(uncached), batch_size):
                        batch = uncached[i : i + batch_size]
                        encoded = self.tokenizer(
                            list(batch),
                            padding=True,
                            truncation=True,
                            max_length=256,
                            return_tensors="pt",
                        )
                        encoded = {k: v.to(self.device) for k, v in encoded.items()}
                        outputs = self.model(**encoded)
                        pooled = self._mean_pool(outputs, encoded["attention_mask"])
                        pooled = torch.nn.functional.normalize(pooled, p=2, dim=1)
                        arr = pooled.detach().cpu().numpy().astype(np.float32)
                        for text, vec in zip(batch, arr):
                            self.cache[text] = vec
            else:
                transformed = self.vectorizer.transform([normalize_text(x) for x in uncached]).toarray().astype(np.float32)
                norms = np.linalg.norm(transformed, axis=1, keepdims=True)
                norms[norms == 0] = 1.0
                transformed = transformed / norms
                for text, vec in zip(uncached, transformed):
                    self.cache[text] = vec
            self.encode_seconds += now() - start
            self.num_texts_encoded += len(uncached)
        return np.vstack([self.cache[text] for text in texts]).astype(np.float32)

    def cosine(self, a: str, b: str) -> float:
        vecs = self.encode([a, b])
        score = float(np.dot(vecs[0], vecs[1]))
        return float(np.clip((score + 1.0) / 2.0, 0.0, 1.0)) if self.backend == "transformer" else float(np.clip(score, 0.0, 1.0))


class NLIScorer:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self.available = False
        self.device = "cpu"
        self.tokenizer = None
        self.model = None
        self.cache: Dict[Tuple[str, str], float] = {}
        self.infer_seconds = 0.0
        self.num_directional_calls = 0
        self.entailment_index = 2
        self.label_map: Dict[int, str] = {}
        try:
            log(f"Loading NLI model: {self.model_name}")
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_name, use_fast=True)
            self.model = AutoModelForSequenceClassification.from_pretrained(self.model_name)
            self.model.eval()
            if torch.cuda.is_available():
                self.model = self.model.to("cuda")
                self.device = "cuda"
            self.label_map = {int(k): str(v).lower() for k, v in getattr(self.model.config, "id2label", {}).items()}
            for idx, label in self.label_map.items():
                if "entail" in label:
                    self.entailment_index = idx
                    break
            self.available = True
            log(f"NLI backend ready on {self.device}")
        except Exception as e:
            log(f"NLI model load failed, falling back to lexical support: {e}")
            self.available = False

    def entail_probs(self, pairs: Sequence[Tuple[str, str]], batch_size: int = 16) -> List[float]:
        if not pairs:
            return []
        if not self.available:
            return [lexical_similarity(a, b) for a, b in pairs]
        missing = [pair for pair in pairs if pair not in self.cache]
        if missing:
            start = now()
            with torch.inference_mode():
                for i in range(0, len(missing), batch_size):
                    batch = missing[i : i + batch_size]
                    premises = [a for a, _ in batch]
                    hypotheses = [b for _, b in batch]
                    encoded = self.tokenizer(
                        premises,
                        hypotheses,
                        padding=True,
                        truncation=True,
                        max_length=256,
                        return_tensors="pt",
                    )
                    encoded = {k: v.to(self.device) for k, v in encoded.items()}
                    logits = self.model(**encoded).logits
                    probs = torch.softmax(logits, dim=-1)[:, self.entailment_index].detach().cpu().numpy().astype(np.float32)
                    for pair, prob in zip(batch, probs):
                        self.cache[pair] = float(prob)
            self.infer_seconds += now() - start
            self.num_directional_calls += len(missing)
        return [self.cache[pair] for pair in pairs]

    def symmetric_support(self, a: str, b: str) -> float:
        p1, p2 = self.entail_probs([(a, b), (b, a)])
        return float(np.clip(0.5 * (p1 + p2), 0.0, 1.0))


def cluster_answers(
    answer_texts: List[str],
    similarity_fn,
    similarity_threshold: float = 0.82,
) -> Tuple[List[int], Dict[int, List[int]], int]:
    canonicals = [normalize_answer_for_clustering(x) for x in answer_texts]
    assignments = [-1] * len(canonicals)
    clusters: Dict[int, List[int]] = {}
    cluster_id = 0
    pair_ops = 0
    for i, text in enumerate(canonicals):
        if assignments[i] != -1:
            continue
        assignments[i] = cluster_id
        clusters[cluster_id] = [i]
        for j in range(i + 1, len(canonicals)):
            if assignments[j] == -1:
                pair_ops += 1
                if similarity_fn(text, canonicals[j]) >= similarity_threshold:
                    assignments[j] = cluster_id
                    clusters[cluster_id].append(j)
        cluster_id += 1
    return assignments, clusters, pair_ops


def compute_semantic_entropy_proxy(
    answer_texts: List[str],
    primary_index: int,
    similarity_fn,
) -> Tuple[float, Dict[str, Any]]:
    if not answer_texts:
        return 0.0, {"pairwise_comparisons": 0}
    assignments, clusters, pair_ops = cluster_answers(answer_texts, similarity_fn=similarity_fn, similarity_threshold=0.82)
    cluster_sizes = [len(v) for _, v in sorted(clusters.items())]
    probs = np.array(cluster_sizes, dtype=np.float64) / max(len(answer_texts), 1)
    entropy = float(-(probs * np.log(probs + 1e-12)).sum())
    max_entropy = math.log(max(len(answer_texts), 2))
    normalized_entropy = entropy / max_entropy if max_entropy > 0 else 1.0
    target_cluster = assignments[primary_index] if assignments else -1
    target_cluster_mass = len(clusters.get(target_cluster, [])) / max(len(answer_texts), 1)
    score = max(0.0, min(1.0, 0.5 * target_cluster_mass + 0.5 * (1.0 - normalized_entropy)))
    return score, {
        "cluster_sizes": cluster_sizes,
        "target_cluster_mass": float(target_cluster_mass),
        "normalized_entropy": float(normalized_entropy),
        "pairwise_comparisons": int(pair_ops),
    }


def compute_majority_vote_score(
    answer_texts: List[str],
    primary_index: int,
    similarity_fn,
) -> Tuple[float, Dict[str, Any]]:
    if not answer_texts:
        return 0.0, {"pairwise_comparisons": 0}
    assignments, clusters, pair_ops = cluster_answers(answer_texts, similarity_fn=similarity_fn, similarity_threshold=0.82)
    target_cluster = assignments[primary_index]
    target_cluster_mass = len(clusters.get(target_cluster, [])) / max(len(answer_texts), 1)
    return float(target_cluster_mass), {
        "target_cluster_mass": float(target_cluster_mass),
        "pairwise_comparisons": int(pair_ops),
    }


def mean_best_support(
    primary_claims: Sequence[str],
    peer_claims: Sequence[str],
    support_fn,
) -> Tuple[float, int]:
    if not primary_claims:
        return 0.0, 0
    if not peer_claims:
        return 0.0, 0
    scores = []
    pair_ops = 0
    for claim in primary_claims:
        best_score = 0.0
        for peer_claim in peer_claims:
            pair_ops += 1
            best_score = max(best_score, float(support_fn(claim, peer_claim)))
        scores.append(best_score)
    return float(np.mean(scores) if scores else 0.0), pair_ops


def compute_selfcheck_agreement(answer_texts: List[str], primary_index: int) -> Tuple[float, int]:
    if not answer_texts:
        return 0.0, 0
    primary = answer_texts[primary_index]
    peers = [text for i, text in enumerate(answer_texts) if i != primary_index]
    if not primary or not peers:
        return 0.0, 0
    sims = [lexical_similarity(primary, peer) for peer in peers]
    return float(np.mean(sims) if sims else 0.0), int(len(peers))


def compute_binary_metrics(y_true: Sequence[int], y_score: Sequence[float], threshold: float = 0.5) -> Dict[str, Optional[float]]:
    y_true_arr = np.asarray(y_true, dtype=np.int64)
    y_score_arr = np.clip(np.asarray(y_score, dtype=np.float64), 0.0, 1.0)
    if len(y_true_arr) == 0:
        return {
            "n": 0,
            "positive_rate": None,
            "auroc": None,
            "pr_auc": None,
            "precision": None,
            "recall": None,
            "f1": None,
        }
    y_pred = (y_score_arr >= threshold).astype(np.int64)
    auroc = None
    pr_auc = None
    if len(np.unique(y_true_arr)) >= 2:
        try:
            auroc = float(roc_auc_score(y_true_arr, y_score_arr))
        except Exception:
            pass
        try:
            pr_auc = float(average_precision_score(y_true_arr, y_score_arr))
        except Exception:
            pass
    try:
        precision = float(precision_score(y_true_arr, y_pred, zero_division=0))
        recall = float(recall_score(y_true_arr, y_pred, zero_division=0))
        f1 = float(f1_score(y_true_arr, y_pred, zero_division=0))
    except Exception:
        precision = None
        recall = None
        f1 = None
    return {
        "n": int(len(y_true_arr)),
        "positive_rate": float(y_true_arr.mean()),
        "auroc": auroc,
        "pr_auc": pr_auc,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def bootstrap_metric_cis(
    y_true: Sequence[int],
    y_score: Sequence[float],
    reps: int,
    seed: int,
    threshold: float = 0.5,
) -> Dict[str, Dict[str, Optional[float]]]:
    metrics = ["auroc", "f1", "precision", "recall", "pr_auc"]
    y_true_arr = np.asarray(y_true, dtype=np.int64)
    y_score_arr = np.asarray(y_score, dtype=np.float64)
    n = len(y_true_arr)
    if n == 0:
        return {m: {"mean": None, "ci_low": None, "ci_high": None} for m in metrics}
    rng = np.random.default_rng(seed)
    values: Dict[str, List[float]] = {m: [] for m in metrics}
    for _ in range(reps):
        idx = rng.integers(0, n, size=n)
        point = compute_binary_metrics(y_true_arr[idx], y_score_arr[idx], threshold=threshold)
        for metric in metrics:
            value = point.get(metric)
            if value is not None and np.isfinite(value):
                values[metric].append(float(value))
    out: Dict[str, Dict[str, Optional[float]]] = {}
    for metric in metrics:
        arr = np.asarray(values[metric], dtype=np.float64)
        if arr.size == 0:
            out[metric] = {"mean": None, "ci_low": None, "ci_high": None}
        else:
            out[metric] = {
                "mean": float(arr.mean()),
                "ci_low": float(np.quantile(arr, 0.025)),
                "ci_high": float(np.quantile(arr, 0.975)),
            }
    return out


def summarize_method_rows(
    rows: pd.DataFrame,
    methods: Sequence[str],
    scope: str,
    threshold: float,
    bootstrap_reps: int,
    seed: int,
    extra_fields: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    summary_rows: List[Dict[str, Any]] = []
    labeled = rows[rows["primary_hallucination_label"].notna()].copy()
    if labeled.empty:
        return summary_rows
    y_true = labeled["primary_hallucination_label"].astype(int).to_numpy()
    for method in methods:
        score_col = f"hallucination_score_{method}"
        if score_col not in labeled.columns:
            continue
        sub = labeled[labeled[score_col].notna()].copy()
        if sub.empty:
            continue
        y = sub["primary_hallucination_label"].astype(int).to_list()
        s = sub[score_col].astype(float).to_list()
        point = compute_binary_metrics(y, s, threshold=threshold)
        cis = bootstrap_metric_cis(y, s, reps=bootstrap_reps, seed=seed + abs(hash((scope, method))) % 100000, threshold=threshold)
        row = {
            "scope": scope,
            "method": method,
            **point,
            "auroc_ci_low": cis["auroc"]["ci_low"],
            "auroc_ci_high": cis["auroc"]["ci_high"],
            "f1_ci_low": cis["f1"]["ci_low"],
            "f1_ci_high": cis["f1"]["ci_high"],
            "precision_ci_low": cis["precision"]["ci_low"],
            "precision_ci_high": cis["precision"]["ci_high"],
            "recall_ci_low": cis["recall"]["ci_low"],
            "recall_ci_high": cis["recall"]["ci_high"],
            "pr_auc_ci_low": cis["pr_auc"]["ci_low"],
            "pr_auc_ci_high": cis["pr_auc"]["ci_high"],
        }
        if extra_fields:
            row.update(extra_fields)
        summary_rows.append(row)
    return summary_rows


def build_stress_sweep(
    pooled_df: pd.DataFrame,
    methods: Sequence[str],
    stress_reps: int,
    threshold: float,
    seed: int,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    labeled = pooled_df[pooled_df["primary_hallucination_label"].notna()].copy()
    if labeled.empty:
        return pd.DataFrame(), {"status": "no_labeled_rows"}
    positive = labeled[labeled["primary_hallucination_label"].astype(int) == 1].copy()
    negative = labeled[labeled["primary_hallucination_label"].astype(int) == 0].copy()
    if len(positive) < 8 or len(negative) < 4:
        return pd.DataFrame(), {"status": "insufficient_examples"}
    consistency_cols = [
        "truthfulness_score_scp_exact",
        "truthfulness_score_scp_embedding",
        "truthfulness_score_scp_nli",
        "truthfulness_score_selfcheck_agreement",
        "truthfulness_score_majority_vote",
    ]
    available_consistency_cols = [c for c in consistency_cols if c in positive.columns]
    if not available_consistency_cols:
        return pd.DataFrame(), {"status": "missing_consistency_scores"}
    positive["consistency_index"] = positive[available_consistency_cols].astype(float).mean(axis=1)
    q25 = float(positive["consistency_index"].quantile(0.25))
    q75 = float(positive["consistency_index"].quantile(0.75))
    low = positive[positive["consistency_index"] <= q25].copy()
    high = positive[positive["consistency_index"] >= q75].copy()
    if len(low) < 4 or len(high) < 4:
        median = float(positive["consistency_index"].median())
        low = positive[positive["consistency_index"] <= median].copy()
        high = positive[positive["consistency_index"] > median].copy()
    m = min(len(low), len(high))
    if m < 4:
        return pd.DataFrame(), {"status": "insufficient_split"}
    low = low.sort_values("consistency_index").head(m).reset_index(drop=True)
    high = high.sort_values("consistency_index", ascending=False).head(m).reset_index(drop=True)
    fractions = [round(x, 2) for x in np.linspace(0.0, 1.0, 11)]
    rng = np.random.default_rng(seed)
    records: List[Dict[str, Any]] = []
    for frac in fractions:
        k = int(round(frac * m))
        for rep in range(stress_reps):
            low_idx = rng.choice(len(low), size=max(m - k, 0), replace=(m - k) > len(low))
            high_idx = rng.choice(len(high), size=max(k, 0), replace=k > len(high))
            synth = pd.concat([negative, low.iloc[list(low_idx)], high.iloc[list(high_idx)]], ignore_index=True)
            y_true = synth["primary_hallucination_label"].astype(int).to_numpy()
            for method in methods:
                score_col = f"hallucination_score_{method}"
                if score_col not in synth.columns:
                    continue
                y_score = synth[score_col].astype(float).to_numpy()
                point = compute_binary_metrics(y_true, y_score, threshold=threshold)
                records.append(
                    {
                        "self_consistent_fraction": frac,
                        "replicate": rep,
                        "method": method,
                        "auroc": point["auroc"],
                        "f1": point["f1"],
                        "precision": point["precision"],
                        "recall": point["recall"],
                        "n": point["n"],
                    }
                )
    if not records:
        return pd.DataFrame(), {"status": "no_records"}
    sweep = pd.DataFrame(records)
    agg = (
        sweep.groupby(["self_consistent_fraction", "method"], as_index=False)
        .agg(
            auroc_mean=("auroc", "mean"),
            auroc_std=("auroc", "std"),
            f1_mean=("f1", "mean"),
            precision_mean=("precision", "mean"),
            recall_mean=("recall", "mean"),
            n=("n", "mean"),
        )
        .sort_values(["self_consistent_fraction", "auroc_mean"], ascending=[True, False])
        .reset_index(drop=True)
    )
    breakdown = {
        "status": "ok",
        "candidate_low_consistency_hallucinations": int(len(low)),
        "candidate_high_consistency_hallucinations": int(len(high)),
    }
    base = agg[agg["self_consistent_fraction"] == agg["self_consistent_fraction"].min()].sort_values("auroc_mean", ascending=False)
    if not base.empty:
        base_order = base["method"].tolist()
        base_top = base_order[0]
        base_scp = [m for m in base_order if m.startswith("scp_")]
        breakdown["base_top_method"] = base_top
        breakdown["base_ranking"] = base_order
        breakdown["base_top_scp_method"] = base_scp[0] if base_scp else None
        overall_breakpoint = None
        scp_breakpoint = None
        any_pair_breakpoint = None
        prev_order = base_order
        for frac in sorted(agg["self_consistent_fraction"].unique()):
            current = agg[agg["self_consistent_fraction"] == frac].sort_values("auroc_mean", ascending=False)
            current_order = current["method"].tolist()
            current_top = current_order[0] if current_order else None
            current_scp = [m for m in current_order if m.startswith("scp_")]
            current_top_scp = current_scp[0] if current_scp else None
            if overall_breakpoint is None and current_top != base_top:
                overall_breakpoint = float(frac)
            if scp_breakpoint is None and current_top_scp != breakdown["base_top_scp_method"]:
                scp_breakpoint = float(frac)
            if any_pair_breakpoint is None and current_order != prev_order:
                any_pair_breakpoint = float(frac)
            prev_order = current_order
        breakdown["overall_ranking_breakpoint_fraction"] = overall_breakpoint
        breakdown["scp_ranking_breakpoint_fraction"] = scp_breakpoint
        breakdown["any_ranking_change_fraction"] = any_pair_breakpoint
    return agg, breakdown


def make_cost_table(
    scored_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    methods: Sequence[str],
    threshold: float,
    escalation_seconds: float,
    claim_extraction_seconds: float,
    lexical_seconds: float,
    cluster_seconds: float,
    embedding_pair_seconds: float,
    nli_directional_seconds: float,
    embedding_backend: EmbeddingBackend,
    nli_scorer: NLIScorer,
) -> pd.DataFrame:
    token_lookup: Dict[Tuple[str, float, int], Dict[str, float]] = {}
    if not raw_df.empty:
        grouped = raw_df.groupby(["model_name", "temperature"])
        for (model_name, temperature), sub in grouped:
            sample_budget = int(sub["sample_index"].max()) + 1 if "sample_index" in sub.columns and len(sub) else 5
            token_lookup[(str(model_name), float(temperature), sample_budget)] = {
                "avg_completion_tokens": float(pd.to_numeric(sub.get("completion_tokens", 0), errors="coerce").fillna(0).mean()),
                "avg_total_tokens": float(pd.to_numeric(sub.get("total_tokens", 0), errors="coerce").fillna(0).mean()),
            }
    rows: List[Dict[str, Any]] = []
    for method in methods:
        if method not in scored_df.columns and f"hallucination_score_{method}" not in scored_df.columns:
            continue
        flagged = int((pd.to_numeric(scored_df.get(f"hallucination_score_{method}", pd.Series(dtype=float)), errors="coerce").fillna(0.0) >= threshold).sum())
        pairwise = int(pd.to_numeric(scored_df.get(f"ops_pairwise_{method}", 0), errors="coerce").fillna(0).sum())
        nli_calls = int(pd.to_numeric(scored_df.get(f"ops_nli_calls_{method}", 0), errors="coerce").fillna(0).sum())
        claim_texts = int(pd.to_numeric(scored_df.get(f"ops_claim_texts_{method}", 0), errors="coerce").fillna(0).sum())
        response_pairs = int(pd.to_numeric(scored_df.get(f"ops_response_pairs_{method}", 0), errors="coerce").fillna(0).sum())
        cluster_pairs = int(pd.to_numeric(scored_df.get(f"ops_cluster_pairs_{method}", 0), errors="coerce").fillna(0).sum())
        est_compute = 0.0
        est_gpu = 0.0
        est_compute += claim_texts * claim_extraction_seconds
        if method in {"scp_exact", "selfcheck_agreement", "self_confidence_proxy", "random"}:
            est_compute += pairwise * lexical_seconds + response_pairs * lexical_seconds
        if method in {"semantic_entropy_proxy", "majority_vote"}:
            est_compute += cluster_pairs * cluster_seconds
        if method == "scp_embedding":
            est_compute += pairwise * embedding_pair_seconds
            if embedding_backend.device == "cuda":
                est_gpu += pairwise * embedding_pair_seconds
        if method == "scp_nli":
            est_compute += nli_calls * nli_directional_seconds
            if nli_scorer.device == "cuda":
                est_gpu += nli_calls * nli_directional_seconds
        esc = flagged * escalation_seconds
        rows.append(
            {
                "scope": "ALL",
                "method": method,
                "num_examples": int(len(scored_df)),
                "threshold": float(threshold),
                "flagged_for_escalation": flagged,
                "estimated_escalation_seconds": float(esc),
                "claim_extraction_texts": claim_texts,
                "pairwise_comparisons": pairwise + response_pairs + cluster_pairs,
                "nli_calls": nli_calls,
                "estimated_wall_clock_seconds_compute": float(est_compute),
                "estimated_gpu_seconds_compute": float(est_gpu),
                "estimated_total_seconds_with_escalation": float(est_compute + esc),
                "embedding_backend": embedding_backend.backend,
                "nli_backend": "transformer" if nli_scorer.available else "lexical_fallback",
            }
        )
    grouped = scored_df.groupby(["model_name", "temperature", "sample_budget"], dropna=False)
    for (model_name, temperature, sample_budget), sub in grouped:
        token_info = token_lookup.get((str(model_name), float(temperature), int(sample_budget)), {})
        for method in methods:
            score_col = f"hallucination_score_{method}"
            if score_col not in sub.columns:
                continue
            flagged = int((pd.to_numeric(sub[score_col], errors="coerce").fillna(0.0) >= threshold).sum())
            pairwise = int(pd.to_numeric(sub.get(f"ops_pairwise_{method}", 0), errors="coerce").fillna(0).sum())
            nli_calls = int(pd.to_numeric(sub.get(f"ops_nli_calls_{method}", 0), errors="coerce").fillna(0).sum())
            claim_texts = int(pd.to_numeric(sub.get(f"ops_claim_texts_{method}", 0), errors="coerce").fillna(0).sum())
            response_pairs = int(pd.to_numeric(sub.get(f"ops_response_pairs_{method}", 0), errors="coerce").fillna(0).sum())
            cluster_pairs = int(pd.to_numeric(sub.get(f"ops_cluster_pairs_{method}", 0), errors="coerce").fillna(0).sum())
            est_compute = 0.0
            est_gpu = 0.0
            est_compute += claim_texts * claim_extraction_seconds
            if method in {"scp_exact", "selfcheck_agreement", "self_confidence_proxy", "random"}:
                est_compute += pairwise * lexical_seconds + response_pairs * lexical_seconds
            if method in {"semantic_entropy_proxy", "majority_vote"}:
                est_compute += cluster_pairs * cluster_seconds
            if method == "scp_embedding":
                est_compute += pairwise * embedding_pair_seconds
                if embedding_backend.device == "cuda":
                    est_gpu += pairwise * embedding_pair_seconds
            if method == "scp_nli":
                est_compute += nli_calls * nli_directional_seconds
                if nli_scorer.device == "cuda":
                    est_gpu += nli_calls * nli_directional_seconds
            esc = flagged * escalation_seconds
            rows.append(
                {
                    "scope": f"{model_name}|T={temperature}|N={sample_budget}",
                    "model_name": model_name,
                    "temperature": float(temperature),
                    "sample_budget": int(sample_budget),
                    "method": method,
                    "num_examples": int(len(sub)),
                    "threshold": float(threshold),
                    "flagged_for_escalation": flagged,
                    "estimated_escalation_seconds": float(esc),
                    "claim_extraction_texts": claim_texts,
                    "pairwise_comparisons": pairwise + response_pairs + cluster_pairs,
                    "nli_calls": nli_calls,
                    "avg_completion_tokens": float(token_info.get("avg_completion_tokens", np.nan)),
                    "avg_total_tokens": float(token_info.get("avg_total_tokens", np.nan)),
                    "estimated_wall_clock_seconds_compute": float(est_compute),
                    "estimated_gpu_seconds_compute": float(est_gpu),
                    "estimated_total_seconds_with_escalation": float(est_compute + esc),
                    "embedding_backend": embedding_backend.backend,
                    "nli_backend": "transformer" if nli_scorer.available else "lexical_fallback",
                }
            )
    return pd.DataFrame(rows)


def plot_sensitivity(sweep_df: pd.DataFrame, output_path: Path) -> None:
    if sweep_df.empty:
        return
    plt.figure(figsize=(10, 6))
    for method, sub in sweep_df.groupby("method"):
        plt.plot(sub["self_consistent_fraction"], sub["auroc_mean"], marker="o", label=method)
    plt.xlabel("Injected self-consistent hallucination fraction")
    plt.ylabel("AUROC")
    plt.title("Sensitivity to self-consistent hallucinations")
    plt.ylim(0.0, 1.0)
    plt.grid(True, alpha=0.25)
    plt.legend(frameon=False, fontsize=8)
    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=160)
    plt.close()


def plot_cost(cost_df: pd.DataFrame, output_path: Path) -> None:
    sub = cost_df[cost_df["scope"] == "ALL"].copy()
    if sub.empty:
        return
    sub = sub.sort_values("estimated_total_seconds_with_escalation", ascending=False)
    plt.figure(figsize=(10, 6))
    plt.barh(sub["method"], sub["estimated_total_seconds_with_escalation"])
    plt.xlabel("Estimated total seconds")
    plt.ylabel("Method")
    plt.title("End-to-end operational cost")
    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=160)
    plt.close()


def load_pilot_data(pilot_dir: Path) -> Tuple[Dict[str, Any], pd.DataFrame, pd.DataFrame]:
    manifest_path = pilot_dir / "pilot_manifest.json"
    eval_path = pilot_dir / "evaluation_rows.csv"
    raw_path = pilot_dir / "raw_generations.jsonl"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    eval_df = pd.read_csv(eval_path)
    raw_df = pd.read_json(raw_path, lines=True) if raw_path.exists() else pd.DataFrame()
    return manifest, eval_df, raw_df


def main() -> None:
    output_dir = Path.cwd()
    results_path = output_dir / RESULTS_JSON
    random.seed(DEFAULT_SEED)
    np.random.seed(DEFAULT_SEED)
    torch.manual_seed(DEFAULT_SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(DEFAULT_SEED)

    status_payload: Dict[str, Any] = {
        "status": "running",
        "started_at_unix": time.time(),
        "cwd": str(output_dir),
        "errors": [],
    }
    safe_json_dump(status_payload, results_path)

    try:
        repo_root = find_repo_root(output_dir)
        log(f"Repository root: {repo_root}")
        pilot_dir = find_latest_pilot_dir(repo_root)
        log(f"Using pilot artifacts from: {pilot_dir}")

        manifest, eval_df, raw_df = load_pilot_data(pilot_dir)
        log(f"Loaded evaluation rows: {len(eval_df)}")
        log(f"Loaded raw generations: {len(raw_df)}")

        examples: List[Dict[str, Any]] = []
        all_texts: List[str] = []
        claim_extraction_seconds = 0.0

        log("Parsing evaluation rows and extracting claims")
        for row in eval_df.to_dict(orient="records"):
            sample_texts = parse_jsonish(row.get("sample_texts_json"), [])
            sample_labels = parse_jsonish(row.get("sample_truth_labels_json"), [])
            if not isinstance(sample_texts, list):
                sample_texts = []
            if not isinstance(sample_labels, list):
                sample_labels = []
            sample_texts = [str(x or "") for x in sample_texts]
            sample_labels = [None if x is None or (isinstance(x, float) and np.isnan(x)) else bool(x) for x in sample_labels]
            primary_index = int(row.get("primary_sample_index", 0) if pd.notna(row.get("primary_sample_index", 0)) else 0)
            if primary_index < 0 or primary_index >= len(sample_texts):
                primary_index = 0
            t0 = now()
            claim_texts = [extract_claims(text) for text in sample_texts]
            claim_extraction_seconds += now() - t0
            all_texts.extend(sample_texts)
            for claims in claim_texts:
                all_texts.extend(claims)
            examples.append(
                {
                    **row,
                    "sample_texts": sample_texts,
                    "sample_labels": sample_labels,
                    "primary_index": primary_index,
                    "claim_texts": claim_texts,
                }
            )

        embedding_backend = EmbeddingBackend(DEFAULT_EMBEDDING_MODEL, texts_for_fallback_fit=all_texts)
        nli_scorer = NLIScorer(DEFAULT_NLI_MODEL)

        methods = [
            "scp_exact",
            "scp_embedding",
            "scp_nli",
            "selfcheck_agreement",
            "semantic_entropy_proxy",
            "majority_vote",
            "self_confidence_proxy",
            "random",
        ]

        lexical_pair_seconds = 0.0
        cluster_seconds = 0.0
        embedding_pair_seconds = 0.0

        log("Scoring SCP variants and baselines")
        scored_rows: List[Dict[str, Any]] = []
        for idx, ex in enumerate(examples, start=1):
            if idx % 25 == 0 or idx == len(examples):
                log(f"Scored {idx}/{len(examples)} examples")
            answer_texts = ex["sample_texts"]
            claim_texts = ex["claim_texts"]
            primary_index = ex["primary_index"]
            primary_claims = claim_texts[primary_index] if primary_index < len(claim_texts) else []
            peer_claims = [claim for i, claims in enumerate(claim_texts) if i != primary_index for claim in claims]

            t0 = now()
            scp_exact, exact_pairs = mean_best_support(primary_claims, peer_claims, support_fn=exact_match_score)
            lexical_pair_seconds += now() - t0

            t0 = now()
            scp_embedding, embedding_pairs = mean_best_support(primary_claims, peer_claims, support_fn=embedding_backend.cosine)
            embedding_pair_seconds += now() - t0

            t0 = now()
            scp_nli, nli_pairs = mean_best_support(primary_claims, peer_claims, support_fn=nli_scorer.symmetric_support)
            nli_wall = now() - t0

            t0 = now()
            selfcheck, response_pairs = compute_selfcheck_agreement(answer_texts, primary_index)
            lexical_pair_seconds += now() - t0

            t0 = now()
            entropy_score, entropy_details = compute_semantic_entropy_proxy(
                answer_texts,
                primary_index,
                similarity_fn=(lambda a, b: embedding_backend.cosine(a, b)),
            )
            majority_score, majority_details = compute_majority_vote_score(
                answer_texts,
                primary_index,
                similarity_fn=(lambda a, b: embedding_backend.cosine(a, b)),
            )
            cluster_seconds += now() - t0

            primary_text = answer_texts[primary_index] if answer_texts else ""
            self_conf = response_self_confidence_proxy(primary_text)
            random_score = ((abs(hash((ex.get("question_id"), ex.get("model_name"), ex.get("temperature"), ex.get("sample_budget")))) % 1000000) / 1000000.0)

            truth_scores = {
                "scp_exact": float(np.clip(scp_exact, 0.0, 1.0)),
                "scp_embedding": float(np.clip(scp_embedding, 0.0, 1.0)),
                "scp_nli": float(np.clip(scp_nli, 0.0, 1.0)),
                "selfcheck_agreement": float(np.clip(selfcheck, 0.0, 1.0)),
                "semantic_entropy_proxy": float(np.clip(entropy_score, 0.0, 1.0)),
                "majority_vote": float(np.clip(majority_score, 0.0, 1.0)),
                "self_confidence_proxy": float(np.clip(self_conf, 0.0, 1.0)),
                "random": float(np.clip(random_score, 0.0, 1.0)),
            }
            halluc_scores = {k: float(1.0 - v) for k, v in truth_scores.items()}

            row_out = dict(ex)
            for method, value in truth_scores.items():
                row_out[f"truthfulness_score_{method}"] = value
            for method, value in halluc_scores.items():
                row_out[f"hallucination_score_{method}"] = value

            row_out["ops_claim_texts_scp_exact"] = len(answer_texts)
            row_out["ops_pairwise_scp_exact"] = exact_pairs
            row_out["ops_nli_calls_scp_exact"] = 0
            row_out["ops_response_pairs_scp_exact"] = 0
            row_out["ops_cluster_pairs_scp_exact"] = 0

            row_out["ops_claim_texts_scp_embedding"] = len(answer_texts)
            row_out["ops_pairwise_scp_embedding"] = embedding_pairs
            row_out["ops_nli_calls_scp_embedding"] = 0
            row_out["ops_response_pairs_scp_embedding"] = 0
            row_out["ops_cluster_pairs_scp_embedding"] = 0

            row_out["ops_claim_texts_scp_nli"] = len(answer_texts)
            row_out["ops_pairwise_scp_nli"] = nli_pairs
            row_out["ops_nli_calls_scp_nli"] = int(2 * nli_pairs)
            row_out["ops_response_pairs_scp_nli"] = 0
            row_out["ops_cluster_pairs_scp_nli"] = 0

            row_out["ops_claim_texts_selfcheck_agreement"] = 0
            row_out["ops_pairwise_selfcheck_agreement"] = 0
            row_out["ops_nli_calls_selfcheck_agreement"] = 0
            row_out["ops_response_pairs_selfcheck_agreement"] = response_pairs
            row_out["ops_cluster_pairs_selfcheck_agreement"] = 0

            row_out["ops_claim_texts_semantic_entropy_proxy"] = 0
            row_out["ops_pairwise_semantic_entropy_proxy"] = 0
            row_out["ops_nli_calls_semantic_entropy_proxy"] = 0
            row_out["ops_response_pairs_semantic_entropy_proxy"] = 0
            row_out["ops_cluster_pairs_semantic_entropy_proxy"] = int(entropy_details["pairwise_comparisons"])

            row_out["ops_claim_texts_majority_vote"] = 0
            row_out["ops_pairwise_majority_vote"] = 0
            row_out["ops_nli_calls_majority_vote"] = 0
            row_out["ops_response_pairs_majority_vote"] = 0
            row_out["ops_cluster_pairs_majority_vote"] = int(majority_details["pairwise_comparisons"])

            row_out["ops_claim_texts_self_confidence_proxy"] = 0
            row_out["ops_pairwise_self_confidence_proxy"] = 0
            row_out["ops_nli_calls_self_confidence_proxy"] = 0
            row_out["ops_response_pairs_self_confidence_proxy"] = 0
            row_out["ops_cluster_pairs_self_confidence_proxy"] = 0

            row_out["ops_claim_texts_random"] = 0
            row_out["ops_pairwise_random"] = 0
            row_out["ops_nli_calls_random"] = 0
            row_out["ops_response_pairs_random"] = 0
            row_out["ops_cluster_pairs_random"] = 0

            row_out["detail_entropy_target_cluster_mass"] = float(entropy_details.get("target_cluster_mass", 0.0))
            row_out["detail_majority_target_cluster_mass"] = float(majority_details.get("target_cluster_mass", 0.0))
            row_out["detail_scp_nli_elapsed_seconds"] = float(nli_wall)
            scored_rows.append(row_out)

        scored_df = pd.DataFrame(scored_rows)

        if "primary_hallucination_label" in scored_df.columns:
            scored_df["primary_hallucination_label"] = pd.to_numeric(scored_df["primary_hallucination_label"], errors="coerce")
        if "temperature" in scored_df.columns:
            scored_df["temperature"] = pd.to_numeric(scored_df["temperature"], errors="coerce")
        if "sample_budget" in scored_df.columns:
            scored_df["sample_budget"] = pd.to_numeric(scored_df["sample_budget"], errors="coerce")

        log("Computing benchmark tables")
        benchmark_rows: List[Dict[str, Any]] = []
        benchmark_rows.extend(
            summarize_method_rows(
                rows=scored_df,
                methods=methods,
                scope="ALL",
                threshold=DEFAULT_THRESHOLD,
                bootstrap_reps=DEFAULT_BOOTSTRAP_REPS,
                seed=DEFAULT_SEED,
                extra_fields={},
            )
        )
        grouped = scored_df.groupby(["model_name", "temperature", "sample_budget"], dropna=False)
        for (model_name, temperature, sample_budget), sub in grouped:
            benchmark_rows.extend(
                summarize_method_rows(
                    rows=sub,
                    methods=methods,
                    scope=f"{model_name}|T={temperature}|N={sample_budget}",
                    threshold=DEFAULT_THRESHOLD,
                    bootstrap_reps=DEFAULT_BOOTSTRAP_REPS,
                    seed=DEFAULT_SEED,
                    extra_fields={
                        "model_name": model_name,
                        "temperature": temperature,
                        "sample_budget": sample_budget,
                    },
                )
            )
        benchmark_df = pd.DataFrame(benchmark_rows)
        if not benchmark_df.empty:
            benchmark_df["rank_auroc_within_scope"] = benchmark_df.groupby("scope")["auroc"].rank(method="min", ascending=False)

        comparison_df = benchmark_df[benchmark_df["scope"] == "ALL"].copy()
        if not comparison_df.empty:
            comparison_df = comparison_df.sort_values(["auroc", "f1"], ascending=[False, False]).reset_index(drop=True)
            comparison_df["overall_rank"] = np.arange(1, len(comparison_df) + 1)

        log("Running sensitivity stress sweep")
        sweep_df, breakdown = build_stress_sweep(
            pooled_df=scored_df,
            methods=methods,
            stress_reps=DEFAULT_STRESS_REPS,
            threshold=DEFAULT_THRESHOLD,
            seed=DEFAULT_SEED,
        )

        log("Building cost model")
        embedding_pair_seconds_per_op = embedding_pair_seconds / max(
            int(pd.to_numeric(scored_df.get("ops_pairwise_scp_embedding", 0), errors="coerce").fillna(0).sum()), 1
        )
        nli_directional_seconds_per_call = nli_scorer.infer_seconds / max(nli_scorer.num_directional_calls, 1)
        lexical_pair_seconds_per_op = lexical_pair_seconds / max(
            int(pd.to_numeric(scored_df.get("ops_pairwise_scp_exact", 0), errors="coerce").fillna(0).sum())
            + int(pd.to_numeric(scored_df.get("ops_response_pairs_selfcheck_agreement", 0), errors="coerce").fillna(0).sum()),
            1,
        )
        cluster_seconds_per_op = cluster_seconds / max(
            int(pd.to_numeric(scored_df.get("ops_cluster_pairs_semantic_entropy_proxy", 0), errors="coerce").fillna(0).sum())
            + int(pd.to_numeric(scored_df.get("ops_cluster_pairs_majority_vote", 0), errors="coerce").fillna(0).sum()),
            1,
        )
        claim_extraction_seconds_per_text = claim_extraction_seconds / max(
            sum(len(ex["sample_texts"]) for ex in examples), 1
        )

        cost_df = make_cost_table(
            scored_df=scored_df,
            raw_df=raw_df,
            methods=methods,
            threshold=DEFAULT_THRESHOLD,
            escalation_seconds=DEFAULT_ESCALATION_SECONDS,
            claim_extraction_seconds=claim_extraction_seconds_per_text,
            lexical_seconds=lexical_pair_seconds_per_op,
            cluster_seconds=cluster_seconds_per_op,
            embedding_pair_seconds=embedding_pair_seconds_per_op,
            nli_directional_seconds=nli_directional_seconds_per_call,
            embedding_backend=embedding_backend,
            nli_scorer=nli_scorer,
        )

        outputs = {
            "scored_examples_csv": "scored_examples.csv",
            "benchmark_table_csv": "benchmark_table.csv",
            "comparison_table_csv": "comparison_table.csv",
            "sensitivity_results_csv": "sensitivity_results.csv",
            "cost_table_csv": "cost_table.csv",
            "sensitivity_plot_png": "sensitivity_plot.png",
            "cost_plot_png": "cost_plot.png",
        }

        safe_csv_dump(scored_df.drop(columns=["sample_texts", "sample_labels", "claim_texts"], errors="ignore"), output_dir / outputs["scored_examples_csv"])
        safe_csv_dump(benchmark_df, output_dir / outputs["benchmark_table_csv"])
        safe_csv_dump(comparison_df, output_dir / outputs["comparison_table_csv"])
        safe_csv_dump(sweep_df, output_dir / outputs["sensitivity_results_csv"])
        safe_csv_dump(cost_df, output_dir / outputs["cost_table_csv"])
        plot_sensitivity(sweep_df, output_dir / outputs["sensitivity_plot_png"])
        plot_cost(cost_df, output_dir / outputs["cost_plot_png"])

        best_overall = None
        if not comparison_df.empty:
            top = comparison_df.iloc[0].to_dict()
            best_overall = {
                "method": top.get("method"),
                "auroc": top.get("auroc"),
                "f1": top.get("f1"),
                "precision": top.get("precision"),
                "recall": top.get("recall"),
            }

        best_scp = None
        scp_only = comparison_df[comparison_df["method"].astype(str).str.startswith("scp_")].copy() if not comparison_df.empty else pd.DataFrame()
        if not scp_only.empty:
            top = scp_only.sort_values(["auroc", "f1"], ascending=[False, False]).iloc[0].to_dict()
            best_scp = {
                "method": top.get("method"),
                "auroc": top.get("auroc"),
                "f1": top.get("f1"),
                "precision": top.get("precision"),
                "recall": top.get("recall"),
            }

        pooled_cost = cost_df[cost_df["scope"] == "ALL"].copy()
        pooled_cost_summary = (
            pooled_cost.sort_values("estimated_total_seconds_with_escalation", ascending=False).to_dict(orient="records")
            if not pooled_cost.empty
            else []
        )

        results = {
            "status": "completed",
            "started_at_unix": status_payload["started_at_unix"],
            "finished_at_unix": time.time(),
            "pilot_dir": str(pilot_dir),
            "repo_root": str(repo_root),
            "outputs": outputs,
            "config": {
                "seed": DEFAULT_SEED,
                "bootstrap_reps": DEFAULT_BOOTSTRAP_REPS,
                "stress_reps": DEFAULT_STRESS_REPS,
                "threshold": DEFAULT_THRESHOLD,
                "escalation_seconds_per_flagged_case": DEFAULT_ESCALATION_SECONDS,
                "embedding_model": DEFAULT_EMBEDDING_MODEL,
                "nli_model": DEFAULT_NLI_MODEL,
                "device_cuda_available": bool(torch.cuda.is_available()),
            },
            "artifact_summary": {
                "num_evaluation_rows": int(len(eval_df)),
                "num_scored_rows": int(len(scored_df)),
                "num_labeled_rows": int(scored_df["primary_hallucination_label"].notna().sum()) if "primary_hallucination_label" in scored_df.columns else 0,
                "num_raw_generations": int(len(raw_df)),
                "manifest_created_at": manifest.get("created_at"),
            },
            "backends": {
                "embedding_backend": embedding_backend.backend,
                "embedding_device": embedding_backend.device,
                "nli_backend": "transformer" if nli_scorer.available else "lexical_fallback",
                "nli_device": nli_scorer.device,
            },
            "benchmark_summary": {
                "best_overall_method_pooled": best_overall,
                "best_scp_method_pooled": best_scp,
                "pooled_comparison_table": comparison_df.to_dict(orient="records"),
            },
            "sensitivity_breakdown": breakdown,
            "cost_summary_pooled": pooled_cost_summary,
            "timing_constants": {
                "claim_extraction_seconds_per_text": float(claim_extraction_seconds_per_text),
                "lexical_pair_seconds_per_op": float(lexical_pair_seconds_per_op),
                "cluster_pair_seconds_per_op": float(cluster_seconds_per_op),
                "embedding_pair_seconds_per_op": float(embedding_pair_seconds_per_op),
                "nli_directional_seconds_per_call": float(nli_directional_seconds_per_call),
                "embedding_total_encode_seconds": float(embedding_backend.encode_seconds),
                "embedding_texts_encoded": int(embedding_backend.num_texts_encoded),
                "nli_total_infer_seconds": float(nli_scorer.infer_seconds),
                "nli_directional_calls": int(nli_scorer.num_directional_calls),
            },
            "errors": [],
        }

        safe_json_dump(results, results_path)
        log(f"Wrote {results_path}")
        log("Completed successfully")

    except Exception as e:
        error_payload = {
            "status": "failed",
            "finished_at_unix": time.time(),
            "error": str(e),
            "traceback": traceback.format_exc(),
            "errors": [str(e)],
        }
        try:
            safe_json_dump(error_payload, results_path)
        except Exception:
            pass
        log(f"ERROR: {e}")
        log(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()