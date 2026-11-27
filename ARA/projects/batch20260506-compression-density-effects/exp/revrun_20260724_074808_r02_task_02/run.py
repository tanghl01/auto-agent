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
import contextlib
import csv
import gc
import hashlib
import importlib.metadata
import inspect
import json
import math
import os
import random
import re
import sqlite3
import statistics
import string
import sys
import time
import traceback
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_DATASETS_OFFLINE", "1")
os.environ.setdefault("WANDB_DISABLED", "true")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


HERE = Path(__file__).resolve().parent
OUTPUT_DIR = HERE / "remediation" / "task_02"
RESULTS_PATH = HERE / "results.json"
CHECKPOINT_PATH = OUTPUT_DIR / ".inference_checkpoint.sqlite3"
PIPELINE_VERSION = "ttr-prompt-safe-controls-v2"
RANDOM_SALTS = ("ttr-random-0", "ttr-random-1", "ttr-random-2")
GPU_BUDGET_BYTES = int(9.6 * 1024**3)
INSTRUCTION = "Answer the question using only the provided context. Respond with a short answer."
PRIMARY_TEMPLATE = (
    INSTRUCTION
    + "\n\nQuestion: {question}\n\nContext:\n{context_text}\n\nAnswer:"
)
SECONDARY_USER_TEMPLATE = "Question: {question}\n\nContext:\n{context_text}\n\nAnswer:"
WORD_RE = re.compile(r"\w+", flags=re.UNICODE)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
TRUE_VALUES = {"1", "true", "t", "yes", "y"}
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
INFERENCE_SEMANTICS = {
    "pipeline_version": PIPELINE_VERSION,
    "generation": {
        "do_sample": False,
        "num_beams": 1,
        "max_new_tokens_from_reader_spec": True,
        "postprocess": "strip_then_first_line",
    },
    "prompt_budget": "analysis_cap_minus_generation_reserve",
    "tokenizer_truncation": False,
    "random_salts": RANDOM_SALTS,
}


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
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


class ValidationError(RuntimeError):
    pass


