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

import hashlib
import html
import inspect
import importlib
import importlib.metadata as md
import json
import os
import random
import re
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROBLEMS_PATH = ROOT / "problems.jsonl"
FAILURES_PATH = ROOT / "failures_raw.jsonl"
SPLIT_PATH = ROOT / "split_manifest.json"
RESULTS_PATH = ROOT / "results.json"
RESEARCH_SEED_PATH = ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = ROOT / "research_seeds.json"

RANDOM_SEED = 42
random.seed(RANDOM_SEED)

TOPIC_SEEDS = [
    "robustness",
    "adversarial examples",
    "distribution shift",
    "out-of-distribution detection",
    "calibration",
    "uncertainty estimation",
    "retrieval augmented generation",
    "dense retrieval",
    "reranking",
    "knowledge distillation",
    "model compression",
    "quantization",
    "pruning",
    "federated learning",
    "privacy preserving machine learning",
    "differential privacy",
    "reinforcement learning from human feedback",
    "offline reinforcement learning",
    "safe reinforcement learning",
    "imitation learning",
    "multimodal grounding",
    "vision language models",
    "image captioning",
    "visual question answering",
    "speech recognition",
    "text to speech",
    "machine translation",
    "summarization",
    "long context language models",
    "hallucination mitigation",
    "tool use in language models",
    "chain of thought reasoning",
    "prompt optimization",
    "instruction tuning",
    "preference optimization",
    "continual learning",
    "catastrophic forgetting",
    "meta learning",
    "few shot learning",
    "self supervised learning",
    "contrastive learning",
    "representation learning",
    "domain adaptation",
    "domain generalization",
    "graph neural networks",
    "causal representation learning",
    "time series forecasting",
    "anomaly detection",
    "recommendation systems",
    "ranking fairness",
    "algorithmic fairness",
    "medical imaging",
    "drug discovery machine learning",
    "protein language models",
    "robot learning",
    "sim2real transfer",
    "diffusion models",
    "generative video models",
    "dataset curation",
    "benchmark contamination",
]

NEGATIVE_CUES = [
    "fail",
    "failed",
    "fails",
    "failing",
    "failure",
    "unstable",
    "instability",
    "did not improve",
    "does not improve",
    "no improvement",
    "not improve",
    "collapse",
    "collapsed",
    "collapses",
    "overfit",
    "overfitting",
    "brittle",
    "degrade",
    "degraded",
    "degrades",
    "worse",
    "underperform",
    "underperformed",
    "underperforms",
    "negative result",
    "limitation",
    "limitations",
    "challenge",
    "challenging",
    "poor performance",
    "plateau",
    "saturate",
    "saturated",
    "suffers",
    "suffer",
    "hard to train",
    "didn't work",
    "doesn't work",
    "not robust",
]

POSITIVE_CUES = [
    "improve",
    "improved",
    "improves",
    "outperform",
    "outperformed",
    "outperforms",
    "state of the art",
    "better",
    "gain",
    "gains",
    "achieve",
    "achieves",
    "achieved",
    "effective",
    "strong",
]

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "into",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "this",
    "to",
    "we",
    "with",
    "using",
    "via",
    "based",
    "toward",
    "towards",
    "our",
    "can",
    "than",
    "these",
    "those",
    "across",
    "over",
    "under",
    "into",
    "without",
}

