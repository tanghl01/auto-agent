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

import inspect
import importlib
import importlib.metadata as md
import json
import math
import os
import pickle
import random
import re
import statistics
import sys
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import numpy as np
except Exception:
    np = None

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, precision_recall_fscore_support
    from sklearn.model_selection import train_test_split
    from sklearn.neighbors import NearestNeighbors
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import LabelEncoder
except Exception:
    TfidfVectorizer = None
    LogisticRegression = None
    accuracy_score = None
    precision_recall_fscore_support = None
    train_test_split = None
    NearestNeighbors = None
    Pipeline = None
    LabelEncoder = None


ROOT = Path(__file__).resolve().parent
TAXONOMY = [
    "optimization instability",
    "data mismatch",
    "insufficient capacity",
    "evaluation artifact",
    "wrong causal assumption",
    "other",
]
NON_OTHER_LABELS = [label for label in TAXONOMY if label != "other"]
RANDOM_SEED = 42


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_jsonl(path: Path) -> List[Any]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def infer_available_files(root: Path) -> Dict[str, List[Path]]:
    files = [p for p in root.iterdir() if p.is_file()]
    buckets: Dict[str, List[Path]] = defaultdict(list)
    for path in files:
        name = path.name.lower()
        if path.suffix in {".jsonl", ".json"}:
            if "failure" in name or "failures" in name:
                buckets["raw_failures"].append(path)
            if "seed" in name or "label" in name or "annot" in name:
                buckets["seed_labels"].append(path)
            if "taxonomy" in name or "mechanism" in name:
                buckets["taxonomy"].append(path)
    return buckets


def inspect_schema(path: Path) -> Dict[str, Any]:
    info: Dict[str, Any] = {"path": str(path), "suffix": path.suffix}
    try:
        obj = load_jsonl(path)[0] if path.suffix == ".jsonl" else load_json(path)
        info["top_type"] = type(obj).__name__
        if isinstance(obj, dict):
            info["keys"] = sorted(obj.keys())
        elif isinstance(obj, list):
            info["length"] = len(obj)
            if obj:
                info["item_type"] = type(obj[0]).__name__
                if isinstance(obj[0], dict):
                    info["item_keys"] = sorted(obj[0].keys())
    except Exception as exc:
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def flatten_strings(value: Any, prefix: str = "") -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if value is None:
        return out
    if isinstance(value, str):
        text = normalize_whitespace(value)
        if text:
            out.append((prefix, text))
        return out
    if isinstance(value, (int, float, bool)):
        out.append((prefix, str(value)))
        return out
    if isinstance(value, list):
        for i, item in enumerate(value):
            child_prefix = f"{prefix}[{i}]" if prefix else f"[{i}]"
            out.extend(flatten_strings(item, child_prefix))
        return out
    if isinstance(value, dict):
        for key, item in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            out.extend(flatten_strings(item, child_prefix))
        return out
    return out


def pick_text_fields(obj: Dict[str, Any]) -> Dict[str, str]:
    candidates = flatten_strings(obj)
    preferred_patterns = [
        "title",
        "summary",
        "abstract",
        "description",
        "failure",
        "error",
        "result",
        "outcome",
        "hypothesis",
        "method",
        "approach",
        "experiment",
        "context",
        "observation",
        "snippet",
        "text",
        "notes",
    ]
    selected: Dict[str, str] = {}
    for key, text in candidates:
        lower_key = key.lower()
        if any(pattern in lower_key for pattern in preferred_patterns):
            selected[key] = text
    if not selected:
        for key, text in candidates[:12]:
            selected[key] = text
    return selected


def derive_failure_parts(obj: Dict[str, Any]) -> Tuple[str, str, str]:
    fields = pick_text_fields(obj)
    hypothesis = []
    context = []
    outcome = []
    for key, text in fields.items():
        k = key.lower()
        if any(token in k for token in ["hypothesis", "attempt", "approach", "method", "idea"]):
            hypothesis.append(text)
        elif any(token in k for token in ["outcome", "result", "error", "failure", "observation"]):
            outcome.append(text)
        else:
            context.append(text)
    if not hypothesis and context:
        hypothesis = context[:1]
        context = context[1:]
    if not outcome and context:
        outcome = context[-1:]
        context = context[:-1]
    return (
        normalize_whitespace(" ".join(hypothesis)),
        normalize_whitespace(" ".join(context)),
        normalize_whitespace(" ".join(outcome)),
    )


