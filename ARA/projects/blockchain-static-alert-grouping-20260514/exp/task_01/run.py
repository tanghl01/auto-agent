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

import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        return json.load(handle)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, sort_keys=True)
        handle.write("\n")


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            count += 1
    return count


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_key(text: str) -> str:
    value = clean_text(text).lower()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return value


def parse_bool(value: Any) -> bool | None:
    text = clean_text(value).lower()
    if text in {"true", "yes", "1"}:
        return True
    if text in {"false", "no", "0"}:
        return False
    return None


def parse_int(value: Any) -> int | None:
    text = clean_text(value)
    if not text:
        return None
    match = re.search(r"-?\d+", text.replace(",", ""))
    if not match:
        return None
    try:
        return int(match.group(0))
    except ValueError:
        return None


def parse_line_span(value: Any) -> tuple[int | None, int | None, str]:
    text = clean_text(value)
    if not text:
        return None, None, ""
    match = re.search(r"(?P<start>\d+)(?:\s*[-:]\s*(?P<end>\d+))?", text)
    if not match:
        return None, None, text
    start = int(match.group("start"))
    end = int(match.group("end")) if match.group("end") else start
    return start, end, text


def ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def split_evidence_paths(value: Any) -> list[str]:
    if isinstance(value, list):
        return [clean_text(item) for item in value if clean_text(item)]
    text = clean_text(value)
    if not text:
        return []
    parts = re.split(r"\s*\|\s*|\s*;\s*", text)
    return [clean_text(part) for part in parts if clean_text(part)]


def stable_hash(parts: Iterable[Any]) -> str:
    payload = "||".join(clean_text(part) for part in parts)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def protocol_slug(text: str) -> str:
    cleaned = clean_text(text).lower()
    cleaned = cleaned.replace("&", " and ")
    cleaned = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    return cleaned


