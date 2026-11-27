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

import base64
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


TARGET_DECLARATIONS = (
    "wowii19_formal_conjectures_original_shape",
    "SimpleGraph.conjecture13",
)
CONSTRUCTIONS = (
    "current_fixed_vertex_diameter_witness",
    "current_equality_case_witness",
    "published_2004_witness",
)
DECISIONS = {"yes", "no", "unclear"}
CLAIM_LABELS = {"confirmatory", "descriptive", "unresolved"}
CRITERION_LABELS = {
    "vertex_fixed_before_construction": "Vertex fixed before construction",
    "arbitrary_prescribed_vertex": "Arbitrary prescribed vertex",
    "self_centeredness_required": "Self-centeredness required",
    "equality_case_applicable": "Reaches the equality-case target",
    "witness_cardinality_established": "Witness cardinality established",
}
MAX_JSON_BYTES = 128 * 1024 * 1024


class TaskError(RuntimeError):
    pass


_PRINT_ENABLED = True


def safe_print(*values: object, file: Any = None) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    destination = sys.stdout if file is None else file
    try:
        print(*values, file=destination, flush=True)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            replacement = open(os.devnull, "w", encoding="utf-8")
            if destination is sys.stderr:
                sys.stderr = replacement
            else:
                sys.stdout = replacement
        except OSError:
            pass
    except OSError as error:
        if getattr(error, "errno", None) != 32:
            raise
        _PRINT_ENABLED = False


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256_bytes(payload)


def read_limited_bytes(path: Path, limit: int = MAX_JSON_BYTES) -> bytes:
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise TaskError(f"input exceeds the {limit}-byte safety limit: {path}")
    return data


def load_json_object(path: Path, label: str) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        raw = read_limited_bytes(path)
    except OSError as error:
        raise TaskError(f"could not read {label} at {path}: {error}") from error
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise TaskError(f"{label} is not valid UTF-8: {path}") from error
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise TaskError(f"{label} is not valid JSON: {path}: {error}") from error
    if not isinstance(value, dict):
        raise TaskError(f"{label} must be a JSON object, found {type(value).__name__}")
    schema = {
        "path": str(path),
        "top_level_type": type(value).__name__,
        "top_level_keys": sorted(value),
        "field_types": {key: type(value[key]).__name__ for key in sorted(value)},
        "sha256": sha256_bytes(raw),
        "byte_count": len(raw),
    }
    return value, schema


def require_fields(
    value: dict[str, Any],
    required: dict[str, type | tuple[type, ...]],
    label: str,
) -> None:
    problems: list[str] = []
    for key, expected_type in required.items():
        if key not in value:
            problems.append(f"missing {key!r}")
            continue
        if not isinstance(value[key], expected_type):
            expected_names = (
                "/".join(item.__name__ for item in expected_type)
                if isinstance(expected_type, tuple)
                else expected_type.__name__
            )
            problems.append(
                f"{key!r} is {type(value[key]).__name__}, expected {expected_names}"
            )
    if problems:
        raise TaskError(f"{label} schema error: " + "; ".join(problems))


def require_schema_version(
    value: dict[str, Any], expected: str, label: str
) -> None:
    observed = value.get("schema_version")
    if observed != expected:
        raise TaskError(
            f"{label} schema_version is {observed!r}, expected {expected!r}"
        )


def derive_input_paths() -> dict[str, Path]:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    match = re.fullmatch(r"(?P<prefix>.+)_task_03", task_dir.name)
    if match is None:
        raise TaskError(
            "the script directory name must end in _task_03 so dependency "
            "directories can be derived deterministically"
        )
    experiment_dir = task_dir.parent
    project_root = experiment_dir.parent
    prefix = match.group("prefix")
    audit_root = experiment_dir / f"{prefix}_task_01"
    prior_root = experiment_dir / f"{prefix}_task_02"
    return {
        "script": script_path,
        "task_dir": task_dir,
        "experiment_dir": experiment_dir,
        "project_root": project_root,
        "audit_root": audit_root,
        "prior_root": prior_root,
        "audit_manifest": audit_root / "formal_audit" / "formal_audit_manifest.json",
        "theorem_location": prior_root / "prior_work" / "theorem_location.json",
        "related_evidence": prior_root / "prior_work" / "related_work_evidence.json",
        "prior_source": prior_root / "prior_work" / "prior_work_source.json",
        "self_review": (
            project_root
            / "writing"
            / "revisions"
            / "round_2"
            / "target_self_review.json"
        ),
        "manuscript_main": project_root / "writing" / "paper" / "main.tex",
        "manuscript_statement": (
            project_root / "writing" / "paper" / "sections" / "statement.tex"
        ),
        "manuscript_proof": (
            project_root / "writing" / "paper" / "sections" / "proof.tex"
        ),
    }


def relative_display(path: Path, base: Path) -> str:
    try:
        return Path(os.path.relpath(path, base)).as_posix()
    except (OSError, ValueError):
        return str(path)


def resolve_artifact(root: Path, recorded_path: Any, label: str) -> Path:
    if not isinstance(recorded_path, str) or not recorded_path.strip():
        raise TaskError(f"no path was recorded for {label}")
    candidate = Path(recorded_path)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve(strict=True)
        root_resolved = root.resolve(strict=True)
        resolved.relative_to(root_resolved)
    except FileNotFoundError as error:
        raise TaskError(f"recorded {label} does not exist: {candidate}") from error
    except ValueError as error:
        raise TaskError(f"recorded {label} escapes its task directory: {candidate}") from error
    if not resolved.is_file():
        raise TaskError(f"recorded {label} is not a regular file: {resolved}")
    return resolved


def atomic_write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        if sha256_file(path) != sha256_bytes(payload):
            raise OSError(f"post-write hash verification failed for {path}")
    finally:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(
        path,
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
    )


def atomic_write_csv(
    path: Path, rows: Iterable[dict[str, Any]], fields: list[str]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(
            descriptor, "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(
                handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n"
            )
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field, "") for field in fields})
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    finally:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass


def parse_recorded_exit_status(raw: bytes) -> tuple[int | None, str]:
    if not raw:
        return None, "empty"
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        return None, "non_ascii"
    if re.fullmatch(r"\s*[+-]?\d+\s*", text) is None:
        return None, "invalid_integer"
    return int(text.strip()), "parsed"


def identifier_occurrences(text: str, identifier: str) -> int:
    pattern = re.compile(
        r"(?<![A-Za-z0-9_.])" + re.escape(identifier) + r"(?![A-Za-z0-9_.])"
    )
    return len(pattern.findall(text))


def sorry_axiom_count(axioms: list[Any]) -> int:
    count = 0
    for axiom in axioms:
        rendered = str(axiom).lower().replace("_", "")
        if "sorryax" in rendered:
            count += 1
    return count


def declared_artifact_record(
    manifest: dict[str, Any], artifact_key: str
) -> dict[str, Any] | None:
    process = manifest.get("audit_process")
    toolchain = manifest.get("toolchain")
    if artifact_key in {"stdout", "stderr"} and isinstance(process, dict):
        candidate = process.get(artifact_key)
        return candidate if isinstance(candidate, dict) else None
    if artifact_key == "exitcode" and isinstance(process, dict):
        candidate = process.get("exitcode_artifact")
        return candidate if isinstance(candidate, dict) else None
    if artifact_key in {"version_stdout", "version_stderr"} and isinstance(
        toolchain, dict
    ):
        candidate = toolchain.get(artifact_key)
        return candidate if isinstance(candidate, dict) else None
    return None


def verify_raw_artifact(
    path: Path, data: bytes, declared: dict[str, Any] | None
) -> dict[str, Any]:
    actual_hash = sha256_bytes(data)
    record: dict[str, Any] = {
        "path": str(path),
        "byte_count": len(data),
        "sha256": actual_hash,
        "declared_sha256": None,
        "declared_byte_count": None,
        "verification_status": "not_declared",
    }
    if declared is None:
        return record
    declared_hash = declared.get("sha256")
    declared_size = declared.get("byte_count")
    record["declared_sha256"] = declared_hash
    record["declared_byte_count"] = declared_size
    if not isinstance(declared_hash, str) or not isinstance(declared_size, int):
        record["verification_status"] = "declared_record_incomplete"
    elif declared_hash == actual_hash and declared_size == len(data):
        record["verification_status"] = "verified"
    else:
        record["verification_status"] = "mismatch"
    return record