def extract_best_text(obj: Any) -> str:
    if isinstance(obj, str):
        return normalize_whitespace(obj)
    if isinstance(obj, dict):
        parts = []
        hypothesis, context, outcome = derive_failure_parts(obj)
        for value in [hypothesis, context, outcome]:
            if value:
                parts.append(value)
        if not parts:
            for _, text in flatten_strings(obj):
                parts.append(text)
        return normalize_whitespace(" ".join(parts))
    return normalize_whitespace(str(obj))


def load_raw_failures(files: List[Path]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    rows: List[Dict[str, Any]] = []
    schema_info: List[Dict[str, Any]] = []
    for path in files:
        schema_info.append(inspect_schema(path))
        try:
            data = load_jsonl(path) if path.suffix == ".jsonl" else load_json(path)
            if isinstance(data, list):
                for idx, item in enumerate(data):
                    if isinstance(item, dict):
                        row = dict(item)
                    else:
                        row = {"text": extract_best_text(item)}
                    row["_source_file"] = path.name
                    row["_source_index"] = idx
                    rows.append(row)
            elif isinstance(data, dict):
                for idx, (_, item) in enumerate(data.items()):
                    if isinstance(item, dict):
                        row = dict(item)
                    else:
                        row = {"text": extract_best_text(item)}
                    row["_source_file"] = path.name
                    row["_source_index"] = idx
                    rows.append(row)
        except Exception:
            continue
    return rows, schema_info


def canonicalize_label(label: Optional[str]) -> Optional[str]:
    if not label:
        return None
    text = normalize_whitespace(label).lower()
    alias_map = {
        "optimization": "optimization instability",
        "optimisation instability": "optimization instability",
        "optimization instability": "optimization instability",
        "training instability": "optimization instability",
        "data mismatch": "data mismatch",
        "domain mismatch": "data mismatch",
        "dataset mismatch": "data mismatch",
        "insufficient capacity": "insufficient capacity",
        "capacity": "insufficient capacity",
        "underfitting": "insufficient capacity",
        "evaluation artifact": "evaluation artifact",
        "metric artifact": "evaluation artifact",
        "evaluation bug": "evaluation artifact",
        "wrong causal assumption": "wrong causal assumption",
        "causal error": "wrong causal assumption",
        "spurious correlation": "wrong causal assumption",
        "other": "other",
    }
    if text in alias_map:
        return alias_map[text]
    for label_name in TAXONOMY:
        if text == label_name:
            return label_name
    return None


def load_seed_examples(files: List[Path]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    seeds: List[Dict[str, Any]] = []
    schema_info: List[Dict[str, Any]] = []
    for path in files:
        schema_info.append(inspect_schema(path))
        try:
            data = load_jsonl(path) if path.suffix == ".jsonl" else load_json(path)
        except Exception:
            continue
        if isinstance(data, dict):
            iterable: Iterable[Any] = data.values()
        else:
            iterable = data if isinstance(data, list) else []
        for idx, item in enumerate(iterable):
            if isinstance(item, str):
                text = normalize_whitespace(item)
                label = None
                meta = {}
            elif isinstance(item, dict):
                text = extract_best_text(item)
                label = None
                for key, value in item.items():
                    if "label" in key.lower() or "mechanism" in key.lower() or key.lower() == "class":
                        label = canonicalize_label(str(value))
                        if label:
                            break
                meta = dict(item)
            else:
                text = extract_best_text(item)
                label = None
                meta = {}
            if text and label:
                seeds.append(
                    {
                        "text": text,
                        "label": label,
                        "_source_file": path.name,
                        "_source_index": idx,
                        "meta": meta,
                    }
                )
    return seeds, schema_info


RULES: Dict[str, List[re.Pattern[str]]] = {
    "optimization instability": [
        re.compile(r"\b(diverg|unstable|oscillat|nan|inf|explode|gradient explosion|gradient vanished|did not converge|convergence issue|loss spike)\b", re.I),
        re.compile(r"\btraining collapsed|mode collapse|numerical instab", re.I),
    ],
    "data mismatch": [
        re.compile(r"\b(domain shift|distribution shift|train-test mismatch|dataset mismatch|out-of-distribution|ood|mismatch between train and eval|label noise|annotation mismatch)\b", re.I),
        re.compile(r"\bdata quality|corrupt data|missing modality|schema mismatch\b", re.I),
    ],
    "insufficient capacity": [
        re.compile(r"\bunderfit|underfitting|capacity bottleneck|too small|not enough parameters|insufficient capacity|limited model size|shallow model\b", re.I),
        re.compile(r"\bfailed to memorize|unable to represent|could not model complexity\b", re.I),
    ],
    "evaluation artifact": [
        re.compile(r"\b(metric bug|evaluation bug|benchmark artifact|label leakage|data leakage|leakage|scoring bug|prompt formatting artifact|measurement artifact)\b", re.I),
        re.compile(r"\bdev set contamination|test contamination|artifact of evaluation\b", re.I),
    ],
    "wrong causal assumption": [
        re.compile(r"\bspurious correlation|wrong causal|causal assumption|confound|confounding|proxy feature|shortcut learning|correlation not causation\b", re.I),
        re.compile(r"\bassumption broke|intervention failed|counterfactual contradicted\b", re.I),
    ],
}


SALVAGE_RULES: Dict[str, List[str]] = {
    "optimization instability": [
        "Reduce learning rate, add warmup, and inspect gradient norms for instability.",
        "Try gradient clipping, better initialization, or numerically stable loss computation.",
        "Shorten training horizon or use a more stable optimizer schedule before scaling back up.",
    ],
    "data mismatch": [
        "Audit train and evaluation distributions and add targeted examples for the shifted slice.",
        "Normalize schemas and label definitions across splits before retraining.",
        "Create a held-out diagnostic slice matching the deployment distribution.",
    ],
    "insufficient capacity": [
        "Increase model capacity or feature richness and test whether training error drops.",
        "Use a stronger backbone or allow longer context if the task requires more expressivity.",
        "Separate capacity limits from optimization issues with a small overfitting test.",
    ],
    "evaluation artifact": [
        "Recompute the metric with a minimal reference implementation and compare sample-level outputs.",
        "Check for leakage, prompt formatting artifacts, or post-processing errors in evaluation.",
        "Create adversarial sanity checks where artifact-driven gains should disappear.",
    ],
    "wrong causal assumption": [
        "Test interventions that break the suspected shortcut and measure whether performance reverses.",
        "Add counterfactual or subgroup diagnostics to distinguish causal signal from proxies.",
        "Reframe the hypothesis around mechanisms that survive controlled perturbations.",
    ],
    "other": [
        "Collect a few manual annotations and refine the taxonomy or rule templates around this pattern.",
        "Write a tighter failure summary so the mechanism can be distinguished from nearby classes.",
    ],
}


def rule_vote(text: str) -> Tuple[Optional[str], float, Dict[str, int]]:
    counts: Dict[str, int] = {}
    for label, patterns in RULES.items():
        counts[label] = sum(1 for pattern in patterns if pattern.search(text))
    best_label = None
    best_score = 0
    for label, count in counts.items():
        if count > best_score:
            best_label = label
            best_score = count
    if best_score <= 0:
        return None, 0.0, counts
    confidence = min(0.55 + 0.18 * best_score, 0.88)
    return best_label, confidence, counts


@dataclass
class ModelBundle:
    vectorizer: Any
    nn: Optional[NearestNeighbors]
    seed_matrix: Any
    seed_labels: List[str]
    classifier: Optional[Any]
    label_encoder: Optional[Any]
    zero_shot: Any
    zero_shot_error: Optional[str]


class SimpleVectorizer:
    def __init__(self, max_features: int = 50000) -> None:
        self.max_features = max_features
        self.vocab: Dict[str, int] = {}
        self.idf: Dict[str, float] = {}

    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r"[a-z0-9_]+", (text or "").lower())

    def fit(self, texts: Sequence[str]) -> "SimpleVectorizer":
        df = Counter()
        docs = []
        for text in texts:
            tokens = self._tokenize(text)
            docs.append(tokens)
            for tok in set(tokens):
                df[tok] += 1
        top = [tok for tok, _ in df.most_common(self.max_features)]
        self.vocab = {tok: i for i, tok in enumerate(top)}
        n_docs = max(1, len(texts))
        self.idf = {tok: math.log((1 + n_docs) / (1 + df[tok])) + 1.0 for tok in self.vocab}
        return self

    def transform(self, texts: Sequence[str]) -> List[Dict[str, float]]:
        rows: List[Dict[str, float]] = []
        for text in texts:
            tf = Counter(tok for tok in self._tokenize(text) if tok in self.vocab)
            total = sum(tf.values()) or 1
            vec = {tok: (count / total) * self.idf[tok] for tok, count in tf.items()}
            rows.append(vec)
        return rows

    def fit_transform(self, texts: Sequence[str]) -> List[Dict[str, float]]:
        self.fit(texts)
        return self.transform(texts)


class SimpleNearestNeighbors:
    def __init__(self, n_neighbors: int = 5) -> None:
        self.n_neighbors = n_neighbors
        self.matrix: List[Dict[str, float]] = []

    def fit(self, matrix: List[Dict[str, float]]) -> "SimpleNearestNeighbors":
        self.matrix = matrix
        return self

    @staticmethod
    def _cosine_distance(a: Dict[str, float], b: Dict[str, float]) -> float:
        if not a or not b:
            return 1.0
        dot = sum(v * b.get(k, 0.0) for k, v in a.items())
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
        if na == 0 or nb == 0:
            return 1.0
        sim = max(0.0, min(1.0, dot / (na * nb)))
        return 1.0 - sim

    def kneighbors(self, query_matrix: List[Dict[str, float]]) -> Tuple[List[List[float]], List[List[int]]]:
        all_distances = []
        all_indices = []
        for query in query_matrix:
            scored = [(self._cosine_distance(query, row), idx) for idx, row in enumerate(self.matrix)]
            scored.sort(key=lambda x: x[0])
            top = scored[: self.n_neighbors]
            all_distances.append([dist for dist, _ in top])
            all_indices.append([idx for _, idx in top])
        return all_distances, all_indices


def try_load_zero_shot() -> Tuple[Any, Optional[str], Dict[str, str]]:
    version_info = {}
    try:
        version_info["transformers"] = md.version("transformers")
    except Exception:
        version_info["transformers"] = "unknown"
    try:
        transformers = importlib.import_module("transformers")
        pipe = getattr(transformers, "pipeline")
        try:
            pipeline_sig = str(inspect.signature(pipe))
        except Exception:
            pipeline_sig = "unknown"
        version_info["pipeline_signature"] = pipeline_sig
        model_candidates = [
            os.environ.get("ZERO_SHOT_MODEL"),
            "facebook/bart-large-mnli",
            "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli",
        ]
        for candidate in model_candidates:
            if not candidate:
                continue
            try:
                kwargs = {"task": "zero-shot-classification", "model": candidate, "local_files_only": True}
                zero_shot = pipe(**kwargs)
                version_info["loaded_model"] = candidate
                return zero_shot, None, version_info
            except Exception:
                continue
        return None, "no local zero-shot model available", version_info
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}", version_info