GITHUB_REPOS = [
    {"repo": "huggingface/transformers", "tags": ["instruction tuning", "summarization", "text generation", "translation", "language models"]},
    {"repo": "huggingface/trl", "tags": ["reinforcement learning from human feedback", "preference optimization", "instruction tuning"]},
    {"repo": "EleutherAI/lm-evaluation-harness", "tags": ["benchmark contamination", "long context language models", "reasoning", "evaluation"]},
    {"repo": "stanfordnlp/dspy", "tags": ["tool use in language models", "prompt optimization", "retrieval augmented generation"]},
    {"repo": "langchain-ai/langchain", "tags": ["retrieval augmented generation", "tool use in language models", "agents"]},
    {"repo": "deepset-ai/haystack", "tags": ["retrieval augmented generation", "dense retrieval", "reranking"]},
    {"repo": "facebookresearch/faiss", "tags": ["dense retrieval", "nearest neighbor search", "retrieval augmented generation"]},
    {"repo": "UKPLab/sentence-transformers", "tags": ["dense retrieval", "representation learning", "contrastive learning"]},
    {"repo": "microsoft/LoRA", "tags": ["model compression", "instruction tuning", "parameter efficient tuning"]},
    {"repo": "huggingface/peft", "tags": ["model compression", "instruction tuning", "preference optimization"]},
    {"repo": "Lightning-AI/pytorch-lightning", "tags": ["training stability", "distributed training", "self supervised learning"]},
    {"repo": "open-mmlab/mmsegmentation", "tags": ["domain adaptation", "medical imaging", "robustness"]},
    {"repo": "open-mmlab/mmdetection", "tags": ["robustness", "domain adaptation", "vision"]},
    {"repo": "facebookresearch/detectron2", "tags": ["vision", "domain adaptation", "robustness"]},
    {"repo": "facebookresearch/fairseq", "tags": ["machine translation", "speech recognition", "summarization"]},
    {"repo": "OpenNMT/OpenNMT-py", "tags": ["machine translation", "summarization"]},
    {"repo": "ray-project/ray", "tags": ["offline reinforcement learning", "safe reinforcement learning", "imitation learning"]},
    {"repo": "DLR-RM/stable-baselines3", "tags": ["offline reinforcement learning", "safe reinforcement learning", "imitation learning"]},
    {"repo": "openai/spinningup", "tags": ["reinforcement learning", "safe reinforcement learning"]},
    {"repo": "berkeleydeeprlcourse/homework", "tags": ["offline reinforcement learning", "imitation learning"]},
    {"repo": "google-research/federated", "tags": ["federated learning", "differential privacy"]},
    {"repo": "pytorch/opacus", "tags": ["differential privacy", "privacy preserving machine learning"]},
    {"repo": "TensorSpeech/TensorFlowASR", "tags": ["speech recognition"]},
    {"repo": "mozilla/TTS", "tags": ["text to speech"]},
    {"repo": "OpenGVLab/InternVL", "tags": ["vision language models", "multimodal grounding", "visual question answering"]},
    {"repo": "haotian-liu/LLaVA", "tags": ["vision language models", "multimodal grounding", "visual question answering"]},
    {"repo": "facebookresearch/ImageBind", "tags": ["multimodal grounding", "representation learning"]},
    {"repo": "CompVis/latent-diffusion", "tags": ["diffusion models", "image generation"]},
    {"repo": "huggingface/diffusers", "tags": ["diffusion models", "generative video models"]},
    {"repo": "graphdeeplearning/graphtransformer", "tags": ["graph neural networks", "representation learning"]},
    {"repo": "pyg-team/pytorch_geometric", "tags": ["graph neural networks"]},
    {"repo": "sktime/sktime", "tags": ["time series forecasting", "anomaly detection"]},
    {"repo": "Nixtla/neuralforecast", "tags": ["time series forecasting"]},
    {"repo": "NVIDIA/DeepLearningExamples", "tags": ["medical imaging", "speech recognition", "recommendation systems"]},
    {"repo": "microsoft/recommenders", "tags": ["recommendation systems", "ranking fairness"]},
    {"repo": "Trusted-AI/AIF360", "tags": ["algorithmic fairness", "ranking fairness"]},
    {"repo": "facebookresearch/DomainBed", "tags": ["domain generalization", "distribution shift"]},
    {"repo": "google-research/vision_transformer", "tags": ["robustness", "representation learning"]},
    {"repo": "google-research/t5x", "tags": ["instruction tuning", "summarization", "translation"]},
    {"repo": "openai/evals", "tags": ["benchmark contamination", "tool use in language models", "evaluation"]},
]


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def now_ts():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def normalize_ws(text):
    return re.sub(r"\s+", " ", (text or "").strip())