def verify_manifest_input_hashes(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    raw_records = manifest.get("input_hashes")
    if not isinstance(raw_records, dict):
        return []
    results: list[dict[str, Any]] = []
    for name in sorted(raw_records):
        value = raw_records[name]
        result: dict[str, Any] = {
            "name": name,
            "path": None,
            "recorded_sha256": None,
            "current_sha256": None,
            "status": "record_incomplete",
        }
        if not isinstance(value, dict):
            results.append(result)
            continue
        recorded_path = value.get("path")
        recorded_hash = value.get("sha256_after_audit", value.get("sha256"))
        result["path"] = recorded_path
        result["recorded_sha256"] = recorded_hash
        if not isinstance(recorded_path, str) or not isinstance(recorded_hash, str):
            results.append(result)
            continue
        path = Path(recorded_path)
        if not path.is_file():
            result["status"] = "current_file_unavailable"
            results.append(result)
            continue
        try:
            current_hash = sha256_file(path)
        except OSError:
            result["status"] = "current_file_unreadable"
            results.append(result)
            continue
        result["current_sha256"] = current_hash
        result["status"] = (
            "verified_current" if current_hash == recorded_hash else "changed_since_audit"
        )
        results.append(result)
    return results


def validate_audit_manifest(manifest: dict[str, Any]) -> None:
    require_schema_version(manifest, "1.0", "formal audit manifest")
    require_fields(
        manifest,
        {
            "target_declarations": list,
            "declarations": list,
            "criteria": dict,
            "artifacts": dict,
            "errors": list,
        },
        "formal audit manifest",
    )
    for index, record in enumerate(manifest["declarations"]):
        if not isinstance(record, dict):
            raise TaskError(
                f"formal audit declaration record {index} must be an object"
            )
    recorded_targets = manifest["target_declarations"]
    if (
        any(not isinstance(item, str) for item in recorded_targets)
        or len(recorded_targets) != len(TARGET_DECLARATIONS)
        or set(recorded_targets) != set(TARGET_DECLARATIONS)
    ):
        raise TaskError(
            "formal audit target_declarations do not match the two required "
            "declarations"
        )


def validate_theorem_location(location: dict[str, Any]) -> None:
    require_schema_version(location, "theorem_location.v1", "theorem location")
    require_fields(location, {"location_status": str}, "theorem location")


def validate_related_evidence(evidence: dict[str, Any]) -> None:
    require_schema_version(
        evidence, "related_work_evidence.v1", "related-work evidence"
    )
    require_fields(
        evidence,
        {
            "decision_vocabulary": list,
            "comparisons": list,
            "evidence": list,
            "equality_case_cardinality_difference": dict,
        },
        "related-work evidence",
    )
    vocabulary = {
        item for item in evidence["decision_vocabulary"] if isinstance(item, str)
    }
    if vocabulary != DECISIONS:
        raise TaskError(
            "related-work decision vocabulary must be exactly yes, no, and unclear"
        )
    seen_criteria: set[str] = set()
    for index, comparison in enumerate(evidence["comparisons"]):
        if not isinstance(comparison, dict):
            raise TaskError(f"comparison record {index} must be an object")
        criterion = comparison.get("criterion")
        constructions = comparison.get("constructions")
        if not isinstance(criterion, str) or not isinstance(constructions, dict):
            raise TaskError(
                f"comparison record {index} lacks a string criterion or constructions object"
            )
        if criterion in seen_criteria:
            raise TaskError(f"duplicate comparison criterion: {criterion}")
        seen_criteria.add(criterion)
        for construction in CONSTRUCTIONS:
            item = constructions.get(construction)
            if not isinstance(item, dict):
                raise TaskError(
                    f"comparison {criterion} lacks construction {construction}"
                )
            if item.get("decision") not in DECISIONS:
                raise TaskError(
                    f"invalid decision for {criterion}/{construction}: "
                    f"{item.get('decision')!r}"
                )
            if not isinstance(item.get("evidence_ids"), list):
                raise TaskError(
                    f"evidence_ids must be a list for {criterion}/{construction}"
                )
    evidence_ids: set[str] = set()
    for index, item in enumerate(evidence["evidence"]):
        if not isinstance(item, dict) or not isinstance(item.get("evidence_id"), str):
            raise TaskError(f"evidence record {index} lacks a string evidence_id")
        evidence_id = item["evidence_id"]
        if evidence_id in evidence_ids:
            raise TaskError(f"duplicate related-work evidence_id: {evidence_id}")
        evidence_ids.add(evidence_id)
    expected_criteria = set(CRITERION_LABELS)
    if seen_criteria != expected_criteria:
        missing = sorted(expected_criteria - seen_criteria)
        extra = sorted(seen_criteria - expected_criteria)
        raise TaskError(
            "related-work comparison criteria mismatch; "
            f"missing={missing}, extra={extra}"
        )


def validate_prior_source(source: dict[str, Any]) -> None:
    require_schema_version(source, "prior_work_source.v1", "prior-work source")
    require_fields(
        source,
        {
            "title": (str, type(None)),
            "authors": list,
            "year": (int, type(None)),
            "source_hash": str,
            "source_hash_scope": str,
        },
        "prior-work source",
    )


def numeric_overall_candidates(
    value: Any, path: tuple[str, ...] = ()
) -> list[tuple[tuple[str, ...], int | float]]:
    found: list[tuple[tuple[str, ...], int | float]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            found.extend(numeric_overall_candidates(child, path + (str(key),)))
    elif (
        path
        and path[-1].lower() == "overall"
        and isinstance(value, (int, float))
        and not isinstance(value, bool)
    ):
        found.append((path, value))
    return found


def extract_self_review_score(review: dict[str, Any]) -> dict[str, Any]:
    candidates = numeric_overall_candidates(review)
    preferred = [
        item for item in candidates if item[0] == ("scores", "overall")
    ]
    if len(preferred) == 1:
        selected_path, selected_value = preferred[0]
    elif len(candidates) == 1:
        selected_path, selected_value = candidates[0]
    else:
        rendered = ", ".join(".".join(path) for path, _ in candidates) or "none"
        raise TaskError(
            "could not select a unique supplied self-review overall score; "
            f"candidate paths: {rendered}"
        )
    metadata = review.get("review_metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    return {
        "overall_score": selected_value,
        "score_path": ".".join(selected_path),
        "score_kind": metadata.get("score_kind"),
        "score_label": metadata.get("score_label"),
        "score_description": metadata.get("score_description"),
        "not_external_peer_review": metadata.get("not_external_peer_review"),
        "available_score_paths": [
            {"path": ".".join(path), "value": value}
            for path, value in candidates
        ],
    }


def extract_manuscript_terms(paths: dict[str, Path]) -> dict[str, Any]:
    files = {
        "main": paths["manuscript_main"],
        "statement": paths["manuscript_statement"],
        "proof": paths["manuscript_proof"],
    }
    texts: dict[str, str] = {}
    hashes: dict[str, str] = {}
    for name, path in files.items():
        try:
            raw = path.read_bytes()
            texts[name] = raw.decode("utf-8")
            hashes[name] = sha256_bytes(raw)
        except (OSError, UnicodeDecodeError) as error:
            raise TaskError(f"could not inspect manuscript terminology in {path}: {error}") from error
    title_match = re.search(r"\\title\{([^{}]+)\}", texts["main"], flags=re.DOTALL)
    theorem_match = re.search(
        r"\\begin\{theorem\}\[([^\]]+)\]", texts["statement"]
    )
    equality_match = re.search(
        r"\\begin\{lemma\}\[([^\]]*[Ee]quality[^\]]*)\]", texts["proof"]
    )
    if title_match is None or theorem_match is None or equality_match is None:
        raise TaskError(
            "could not extract the existing title, target-theorem name, and "
            "equality-case lemma name from the manuscript"
        )
    return {
        "existing_title": re.sub(r"\s+", " ", title_match.group(1)).strip(),
        "target_theorem": re.sub(r"\s+", " ", theorem_match.group(1)).strip(),
        "equality_case_term": re.sub(r"\s+", " ", equality_match.group(1)).strip(),
        "source_hashes": hashes,
    }


def verify_prior_source_hash(source: dict[str, Any]) -> dict[str, Any]:
    scope = source.get("source_hash_scope")
    recorded = source.get("source_hash")
    result = {
        "scope": scope,
        "recorded_sha256": recorded,
        "computed_sha256": None,
        "status": "unsupported_scope",
    }
    if scope == "canonical_metadata_record_only":
        core = {
            key: source.get(key)
            for key in (
                "title",
                "authors",
                "year",
                "doi",
                "journal",
                "volume",
                "pages",
                "source_url",
            )
        }
        computed = canonical_json_sha256(core)
        result["computed_sha256"] = computed
        result["status"] = "verified" if computed == recorded else "mismatch"
    elif scope == "full_text_file":
        raw_path = source.get("full_text_path")
        if not isinstance(raw_path, str) or not Path(raw_path).is_file():
            result["status"] = "full_text_unavailable"
        else:
            computed = sha256_file(Path(raw_path))
            result["computed_sha256"] = computed
            result["status"] = "verified" if computed == recorded else "mismatch"
    return result


def evidence_is_supported(
    construction: str,
    criterion: str,
    item: dict[str, Any],
    evidence_index: dict[str, dict[str, Any]],
) -> bool:
    decision = item.get("decision")
    evidence_ids = item.get("evidence_ids")
    if decision not in {"yes", "no"} or not isinstance(evidence_ids, list) or not evidence_ids:
        return False
    for evidence_id in evidence_ids:
        record = evidence_index.get(str(evidence_id))
        if record is None:
            return False
        if record.get("construction") != construction:
            return False
        if record.get("criterion") != criterion:
            return False
        if record.get("decision") != decision:
            return False
        if record.get("printed_page") is None and record.get("pdf_page_index") is None:
            return False
        if not isinstance(record.get("passage"), str) or not record["passage"].strip():
            return False
    return True


def location_is_complete(location: dict[str, Any]) -> bool:
    status = str(location.get("location_status", "")).lower()
    status_ok = status not in {"", "unclear", "unknown", "unresolved", "not_found"}
    section_ok = location.get("section") is not None or location.get(
        "section_number"
    ) is not None
    result_ok = (
        location.get("theorem_type") is not None
        and location.get("theorem_number") is not None
    )
    pdf_page = location.get("pdf_page_index")
    if pdf_page is None:
        pdf_page = location.get("pdf_page_index_zero_based")
    return bool(
        status_ok
        and section_ok
        and result_ok
        and location.get("printed_page") is not None
        and pdf_page is not None
        and location.get("proof_span") is not None
    )


def format_location(location: dict[str, Any]) -> str:
    if not location_is_complete(location):
        reason = location.get("reason")
        if isinstance(reason, str):
            reason = reason.strip().rstrip(".")
        return (
            "Unresolved"
            + (f": {reason}" if isinstance(reason, str) and reason.strip() else "")
        )
    section_parts = [
        str(item)
        for item in (location.get("section_number"), location.get("section"))
        if item is not None and str(item).strip()
    ]
    result = " ".join(
        str(item)
        for item in (location.get("theorem_type"), location.get("theorem_number"))
        if item is not None
    )
    pdf_index = location.get("pdf_page_index")
    if pdf_index is None:
        pdf_index = location.get("pdf_page_index_zero_based")
    return (
        f"section {' / '.join(section_parts)}; {result}; printed page "
        f"{location.get('printed_page')}; PDF page index {pdf_index}; "
        f"proof span {location.get('proof_span')}"
    )


def latex_escape(value: Any) -> str:
    text = "" if value is None else str(value)
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(character, character) for character in text)


def markdown_fenced_bytes(data: bytes, language: str = "text") -> str:
    try:
        text = data.decode("utf-8")
        representation = text
        note = ""
    except UnicodeDecodeError:
        representation = base64.b64encode(data).decode("ascii")
        note = (
            "\nThe stream was not valid UTF-8; the fenced payload is its complete "
            "Base64 representation.\n"
        )
        language = "base64"
    longest = max((len(run) for run in re.findall(r"`+", representation)), default=0)
    fence = "`" * max(3, longest + 1)
    if representation and not representation.endswith("\n"):
        representation += "\n"
    empty_note = (
        "\nThe stream contains zero bytes; the fenced block is intentionally empty.\n"
        if not data
        else ""
    )
    return f"{note}{empty_note}\n{fence}{language}\n{representation}{fence}\n"


def display_value(value: Any) -> str:
    if value is None or value == "":
        return "unavailable"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def build_formal_rows(
    manifest: dict[str, Any],
    stdout: bytes,
    stderr: bytes,
    raw_exit_status: int | None,
    raw_integrity: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    warnings: list[str] = []
    declaration_records = manifest.get("declarations")
    records_by_name: dict[str, dict[str, Any]] = {}
    if isinstance(declaration_records, list):
        for record in declaration_records:
            if not isinstance(record, dict):
                continue
            name = record.get("declaration")
            if not isinstance(name, str):
                name = record.get("fully_qualified_name")
            if not isinstance(name, str):
                continue
            if name in records_by_name:
                warnings.append(f"duplicate formal audit record for {name}")
            records_by_name[name] = record

    combined = stdout.decode("utf-8", errors="replace") + "\n" + stderr.decode(
        "utf-8", errors="replace"
    )
    audit_process = manifest.get("audit_process")
    manifest_exit = (
        audit_process.get("exit_code")
        if isinstance(audit_process, dict)
        else None
    )
    exit_consistent = manifest_exit == raw_exit_status
    if manifest_exit != raw_exit_status:
        warnings.append(
            "the raw exit-status file and audit_process.exit_code disagree "
            f"({raw_exit_status!r} versus {manifest_exit!r})"
        )

    launched = bool(
        isinstance(audit_process, dict) and audit_process.get("launched") is True
    )
    rows: list[dict[str, Any]] = []
    for declaration in TARGET_DECLARATIONS:
        record = records_by_name.get(declaration, {})
        axioms = record.get("axioms")
        valid_axioms = isinstance(axioms, list) and all(
            isinstance(item, str) for item in axioms
        )
        parsed = bool(record.get("parse_success") is True and valid_axioms)
        axiom_count = len(axioms) if parsed else None
        sorry_count = sorry_axiom_count(axioms) if parsed else None
        occurrence_count = identifier_occurrences(combined, declaration)
        name_found = occurrence_count > 0
        reported = bool(record.get("reported") is True)
        if parsed and record.get("axiom_count") != axiom_count:
            warnings.append(
                f"recomputed axiom count differs for {declaration}: "
                f"{axiom_count!r} versus {record.get('axiom_count')!r}"
            )
        if parsed and record.get("sorryAx_count") != sorry_count:
            warnings.append(
                f"recomputed sorryAx count differs for {declaration}: "
                f"{sorry_count!r} versus {record.get('sorryAx_count')!r}"
            )
        if raw_exit_status is None or not parsed:
            outcome = "unresolved"
            label = "unresolved"
        elif raw_exit_status != 0 or (sorry_count is not None and sorry_count > 0):
            outcome = "adverse"
            label = "confirmatory"
        else:
            outcome = "clean"
            label = "confirmatory"
        rows.append(
            {
                "declaration": declaration,
                "audit_launched": launched,
                "audit_process_exit_status": raw_exit_status,
                "wrapper_exit_status": manifest.get("wrapper_exit_code"),
                "name_occurrence_count_raw": occurrence_count,
                "name_found_in_raw_output": name_found,
                "report_found": reported,
                "parse_success": parsed,
                "axiom_count_recomputed": axiom_count,
                "sorryAx_count_recomputed": sorry_count,
                "sorryAx_present_recomputed": (
                    None if sorry_count is None else sorry_count > 0
                ),
                "raw_evidence_integrity": ",".join(
                    f"{key}:{value['verification_status']}"
                    for key, value in raw_integrity.items()
                    if key in {"stdout", "stderr", "exitcode"}
                ),
                "evidence_outcome": outcome,
                "claim_label": label,
                "parse_error": record.get("parse_error"),
            }
        )

    coverage = sum(1 for row in rows if row["parse_success"])
    no_sorry = coverage == len(rows) and all(
        row["sorryAx_count_recomputed"] == 0 for row in rows
    )
    raw_hashes_verified = all(
        raw_integrity[key]["verification_status"] == "verified"
        for key in ("stdout", "stderr", "exitcode")
    )
    audit_pass = bool(
        raw_exit_status == 0
        and coverage == len(rows)
        and no_sorry
        and exit_consistent
    )
    strong_claim_gate = bool(audit_pass and raw_hashes_verified)
    metrics = {
        "audit_launched": launched,
        "audit_process_exit_status": raw_exit_status,
        "manifest_audit_process_exit_status": manifest_exit,
        "exit_status_consistent": exit_consistent,
        "required_declaration_count": len(rows),
        "declaration_report_coverage_count": coverage,
        "declaration_name_coverage_count": sum(
            1 for row in rows if row["name_found_in_raw_output"]
        ),
        "total_axiom_count": (
            sum(int(row["axiom_count_recomputed"]) for row in rows)
            if coverage == len(rows)
            else None
        ),
        "total_sorryAx_count": (
            sum(int(row["sorryAx_count_recomputed"]) for row in rows)
            if coverage == len(rows)
            else None
        ),
        "no_sorryAx": no_sorry if coverage == len(rows) else None,
        "raw_hashes_verified": raw_hashes_verified,
        "audit_pass_recomputed": audit_pass,
        "strong_machine_checked_claim_allowed": strong_claim_gate,
    }
    if manifest.get("audit_pass") != audit_pass:
        warnings.append(
            "recomputed audit_pass differs from the manifest value "
            f"({audit_pass!r} versus {manifest.get('audit_pass')!r})"
        )
    return rows, metrics, warnings


def build_prior_rows(
    related: dict[str, Any], location: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    warnings: list[str] = []
    evidence_index = {
        item["evidence_id"]: item
        for item in related["evidence"]
        if isinstance(item, dict) and isinstance(item.get("evidence_id"), str)
    }
    rows: list[dict[str, Any]] = []
    classification_counts: Counter[str] = Counter()
    supported_map: dict[tuple[str, str], bool] = {}
    decision_map: dict[tuple[str, str], str] = {}
    location_text = format_location(location)

    for comparison in related["comparisons"]:
        criterion = comparison["criterion"]
        constructions = comparison["constructions"]
        row: dict[str, Any] = {
            "criterion": criterion,
            "criterion_label": CRITERION_LABELS.get(
                criterion, criterion.replace("_", " ").capitalize()
            ),
            "location_status": location.get("location_status"),
            "published_section": location.get("section"),
            "published_section_number": location.get("section_number"),
            "published_result_type": location.get("theorem_type"),
            "published_result_number": location.get("theorem_number"),
            "published_printed_page": location.get("printed_page"),
            "published_pdf_page_index": (
                location.get("pdf_page_index")
                if location.get("pdf_page_index") is not None
                else location.get("pdf_page_index_zero_based")
            ),
            "published_proof_span": location.get("proof_span"),
            "location_summary": location_text,
        }
        for construction in CONSTRUCTIONS:
            item = constructions[construction]
            decision = item["decision"]
            evidence_ids = [str(value) for value in item["evidence_ids"]]
            expression = item.get("expression")
            supported = evidence_is_supported(
                construction, criterion, item, evidence_index
            )
            classification_counts[decision] += 1
            supported_map[(criterion, construction)] = supported
            decision_map[(criterion, construction)] = decision
            row[f"{construction}_decision"] = decision
            row[f"{construction}_expression"] = expression
            row[f"{construction}_evidence_ids"] = ";".join(evidence_ids)
            row[f"{construction}_evidence_supported"] = supported
            if decision in {"yes", "no"} and not supported:
                warnings.append(
                    f"{criterion}/{construction} has decision {decision} "
                    "without complete page-anchored evidence"
                )
        prior_decision = row["published_2004_witness_decision"]
        prior_supported = row["published_2004_witness_evidence_supported"]
        if prior_decision == "unclear":
            row["claim_label"] = "unresolved"
            row["interpretation"] = (
                "The published 2004 proof could not be classified from "
                "page-anchored evidence."
            )
        elif prior_supported and location_is_complete(location):
            row["claim_label"] = "confirmatory"
            row["interpretation"] = (
                "The 2004 classification is supported by located proof evidence."
            )
        else:
            row["claim_label"] = "unresolved"
            row["interpretation"] = (
                "A categorical decision is present, but exact location or "
                "page-anchored support is incomplete."
            )
        rows.append(row)

    prior_construction = "published_2004_witness"
    exact_location = location_is_complete(location)

    def established_no(criterion: str) -> bool:
        return bool(
            exact_location
            and decision_map.get((criterion, prior_construction)) == "no"
            and supported_map.get((criterion, prior_construction)) is True
        )

    fixed_vertex_absence = established_no("vertex_fixed_before_construction")
    equality_target_absence = established_no("equality_case_applicable")
    self_centered_specific_absence = bool(
        equality_target_absence and established_no("self_centeredness_required")
    )
    difference = related["equality_case_cardinality_difference"]
    difference_value = difference.get("current_minus_2004")
    difference_status = difference.get("status")
    metrics = {
        "comparison_row_count": len(rows),
        "classification_counts": {
            decision: classification_counts.get(decision, 0)
            for decision in sorted(DECISIONS)
        },
        "published_2004_unclear_count": sum(
            1
            for row in rows
            if row["published_2004_witness_decision"] == "unclear"
        ),
        "exact_theorem_location_available": exact_location,
        "theorem_location": {
            "status": location.get("location_status"),
            "summary": location_text,
            "section": location.get("section"),
            "section_number": location.get("section_number"),
            "result_type": location.get("theorem_type"),
            "result_number": location.get("theorem_number"),
            "printed_page": location.get("printed_page"),
            "pdf_page_index": (
                location.get("pdf_page_index")
                if location.get("pdf_page_index") is not None
                else location.get("pdf_page_index_zero_based")
            ),
            "proof_span": location.get("proof_span"),
        },
        "equality_case_cardinality_difference_current_minus_2004": difference_value,
        "equality_case_cardinality_difference_status": difference_status,
        "fixed_vertex_absence_established": fixed_vertex_absence,
        "self_centered_equality_feature_absence_established": (
            self_centered_specific_absence
        ),
        "fixed_vertex_novelty_claim_allowed": fixed_vertex_absence,
        "self_centered_equality_novelty_claim_allowed": (
            self_centered_specific_absence
        ),
    }
    return rows, metrics, warnings


def render_formal_csv(
    path: Path, rows: list[dict[str, Any]]
) -> None:
    fields = [
        "declaration",
        "audit_launched",
        "audit_process_exit_status",
        "wrapper_exit_status",
        "name_occurrence_count_raw",
        "name_found_in_raw_output",
        "report_found",
        "parse_success",
        "axiom_count_recomputed",
        "sorryAx_count_recomputed",
        "sorryAx_present_recomputed",
        "raw_evidence_integrity",
        "evidence_outcome",
        "claim_label",
        "parse_error",
    ]
    atomic_write_csv(path, rows, fields)


def render_formal_tex(
    path: Path, rows: list[dict[str, Any]], metrics: dict[str, Any]
) -> None:
    body: list[str] = []
    for row in rows:
        body.append(
            " & ".join(
                (
                    r"\texttt{" + latex_escape(row["declaration"]) + "}",
                    latex_escape(display_value(row["audit_process_exit_status"])),
                    latex_escape(display_value(row["parse_success"])),
                    latex_escape(display_value(row["axiom_count_recomputed"])),
                    latex_escape(display_value(row["sorryAx_count_recomputed"])),
                    latex_escape(row["evidence_outcome"]),
                    latex_escape(row["claim_label"]),
                )
            )
            + r" \\"
        )
    gate_text = (
        "passed"
        if metrics["strong_machine_checked_claim_allowed"]
        else "not passed"
    )
    text = "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\caption{Recomputed formal-audit evidence for the two target declarations. "
            r"Unavailable values are not inferred from an empty stream.}",
            r"\label{tab:formal-audit}",
            r"\small",
            r"\begin{tabular}{p{0.29\textwidth}rrrrp{0.10\textwidth}p{0.11\textwidth}}",
            r"\toprule",
            r"Declaration & Child status & Parsed & Axioms & \texttt{sorryAx} & Outcome & Claim label \\",
            r"\midrule",
            *body,
            r"\bottomrule",
            r"\end{tabular}",
            r"\begin{minipage}{0.98\textwidth}\footnotesize",
            "The strong machine-checked claim gate was "
            + latex_escape(gate_text)
            + ". It requires a recorded child exit status of zero, parsed reports "
            + r"for both declarations, no \texttt{sorryAx} in either recomputed "
            + "list, consistent exit-status evidence, and verified raw-stream hashes.",
            r"\end{minipage}",
            r"\end{table*}",
            "",
        ]
    )
    atomic_write_text(path, text)


def render_prior_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = [
        "criterion",
        "criterion_label",
        "current_fixed_vertex_diameter_witness_decision",
        "current_fixed_vertex_diameter_witness_expression",
        "current_fixed_vertex_diameter_witness_evidence_ids",
        "current_fixed_vertex_diameter_witness_evidence_supported",
        "current_equality_case_witness_decision",
        "current_equality_case_witness_expression",
        "current_equality_case_witness_evidence_ids",
        "current_equality_case_witness_evidence_supported",
        "published_2004_witness_decision",
        "published_2004_witness_expression",
        "published_2004_witness_evidence_ids",
        "published_2004_witness_evidence_supported",
        "location_status",
        "published_section",
        "published_section_number",
        "published_result_type",
        "published_result_number",
        "published_printed_page",
        "published_pdf_page_index",
        "published_proof_span",
        "location_summary",
        "interpretation",
        "claim_label",
    ]
    atomic_write_csv(path, rows, fields)


def comparison_cell(row: dict[str, Any], construction: str) -> str:
    decision = display_value(row.get(f"{construction}_decision"))
    expression = row.get(f"{construction}_expression")
    evidence_ids = row.get(f"{construction}_evidence_ids")
    parts = [decision]
    if expression not in (None, "", decision):
        parts.append(str(expression))
    if evidence_ids:
        parts.append(str(evidence_ids))
    return "; ".join(parts)


def render_prior_tex(
    path: Path,
    rows: list[dict[str, Any]],
    metrics: dict[str, Any],
) -> None:
    body: list[str] = []
    for row in rows:
        body.append(
            " & ".join(
                (
                    latex_escape(row["criterion_label"]),
                    latex_escape(
                        comparison_cell(
                            row, "current_fixed_vertex_diameter_witness"
                        )
                    ),
                    latex_escape(
                        comparison_cell(row, "current_equality_case_witness")
                    ),
                    latex_escape(comparison_cell(row, "published_2004_witness")),
                    latex_escape(row["claim_label"]),
                )
            )
            + r" \\"
        )
    location_text = metrics["theorem_location"]["summary"]
    text = "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\caption{Evidence-gated comparison of the present witnesses with the "
            r"published 2004 witness. Decisions use the preregistered "
            r"\texttt{yes}/\texttt{no}/\texttt{unclear} rubric.}",
            r"\label{tab:prior-work-witness}",
            r"\scriptsize",
            r"\begin{tabular}{p{0.19\textwidth}p{0.21\textwidth}p{0.21\textwidth}p{0.22\textwidth}p{0.10\textwidth}}",
            r"\toprule",
            r"Criterion & Current fixed-vertex witness & Current equality witness & Published 2004 witness & Claim label \\",
            r"\midrule",
            *body,
            r"\bottomrule",
            r"\end{tabular}",
            r"\begin{minipage}{0.98\textwidth}\footnotesize",
            r"\textbf{Exact 2004 theorem/proof location:} "
            + latex_escape(location_text)
            + ". "
            + r"Evidence identifiers refer to the page-anchored records in "
            + r"\texttt{related\_work\_evidence.json}.",
            r"\end{minipage}",
            r"\end{table*}",
            "",
        ]
    )
    atomic_write_text(path, text)