def protocol_family(text: str) -> str:
    value = clean_text(text)
    if not value:
        return ""
    value = re.sub(r"\b(v\d+|finance|protocol)\b", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\s+", " ", value).strip(" -")
    return value or clean_text(text)


def infer_protocol_from_path(file_path: str) -> str:
    text = clean_text(file_path)
    if not text:
        return ""
    parts = Path(text).parts
    for idx, part in enumerate(parts):
        if part == "contracts" and idx + 1 < len(parts):
            return parts[idx + 1].replace("-", " ").title()
    stem = Path(text).stem
    stem = re.sub(r"(Replay|Test|Template)$", "", stem, flags=re.IGNORECASE)
    return stem


def parse_markdown_table_findings(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    findings: list[dict[str, Any]] = []
    heading_context = ""
    table_headers: list[str] = []
    in_table = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            heading_context = re.sub(r"^#+\s*", "", stripped).strip()
        if "|" in stripped:
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if len(cells) >= 3 and not in_table:
                lowered = [normalize_key(cell) for cell in cells]
                if any("severity" == cell for cell in lowered) and any("finding" in cell or "issue" in cell for cell in lowered):
                    table_headers = lowered
                    in_table = True
                    continue
            if in_table and re.fullmatch(r"[\s|:-]+", stripped):
                continue
            if in_table and table_headers:
                row_cells = [cell.strip() for cell in stripped.strip("|").split("|")]
                if len(row_cells) == len(table_headers):
                    row = {table_headers[i]: row_cells[i] for i in range(len(table_headers))}
                    findings.append(
                        {
                            "title": clean_text(row.get("finding") or row.get("issue") or row.get("title")),
                            "severity": clean_text(row.get("severity")),
                            "description": clean_text(row.get("description") or row.get("details")),
                            "heading": heading_context,
                        }
                    )
                else:
                    in_table = False
                    table_headers = []
        elif in_table:
            in_table = False
            table_headers = []
    return [item for item in findings if item["title"]]


def parse_incident_markdown(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    data: dict[str, Any] = {
        "title": "",
        "incident_id": "",
        "event_date": "",
        "protocol": "",
        "attack_family": "",
        "loss_usd": "",
        "description": "",
        "fork_block": None,
        "reference_url": "",
        "needed_contracts": "",
    }
    first_heading = re.search(r"^#\s+(.*)$", text, flags=re.MULTILINE)
    if first_heading:
        data["title"] = clean_text(first_heading.group(1))
    for bullet_key, target_key in [
        ("Incident ID", "incident_id"),
        ("Date", "event_date"),
        ("Attack Family", "attack_family"),
        ("Estimated Loss", "loss_usd"),
        ("Reference URL", "reference_url"),
        ("Needed Contracts/Addresses", "needed_contracts"),
        ("Fork Block Number", "fork_block"),
    ]:
        match = re.search(rf"-\s*{re.escape(bullet_key)}:\s*`?([^`\n]+)`?", text)
        if match:
            data[target_key] = clean_text(match.group(1))
    match = re.search(r"## Source Description\s+(.*?)(?:\n## |\Z)", text, flags=re.S)
    if match:
        data["description"] = clean_text(match.group(1))
    title = data["title"].replace("Incident Card -", "").strip()
    data["protocol"] = title
    block = parse_int(data["fork_block"])
    data["fork_block"] = block
    return data


def select_existing(paths: Iterable[Path]) -> list[Path]:
    return [path for path in paths if path.exists()]


class InventoryBuilder:
    REQUIRED_FIELDS = [
        "record_id",
        "artifact_id",
        "source_id",
        "source_type",
        "source_path",
        "source_provenance",
        "protocol",
        "protocol_slug",
        "analyzer_category",
        "severity",
        "title",
        "location_file",
        "evidence_pointers",
    ]

    def __init__(self, task_dir: Path) -> None:
        self.task_dir = task_dir
        self.project_root = task_dir.resolve().parents[3]
        self.scanner_root = Path("/home/biostar/work/projects/blockchain-security")
        self.ara_root = Path("/home/biostar/work/projects/auto-research-agent/projects/blockchain-local-alerts-ara-20260514")
        self.pilot_root = Path("/home/biostar/work/projects/auto-research-agent/projects/blockchain-security-pilot")
        self.outputs = {
            "normalized_findings": self.task_dir / "normalized_findings.jsonl",
            "inventory_diagnostics": self.task_dir / "inventory_diagnostics.json",
            "anchor_candidates": self.task_dir / "anchor_candidates.jsonl",
            "results": self.task_dir / "results.json",
            "research_seed": self.task_dir / "research_seed.json",
        }
        self.protocol_by_slug: dict[str, dict[str, str]] = {}
        self.incident_by_id: dict[str, dict[str, str]] = {}
        self.incident_by_target_slug: dict[str, dict[str, str]] = {}
        self.primary_sources_used: list[str] = []
        self.fallback_sources_used: list[str] = []
        self.source_counts: Counter[str] = Counter()
        self.missing_field_counts: Counter[str] = Counter()
        self.provenance_broken_ids: list[str] = []
        self.records: list[dict[str, Any]] = []
        self.anchor_rows: list[dict[str, Any]] = []
        self.research_seed: dict[str, Any] | None = None

    def run(self) -> None:
        safe_print("Building protocol and incident lookup tables...")
        self.load_reference_tables()
        safe_print("Attempting primary normalized inventory build...")
        primary_records = self.build_primary_inventory()
        fallback_used = False
        if not primary_records:
            safe_print("Primary inventory path was empty; reconstructing from fallback artifacts...")
            fallback_used = True
            primary_records = self.build_fallback_inventory()
        if not primary_records:
            raise RuntimeError("Inventory build failed: no normalized records produced from primary or fallback sources.")
        self.records = self.deduplicate_and_sort(primary_records)
        self.validate_inventory(self.records)
        self.anchor_rows = self.extract_anchor_candidates(self.records)
        self.maybe_create_research_seed(self.records, fallback_used)
        safe_print("Writing outputs...")
        normalized_count = write_jsonl(self.outputs["normalized_findings"], self.records)
        anchor_count = write_jsonl(self.outputs["anchor_candidates"], self.anchor_rows)
        diagnostics = self.build_diagnostics(normalized_count, anchor_count, fallback_used)
        write_json(self.outputs["inventory_diagnostics"], diagnostics)
        results = self.build_results(normalized_count, anchor_count, diagnostics, fallback_used)
        write_json(self.outputs["results"], results)
        if self.research_seed:
            write_json(self.outputs["research_seed"], self.research_seed)
        safe_print(f"Normalized records: {normalized_count}")
        safe_print(f"Anchor candidates: {anchor_count}")

    def load_reference_tables(self) -> None:
        protocol_rows = read_csv_rows(self.scanner_root / "data/processed/protocols_normalized_latest.csv")
        for row in protocol_rows:
            slug = clean_text(row.get("slug"))
            if slug:
                self.protocol_by_slug[slug] = row
        incident_files = [
            self.scanner_root / "data/processed/incidents_normalized_latest.csv",
            self.scanner_root / "data/processed/phase2_batch1_incidents.csv",
        ]
        for incident_path in select_existing(incident_files):
            for row in read_csv_rows(incident_path):
                incident_id = clean_text(row.get("incident_id"))
                target_slug = protocol_slug(row.get("target", ""))
                if incident_id and incident_id not in self.incident_by_id:
                    self.incident_by_id[incident_id] = row
                if target_slug and target_slug not in self.incident_by_target_slug:
                    self.incident_by_target_slug[target_slug] = row

    def build_primary_inventory(self) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        scanner_json = self.scanner_root / "data/processed/scanner_findings_latest.json"
        replay_json = self.scanner_root / "data/processed/replay_results.json"
        prior_inventory = self.ara_root / "exp/task_01/normalized_findings.json"
        if scanner_json.exists():
            data = read_json(scanner_json)
            for finding in ensure_list(data.get("findings") if isinstance(data, dict) else data):
                records.append(self.normalize_scanner_finding(finding, scanner_json))
            self.primary_sources_used.append(str(scanner_json))
        if replay_json.exists():
            for replay in ensure_list(read_json(replay_json)):
                records.append(self.normalize_replay_result(replay, replay_json))
            self.primary_sources_used.append(str(replay_json))
        if prior_inventory.exists():
            prior_rows = ensure_list(read_json(prior_inventory))
            for finding in prior_rows:
                if isinstance(finding, dict):
                    normalized = self.normalize_prior_record(finding, prior_inventory)
                    if normalized:
                        records.append(normalized)
            self.primary_sources_used.append(str(prior_inventory))
        return [record for record in records if record]

    def build_fallback_inventory(self) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        finding_corpus = self.pilot_root / "exp/revrun_20260513_115409_r01_task_01/finding_corpus.csv"
        evidence_master = self.pilot_root / "exp/revrun_20260513_115409_r02_task_01/evidence_group_master.csv"
        validated_findings = self.pilot_root / "exp/revrun_20260513_073813_r01_task_01/validated_findings.csv"
        replay_matrix = self.pilot_root / "exp/revrun_20260513_115409_r01_task_01/replay_candidate_matrix.csv"
        sample_manifest = self.pilot_root / "exp/revrun_20260513_115409_r01_task_01/sample_case_manifest.json"
        replay_results = self.pilot_root / "exp/revrun_20260513_152704_r01_task_01/replay_results.json"
        for path in [finding_corpus, evidence_master, validated_findings, replay_matrix, sample_manifest, replay_results]:
            if path.exists():
                self.fallback_sources_used.append(str(path))
        if finding_corpus.exists():
            for row in read_csv_rows(finding_corpus):
                records.append(self.normalize_finding_corpus_row(row, finding_corpus))
        if evidence_master.exists():
            for row in read_csv_rows(evidence_master):
                records.append(self.normalize_evidence_group_row(row, evidence_master))
        if validated_findings.exists():
            for row in read_csv_rows(validated_findings):
                records.append(self.normalize_validated_finding(row, validated_findings))
        if replay_matrix.exists():
            for row in read_csv_rows(replay_matrix):
                records.append(self.normalize_replay_candidate_row(row, replay_matrix))
        if sample_manifest.exists():
            manifest = read_json(sample_manifest)
            for row in ensure_list(manifest.get("cases") if isinstance(manifest, dict) else []):
                records.append(self.normalize_sample_case(row, sample_manifest))
        if replay_results.exists():
            for replay in ensure_list(read_json(replay_results)):
                records.append(self.normalize_replay_result(replay, replay_results))
        for report_path in sorted((self.scanner_root / "reports").glob("*.md"))[:12]:
            for row in parse_markdown_table_findings(report_path):
                records.append(self.normalize_markdown_finding(row, report_path))
        for incident_path in sorted((self.scanner_root / "reports/events").glob("*.md")):
            if incident_path.name == "INDEX.md":
                continue
            records.append(self.normalize_incident_card(parse_incident_markdown(incident_path), incident_path))
        return [record for record in records if record]

    def base_record(self, *, source_path: Path, source_type: str, source_id: str, artifact_id: str) -> dict[str, Any]:
        return {
            "record_id": "",
            "artifact_id": artifact_id,
            "source_id": source_id,
            "source_type": source_type,
            "source_path": str(source_path),
            "source_provenance": source_type,
            "protocol": "",
            "protocol_slug": "",
            "protocol_family": "",
            "incident_id": "",
            "analyzer": "",
            "analyzer_category": "",
            "severity": "",
            "title": "",
            "description": "",
            "recommendation": "",
            "location_file": "",
            "location_line": None,
            "location_end_line": None,
            "location_span": "",
            "function_name": "",
            "status": "",
            "validation_status": "",
            "validation_tier": "",
            "replay_candidate": None,
            "replay_status": "",
            "evidence_pointers": [],
            "reference_urls": [],
            "code_snippet": "",
            "chain": "",
            "fork_block": None,
            "metadata": {},
        }

    def finalize_record(self, record: dict[str, Any]) -> dict[str, Any]:
        protocol = clean_text(record.get("protocol"))
        if not protocol:
            protocol = infer_protocol_from_path(record.get("location_file", ""))
        record["protocol"] = protocol
        record["protocol_slug"] = clean_text(record.get("protocol_slug")) or protocol_slug(protocol)
        record["protocol_family"] = clean_text(record.get("protocol_family")) or protocol_family(protocol)
        record["analyzer_category"] = clean_text(record.get("analyzer_category"))
        record["severity"] = clean_text(record.get("severity"))
        record["title"] = clean_text(record.get("title"))
        record["description"] = clean_text(record.get("description"))
        record["recommendation"] = clean_text(record.get("recommendation"))
        record["location_file"] = clean_text(record.get("location_file"))
        line_start, line_end, span_text = parse_line_span(record.get("location_span") or record.get("location_line"))
        record["location_line"] = line_start if record.get("location_line") in {None, ""} else parse_int(record.get("location_line"))
        record["location_end_line"] = line_end if record.get("location_end_line") in {None, ""} else parse_int(record.get("location_end_line"))
        record["location_span"] = span_text or (
            f"{record['location_line']}-{record['location_end_line']}"
            if record.get("location_line") and record.get("location_end_line") and record["location_line"] != record["location_end_line"]
            else (str(record["location_line"]) if record.get("location_line") else "")
        )
        evidence = []
        for pointer in ensure_list(record.get("evidence_pointers")):
            if isinstance(pointer, dict):
                path_value = clean_text(pointer.get("path"))
                label = clean_text(pointer.get("label")) or Path(path_value).name
                if path_value or label:
                    evidence.append({"path": path_value, "label": label})
            else:
                text = clean_text(pointer)
                if text:
                    evidence.append({"path": text, "label": Path(text).name})
        deduped_evidence = []
        seen = set()
        for item in evidence:
            key = (item.get("path", ""), item.get("label", ""))
            if key not in seen:
                deduped_evidence.append(item)
                seen.add(key)
        record["evidence_pointers"] = deduped_evidence
        record["reference_urls"] = [clean_text(url) for url in ensure_list(record.get("reference_urls")) if clean_text(url)]
        lookup = self.protocol_by_slug.get(record["protocol_slug"], {})
        if lookup:
            record["metadata"].setdefault("protocol_category", clean_text(lookup.get("category")))
            record["metadata"].setdefault("protocol_primary_chain", clean_text(lookup.get("primary_chain")))
            record["metadata"].setdefault("protocol_tvl", clean_text(lookup.get("tvl")))
        incident = None
        if clean_text(record.get("incident_id")):
            incident = self.incident_by_id.get(clean_text(record.get("incident_id")))
        if not incident and record["protocol_slug"]:
            incident = self.incident_by_target_slug.get(record["protocol_slug"])
        if incident:
            record["incident_id"] = clean_text(record.get("incident_id")) or clean_text(incident.get("incident_id"))
            record["metadata"].setdefault("incident_event_date", clean_text(incident.get("event_date")))
            record["metadata"].setdefault("incident_attack_family", clean_text(incident.get("attack_family")))
            record["metadata"].setdefault("incident_loss_usd", clean_text(incident.get("loss_usd")))
            ref = clean_text(incident.get("reference_url"))
            if ref and ref not in record["reference_urls"]:
                record["reference_urls"].append(ref)
        record["record_id"] = stable_hash(
            [
                record["artifact_id"],
                record["source_id"],
                record["protocol_slug"],
                record["title"],
                record["location_file"],
                record.get("location_span", ""),
                record["severity"],
            ]
        )
        return record

    def normalize_scanner_finding(self, row: dict[str, Any], source_path: Path) -> dict[str, Any]:
        source_id = stable_hash([source_path, row.get("file"), row.get("line"), row.get("title")])
        artifact_id = stable_hash(["scanner", row.get("file"), row.get("line"), row.get("title")])
        record = self.base_record(source_path=source_path, source_type="scanner_summary_json", source_id=source_id, artifact_id=artifact_id)
        record.update(
            {
                "protocol": infer_protocol_from_path(row.get("file", "")),
                "analyzer": clean_text(row.get("analyzer")),
                "analyzer_category": clean_text(row.get("category")),
                "severity": clean_text(row.get("severity")),
                "title": clean_text(row.get("title")),
                "description": clean_text(row.get("description")),
                "recommendation": clean_text(row.get("recommendation")),
                "location_file": clean_text(row.get("file")),
                "location_line": parse_int(row.get("line")),
                "location_span": clean_text(row.get("line")),
                "code_snippet": clean_text(row.get("code_snippet")),
                "evidence_pointers": [{"path": str(source_path), "label": source_path.name}],
            }
        )
        self.source_counts["scanner_summary_json"] += 1
        return self.finalize_record(record)

    def normalize_replay_result(self, row: dict[str, Any], source_path: Path) -> dict[str, Any]:
        source_id = stable_hash([source_path, row.get("slug"), row.get("replay_test"), row.get("status")])
        artifact_id = stable_hash(["replay", row.get("slug"), row.get("replay_test")])
        record = self.base_record(source_path=source_path, source_type="artifact_level_replay_output", source_id=source_id, artifact_id=artifact_id)
        title = f"Replay status for {clean_text(row.get('incident') or row.get('slug'))}"
        log_path = clean_text(row.get("log_path"))
        evidence = [{"path": str(source_path), "label": source_path.name}]
        if log_path:
            evidence.append({"path": str(self.scanner_root / log_path), "label": Path(log_path).name})
        record.update(
            {
                "protocol": clean_text(row.get("incident")) or clean_text(row.get("slug")),
                "protocol_slug": clean_text(row.get("slug")),
                "analyzer": "replay_runner",
                "analyzer_category": "replay_verification",
                "severity": "historical_incident",
                "title": title,
                "description": clean_text(row.get("blocker")) or clean_text(row.get("command")),
                "location_file": clean_text(row.get("test_path")),
                "function_name": clean_text(row.get("replay_test")),
                "status": clean_text(row.get("metadata_status")),
                "replay_status": clean_text(row.get("status")),
                "replay_candidate": True,
                "chain": clean_text(row.get("chain")),
                "fork_block": parse_int(row.get("fork_block")),
                "evidence_pointers": evidence,
                "metadata": {
                    "verified": row.get("verified"),
                    "rpc_env": clean_text(row.get("rpc_env")),
                    "command": clean_text(row.get("command")),
                    "duration_seconds": row.get("duration_seconds"),
                    "returncode": row.get("returncode"),
                    "loss_usd": row.get("loss_usd"),
                },
            }
        )
        self.source_counts["artifact_level_replay_output"] += 1
        return self.finalize_record(record)

    def normalize_prior_record(self, row: dict[str, Any], source_path: Path) -> dict[str, Any] | None:
        if not row:
            return None
        source_id = stable_hash([source_path, row.get("record_id"), row.get("artifact_id"), row.get("title")])
        artifact_id = clean_text(row.get("artifact_id")) or stable_hash(["prior", row.get("record_id"), row.get("title")])
        record = self.base_record(source_path=source_path, source_type="prior_ara_inventory", source_id=source_id, artifact_id=artifact_id)
        record.update({key: row.get(key) for key in record.keys() if key in row})
        record["evidence_pointers"] = row.get("evidence_pointers") or [{"path": str(source_path), "label": source_path.name}]
        self.source_counts["prior_ara_inventory"] += 1
        return self.finalize_record(record)

    def normalize_finding_corpus_row(self, row: dict[str, str], source_path: Path) -> dict[str, Any]:
        source_id = stable_hash([source_path, row.get("finding_id"), row.get("title"), row.get("raw_location")])
        artifact_id = clean_text(row.get("canonical_finding_id")) or clean_text(row.get("finding_id")) or source_id
        record = self.base_record(source_path=source_path, source_type="pilot_finding_corpus", source_id=source_id, artifact_id=artifact_id)
        line_start, line_end, span_text = parse_line_span(row.get("line") or row.get("raw_location"))
        evidence_path = clean_text(row.get("evidence_path"))
        record.update(
            {
                "protocol": clean_text(row.get("protocol")),
                "protocol_family": clean_text(row.get("protocol_family")),
                "analyzer_category": clean_text(row.get("category") or row.get("normalized_issue_family")),
                "severity": clean_text(row.get("severity")),
                "title": clean_text(row.get("title")),
                "description": clean_text(row.get("description")),
                "location_file": clean_text(row.get("file")),
                "location_line": line_start,
                "location_end_line": line_end,
                "location_span": span_text,
                "status": clean_text(row.get("status")),
                "validation_status": clean_text(row.get("validation_status") or row.get("manual_validation_label")),
                "validation_tier": clean_text(row.get("validation_tier")),
                "replay_candidate": parse_bool(row.get("replay_candidate")),
                "metadata": {
                    "finding_id": clean_text(row.get("finding_id")),
                    "canonical_finding_id": clean_text(row.get("canonical_finding_id")),
                    "source_row_type": clean_text(row.get("source_type")),
                    "provenance_bucket": clean_text(row.get("provenance_bucket")),
                    "replay_anchor_type": clean_text(row.get("replay_anchor_type")),
                },
                "evidence_pointers": [
                    {"path": evidence_path, "label": clean_text(row.get("evidence_label")) or Path(evidence_path).name},
                    {"path": str(source_path), "label": source_path.name},
                ],
            }
        )
        self.source_counts["pilot_finding_corpus"] += 1
        return self.finalize_record(record)

    def normalize_evidence_group_row(self, row: dict[str, str], source_path: Path) -> dict[str, Any]:
        source_id = stable_hash([source_path, row.get("evidence_group_id"), row.get("candidate_id"), row.get("title")])
        artifact_id = clean_text(row.get("evidence_group_id")) or source_id
        record = self.base_record(source_path=source_path, source_type="pilot_evidence_group_master", source_id=source_id, artifact_id=artifact_id)
        evidence = [{"path": str(source_path), "label": source_path.name}]
        for evidence_path in split_evidence_paths(row.get("evidence_paths")):
            evidence.append({"path": evidence_path, "label": Path(evidence_path).name})
        record.update(
            {
                "protocol": clean_text(row.get("protocol")),
                "protocol_family": clean_text(row.get("protocol_family")),
                "incident_id": clean_text(row.get("incident_id")),
                "analyzer_category": clean_text(row.get("normalized_issue_family")),
                "severity": clean_text(row.get("severity")),
                "title": clean_text(row.get("title") or row.get("group_label")),
                "description": clean_text(row.get("provenance_note") or row.get("notes")),
                "location_file": clean_text(row.get("contract_file")),
                "location_line": parse_int(row.get("contract_line")),
                "location_span": clean_text(row.get("contract_line")),
                "validation_status": clean_text(row.get("validation_status") or row.get("manual_validation_label")),
                "validation_tier": clean_text(row.get("validation_tier")),
                "replay_candidate": parse_bool(row.get("replay_candidate")),
                "replay_status": clean_text(row.get("current_replay_status")),
                "reference_urls": [clean_text(row.get("failure_reason_placeholder"))],
                "evidence_pointers": evidence,
                "metadata": {
                    "candidate_type": clean_text(row.get("candidate_type")),
                    "group_origin": clean_text(row.get("group_origin")),
                    "finding_id": clean_text(row.get("finding_id")),
                    "canonical_finding_id": clean_text(row.get("canonical_finding_id")),
                    "incident_event_date": clean_text(row.get("incident_event_date")),
                    "incident_loss_usd": clean_text(row.get("incident_loss_usd")),
                    "required_block_number": clean_text(row.get("required_block_number")),
                    "required_transaction_hash": clean_text(row.get("required_transaction_hash")),
                    "required_contract_addresses": clean_text(row.get("required_contract_addresses")),
                    "required_rpc_env_var": clean_text(row.get("required_rpc_env_var")),
                    "test_scaffold_available": clean_text(row.get("test_scaffold_available")),
                    "replay_logic_available": clean_text(row.get("replay_logic_available")),
                    "fork_run_verified": clean_text(row.get("fork_run_verified")),
                },
            }
        )
        self.source_counts["pilot_evidence_group_master"] += 1
        return self.finalize_record(record)

    def normalize_validated_finding(self, row: dict[str, str], source_path: Path) -> dict[str, Any]:
        source_id = stable_hash([source_path, row.get("alert_id"), row.get("title"), row.get("file"), row.get("line")])
        artifact_id = clean_text(row.get("alert_id")) or source_id
        record = self.base_record(source_path=source_path, source_type="pilot_validated_findings", source_id=source_id, artifact_id=artifact_id)
        line_start, line_end, span_text = parse_line_span(row.get("line"))
        evidence_source = clean_text(row.get("evidence_source"))
        record.update(
            {
                "protocol": clean_text(row.get("protocol")),
                "analyzer_category": clean_text(row.get("category") or row.get("normalized_issue_family")),
                "severity": clean_text(row.get("severity")),
                "title": clean_text(row.get("title")),
                "location_file": clean_text(row.get("file")),
                "location_line": line_start,
                "location_end_line": line_end,
                "location_span": span_text,
                "validation_status": clean_text(row.get("validation_status") or row.get("manual_triage_label")),
                "validation_tier": clean_text(row.get("validation_tier")),
                "metadata": {
                    "alert_id": clean_text(row.get("alert_id")),
                    "normalized_issue_family": clean_text(row.get("normalized_issue_family")),
                    "provenance": clean_text(row.get("provenance")),
                },
                "evidence_pointers": [
                    {"path": str(source_path), "label": source_path.name},
                    {"path": evidence_source, "label": Path(evidence_source).name if evidence_source else ""},
                ],
            }
        )
        self.source_counts["pilot_validated_findings"] += 1
        return self.finalize_record(record)

    def normalize_replay_candidate_row(self, row: dict[str, str], source_path: Path) -> dict[str, Any]:
        source_id = stable_hash([source_path, row.get("candidate_id"), row.get("title"), row.get("contract_file"), row.get("contract_line")])
        artifact_id = clean_text(row.get("candidate_id")) or source_id
        record = self.base_record(source_path=source_path, source_type="pilot_replay_candidate_matrix", source_id=source_id, artifact_id=artifact_id)
        evidence = [{"path": str(source_path), "label": source_path.name}]
        for evidence_path in split_evidence_paths(row.get("evidence_paths")):
            evidence.append({"path": evidence_path, "label": Path(evidence_path).name})
        record.update(
            {
                "protocol": clean_text(row.get("protocol")),
                "analyzer_category": clean_text(row.get("normalized_issue_family")),
                "severity": clean_text(row.get("severity")),
                "title": clean_text(row.get("title")),
                "location_file": clean_text(row.get("contract_file")),
                "location_line": parse_int(row.get("contract_line")),
                "location_span": clean_text(row.get("contract_line")),
                "replay_candidate": True,
                "replay_status": clean_text(row.get("current_replay_status")),
                "evidence_pointers": evidence,
                "metadata": {
                    "candidate_type": clean_text(row.get("candidate_type")),
                    "finding_id": clean_text(row.get("finding_id")),
                    "source_artifact": clean_text(row.get("source_artifact")),
                    "required_block_number": clean_text(row.get("required_block_number")),
                    "required_transaction_hash": clean_text(row.get("required_transaction_hash")),
                    "required_contract_addresses": clean_text(row.get("required_contract_addresses")),
                    "required_external_dependencies": clean_text(row.get("required_external_dependencies")),
                    "required_rpc_env_var": clean_text(row.get("required_rpc_env_var")),
                    "rpc_config_present_in_local_shell": clean_text(row.get("rpc_config_present_in_local_shell")),
                    "test_scaffold_available": clean_text(row.get("test_scaffold_available")),
                    "replay_logic_available": clean_text(row.get("replay_logic_available")),
                    "fork_run_verified": clean_text(row.get("fork_run_verified")),
                    "provenance_note": clean_text(row.get("provenance_note")),
                },
            }
        )
        self.source_counts["pilot_replay_candidate_matrix"] += 1
        return self.finalize_record(record)

    def normalize_sample_case(self, row: dict[str, Any], source_path: Path) -> dict[str, Any]:
        source_id = stable_hash([source_path, row.get("finding_id"), row.get("title"), row.get("file"), row.get("line")])
        artifact_id = clean_text(row.get("finding_id")) or source_id
        record = self.base_record(source_path=source_path, source_type="pilot_sample_case_manifest", source_id=source_id, artifact_id=artifact_id)
        line_start, line_end, span_text = parse_line_span(row.get("line"))
        evidence = [{"path": str(source_path), "label": source_path.name}]
        for evidence_path in ensure_list(row.get("evidence_paths")):
            path_text = clean_text(evidence_path)
            if path_text:
                evidence.append({"path": path_text, "label": Path(path_text).name})
        record.update(
            {
                "protocol": clean_text(row.get("protocol")),
                "analyzer_category": clean_text(row.get("normalized_issue_family")),
                "severity": clean_text(row.get("severity")),
                "title": clean_text(row.get("title")),
                "location_file": clean_text(row.get("file")),
                "location_line": line_start,
                "location_end_line": line_end,
                "location_span": span_text,
                "validation_status": clean_text(row.get("validation_status") or row.get("manual_triage_label")),
                "validation_tier": clean_text(row.get("validation_tier")),
                "replay_candidate": True,
                "evidence_pointers": evidence,
                "metadata": {
                    "finding_id": clean_text(row.get("finding_id")),
                    "evidence_source_label": clean_text(row.get("evidence_source_label")),
                    "sample_order": row.get("sample_order"),
                    "provenance": clean_text(row.get("provenance")),
                },
            }
        )
        self.source_counts["pilot_sample_case_manifest"] += 1
        return self.finalize_record(record)

    def normalize_markdown_finding(self, row: dict[str, Any], source_path: Path) -> dict[str, Any]:
        source_id = stable_hash([source_path, row.get("title"), row.get("severity"), row.get("heading")])
        artifact_id = stable_hash(["markdown", source_path.name, row.get("title")])
        record = self.base_record(source_path=source_path, source_type="markdown_audit_report", source_id=source_id, artifact_id=artifact_id)
        protocol = re.sub(r"^\d+_", "", source_path.stem)
        record.update(
            {
                "protocol": protocol.replace("_audit", "").replace("_", " ").title(),
                "analyzer_category": clean_text(row.get("heading")),
                "severity": clean_text(row.get("severity")),
                "title": clean_text(row.get("title")),
                "description": clean_text(row.get("description")),
                "evidence_pointers": [{"path": str(source_path), "label": source_path.name}],
            }
        )
        self.source_counts["markdown_audit_report"] += 1
        return self.finalize_record(record)

    def normalize_incident_card(self, row: dict[str, Any], source_path: Path) -> dict[str, Any]:
        source_id = clean_text(row.get("incident_id")) or stable_hash([source_path, row.get("title")])
        artifact_id = source_id
        record = self.base_record(source_path=source_path, source_type="markdown_incident_card", source_id=source_id, artifact_id=artifact_id)
        record.update(
            {
                "protocol": clean_text(row.get("protocol")),
                "incident_id": clean_text(row.get("incident_id")),
                "analyzer_category": clean_text(row.get("attack_family")),
                "severity": "historical_incident",
                "title": clean_text(row.get("title") or row.get("protocol")),
                "description": clean_text(row.get("description")),
                "replay_candidate": True,
                "chain": "ethereum",
                "fork_block": row.get("fork_block"),
                "reference_urls": [clean_text(row.get("reference_url"))],
                "evidence_pointers": [{"path": str(source_path), "label": source_path.name}],
                "metadata": {
                    "loss_usd": clean_text(row.get("loss_usd")),
                    "needed_contracts": clean_text(row.get("needed_contracts")),
                    "event_date": clean_text(row.get("event_date")),
                },
            }
        )
        self.source_counts["markdown_incident_card"] += 1
        return self.finalize_record(record)

    def deduplicate_and_sort(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_record_id: dict[str, dict[str, Any]] = {}
        for record in records:
            existing = by_record_id.get(record["record_id"])
            if existing is None:
                by_record_id[record["record_id"]] = record
                continue
            merged = dict(existing)
            merged["evidence_pointers"] = self.merge_evidence(existing.get("evidence_pointers", []), record.get("evidence_pointers", []))
            for key in ["description", "recommendation", "validation_status", "validation_tier", "location_file", "location_span"]:
                if not clean_text(merged.get(key)) and clean_text(record.get(key)):
                    merged[key] = record[key]
            if clean_text(record.get("source_type")) and clean_text(record.get("source_type")) < clean_text(merged.get("source_type")):
                merged["source_type"] = record["source_type"]
                merged["source_provenance"] = record["source_provenance"]
                merged["source_path"] = record["source_path"]
                merged["source_id"] = record["source_id"]
            merged["reference_urls"] = sorted(set(existing.get("reference_urls", []) + record.get("reference_urls", [])))
            merged_meta = dict(existing.get("metadata", {}))
            merged_meta.update({k: v for k, v in record.get("metadata", {}).items() if clean_text(v) or isinstance(v, (int, float, bool))})
            merged["metadata"] = merged_meta
            by_record_id[record["record_id"]] = merged
        ordered = sorted(
            by_record_id.values(),
            key=lambda row: (
                clean_text(row.get("protocol_slug")),
                clean_text(row.get("severity")),
                clean_text(row.get("title")),
                clean_text(row.get("location_file")),
                row.get("location_line") or -1,
                clean_text(row.get("source_type")),
                clean_text(row.get("artifact_id")),
            ),
        )
        return ordered

    def merge_evidence(self, left: list[dict[str, Any]], right: list[dict[str, Any]]) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for item in left + right:
            path_value = clean_text(item.get("path"))
            label = clean_text(item.get("label"))
            key = (path_value, label)
            if key not in seen and (path_value or label):
                merged.append({"path": path_value, "label": label})
                seen.add(key)
        return merged

    def validate_inventory(self, records: list[dict[str, Any]]) -> None:
        if not records:
            raise RuntimeError("Inventory validation failed: inventory is empty.")
        for record in records:
            for field in self.REQUIRED_FIELDS:
                value = record.get(field)
                if field == "evidence_pointers":
                    if not value:
                        self.missing_field_counts[field] += 1
                elif not clean_text(value):
                    self.missing_field_counts[field] += 1
            provenance_ok = bool(clean_text(record.get("source_id"))) and bool(clean_text(record.get("artifact_id"))) and bool(record.get("evidence_pointers"))
            if not provenance_ok:
                self.provenance_broken_ids.append(record["record_id"])
        if not records:
            raise RuntimeError("Inventory validation failed: no records after normalization.")
        if self.provenance_broken_ids:
            preview = ", ".join(self.provenance_broken_ids[:5])
            raise RuntimeError(f"Inventory validation failed: provenance broken for {len(self.provenance_broken_ids)} records. Examples: {preview}")
        if not any(record.get("source_provenance") for record in records):
            raise RuntimeError("Inventory validation failed: provenance coverage is zero.")

    def extract_anchor_candidates(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        anchors: list[dict[str, Any]] = []
        seen: set[str] = set()
        for record in records:
            has_anchor = any(
                [
                    clean_text(record.get("location_file")),
                    clean_text(record.get("function_name")),
                    record.get("location_line") is not None,
                    record.get("fork_block") is not None,
                    clean_text(record.get("incident_id")),
                ]
            )
            if not has_anchor:
                continue
            anchor = {
                "anchor_id": stable_hash(
                    [
                        record["record_id"],
                        record.get("location_file"),
                        record.get("location_span"),
                        record.get("function_name"),
                        record.get("incident_id"),
                        record.get("fork_block"),
                    ]
                ),
                "record_id": record["record_id"],
                "artifact_id": record["artifact_id"],
                "protocol": record["protocol"],
                "protocol_slug": record["protocol_slug"],
                "title": record["title"],
                "severity": record["severity"],
                "anchor_type": self.infer_anchor_type(record),
                "location_file": record.get("location_file"),
                "location_line": record.get("location_line"),
                "location_end_line": record.get("location_end_line"),
                "location_span": record.get("location_span"),
                "function_name": record.get("function_name"),
                "incident_id": record.get("incident_id"),
                "fork_block": record.get("fork_block"),
                "replay_status": record.get("replay_status"),
                "source_path": record.get("source_path"),
                "evidence_pointers": record.get("evidence_pointers"),
            }
            if anchor["anchor_id"] not in seen:
                anchors.append(anchor)
                seen.add(anchor["anchor_id"])
        anchors.sort(key=lambda row: (row["protocol_slug"], row["anchor_type"], row["title"], row.get("location_file") or "", row.get("location_line") or -1))
        return anchors

    def infer_anchor_type(self, record: dict[str, Any]) -> str:
        if record.get("fork_block") is not None or clean_text(record.get("incident_id")):
            return "incident_replay_anchor"
        if clean_text(record.get("function_name")):
            return "function_anchor"
        if clean_text(record.get("location_file")) and record.get("location_line") is not None:
            return "contract_location"
        if clean_text(record.get("location_file")):
            return "file_anchor"
        return "artifact_anchor"

    def maybe_create_research_seed(self, records: list[dict[str, Any]], fallback_used: bool) -> None:
        by_type = Counter(record["source_type"] for record in records)
        primary_count = sum(by_type[source] for source in ["scanner_summary_json", "artifact_level_replay_output", "prior_ara_inventory"])
        fallback_count = len(records) - primary_count
        if fallback_used and fallback_count > 0:
            self.research_seed = {
                "title": "Primary normalized inventory collapsed while artifact-level reconstruction remained viable",
                "summary": "The direct normalized path contributed no usable findings in this task context, but fallback reconstruction from pilot corpora, replay artifacts, and markdown evidence produced a non-empty provenance-preserving inventory.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "primary_record_count": primary_count,
                    "fallback_record_count": fallback_count,
                    "primary_sources": self.primary_sources_used,
                    "fallback_sources": self.fallback_sources_used,
                },
                "follow_up_questions": [
                    "Why did the earlier normalized ARA task output remain empty despite local scanner and pilot evidence being available?",
                    "Should future pipelines treat artifact-level evidence reconstruction as the default first-class path rather than only a recovery branch?",
                ],
                "tags": ["inventory", "provenance", "fallback", "artifact-reconstruction", "blockchain-security"],
                "confidence": 0.95,
                "evidence_paths": self.primary_sources_used + self.fallback_sources_used,
            }

    def build_diagnostics(self, normalized_count: int, anchor_count: int, fallback_used: bool) -> dict[str, Any]:
        null_or_missing = {field: self.missing_field_counts.get(field, 0) for field in self.REQUIRED_FIELDS}
        return {
            "generated_at": utc_now(),
            "task_dir": str(self.task_dir),
            "project_root": str(self.project_root),
            "record_count": normalized_count,
            "anchor_candidate_count": anchor_count,
            "fallback_used": fallback_used,
            "primary_sources_used": self.primary_sources_used,
            "fallback_sources_used": self.fallback_sources_used,
            "source_type_counts": dict(sorted(self.source_counts.items())),
            "required_field_missing_counts": null_or_missing,
            "provenance_coverage": {
                "records_with_source_id": sum(1 for row in self.records if clean_text(row.get("source_id"))),
                "records_with_artifact_id": sum(1 for row in self.records if clean_text(row.get("artifact_id"))),
                "records_with_evidence_pointers": sum(1 for row in self.records if row.get("evidence_pointers")),
                "records_with_reference_urls": sum(1 for row in self.records if row.get("reference_urls")),
                "broken_record_ids": self.provenance_broken_ids,
            },
            "protocol_counts": dict(sorted(Counter(row["protocol_slug"] for row in self.records if row["protocol_slug"]).items())),
            "severity_counts": dict(sorted(Counter(row["severity"] for row in self.records if row["severity"]).items())),
        }

    def build_results(self, normalized_count: int, anchor_count: int, diagnostics: dict[str, Any], fallback_used: bool) -> dict[str, Any]:
        results: dict[str, Any] = {
            "status": "success",
            "generated_at": diagnostics["generated_at"],
            "task_dir": str(self.task_dir),
            "outputs": {key: str(path) for key, path in self.outputs.items() if path.exists() or key != "research_seed"},
            "metrics": {
                "normalized_record_count": normalized_count,
                "anchor_candidate_count": anchor_count,
                "unique_protocol_count": len({row["protocol_slug"] for row in self.records if row["protocol_slug"]}),
                "fallback_used": fallback_used,
                "source_type_count": len(self.source_counts),
                "provenance_broken_count": len(self.provenance_broken_ids),
            },
            "diagnostics_path": str(self.outputs["inventory_diagnostics"]),
            "normalized_findings_path": str(self.outputs["normalized_findings"]),
            "anchor_candidates_path": str(self.outputs["anchor_candidates"]),
        }
        if self.research_seed:
            results["research_seed"] = self.research_seed
        return results


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    os.chdir(task_dir)
    builder = InventoryBuilder(task_dir)
    try:
        builder.run()
        return 0
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        error_results = {
            "status": "failure",
            "generated_at": utc_now(),
            "task_dir": str(task_dir),
            "error": str(exc),
        }
        write_json(task_dir / "results.json", error_results)
        return 1


if __name__ == "__main__":
    sys.exit(main())