def fit_models(seeds: List[Dict[str, Any]]) -> ModelBundle:
    texts = [row["text"] for row in seeds]
    labels = [row["label"] for row in seeds]
    if TfidfVectorizer is not None:
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=1,
            max_features=50000,
            strip_accents="unicode",
            lowercase=True,
        )
    else:
        vectorizer = SimpleVectorizer(max_features=50000)
    seed_matrix = vectorizer.fit_transform(texts) if texts else None
    nn = None
    if seeds:
        if NearestNeighbors is not None:
            nn = NearestNeighbors(metric="cosine", n_neighbors=min(5, len(seeds)))
        else:
            nn = SimpleNearestNeighbors(n_neighbors=min(5, len(seeds)))
        nn.fit(seed_matrix)
    classifier = None
    label_encoder = None
    if (
        TfidfVectorizer is not None
        and LogisticRegression is not None
        and Pipeline is not None
        and LabelEncoder is not None
        and len(set(labels)) >= 2
        and len(seeds) >= 12
    ):
        label_encoder = LabelEncoder()
        y = label_encoder.fit_transform(labels)
        base_clf = LogisticRegression(
            random_state=RANDOM_SEED,
            max_iter=2000,
            class_weight="balanced",
            multi_class="auto",
        )
        classifier = Pipeline([("tfidf", vectorizer), ("clf", base_clf)])
        classifier.fit(texts, y)
    zero_shot, zero_shot_error, _ = try_load_zero_shot()
    return ModelBundle(
        vectorizer=vectorizer,
        nn=nn,
        seed_matrix=seed_matrix,
        seed_labels=labels,
        classifier=classifier,
        label_encoder=label_encoder,
        zero_shot=zero_shot,
        zero_shot_error=zero_shot_error,
    )