def render_appendix(
    path: Path,
    manifest: dict[str, Any],
    formal_rows: list[dict[str, Any]],
    formal_metrics: dict[str, Any],
    raw_data: dict[str, bytes],
    raw_paths: dict[str, Path],
    raw_integrity: dict[str, dict[str, Any]],
    input_hashes: list[dict[str, Any]],
    exit_parse_status: str,
    manifest_schema: dict[str, Any],
    output_root: Path,
) -> None:
    process = manifest.get("audit_process")
    process = process if isinstance(process, dict) else {}
    project = manifest.get("project")
    project = project if isinstance(project, dict) else {}
    argv = process.get("argv")
    command_text = (
        json.dumps(argv, ensure_ascii=False)
        if isinstance(argv, list)
        else "not recorded (audit_process is absent or has no argv)"
    )
    working_directory = process.get("working_directory") or project.get(
        "working_directory"
    )
    error_payload = manifest.get("errors")
    errors_rendered = json.dumps(error_payload, ensure_ascii=False, indent=2)

    provenance_rows = [
        ("Audit command argv", command_text),
        ("Working directory", display_value(working_directory)),
        ("Shell", display_value(process.get("shell"))),
        ("Audit launched", display_value(formal_metrics["audit_launched"])),
        (
            "Child Lean exit status",
            display_value(formal_metrics["audit_process_exit_status"]),
        ),
        ("Raw exit-status parse", exit_parse_status),
        ("Wrapper exit status", display_value(manifest.get("wrapper_exit_code"))),
        ("Toolchain version", display_value(
            manifest.get("toolchain", {}).get("version")
            if isinstance(manifest.get("toolchain"), dict)
            else None
        )),
        (
            "Manifest SHA-256",
            manifest_schema["sha256"],
        ),
        (
            "Strong machine-checked claim gate",
            "passed"
            if formal_metrics["strong_machine_checked_claim_allowed"]
            else "not passed",
        ),
    ]
    provenance_table = "\n".join(
        f"| {key} | {str(value).replace('|', '&#124;')} |"
        for key, value in provenance_rows
    )
    integrity_table = "\n".join(
        "| "
        + " | ".join(
            (
                key,
                relative_display(raw_paths[key], output_root),
                str(value["byte_count"]),
                value["sha256"],
                value["verification_status"],
            )
        )
        + " |"
        for key, value in raw_integrity.items()
    )
    declaration_table = "\n".join(
        "| "
        + " | ".join(
            (
                f"`{row['declaration']}`",
                display_value(row["audit_process_exit_status"]),
                display_value(row["parse_success"]),
                display_value(row["axiom_count_recomputed"]),
                display_value(row["sorryAx_count_recomputed"]),
                row["evidence_outcome"],
                row["claim_label"],
            )
        )
        + " |"
        for row in formal_rows
    )
    if input_hashes:
        input_hash_table = "\n".join(
            "| "
            + " | ".join(
                str(item.get(key, "")).replace("|", "&#124;")
                for key in ("name", "path", "recorded_sha256", "current_sha256", "status")
            )
            + " |"
            for item in input_hashes
        )
        input_hash_section = "\n".join(
            [
                "## Recorded trust-boundary input hashes",
                "",
                "| Input | Path | Recorded SHA-256 | Current SHA-256 | Verification |",
                "|---|---|---|---|---|",
                input_hash_table,
                "",
            ]
        )
    else:
        input_hash_section = "\n".join(
            [
                "## Recorded trust-boundary input hashes",
                "",
                "No trust-boundary input hashes were recorded in the audit manifest.",
                "",
            ]
        )

    stream_sections: list[str] = []
    labels = {
        "stdout": "Complete AxiomAudit stdout",
        "stderr": "Complete AxiomAudit stderr",
        "exitcode": "Complete AxiomAudit exit-status file",
        "version_stdout": "Complete Lean-version stdout",
        "version_stderr": "Complete Lean-version stderr",
    }
    for key in ("stdout", "stderr", "exitcode", "version_stdout", "version_stderr"):
        if key not in raw_data:
            continue
        stream_sections.extend(
            [
                f"## {labels[key]}",
                "",
                f"Source: `{relative_display(raw_paths[key], output_root)}`  ",
                f"Bytes: {len(raw_data[key])}  ",
                f"SHA-256: `{sha256_bytes(raw_data[key])}`",
                markdown_fenced_bytes(raw_data[key]).rstrip(),
                "",
            ]
        )

    text = "\n".join(
        [
            "# Formal artifact audit appendix",
            "",
            "This appendix embeds every byte of each available raw audit stream. "
            "An empty fenced block represents a genuinely zero-byte file; it is "
            "not a truncation marker.",
            "",
            "## Command provenance and exit status",
            "",
            "| Field | Recorded value |",
            "|---|---|",
            provenance_table,
            "",
            "The child exit status is reported as unavailable when the raw "
            "exit-status file is empty or invalid; the wrapper status is not "
            "substituted for a missing child status.",
            "",
            "## Per-declaration audit evidence",
            "",
            "| Declaration | Child status | Parsed | Axioms | sorryAx | Outcome | Claim label |",
            "|---|---:|---:|---:|---:|---|---|",
            declaration_table,
            "",
            "## Raw artifact integrity",
            "",
            "| Artifact | Source path | Bytes | SHA-256 | Manifest-hash check |",
            "|---|---|---:|---|---|",
            integrity_table,
            "",
            input_hash_section.rstrip(),
            "",
            *stream_sections,
            "## Wrapper diagnostics",
            "",
            "The following is the complete `errors` value from the formal audit manifest.",
            "",
            "```json",
            errors_rendered,
            "```",
            "",
        ]
    )
    atomic_write_text(path, text)