class AssetError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_text(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def normalize_identifier(value: Any) -> str:
    return unicodedata.normalize("NFC", str(value)).strip()


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in TRUE_VALUES


def canonical_ratio(value: Any) -> str:
    try:
        return format(float(value), ".12g")
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid nominal ratio: {value!r}") from exc


def as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "missing"


def signature_string(callable_object: Any) -> str:
    try:
        return str(inspect.signature(callable_object))
    except (TypeError, ValueError):
        return "unavailable"


def resolve_column(
    schema: Iterable[str],
    candidates: Sequence[str],
    label: str,
    required: bool = True,
) -> str | None:
    available = set(schema)
    for candidate in candidates:
        if candidate in available:
            return candidate
    if required:
        raise ValidationError(
            f"Missing {label}; inspected schema has {sorted(available)}"
        )
    return None


def derive_project_root(script_path: Path) -> Path:
    for candidate in (script_path.parent, *script_path.parents):
        benchmark = candidate / "exp" / "task_01" / "benchmark_cache" / "benchmark.jsonl"
        if benchmark.is_file() and (candidate / "writing").is_dir() and (candidate / "idea").is_dir():
            return candidate
    raise FileNotFoundError(
        "Could not derive the project root from Path(__file__).resolve(); "
        "no ancestor contains exp/task_01/benchmark_cache, writing, and idea"
    )


def discover_task01_dir() -> Path:
    override = os.environ.get("TASK01_DIR")
    if override:
        candidate = Path(override).expanduser().resolve()
        required = candidate / "remediation" / "task_01" / "authoritative_data_model_spec.json"
        if not required.is_file():
            raise FileNotFoundError(f"TASK01_DIR lacks {required.name}: {candidate}")
        return candidate
    name = HERE.name
    candidates: list[Path] = []
    if "_task_" in name:
        prefix = name.rsplit("_task_", 1)[0]
        candidates.append(HERE.parent / f"{prefix}_task_01")
    candidates.append(HERE.parent / "task_01")
    qualified = []
    for candidate in candidates:
        required = candidate / "remediation" / "task_01" / "authoritative_data_model_spec.json"
        if required.is_file() and candidate not in qualified:
            qualified.append(candidate)
    if len(qualified) != 1:
        raise FileNotFoundError(
            "Could not uniquely resolve the matching task_01 dependency; "
            f"qualified candidates={list(map(str, qualified))}. Set TASK01_DIR explicitly."
        )
    return qualified[0]


def project_uri_to_path(uri: str, project_root: Path) -> Path:
    prefix = "project://"
    if not str(uri).startswith(prefix):
        raise ValidationError(f"Expected project:// URI, received {uri!r}")
    relative = str(uri)[len(prefix) :]
    path = (project_root / relative).resolve()
    try:
        path.relative_to(project_root.resolve())
    except ValueError as exc:
        raise ValidationError(f"Project URI escapes the project root: {uri}") from exc
    return path


def load_json_object(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValidationError(f"Expected a JSON object in {path}")
    return value


def load_csv_rows(
    path: Path,
    required_columns: Sequence[str],
) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        schema = list(reader.fieldnames or [])
        missing = sorted(set(required_columns) - set(schema))
        if missing:
            raise ValidationError(
                f"{path} is missing {missing}; inspected schema={schema}"
            )
        rows = list(reader)
    return schema, rows


def verify_locked_outputs(task01_data_dir: Path, checksums: Mapping[str, Any]) -> dict[str, str]:
    expected = checksums.get("locked_output_sha256")
    if not isinstance(expected, dict) or not expected:
        raise ValidationError("task_01 artifact_checksums.json lacks locked_output_sha256")
    actual: dict[str, str] = {}
    for name, recorded in sorted(expected.items()):
        path = task01_data_dir / str(name)
        if not path.is_file():
            raise FileNotFoundError(f"Missing locked task_01 output: {path}")
        digest = sha256_file(path)
        if digest != str(recorded):
            raise ValidationError(
                f"Locked task_01 checksum mismatch for {path}: {digest} != {recorded}"
            )
        actual[str(name)] = digest
    return actual


@dataclass
class BenchmarkIndex:
    path: Path
    id_column: str
    dataset_column: str
    offsets: dict[str, int]
    schema: list[str]
    sha256: str
    row_count: int

    def load(self, handle: Any, benchmark_id: str) -> dict[str, Any]:
        offset = self.offsets.get(benchmark_id)
        if offset is None:
            raise ValidationError(f"Benchmark ID not indexed: {benchmark_id}")
        handle.seek(offset)
        line = handle.readline()
        if not line:
            raise ValidationError(f"Benchmark offset is invalid for {benchmark_id}")
        row = json.loads(line)
        if normalize_identifier(row.get(self.id_column)) != benchmark_id:
            raise ValidationError(f"Benchmark index mismatch for {benchmark_id}")
        return row


@dataclass
class CompressorIndex:
    path: Path
    id_column: str
    method_column: str
    ratio_column: str
    text_column: str
    offsets: dict[str, list[int]]
    keys_by_id: dict[str, set[tuple[str, str]]]
    schema: list[str]
    sha256: str
    row_count: int
    empty_rows: list[tuple[str, str, str]]
    native_columns: list[str]
    native_nonmissing_by_method: dict[str, int]

    def load(self, handle: Any, benchmark_id: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for offset in self.offsets.get(benchmark_id, []):
            handle.seek(offset)
            line = handle.readline()
            if not line:
                raise ValidationError(f"Compressor offset is invalid for {benchmark_id}")
            row = json.loads(line)
            if normalize_identifier(row.get(self.id_column)) != benchmark_id:
                raise ValidationError(f"Compressor index mismatch for {benchmark_id}")
            result.append(row)
        return result


def first_jsonl_row(path: Path) -> tuple[int, dict[str, Any]]:
    with path.open("rb") as handle:
        while True:
            offset = handle.tell()
            line = handle.readline()
            if not line:
                break
            if line.strip():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValidationError(f"JSONL row is not an object in {path}")
                return offset, row
    raise ValidationError(f"No JSON objects found in {path}")


def build_benchmark_index(path: Path, expected_sha256: str) -> BenchmarkIndex:
    _, first = first_jsonl_row(path)
    first_schema = list(first)
    id_col = resolve_column(first_schema, ("id", "example_id", "benchmark_id"), "benchmark ID")
    dataset_col = resolve_column(first_schema, ("dataset", "dataset_name"), "benchmark dataset")
    resolve_column(first_schema, ("question", "query"), "benchmark question")
    resolve_column(first_schema, ("gold_answers", "answers", "reference_answers"), "benchmark answers")
    resolve_column(
        first_schema,
        ("context_paragraphs", "contexts", "context"),
        "benchmark context",
    )
    offsets: dict[str, int] = {}
    schema: set[str] = set()
    digest = hashlib.sha256()
    rows = 0
    with path.open("rb") as handle:
        while True:
            offset = handle.tell()
            line = handle.readline()
            if not line:
                break
            digest.update(line)
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValidationError(f"Non-object benchmark row at byte {offset}")
            schema.update(row)
            benchmark_id = normalize_identifier(row.get(id_col))
            if not benchmark_id:
                raise ValidationError(f"Empty benchmark ID at byte {offset}")
            if benchmark_id in offsets:
                raise ValidationError(f"Duplicate benchmark ID: {benchmark_id}")
            offsets[benchmark_id] = offset
            rows += 1
    actual = digest.hexdigest()
    if actual != expected_sha256:
        raise ValidationError(
            f"Benchmark checksum mismatch: {actual} != {expected_sha256}"
        )
    return BenchmarkIndex(
        path=path,
        id_column=str(id_col),
        dataset_column=str(dataset_col),
        offsets=offsets,
        schema=sorted(schema),
        sha256=actual,
        row_count=rows,
    )


def looks_like_native_saliency(name: str) -> bool:
    lowered = name.lower()
    return any(fragment in lowered for fragment in ("salien", "importance", "native_score"))


def build_compressor_index(path: Path, expected_sha256: str) -> CompressorIndex:
    _, first = first_jsonl_row(path)
    first_schema = list(first)
    id_col = resolve_column(first_schema, ("example_id", "id", "benchmark_id"), "compressor ID")
    method_col = resolve_column(first_schema, ("method", "compressor", "condition"), "compressor method")
    ratio_col = resolve_column(
        first_schema,
        ("nominal_ratio", "requested_ratio", "retention_ratio"),
        "compressor nominal ratio",
    )
    text_col = resolve_column(
        first_schema,
        ("compressed_text", "compressed_context", "context_text"),
        "compressed text",
    )
    offsets: dict[str, list[int]] = defaultdict(list)
    keys_by_id: dict[str, set[tuple[str, str]]] = defaultdict(set)
    schema: set[str] = set()
    digest = hashlib.sha256()
    rows = 0
    empty: list[tuple[str, str, str]] = []
    native_nonmissing: Counter[str] = Counter()
    with path.open("rb") as handle:
        while True:
            offset = handle.tell()
            line = handle.readline()
            if not line:
                break
            digest.update(line)
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValidationError(f"Non-object compressor row at byte {offset}")
            schema.update(row)
            benchmark_id = normalize_identifier(row.get(id_col))
            method = normalize_identifier(row.get(method_col))
            ratio = canonical_ratio(row.get(ratio_col))
            if not benchmark_id or not method:
                raise ValidationError(f"Incomplete compressor key at byte {offset}")
            key = (method, ratio)
            if key in keys_by_id[benchmark_id]:
                raise ValidationError(
                    f"Duplicate compressor key for {benchmark_id}: {key}"
                )
            keys_by_id[benchmark_id].add(key)
            offsets[benchmark_id].append(offset)
            if not str(row.get(text_col, "")).strip():
                empty.append((benchmark_id, method, ratio))
            for column, value in row.items():
                if looks_like_native_saliency(column) and value not in (None, "", [], {}):
                    native_nonmissing[method] += 1
            rows += 1
    actual = digest.hexdigest()
    if actual != expected_sha256:
        raise ValidationError(
            f"Compressor checksum mismatch: {actual} != {expected_sha256}"
        )
    native_columns = sorted(column for column in schema if looks_like_native_saliency(column))
    return CompressorIndex(
        path=path,
        id_column=str(id_col),
        method_column=str(method_col),
        ratio_column=str(ratio_col),
        text_column=str(text_col),
        offsets=dict(offsets),
        keys_by_id=dict(keys_by_id),
        schema=sorted(schema),
        sha256=actual,
        row_count=rows,
        empty_rows=empty,
        native_columns=native_columns,
        native_nonmissing_by_method=dict(native_nonmissing),
    )


@dataclass
class ConditionInspection:
    schema: list[str]
    metric_columns: list[str]
    metric_families: dict[str, list[str]]
    row_count: int
    sha256: str
    legacy_no_compression: dict[tuple[str, str], dict[str, Any]]
    resolved_columns: dict[str, str | None]


def inspect_condition_artifact(
    path: Path,
    expected_sha256: str,
    locked_ids: set[str],
) -> ConditionInspection:
    _, first = first_jsonl_row(path)
    first_schema = list(first)
    id_col = resolve_column(first_schema, ("example_id", "id", "benchmark_id"), "condition ID")
    dataset_col = resolve_column(first_schema, ("dataset", "dataset_name"), "condition dataset")
    control_col = resolve_column(first_schema, ("control", "condition", "method"), "condition label")
    em_col = resolve_column(first_schema, ("em", "exact_match"), "condition EM", required=False)
    f1_col = resolve_column(first_schema, ("f1", "token_f1"), "condition F1", required=False)
    prediction_col = resolve_column(
        first_schema,
        ("prediction", "predicted_answer", "output"),
        "condition prediction",
        required=False,
    )
    schema: set[str] = set()
    digest = hashlib.sha256()
    rows = 0
    legacy: dict[tuple[str, str], dict[str, Any]] = {}
    with path.open("rb") as handle:
        while True:
            line = handle.readline()
            if not line:
                break
            digest.update(line)
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValidationError(f"Non-object condition row in {path}")
            schema.update(row)
            rows += 1
            benchmark_id = normalize_identifier(row.get(id_col))
            if benchmark_id not in locked_ids:
                continue
            if normalize_identifier(row.get(control_col)) != "no_compression":
                continue
            dataset = normalize_identifier(row.get(dataset_col))
            key = (dataset, benchmark_id)
            if key in legacy:
                raise ValidationError(f"Duplicate legacy no-compression condition: {key}")
            record: dict[str, Any] = {}
            if em_col is not None and em_col in row:
                record["em"] = as_float(row.get(em_col))
            if f1_col is not None and f1_col in row:
                record["f1"] = as_float(row.get(f1_col))
            if prediction_col is not None and prediction_col in row:
                record["prediction"] = str(row.get(prediction_col, ""))
            legacy[key] = record
    actual = digest.hexdigest()
    if actual != expected_sha256:
        raise ValidationError(
            f"Condition artifact checksum mismatch: {actual} != {expected_sha256}"
        )
    sorted_schema = sorted(schema)
    families = {
        prefix: sorted(column for column in sorted_schema if column.startswith(prefix))
        for prefix in METRIC_PREFIXES
    }
    metric_names = {
        column
        for column in sorted_schema
        if column in {
            "em",
            "f1",
            "exact_match",
            "token_f1",
            "prediction",
            "valid_output",
            "base_em",
            "base_f1",
        }
        or any(column.startswith(prefix) for prefix in METRIC_PREFIXES)
    }
    return ConditionInspection(
        schema=sorted_schema,
        metric_columns=sorted(metric_names),
        metric_families=families,
        row_count=rows,
        sha256=actual,
        legacy_no_compression=legacy,
        resolved_columns={
            "id": id_col,
            "dataset": dataset_col,
            "control": control_col,
            "em": em_col,
            "f1": f1_col,
            "prediction": prediction_col,
        },
    )


def flatten_strings(value: Any) -> list[str]:
    output: list[str] = []
    if isinstance(value, str):
        text = value.strip()
        if text:
            output.append(text)
    elif isinstance(value, (list, tuple)):
        for item in value:
            output.extend(flatten_strings(item))
    return output


def normalize_answers(value: Any) -> list[str]:
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith("[") or text.startswith("{"):
            with contextlib.suppress(json.JSONDecodeError):
                return normalize_answers(json.loads(text))
        return [text]
    if isinstance(value, dict):
        result: list[str] = []
        for key in ("aliases", "answer", "answers", "text", "value"):
            if key in value:
                result.extend(normalize_answers(value[key]))
        return list(dict.fromkeys(result))
    if isinstance(value, (list, tuple)):
        result = []
        for item in value:
            result.extend(normalize_answers(item))
        return list(dict.fromkeys(result))
    return []


def normalize_qa_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).lower()
    text = "".join(character for character in text if character not in string.punctuation)
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    return " ".join(text.split())


def exact_match_score(prediction: str, gold_answers: Sequence[str]) -> float:
    normalized = normalize_qa_text(prediction)
    return float(
        any(
            normalized == normalize_qa_text(answer)
            for answer in gold_answers
            if str(answer).strip()
        )
    )


def token_f1_score(prediction: str, gold_answers: Sequence[str]) -> float:
    prediction_tokens = normalize_qa_text(prediction).split()
    if not gold_answers:
        return 0.0
    best = 0.0
    prediction_counts = Counter(prediction_tokens)
    for answer in gold_answers:
        answer_tokens = normalize_qa_text(answer).split()
        if not prediction_tokens or not answer_tokens:
            score = float(prediction_tokens == answer_tokens)
        else:
            overlap = sum((prediction_counts & Counter(answer_tokens)).values())
            if overlap == 0:
                score = 0.0
            else:
                precision = overlap / len(prediction_tokens)
                recall = overlap / len(answer_tokens)
                score = 2.0 * precision * recall / (precision + recall)
        best = max(best, score)
    return float(best)


def word_tokens(text: str) -> list[str]:
    return WORD_RE.findall(str(text or "").lower())


def bm25_ranking(question: str, passages: Sequence[str]) -> list[int]:
    query = word_tokens(question)
    documents = [word_tokens(passage) for passage in passages]
    document_frequency: Counter[str] = Counter()
    for tokens in documents:
        document_frequency.update(set(tokens))
    n_documents = max(len(documents), 1)
    average_length = sum(len(tokens) for tokens in documents) / n_documents or 1.0
    scores: list[float] = []
    for tokens in documents:
        counts = Counter(tokens)
        length = max(len(tokens), 1)
        score = 0.0
        for term in query:
            frequency = counts.get(term, 0)
            if not frequency:
                continue
            frequency_documents = document_frequency.get(term, 0)
            inverse_document_frequency = math.log(
                1.0
                + (n_documents - frequency_documents + 0.5)
                / (frequency_documents + 0.5)
            )
            denominator = frequency + 1.2 * (
                1.0 - 0.75 + 0.75 * length / average_length
            )
            score += inverse_document_frequency * frequency * 2.2 / denominator
        scores.append(score)
    return sorted(range(len(passages)), key=lambda index: (-scores[index], index))


def deterministic_random_ranking(
    salt: str,
    dataset: str,
    benchmark_id: str,
    size: int,
) -> tuple[list[int], str]:
    material = (
        salt.encode("utf-8")
        + b"\0"
        + dataset.encode("utf-8")
        + b"\0"
        + benchmark_id.encode("utf-8")
    )
    digest = hashlib.sha256(material).hexdigest()
    seed = int.from_bytes(bytes.fromhex(digest)[:8], byteorder="big", signed=False)
    ranking = list(range(size))
    random.Random(seed).shuffle(ranking)
    return ranking, digest


def ranked_text(
    units: Sequence[str],
    ranking: Sequence[int],
    separator: str,
) -> tuple[str, list[int]]:
    parts: list[str] = []
    ends: list[int] = []
    length = 0
    for index in ranking:
        text = str(units[index]).strip()
        if not text:
            continue
        if parts:
            length += len(separator)
        parts.append(text)
        length += len(text)
        ends.append(length)
    return separator.join(parts), ends


def source_sentences(example: Mapping[str, Any], sentence_column: str | None) -> list[str]:
    if sentence_column is not None:
        sentences = flatten_strings(example.get(sentence_column))
        if sentences:
            return sentences
    paragraphs = flatten_strings(example.get("context_paragraphs"))
    return [
        sentence.strip()
        for paragraph in paragraphs
        for sentence in SENTENCE_RE.split(paragraph.replace("\n", " "))
        if sentence.strip()
    ]


def cache_roots() -> list[Path]:
    roots: list[Path] = []
    explicit_hub = os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE")
    if explicit_hub:
        roots.append(Path(explicit_hub).expanduser())
    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        roots.append(Path(hf_home).expanduser() / "hub")
    roots.append(Path.home() / ".cache" / "huggingface" / "hub")
    unique: list[Path] = []
    for root in roots:
        resolved = root.resolve()
        if resolved not in unique:
            unique.append(resolved)
    return unique


def resolve_reader_snapshot(reader_role: str, reader_spec: Mapping[str, Any]) -> Path:
    override_name = f"{reader_role.upper()}_READER_SNAPSHOT"
    override = os.environ.get(override_name)
    revision = str(reader_spec.get("model_revision", ""))
    if not revision:
        raise ValidationError(f"Reader {reader_role} has no locked model revision")
    if override:
        candidate = Path(override).expanduser().resolve()
        if not candidate.is_dir():
            raise FileNotFoundError(f"{override_name} is not a directory: {candidate}")
        return candidate
    uri = str(reader_spec.get("snapshot_uri", ""))
    prefix = "hf-cache://"
    if not uri.startswith(prefix):
        raise ValidationError(f"Reader {reader_role} has invalid snapshot URI: {uri}")
    relative = Path(uri[len(prefix) :])
    for root in cache_roots():
        candidate = root / relative
        if candidate.is_dir():
            return candidate.resolve()
    raise FileNotFoundError(
        f"Locked {reader_role} reader snapshot is unavailable offline: {uri}"
    )


def verify_reader_snapshot(
    reader_role: str,
    reader_spec: Mapping[str, Any],
    snapshot: Path,
    validate_weight_hashes: bool,
) -> dict[str, Any]:
    revision = str(reader_spec["model_revision"])
    if snapshot.name != revision:
        raise ValidationError(
            f"{reader_role} snapshot revision mismatch: {snapshot.name} != {revision}"
        )
    verified: dict[str, str] = {}
    config_path = snapshot / "config.json"
    if not config_path.is_file():
        raise FileNotFoundError(f"Missing reader config: {config_path}")
    config_digest = sha256_file(config_path)
    if config_digest != str(reader_spec["config_sha256"]):
        raise ValidationError(f"{reader_role} config checksum mismatch")
    verified["config.json"] = config_digest
    tokenizer_hashes = reader_spec.get("tokenizer_asset_hashes", {})
    if not isinstance(tokenizer_hashes, dict) or not tokenizer_hashes:
        raise ValidationError(f"{reader_role} tokenizer asset hashes are absent")
    for name, expected in sorted(tokenizer_hashes.items()):
        path = snapshot / str(name)
        if not path.is_file():
            raise FileNotFoundError(f"Missing tokenizer asset: {path}")
        actual = sha256_file(path)
        if actual != str(expected):
            raise ValidationError(
                f"{reader_role} tokenizer checksum mismatch for {name}"
            )
        verified[str(name)] = actual
    weights = reader_spec.get("weight_files", [])
    if not isinstance(weights, list) or not weights:
        raise ValidationError(f"{reader_role} has no locked weight files")
    weight_status: list[dict[str, Any]] = []
    for item in weights:
        if not isinstance(item, dict):
            raise ValidationError(f"Malformed {reader_role} weight declaration")
        path = snapshot / str(item.get("name", ""))
        if not path.is_file():
            raise FileNotFoundError(f"Missing reader weights: {path}")
        expected_size = int(item.get("size_bytes", -1))
        actual_size = path.stat().st_size
        if expected_size >= 0 and actual_size != expected_size:
            raise ValidationError(
                f"{reader_role} weight size mismatch for {path.name}: "
                f"{actual_size} != {expected_size}"
            )
        actual_hash = None
        if validate_weight_hashes:
            actual_hash = sha256_file(path)
            if actual_hash != str(item.get("sha256")):
                raise ValidationError(
                    f"{reader_role} weight checksum mismatch for {path.name}"
                )
        weight_status.append(
            {
                "name": path.name,
                "size_bytes": actual_size,
                "sha256": str(item.get("sha256")),
                "hash_validated_at_runtime": bool(validate_weight_hashes),
                "runtime_sha256": actual_hash,
            }
        )
    return {
        "snapshot": str(snapshot),
        "revision": revision,
        "verified_assets": verified,
        "weights": weight_status,
    }


@dataclass
class RenderedPrompt:
    text: str
    spans: dict[str, tuple[int, int]]
    evidence_span: tuple[int, int]
    answer_cue: str


@dataclass
class EvidenceEncoding:
    text: str
    token_ids: list[int]
    offsets: list[tuple[int, int]]
    prefix_ends: list[int]
    sha256: str


@dataclass
class PromptMaterial:
    prompt_text: str
    context_text: str
    input_ids: list[int]
    prompt_sha256: str
    input_ids_sha256: str
    stored_candidate_tokens: int
    selected_pre_template_tokens: int
    final_visible_tokens: int
    total_prompt_tokens: int
    fixed_prompt_tokens: int
    special_tokens: int
    instruction_tokens: int
    question_tokens: int
    answer_cue_tokens: int
    wrapper_tokens: int
    boundary_crossing_tokens: int
    unit_count: int
    partial_unit: bool
    selection_algorithm: str
    selection_digest: str
    audit: dict[str, Any]
    result: "PredictionResult | None" = None
    cache_hit: bool = False


def normalized_presence_text(value: str) -> str:
    value = unicodedata.normalize("NFC", value)
    value = re.sub(r"\s+", " ", value).strip()
    value = re.sub(r"\s+([:;,.!?])", r"\1", value)
    return value


def overlap_length(left: tuple[int, int], right: tuple[int, int]) -> int:
    return max(0, min(left[1], right[1]) - max(left[0], right[0]))


def span_is_offset_covered(
    span: tuple[int, int],
    text: str,
    offsets: Sequence[tuple[int, int]],
) -> bool:
    relevant = [
        (max(start, span[0]), min(end, span[1]))
        for start, end in offsets
        if end > start and overlap_length((start, end), span) > 0
    ]
    for position in range(span[0], span[1]):
        if text[position].isspace():
            continue
        if not any(start <= position < end for start, end in relevant):
            return False
    return True


def attribute_prompt_tokens(
    offsets: Sequence[tuple[int, int]],
    spans: Mapping[str, tuple[int, int]],
) -> tuple[dict[str, int], int]:
    counts: Counter[str] = Counter()
    boundary_crossings = 0
    categories = ("instruction", "question", "evidence", "answer_cue")
    for offset in offsets:
        start, end = offset
        if start == end:
            counts["special"] += 1
            continue
        overlaps = [
            (overlap_length(offset, spans[name]), name)
            for name in categories
            if name in spans and overlap_length(offset, spans[name]) > 0
        ]
        if len(overlaps) > 1:
            boundary_crossings += 1
        if overlaps:
            counts[max(overlaps, key=lambda item: (item[0], item[1]))[1]] += 1
        else:
            counts["wrapper"] += 1
    for category in (*categories, "special", "wrapper"):
        counts.setdefault(category, 0)
    return dict(counts), boundary_crossings


class PromptBuilder:
    def __init__(
        self,
        tokenizer: Any,
        reader_role: str,
        cap: int,
        generation_reserve: int,
    ) -> None:
        self.tokenizer = tokenizer
        self.reader_role = reader_role
        self.cap = int(cap)
        self.generation_reserve = int(generation_reserve)
        self.effective_cap = self.cap - self.generation_reserve
        if self.effective_cap <= 0:
            raise ValidationError(
                f"Reader {reader_role} has nonpositive effective input cap"
            )
        self.evidence_cache: dict[str, EvidenceEncoding] = {}
        self.fixed_token_cache: dict[str, int] = {}

    def render(self, question: str, context: str) -> RenderedPrompt:
        if self.reader_role == "primary":
            pieces = [
                ("instruction", INSTRUCTION),
                ("wrapper_question", "\n\nQuestion: "),
                ("question", question),
                ("wrapper_context", "\n\nContext:\n"),
                ("evidence", context),
                ("answer_cue", "\n\nAnswer:"),
            ]
            text = ""
            spans: dict[str, tuple[int, int]] = {}
            for name, value in pieces:
                start = len(text)
                text += value
                if name in {"instruction", "question", "evidence", "answer_cue"}:
                    spans[name] = (start, len(text))
            return RenderedPrompt(
                text=text,
                spans=spans,
                evidence_span=spans["evidence"],
                answer_cue="\n\nAnswer:",
            )
        user_content = SECONDARY_USER_TEMPLATE.format(
            question=question,
            context_text=context,
        )
        messages = [
            {"role": "system", "content": INSTRUCTION},
            {"role": "user", "content": user_content},
        ]
        apply_template = getattr(self.tokenizer, "apply_chat_template", None)
        if apply_template is None:
            raise ValidationError("Secondary tokenizer has no chat template API")
        rendered = apply_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        if not isinstance(rendered, str) or not rendered:
            raise ValidationError("Secondary chat template returned no prompt text")
        instruction_start = rendered.find(INSTRUCTION)
        if instruction_start < 0:
            raise ValidationError("Secondary chat prompt lost the complete instruction")
        user_start = rendered.find(user_content, instruction_start + len(INSTRUCTION))
        if user_start < 0:
            raise ValidationError("Secondary chat prompt lost the complete user content")
        question_prefix = "Question: "
        context_prefix = "\n\nContext:\n"
        answer_cue = "\n\nAnswer:"
        question_start = user_start + len(question_prefix)
        question_end = question_start + len(question)
        evidence_start = question_end + len(context_prefix)
        evidence_end = evidence_start + len(context)
        cue_start = evidence_end
        cue_end = cue_start + len(answer_cue)
        if rendered[cue_start:cue_end] != answer_cue:
            raise ValidationError("Secondary chat prompt Answer cue span is inconsistent")
        spans = {
            "instruction": (instruction_start, instruction_start + len(INSTRUCTION)),
            "question": (question_start, question_end),
            "evidence": (evidence_start, evidence_end),
            "answer_cue": (cue_start, cue_end),
        }
        return RenderedPrompt(
            text=rendered,
            spans=spans,
            evidence_span=spans["evidence"],
            answer_cue=answer_cue,
        )

    def encode_prompt(
        self,
        rendered: RenderedPrompt,
    ) -> tuple[list[int], list[tuple[int, int]], dict[str, int], int]:
        add_special_tokens = self.reader_role == "primary"
        encoded = self.tokenizer(
            rendered.text,
            add_special_tokens=add_special_tokens,
            truncation=False,
            return_offsets_mapping=True,
        )
        token_ids = [int(value) for value in encoded["input_ids"]]
        offsets = [tuple(map(int, pair)) for pair in encoded["offset_mapping"]]
        if len(token_ids) != len(offsets):
            raise ValidationError("Tokenizer returned inconsistent prompt offsets")
        counts, crossings = attribute_prompt_tokens(offsets, rendered.spans)
        return token_ids, offsets, counts, crossings

    def encode_evidence(self, text: str) -> EvidenceEncoding:
        digest = sha256_text(text)
        cached = self.evidence_cache.get(digest)
        if cached is not None:
            if cached.text != text:
                raise ValidationError("SHA-256 collision in evidence cache")
            return cached
        encoded = self.tokenizer(
            text,
            add_special_tokens=False,
            truncation=False,
            return_offsets_mapping=True,
        )
        token_ids = [int(value) for value in encoded["input_ids"]]
        offsets = [tuple(map(int, pair)) for pair in encoded["offset_mapping"]]
        if len(token_ids) != len(offsets):
            raise ValidationError("Tokenizer returned inconsistent evidence offsets")
        ends = sorted({end for start, end in offsets if end > start})
        if token_ids and not ends:
            raise ValidationError("Nonempty evidence tokenization has no usable offsets")
        result = EvidenceEncoding(
            text=text,
            token_ids=token_ids,
            offsets=offsets,
            prefix_ends=ends,
            sha256=digest,
        )
        self.evidence_cache[digest] = result
        return result

    def fixed_prompt_tokens(self, question: str) -> int:
        cached = self.fixed_token_cache.get(question)
        if cached is not None:
            return cached
        rendered = self.render(question, "")
        token_ids, _, _, _ = self.encode_prompt(rendered)
        self.fixed_token_cache[question] = len(token_ids)
        return len(token_ids)

    def _decode(self, token_ids: Sequence[int]) -> str:
        kwargs = {
            "skip_special_tokens": False,
            "clean_up_tokenization_spaces": False,
        }
        try:
            return str(self.tokenizer.decode(token_ids, **kwargs))
        except TypeError:
            kwargs.pop("clean_up_tokenization_spaces", None)
            return str(self.tokenizer.decode(token_ids, **kwargs))

    def fit(
        self,
        question: str,
        candidate_text: str,
        visible_budget: int | None,
        selection_algorithm: str,
        selection_digest: str = "",
        unit_ends: Sequence[int] | None = None,
        require_exact_visible_budget: bool = False,
    ) -> PromptMaterial:
        candidate_text = str(candidate_text)
        if not candidate_text.strip():
            raise ValidationError(
                f"{selection_algorithm} supplied empty evidence for {self.reader_role}"
            )
        evidence = self.encode_evidence(candidate_text)
        if not evidence.token_ids:
            raise ValidationError(
                f"{selection_algorithm} tokenized to empty evidence for {self.reader_role}"
            )
        fixed_tokens = self.fixed_prompt_tokens(question)
        if fixed_tokens > self.effective_cap:
            raise ValidationError(
                f"Fixed fields use {fixed_tokens} tokens but effective cap is "
                f"{self.effective_cap} for {self.reader_role}"
            )
        if visible_budget is not None and visible_budget <= 0:
            raise ValidationError(f"Visible evidence budget must be positive: {visible_budget}")
        prefix_ends = evidence.prefix_ends
        evaluation_cache: dict[
            int,
            tuple[
                str,
                RenderedPrompt,
                list[int],
                list[tuple[int, int]],
                dict[str, int],
                int,
            ],
        ] = {}

        def evaluate(index: int):
            index = max(0, min(index, len(prefix_ends)))
            cached = evaluation_cache.get(index)
            if cached is not None:
                return cached
            if index == 0:
                context = ""
            elif index == len(prefix_ends):
                context = candidate_text.rstrip()
            else:
                context = candidate_text[: prefix_ends[index - 1]].rstrip()
            rendered = self.render(question, context)
            token_ids, offsets, counts, crossings = self.encode_prompt(rendered)
            value = (context, rendered, token_ids, offsets, counts, crossings)
            evaluation_cache[index] = value
            return value

        def is_allowed(value: Any) -> bool:
            _, _, token_ids, _, counts, _ = value
            if len(token_ids) > self.effective_cap:
                return False
            if visible_budget is not None and counts["evidence"] > visible_budget:
                return False
            return True

        approximate_capacity = max(0, self.effective_cap - fixed_tokens + 4)
        if visible_budget is None:
            index = min(len(prefix_ends), approximate_capacity)
        else:
            index = min(len(prefix_ends), max(1, visible_budget + 4))
        best_index: int | None = None
        best_value: Any = None
        visited: set[int] = set()
        for _ in range(16):
            if index in visited:
                break
            visited.add(index)
            value = evaluate(index)
            prompt_tokens = len(value[2])
            visible = int(value[4]["evidence"])
            if is_allowed(value):
                if (
                    best_value is None
                    or visible > int(best_value[4]["evidence"])
                    or (
                        visible == int(best_value[4]["evidence"])
                        and index > int(best_index or 0)
                    )
                ):
                    best_index, best_value = index, value
                if visible_budget is not None and visible == visible_budget:
                    break
                prompt_slack = self.effective_cap - prompt_tokens
                visible_slack = (
                    prompt_slack
                    if visible_budget is None
                    else visible_budget - visible
                )
                step = max(1, min(max(prompt_slack, 1), max(visible_slack, 1)))
                next_index = min(len(prefix_ends), index + step)
                if next_index == index:
                    break
                index = next_index
            else:
                prompt_excess = max(0, prompt_tokens - self.effective_cap)
                visible_excess = (
                    max(0, visible - visible_budget)
                    if visible_budget is not None
                    else 0
                )
                step = max(1, prompt_excess, visible_excess)
                next_index = max(0, index - step)
                if next_index == index:
                    break
                index = next_index
        center = best_index if best_index is not None else index
        search_indices = set(range(max(0, center - 16), min(len(prefix_ends), center + 32) + 1))
        search_indices.update(visited)
        for candidate_index in sorted(search_indices):
            value = evaluate(candidate_index)
            if not is_allowed(value):
                continue
            visible = int(value[4]["evidence"])
            if (
                best_value is None
                or visible > int(best_value[4]["evidence"])
                or (
                    visible == int(best_value[4]["evidence"])
                    and candidate_index > int(best_index or 0)
                )
            ):
                best_index, best_value = candidate_index, value
        if best_value is None or best_index is None:
            raise ValidationError(
                f"No evidence token can fit the {self.reader_role} prompt"
            )
        if (
            require_exact_visible_budget
            and int(best_value[4]["evidence"]) != int(visible_budget or -1)
        ):
            low = 0
            high = min(len(prefix_ends), max(center + 128, int(visible_budget or 0) + 128))
            while low <= high:
                middle = (low + high) // 2
                value = evaluate(middle)
                visible = int(value[4]["evidence"])
                if is_allowed(value):
                    if visible == visible_budget:
                        best_index, best_value = middle, value
                        break
                    low = middle + 1
                else:
                    high = middle - 1
            if int(best_value[4]["evidence"]) != int(visible_budget or -1):
                for candidate_index in range(max(0, high - 48), min(len(prefix_ends), low + 48) + 1):
                    value = evaluate(candidate_index)
                    if is_allowed(value) and int(value[4]["evidence"]) == visible_budget:
                        best_index, best_value = candidate_index, value
                        break
        context, rendered, input_ids, offsets, counts, crossings = best_value
        final_visible = int(counts["evidence"])
        if require_exact_visible_budget and final_visible != visible_budget:
            raise ValidationError(
                f"Could not realize exact visible budget {visible_budget} for "
                f"{selection_algorithm}; realized {final_visible}"
            )
        if not context.strip() or final_visible <= 0:
            raise ValidationError(f"{selection_algorithm} produced empty visible evidence")
        selected_pre_tokens = len(
            self.tokenizer(
                context,
                add_special_tokens=False,
                truncation=False,
            )["input_ids"]
        )
        decoded = self._decode(input_ids)
        decoded_normalized = normalized_presence_text(decoded)
        instruction_offset = span_is_offset_covered(
            rendered.spans["instruction"], rendered.text, offsets
        )
        question_offset = span_is_offset_covered(
            rendered.spans["question"], rendered.text, offsets
        )
        cue_offset = span_is_offset_covered(
            rendered.spans["answer_cue"], rendered.text, offsets
        )
        instruction_decoded = normalized_presence_text(INSTRUCTION) in decoded_normalized
        question_decoded = normalized_presence_text(question) in decoded_normalized
        cue_decoded = normalized_presence_text(rendered.answer_cue) in decoded_normalized
        cue_is_suffix = (
            rendered.spans["answer_cue"][0] >= rendered.evidence_span[1]
            and cue_offset
        )
        audit = {
            "automatic_tokenizer_truncation": False,
            "input_within_effective_cap": len(input_ids) <= self.effective_cap,
            "input_plus_generation_within_cap": (
                len(input_ids) + self.generation_reserve <= self.cap
            ),
            "instruction_present": rendered.text[
                rendered.spans["instruction"][0] : rendered.spans["instruction"][1]
            ]
            == INSTRUCTION,
            "question_present": rendered.text[
                rendered.spans["question"][0] : rendered.spans["question"][1]
            ]
            == question,
            "answer_cue_present": rendered.text[
                rendered.spans["answer_cue"][0] : rendered.spans["answer_cue"][1]
            ]
            == rendered.answer_cue,
            "instruction_offset_covered": instruction_offset,
            "question_offset_covered": question_offset,
            "answer_cue_offset_covered": cue_offset,
            "instruction_decoded_complete": instruction_decoded,
            "question_decoded_complete": question_decoded,
            "answer_cue_decoded_complete": cue_decoded,
            "decoded_or_offset_mapped_suffix_contains_complete_answer_cue": (
                cue_decoded or cue_is_suffix
            ),
            "instruction_survives_complete": instruction_decoded or instruction_offset,
            "question_survives_complete": question_decoded or question_offset,
            "answer_cue_survives_complete": cue_decoded or cue_offset,
        }
        audit["all_fixed_fields_survive"] = all(
            bool(audit[key])
            for key in (
                "instruction_survives_complete",
                "question_survives_complete",
                "answer_cue_survives_complete",
                "input_within_effective_cap",
                "input_plus_generation_within_cap",
                "decoded_or_offset_mapped_suffix_contains_complete_answer_cue",
            )
        )
        if not audit["all_fixed_fields_survive"]:
            raise ValidationError(
                f"Required prompt fields did not survive for {self.reader_role}: {audit}"
            )
        selected_chars = len(context)
        full_units = sum(int(end <= selected_chars) for end in (unit_ends or []))
        partial_unit = bool(
            unit_ends
            and full_units < len(unit_ends)
            and selected_chars > (unit_ends[full_units - 1] if full_units else 0)
        )
        return PromptMaterial(
            prompt_text=rendered.text,
            context_text=context,
            input_ids=input_ids,
            prompt_sha256=sha256_text(rendered.text),
            input_ids_sha256=sha256_text(canonical_json(input_ids)),
            stored_candidate_tokens=len(evidence.token_ids),
            selected_pre_template_tokens=int(selected_pre_tokens),
            final_visible_tokens=final_visible,
            total_prompt_tokens=len(input_ids),
            fixed_prompt_tokens=fixed_tokens,
            special_tokens=int(counts["special"]),
            instruction_tokens=int(counts["instruction"]),
            question_tokens=int(counts["question"]),
            answer_cue_tokens=int(counts["answer_cue"]),
            wrapper_tokens=int(counts["wrapper"]),
            boundary_crossing_tokens=int(crossings),
            unit_count=full_units + int(partial_unit),
            partial_unit=partial_unit,
            selection_algorithm=selection_algorithm,
            selection_digest=selection_digest,
            audit=audit,
        )


@dataclass
class PredictionResult:
    prediction: str
    latency_seconds: float
    input_tokens: int
    generated_tokens: int
    inference_key: str


class InferenceCheckpoint:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.connection = sqlite3.connect(path, timeout=60.0)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS predictions (
                inference_key TEXT PRIMARY KEY,
                reader_role TEXT NOT NULL,
                prompt_sha256 TEXT NOT NULL,
                prediction TEXT NOT NULL,
                latency_seconds REAL NOT NULL,
                input_tokens INTEGER NOT NULL,
                generated_tokens INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS source_counts (
                reader_role TEXT NOT NULL,
                canonical_key TEXT NOT NULL,
                token_count INTEGER NOT NULL,
                source_sha256 TEXT NOT NULL,
                PRIMARY KEY (reader_role, canonical_key)
            )
            """
        )
        self.connection.commit()
        self.predictions: dict[str, PredictionResult] = {}
        for row in self.connection.execute(
            "SELECT inference_key, prediction, latency_seconds, input_tokens, "
            "generated_tokens FROM predictions"
        ):
            self.predictions[str(row[0])] = PredictionResult(
                prediction=str(row[1]),
                latency_seconds=float(row[2]),
                input_tokens=int(row[3]),
                generated_tokens=int(row[4]),
                inference_key=str(row[0]),
            )
        self.initial_prediction_keys = set(self.predictions)

    def get(self, key: str) -> PredictionResult | None:
        return self.predictions.get(key)

    def put(
        self,
        key: str,
        reader_role: str,
        prompt_sha256: str,
        result: PredictionResult,
    ) -> None:
        self.connection.execute(
            "INSERT OR REPLACE INTO predictions "
            "(inference_key, reader_role, prompt_sha256, prediction, "
            "latency_seconds, input_tokens, generated_tokens, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                key,
                reader_role,
                prompt_sha256,
                result.prediction,
                result.latency_seconds,
                result.input_tokens,
                result.generated_tokens,
                utc_now(),
            ),
        )
        self.predictions[key] = result

    def commit(self) -> None:
        self.connection.commit()

    def set_source_count(
        self,
        reader_role: str,
        canonical_key: str,
        token_count: int,
        source_sha256: str,
    ) -> None:
        existing = self.connection.execute(
            "SELECT token_count, source_sha256 FROM source_counts "
            "WHERE reader_role=? AND canonical_key=?",
            (reader_role, canonical_key),
        ).fetchone()
        if existing is not None:
            if int(existing[0]) != int(token_count) or str(existing[1]) != source_sha256:
                raise ValidationError(
                    f"Checkpoint source count conflicts for {reader_role}/{canonical_key}"
                )
            return
        self.connection.execute(
            "INSERT INTO source_counts "
            "(reader_role, canonical_key, token_count, source_sha256) "
            "VALUES (?, ?, ?, ?)",
            (reader_role, canonical_key, int(token_count), source_sha256),
        )

    def get_source_count(self, reader_role: str, canonical_key: str) -> int | None:
        row = self.connection.execute(
            "SELECT token_count FROM source_counts "
            "WHERE reader_role=? AND canonical_key=?",
            (reader_role, canonical_key),
        ).fetchone()
        return None if row is None else int(row[0])

    def close(self) -> None:
        self.connection.commit()
        self.connection.close()


def inference_key(
    reader_spec: Mapping[str, Any],
    material: PromptMaterial,
    precision: str,
    package_versions: Mapping[str, str],
) -> str:
    weight_hashes = [
        str(item.get("sha256"))
        for item in reader_spec.get("weight_files", [])
        if isinstance(item, dict)
    ]
    payload = {
        "semantics": INFERENCE_SEMANTICS,
        "reader_name": reader_spec["model_name"],
        "reader_revision": reader_spec["model_revision"],
        "tokenizer_revision": reader_spec["tokenizer_revision"],
        "weight_sha256": weight_hashes,
        "prompt_sha256": material.prompt_sha256,
        "input_ids_sha256": material.input_ids_sha256,
        "precision": precision,
        "torch": package_versions.get("torch"),
        "transformers": package_versions.get("transformers"),
    }
    return sha256_text(canonical_json(payload))


class ReaderRunner:
    def __init__(
        self,
        reader_role: str,
        reader_spec: Mapping[str, Any],
        snapshot: Path,
        checkpoint: InferenceCheckpoint,
        torch_module: Any,
        transformers_module: Any,
        device: str,
        initial_batch_size: int,
        package_versions: Mapping[str, str],
    ) -> None:
        self.reader_role = reader_role
        self.spec = dict(reader_spec)
        self.snapshot = snapshot
        self.checkpoint = checkpoint
        self.torch = torch_module
        self.transformers = transformers_module
        self.device = device
        self.initial_batch_size = max(1, int(initial_batch_size))
        self.current_batch_size = self.initial_batch_size
        self.minimum_batch_size = self.initial_batch_size
        self.package_versions = dict(package_versions)
        self.tokenizer: Any = None
        self.model: Any = None
        self.model_family = "seq2seq" if reader_role == "primary" else "causal"
        self.model_loaded = False
        self.model_load_seconds = 0.0
        self.generated_unique_prompts = 0
        self.checkpoint_unique_hits = 0
        self.within_run_deduplications = 0
        self.prompt_members_requested = 0
        self.generation_seconds = 0.0
        self.peak_gpu_bytes = 0
        self.precision = "float32"
        self.api_signatures: dict[str, str] = {}
        self.seen_inference_keys: set[str] = set()
        self._load_tokenizer()
        self._choose_precision()

    def _load_tokenizer(self) -> None:
        auto_tokenizer = self.transformers.AutoTokenizer
        self.api_signatures["AutoTokenizer.from_pretrained"] = signature_string(
            auto_tokenizer.from_pretrained
        )
        kwargs: dict[str, Any] = {
            "use_fast": True,
            "local_files_only": True,
        }
        self.tokenizer = auto_tokenizer.from_pretrained(str(self.snapshot), **kwargs)
        if not getattr(self.tokenizer, "is_fast", False):
            raise AssetError(
                f"{self.reader_role} tokenizer must support offset mapping"
            )
        if self.tokenizer.pad_token_id is None:
            replacement = self.tokenizer.eos_token or self.tokenizer.unk_token
            if replacement is None:
                raise AssetError(f"{self.reader_role} tokenizer has no usable pad token")
            self.tokenizer.pad_token = replacement
        self.tokenizer.padding_side = "right" if self.model_family == "seq2seq" else "left"
        self.tokenizer.model_max_length = 10**9
        self.api_signatures["tokenizer.__call__"] = signature_string(
            self.tokenizer.__call__
        )
        if self.reader_role == "secondary":
            self.api_signatures["tokenizer.apply_chat_template"] = signature_string(
                self.tokenizer.apply_chat_template
            )

    def _choose_precision(self) -> None:
        if self.device != "cuda":
            self.precision = "float32"
            return
        if hasattr(self.torch.cuda, "is_bf16_supported") and self.torch.cuda.is_bf16_supported():
            self.precision = "bfloat16"
        else:
            self.precision = "float16"

    def _model_dtype(self) -> Any:
        if self.precision == "bfloat16":
            return self.torch.bfloat16
        if self.precision == "float16":
            return self.torch.float16
        return self.torch.float32

    def ensure_model(self) -> None:
        if self.model_loaded:
            return
        if self.model_family == "seq2seq":
            model_class = self.transformers.AutoModelForSeq2SeqLM
        else:
            model_class = self.transformers.AutoModelForCausalLM
        signature = inspect.signature(model_class.from_pretrained)
        self.api_signatures[f"{model_class.__name__}.from_pretrained"] = str(signature)
        kwargs: dict[str, Any] = {"local_files_only": True}
        if self.device == "cuda":
            if "dtype" in signature.parameters:
                kwargs["dtype"] = self._model_dtype()
            elif "torch_dtype" in signature.parameters:
                kwargs["torch_dtype"] = self._model_dtype()
            elif any(
                parameter.kind == inspect.Parameter.VAR_KEYWORD
                for parameter in signature.parameters.values()
            ):
                major = int(str(self.package_versions["transformers"]).split(".", 1)[0])
                kwargs["dtype" if major >= 5 else "torch_dtype"] = self._model_dtype()
        safe_print(
            f"[model] loading {self.reader_role} reader "
            f"{self.spec['model_name']}@{self.spec['model_revision']} "
            f"on {self.device} ({self.precision})"
        )
        start = time.perf_counter()
        self.model = model_class.from_pretrained(str(self.snapshot), **kwargs)
        self.model.eval()
        self.model.to(self.device)
        self.model_loaded = True
        self.model_load_seconds += time.perf_counter() - start
        self.api_signatures["model.generate"] = signature_string(self.model.generate)
        if self.device == "cuda":
            self.torch.cuda.synchronize()
            self.torch.cuda.reset_peak_memory_stats()
            self._update_peak_gpu()

    def _update_peak_gpu(self) -> None:
        if self.device != "cuda":
            return
        self.peak_gpu_bytes = max(
            self.peak_gpu_bytes,
            int(self.torch.cuda.max_memory_allocated()),
        )
        if self.peak_gpu_bytes >= GPU_BUDGET_BYTES:
            raise RuntimeError(
                f"{self.reader_role} reader reached {self.peak_gpu_bytes / 1024**3:.3f} "
                "GiB, violating the strict <9.6 GiB allocation budget"
            )

    def _pad_batch(
        self,
        materials: Sequence[PromptMaterial],
    ) -> tuple[Any, Any]:
        maximum = max(len(material.input_ids) for material in materials)
        pad_id = int(self.tokenizer.pad_token_id)
        input_ids = self.torch.full(
            (len(materials), maximum),
            pad_id,
            dtype=self.torch.long,
            device=self.device,
        )
        attention_mask = self.torch.zeros(
            (len(materials), maximum),
            dtype=self.torch.long,
            device=self.device,
        )
        for row_index, material in enumerate(materials):
            values = self.torch.tensor(
                material.input_ids,
                dtype=self.torch.long,
                device=self.device,
            )
            length = len(material.input_ids)
            if self.tokenizer.padding_side == "left":
                input_ids[row_index, maximum - length :] = values
                attention_mask[row_index, maximum - length :] = 1
            else:
                input_ids[row_index, :length] = values
                attention_mask[row_index, :length] = 1
        return input_ids, attention_mask

    def _generate_batch(
        self,
        materials: Sequence[PromptMaterial],
    ) -> list[PredictionResult]:
        self.ensure_model()
        input_ids, attention_mask = self._pad_batch(materials)
        if input_ids.shape[1] > int(self.spec["analysis_input_cap"]) - int(
            self.spec["generation_reserve_tokens"]
        ):
            raise ValidationError("Generation batch contains an over-cap prompt")
        generation_kwargs: dict[str, Any] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "do_sample": False,
            "num_beams": 1,
            "max_new_tokens": int(self.spec["generation_reserve_tokens"]),
            "use_cache": True,
            "pad_token_id": int(self.tokenizer.pad_token_id),
        }
        if self.tokenizer.eos_token_id is not None:
            generation_kwargs["eos_token_id"] = self.tokenizer.eos_token_id
        if self.device == "cuda":
            self.torch.cuda.synchronize()
        start = time.perf_counter()
        with self.torch.inference_mode():
            generated = self.model.generate(**generation_kwargs)
        if self.device == "cuda":
            self.torch.cuda.synchronize()
        elapsed = time.perf_counter() - start
        self.generation_seconds += elapsed
        self._update_peak_gpu()
        input_width = int(input_ids.shape[1])
        per_item_latency = elapsed / max(1, len(materials))
        results: list[PredictionResult] = []
        for index, material in enumerate(materials):
            output_ids = generated[index]
            if self.model_family == "causal":
                output_ids = output_ids[input_width:]
            decoded = self.tokenizer.decode(
                output_ids,
                skip_special_tokens=True,
            ).strip()
            prediction = decoded.splitlines()[0].strip() if decoded else ""
            generated_tokens = int(output_ids.shape[0])
            key = inference_key(
                self.spec,
                material,
                self.precision,
                self.package_versions,
            )
            results.append(
                PredictionResult(
                    prediction=prediction,
                    latency_seconds=per_item_latency,
                    input_tokens=len(material.input_ids),
                    generated_tokens=generated_tokens,
                    inference_key=key,
                )
            )
        del input_ids, attention_mask, generated
        return results

    def predict(self, materials: Sequence[PromptMaterial]) -> None:
        self.prompt_members_requested += len(materials)
        groups: dict[str, list[PromptMaterial]] = defaultdict(list)
        for material in materials:
            key = inference_key(
                self.spec,
                material,
                self.precision,
                self.package_versions,
            )
            groups[key].append(material)
        representatives: list[PromptMaterial] = []
        for key, members in groups.items():
            if len(members) > 1:
                self.within_run_deduplications += len(members) - 1
            cached = self.checkpoint.get(key)
            if cached is not None:
                if cached.input_tokens != len(members[0].input_ids):
                    raise ValidationError(f"Checkpoint token count mismatch for {key}")
                for material in members:
                    material.result = cached
                    material.cache_hit = key in self.checkpoint.initial_prediction_keys
                if key not in self.seen_inference_keys:
                    self.checkpoint_unique_hits += int(
                        key in self.checkpoint.initial_prediction_keys
                    )
                self.seen_inference_keys.add(key)
            else:
                representatives.append(members[0])
        position = 0
        while position < len(representatives):
            size = min(self.current_batch_size, len(representatives) - position)
            batch = representatives[position : position + size]
            try:
                results = self._generate_batch(batch)
            except self.torch.cuda.OutOfMemoryError:
                if self.device != "cuda" or size <= 1:
                    raise
                self.current_batch_size = max(1, size // 2)
                self.minimum_batch_size = min(
                    self.minimum_batch_size,
                    self.current_batch_size,
                )
                safe_print(
                    f"[memory] reducing {self.reader_role} batch size to "
                    f"{self.current_batch_size}"
                )
                self.torch.cuda.empty_cache()
                continue
            if len(results) != len(batch):
                raise RuntimeError("Reader generation silently changed the batch row count")
            for material, result in zip(batch, results):
                key = result.inference_key
                self.checkpoint.put(
                    key,
                    self.reader_role,
                    material.prompt_sha256,
                    result,
                )
                for grouped in groups[key]:
                    grouped.result = result
                    grouped.cache_hit = False
                self.seen_inference_keys.add(key)
                self.generated_unique_prompts += 1
            self.checkpoint.commit()
            position += len(batch)
        if any(material.result is None for material in materials):
            raise RuntimeError("Reader inference left an unscored prompt")

    def release(self) -> None:
        self.model = None
        self.tokenizer = None
        gc.collect()
        if self.device == "cuda":
            self.torch.cuda.empty_cache()
            self.torch.cuda.synchronize()

    def manifest(self) -> dict[str, Any]:
        return {
            "reader_role": self.reader_role,
            "model_name": self.spec["model_name"],
            "model_revision": self.spec["model_revision"],
            "tokenizer_name": self.spec["tokenizer_name"],
            "tokenizer_revision": self.spec["tokenizer_revision"],
            "device": self.device,
            "precision": self.precision,
            "model_loaded": self.model_loaded,
            "model_load_seconds": self.model_load_seconds,
            "generation_seconds": self.generation_seconds,
            "initial_batch_size": self.initial_batch_size,
            "final_batch_size": self.current_batch_size,
            "minimum_batch_size": self.minimum_batch_size,
            "prompt_members_requested": self.prompt_members_requested,
            "generated_unique_prompts": self.generated_unique_prompts,
            "checkpoint_unique_hits": self.checkpoint_unique_hits,
            "within_run_deduplications": self.within_run_deduplications,
            "peak_gpu_bytes": self.peak_gpu_bytes,
            "peak_gpu_gib": self.peak_gpu_bytes / 1024**3,
            "api_signatures": self.api_signatures,
        }


CORRECTED_COLUMNS = [
    "canonical_key",
    "cluster_id",
    "dataset",
    "benchmark_id",
    "hop_stratum",
    "analysis_fold",
    "secondary_reader_included",
    "pair_id",
    "reference_condition_id",
    "condition_id",
    "condition_role",
    "condition",
    "compressor_method",
    "compression_modality",
    "pooling_group",
    "nominal_retention",
    "matched_final_visible_budget_tokens",
    "random_seed_count",
    "random_seed_aggregation",
    "reader_role",
    "reader_name",
    "reader_revision",
    "tokenizer_name",
    "tokenizer_revision",
    "tokenizer_fingerprint_sha256",
    "reader_input_cap",
    "generation_reserve_tokens",
    "question",
    "gold_answers_json",
    "prediction",
    "prediction_members_json",
    "prediction_aggregation",
    "prediction_empty",
    "em",
    "f1",
    "reference_em",
    "reference_f1",
    "delta_em",
    "delta_f1",
    "valid_output",
    "analysis_weight",
    "native_saliency_retention",
    "native_saliency_status",
    "legacy_same_condition_prediction",
    "legacy_same_condition_em",
    "legacy_same_condition_f1",
    "cache_hit_fraction",
    "latency_seconds",
    "prompt_sha256",
    "prompt_member_sha256_json",
    "input_ids_sha256",
    "source_context_sha256",
    "compressed_text_sha256",
    "benchmark_row_sha256",
    "cohort_row_sha256",
    "benchmark_artifact_sha256",
    "compressor_artifact_sha256",
    "condition_artifact_sha256",
    "authoritative_lineage_id",
    "scoring_normalization",
    "inference_protocol_version",
]


TOKEN_COLUMNS = [
    "canonical_key",
    "dataset",
    "benchmark_id",
    "pair_id",
    "condition_id",
    "condition",
    "condition_role",
    "compressor_method",
    "compression_modality",
    "reader_role",
    "reader_name",
    "reader_revision",
    "reader_source_evidence_tokens",
    "primary_source_evidence_tokens",
    "source_evidence_characters",
    "stored_candidate_evidence_tokens",
    "pre_template_evidence_tokens",
    "pre_template_evidence_tokens_min",
    "pre_template_evidence_tokens_max",
    "pre_template_member_tokens_json",
    "final_visible_evidence_tokens",
    "final_visible_retention",
    "final_visible_retention_denominator",
    "nominal_retention",
    "nominal_evidence_tokens",
    "matched_final_visible_budget_tokens",
    "evidence_capacity_tokens",
    "total_prompt_tokens",
    "total_prompt_tokens_min",
    "total_prompt_tokens_max",
    "total_prompt_member_tokens_json",
    "reader_input_cap",
    "effective_input_cap",
    "generation_reserve_tokens",
    "fixed_prompt_tokens",
    "special_tokens",
    "instruction_tokens",
    "question_tokens",
    "answer_cue_tokens",
    "template_wrapper_tokens",
    "boundary_crossing_tokens",
    "selected_unit_count",
    "partial_unit_present",
    "selection_algorithm",
    "selection_digest_json",
    "cap_saturated",
    "automatic_tokenizer_truncation",
    "budget_match_exact",
    "prompt_sha256",
    "prompt_member_sha256_json",
    "source_context_sha256",
    "compressed_text_sha256",
]


AUDIT_COLUMNS = [
    "canonical_key",
    "dataset",
    "benchmark_id",
    "pair_id",
    "condition_id",
    "condition",
    "reader_role",
    "reader_name",
    "reader_revision",
    "prompt_sha256",
    "prompt_member_sha256_json",
    "input_ids_sha256",
    "input_token_count",
    "effective_input_cap",
    "generation_reserve_tokens",
    "automatic_tokenizer_truncation",
    "input_within_effective_cap",
    "input_plus_generation_within_cap",
    "instruction_present",
    "question_present",
    "answer_cue_present",
    "instruction_offset_covered",
    "question_offset_covered",
    "answer_cue_offset_covered",
    "instruction_decoded_complete",
    "question_decoded_complete",
    "answer_cue_decoded_complete",
    "decoded_or_offset_mapped_suffix_contains_complete_answer_cue",
    "instruction_survives_complete",
    "question_survives_complete",
    "answer_cue_survives_complete",
    "all_fixed_fields_survive",
    "boundary_crossing_tokens",
    "assertion_member_count",
    "validation_errors",
]


PAIRING_COLUMNS = [
    "pair_id",
    "canonical_key",
    "cluster_id",
    "dataset",
    "benchmark_id",
    "hop_stratum",
    "analysis_fold",
    "reader_role",
    "reader_name",
    "reader_revision",
    "tokenizer_revision",
    "compressor_method",
    "compression_modality",
    "nominal_retention",
    "compressor_condition_id",
    "compressor_final_visible_tokens",
    "no_compression_condition_id",
    "no_compression_nonempty",
    "head_control_condition_id",
    "head_final_visible_tokens",
    "head_nonempty",
    "random_control_condition_id",
    "random_member_condition_ids_json",
    "random_salts_json",
    "random_final_visible_tokens",
    "random_nonempty",
    "random_aggregated_within_identifier",
    "bm25_control_condition_id",
    "bm25_final_visible_tokens",
    "bm25_nonempty",
    "same_benchmark_identifier",
    "all_budget_matched_controls_exact",
    "all_required_controls_nonempty",
    "source_context_sha256",
    "compressed_text_sha256",
    "compressor_artifact_sha256",
    "authoritative_lineage_id",
]


NATIVE_COLUMNS = [
    "reader_role",
    "reader_name",
    "compression_modality",
    "compressor_method",
    "eligible_compressor_rows",
    "native_score_columns_json",
    "native_saliency_definition",
    "orientation",
    "orientation_source",
    "nonmissing_native_rows",
    "supported_complete_case_rows",
    "missing_rows",
    "coverage_fraction",
    "complete_case_benchmark_clusters",
    "comparison_status",
    "outcome_used_to_infer_orientation",
    "compressor_artifact_sha256",
]


class CsvOutputBundle:
    def __init__(self, output_dir: Path) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        declarations = {
            "corrected_reader_rows.csv": CORRECTED_COLUMNS,
            "token_accounting.csv": TOKEN_COLUMNS,
            "prompt_survival_audit.csv": AUDIT_COLUMNS,
            "control_pairing_manifest.csv": PAIRING_COLUMNS,
        }
        self.final_paths: dict[str, Path] = {}
        self.temporary_paths: dict[str, Path] = {}
        self.handles: dict[str, Any] = {}
        self.writers: dict[str, csv.DictWriter] = {}
        self.row_counts: Counter[str] = Counter()
        for name, columns in declarations.items():
            final_path = output_dir / name
            temporary_path = output_dir / f".{name}.tmp"
            with contextlib.suppress(FileNotFoundError):
                temporary_path.unlink()
            handle = temporary_path.open("w", encoding="utf-8", newline="")
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="raise")
            writer.writeheader()
            self.final_paths[name] = final_path
            self.temporary_paths[name] = temporary_path
            self.handles[name] = handle
            self.writers[name] = writer

    def write(self, name: str, row: Mapping[str, Any]) -> None:
        self.writers[name].writerow(dict(row))
        self.row_counts[name] += 1

    def flush(self) -> None:
        for handle in self.handles.values():
            handle.flush()

    def finalize(self) -> None:
        for handle in self.handles.values():
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
        for name in self.final_paths:
            os.replace(self.temporary_paths[name], self.final_paths[name])

    def abort(self) -> None:
        for handle in self.handles.values():
            with contextlib.suppress(Exception):
                handle.close()


@dataclass
class MetricAccumulator:
    count: int = 0
    em_sum: float = 0.0
    f1_sum: float = 0.0
    delta_em_sum: float = 0.0
    delta_f1_sum: float = 0.0

    def add(self, em: float, f1: float, delta_em: float, delta_f1: float) -> None:
        self.count += 1
        self.em_sum += float(em)
        self.f1_sum += float(f1)
        self.delta_em_sum += float(delta_em)
        self.delta_f1_sum += float(delta_f1)

    def as_dict(self) -> dict[str, Any]:
        denominator = max(1, self.count)
        return {
            "rows": self.count,
            "mean_em": self.em_sum / denominator,
            "mean_f1": self.f1_sum / denominator,
            "mean_delta_em": self.delta_em_sum / denominator,
            "mean_delta_f1": self.delta_f1_sum / denominator,
        }


@dataclass
class PairEffect:
    count: int = 0
    em_difference_sum: float = 0.0
    f1_difference_sum: float = 0.0

    def add(self, control_em: float, control_f1: float, compressor_em: float, compressor_f1: float) -> None:
        self.count += 1
        self.em_difference_sum += control_em - compressor_em
        self.f1_difference_sum += control_f1 - compressor_f1

    def as_dict(self) -> dict[str, Any]:
        denominator = max(1, self.count)
        return {
            "pairs": self.count,
            "mean_em_difference_control_minus_compressor": self.em_difference_sum
            / denominator,
            "mean_f1_difference_control_minus_compressor": self.f1_difference_sum
            / denominator,
        }


def stable_id(*parts: Any, length: int = 24) -> str:
    material = "\0".join(str(part) for part in parts)
    return sha256_text(material)[:length]


def aggregate_materials(materials: Sequence[PromptMaterial]) -> dict[str, Any]:
    if not materials:
        raise ValidationError("Cannot aggregate an empty prompt-material list")
    if any(material.result is None for material in materials):
        raise ValidationError("Cannot aggregate unscored prompt materials")
    final_visible = {material.final_visible_tokens for material in materials}
    if len(final_visible) != 1:
        raise ValidationError(
            f"Random members are not exactly budget matched: {sorted(final_visible)}"
        )
    predictions = [str(material.result.prediction) for material in materials if material.result]
    pre_tokens = [material.selected_pre_template_tokens for material in materials]
    total_tokens = [material.total_prompt_tokens for material in materials]
    stored_tokens = [material.stored_candidate_tokens for material in materials]
    return {
        "predictions": predictions,
        "prediction": predictions[0] if len(predictions) == 1 else canonical_json(predictions),
        "prediction_members_json": canonical_json(predictions),
        "prediction_aggregation": (
            "none"
            if len(predictions) == 1
            else "mean_metrics_over_three_predeclared_random_seeds"
        ),
        "prediction_empty": all(not prediction for prediction in predictions),
        "latency_seconds": sum(
            float(material.result.latency_seconds) for material in materials if material.result
        ),
        "cache_hit_fraction": statistics.fmean(
            float(material.cache_hit) for material in materials
        ),
        "prompt_sha256": (
            materials[0].prompt_sha256
            if len(materials) == 1
            else sha256_text(canonical_json([material.prompt_sha256 for material in materials]))
        ),
        "prompt_member_sha256_json": canonical_json(
            [material.prompt_sha256 for material in materials]
        ),
        "input_ids_sha256": (
            materials[0].input_ids_sha256
            if len(materials) == 1
            else sha256_text(
                canonical_json([material.input_ids_sha256 for material in materials])
            )
        ),
        "stored_candidate_tokens": max(stored_tokens),
        "pre_template_tokens_mean": statistics.fmean(pre_tokens),
        "pre_template_tokens_min": min(pre_tokens),
        "pre_template_tokens_max": max(pre_tokens),
        "pre_template_tokens_json": canonical_json(pre_tokens),
        "final_visible_tokens": next(iter(final_visible)),
        "total_prompt_tokens": max(total_tokens),
        "total_prompt_tokens_min": min(total_tokens),
        "total_prompt_tokens_max": max(total_tokens),
        "total_prompt_tokens_mean": statistics.fmean(total_tokens),
        "total_prompt_tokens_json": canonical_json(total_tokens),
        "fixed_prompt_tokens": max(material.fixed_prompt_tokens for material in materials),
        "special_tokens": max(material.special_tokens for material in materials),
        "instruction_tokens": min(material.instruction_tokens for material in materials),
        "question_tokens": min(material.question_tokens for material in materials),
        "answer_cue_tokens": min(material.answer_cue_tokens for material in materials),
        "wrapper_tokens": max(material.wrapper_tokens for material in materials),
        "boundary_crossing_tokens": max(
            material.boundary_crossing_tokens for material in materials
        ),
        "unit_count": sum(material.unit_count for material in materials),
        "partial_unit": any(material.partial_unit for material in materials),
        "selection_algorithm": (
            materials[0].selection_algorithm
            if len({material.selection_algorithm for material in materials}) == 1
            else "aggregate"
        ),
        "selection_digest_json": canonical_json(
            [material.selection_digest for material in materials]
        ),
    }


def aggregate_audit(materials: Sequence[PromptMaterial]) -> dict[str, Any]:
    boolean_fields = (
        "input_within_effective_cap",
        "input_plus_generation_within_cap",
        "instruction_present",
        "question_present",
        "answer_cue_present",
        "instruction_offset_covered",
        "question_offset_covered",
        "answer_cue_offset_covered",
        "instruction_decoded_complete",
        "question_decoded_complete",
        "answer_cue_decoded_complete",
        "decoded_or_offset_mapped_suffix_contains_complete_answer_cue",
        "instruction_survives_complete",
        "question_survives_complete",
        "answer_cue_survives_complete",
        "all_fixed_fields_survive",
    )
    return {
        field_name: all(
            bool(material.audit[field_name]) for material in materials
        )
        for field_name in boolean_fields
    }


def scored_metrics(
    materials: Sequence[PromptMaterial],
    gold_answers: Sequence[str],
) -> tuple[float, float]:
    if not materials:
        raise ValidationError("No prompt materials to score")
    em_values: list[float] = []
    f1_values: list[float] = []
    for material in materials:
        if material.result is None:
            raise ValidationError("Prompt material lacks a prediction")
        em_values.append(exact_match_score(material.result.prediction, gold_answers))
        f1_values.append(token_f1_score(material.result.prediction, gold_answers))
    return statistics.fmean(em_values), statistics.fmean(f1_values)


@dataclass
class AnalysisStats:
    condition_metrics: dict[tuple[str, str, str, str], MetricAccumulator] = field(
        default_factory=lambda: defaultdict(MetricAccumulator)
    )
    pair_effects: dict[tuple[str, str], PairEffect] = field(
        default_factory=lambda: defaultdict(PairEffect)
    )
    compressor_method_metrics: dict[tuple[str, str], MetricAccumulator] = field(
        default_factory=lambda: defaultdict(MetricAccumulator)
    )
    corrected_legacy_reference_differences: dict[str, list[float]] = field(
        default_factory=lambda: defaultdict(list)
    )
    prompt_rows: int = 0
    prompt_survival_passes: int = 0
    exact_budget_rows: int = 0
    exact_budget_passes: int = 0
    empty_predictions: int = 0


def write_condition_outputs(
    outputs: CsvOutputBundle,
    stats: AnalysisStats,
    cohort_row: Mapping[str, str],
    reader_role: str,
    reader_spec: Mapping[str, Any],
    pair_id: str,
    reference_condition_id: str,
    condition_id: str,
    condition_role: str,
    condition: str,
    compressor_method: str,
    compression_modality: str,
    nominal_retention: float,
    matched_budget: int,
    evidence_capacity: int,
    materials: Sequence[PromptMaterial],
    gold_answers: Sequence[str],
    em: float,
    f1: float,
    reference_em: float,
    reference_f1: float,
    reader_source_tokens: int,
    primary_source_tokens: int,
    source_characters: int,
    compressed_text_sha256: str,
    benchmark_sha256: str,
    compressor_sha256: str,
    condition_artifact_sha256: str,
    lineage_id: str,
    native_saliency_retention: float | None = None,
    native_saliency_status: str = "not_applicable",
    legacy_same_condition: Mapping[str, Any] | None = None,
) -> None:
    aggregate = aggregate_materials(materials)
    audit = aggregate_audit(materials)
    delta_em = float(em - reference_em)
    delta_f1 = float(f1 - reference_f1)
    predictions = aggregate["predictions"]
    random_count = len(materials) if condition == "random_sentence_retention" else 0
    random_aggregation = (
        "mean_within_dataset_benchmark_reader_compressor_budget"
        if random_count
        else ""
    )
    legacy = dict(legacy_same_condition or {})
    corrected = {
        "canonical_key": cohort_row["canonical_key"],
        "cluster_id": cohort_row["cluster_id"],
        "dataset": cohort_row["dataset"],
        "benchmark_id": cohort_row["benchmark_id"],
        "hop_stratum": cohort_row["hop_stratum"],
        "analysis_fold": cohort_row["analysis_fold"],
        "secondary_reader_included": cohort_row["secondary_reader_included"],
        "pair_id": pair_id,
        "reference_condition_id": reference_condition_id,
        "condition_id": condition_id,
        "condition_role": condition_role,
        "condition": condition,
        "compressor_method": compressor_method,
        "compression_modality": compression_modality,
        "pooling_group": compression_modality,
        "nominal_retention": nominal_retention,
        "matched_final_visible_budget_tokens": matched_budget,
        "random_seed_count": random_count,
        "random_seed_aggregation": random_aggregation,
        "reader_role": reader_role,
        "reader_name": reader_spec["model_name"],
        "reader_revision": reader_spec["model_revision"],
        "tokenizer_name": reader_spec["tokenizer_name"],
        "tokenizer_revision": reader_spec["tokenizer_revision"],
        "tokenizer_fingerprint_sha256": reader_spec["tokenizer_fingerprint_sha256"],
        "reader_input_cap": reader_spec["analysis_input_cap"],
        "generation_reserve_tokens": reader_spec["generation_reserve_tokens"],
        "question": cohort_row["question"],
        "gold_answers_json": cohort_row["reference_answers_json"],
        "prediction": aggregate["prediction"],
        "prediction_members_json": aggregate["prediction_members_json"],
        "prediction_aggregation": aggregate["prediction_aggregation"],
        "prediction_empty": aggregate["prediction_empty"],
        "em": em,
        "f1": f1,
        "reference_em": reference_em,
        "reference_f1": reference_f1,
        "delta_em": delta_em,
        "delta_f1": delta_f1,
        "valid_output": True,
        "analysis_weight": 1.0,
        "native_saliency_retention": (
            "" if native_saliency_retention is None else native_saliency_retention
        ),
        "native_saliency_status": native_saliency_status,
        "legacy_same_condition_prediction": legacy.get("prediction", ""),
        "legacy_same_condition_em": (
            "" if legacy.get("em") is None else legacy.get("em")
        ),
        "legacy_same_condition_f1": (
            "" if legacy.get("f1") is None else legacy.get("f1")
        ),
        "cache_hit_fraction": aggregate["cache_hit_fraction"],
        "latency_seconds": aggregate["latency_seconds"],
        "prompt_sha256": aggregate["prompt_sha256"],
        "prompt_member_sha256_json": aggregate["prompt_member_sha256_json"],
        "input_ids_sha256": aggregate["input_ids_sha256"],
        "source_context_sha256": cohort_row["source_context_sha256"],
        "compressed_text_sha256": compressed_text_sha256,
        "benchmark_row_sha256": cohort_row["benchmark_row_sha256"],
        "cohort_row_sha256": cohort_row["cohort_row_sha256"],
        "benchmark_artifact_sha256": benchmark_sha256,
        "compressor_artifact_sha256": compressor_sha256,
        "condition_artifact_sha256": condition_artifact_sha256,
        "authoritative_lineage_id": lineage_id,
        "scoring_normalization": "existing_official_lower_punctuation_articles_whitespace_max_over_answers",
        "inference_protocol_version": PIPELINE_VERSION,
    }
    outputs.write("corrected_reader_rows.csv", corrected)
    final_visible = int(aggregate["final_visible_tokens"])
    budget_required = condition_role in {"compressor", "matched_control"}
    budget_exact = (not budget_required) or final_visible == int(matched_budget)
    token_row = {
        "canonical_key": cohort_row["canonical_key"],
        "dataset": cohort_row["dataset"],
        "benchmark_id": cohort_row["benchmark_id"],
        "pair_id": pair_id,
        "condition_id": condition_id,
        "condition": condition,
        "condition_role": condition_role,
        "compressor_method": compressor_method,
        "compression_modality": compression_modality,
        "reader_role": reader_role,
        "reader_name": reader_spec["model_name"],
        "reader_revision": reader_spec["model_revision"],
        "reader_source_evidence_tokens": reader_source_tokens,
        "primary_source_evidence_tokens": primary_source_tokens,
        "source_evidence_characters": source_characters,
        "stored_candidate_evidence_tokens": aggregate["stored_candidate_tokens"],
        "pre_template_evidence_tokens": aggregate["pre_template_tokens_mean"],
        "pre_template_evidence_tokens_min": aggregate["pre_template_tokens_min"],
        "pre_template_evidence_tokens_max": aggregate["pre_template_tokens_max"],
        "pre_template_member_tokens_json": aggregate["pre_template_tokens_json"],
        "final_visible_evidence_tokens": final_visible,
        "final_visible_retention": final_visible / max(1, primary_source_tokens),
        "final_visible_retention_denominator": (
            "primary_reader_tokenized_uncompressed_source"
        ),
        "nominal_retention": nominal_retention,
        "nominal_evidence_tokens": int(
            math.floor(primary_source_tokens * nominal_retention)
        ),
        "matched_final_visible_budget_tokens": matched_budget,
        "evidence_capacity_tokens": evidence_capacity,
        "total_prompt_tokens": aggregate["total_prompt_tokens"],
        "total_prompt_tokens_min": aggregate["total_prompt_tokens_min"],
        "total_prompt_tokens_max": aggregate["total_prompt_tokens_max"],
        "total_prompt_member_tokens_json": aggregate["total_prompt_tokens_json"],
        "reader_input_cap": reader_spec["analysis_input_cap"],
        "effective_input_cap": int(reader_spec["analysis_input_cap"])
        - int(reader_spec["generation_reserve_tokens"]),
        "generation_reserve_tokens": reader_spec["generation_reserve_tokens"],
        "fixed_prompt_tokens": aggregate["fixed_prompt_tokens"],
        "special_tokens": aggregate["special_tokens"],
        "instruction_tokens": aggregate["instruction_tokens"],
        "question_tokens": aggregate["question_tokens"],
        "answer_cue_tokens": aggregate["answer_cue_tokens"],
        "template_wrapper_tokens": aggregate["wrapper_tokens"],
        "boundary_crossing_tokens": aggregate["boundary_crossing_tokens"],
        "selected_unit_count": aggregate["unit_count"],
        "partial_unit_present": aggregate["partial_unit"],
        "selection_algorithm": aggregate["selection_algorithm"],
        "selection_digest_json": aggregate["selection_digest_json"],
        "cap_saturated": aggregate["total_prompt_tokens"]
        == int(reader_spec["analysis_input_cap"])
        - int(reader_spec["generation_reserve_tokens"]),
        "automatic_tokenizer_truncation": False,
        "budget_match_exact": budget_exact,
        "prompt_sha256": aggregate["prompt_sha256"],
        "prompt_member_sha256_json": aggregate["prompt_member_sha256_json"],
        "source_context_sha256": cohort_row["source_context_sha256"],
        "compressed_text_sha256": compressed_text_sha256,
    }
    outputs.write("token_accounting.csv", token_row)
    audit_row = {
        "canonical_key": cohort_row["canonical_key"],
        "dataset": cohort_row["dataset"],
        "benchmark_id": cohort_row["benchmark_id"],
        "pair_id": pair_id,
        "condition_id": condition_id,
        "condition": condition,
        "reader_role": reader_role,
        "reader_name": reader_spec["model_name"],
        "reader_revision": reader_spec["model_revision"],
        "prompt_sha256": aggregate["prompt_sha256"],
        "prompt_member_sha256_json": aggregate["prompt_member_sha256_json"],
        "input_ids_sha256": aggregate["input_ids_sha256"],
        "input_token_count": aggregate["total_prompt_tokens"],
        "effective_input_cap": int(reader_spec["analysis_input_cap"])
        - int(reader_spec["generation_reserve_tokens"]),
        "generation_reserve_tokens": reader_spec["generation_reserve_tokens"],
        "automatic_tokenizer_truncation": False,
        "input_within_effective_cap": audit["input_within_effective_cap"],
        "input_plus_generation_within_cap": audit[
            "input_plus_generation_within_cap"
        ],
        "instruction_present": audit["instruction_present"],
        "question_present": audit["question_present"],
        "answer_cue_present": audit["answer_cue_present"],
        "instruction_offset_covered": audit["instruction_offset_covered"],
        "question_offset_covered": audit["question_offset_covered"],
        "answer_cue_offset_covered": audit["answer_cue_offset_covered"],
        "instruction_decoded_complete": audit["instruction_decoded_complete"],
        "question_decoded_complete": audit["question_decoded_complete"],
        "answer_cue_decoded_complete": audit["answer_cue_decoded_complete"],
        "decoded_or_offset_mapped_suffix_contains_complete_answer_cue": audit[
            "decoded_or_offset_mapped_suffix_contains_complete_answer_cue"
        ],
        "instruction_survives_complete": audit["instruction_survives_complete"],
        "question_survives_complete": audit["question_survives_complete"],
        "answer_cue_survives_complete": audit["answer_cue_survives_complete"],
        "all_fixed_fields_survive": audit["all_fixed_fields_survive"],
        "boundary_crossing_tokens": aggregate["boundary_crossing_tokens"],
        "assertion_member_count": len(materials),
        "validation_errors": "",
    }
    outputs.write("prompt_survival_audit.csv", audit_row)
    metric_key = (
        reader_role,
        condition,
        cohort_row["dataset"],
        compressor_method,
    )
    stats.condition_metrics[metric_key].add(em, f1, delta_em, delta_f1)
    if condition_role == "compressor":
        stats.compressor_method_metrics[(reader_role, compressor_method)].add(
            em,
            f1,
            delta_em,
            delta_f1,
        )
    stats.prompt_rows += 1
    stats.prompt_survival_passes += int(bool(audit["all_fixed_fields_survive"]))
    if budget_required:
        stats.exact_budget_rows += 1
        stats.exact_budget_passes += int(budget_exact)
    stats.empty_predictions += int(all(not prediction for prediction in predictions))


def extract_native_value(
    row: Mapping[str, Any],
    native_columns: Sequence[str],
    orientation_declared: bool,
) -> tuple[float | None, str]:
    if not native_columns:
        return None, "unavailable_no_native_saliency_columns"
    if not orientation_declared:
        return None, "unsupported_orientation_not_predeclared"
    for column in native_columns:
        value = as_float(row.get(column))
        if value is not None:
            return value, f"available:{column}"
    return None, "missing_native_saliency_value"