def nearest_seed_signal(bundle: ModelBundle, text: str) -> Tuple[Optional[str], float, List[Dict[str, Any]]]:
    if bundle.nn is None or bundle.seed_matrix is None or not text:
        return None, 0.0, []
    query = bundle.vectorizer.transform([text])
    distances, indices = bundle.nn.kneighbors(query)
    neighbors = []
    weighted = defaultdict(float)
    for dist, idx in zip(distances[0], indices[0]):
        label = bundle.seed_labels[int(idx)]
        sim = max(0.0, 1.0 - float(dist))
        weighted[label] += sim
        neighbors.append({"index": int(idx), "label": label, "similarity": round(sim, 4)})
    if not weighted:
        return None, 0.0, neighbors
    best_label, best_weight = max(weighted.items(), key=lambda x: x[1])
    total = sum(weighted.values()) or 1.0
    confidence = min(0.92, 0.45 + 0.5 * (best_weight / total))
    return best_label, confidence, neighbors


def classifier_signal(bundle: ModelBundle, text: str) -> Tuple[Optional[str], float]:
    if bundle.classifier is None or bundle.label_encoder is None or not text:
        return None, 0.0
    probs = bundle.classifier.predict_proba([text])[0]
    idx = max(range(len(probs)), key=lambda i: probs[i])
    label = bundle.label_encoder.inverse_transform([idx])[0]
    return str(label), float(probs[idx])


