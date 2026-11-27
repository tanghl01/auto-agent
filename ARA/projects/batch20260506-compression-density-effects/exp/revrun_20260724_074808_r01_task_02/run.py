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

import argparse
import bisect
import contextlib
import csv
import gc
import gzip
import hashlib
import heapq
import importlib
import importlib.metadata as importlib_metadata
import importlib.util
import inspect
import json
import math
import os
import random
import re
import statistics
import string
import sys
import tempfile
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence


HERE = Path(__file__).resolve().parent
OUTPUT_DIR = HERE / "remediation"
RESULTS_PATH = HERE / "results.json"
CAPS = (384, 512, 768)
CANDIDATE_RATIOS = (0.25, 0.50, 0.75)
RANDOM_SEEDS = (11, 29, 47, 71, 101)
PANEL_SIZE = 96
MAX_NEW_TOKENS = 24
GPU_BUDGET_BYTES = int(9.6 * 1024**3)
CONTROL_ORDER = {
    "no_compression": 0,
    "head_truncation": 1,
    "bm25_extractive": 2,
    "random_sentence_retention": 3,
    "llmlingua": 4,
}
PROMPT_FALLBACK = (
    "Answer the question using only the provided context. Respond with a short answer.\n\n"
    "Question: {question}\n\nContext:\n{context_text}\n\nAnswer:"
)
WORD_RE = re.compile(r"(?u)\b\w+\b")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
COMPRESSION_PROTOCOL_VERSION = "compact-controls-v2"
BM25_SIGNATURE = "bm25-local-sentence-k1=1.2-b=0.75-source-order-v2"
RANDOM_SIGNATURE = "seeded-whole-sentence-packing-source-order-v2"
HEAD_SIGNATURE = "reader-token-offset-prefix-v2"


for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
    os.environ[key] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["WANDB_DISABLED"] = "true"


def _bootstrap_user_site() -> None:
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for parent in (HERE, *HERE.parents):
        candidate = parent / ".local" / "lib" / version / "site-packages"
        if candidate.is_dir() and str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))
            return


_bootstrap_user_site()


_PRINT_ENABLED = True


def safe_print(*values: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*values, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except OSError as exc:
        if getattr(exc, "errno", None) != 32:
            raise
        _PRINT_ENABLED = False
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")


class AssetError(RuntimeError):
    pass


class ValidationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Layout:
    task_dir: Path
    exp_dir: Path
    study_root: Path
    repository_root: Path
    user_root: Path
    hf_hub: Path


@dataclass
class RunState:
    stage: str = "initializing"
    warnings: list[str] = field(default_factory=list)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    started_at: str = field(default_factory=lambda: utc_now())


@dataclass
class SelectedExample:
    dataset: str
    example_id: str
    hop_type: str
    question: str
    gold_answers: list[str]
    paragraphs: list[str]
    sentences: list[str]
    source_context: str
    source_sha256: str
    split: str
    split_sha256: str
    selection_rank: int
    evidence_texts: list[str] = field(default_factory=list)
    source_context_tokens: int = 0


@dataclass
class ContextVariant:
    dataset: str
    example_id: str
    method: str
    ratio: float
    random_seed: int
    text: str
    requested_tokens: int
    pre_wrap_tokens: int
    reused: bool
    cache_source: str
    algorithm_signature: str
    native_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PanelEntry:
    example: SelectedExample
    variant: ContextVariant
    cap: int
    prompt: str
    input_ids: list[int]
    accounting: dict[str, Any]
    reader_cache_key: str = ""
    prediction: str = ""
    inference_error: str = ""
    prediction_reused: bool = False


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def canonical_ratio(value: Any) -> str:
    return f"{float(value):.6f}"


def package_version(name: str) -> str:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return "missing"


def json_safe(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(v) for v in value]
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "item"):
        with contextlib.suppress(Exception):
            return json_safe(value.item())
    return value


def atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(json_safe(dict(payload)), handle, indent=2, ensure_ascii=False, sort_keys=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            temporary.unlink()


def csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return ""
    if isinstance(value, (dict, list, tuple, set)):
        return canonical_json(value)
    return value


def atomic_write_csv(path: Path, rows: Sequence[Mapping[str, Any]], preferred: Sequence[str] = ()) -> list[str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    discovered = sorted({str(key) for row in rows for key in row})
    fields = [name for name in preferred if name in discovered]
    fields.extend(name for name in discovered if name not in fields)
    if not fields:
        fields = list(preferred) or ["empty"]
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    os.close(descriptor)
    temporary = Path(temporary_name)
    opener: Callable[..., Any] = gzip.open if path.name.endswith(".gz") else open
    try:
        with opener(temporary, "wt", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({field: csv_value(row.get(field)) for field in fields})
        os.replace(temporary, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            temporary.unlink()
    return fields


def derive_layout() -> Layout:
    exp_dir = next((path for path in HERE.parents if path.name == "exp"), None)
    if exp_dir is None:
        raise ValidationError(f"Cannot derive the experiment directory from {HERE}")
    study_root = exp_dir.parent
    repository_candidates = [
        path
        for path in HERE.parents
        if (path / ".git").exists() and (path / "projects").is_dir()
    ]
    if repository_candidates:
        repository_root = repository_candidates[-1]
    else:
        repository_root = study_root
    user_root = next(
        (
            path
            for path in HERE.parents
            if (path / ".cache" / "huggingface" / "hub").is_dir()
        ),
        None,
    )
    if user_root is None:
        raise AssetError("Cannot derive the local Hugging Face cache root from the script path")
    hf_hub = user_root / ".cache" / "huggingface" / "hub"
    return Layout(HERE, exp_dir, study_root, repository_root, user_root, hf_hub)


def load_json_object(path: Path) -> tuple[dict[str, Any], list[str]]:
    if not path.is_file():
        raise AssetError(f"Missing required JSON artifact: {path}")
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValidationError(f"Expected a JSON object in {path}")
    return value, sorted(map(str, value.keys()))


def open_text(path: Path):
    return gzip.open(path, "rt", encoding="utf-8", newline="") if path.name.endswith(".gz") else path.open(
        "r", encoding="utf-8", newline=""
    )


def iter_records(path: Path) -> Iterator[dict[str, Any]]:
    lower = path.name.lower()
    if lower.endswith((".csv", ".csv.gz")):
        with open_text(path) as handle:
            for row in csv.DictReader(handle):
                yield dict(row)
        return
    if lower.endswith((".jsonl", ".jsonl.gz")):
        with open_text(path) as handle:
            for line_number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    if line_number > 1:
                        continue
                    raise
                if isinstance(row, dict):
                    yield row
        return
    if lower.endswith(".json"):
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
        if isinstance(value, list):
            for row in value:
                if isinstance(row, dict):
                    yield row
            return
        if isinstance(value, dict):
            for key in ("rows", "records", "data"):
                candidate = value.get(key)
                if isinstance(candidate, list):
                    for row in candidate:
                        if isinstance(row, dict):
                            yield row
                    return
            yield value
            return
    if lower.endswith(".parquet"):
        try:
            import pandas as pd
        except ImportError as exc:
            raise AssetError(f"Reading {path} requires the installed pandas package") from exc
        frame = pd.read_parquet(path)
        for row in frame.to_dict(orient="records"):
            yield row
        return
    raise ValidationError(f"Unsupported artifact format: {path}")


def inspect_schema(path: Path) -> list[str]:
    lower = path.name.lower()
    if lower.endswith((".csv", ".csv.gz")):
        with open_text(path) as handle:
            reader = csv.reader(handle)
            header = next(reader, [])
        return [str(value) for value in header]
    first = next(iter_records(path), None)
    return sorted(map(str, first.keys())) if isinstance(first, dict) else []


def resolve_column(schema: Iterable[str], aliases: Sequence[str], label: str, required: bool = True) -> str | None:
    available = set(schema)
    selected = next((name for name in aliases if name in available), None)
    if selected is None and required:
        raise ValidationError(f"Could not resolve {label}; available columns are {sorted(available)}")
    return selected


def discover_metric_columns(schema: Iterable[str]) -> list[str]:
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    exact = {"em", "f1", "token_f1", "prediction", "valid_output", "qa_score", "score"}
    return sorted(name for name in schema if name.startswith(prefixes) or name in exact)


def locate_task01(layout: Layout) -> Path:
    candidates: list[Path] = []
    if "_task_02" in layout.task_dir.name:
        candidates.append(layout.exp_dir / layout.task_dir.name.replace("_task_02", "_task_01"))
    candidates.append(layout.exp_dir / "task_01")
    candidates.extend(sorted(layout.exp_dir.glob("*_task_01"), reverse=True))
    for candidate in candidates:
        required = (
            candidate / "remediation" / "provenance.json",
            candidate / "remediation" / "split_manifest.json",
            candidate / "remediation" / "exact_visibility.csv.gz",
            candidate / "remediation" / "context_reserved_prompts.jsonl",
        )
        if all(path.is_file() for path in required):
            return candidate
    raise AssetError("No complete matching task_01 remediation directory was found")


def recursive_find_scalar(value: Any, keys: Sequence[str]) -> Any:
    wanted = set(keys)
    if isinstance(value, dict):
        for key, item in value.items():
            if key in wanted and isinstance(item, (str, int, float, bool)):
                return item
        for item in value.values():
            found = recursive_find_scalar(item, keys)
            if found is not None:
                return found
    elif isinstance(value, list):
        for item in value[:200]:
            found = recursive_find_scalar(item, keys)
            if found is not None:
                return found
    return None


def locate_benchmark(layout: Layout, provenance: Mapping[str, Any], provenance_schema: Sequence[str]) -> Path:
    candidates: list[Path] = []
    if "source_artifacts" in provenance_schema and isinstance(provenance.get("source_artifacts"), list):
        for item in provenance["source_artifacts"]:
            if not isinstance(item, dict):
                continue
            item_schema = set(item)
            role = str(item.get("role", "")).lower() if "role" in item_schema else ""
            raw_path = item.get("path") if "path" in item_schema else None
            if raw_path and (role == "base" or "benchmark" in str(raw_path).lower()):
                candidates.append(Path(str(raw_path)))
    candidates.extend(
        [
            layout.exp_dir / "task_01" / "benchmark_cache" / "benchmark.jsonl",
            layout.study_root / "exp" / "task_01" / "benchmark_cache" / "benchmark.jsonl",
        ]
    )
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise AssetError("The cached benchmark JSONL referenced by task_01 was not found")


def validate_task01_artifacts(task01: Path) -> dict[str, Any]:
    remediation = task01 / "remediation"
    provenance, provenance_schema = load_json_object(remediation / "provenance.json")
    split_manifest, split_schema = load_json_object(remediation / "split_manifest.json")
    exact_schema = inspect_schema(remediation / "exact_visibility.csv.gz")
    prompt_schema = inspect_schema(remediation / "context_reserved_prompts.jsonl")
    required_exact = {
        "dataset",
        "example_id",
        "cap",
        "corrected_final_input_tokens",
        "corrected_visible_context_tokens",
        "corrected_all_fixed_fields_survive",
        "corrected_prompt_sha256",
    }
    missing_exact = sorted(required_exact - set(exact_schema))
    if missing_exact:
        raise ValidationError(f"task_01 exact visibility artifact lacks columns: {missing_exact}")
    required_prompt = {"dataset", "example_id", "cap", "prompt"}
    if not required_prompt.issubset(prompt_schema):
        raise ValidationError(
            f"task_01 corrected prompt artifact lacks columns: {sorted(required_prompt - set(prompt_schema))}"
        )
    if "rule" not in split_schema or not isinstance(split_manifest.get("rule"), dict):
        raise ValidationError("task_01 split manifest has no valid rule object")
    rule_schema = sorted(split_manifest["rule"])
    required_rule = {"hash", "material", "salt", "train_fraction", "calibration_fraction"}
    if not required_rule.issubset(rule_schema):
        raise ValidationError(f"task_01 split rule lacks keys: {sorted(required_rule - set(rule_schema))}")
    template = recursive_find_scalar(provenance, ("prompt_template", "reader_prompt_template"))
    if not template:
        audit, audit_schema = load_json_object(remediation / "template_survival_audit.json")
        template = audit.get("template") if "template" in audit_schema else None
    template = str(template or PROMPT_FALLBACK)
    if template.count("{question}") != 1:
        raise ValidationError("task_01 prompt template must contain one {question} placeholder")
    context_placeholder = "{context_text}" if "{context_text}" in template else "{context}"
    if template.count(context_placeholder) != 1:
        raise ValidationError("task_01 prompt template must contain one context placeholder")
    return {
        "provenance": provenance,
        "provenance_schema": provenance_schema,
        "split_manifest": split_manifest,
        "split_schema": split_schema,
        "exact_schema": exact_schema,
        "prompt_schema": prompt_schema,
        "template": template,
        "template_sha256": sha256_text(template),
        "context_placeholder": context_placeholder,
        "paths": {
            "provenance": str(remediation / "provenance.json"),
            "split_manifest": str(remediation / "split_manifest.json"),
            "exact_visibility": str(remediation / "exact_visibility.csv.gz"),
            "context_reserved_prompts": str(remediation / "context_reserved_prompts.jsonl"),
        },
    }


def parse_assignments(split_manifest: Mapping[str, Any], split_schema: Sequence[str]) -> dict[tuple[str, str], str]:
    if "assignments" not in split_schema or not isinstance(split_manifest.get("assignments"), list):
        return {}
    assignments = split_manifest["assignments"]
    first = next((row for row in assignments if isinstance(row, dict)), None)
    if first is None:
        return {}
    schema = sorted(first)
    dataset_col = resolve_column(schema, ("dataset", "dataset_name"), "assignment dataset")
    id_col = resolve_column(schema, ("example_id", "id", "uid"), "assignment example id")
    split_col = resolve_column(schema, ("split", "partition"), "assignment split")
    output: dict[tuple[str, str], str] = {}
    for row in assignments:
        if isinstance(row, dict):
            output[(str(row.get(dataset_col)), str(row.get(id_col)))] = str(row.get(split_col))
    return output


def split_assignment(dataset: str, example_id: str, rule: Mapping[str, Any]) -> tuple[str, str]:
    rule_schema = set(rule)
    if str(rule.get("hash", "")).upper().replace("-", "") != "SHA256":
        raise ValidationError(f"Unsupported task_01 hash rule: {rule.get('hash')}")
    material_description = str(rule.get("material", ""))
    if "NUL" not in material_description.upper():
        raise ValidationError(f"Unsupported task_01 split material: {material_description}")
    salt = str(rule["salt"])
    material = f"{salt}\0{dataset}\0{example_id}".encode("utf-8")
    digest = hashlib.sha256(material).hexdigest()
    uniform = int(digest[:16], 16) / float(2**64)
    train_fraction = float(rule["train_fraction"])
    calibration_fraction = float(rule["calibration_fraction"])
    if not (0.0 < train_fraction < 1.0 and 0.0 < calibration_fraction < 1.0):
        raise ValidationError("Invalid task_01 split fractions")
    if train_fraction + calibration_fraction >= 1.0:
        raise ValidationError("task_01 split fractions leave no test partition")
    if uniform < train_fraction:
        return "train", digest
    if uniform < train_fraction + calibration_fraction:
        return "calibration", digest
    return "test", digest


def flatten_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple)):
        output: list[str] = []
        for item in value:
            output.extend(flatten_strings(item))
        return output
    return []


def normalize_answers(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, dict):
        schema = set(value)
        output: list[str] = []
        for key in ("value", "normalized_value", "aliases", "normalized_aliases", "answer", "text"):
            if key in schema:
                output.extend(normalize_answers(value.get(key)))
        return list(dict.fromkeys(output))
    if isinstance(value, (list, tuple)):
        output: list[str] = []
        for item in value:
            output.extend(normalize_answers(item))
        return list(dict.fromkeys(output))
    return []


def infer_hop_type(dataset: str, recorded: str) -> str:
    lowered = recorded.strip().lower()
    if lowered:
        return lowered
    dataset_lower = dataset.lower()
    return "multi_hop" if any(term in dataset_lower for term in ("hotpot", "2wiki", "multi")) else "single_hop"


def select_panel_examples(
    benchmark_path: Path,
    split_manifest: Mapping[str, Any],
    split_schema: Sequence[str],
    panel_size: int,
) -> tuple[list[SelectedExample], list[SelectedExample], dict[str, Any]]:
    benchmark_schema = inspect_schema(benchmark_path)
    id_col = resolve_column(benchmark_schema, ("id", "example_id", "uid"), "benchmark example id")
    dataset_col = resolve_column(benchmark_schema, ("dataset", "dataset_name"), "benchmark dataset")
    hop_col = resolve_column(benchmark_schema, ("hop_type", "benchmark_type", "task_type"), "benchmark hop type", False)
    question_col = resolve_column(benchmark_schema, ("question", "query"), "benchmark question")
    answers_col = resolve_column(benchmark_schema, ("gold_answers", "answers", "answer"), "benchmark answers")
    paragraphs_col = resolve_column(
        benchmark_schema,
        ("context_paragraphs", "retrieved_contexts", "contexts", "context"),
        "benchmark context paragraphs",
    )
    sentences_col = resolve_column(
        benchmark_schema,
        ("sentence_splits", "sentences", "context_sentences"),
        "benchmark sentence splits",
        False,
    )
    rule = split_manifest["rule"]
    explicit = parse_assignments(split_manifest, split_schema)
    heaps: dict[tuple[str, str], list[tuple[int, str, dict[str, Any], str, str]]] = defaultdict(list)
    counts: Counter[tuple[str, str]] = Counter()
    hop_counts: dict[str, Counter[str]] = defaultdict(Counter)
    assignment_disagreements: list[dict[str, str]] = []
    rows_seen = 0
    for row in iter_records(benchmark_path):
        row_schema = set(row)
        if id_col not in row_schema or dataset_col not in row_schema:
            continue
        dataset = str(row.get(dataset_col, "")).strip()
        example_id = str(row.get(id_col, "")).strip()
        if not dataset or not example_id:
            continue
        rows_seen += 1
        hop_type = infer_hop_type(dataset, str(row.get(hop_col, "")) if hop_col else "")
        split, digest = split_assignment(dataset, example_id, rule)
        counts[(dataset, split)] += 1
        hop_counts[dataset][hop_type] += 1
        recorded = explicit.get((dataset, example_id))
        if recorded and recorded != split:
            assignment_disagreements.append(
                {"dataset": dataset, "example_id": example_id, "recorded": recorded, "recomputed": split}
            )
        if split not in {"calibration", "test"}:
            continue
        compact = {
            id_col: example_id,
            dataset_col: dataset,
            question_col: row.get(question_col),
            answers_col: row.get(answers_col),
            paragraphs_col: row.get(paragraphs_col),
        }
        if hop_col:
            compact[hop_col] = row.get(hop_col)
        if sentences_col:
            compact[sentences_col] = row.get(sentences_col)
        digest_int = int(digest, 16)
        heap = heaps[(dataset, split)]
        item = (-digest_int, example_id, compact, digest, hop_type)
        if len(heap) < panel_size:
            heapq.heappush(heap, item)
        elif digest_int < -heap[0][0]:
            heapq.heapreplace(heap, item)
    if assignment_disagreements:
        raise ValidationError(
            f"{len(assignment_disagreements)} materialized task_01 split assignments disagree with the recorded rule"
        )
    eligible = [
        dataset
        for dataset in sorted(hop_counts)
        if counts[(dataset, "calibration")] >= panel_size and counts[(dataset, "test")] >= panel_size
    ]
    single = [
        dataset
        for dataset in eligible
        if hop_counts[dataset]["single_hop"] >= max(hop_counts[dataset]["multi_hop"], 1)
    ]
    multi = [
        dataset
        for dataset in eligible
        if hop_counts[dataset]["multi_hop"] > hop_counts[dataset]["single_hop"]
    ]
    if not single or not multi:
        raise ValidationError(
            f"Need one eligible single-hop and one eligible multi-hop dataset; found {dict(hop_counts)}"
        )
    selected_datasets = (sorted(single)[0], sorted(multi)[0])

    def materialize(dataset: str, split: str) -> list[SelectedExample]:
        ordered = sorted(heaps[(dataset, split)], key=lambda item: int(item[3], 16))
        output: list[SelectedExample] = []
        for rank, (_, example_id, row, digest, hop_type) in enumerate(ordered, 1):
            question = str(row.get(question_col, "")).strip()
            answers = normalize_answers(row.get(answers_col))
            paragraphs = flatten_strings(row.get(paragraphs_col))
            sentences = flatten_strings(row.get(sentences_col)) if sentences_col else []
            if not sentences:
                sentences = [
                    sentence.strip()
                    for paragraph in paragraphs
                    for sentence in SENTENCE_RE.split(paragraph.replace("\n", " "))
                    if sentence.strip()
                ]
            source_context = " ".join(sentence for sentence in sentences if sentence).strip()
            if not question or not answers or not source_context:
                raise ValidationError(f"Selected example {dataset}/{example_id} has an incomplete benchmark row")
            output.append(
                SelectedExample(
                    dataset=dataset,
                    example_id=example_id,
                    hop_type=hop_type,
                    question=question,
                    gold_answers=[] if split == "calibration" else answers,
                    paragraphs=paragraphs,
                    sentences=sentences,
                    source_context=source_context,
                    source_sha256=sha256_text(source_context),
                    split=split,
                    split_sha256=digest,
                    selection_rank=rank,
                )
            )
        if len(output) != panel_size:
            raise ValidationError(f"Selected {len(output)} rather than {panel_size} {split} rows for {dataset}")
        return output

    calibration = materialize(selected_datasets[0], "calibration") + materialize(
        selected_datasets[1], "calibration"
    )
    test = materialize(selected_datasets[0], "test") + materialize(selected_datasets[1], "test")
    selection = {
        "benchmark_path": str(benchmark_path),
        "benchmark_schema": benchmark_schema,
        "resolved_columns": {
            "id": id_col,
            "dataset": dataset_col,
            "hop_type": hop_col,
            "question": question_col,
            "answers": answers_col,
            "paragraphs": paragraphs_col,
            "sentences": sentences_col,
        },
        "rows_seen": rows_seen,
        "dataset_split_counts": {
            dataset: {split: int(counts[(dataset, split)]) for split in ("train", "calibration", "test")}
            for dataset in sorted(hop_counts)
        },
        "dataset_hop_counts": {dataset: dict(counter) for dataset, counter in sorted(hop_counts.items())},
        "selected_datasets": list(selected_datasets),
        "selected_counts": {
            "calibration": dict(Counter(example.dataset for example in calibration)),
            "test": dict(Counter(example.dataset for example in test)),
        },
        "selection_order": "ascending full SHA-256 digest within task_01 split",
        "outcome_independent": True,
        "materialized_assignment_count": len(explicit),
        "materialized_assignment_disagreements": 0,
    }
    return calibration, test, selection


def resolve_local_snapshot(
    hf_hub: Path,
    model_name: str,
    recorded_revision: str | None = None,
    explicit_path: str | None = None,
    require_tokenizer: bool = False,
) -> tuple[Path, str]:
    if explicit_path:
        path = Path(explicit_path).expanduser().resolve()
        if not path.is_dir():
            raise AssetError(f"Configured local model path does not exist: {path}")
        revision = path.name
    elif Path(model_name).is_dir():
        path = Path(model_name).resolve()
        revision = path.name
    else:
        model_root = hf_hub / ("models--" + model_name.replace("/", "--"))
        snapshots = model_root / "snapshots"
        if not snapshots.is_dir():
            raise AssetError(f"No local Hugging Face snapshot exists for {model_name}")
        candidates: list[Path] = []
        if recorded_revision and (snapshots / recorded_revision).is_dir():
            candidates.append(snapshots / recorded_revision)
        reference = model_root / "refs" / "main"
        if reference.is_file():
            revision_text = reference.read_text(encoding="utf-8").strip()
            if revision_text and (snapshots / revision_text).is_dir():
                candidates.append(snapshots / revision_text)
        candidates.extend(sorted(path for path in snapshots.iterdir() if path.is_dir()))
        path = next((candidate for candidate in candidates if candidate.is_dir()), None)
        if path is None:
            raise AssetError(f"No usable local snapshot exists for {model_name}")
        revision = path.name
    if not (path / "config.json").is_file():
        raise AssetError(f"Local model snapshot lacks config.json: {path}")
    weight_files = list(path.glob("*.safetensors")) + list(path.glob("pytorch_model*.bin"))
    if not weight_files:
        raise AssetError(f"Local model snapshot lacks model weights: {path}")
    if require_tokenizer and not any(
        (path / filename).is_file()
        for filename in ("tokenizer.json", "spiece.model", "tokenizer.model", "vocab.json")
    ):
        raise AssetError(f"Local reader snapshot lacks tokenizer assets: {path}")
    return path, revision


def path_is_within(path: Path, root: Path) -> bool:
    with contextlib.suppress(ValueError):
        path.resolve().relative_to(root.resolve())
        return True
    return False


def discover_llmlingua_wrapper(repository_root: Path, study_root: Path) -> Path:
    explicit = os.environ.get("LLMLINGUA_WRAPPER")
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if path.is_file() or path.is_dir():
            return path
        raise AssetError(f"LLMLINGUA_WRAPPER does not exist: {path}")
    search_roots = [
        repository_root / "third_party",
        repository_root / "vendor",
        repository_root / "vendors",
        repository_root / "vendored",
        repository_root / "src",
        study_root / "third_party",
        study_root,
    ]
    ignored = {
        ".git",
        "__pycache__",
        "node_modules",
        ".venv",
        "venv",
        "benchmark_cache",
        "remediation",
        "writing",
    }
    candidates: list[tuple[int, Path]] = []
    scanned_files = 0
    for root in search_roots:
        if not root.is_dir():
            continue
        for directory, dirnames, filenames in os.walk(root):
            dirnames[:] = [name for name in dirnames if name not in ignored]
            directory_path = Path(directory)
            if directory_path.name.lower() in {"llmlingua", "llm_lingua"} and (
                directory_path / "__init__.py"
            ).is_file():
                candidates.append((0, directory_path))
            for filename in filenames:
                path = directory_path / filename
                if path.suffix != ".py" or path.stat().st_size > 2_000_000:
                    continue
                scanned_files += 1
                lowered = filename.lower()
                score = 20
                if "llmlingua" in lowered or "llm_lingua" in lowered:
                    score = 3
                content = ""
                if score > 3 or "wrapper" in lowered or "compressor" in lowered:
                    with contextlib.suppress(OSError, UnicodeDecodeError):
                        content = path.read_text(encoding="utf-8")
                if "class PromptCompressor" in content:
                    score = 1
                elif "from llmlingua import PromptCompressor" in content:
                    score = 2
                elif score > 3:
                    continue
                candidate = path.parent if path.parent.name.lower() in {"llmlingua", "llm_lingua"} else path
                candidates.append((score, candidate))
    if candidates:
        selected = sorted(candidates, key=lambda item: (item[0], len(item[1].parts), str(item[1])))[0][1]
        if path_is_within(selected, repository_root) or path_is_within(selected, study_root):
            return selected
    raise AssetError(
        "No repository-vendored LLMLingua wrapper was found after scanning repository-level vendor roots. "
        "Provide the existing wrapper with LLMLINGUA_WRAPPER; no substitute or download is permitted. "
        f"Repository root: {repository_root}; Python files inspected: {scanned_files}."
    )


def discover_scorer_snapshot(layout: Layout, provenance: Mapping[str, Any]) -> tuple[str, Path, str]:
    explicit_path = os.environ.get("LLMLINGUA_SCORER_PATH")
    explicit_name = os.environ.get("LLMLINGUA_SCORER_NAME")
    recorded_name = recursive_find_scalar(
        provenance,
        ("llmlingua_model_name", "compressor_model_name", "scorer_model_name", "scorer_name"),
    )
    names: list[str] = []
    if explicit_name:
        names.append(explicit_name)
    if recorded_name and "flan-t5" not in str(recorded_name).lower():
        names.append(str(recorded_name))
    lingua_roots = sorted(layout.hf_hub.glob("models--*llmlingua*"))
    names.extend(path.name.removeprefix("models--").replace("--", "/", 1) for path in lingua_roots)
    names.extend(["gpt2", "distilgpt2"])
    seen: set[str] = set()
    errors: list[str] = []
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        try:
            path, revision = resolve_local_snapshot(
                layout.hf_hub,
                name,
                explicit_path=explicit_path if explicit_path and name == names[0] else None,
            )
            return name, path, revision
        except AssetError as exc:
            errors.append(str(exc))
    if explicit_path:
        path, revision = resolve_local_snapshot(layout.hf_hub, explicit_name or explicit_path, explicit_path=explicit_path)
        return explicit_name or path.name, path, revision
    raise AssetError("No compatible local LLMLingua scorer snapshot was found: " + " | ".join(errors))


def candidate_cache_paths(layout: Layout) -> tuple[list[Path], set[Path]]:
    explicit: set[Path] = set()
    for raw in os.environ.get("CONTROL_CACHE_PATHS", "").split(os.pathsep):
        if raw:
            path = Path(raw).expanduser().resolve()
            if path.is_file():
                explicit.add(path)
    candidates: set[Path] = set(explicit)
    patterns = (
        "*llmlingua*.jsonl",
        "*llmlingua*.jsonl.gz",
        "*llmlingua*.csv",
        "*llmlingua*.csv.gz",
        "control_panel_scores.csv.gz",
        "compressed_contexts.jsonl",
    )
    for task_dir in layout.exp_dir.iterdir():
        if not task_dir.is_dir():
            continue
        for pattern in patterns:
            candidates.update(task_dir.glob(pattern))
            candidates.update((task_dir / "remediation").glob(pattern) if (task_dir / "remediation").is_dir() else [])
    own_checkpoint = OUTPUT_DIR / "compression_checkpoint.jsonl"
    if own_checkpoint.is_file():
        candidates.add(own_checkpoint)
    return sorted(path.resolve() for path in candidates if path.is_file()), explicit


class CompressionStore:
    def __init__(self, checkpoint: Path) -> None:
        self.checkpoint = checkpoint
        self.rows: dict[tuple[str, str, str, str, int, str], dict[str, Any]] = {}
        self.wildcard_rows: dict[tuple[str, str, str, int], dict[str, Any]] = {}
        self.sources: list[dict[str, Any]] = []
        self._handle: Any = None
        self._writes = 0

    @staticmethod
    def key(
        dataset: str,
        example_id: str,
        method: str,
        ratio: float,
        random_seed: int,
        source_sha256: str,
    ) -> tuple[str, str, str, str, int, str]:
        return dataset, example_id, method, canonical_ratio(ratio), int(random_seed), source_sha256

    def load(self, paths: Sequence[Path], explicit_paths: set[Path]) -> None:
        for path in paths:
            try:
                schema = inspect_schema(path)
            except Exception as exc:
                self.sources.append({"path": str(path), "status": "schema_error", "error": str(exc)})
                continue
            schema_set = set(schema)
            metrics = discover_metric_columns(schema)
            method_col = resolve_column(schema, ("method", "control", "compression_method"), "cache method", False)
            id_col = resolve_column(schema, ("example_id", "id", "uid"), "cache example id", False)
            ratio_col = resolve_column(
                schema,
                ("requested_ratio", "nominal_ratio", "ratio", "budget"),
                "cache ratio",
                False,
            )
            context_col = resolve_column(
                schema,
                ("compressed_context", "compressed_text", "context_text", "text", "context"),
                "cache context",
                False,
            )
            if not id_col or not ratio_col or not context_col:
                self.sources.append(
                    {"path": str(path), "status": "skipped_schema", "schema": schema, "metric_columns": metrics}
                )
                continue
            sample: list[dict[str, Any]] = []
            iterator = iter_records(path)
            for _ in range(120):
                row = next(iterator, None)
                if row is None:
                    break
                sample.append(row)
            method_values = {
                str(row.get(method_col, "")).strip().lower() for row in sample
            } if method_col else set()
            trusted_name = "llmlingua" in path.name.lower() or path == self.checkpoint or path in explicit_paths
            if not trusted_name and not any("llmlingua" in value or value == "lingua" for value in method_values):
                self.sources.append(
                    {
                        "path": str(path),
                        "status": "skipped_no_llmlingua",
                        "schema": schema,
                        "sample_methods": sorted(method_values),
                        "metric_columns": metrics,
                    }
                )
                continue
            rows_loaded = 0
            all_rows = iter(sample)

            def chained() -> Iterator[dict[str, Any]]:
                yield from all_rows
                yield from iterator

            dataset_col = resolve_column(schema, ("dataset", "dataset_name"), "cache dataset", False)
            seed_col = resolve_column(schema, ("random_seed", "seed"), "cache seed", False)
            source_col = resolve_column(
                schema, ("source_sha256", "source_context_sha256"), "cache source hash", False
            )
            pre_col = resolve_column(
                schema,
                ("pre_wrap_context_tokens", "realized_context_tokens", "pre_wrap_tokens"),
                "cache pre-wrap tokens",
                False,
            )
            signature_col = resolve_column(
                schema,
                ("algorithm_signature", "compressor_signature"),
                "cache compressor signature",
                False,
            )
            for row in chained():
                method = str(row.get(method_col, "llmlingua") if method_col else "llmlingua").strip().lower()
                if method in {"lingua", "llm_lingua"}:
                    method = "llmlingua"
                if method != "llmlingua" and path != self.checkpoint:
                    continue
                text_value = row.get(context_col)
                if isinstance(text_value, list):
                    text = "\n\n".join(str(value) for value in text_value if str(value).strip())
                else:
                    text = str(text_value or "")
                if not text.strip():
                    continue
                try:
                    ratio = float(row.get(ratio_col))
                except (TypeError, ValueError):
                    continue
                dataset = str(row.get(dataset_col, "") if dataset_col else "").strip()
                example_id = str(row.get(id_col, "")).strip()
                seed = int(float(row.get(seed_col, -1))) if seed_col and str(row.get(seed_col, "")).strip() else -1
                source_hash = str(row.get(source_col, "") if source_col else "").strip()
                normalized = {
                    "dataset": dataset,
                    "example_id": example_id,
                    "method": method,
                    "requested_ratio": ratio,
                    "random_seed": seed,
                    "source_sha256": source_hash,
                    "compressed_context": text,
                    "pre_wrap_context_tokens": row.get(pre_col) if pre_col else None,
                    "algorithm_signature": str(row.get(signature_col, "")) if signature_col else "",
                    "cache_source": str(path),
                    "cache_match_basis": "source_hash+identity+ratio" if source_hash else "trusted_identity+ratio",
                    "native_metadata": row.get("native_metadata", {}),
                }
                if source_hash and dataset:
                    key = self.key(dataset, example_id, method, ratio, seed, source_hash)
                    self.rows[key] = normalized
                elif trusted_name:
                    self.wildcard_rows[(dataset, example_id, canonical_ratio(ratio), seed)] = normalized
                rows_loaded += 1
            self.sources.append(
                {
                    "path": str(path),
                    "status": "loaded",
                    "schema": schema,
                    "metric_columns": metrics,
                    "rows_loaded": rows_loaded,
                }
            )

    def get(
        self,
        dataset: str,
        example_id: str,
        method: str,
        ratio: float,
        random_seed: int,
        source_sha256: str,
        required_signature: str | None = None,
    ) -> dict[str, Any] | None:
        row = self.rows.get(self.key(dataset, example_id, method, ratio, random_seed, source_sha256))
        if row is None and method == "llmlingua":
            row = self.wildcard_rows.get((dataset, example_id, canonical_ratio(ratio), random_seed))
            if row is None:
                row = self.wildcard_rows.get(("", example_id, canonical_ratio(ratio), random_seed))
        if row is None:
            return None
        if required_signature and row.get("algorithm_signature") != required_signature:
            return None
        return row

    def put(self, row: Mapping[str, Any]) -> None:
        normalized = dict(row)
        key = self.key(
            str(normalized["dataset"]),
            str(normalized["example_id"]),
            str(normalized["method"]),
            float(normalized["requested_ratio"]),
            int(normalized.get("random_seed", -1)),
            str(normalized["source_sha256"]),
        )
        self.rows[key] = normalized
        self.checkpoint.parent.mkdir(parents=True, exist_ok=True)
        if self._handle is None:
            self._handle = self.checkpoint.open("a", encoding="utf-8")
        self._handle.write(canonical_json(normalized) + "\n")
        self._handle.flush()
        self._writes += 1
        if self._writes % 20 == 0:
            os.fsync(self._handle.fileno())

    def close(self) -> None:
        if self._handle is not None:
            with contextlib.suppress(Exception):
                self._handle.flush()
                os.fsync(self._handle.fileno())
            self._handle.close()
            self._handle = None


def import_wrapper_module(path: Path) -> Any:
    path = path.resolve()
    if path.is_dir():
        if path.name.lower() in {"llmlingua", "llm_lingua"} and (path / "__init__.py").is_file():
            sys.path.insert(0, str(path.parent))
            return importlib.import_module(path.name)
        nested = next(
            (
                directory
                for directory in (path / "llmlingua", path / "llm_lingua")
                if (directory / "__init__.py").is_file()
            ),
            None,
        )
        if nested is not None:
            sys.path.insert(0, str(path))
            return importlib.import_module(nested.name)
        entries = [
            path / "llmlingua_wrapper.py",
            path / "wrapper.py",
            path / "prompt_compressor.py",
            path / "__init__.py",
        ]
        path = next((entry for entry in entries if entry.is_file()), None)
        if path is None:
            raise AssetError(f"No importable Python entry point exists under LLMLingua wrapper {path}")
    if path.parent.name.lower() in {"llmlingua", "llm_lingua"} and (path.parent / "__init__.py").is_file():
        sys.path.insert(0, str(path.parent.parent))
        return importlib.import_module(path.parent.name)
    module_name = "_ara_vendored_llmlingua_" + sha256_text(str(path))[:12]
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise AssetError(f"Cannot import vendored LLMLingua wrapper: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def filter_kwargs(callable_object: Callable[..., Any], candidates: Mapping[str, Any]) -> dict[str, Any]:
    signature = inspect.signature(callable_object)
    parameters = signature.parameters
    accepts_kwargs = any(parameter.kind == inspect.Parameter.VAR_KEYWORD for parameter in parameters.values())
    if accepts_kwargs:
        return dict(candidates)
    return {name: value for name, value in candidates.items() if name in parameters}


def sanitize_native_metadata(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    output: dict[str, Any] = {}
    for key, item in value.items():
        if key in {"compressed_prompt", "compressed_context", "context", "text"}:
            continue
        if isinstance(item, (str, int, float, bool)) or item is None:
            text = str(item)
            output[str(key)] = item if len(text) <= 1000 else text[:1000]
    return output


class LLMLinguaRunner:
    def __init__(
        self,
        wrapper_path: Path,
        scorer_path: Path,
        scorer_name: str,
        scorer_revision: str,
        device: str,
    ) -> None:
        self.wrapper_path = wrapper_path
        self.scorer_path = scorer_path
        self.scorer_name = scorer_name
        self.scorer_revision = scorer_revision
        self.device = device
        self.module: Any = None
        self.compressor: Any = None
        self.compress_callable: Callable[..., Any] | None = None
        self.callable_name = ""
        self.constructor_signature = ""
        self.compress_signature = ""
        self.peak_gpu_bytes = 0

    @property
    def signature(self) -> str:
        return sha256_text(
            canonical_json(
                {
                    "protocol": COMPRESSION_PROTOCOL_VERSION,
                    "wrapper": str(self.wrapper_path),
                    "scorer_name": self.scorer_name,
                    "scorer_revision": self.scorer_revision,
                    "callable": self.callable_name,
                }
            )
        )

    def load(self) -> None:
        if self.compress_callable is not None:
            return
        self.module = import_wrapper_module(self.wrapper_path)
        factory = next(
            (
                getattr(self.module, name)
                for name in ("build_compressor", "create_compressor", "get_compressor")
                if callable(getattr(self.module, name, None))
            ),
            None,
        )
        compressor_class = next(
            (
                getattr(self.module, name)
                for name in ("PromptCompressor", "LLMLinguaCompressor", "Compressor")
                if inspect.isclass(getattr(self.module, name, None))
            ),
            None,
        )
        import torch

        dtype = torch.float16 if self.device == "cuda" else torch.float32
        constructor_candidates = {
            "model_name": str(self.scorer_path),
            "model_name_or_path": str(self.scorer_path),
            "scorer_path": str(self.scorer_path),
            "device_map": self.device,
            "device": self.device,
            "model_config": {"local_files_only": True, "torch_dtype": dtype},
            "model_configuration": {"local_files_only": True, "torch_dtype": dtype},
            "open_api_config": {},
            "local_files_only": True,
        }
        errors: list[str] = []
        if factory is not None:
            self.constructor_signature = str(inspect.signature(factory))
            try:
                self.compressor = factory(**filter_kwargs(factory, constructor_candidates))
            except Exception as exc:
                errors.append(f"factory: {type(exc).__name__}: {exc}")
        if self.compressor is None and compressor_class is not None:
            self.constructor_signature = str(inspect.signature(compressor_class))
            attempts = [
                filter_kwargs(compressor_class, constructor_candidates),
                filter_kwargs(
                    compressor_class,
                    {
                        "model_name": str(self.scorer_path),
                        "device_map": self.device,
                        "model_config": {"local_files_only": True},
                        "open_api_config": {},
                    },
                ),
                filter_kwargs(
                    compressor_class,
                    {"model_name": str(self.scorer_path), "device_map": self.device},
                ),
            ]
            for kwargs in attempts:
                try:
                    self.compressor = compressor_class(**kwargs)
                    break
                except Exception as exc:
                    errors.append(f"constructor{sorted(kwargs)}: {type(exc).__name__}: {exc}")
        target = self.compressor if self.compressor is not None else self.module
        for name in ("compress_context", "compress_prompt", "compress"):
            candidate = getattr(target, name, None)
            if callable(candidate):
                self.compress_callable = candidate
                self.callable_name = name
                self.compress_signature = str(inspect.signature(candidate))
                break
        if self.compress_callable is None:
            detail = " | ".join(errors[-3:])
            raise AssetError(
                f"The vendored wrapper exposes no supported LLMLingua compressor API. {detail}"
            )

    def compress(
        self,
        source_context: str,
        question: str,
        ratio: float,
        requested_tokens: int,
    ) -> tuple[str, dict[str, Any]]:
        self.load()
        assert self.compress_callable is not None
        function = self.compress_callable
        signature = inspect.signature(function)
        names = set(signature.parameters)
        accepts_kwargs = any(
            parameter.kind == inspect.Parameter.VAR_KEYWORD for parameter in signature.parameters.values()
        )
        kwargs: dict[str, Any] = {}
        if self.callable_name == "compress_prompt":
            kwargs["context"] = [source_context]
            kwargs["instruction"] = ""
            kwargs["question"] = question
            kwargs["rate"] = float(ratio)
            kwargs["target_token"] = -1
            kwargs["concate_question"] = False
            kwargs["add_instruction"] = False
        else:
            for name in ("context", "context_text", "text", "prompt"):
                if name in names:
                    kwargs[name] = source_context
                    break
            for name in ("question", "query"):
                if name in names:
                    kwargs[name] = question
                    break
            for name in ("ratio", "rate", "target_ratio", "compression_ratio"):
                if name in names:
                    kwargs[name] = float(ratio)
                    break
            for name in ("target_tokens", "target_token", "budget_tokens"):
                if name in names:
                    kwargs[name] = int(requested_tokens)
                    break
        if not accepts_kwargs:
            kwargs = {name: value for name, value in kwargs.items() if name in names}
        try:
            result = function(**kwargs)
        except TypeError as first_error:
            try:
                result = function(source_context, question, float(ratio))
            except Exception as second_error:
                raise RuntimeError(
                    f"Vendored LLMLingua call failed with both supported call forms: "
                    f"{first_error}; {type(second_error).__name__}: {second_error}"
                ) from second_error
        text: str = ""
        metadata: dict[str, Any] = {}
        if isinstance(result, str):
            text = result
        elif isinstance(result, dict):
            result_schema = set(result)
            for key in ("compressed_context", "compressed_prompt", "context", "text", "output"):
                if key in result_schema:
                    value = result.get(key)
                    if isinstance(value, list):
                        text = "\n\n".join(str(item) for item in value if str(item).strip())
                    elif value is not None:
                        text = str(value)
                    if text.strip():
                        break
            metadata = sanitize_native_metadata(result)
        elif isinstance(result, (list, tuple)):
            if result and isinstance(result[0], str):
                text = "\n\n".join(str(item) for item in result if str(item).strip())
            elif result and isinstance(result[0], dict):
                parts = []
                for item in result:
                    item_schema = set(item)
                    value = next(
                        (item.get(key) for key in ("text", "context", "compressed_context") if key in item_schema),
                        "",
                    )
                    if value:
                        parts.append(str(value))
                text = "\n\n".join(parts)
        text = text.strip()
        if not text:
            raise RuntimeError("Vendored LLMLingua returned an empty or unrecognized compression result")
        if self.device == "cuda":
            import torch

            self.peak_gpu_bytes = max(self.peak_gpu_bytes, int(torch.cuda.max_memory_allocated()))
            if self.peak_gpu_bytes > GPU_BUDGET_BYTES:
                raise RuntimeError(
                    f"LLMLingua exceeded the 9.6GB GPU budget: {self.peak_gpu_bytes / 1024**3:.2f}GB"
                )
        return text, metadata

    def release(self) -> None:
        self.compress_callable = None
        self.compressor = None
        self.module = None
        gc.collect()
        with contextlib.suppress(Exception):
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.synchronize()


def load_reader_tokenizer(reader_path: Path) -> tuple[Any, dict[str, Any]]:
    from transformers import AutoTokenizer

    signature = inspect.signature(AutoTokenizer.from_pretrained)
    kwargs = {"use_fast": True, "local_files_only": True}
    tokenizer = AutoTokenizer.from_pretrained(str(reader_path), **kwargs)
    if not getattr(tokenizer, "is_fast", False):
        raise AssetError("The locally cached FLAN-T5 reader tokenizer is not fast")
    tokenizer.model_max_length = max(int(getattr(tokenizer, "model_max_length", 0)), 10**9)
    return tokenizer, {
        "from_pretrained_signature": str(signature),
        "tokenizer_class": type(tokenizer).__name__,
        "is_fast": bool(tokenizer.is_fast),
    }


def encode_context(tokenizer: Any, text: str, offsets: bool = False) -> tuple[list[int], list[tuple[int, int]]]:
    kwargs: dict[str, Any] = {
        "add_special_tokens": False,
        "truncation": False,
    }
    if offsets:
        kwargs["return_offsets_mapping"] = True
    encoded = tokenizer(text, **kwargs)
    ids = [int(value) for value in encoded["input_ids"]]
    mappings = [tuple(map(int, pair)) for pair in encoded.get("offset_mapping", [])] if offsets else []
    return ids, mappings


def encode_prompt(tokenizer: Any, text: str, offsets: bool = False) -> tuple[list[int], list[tuple[int, int]]]:
    kwargs: dict[str, Any] = {
        "add_special_tokens": True,
        "truncation": False,
    }
    if offsets:
        kwargs["return_offsets_mapping"] = True
    encoded = tokenizer(text, **kwargs)
    ids = [int(value) for value in encoded["input_ids"]]
    mappings = [tuple(map(int, pair)) for pair in encoded.get("offset_mapping", [])] if offsets else []
    return ids, mappings


def prepare_token_counts(examples: Sequence[SelectedExample], tokenizer: Any, label: str) -> None:
    for index, example in enumerate(examples, 1):
        ids, _ = encode_context(tokenizer, example.source_context)
        example.source_context_tokens = len(ids)
        if example.source_context_tokens <= 0:
            raise ValidationError(f"Source context tokenization is empty for {example.dataset}/{example.example_id}")
        if index % 50 == 0 or index == len(examples):
            safe_print(f"Prepared reader-token source counts for {label}: {index}/{len(examples)}")


def render_prompt(question: str, context: str, template: str) -> tuple[str, dict[str, tuple[int, int]]]:
    context_placeholder = "{context_text}" if "{context_text}" in template else "{context}"
    before, rest = template.split("{question}", 1)
    middle, after = rest.split(context_placeholder, 1)
    context_label_position = middle.rfind("Context:")
    pieces = [
        ("instruction", before),
        (
            "question",
            question + (middle[:context_label_position] if context_label_position >= 0 else middle),
        ),
        ("context_label", middle[context_label_position:] if context_label_position >= 0 else ""),
        ("context", context),
        ("answer_cue", after),
    ]
    text = ""
    spans: dict[str, tuple[int, int]] = {}
    for name, value in pieces:
        start = len(text)
        text += value
        spans[name] = (start, len(text))
    return text, spans


def attribute_offsets(
    offsets: Sequence[tuple[int, int]],
    spans: Mapping[str, tuple[int, int]],
) -> tuple[dict[str, int], int]:
    names = list(spans)
    ends = [spans[name][1] for name in names]
    counts = {name: 0 for name in names}
    counts.update({"special": 0, "other": 0})
    crossings = 0
    for start, end in offsets:
        if start == end:
            counts["special"] += 1
            continue
        index = bisect.bisect_right(ends, start)
        if index >= len(names):
            counts["other"] += 1
            continue
        if end <= ends[index]:
            counts[names[index]] += 1
            continue
        overlaps: list[tuple[int, str]] = []
        for name in names[index:]:
            overlap = min(end, spans[name][1]) - max(start, spans[name][0])
            if overlap > 0:
                overlaps.append((overlap, name))
        if len(overlaps) > 1:
            crossings += 1
        counts[max(overlaps)[1] if overlaps else "other"] += 1
    return counts, crossings


def reserve_context_prompt(
    tokenizer: Any,
    question: str,
    context: str,
    cap: int,
    template: str,
    context_offsets: Sequence[tuple[int, int]] | None = None,
) -> tuple[str, str, list[int], dict[str, Any]]:
    empty_prompt, _ = render_prompt(question, "", template)
    fixed_ids, _ = encode_prompt(tokenizer, empty_prompt)
    if len(fixed_ids) > cap:
        raise ValidationError(
            f"Required fixed prompt fields use {len(fixed_ids)} tokens and cannot fit cap {cap}"
        )
    if context_offsets is None:
        _, context_offsets = encode_context(tokenizer, context, offsets=True)
    positions = [0]
    positions.extend(
        sorted(
            {
                int(end)
                for start, end in context_offsets
                if end > start and 0 < end <= len(context)
            }
        )
    )
    if positions[-1] != len(context):
        positions.append(len(context))
    upper_index = min(len(positions) - 1, cap + 64)
    memo: dict[int, tuple[int, str, dict[str, tuple[int, int]], list[int], list[tuple[int, int]]]] = {}

    def evaluate(index: int):
        if index not in memo:
            candidate_context = context[: positions[index]]
            prompt, spans = render_prompt(question, candidate_context, template)
            ids, offsets = encode_prompt(tokenizer, prompt, offsets=True)
            memo[index] = len(ids), prompt, spans, ids, offsets
        return memo[index]

    low, high = 0, upper_index
    while low < high:
        middle = (low + high + 1) // 2
        if evaluate(middle)[0] <= cap:
            low = middle
        else:
            high = middle - 1
    best = low
    for candidate in range(best + 1, min(upper_index, best + 12) + 1):
        if evaluate(candidate)[0] <= cap:
            best = candidate
        else:
            break
    final_length, prompt, spans, ids, offsets = evaluate(best)
    final_context = context[: positions[best]]
    counts, crossings = attribute_offsets(offsets, spans)
    required = ("instruction", "question", "context_label", "answer_cue")
    if final_length > cap:
        raise ValidationError(f"Context-reserved prompt exceeds cap {cap}")
    if not all(spans[name][1] > spans[name][0] for name in required):
        raise ValidationError("The task_01 template has an empty required fixed segment")
    accounting = {
        "exact_final_input_tokens": final_length,
        "exact_visible_instruction_tokens": counts["instruction"],
        "exact_visible_question_tokens": counts["question"],
        "exact_visible_context_label_tokens": counts["context_label"],
        "final_visible_context_tokens": counts["context"],
        "exact_visible_answer_cue_tokens": counts["answer_cue"],
        "exact_special_tokens": counts["special"],
        "exact_unattributed_tokens": counts["other"],
        "boundary_crossing_token_count": crossings,
        "cap_saturated": final_length == cap,
        "instruction_survives_complete": True,
        "question_survives_complete": True,
        "context_label_survives_complete": True,
        "answer_cue_survives_complete": True,
        "all_fixed_fields_survive": True,
        "offset_attribution_ok": counts["other"] == 0,
        "prompt_sha256": sha256_text(prompt),
        "input_ids_sha256": sha256_text(canonical_json(ids)),
    }
    return prompt, final_context, ids, accounting


def normalize_space_lower(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def visible_evidence_recall(evidence_texts: Sequence[str], final_context: str) -> tuple[float | None, int, int]:
    cleaned = [normalize_space_lower(text) for text in evidence_texts if normalize_space_lower(text)]
    if not cleaned:
        return None, 0, 0
    visible = normalize_space_lower(final_context)
    found = sum(text in visible for text in cleaned)
    return found / len(cleaned), len(cleaned), found


def requested_tokens(source_tokens: int, ratio: float) -> int:
    return max(1, min(source_tokens, int(math.floor(source_tokens * float(ratio)))))


def head_context(
    tokenizer: Any,
    source: str,
    budget: int,
    source_ids: Sequence[int] | None = None,
    source_offsets: Sequence[tuple[int, int]] | None = None,
) -> tuple[str, int]:
    if source_ids is None or source_offsets is None:
        source_ids, source_offsets = encode_context(tokenizer, source, offsets=True)
    if budget >= len(source_ids):
        return source, len(source_ids)
    valid_offsets = [(start, end) for start, end in source_offsets if end > start]
    index = min(budget, len(valid_offsets))
    while index > 0:
        text = source[: valid_offsets[index - 1][1]]
        ids, _ = encode_context(tokenizer, text)
        if len(ids) <= budget:
            return text, len(ids)
        index -= 1
    return "", 0


def word_tokens(text: str) -> list[str]:
    return WORD_RE.findall(str(text or "").lower())


def bm25_ranking(question: str, sentences: Sequence[str]) -> list[int]:
    question_terms = word_tokens(question)
    tokenized = [word_tokens(sentence) for sentence in sentences]
    document_frequency: Counter[str] = Counter()
    for tokens in tokenized:
        document_frequency.update(set(tokens))
    n_documents = max(len(sentences), 1)
    average_length = sum(len(tokens) for tokens in tokenized) / n_documents or 1.0
    scores: list[float] = []
    for tokens in tokenized:
        counts = Counter(tokens)
        length = max(len(tokens), 1)
        score = 0.0
        for term in question_terms:
            frequency = counts.get(term, 0)
            if frequency == 0:
                continue
            frequency_documents = document_frequency.get(term, 0)
            inverse_document_frequency = math.log(
                1.0 + (n_documents - frequency_documents + 0.5) / (frequency_documents + 0.5)
            )
            denominator = frequency + 1.2 * (1.0 - 0.75 + 0.75 * length / average_length)
            score += inverse_document_frequency * frequency * 2.2 / denominator
        scores.append(score)
    return sorted(range(len(sentences)), key=lambda index: (-scores[index], index))


def pack_ranked_sentences(
    tokenizer: Any,
    sentences: Sequence[str],
    ranking: Sequence[int],
    budget: int,
    token_lengths: Sequence[int] | None = None,
) -> tuple[str, int, list[int]]:
    if not sentences or budget <= 0:
        return "", 0, []
    if token_lengths is None:
        token_lengths = [len(encode_context(tokenizer, sentence)[0]) for sentence in sentences]
    selected: list[int] = []
    approximate = 0
    delimiter_cost = 1
    for index in ranking:
        cost = int(token_lengths[index]) + (delimiter_cost if selected else 0)
        if approximate + cost <= budget:
            selected.append(index)
            approximate += cost
    if not selected:
        best = int(ranking[0])
        text, count = head_context(tokenizer, sentences[best], budget)
        return text, count, [best] if text else []
    priority = {index: rank for rank, index in enumerate(ranking)}
    while selected:
        ordered = sorted(selected)
        text = " ".join(sentences[index].strip() for index in ordered if sentences[index].strip())
        ids, _ = encode_context(tokenizer, text)
        if len(ids) <= budget:
            return text, len(ids), ordered
        worst = max(selected, key=lambda index: priority[index])
        selected.remove(worst)
    return "", 0, []


def stable_random_ranking(dataset: str, example_id: str, sentence_count: int, seed: int) -> list[int]:
    digest = hashlib.sha256(f"{seed}\0{dataset}\0{example_id}".encode("utf-8")).digest()
    local_seed = int.from_bytes(digest[:8], "big")
    ranking = list(range(sentence_count))
    random.Random(local_seed).shuffle(ranking)
    return ranking


def make_context_variant_from_cache(
    example: SelectedExample,
    method: str,
    ratio: float,
    random_seed: int,
    requested: int,
    row: Mapping[str, Any],
    tokenizer: Any,
) -> ContextVariant:
    text = str(row["compressed_context"])
    pre_value = row.get("pre_wrap_context_tokens")
    try:
        pre_wrap = int(float(pre_value)) if pre_value not in (None, "") else len(encode_context(tokenizer, text)[0])
    except (TypeError, ValueError):
        pre_wrap = len(encode_context(tokenizer, text)[0])
    metadata = row.get("native_metadata", {})
    if isinstance(metadata, str):
        with contextlib.suppress(json.JSONDecodeError):
            metadata = json.loads(metadata)
    return ContextVariant(
        dataset=example.dataset,
        example_id=example.example_id,
        method=method,
        ratio=ratio,
        random_seed=random_seed,
        text=text,
        requested_tokens=requested,
        pre_wrap_tokens=pre_wrap,
        reused=True,
        cache_source=str(row.get("cache_source", "checkpoint")),
        algorithm_signature=str(row.get("algorithm_signature", "")),
        native_metadata=metadata if isinstance(metadata, dict) else {},
    )


def store_variant(
    store: CompressionStore,
    example: SelectedExample,
    variant: ContextVariant,
) -> None:
    store.put(
        {
            "protocol_version": COMPRESSION_PROTOCOL_VERSION,
            "dataset": example.dataset,
            "example_id": example.example_id,
            "method": variant.method,
            "requested_ratio": variant.ratio,
            "random_seed": variant.random_seed,
            "source_sha256": example.source_sha256,
            "requested_context_tokens": variant.requested_tokens,
            "pre_wrap_context_tokens": variant.pre_wrap_tokens,
            "compressed_context": variant.text,
            "compressed_context_sha256": sha256_text(variant.text),
            "algorithm_signature": variant.algorithm_signature,
            "native_metadata": variant.native_metadata,
            "cache_source": str(store.checkpoint),
            "generated_at": utc_now(),
        }
    )


def ensure_llmlingua_variants(
    examples: Sequence[SelectedExample],
    ratios: Sequence[float],
    tokenizer: Any,
    store: CompressionStore,
    runner_factory: Callable[[], LLMLinguaRunner],
    existing_runner: LLMLinguaRunner | None,
    label: str,
) -> tuple[dict[tuple[str, str, str], ContextVariant], LLMLinguaRunner | None, dict[str, int]]:
    output: dict[tuple[str, str, str], ContextVariant] = {}
    reuse = 0
    generated = 0
    runner = existing_runner
    total = len(examples) * len(ratios)
    completed = 0
    for example in examples:
        for ratio in ratios:
            requested = requested_tokens(example.source_context_tokens, ratio)
            cached = store.get(
                example.dataset,
                example.example_id,
                "llmlingua",
                ratio,
                -1,
                example.source_sha256,
            )
            if cached is not None:
                variant = make_context_variant_from_cache(
                    example, "llmlingua", ratio, -1, requested, cached, tokenizer
                )
                reuse += 1
            else:
                if runner is None:
                    runner = runner_factory()
                    runner.load()
                text, native = runner.compress(example.source_context, example.question, ratio, requested)
                pre_wrap = len(encode_context(tokenizer, text)[0])
                variant = ContextVariant(
                    dataset=example.dataset,
                    example_id=example.example_id,
                    method="llmlingua",
                    ratio=ratio,
                    random_seed=-1,
                    text=text,
                    requested_tokens=requested,
                    pre_wrap_tokens=pre_wrap,
                    reused=False,
                    cache_source=str(store.checkpoint),
                    algorithm_signature=runner.signature,
                    native_metadata=native,
                )
                store_variant(store, example, variant)
                generated += 1
            output[(example.dataset, example.example_id, canonical_ratio(ratio))] = variant
            completed += 1
            if completed % 20 == 0 or completed == total:
                safe_print(f"LLMLingua {label}: {completed}/{total} ({reuse} reused, {generated} generated)")
    return output, runner, {"reused": reuse, "generated": generated, "total": total}


def calibration_accounting(
    examples: Sequence[SelectedExample],
    variants: Mapping[tuple[str, str, str], ContextVariant],
    tokenizer: Any,
    template: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    for index, example in enumerate(examples, 1):
        for ratio in CANDIDATE_RATIOS:
            variant = variants[(example.dataset, example.example_id, canonical_ratio(ratio))]
            _, offsets = encode_context(tokenizer, variant.text, offsets=True)
            for cap in CAPS:
                _, _, _, exact = reserve_context_prompt(
                    tokenizer,
                    example.question,
                    variant.text,
                    cap,
                    template,
                    context_offsets=offsets,
                )
                requested = variant.requested_tokens
                pre_wrap = variant.pre_wrap_tokens
                visible = int(exact["final_visible_context_tokens"])
                discrepancies = (
                    abs(requested - pre_wrap),
                    abs(pre_wrap - visible),
                    abs(requested - visible),
                )
                rows.append(
                    {
                        "dataset": example.dataset,
                        "example_id": example.example_id,
                        "cap": cap,
                        "requested_ratio": ratio,
                        "requested_context_tokens": requested,
                        "pre_wrap_context_tokens": pre_wrap,
                        "final_visible_context_tokens": visible,
                        "all_three_budgets_distinct": len({requested, pre_wrap, visible}) == 3,
                        "any_budget_divergence": len({requested, pre_wrap, visible}) > 1,
                        "requested_pre_wrap_abs_discrepancy": discrepancies[0],
                        "pre_wrap_final_abs_discrepancy": discrepancies[1],
                        "requested_final_abs_discrepancy": discrepancies[2],
                        "max_pairwise_abs_discrepancy": max(discrepancies),
                        "prompt_sha256": exact["prompt_sha256"],
                    }
                )
        if index % 32 == 0 or index == len(examples):
            safe_print(f"Outcome-blind calibration accounting: {index}/{len(examples)}")
    cells: list[dict[str, Any]] = []
    for cap in CAPS:
        for ratio in CANDIDATE_RATIOS:
            subset = [row for row in rows if row["cap"] == cap and row["requested_ratio"] == ratio]
            if not subset:
                raise ValidationError(f"No calibration rows for cap={cap}, ratio={ratio}")
            max_discrepancies = [float(row["max_pairwise_abs_discrepancy"]) for row in subset]
            requested_pre = [float(row["requested_pre_wrap_abs_discrepancy"]) for row in subset]
            pre_final = [float(row["pre_wrap_final_abs_discrepancy"]) for row in subset]
            fraction_all_three = statistics.fmean(
                float(row["all_three_budgets_distinct"]) for row in subset
            )
            fraction_any = statistics.fmean(float(row["any_budget_divergence"]) for row in subset)
            median_discrepancy = statistics.median(max_discrepancies)
            cell = {
                "cap": cap,
                "requested_ratio": ratio,
                "n_examples": len(subset),
                "datasets": dict(Counter(row["dataset"] for row in subset)),
                "all_three_budgets_distinct_fraction": fraction_all_three,
                "any_budget_divergence_fraction": fraction_any,
                "median_max_pairwise_abs_discrepancy_tokens": median_discrepancy,
                "median_requested_pre_wrap_abs_discrepancy_tokens": statistics.median(requested_pre),
                "median_pre_wrap_final_abs_discrepancy_tokens": statistics.median(pre_final),
                "mean_max_pairwise_abs_discrepancy_tokens": statistics.fmean(max_discrepancies),
                "selection_objective": fraction_all_three * median_discrepancy,
                "genuine_divergence": bool(fraction_all_three >= 0.25 and median_discrepancy >= 4.0),
            }
            cells.append(cell)
    return rows, cells


def select_frozen_ratios(
    calibration_examples: Sequence[SelectedExample],
    variants: Mapping[tuple[str, str, str], ContextVariant],
    cells: Sequence[Mapping[str, Any]],
    task01: Mapping[str, Any],
    existing_manifest_path: Path,
) -> tuple[dict[int, float], dict[str, Any]]:
    output_hashes = [
        (
            example.dataset,
            example.example_id,
            canonical_ratio(ratio),
            sha256_text(variants[(example.dataset, example.example_id, canonical_ratio(ratio))].text),
        )
        for example in calibration_examples
        for ratio in CANDIDATE_RATIOS
    ]
    fingerprint_payload = {
        "split_rule": task01["split_manifest"]["rule"],
        "calibration_ids": [
            (example.dataset, example.example_id, example.split_sha256)
            for example in calibration_examples
        ],
        "template_sha256": task01["template_sha256"],
        "candidate_ratios": CANDIDATE_RATIOS,
        "caps": CAPS,
        "llmlingua_output_hashes": output_hashes,
    }
    fingerprint = sha256_text(canonical_json(fingerprint_payload))
    if existing_manifest_path.is_file():
        existing, schema = load_json_object(existing_manifest_path)
        if (
            "selection_fingerprint" in schema
            and existing.get("selection_fingerprint") == fingerprint
            and isinstance(existing.get("selected_ratios_by_cap"), dict)
        ):
            selected = {
                int(cap): float(ratio)
                for cap, ratio in existing["selected_ratios_by_cap"].items()
                if int(cap) in CAPS and float(ratio) in CANDIDATE_RATIOS
            }
            if len(selected) == len(CAPS):
                return selected, existing
    selected: dict[int, float] = {}
    selected_cells: list[dict[str, Any]] = []
    for cap in CAPS:
        eligible = [dict(cell) for cell in cells if int(cell["cap"]) == cap]
        chosen = sorted(
            eligible,
            key=lambda cell: (
                -float(cell["selection_objective"]),
                -float(cell["all_three_budgets_distinct_fraction"]),
                -float(cell["median_max_pairwise_abs_discrepancy_tokens"]),
                float(cell["requested_ratio"]),
            ),
        )[0]
        chosen["selected"] = True
        selected[cap] = float(chosen["requested_ratio"])
        selected_cells.append(chosen)
    manifest = {
        "generated_at": utc_now(),
        "selection_frozen_at": utc_now(),
        "selection_fingerprint": fingerprint,
        "outcome_blind": True,
        "calibration_split": "task_01 calibration",
        "test_split": "task_01 test",
        "calibration_fields_used": [
            "dataset",
            "example_id",
            "question",
            "source_context",
            "source_context_tokens",
            "LLMLingua compressed context",
            "requested ratio",
            "reader cap",
            "exact tokenizer accounting",
        ],
        "qa_fields_excluded_from_selection": ["gold_answers", "prediction", "em", "f1", "token_f1"],
        "selection_population": "LLMLingua calibration outputs pooled across the two benchmark types",
        "selection_rule": (
            "Within each reader cap, maximize "
            "fraction(all three budgets distinct) * median(max pairwise absolute token discrepancy); "
            "break ties by fraction, median discrepancy, then lower ratio."
        ),
        "candidate_ratios": list(CANDIDATE_RATIOS),
        "caps": list(CAPS),
        "thresholds": {
            "minimum_all_three_distinct_fraction": 0.25,
            "minimum_median_abs_discrepancy_tokens": 4,
            "minimum_selected_cells_passing": 2,
        },
        "calibration_examples": [
            {
                "dataset": example.dataset,
                "example_id": example.example_id,
                "split_sha256": example.split_sha256,
                "selection_rank": example.selection_rank,
            }
            for example in calibration_examples
        ],
        "cells": [dict(cell) for cell in cells],
        "selected_cells": selected_cells,
        "selected_ratios_by_cap": {str(cap): ratio for cap, ratio in selected.items()},
        "selected_cells_passing_thresholds": sum(bool(cell["genuine_divergence"]) for cell in selected_cells),
    }
    atomic_write_json(existing_manifest_path, manifest)
    return selected, manifest