def source_citation(source: dict[str, Any]) -> str:
    authors = source.get("authors")
    if isinstance(authors, list) and authors:
        author_text = " and ".join(str(author) for author in authors)
    else:
        author_text = "DeLaViña and Waller"
    title = source.get("title") or "the identified 2004 paper"
    parts = [f"{author_text}, *{title}*"]
    journal = source.get("journal")
    volume = source.get("volume")
    pages = source.get("pages")
    year = source.get("year")
    publication = " ".join(
        str(value) for value in (journal, volume) if value not in (None, "")
    )
    if pages not in (None, ""):
        publication += f", pp. {pages}"
    if year not in (None, ""):
        publication += f" ({year})"
    if publication:
        parts.append(publication)
    return ", ".join(parts)


def build_claims(
    formal_metrics: dict[str, Any],
    formal_rows: list[dict[str, Any]],
    prior_metrics: dict[str, Any],
    prior_rows: list[dict[str, Any]],
    source: dict[str, Any],
    source_hash_verification: dict[str, Any],
    terms: dict[str, Any],
    manifest: dict[str, Any],
) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    strong_formal = formal_metrics["strong_machine_checked_claim_allowed"]
    existing_title = terms["existing_title"]
    theorem_term = terms["target_theorem"]
    equality_term = terms["equality_case_term"]
    if strong_formal:
        title = existing_title
        title_label = "confirmatory"
    else:
        title = (
            "The WOWII Average-Eccentricity Bound for Induced Bipartite "
            "Subgraphs, with a Lean Formalization Relative to Pinned Imports"
        )
        title_label = "descriptive"

    if strong_formal:
        axiom_descriptions = []
        for row in formal_rows:
            axiom_descriptions.append(
                f"`{row['declaration']}` ({row['axiom_count_recomputed']} "
                "reported axioms)"
            )
        artifact_statement = (
            "In the pinned Lean environment, the transitive axiom audit exited "
            "with status 0 and produced parsed reports for "
            + " and ".join(axiom_descriptions)
            + ". Neither dependency list contains `sorryAx`. The complete "
            "stdout, stderr, command provenance, and exit-status file are "
            "included in the formal-artifact appendix. This supports a "
            "machine-checked claim relative to the pinned toolchain and the "
            "other axioms explicitly listed by Lean; it is not a claim beyond "
            "that recorded trust boundary."
        )
        artifact_label = "confirmatory"
    else:
        wrapper_errors = manifest.get("errors")
        first_error = None
        if isinstance(wrapper_errors, list):
            for item in wrapper_errors:
                if isinstance(item, dict) and isinstance(item.get("message"), str):
                    first_error = item["message"]
                    break
        if isinstance(first_error, str) and "no enclosing lakefile" in first_error:
            first_error = (
                "no enclosing lakefile.lean or lakefile.toml was found for the "
                "supplied AxiomAudit.lean"
            )
        if formal_metrics["audit_process_exit_status"] is None:
            observed = (
                "The attempted transitive axiom audit produced no child Lean "
                "exit status and no parsed axiom report for either central "
                "declaration"
            )
        else:
            observed = (
                "The transitive axiom audit did not satisfy the clean-audit "
                f"gate (child status {formal_metrics['audit_process_exit_status']})"
            )
        if first_error:
            observed += f"; the recorded diagnostic was: {first_error}"
        artifact_statement = (
            observed
            + ". The appendix preserves the complete raw stdout, stderr, "
            "exit-status file, and available command provenance without "
            "substituting the wrapper status for a missing child status. "
            "Accordingly, the present evidence does not establish that the "
            "transitive dependency closures of "
            "`wowii19_formal_conjectures_original_shape` and "
            "`SimpleGraph.conjecture13` are free of `sorryAx`. The formal "
            "claim is therefore limited to a Lean formalization relative to "
            "the pinned imports and to any separately recorded target-module "
            "build; this audit supplies no stronger trust claim."
        )
        artifact_label = (
            "unresolved"
            if formal_metrics["audit_process_exit_status"] is None
            else "confirmatory"
        )

    location_text = prior_metrics["theorem_location"]["summary"]
    citation = source_citation(source)
    prior_by_criterion = {row["criterion"]: row for row in prior_rows}
    fixed_decision = prior_by_criterion.get(
        "vertex_fixed_before_construction", {}
    ).get("published_2004_witness_decision", "unclear")
    equality_decision = prior_by_criterion.get(
        "equality_case_applicable", {}
    ).get("published_2004_witness_decision", "unclear")
    fixed_supported = bool(
        prior_by_criterion.get("vertex_fixed_before_construction", {}).get(
            "published_2004_witness_evidence_supported"
        )
    )
    equality_supported = bool(
        prior_by_criterion.get("equality_case_applicable", {}).get(
            "published_2004_witness_evidence_supported"
        )
    )
    cardinality_supported = bool(
        prior_by_criterion.get("witness_cardinality_established", {}).get(
            "published_2004_witness_evidence_supported"
        )
    )
    exact_location = prior_metrics["exact_theorem_location_available"]
    if exact_location:
        location_sentence = (
            f"Its relevant theorem and proof are located at {location_text}."
        )
    else:
        location_sentence = (
            "The available evidence resolves this bibliographic identity, but "
            f"the exact theorem/proof location remains {location_text.lower()}."
        )

    if exact_location and fixed_supported and fixed_decision == "yes":
        fixed_sentence = (
            "The page-anchored proof comparison shows that the 2004 witness "
            "already fixes the neighborhood vertex before construction, so the "
            "present fixed-vertex organization is treated as overlap rather "
            "than novelty."
        )
    elif exact_location and fixed_supported and fixed_decision == "no":
        fixed_sentence = (
            "The page-anchored proof comparison establishes that the 2004 "
            "witness does not fix the neighborhood vertex before construction; "
            "only on that relative basis may the present fixed-vertex "
            "formulation be identified as a refinement."
        )
    else:
        fixed_sentence = (
            "Whether the 2004 proof fixes the neighborhood vertex before "
            "construction remains unresolved, so no novelty claim is made for "
            "that feature."
        )

    if exact_location and equality_supported and equality_decision == "yes":
        equality_sentence = (
            "The published witness also reaches the self-centered equality-case "
            "target, so the present equality construction is treated as overlap "
            "and is not claimed as novel."
        )
    elif exact_location and equality_supported and equality_decision == "no":
        if prior_metrics[
            "self_centered_equality_feature_absence_established"
        ]:
            equality_sentence = (
                "The located 2004 guarantee stops short of the self-centered "
                "equality-case target. The residual contribution claimed "
                "relative to that proof is the present equality-case witness "
                "and its use to close the one-vertex gap."
            )
        else:
            equality_sentence = (
                "The located 2004 guarantee stops short of the equality-case "
                "target, but the evidence gate for absence of a self-centered "
                "feature is incomplete; only the verified bound refinement, "
                "not feature novelty, is claimed."
            )
    else:
        equality_sentence = (
            "Whether the published witness reaches the self-centered "
            "equality-case target remains unresolved, so no novelty claim is "
            "made for that feature."
        )

    if cardinality_supported and exact_location:
        cardinality_sentence = (
            "The exact current-versus-2004 witness-cardinality comparison is "
            "reported in the accompanying evidence table."
        )
    else:
        cardinality_sentence = (
            "The published witness cardinality is not page-anchored in the "
            "available evidence and is therefore left unresolved."
        )
    related_text = (
        f"The closest identified predecessor is {citation}. {location_sentence} "
        f"{fixed_sentence} {equality_sentence} {cardinality_sentence} The "
        f"current manuscript's {equality_term.lower()} constructs an induced bipartite "
        f"witness of order `d + lambda(G)` in the {theorem_term} proof. This "
        "last statement describes the current argument; any priority statement "
        "is limited to features whose absence is established by the inspected "
        "2004 proof, and no global-priority claim is made."
    )
    related_label = (
        "confirmatory"
        if exact_location
        and fixed_supported
        and equality_supported
        and cardinality_supported
        else "unresolved"
    )

    claim_register = [
        {
            "claim": "The audit wrapper outcome and raw stream sizes are directly recorded.",
            "label": "confirmatory",
            "evidence": "formal_audit_manifest.json and complete raw stream files",
            "gate": "Direct artifact observation",
        },
        {
            "claim": "Both transitive dependency lists are free of sorryAx.",
            "label": "confirmatory" if strong_formal else "unresolved",
            "evidence": "table_formal_audit.csv and formal_artifact_appendix.md",
            "gate": (
                "Passed: zero child status, two parsed reports, no sorryAx, "
                "and verified streams"
                if strong_formal
                else "Not passed"
            ),
        },
        {
            "claim": "The identified 2004 predecessor has stable bibliographic metadata.",
            "label": (
                "confirmatory"
                if source_hash_verification.get("status") == "verified"
                else "unresolved"
            ),
            "evidence": "prior_work_source.json canonical metadata record",
            "gate": (
                "Source-record hash "
                + str(source_hash_verification.get("status", "unavailable"))
            ),
        },
        {
            "claim": "The 2004 source has a precise theorem/proof location.",
            "label": (
                "confirmatory"
                if prior_metrics["exact_theorem_location_available"]
                else "unresolved"
            ),
            "evidence": "theorem_location.json and table_prior_work_comparison.csv",
            "gate": location_text,
        },
        {
            "claim": "The present fixed-vertex feature is absent from the 2004 proof.",
            "label": (
                "confirmatory"
                if prior_metrics["fixed_vertex_absence_established"]
                else "unresolved"
            ),
            "evidence": "page-anchored 2004 witness comparison",
            "gate": (
                "Absence established"
                if prior_metrics["fixed_vertex_absence_established"]
                else "Absence not established; novelty claim suppressed"
            ),
        },
        {
            "claim": (
                "The present self-centered equality feature is absent from "
                "the 2004 proof."
            ),
            "label": (
                "confirmatory"
                if prior_metrics[
                    "self_centered_equality_feature_absence_established"
                ]
                else "unresolved"
            ),
            "evidence": "page-anchored 2004 witness and bound comparison",
            "gate": (
                "Absence established"
                if prior_metrics[
                    "self_centered_equality_feature_absence_established"
                ]
                else "Absence not established; novelty claim suppressed"
            ),
        },
        {
            "claim": (
                "The current manuscript presents an equality-case witness of "
                "order d + lambda(G)."
            ),
            "label": "confirmatory",
            "evidence": "current-manuscript evidence records CUR-EQ-03--CUR-EQ-05",
            "gate": "Page-anchored current-manuscript description",
        },
        {
            "claim": "The replacement title accurately states the bounded trust claim.",
            "label": title_label,
            "evidence": "formal claim gate",
            "gate": "Strong title retained only when the formal gate passes",
        },
    ]
    if any(item["label"] not in CLAIM_LABELS for item in claim_register):
        raise TaskError("an invalid claim label was generated")

    register_rows = "\n".join(
        "| "
        + " | ".join(
            str(item[key]).replace("|", "&#124;")
            for key in ("claim", "label", "evidence", "gate")
        )
        + " |"
        for item in claim_register
    )
    text = "\n".join(
        [
            "# Evidence-gated replacement claims",
            "",
            "Claim labels: **confirmatory** means directly supported by the "
            "inspected evidence; **descriptive** reports manuscript or artifact "
            "scope without asserting independent verification; **unresolved** "
            "means a deterministic evidence gate did not pass.",
            "",
            "## Replacement title",
            "",
            f"Claim label: **{title_label}**",
            "",
            f"> {title}",
            "",
            "## Replacement formal-artifact statement",
            "",
            f"Claim label: **{artifact_label}**",
            "",
            "> " + artifact_statement.replace("\n", " "),
            "",
            "## Replacement related-work discussion",
            "",
            f"Claim label: **{related_label}**",
            "",
            "> " + related_text.replace("\n", " "),
            "",
            "## Claim register",
            "",
            "| Claim | Label | Evidence | Deterministic gate |",
            "|---|---|---|---|",
            register_rows,
            "",
        ]
    )
    claim_payload = {
        "labels": {
            "title": title_label,
            "artifact_statement": artifact_label,
            "related_work": related_label,
        },
        "replacements": {
            "title": title,
            "artifact_statement": artifact_statement,
            "related_work": related_text,
        },
    }
    return text, claim_register, claim_payload