def zero_shot_signal(bundle: ModelBundle, text: str) -> Tuple[Optional[str], float]:
    if bundle.zero_shot is None or not text:
        return None, 0.0
    try:
        output = bundle.zero_shot(
            sequences=text,
            candidate_labels=TAXONOMY,
            hypothesis_template="This failure is primarily caused by {}.",
            multi_label=False,
        )
        labels = output.get("labels") or []
        scores = output.get("scores") or []
        if labels and scores:
            return canonicalize_label(labels[0]) or labels[0], float(scores[0])
    except Exception:
        return None, 0.0
    return None, 0.0


def combine_signals(
    text: str,
    bundle: ModelBundle,
) -> Tuple[str, float, Dict[str, Any]]:
    rule_label, rule_conf, rule_counts = rule_vote(text)
    nn_label, nn_conf, neighbors = nearest_seed_signal(bundle, text)
    clf_label, clf_conf = classifier_signal(bundle, text)
    zs_label, zs_conf = zero_shot_signal(bundle, text)

    weighted = defaultdict(float)
    trace: Dict[str, Any] = {
        "rule": {"label": rule_label, "confidence": rule_conf, "counts": rule_counts},
        "nearest_seed": {"label": nn_label, "confidence": nn_conf, "neighbors": neighbors[:3]},
        "classifier": {"label": clf_label, "confidence": clf_conf},
        "zero_shot": {"label": zs_label, "confidence": zs_conf},
    }
    if rule_label:
        weighted[rule_label] += 0.42 * rule_conf
    if nn_label:
        weighted[nn_label] += 0.34 * nn_conf
    if clf_label:
        weighted[clf_label] += 0.24 * clf_conf
    if zs_label:
        weighted[zs_label] += 0.18 * zs_conf

    if not weighted:
        return "other", 0.2, trace
    label, score = max(weighted.items(), key=lambda x: x[1])
    confidence = max(0.2, min(0.97, score))
    if label == "other":
        confidence = min(confidence, 0.75)
    if confidence < 0.42:
        label = "other"
        confidence = max(confidence, 0.35)
    return label, confidence, trace


def salvage_directions(label: str, text: str) -> List[str]:
    suggestions = list(SALVAGE_RULES.get(label, SALVAGE_RULES["other"]))
    if re.search(r"\bsmall data|few-shot|low resource\b", text, re.I):
        suggestions.append("Run a low-data ablation to separate data scarcity from the inferred mechanism.")
    if re.search(r"\bmetric|benchmark|eval\b", text, re.I) and label != "evaluation artifact":
        suggestions.append("Double-check whether the apparent failure is amplified by metric choice or evaluation setup.")
    seen = set()
    deduped = []
    for item in suggestions:
        if item not in seen:
            deduped.append(item)
            seen.add(item)
    return deduped[:3]


def structured_failure(row: Dict[str, Any], bundle: ModelBundle) -> Dict[str, Any]:
    hypothesis, context, outcome = derive_failure_parts(row)
    full_text = extract_best_text(row)
    label, confidence, trace = combine_signals(full_text, bundle)
    structured = {
        "source_file": row.get("_source_file"),
        "source_index": row.get("_source_index"),
        "hypothesis_attempted": hypothesis or full_text[:400],
        "experimental_context": context,
        "failure_outcome": outcome or full_text[:400],
        "inferred_mechanism": label,
        "confidence": round(float(confidence), 4),
        "salvage_directions": salvage_directions(label, full_text),
        "raw_text": full_text,
        "label_trace": trace,
    }
    return structured