def normalize_for_key(text):
    text = normalize_ws(text).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def stable_hash(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def slugify(text, max_len=80):
    base = normalize_for_key(text)
    if not base:
        base = "item"
    return base[:max_len].strip("-") or "item"


def json_dumps(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def write_json(path, obj):
    path.write_text(json_dumps(obj) + "\n", encoding="utf-8")


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json_dumps(record) + "\n")


def append_error(errors, stage, exc, extra=None):
    entry = {
        "stage": stage,
        "error_type": type(exc).__name__,
        "message": str(exc),
        "time": now_ts(),
    }
    if extra:
        entry["extra"] = extra
    errors.append(entry)


def inspect_environment():
    env = {
        "python_version": sys.version,
        "platform": sys.platform,
        "cwd": str(Path.cwd()),
        "root": str(ROOT),
        "packages": {},
        "signatures": {},
    }
    for package_name in ["numpy", "pandas", "sklearn", "torch", "transformers", "datasets", "accelerate", "peft"]:
        try:
            env["packages"][package_name] = md.version(package_name)
        except md.PackageNotFoundError:
            env["packages"][package_name] = None
    for dotted in ["json.dumps", "urllib.request.urlopen"]:
        try:
            module_name, attr_name = dotted.rsplit(".", 1)
            obj = getattr(importlib.import_module(module_name), attr_name)
            env["signatures"][dotted] = str(inspect.signature(obj))
        except Exception:
            env["signatures"][dotted] = None
    return env


def http_get_json(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        body = resp.read().decode(charset, errors="replace")
    return json.loads(body)


def http_get_text(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def clean_abstract_inverted_index(index):
    if not isinstance(index, dict):
        return ""
    size = max((max(pos) for pos in index.values() if pos), default=-1) + 1
    if size <= 0:
        return ""
    words = [""] * size
    for token, positions in index.items():
        for pos in positions:
            if 0 <= pos < size:
                words[pos] = token
    return normalize_ws(" ".join(words))


def sentence_split(text):
    text = normalize_ws(text)
    if not text:
        return []
    text = re.sub(r"([.!?])([A-Z])", r"\1 \2", text)
    parts = re.split(r"(?:(?<=[.!?])\s+|(?<=;)\s+)", text)
    return [normalize_ws(part) for part in parts if normalize_ws(part)]


def contains_negative_cue(text):
    low = text.lower()
    return any(cue in low for cue in NEGATIVE_CUES)


def contains_positive_cue(text):
    low = text.lower()
    return any(cue in low for cue in POSITIVE_CUES)


def extract_tags(*texts, limit=12):
    tokens = []
    for text in texts:
        for token in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", (text or "").lower()):
            if token in STOPWORDS:
                continue
            if token.isdigit():
                continue
            tokens.append(token)
    counts = Counter(tokens)
    return [token for token, _ in counts.most_common(limit)]


def openalex_query(topic, per_page=5, page=1, mailto=None):
    params = {
        "search": topic,
        "sort": "cited_by_count:desc",
        "page": page,
        "per-page": per_page,
    }
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    headers = {"User-Agent": f"pilot-corpus-builder/1.0 ({mailto})" if mailto else "pilot-corpus-builder/1.0"}
    return http_get_json(url, headers=headers)


def arxiv_query(topic, max_results=4):
    params = {
        "search_query": f'all:"{topic}"',
        "start": 0,
        "max_results": max_results,
        "sortBy": "relevance",
        "sortOrder": "descending",
    }
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    xml_text = http_get_text(url, headers={"User-Agent": "pilot-corpus-builder/1.0"})
    root = ET.fromstring(xml_text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = []
    for entry in root.findall("atom:entry", ns):
        title = normalize_ws(entry.findtext("atom:title", default="", namespaces=ns))
        abstract = normalize_ws(entry.findtext("atom:summary", default="", namespaces=ns))
        url = normalize_ws(entry.findtext("atom:id", default="", namespaces=ns))
        published = normalize_ws(entry.findtext("atom:published", default="", namespaces=ns))
        authors = [
            normalize_ws(author.findtext("atom:name", default="", namespaces=ns))
            for author in entry.findall("atom:author", ns)
        ]
        entries.append(
            {
                "title": title,
                "abstract": abstract,
                "url": url,
                "published": published,
                "authors": [a for a in authors if a],
            }
        )
    return entries


def fetch_problem_records(topic, target_count=4, mailto=None, errors=None):
    records = []
    seen = set()
    errors = errors if errors is not None else []
    try:
        data = openalex_query(topic, per_page=target_count + 2, page=1, mailto=mailto)
        for work in data.get("results", []):
            title = normalize_ws(work.get("title"))
            abstract = clean_abstract_inverted_index(work.get("abstract_inverted_index"))
            if not title or not abstract:
                continue
            key = normalize_for_key(title)
            if key in seen:
                continue
            seen.add(key)
            year = work.get("publication_year")
            primary_location = work.get("primary_location") or {}
            landing_url = primary_location.get("landing_page_url") or work.get("id")
            pdf_url = None
            if primary_location.get("pdf_url"):
                pdf_url = primary_location.get("pdf_url")
            authors = []
            for authorship in work.get("authorships", []):
                author_obj = authorship.get("author") or {}
                name = normalize_ws(author_obj.get("display_name"))
                if name:
                    authors.append(name)
            concepts = [c.get("display_name") for c in work.get("concepts", []) if c.get("display_name")]
            record = {
                "problem_id": f"problem-{slugify(topic, 32)}-{stable_hash(title.lower())}",
                "topic": topic,
                "title": title,
                "abstract": abstract,
                "authors": authors[:12],
                "year": year,
                "paper_source": "openalex",
                "source_url": landing_url,
                "paper_url": landing_url,
                "pdf_url": pdf_url,
                "openalex_id": work.get("id"),
                "citation_count": work.get("cited_by_count"),
                "concepts": concepts[:10],
                "keywords": extract_tags(topic, title, abstract, " ".join(concepts)),
            }
            records.append(record)
            if len(records) >= target_count:
                break
    except Exception as exc:
        append_error(errors, "openalex_query", exc, {"topic": topic})
    if len(records) < target_count:
        try:
            for item in arxiv_query(topic, max_results=max(2, target_count - len(records))):
                title = normalize_ws(item.get("title"))
                abstract = normalize_ws(item.get("abstract"))
                if not title or not abstract:
                    continue
                key = normalize_for_key(title)
                if key in seen:
                    continue
                seen.add(key)
                record = {
                    "problem_id": f"problem-{slugify(topic, 32)}-{stable_hash(title.lower())}",
                    "topic": topic,
                    "title": title,
                    "abstract": abstract,
                    "authors": item.get("authors", [])[:12],
                    "year": int(item["published"][:4]) if item.get("published", "")[:4].isdigit() else None,
                    "paper_source": "arxiv",
                    "source_url": item.get("url"),
                    "paper_url": item.get("url"),
                    "pdf_url": item.get("url").replace("/abs/", "/pdf/") if item.get("url") else None,
                    "openalex_id": None,
                    "citation_count": None,
                    "concepts": [],
                    "keywords": extract_tags(topic, title, abstract),
                }
                records.append(record)
                if len(records) >= target_count:
                    break
        except Exception as exc:
            append_error(errors, "arxiv_query", exc, {"topic": topic})
    return records


def select_repo_targets(topics, limit=24):
    topic_terms = {normalize_for_key(topic).replace("-", " ") for topic in topics}
    scored = []
    for repo in GITHUB_REPOS:
        tags = repo.get("tags", [])
        joined = " ".join(tags).lower()
        score = 0
        for topic in topic_terms:
            words = set(topic.split())
            score += sum(1 for word in words if word and word in joined)
        scored.append((score, repo))
    scored.sort(key=lambda item: (-item[0], item[1]["repo"]))
    chosen = [repo for score, repo in scored if score > 0][:limit]
    if len(chosen) < limit:
        existing = {repo["repo"] for repo in chosen}
        for _, repo in scored:
            if repo["repo"] not in existing:
                chosen.append(repo)
                existing.add(repo["repo"])
            if len(chosen) >= limit:
                break
    return chosen


def github_api_json(path, timeout=30):
    url = "https://api.github.com" + path
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "pilot-corpus-builder/1.0",
    }
    return http_get_json(url, headers=headers, timeout=timeout)


def fetch_repo_readme(owner, repo):
    try:
        meta = github_api_json(f"/repos/{owner}/{repo}/readme")
        download_url = meta.get("download_url")
        html_url = meta.get("html_url")
        if download_url:
            return {
                "text": http_get_text(download_url, headers={"User-Agent": "pilot-corpus-builder/1.0"}),
                "source_url": html_url or download_url,
            }
    except Exception:
        pass
    for branch in ["main", "master"]:
        for name in ["README.md", "README.rst", "README.txt", "README"]:
            raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{name}"
            try:
                text = http_get_text(raw_url, headers={"User-Agent": "pilot-corpus-builder/1.0"})
                return {
                    "text": text,
                    "source_url": f"https://github.com/{owner}/{repo}/blob/{branch}/{name}",
                }
            except Exception:
                continue
    return None


def fetch_repo_issues(owner, repo, per_page=12):
    issues = []
    try:
        data = github_api_json(f"/repos/{owner}/{repo}/issues?state=all&per_page={per_page}&sort=updated&direction=desc")
        if isinstance(data, list):
            for item in data:
                if "pull_request" in item:
                    continue
                issues.append(
                    {
                        "title": normalize_ws(item.get("title")),
                        "body": normalize_ws(item.get("body")),
                        "source_url": item.get("html_url"),
                        "created_at": item.get("created_at"),
                        "state": item.get("state"),
                        "labels": [lab.get("name") for lab in item.get("labels", []) if lab.get("name")],
                    }
                )
    except Exception:
        return issues
    return issues


def strip_markup(text):
    text = html.unescape(text or "")
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[#>*_~\-]{2,}", " ", text)
    return normalize_ws(text)


def snippet_window(sentences, idx, radius=1):
    left = max(0, idx - radius)
    right = min(len(sentences), idx + radius + 1)
    return normalize_ws(" ".join(sentences[left:right]))


def nearby_success(sentences, idx):
    candidates = []
    for offset in [-2, -1, 1, 2]:
        pos = idx + offset
        if 0 <= pos < len(sentences):
            sent = sentences[pos]
            if contains_positive_cue(sent):
                candidates.append(sent)
    return candidates[:2]


def mine_failure_snippets_from_text(
    text,
    source_url,
    source_type,
    topic_hint,
    anchor_title=None,
    extra_tags=None,
    min_chars=50,
):
    clean_text = strip_markup(text)
    sentences = sentence_split(clean_text)
    snippets = []
    for idx, sentence in enumerate(sentences):
        sent = normalize_ws(sentence)
        if len(sent) < min_chars:
            continue
        if not contains_negative_cue(sent):
            continue
        window = snippet_window(sentences, idx, radius=1)
        tags = extract_tags(topic_hint or "", anchor_title or "", sent, window, " ".join(extra_tags or []))
        snippet = {
            "failure_id": f"failure-{stable_hash(source_url + '|' + sent)}",
            "source_type": source_type,
            "source_url": source_url,
            "topic_hint": topic_hint,
            "anchor_title": anchor_title,
            "snippet": sent,
            "snippet_context": window,
            "task_domain_tags": list(dict.fromkeys((extra_tags or []) + tags))[:14],
            "negative_cues": [cue for cue in NEGATIVE_CUES if cue in sent.lower()],
            "nearby_success_references": nearby_success(sentences, idx),
        }
        snippets.append(snippet)
    return snippets


def build_problem_index(problem_records):
    by_topic = defaultdict(list)
    problem_keywords = {}
    for problem in problem_records:
        by_topic[problem["topic"]].append(problem)
        problem_keywords[problem["problem_id"]] = set(
            extract_tags(
                problem.get("topic", ""),
                problem.get("title", ""),
                problem.get("abstract", ""),
                " ".join(problem.get("concepts", [])),
            )
        )
    return by_topic, problem_keywords


def match_failures_to_problems(failures, problem_records):
    by_topic, problem_keywords = build_problem_index(problem_records)
    problem_lookup = {p["problem_id"]: p for p in problem_records}
    for failure in failures:
        failure_tags = set(extract_tags(failure.get("topic_hint", ""), failure.get("anchor_title", ""), failure.get("snippet", ""), " ".join(failure.get("task_domain_tags", []))))
        candidates = []
        for topic, problems in by_topic.items():
            topic_score = len(set(extract_tags(topic)) & failure_tags)
            if failure.get("topic_hint") and normalize_for_key(topic) == normalize_for_key(failure["topic_hint"]):
                topic_score += 4
            if topic_score <= 0:
                continue
            for problem in problems:
                overlap = len(problem_keywords[problem["problem_id"]] & failure_tags)
                score = topic_score + overlap
                if score > 0:
                    candidates.append((score, problem["problem_id"]))
        candidates.sort(key=lambda item: (-item[0], item[1]))
        matched = []
        for score, problem_id in candidates[:3]:
            matched.append(
                {
                    "problem_id": problem_id,
                    "title": problem_lookup[problem_id]["title"],
                    "topic": problem_lookup[problem_id]["topic"],
                    "score": score,
                    "paper_url": problem_lookup[problem_id]["paper_url"],
                }
            )
        failure["matched_problem_ids"] = [m["problem_id"] for m in matched]
        failure["matched_problem_contexts"] = matched
        if not failure.get("task_domain_tags"):
            failure["task_domain_tags"] = list(failure_tags)[:12]
    return failures


def dedupe_records(records, key_fields):
    seen = set()
    output = []
    for record in records:
        key = tuple(record.get(field) for field in key_fields)
        if key in seen:
            continue
        seen.add(key)
        output.append(record)
    return output


def select_failure_candidates(failures, min_total=200):
    failures = dedupe_records(failures, ["source_url", "snippet"])
    enriched = []
    for failure in failures:
        if not failure.get("matched_problem_ids"):
            continue
        snippet = failure.get("snippet", "")
        cue_count = len(failure.get("negative_cues", []))
        length_score = min(len(snippet) / 160.0, 2.0)
        match_score = len(failure.get("matched_problem_ids", []))
        total_score = cue_count * 1.5 + length_score + match_score
        failure["quality_score"] = round(total_score, 3)
        enriched.append(failure)
    enriched.sort(key=lambda item: (-item["quality_score"], item["failure_id"]))
    if len(enriched) >= min_total:
        return enriched
    return enriched


def split_manifest(problem_records):
    groups = defaultdict(list)
    for record in problem_records:
        groups[record["topic"]].append(record["problem_id"])
    train, dev, test = [], [], []
    for topic in sorted(groups):
        ids = sorted(groups[topic])
        random.Random(stable_hash(topic)).shuffle(ids)
        n = len(ids)
        n_test = max(1, round(n * 0.15))
        n_dev = max(1, round(n * 0.15))
        if n_test + n_dev >= n:
            n_test = 1
            n_dev = 1 if n > 2 else max(0, n - 1)
        test_ids = ids[:n_test]
        dev_ids = ids[n_test:n_test + n_dev]
        train_ids = ids[n_test + n_dev:]
        if not train_ids and dev_ids:
            train_ids.append(dev_ids.pop())
        if not train_ids and test_ids:
            train_ids.append(test_ids.pop())
        train.extend(train_ids)
        dev.extend(dev_ids)
        test.extend(test_ids)
    return {
        "seed": RANDOM_SEED,
        "policy": "topic-stratified 70/15/15 approximate split at problem level",
        "counts": {"train": len(train), "dev": len(dev), "test": len(test)},
        "splits": {"train": train, "dev": dev, "test": test},
    }


def maybe_make_research_seed(failures):
    pattern_groups = [
        {
            "title": "Scaling Or Added Context Sometimes Fails To Help Under Domain Shift",
            "seed_type": "broken_assumption",
            "trigger_terms": ["did not improve", "worse", "degraded", "distribution", "domain", "context", "retrieval"],
            "tags": ["retrieval", "domain shift", "robustness", "evaluation"],
        },
        {
            "title": "Alignment Or Preference Tuning Can Trade Off Against Base Capability",
            "seed_type": "contradiction",
            "trigger_terms": ["did not improve", "worse", "underperform", "preference", "alignment", "instruction", "rlhf"],
            "tags": ["rlhf", "instruction tuning", "tradeoff"],
        },
        {
            "title": "More Capacity Or Training Signal Can Increase Brittleness",
            "seed_type": "negative_result",
            "trigger_terms": ["collapse", "unstable", "brittle", "overfit", "larger", "more data", "scale"],
            "tags": ["optimization", "robustness", "scaling"],
        },
    ]
    lowered = []
    for failure in failures:
        lowered.append((failure, " ".join([
            failure.get("snippet", ""),
            failure.get("snippet_context", ""),
            " ".join(failure.get("task_domain_tags", [])),
            failure.get("topic_hint", "") or "",
        ]).lower()))
    best = None
    for group in pattern_groups:
        matches = []
        for failure, blob in lowered:
            if sum(1 for term in group["trigger_terms"] if term in blob) >= 3:
                matches.append(failure)
        distinct_sources = {item["source_url"] for item in matches}
        if len(matches) >= 3 and len(distinct_sources) >= 2:
            confidence = min(0.9, 0.45 + 0.1 * len(distinct_sources) + 0.05 * min(5, len(matches)))
            candidate = {
                "title": group["title"],
                "summary": "Multiple mined snippets independently suggest the same assumption breaks under realistic conditions.",
                "seed_type": group["seed_type"],
                "trigger": f"{len(matches)} snippets across {len(distinct_sources)} sources matched the same failure pattern.",
                "follow_up_questions": [
                    "Does the failure reproduce across benchmarks after controlling for prompt and hyperparameter variance?",
                    "Which subgroup or domain slice flips the direction of the expected improvement?",
                    "Can lightweight interventions recover the lost gain without hurting the original strength?",
                ],
                "tags": group["tags"],
                "confidence": round(confidence, 2),
                "evidence_paths": [FAILURES_PATH.name, PROBLEMS_PATH.name, RESULTS_PATH.name],
                "evidence_failure_ids": [item["failure_id"] for item in matches[:8]],
            }
            if best is None or candidate["confidence"] > best["confidence"]:
                best = candidate
    return best


def main():
    safe_print("[1/6] Inspecting environment and preparing outputs...")
    start_time = time.time()
    run_started_utc = now_ts()
    errors = []
    env = inspect_environment()
    mailto = os.environ.get("OPENALEX_MAILTO")

    all_problem_records = []
    safe_print("[2/6] Fetching literature metadata from OpenAlex/arXiv...")
    for idx, topic in enumerate(TOPIC_SEEDS, start=1):
        safe_print(f"  - topic {idx}/{len(TOPIC_SEEDS)}: {topic}")
        try:
            topic_records = fetch_problem_records(topic, target_count=4, mailto=mailto, errors=errors)
            all_problem_records.extend(topic_records)
            time.sleep(0.15)
        except Exception as exc:
            append_error(errors, "fetch_problem_records", exc, {"topic": topic})
    all_problem_records = dedupe_records(all_problem_records, ["title", "paper_url"])
    all_problem_records.sort(key=lambda item: (item["topic"], -(item.get("citation_count") or -1), item["title"]))
    if len(all_problem_records) > 500:
        all_problem_records = all_problem_records[:500]

    safe_print("[3/6] Mining failure snippets from paper abstracts...")
    failures = []
    for record in all_problem_records:
        snippets = mine_failure_snippets_from_text(
            text=record.get("abstract", ""),
            source_url=record.get("paper_url"),
            source_type="paper_abstract",
            topic_hint=record.get("topic"),
            anchor_title=record.get("title"),
            extra_tags=record.get("keywords", []),
            min_chars=40,
        )
        for snippet in snippets:
            snippet["paper_title"] = record["title"]
            snippet["paper_problem_id"] = record["problem_id"]
        failures.extend(snippets)

    safe_print("[4/6] Mining GitHub READMEs and issue text for negative-result cues...")
    repo_targets = select_repo_targets(TOPIC_SEEDS, limit=28)
    for idx, repo_info in enumerate(repo_targets, start=1):
        repo_name = repo_info["repo"]
        owner, repo = repo_name.split("/", 1)
        safe_print(f"  - repo {idx}/{len(repo_targets)}: {repo_name}")
        try:
            readme = fetch_repo_readme(owner, repo)
            if readme and readme.get("text"):
                failures.extend(
                    mine_failure_snippets_from_text(
                        text=readme["text"],
                        source_url=readme["source_url"],
                        source_type="github_readme",
                        topic_hint=", ".join(repo_info.get("tags", [])[:3]),
                        anchor_title=repo_name,
                        extra_tags=repo_info.get("tags", []),
                        min_chars=50,
                    )
                )
            issues = fetch_repo_issues(owner, repo, per_page=12)
            for issue in issues:
                issue_text = normalize_ws(" ".join([issue.get("title", ""), issue.get("body", "")]))
                if not issue_text:
                    continue
                failures.extend(
                    mine_failure_snippets_from_text(
                        text=issue_text,
                        source_url=issue.get("source_url"),
                        source_type="github_issue",
                        topic_hint=", ".join(repo_info.get("tags", [])[:3]),
                        anchor_title=issue.get("title") or repo_name,
                        extra_tags=list(dict.fromkeys((repo_info.get("tags", []) + issue.get("labels", []))))[:10],
                        min_chars=40,
                    )
                )
            time.sleep(0.25)
        except Exception as exc:
            append_error(errors, "github_mining", exc, {"repo": repo_name})

    safe_print("[5/6] Matching failures to problem contexts and building splits...")
    failures = match_failures_to_problems(failures, all_problem_records)
    failures = select_failure_candidates(failures, min_total=200)
    split = split_manifest(all_problem_records)

    safe_print("[6/6] Writing outputs...")
    write_jsonl(PROBLEMS_PATH, all_problem_records)
    write_jsonl(FAILURES_PATH, failures)
    write_json(SPLIT_PATH, split)

    problem_contexts_with_failures = len({pid for item in failures for pid in item.get("matched_problem_ids", [])})
    distinct_failure_sources = len({item["source_url"] for item in failures})
    failure_source_types = Counter(item["source_type"] for item in failures)
    topic_counts = Counter(item["topic"] for item in all_problem_records)
    failed_topics = Counter()
    for item in failures:
        for ctx in item.get("matched_problem_contexts", []):
            failed_topics[ctx["topic"]] += 1

    metrics = {
        "run_started_utc": run_started_utc,
        "elapsed_seconds": round(time.time() - start_time, 2),
        "root": str(ROOT),
        "environment": env,
        "counts": {
            "topic_seed_count": len(TOPIC_SEEDS),
            "problem_record_count": len(all_problem_records),
            "failure_candidate_count": len(failures),
            "problem_contexts_with_failures": problem_contexts_with_failures,
            "distinct_failure_sources": distinct_failure_sources,
            "train_problem_count": split["counts"]["train"],
            "dev_problem_count": split["counts"]["dev"],
            "test_problem_count": split["counts"]["test"],
        },
        "coverage": {
            "meets_problem_target": len(all_problem_records) >= 200,
            "meets_failure_target": len(failures) >= 200,
            "meets_context_target": problem_contexts_with_failures >= 100,
        },
        "source_type_counts": dict(sorted(failure_source_types.items())),
        "top_problem_topics": topic_counts.most_common(20),
        "top_failure_topics": failed_topics.most_common(20),
        "artifacts": {
            "problems_jsonl": PROBLEMS_PATH.name,
            "failures_raw_jsonl": FAILURES_PATH.name,
            "split_manifest_json": SPLIT_PATH.name,
        },
        "errors": errors,
    }

    research_seed = maybe_make_research_seed(failures)
    if research_seed:
        metrics["research_seed"] = research_seed
        write_json(RESEARCH_SEED_PATH, research_seed)

    write_json(RESULTS_PATH, metrics)
    safe_print(
        "Completed. "
        f"problems={len(all_problem_records)} "
        f"failures={len(failures)} "
        f"contexts={problem_contexts_with_failures} "
        f"errors={len(errors)}"
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        safe_print("Interrupted.")
        raise
    except Exception as exc:
        fallback = {
            "run_started_utc": now_ts(),
            "root": str(ROOT),
            "fatal_error": {
                "error_type": type(exc).__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            },
        }
        try:
            write_json(RESULTS_PATH, fallback)
        except Exception:
            pass
        safe_print(f"Fatal error: {type(exc).__name__}: {exc}")
        raise