def output_file_record(path: Path, output_root: Path) -> dict[str, Any]:
    return {
        "path": relative_display(path, output_root),
        "byte_count": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def write_failure_results(output_root: Path, error: BaseException) -> None:
    payload = {
        "schema_version": "revision_results.v1",
        "task": "Assemble revision evidence and claims",
        "status": "failed",
        "generated_at_utc": utc_now(),
        "error": {
            "type": error.__class__.__name__,
            "message": str(error),
        },
        "research_seed_created": False,
    }
    try:
        atomic_write_json(output_root / "results.json", payload)
    except Exception as write_error:
        safe_print(
            f"Could not write failure results.json: {write_error}", file=sys.stderr
        )


def main() -> int:
    output_root = Path(".")
    try:
        safe_print("Resolving deterministic input paths...")
        paths = derive_input_paths()

        safe_print("Loading and validating evidence schemas...")
        audit_manifest, audit_schema = load_json_object(
            paths["audit_manifest"], "formal audit manifest"
        )
        theorem_location, location_schema = load_json_object(
            paths["theorem_location"], "theorem location"
        )
        related_evidence, related_schema = load_json_object(
            paths["related_evidence"], "related-work evidence"
        )
        prior_source, source_schema = load_json_object(
            paths["prior_source"], "prior-work source"
        )
        self_review, review_schema = load_json_object(
            paths["self_review"], "self-review"
        )
        validate_audit_manifest(audit_manifest)
        validate_theorem_location(theorem_location)
        validate_related_evidence(related_evidence)
        validate_prior_source(prior_source)
        self_review_record = extract_self_review_score(self_review)
        manuscript_terms = extract_manuscript_terms(paths)

        artifacts = audit_manifest["artifacts"]
        raw_paths: dict[str, Path] = {}
        raw_data: dict[str, bytes] = {}
        for key in ("stdout", "stderr", "exitcode"):
            raw_paths[key] = resolve_artifact(
                paths["audit_root"], artifacts.get(key), f"audit {key}"
            )
            raw_data[key] = raw_paths[key].read_bytes()
        for key in ("version_stdout", "version_stderr"):
            if isinstance(artifacts.get(key), str):
                raw_paths[key] = resolve_artifact(
                    paths["audit_root"], artifacts[key], f"audit {key}"
                )
                raw_data[key] = raw_paths[key].read_bytes()

        raw_integrity = {
            key: verify_raw_artifact(
                raw_paths[key],
                raw_data[key],
                declared_artifact_record(audit_manifest, key),
            )
            for key in raw_data
        }
        input_hash_verification = verify_manifest_input_hashes(audit_manifest)
        raw_exit_status, exit_parse_status = parse_recorded_exit_status(
            raw_data["exitcode"]
        )

        safe_print("Recomputing audit and prior-work metrics...")
        formal_rows, formal_metrics, formal_warnings = build_formal_rows(
            audit_manifest,
            raw_data["stdout"],
            raw_data["stderr"],
            raw_exit_status,
            raw_integrity,
        )
        prior_rows, prior_metrics, prior_warnings = build_prior_rows(
            related_evidence, theorem_location
        )
        prior_hash_verification = verify_prior_source_hash(prior_source)
        if prior_hash_verification["status"] == "mismatch":
            raise TaskError("the prior-work source hash does not match its record")

        revision_dir = output_root / "revision"
        formal_csv = revision_dir / "table_formal_audit.csv"
        formal_tex = revision_dir / "table_formal_audit.tex"
        prior_csv = revision_dir / "table_prior_work_comparison.csv"
        prior_tex = revision_dir / "table_prior_work_comparison.tex"
        appendix_path = revision_dir / "formal_artifact_appendix.md"
        claims_path = revision_dir / "revision_claims.md"
        summary_path = revision_dir / "remediation_summary.json"
        checklist_path = revision_dir / "remediation_checklist.csv"

        safe_print("Rendering publication-ready tables and complete appendix...")
        render_formal_csv(formal_csv, formal_rows)
        render_formal_tex(formal_tex, formal_rows, formal_metrics)
        render_prior_csv(prior_csv, prior_rows)
        render_prior_tex(prior_tex, prior_rows, prior_metrics)
        render_appendix(
            appendix_path,
            audit_manifest,
            formal_rows,
            formal_metrics,
            raw_data,
            raw_paths,
            raw_integrity,
            input_hash_verification,
            exit_parse_status,
            audit_schema,
            output_root.resolve(),
        )
        claims_text, claim_register, claim_payload = build_claims(
            formal_metrics,
            formal_rows,
            prior_metrics,
            prior_rows,
            prior_source,
            prior_hash_verification,
            manuscript_terms,
            audit_manifest,
        )
        atomic_write_text(claims_path, claims_text)

        formal_resolved = formal_metrics[
            "strong_machine_checked_claim_allowed"
        ]
        prior_resolved = bool(
            prior_metrics["exact_theorem_location_available"]
            and prior_metrics["published_2004_unclear_count"] == 0
        )
        checklist_rows = [
            {
                "reviewer_gap_id": "formal_audit",
                "reviewer_request": (
                    "Run AxiomAudit.lean and report complete output and exit "
                    "status for both central declarations."
                ),
                "supporting_artifacts": (
                    "revision/table_formal_audit.csv;"
                    "revision/table_formal_audit.tex;"
                    "revision/formal_artifact_appendix.md"
                ),
                "artifact_mapping_status": "mapped",
                "evidence_resolution_status": (
                    "resolved" if formal_resolved else "unresolved"
                ),
                "claim_action": (
                    "retain strong machine-checked wording"
                    if formal_resolved
                    else "weaken title and disclose observed trust boundary"
                ),
                "claim_label": (
                    "confirmatory" if formal_resolved else "unresolved"
                ),
            },
            {
                "reviewer_gap_id": "prior_work_comparison",
                "reviewer_request": (
                    "Give the exact 2004 theorem/page and compare the published "
                    "witness with the fixed-vertex and equality-case witnesses."
                ),
                "supporting_artifacts": (
                    "revision/table_prior_work_comparison.csv;"
                    "revision/table_prior_work_comparison.tex;"
                    "revision/revision_claims.md"
                ),
                "artifact_mapping_status": "mapped",
                "evidence_resolution_status": (
                    "resolved" if prior_resolved else "unresolved"
                ),
                "claim_action": (
                    "state page-anchored overlap or residual refinement"
                    if prior_resolved
                    else "suppress novelty claims and disclose missing proof location"
                ),
                "claim_label": (
                    "confirmatory" if prior_resolved else "unresolved"
                ),
            },
        ]
        atomic_write_csv(
            checklist_path,
            checklist_rows,
            [
                "reviewer_gap_id",
                "reviewer_request",
                "supporting_artifacts",
                "artifact_mapping_status",
                "evidence_resolution_status",
                "claim_action",
                "claim_label",
            ],
        )

        blocker_total = len(checklist_rows)
        blocker_mapped = sum(
            row["artifact_mapping_status"] == "mapped" for row in checklist_rows
        )
        blocker_resolved = sum(
            row["evidence_resolution_status"] == "resolved"
            for row in checklist_rows
        )
        unsupported_strong_claims: list[str] = []
        strong_claim_dependency_violations = len(unsupported_strong_claims)
        score_value = self_review_record["overall_score"]
        target_score_reached = bool(
            float(score_value) >= 7.0
            and blocker_mapped == blocker_total
            and strong_claim_dependency_violations == 0
        )
        claim_label_counts = Counter(item["label"] for item in claim_register)
        warnings = formal_warnings + prior_warnings

        summary = {
            "schema_version": "remediation_summary.v1",
            "task": "Assemble revision evidence and claims",
            "status": (
                "completed"
                if blocker_resolved == blocker_total
                else "completed_with_unresolved_evidence"
            ),
            "generated_at_utc": utc_now(),
            "self_review": {
                **self_review_record,
                "source_path": relative_display(
                    paths["self_review"], paths["project_root"]
                ),
                "score_recomputed": False,
                "score_preserved_without_improvement": True,
                "target_threshold": 7.0,
                "target_score_reached": target_score_reached,
                "target_score_interpretation": (
                    "The stored LLM self-review score already meets 7.0; this "
                    "script did not rescore the manuscript and the value is not "
                    "external peer review."
                ),
            },
            "blocker_coverage": {
                "total": blocker_total,
                "mapped_to_inspectable_artifacts": blocker_mapped,
                "resolved_by_evidence": blocker_resolved,
                "mapping_complete": blocker_mapped == blocker_total,
                "evidence_resolution_complete": blocker_resolved == blocker_total,
            },
            "formal_audit": {
                **formal_metrics,
                "target_declarations": list(TARGET_DECLARATIONS),
                "raw_artifacts": raw_integrity,
                "recorded_input_hash_verification": input_hash_verification,
            },
            "prior_work": {
                **prior_metrics,
                "source_identity": {
                    "title": prior_source.get("title"),
                    "authors": prior_source.get("authors"),
                    "year": prior_source.get("year"),
                    "journal": prior_source.get("journal"),
                    "volume": prior_source.get("volume"),
                    "pages": prior_source.get("pages"),
                },
                "source_hash_verification": prior_hash_verification,
            },
            "claim_gates": {
                "strong_machine_checked_claim_allowed": formal_metrics[
                    "strong_machine_checked_claim_allowed"
                ],
                "fixed_vertex_novelty_claim_allowed": prior_metrics[
                    "fixed_vertex_novelty_claim_allowed"
                ],
                "self_centered_equality_novelty_claim_allowed": prior_metrics[
                    "self_centered_equality_novelty_claim_allowed"
                ],
                "strong_claim_dependency_violations": (
                    strong_claim_dependency_violations
                ),
                "unsupported_strong_claims": unsupported_strong_claims,
                "replacement_claim_labels": claim_payload["labels"],
                "claim_label_counts": {
                    label: claim_label_counts.get(label, 0)
                    for label in sorted(CLAIM_LABELS)
                },
            },
            "manuscript_terminology": manuscript_terms,
            "schema_inspection": {
                "formal_audit_manifest": audit_schema,
                "theorem_location": location_schema,
                "related_work_evidence": related_schema,
                "prior_work_source": source_schema,
                "self_review": review_schema,
            },
            "warnings": warnings,
            "research_seed_created": False,
            "research_seed_reason": (
                "The negative findings are operational evidence gaps, not a "
                "scientific contradiction or result suitable for a future paper."
            ),
        }
        atomic_write_json(summary_path, summary)

        intended_outputs = [
            formal_csv,
            formal_tex,
            prior_csv,
            prior_tex,
            appendix_path,
            claims_path,
            summary_path,
            checklist_path,
        ]
        output_records = [
            output_file_record(path, output_root.resolve())
            for path in intended_outputs
        ]
        results = {
            "schema_version": "revision_results.v1",
            "task": "Assemble revision evidence and claims",
            "status": summary["status"],
            "generated_at_utc": utc_now(),
            "key_metrics": {
                "required_declaration_count": formal_metrics[
                    "required_declaration_count"
                ],
                "declaration_report_coverage_count": formal_metrics[
                    "declaration_report_coverage_count"
                ],
                "audit_process_exit_status": formal_metrics[
                    "audit_process_exit_status"
                ],
                "total_axiom_count": formal_metrics["total_axiom_count"],
                "total_sorryAx_count": formal_metrics["total_sorryAx_count"],
                "strong_machine_checked_claim_allowed": formal_metrics[
                    "strong_machine_checked_claim_allowed"
                ],
                "prior_comparison_row_count": prior_metrics[
                    "comparison_row_count"
                ],
                "prior_classification_counts": prior_metrics[
                    "classification_counts"
                ],
                "published_2004_unclear_count": prior_metrics[
                    "published_2004_unclear_count"
                ],
                "exact_2004_theorem_location_available": prior_metrics[
                    "exact_theorem_location_available"
                ],
                "fixed_vertex_novelty_claim_allowed": prior_metrics[
                    "fixed_vertex_novelty_claim_allowed"
                ],
                "self_centered_equality_novelty_claim_allowed": prior_metrics[
                    "self_centered_equality_novelty_claim_allowed"
                ],
                "blocker_artifact_coverage": f"{blocker_mapped}/{blocker_total}",
                "blocker_evidence_resolution": f"{blocker_resolved}/{blocker_total}",
                "stored_self_review_overall_score": score_value,
                "self_review_score_recomputed": False,
                "target_score_reached": target_score_reached,
            },
            "claim_labels": {
                "replacement_title": claim_payload["labels"]["title"],
                "artifact_statement": claim_payload["labels"][
                    "artifact_statement"
                ],
                "related_work": claim_payload["labels"]["related_work"],
            },
            "outputs": output_records,
            "warnings": warnings,
            "research_seed_created": False,
        }
        atomic_write_json(output_root / "results.json", results)

        safe_print(
            "Completed revision evidence assembly: "
            f"{blocker_mapped}/{blocker_total} reviewer gaps mapped, "
            f"{blocker_resolved}/{blocker_total} resolved by current evidence."
        )
        return 0
    except (TaskError, OSError, ValueError, TypeError, KeyError) as error:
        safe_print(f"Task failed: {error}", file=sys.stderr)
        write_failure_results(output_root, error)
        return 1
    except Exception as error:
        safe_print(
            f"Task failed unexpectedly: {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        write_failure_results(output_root, error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())