def build_label_dataset(
    structured_rows: List[Dict[str, Any]],
    seeds: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    examples: List[Dict[str, Any]] = []
    for seed in seeds:
        examples.append(
            {
                "text": seed["text"],
                "label": seed["label"],
                "split": "train",
                "source": "manual_seed",
            }
        )
    pseudo = [
        row for row in structured_rows
        if row["inferred_mechanism"] != "other" and row["confidence"] >= 0.58
    ]
    pseudo_sorted = sorted(pseudo, key=lambda x: (-x["confidence"], x["source_file"] or "", x["source_index"] or -1))
    for row in pseudo_sorted:
        examples.append(
            {
                "text": row["raw_text"],
                "label": row["inferred_mechanism"],
                "split": "train",
                "source": "pseudo_label",
            }
        )

    by_label: Dict[str, List[int]] = defaultdict(list)
    for idx, ex in enumerate(examples):
        by_label[ex["label"]].append(idx)
    rng = random.Random(RANDOM_SEED)
    for label, indices in by_label.items():
        rng.shuffle(indices)
        n = len(indices)
        dev_n = max(1, int(round(0.1 * n))) if n >= 5 else 0
        test_n = max(1, int(round(0.1 * n))) if n >= 8 else 0
        for idx in indices[:dev_n]:
            examples[idx]["split"] = "dev"
        for idx in indices[dev_n:dev_n + test_n]:
            examples[idx]["split"] = "test"

    split_counts = Counter(ex["split"] for ex in examples)
    label_counts = Counter(ex["label"] for ex in examples)
    return examples, {
        "dataset_size": len(examples),
        "split_counts": dict(split_counts),
        "label_counts": dict(label_counts),
    }


def build_embedding_index(structured_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    texts = [row["raw_text"] for row in structured_rows]
    if TfidfVectorizer is not None:
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=1,
            max_features=50000,
            strip_accents="unicode",
            lowercase=True,
        )
    else:
        vectorizer = SimpleVectorizer(max_features=50000)
    matrix = vectorizer.fit_transform(texts) if texts else None
    metadata = [
        {
            "row_id": idx,
            "source_file": row["source_file"],
            "source_index": row["source_index"],
            "mechanism": row["inferred_mechanism"],
            "confidence": row["confidence"],
        }
        for idx, row in enumerate(structured_rows)
    ]
    if matrix is None:
        return {"num_items": 0}
    if NearestNeighbors is not None:
        nn = NearestNeighbors(metric="cosine", n_neighbors=min(10, len(texts)))
    else:
        nn = SimpleNearestNeighbors(n_neighbors=min(10, len(texts)))
    nn.fit(matrix)
    with (ROOT / "retrieval_corpus.vectorizer.pkl").open("wb") as f:
        pickle.dump(vectorizer, f)
    with (ROOT / "retrieval_corpus.nn.pkl").open("wb") as f:
        pickle.dump(nn, f)
    if np is not None and hasattr(matrix, "toarray"):
        np.savez_compressed(
            ROOT / "retrieval_corpus_embeddings.npz",
            data=matrix.toarray().astype(np.float32),
        )
        matrix_path = "retrieval_corpus_embeddings.npz"
    else:
        with (ROOT / "retrieval_corpus_embeddings.pkl").open("wb") as f:
            pickle.dump(matrix, f)
        matrix_path = "retrieval_corpus_embeddings.pkl"
    write_json(ROOT / "retrieval_corpus_metadata.json", metadata)
    return {
        "num_items": len(texts),
        "vectorizer_path": "retrieval_corpus.vectorizer.pkl",
        "nn_index_path": "retrieval_corpus.nn.pkl",
        "embedding_matrix_path": matrix_path,
        "metadata_path": "retrieval_corpus_metadata.json",
    }


def evaluate_seed_classifier(seeds: List[Dict[str, Any]]) -> Dict[str, Any]:
    if (
        TfidfVectorizer is None
        or LogisticRegression is None
        or Pipeline is None
        or train_test_split is None
        or accuracy_score is None
        or precision_recall_fscore_support is None
    ):
        return {
            "status": "skipped",
            "reason": "scikit-learn is unavailable in the active python interpreter",
        }
    if len(seeds) < 12 or len(set(seed["label"] for seed in seeds)) < 2:
        return {
            "status": "skipped",
            "reason": "not enough labeled seeds for holdout evaluation",
        }
    texts = [seed["text"] for seed in seeds]
    labels = [seed["label"] for seed in seeds]
    try:
        train_texts, test_texts, train_labels, test_labels = train_test_split(
            texts,
            labels,
            test_size=0.25,
            random_state=RANDOM_SEED,
            stratify=labels if min(Counter(labels).values()) >= 2 else None,
        )
    except ValueError:
        return {
            "status": "skipped",
            "reason": "could not make stratified split from seeds",
        }
    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=50000)),
            (
                "clf",
                LogisticRegression(
                    random_state=RANDOM_SEED,
                    max_iter=2000,
                    class_weight="balanced",
                    multi_class="auto",
                ),
            ),
        ]
    )
    pipeline.fit(train_texts, train_labels)
    preds = pipeline.predict(test_texts)
    pr, rc, f1, _ = precision_recall_fscore_support(
        test_labels,
        preds,
        average="macro",
        zero_division=0,
    )
    return {
        "status": "ok",
        "num_train": len(train_texts),
        "num_test": len(test_texts),
        "accuracy": round(float(accuracy_score(test_labels, preds)), 4),
        "macro_precision": round(float(pr), 4),
        "macro_recall": round(float(rc), 4),
        "macro_f1": round(float(f1), 4),
    }


def maybe_emit_research_seed(
    structured_rows: List[Dict[str, Any]],
    evaluation: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    if not structured_rows:
        return None
    counts = Counter(row["inferred_mechanism"] for row in structured_rows)
    total_non_other = sum(count for label, count in counts.items() if label != "other")
    if total_non_other == 0:
        return None
    dominant_label, dominant_count = max(
        ((label, count) for label, count in counts.items() if label != "other"),
        key=lambda x: x[1],
    )
    share = dominant_count / max(1, total_non_other)
    if share < 0.72:
        return None
    summary = (
        f"{dominant_label} accounts for {dominant_count} of {total_non_other} non-other "
        f"failures ({share:.1%}), which may indicate a concentrated bottleneck rather than a diverse failure mix."
    )
    return {
        "title": f"Failure concentration around {dominant_label}",
        "summary": summary,
        "seed_type": "concentrated_negative_result",
        "trigger": {
            "dominant_label": dominant_label,
            "dominant_count": dominant_count,
            "non_other_count": total_non_other,
            "share": round(share, 4),
            "seed_eval": evaluation,
        },
        "follow_up_questions": [
            "Does this concentration persist after manual relabeling of a stratified sample?",
            "Are current experiments mostly probing one bottleneck while missing others in the taxonomy?",
            "Would targeted interventions for this mechanism unlock a large fraction of stalled ideas?",
        ],
        "tags": ["failure-analysis", "mechanism-labeling", dominant_label],
        "confidence": round(min(0.85, 0.45 + share / 2), 4),
        "evidence_paths": [
            "failures_structured.jsonl",
            "mechanism_label_dataset.jsonl",
            "results.json",
        ],
    }


def collect_runtime_info() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "python_version": sys.version,
        "cwd": str(Path.cwd()),
        "project_root": str(ROOT),
    }
    for pkg in ["numpy", "scikit-learn", "transformers", "datasets", "accelerate", "peft", "torch", "pandas"]:
        try:
            info[pkg] = md.version(pkg)
        except Exception:
            info[pkg] = None
    try:
        transformers = importlib.import_module("transformers")
        ta = getattr(transformers, "TrainingArguments", None)
        if ta is not None:
            info["training_arguments_signature"] = str(inspect.signature(ta.__init__))
    except Exception as exc:
        info["training_arguments_signature_error"] = f"{type(exc).__name__}: {exc}"
    return info


def ensure_minimal_outputs_when_missing(results: Dict[str, Any]) -> None:
    write_jsonl(ROOT / "failures_structured.jsonl", [])
    write_jsonl(ROOT / "mechanism_label_dataset.jsonl", [])
    write_json(ROOT / "retrieval_corpus_metadata.json", [])
    write_json(ROOT / "results.json", results)


def main() -> int:
    random.seed(RANDOM_SEED)
    if np is not None:
        np.random.seed(RANDOM_SEED)

    results: Dict[str, Any] = {
        "status": "started",
        "runtime": collect_runtime_info(),
    }

    try:
        safe_print("Inspecting input files...")
        buckets = infer_available_files(ROOT)
        schema_summary = {
            key: [inspect_schema(path) for path in paths]
            for key, paths in buckets.items()
        }
        results["discovered_files"] = {key: [path.name for path in paths] for key, paths in buckets.items()}
        results["schema_summary"] = schema_summary

        raw_failures, raw_schema = load_raw_failures(buckets.get("raw_failures", []))
        seeds, seed_schema = load_seed_examples(buckets.get("seed_labels", []))
        results["raw_failure_schema"] = raw_schema
        results["seed_schema"] = seed_schema
        results["num_raw_failures"] = len(raw_failures)
        results["num_seed_examples"] = len(seeds)

        if not raw_failures:
            results.update(
                {
                    "status": "error",
                    "error": "No raw failure input files were found in the task directory.",
                    "expected_like": ["failures_raw.jsonl"],
                }
            )
            ensure_minimal_outputs_when_missing(results)
            safe_print("No raw failures found. Wrote empty outputs and results.json.")
            return 0

        if not seeds:
            safe_print("No labeled seed file found. Falling back to rules and unsupervised similarity only.")
        else:
            safe_print(f"Loaded {len(seeds)} labeled seeds.")

        bundle = fit_models(seeds) if seeds else ModelBundle(
            vectorizer=(TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=50000) if TfidfVectorizer is not None else SimpleVectorizer(max_features=50000)),
            nn=None,
            seed_matrix=None,
            seed_labels=[],
            classifier=None,
            label_encoder=None,
            zero_shot=None,
            zero_shot_error="skipped because no seed labels were loaded",
        )

        if not seeds:
            bundle.vectorizer.fit([extract_best_text(row) for row in raw_failures if extract_best_text(row)] or ["placeholder"])

        structured_rows = []
        for idx, row in enumerate(raw_failures, start=1):
            if idx % 25 == 0 or idx == len(raw_failures):
                safe_print(f"Structuring failures: {idx}/{len(raw_failures)}")
            structured_rows.append(structured_failure(row, bundle))
        write_jsonl(ROOT / "failures_structured.jsonl", structured_rows)

        label_dataset, label_dataset_stats = build_label_dataset(structured_rows, seeds)
        write_jsonl(ROOT / "mechanism_label_dataset.jsonl", label_dataset)

        retrieval_stats = build_embedding_index(structured_rows)
        eval_stats = evaluate_seed_classifier(seeds)

        non_other_structured = [
            row for row in structured_rows if row["inferred_mechanism"] != "other"
        ]
        high_conf_non_other = [
            row for row in non_other_structured if row["confidence"] >= 0.58
        ]
        label_counts = Counter(row["inferred_mechanism"] for row in structured_rows)
        confidence_summary = {
            "mean_confidence": round(float((np.mean([row["confidence"] for row in structured_rows]) if np is not None else statistics.mean([row["confidence"] for row in structured_rows]))), 4) if structured_rows else 0.0,
            "median_confidence": round(float((np.median([row["confidence"] for row in structured_rows]) if np is not None else statistics.median([row["confidence"] for row in structured_rows]))), 4) if structured_rows else 0.0,
        }

        results.update(
            {
                "status": "ok",
                "label_counts": dict(label_counts),
                "non_other_count": len(non_other_structured),
                "high_confidence_non_other_count": len(high_conf_non_other),
                "confidence_summary": confidence_summary,
                "label_dataset": label_dataset_stats,
                "retrieval_index": retrieval_stats,
                "seed_holdout_eval": eval_stats,
                "zero_shot_status": {
                    "available": bundle.zero_shot is not None,
                    "error": bundle.zero_shot_error,
                },
                "success_criteria_check": {
                    "at_least_150_non_other": len(non_other_structured) >= 150,
                    "precision_spot_check_possible": len(non_other_structured) >= 30,
                    "precision_target_note": "Requires manual spot-check on 30 samples; script reports proxy holdout metrics when seeds exist.",
                },
                "outputs": {
                    "failures_structured": "failures_structured.jsonl",
                    "mechanism_label_dataset": "mechanism_label_dataset.jsonl",
                    "retrieval_index_files": retrieval_stats,
                },
            }
        )

        research_seed = maybe_emit_research_seed(structured_rows, eval_stats)
        if research_seed:
            write_json(ROOT / "research_seed.json", research_seed)
            results["research_seed"] = research_seed

        write_json(ROOT / "results.json", results)
        safe_print("Finished. Outputs saved to current directory.")
        return 0
    except Exception as exc:
        results.update(
            {
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            }
        )
        write_json(ROOT / "results.json", results)
        safe_print(f"Pipeline failed: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())