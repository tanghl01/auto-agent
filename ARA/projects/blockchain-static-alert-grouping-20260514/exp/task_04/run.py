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

import json
import re
import sys
import traceback
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Failed to parse JSONL at {path}:{line_number}: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"Expected object at {path}:{line_number}, got {type(obj).__name__}")
            rows.append(obj)
    return rows


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def remove_if_exists(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except Exception:
        pass


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return " ".join(normalize_text(item) for item in value)
    if isinstance(value, dict):
        return " ".join(f"{k} {normalize_text(v)}" for k, v in value.items())
    return str(value)


def slugify(value: str) -> str:
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_")


def compact_protocol(value: str) -> str:
    return slugify(value).replace("_", "")


def find_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / "exp").exists() and (candidate / "projects").exists():
            return candidate
    return start.parents[3] if len(start.parents) >= 4 else start


def list_report_files(security_root: Path) -> List[Path]:
    report_dir = security_root / "reports"
    finding_dir = security_root / "findings"
    paths = []
    if finding_dir.exists():
        paths.extend(sorted(finding_dir.rglob("*.md")))
    if report_dir.exists():
        paths.extend(sorted(report_dir.rglob("*.md")))
    return paths


def split_sentences(text: str) -> List[str]:
    normalized = re.sub(r"\s+", " ", text)
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", normalized) if part.strip()]


def read_source_window(path_str: str, line_number: Any, radius: int = 3) -> Tuple[str, Optional[str]]:
    if not path_str:
        return "", None
    path = Path(path_str)
    if not path.exists() or not path.is_file():
        return "", None
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return "", None
    if not isinstance(line_number, int):
        try:
            line_number = int(line_number)
        except Exception:
            line_number = None
    if not line_number:
        return "\n".join(lines[: min(20, len(lines))]), f"{path}:1"
    start = max(1, line_number - radius)
    end = min(len(lines), line_number + radius)
    window = []
    for idx in range(start, end + 1):
        window.append(f"{idx}: {lines[idx - 1]}")
    return "\n".join(window), f"{path}:{line_number}"


class EvidenceIndex:
    def __init__(self, report_files: Sequence[Path]) -> None:
        self.entries: List[Dict[str, Any]] = []
        self.protocol_map: Dict[str, List[int]] = defaultdict(list)
        self._load(report_files)

    def _load(self, report_files: Sequence[Path]) -> None:
        for idx, path in enumerate(report_files):
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            entry = {
                "path": path,
                "path_str": str(path),
                "name": path.name.lower(),
                "text": text,
                "text_lower": text.lower(),
                "sentences": split_sentences(text),
            }
            self.entries.append(entry)
            name = path.name.lower()
            for proto in [
                "aave",
                "lido",
                "uniswap",
                "curve",
                "compound",
                "morpho",
                "balancer",
                "beanstalk",
                "bonqdao",
                "euler",
                "lendf",
                "cream",
                "mirror",
                "cetus",
                "uwu",
                "xtoken",
                "fei",
                "rari",
            ]:
                if proto in name:
                    self.protocol_map[proto].append(idx)

    def protocol_candidates(self, protocol: str) -> List[Dict[str, Any]]:
        key = compact_protocol(protocol)
        candidates: List[Dict[str, Any]] = []
        for token, indexes in self.protocol_map.items():
            if token in key or key in token:
                candidates.extend(self.entries[i] for i in indexes)
        if not candidates:
            candidates = self.entries
        deduped: List[Dict[str, Any]] = []
        seen = set()
        for item in candidates:
            if item["path_str"] in seen:
                continue
            deduped.append(item)
            seen.add(item["path_str"])
        return deduped

    def find_best(self, protocol: str, keywords: Sequence[str]) -> Optional[Dict[str, Any]]:
        keywords = [kw.lower() for kw in keywords if kw]
        best: Optional[Dict[str, Any]] = None
        best_score = -1
        for entry in self.protocol_candidates(protocol):
            score = sum(3 for kw in keywords if kw in entry["name"])
            score += sum(entry["text_lower"].count(kw) for kw in keywords)
            if score > best_score:
                best_score = score
                best = entry
        return best if best_score > 0 else None

    def snippet_for_keywords(self, protocol: str, keywords: Sequence[str]) -> Optional[Dict[str, str]]:
        entry = self.find_best(protocol, keywords)
        if not entry:
            return None
        lowered = [kw.lower() for kw in keywords if kw]
        best_sentence = None
        best_score = 0
        for sentence in entry["sentences"]:
            sentence_lower = sentence.lower()
            score = sum(1 for kw in lowered if kw in sentence_lower)
            if score > best_score:
                best_score = score
                best_sentence = sentence
            if lowered and score == len(lowered):
                return {"path": entry["path_str"], "snippet": sentence[:400]}
        for sentence in entry["sentences"]:
            sentence_lower = sentence.lower()
            if any(kw in sentence_lower for kw in lowered):
                return {"path": entry["path_str"], "snippet": sentence[:400]}
        if best_sentence and best_score > 0:
            return {"path": entry["path_str"], "snippet": best_sentence[:400]}
        return {"path": entry["path_str"], "snippet": entry["text"][:400].replace("\n", " ")}


@dataclass
class RuleMatch:
    family: str
    confidence: str
    rationale: str
    evidence_path: str
    evidence_snippet: str
    source_context_path: Optional[str]

    def to_ledger_entry(
        self,
        finding: Dict[str, Any],
        group_id: Optional[str],
        anchors: Dict[str, bool],
        source_context: str,
    ) -> Dict[str, Any]:
        return {
            "record_id": finding.get("record_id"),
            "group_id": group_id,
            "protocol": finding.get("protocol"),
            "analyzer": finding.get("analyzer"),
            "title": finding.get("title"),
            "rule_family": self.family,
            "confidence": self.confidence,
            "rationale": self.rationale,
            "evidence_pointer": {
                "path": self.evidence_path,
                "snippet": self.evidence_snippet,
            },
            "source_pointer": {
                "path": self.source_context_path or finding.get("location_file") or "",
                "line": finding.get("location_line"),
                "window": source_context,
            },
            "anchor_state": anchors,
        }


RULE_FAMILIES = [
    "public_erc20_entrypoint",
    "onlyPool_or_role_gate",
    "callback_duplicate",
    "interface_or_declaration_only",
    "pure_or_view_non_stateful",
    "constant_denominator",
    "explicit_zero_guard",
    "trusted_architecture_assumption",
]


def mk_keywords(*parts: str) -> List[str]:
    return [part for part in parts if part]


def match_public_erc20_entrypoint(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
) -> Optional[RuleMatch]:
    title = normalize_text(finding.get("title")).lower()
    description = normalize_text(finding.get("description")).lower()
    func = normalize_text(finding.get("function_name") or extract_backtick_identifier(title)).lower()
    if finding.get("analyzer") != "access-control":
        return None
    if func not in {"transfer", "transferfrom", "approve", "allowance"} and "erc20" not in description:
        return None
    proto = normalize_text(finding.get("protocol"))
    snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("false positive", "erc-20", func))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("intentionally public", func))
    if not snippet:
        return None
    return RuleMatch(
        family="public_erc20_entrypoint",
        confidence="high",
        rationale=f"Standard ERC-20 entrypoint `{func}` is intentionally public and was manually reclassified as a false positive.",
        evidence_path=snippet["path"],
        evidence_snippet=snippet["snippet"],
        source_context_path=finding.get("location_file"),
    )


def match_onlypool_or_role_gate(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
) -> Optional[RuleMatch]:
    if finding.get("analyzer") != "access-control":
        return None
    title = normalize_text(finding.get("title")).lower()
    if "unprotected sensitive function" not in title:
        return None
    source_lower = source_context.lower()
    has_role_guard = any(token in source_lower for token in ["onlypool", "onlybylocker", "onlyowner", "onlyadmin", "onlyrole", "nonreentrant"])
    if not has_role_guard:
        return None
    proto = normalize_text(finding.get("protocol"))
    func = extract_backtick_identifier(title) or normalize_text(finding.get("function_name"))
    keywords = mk_keywords("false positive", func, "onlypool" if "onlypool" in source_lower else "restricted")
    snippet = evidence_index.snippet_for_keywords(proto, keywords)
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords(func, "protected"))
    if not snippet:
        return None
    return RuleMatch(
        family="onlyPool_or_role_gate",
        confidence="high",
        rationale=f"Implementation is protected by an explicit role/modifier despite the scanner flag on `{func or 'function'}`.",
        evidence_path=snippet["path"],
        evidence_snippet=snippet["snippet"],
        source_context_path=finding.get("location_file"),
    )


def match_callback_duplicate(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
    group_size: int,
) -> Optional[RuleMatch]:
    if finding.get("analyzer") != "reentrancy":
        return None
    title = normalize_text(finding.get("title")).lower()
    description = normalize_text(finding.get("description")).lower()
    if "callback" not in title + " " + description and "cei violation" not in title + " " + description and "external call" not in description:
        return None
    if group_size < 4 or not group_id:
        return None
    proto = normalize_text(finding.get("protocol"))
    snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("duplicate", "callback", "false positive"))
    if not snippet:
        return None
    snippet_lower = snippet["snippet"].lower()
    if "duplicate" not in snippet_lower:
        return None
    return RuleMatch(
        family="callback_duplicate",
        confidence="medium",
        rationale="Shared callback surface was multiply flagged within the same grouped finding family and report text describes duplicate callback/CEI findings.",
        evidence_path=snippet["path"],
        evidence_snippet=snippet["snippet"],
        source_context_path=finding.get("location_file"),
    )


def match_interface_or_declaration_only(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
) -> Optional[RuleMatch]:
    combined = " ".join(
        [
            normalize_text(finding.get("title")),
            normalize_text(finding.get("description")),
            normalize_text(finding.get("code_snippet")),
            source_context,
        ]
    ).lower()
    if "interface " not in combined and "function body is empty" not in combined and "declaration" not in combined:
        return None
    proto = normalize_text(finding.get("protocol"))
    snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("interface", "false positive"))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("interface declaration"))
    if not snippet:
        return None
    return RuleMatch(
        family="interface_or_declaration_only",
        confidence="high",
        rationale="Finding targets an interface/declaration-only surface rather than executable implementation logic.",
        evidence_path=snippet["path"],
        evidence_snippet=snippet["snippet"],
        source_context_path=finding.get("location_file"),
    )


def match_pure_or_view_non_stateful(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
) -> Optional[RuleMatch]:
    if finding.get("analyzer") != "reentrancy":
        return None
    combined = " ".join(
        [
            normalize_text(finding.get("title")),
            normalize_text(finding.get("description")),
            source_context,
        ]
    ).lower()
    if "pure" not in combined and " view " not in f" {combined} " and "read-only reentrancy" not in combined:
        return None
    if "pure" not in source_context.lower() and "view" not in source_context.lower() and "read-only reentrancy" not in combined:
        return None
    proto = normalize_text(finding.get("protocol"))
    snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("false positive", "pure"))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("view functions", "stale data"))
    if not snippet:
        return None
    return RuleMatch(
        family="pure_or_view_non_stateful",
        confidence="medium",
        rationale="Flagged function is pure/view or explicitly described as read-only, limiting or eliminating stateful reentrancy impact in the local audit rationale.",
        evidence_path=snippet["path"],
        evidence_snippet=snippet["snippet"],
        source_context_path=finding.get("location_file"),
    )


def match_constant_denominator(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
) -> Optional[RuleMatch]:
    if finding.get("analyzer") not in {"arithmetic", "oracle-dependency"}:
        return None
    combined = " ".join(
        [
            normalize_text(finding.get("title")),
            normalize_text(finding.get("description")),
            source_context,
        ]
    ).lower()
    if not any(token in combined for token in ["1e6", "1e18", "basis_points", "expScale".lower(), "a_precision", "constant"]):
        return None
    proto = normalize_text(finding.get("protocol"))
    snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("false positive", "constant"))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("fee denominator"))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("cannot be zero"))
    if not snippet:
        return None
    return RuleMatch(
        family="constant_denominator",
        confidence="medium",
        rationale="Finding is tied to a constant denominator or fixed scaling factor explicitly documented in the audit rationale.",
        evidence_path=snippet["path"],
        evidence_snippet=snippet["snippet"],
        source_context_path=finding.get("location_file"),
    )


def match_explicit_zero_guard(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
) -> Optional[RuleMatch]:
    if finding.get("analyzer") != "arithmetic":
        return None
    combined = " ".join(
        [
            normalize_text(finding.get("title")),
            normalize_text(finding.get("description")),
            source_context,
        ]
    ).lower()
    if "division by zero" not in combined and "zero check" not in combined:
        return None
    has_guard = any(token in source_context.lower() for token in ["require(", "!= 0", "> 0", "== 0 ?", "? 0 :", "ternary"])
    if not has_guard:
        return None
    proto = normalize_text(finding.get("protocol"))
    snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("false positive", "explicitly checks for zero"))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("require(denominator > 0)"))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("ternary operator", "zero"))
    if not snippet:
        return None
    return RuleMatch(
        family="explicit_zero_guard",
        confidence="high",
        rationale="Local source context contains an explicit zero guard and the audit text calls out the scanner flag as a false positive.",
        evidence_path=snippet["path"],
        evidence_snippet=snippet["snippet"],
        source_context_path=finding.get("location_file"),
    )


def match_trusted_architecture_assumption(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
) -> Optional[RuleMatch]:
    if finding.get("analyzer") not in {"access-control", "reentrancy"}:
        return None
    combined = " ".join(
        [
            normalize_text(finding.get("title")),
            normalize_text(finding.get("description")),
            source_context,
        ]
    ).lower()
    if not any(token in combined for token in ["unprotected sensitive function", "callback", "reentrancy", "comptroller", "ctoken", "hook", "architecture"]):
        return None
    proto = normalize_text(finding.get("protocol"))
    snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("trust assumption", "false positive"))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("architectural pattern", "false positive"))
    if not snippet:
        snippet = evidence_index.snippet_for_keywords(proto, mk_keywords("deliberate design choice"))
    if not snippet:
        return None
    snippet_lower = snippet["snippet"].lower()
    if not any(token in snippet_lower for token in ["false positive", "deliberate design choice", "architectural pattern", "trust assumption"]):
        return None
    return RuleMatch(
        family="trusted_architecture_assumption",
        confidence="low",
        rationale="Scanner concern is bounded by an explicit architecture or trust assumption documented in the local audit.",
        evidence_path=snippet["path"],
        evidence_snippet=snippet["snippet"],
        source_context_path=finding.get("location_file"),
    )


def extract_backtick_identifier(text: str) -> str:
    match = re.search(r"`([^`]+)`", text or "")
    return match.group(1) if match else ""


def derive_group_indexes(assignments: Sequence[Dict[str, Any]], grouped: Dict[str, Any]) -> Tuple[Dict[str, str], Dict[str, Dict[str, Any]]]:
    row_to_group: Dict[str, str] = {}
    for row in assignments:
        row_id = normalize_text(row.get("row_id"))
        group_id = normalize_text(row.get("group_id"))
        if row_id and group_id:
            row_to_group[row_id] = group_id
    groups = grouped.get("groups", [])
    group_meta: Dict[str, Dict[str, Any]] = {}
    if isinstance(groups, list):
        for group in groups:
            if isinstance(group, dict) and group.get("group_id"):
                group_meta[group["group_id"]] = group
    return row_to_group, group_meta


def apply_rules(
    finding: Dict[str, Any],
    group_id: Optional[str],
    evidence_index: EvidenceIndex,
    source_context: str,
    group_size: int,
) -> Optional[RuleMatch]:
    for matcher in [
        match_interface_or_declaration_only,
        match_public_erc20_entrypoint,
        match_onlypool_or_role_gate,
        lambda f, g, e, s: match_pure_or_view_non_stateful(f, g, e, s),
        lambda f, g, e, s: match_explicit_zero_guard(f, g, e, s),
        lambda f, g, e, s: match_constant_denominator(f, g, e, s),
        lambda f, g, e, s: match_callback_duplicate(f, g, e, s, group_size),
    ]:
        match = matcher(finding, group_id, evidence_index, source_context)
        if match:
            return match
    return None


def main() -> int:
    here = Path(__file__).resolve().parent
    project_root = find_root(Path(__file__).resolve())
    security_root = Path("/home/biostar/work/projects/blockchain-security")
    normalized_path = here.parent / "task_01" / "normalized_findings.jsonl"
    assignments_path = here.parent / "task_03" / "evidence_group_assignments.jsonl"
    grouped_path = here.parent / "task_03" / "evidence_grouped_findings.json"

    results: Dict[str, Any] = {
        "status": "started",
        "script_path": str(Path(__file__).resolve()),
        "task_dir": str(here),
        "project_root": str(project_root),
        "security_root": str(security_root),
        "inputs": {
            "normalized_findings": str(normalized_path),
            "evidence_group_assignments": str(assignments_path),
            "evidence_grouped_findings": str(grouped_path),
        },
        "outputs": {},
        "metrics": {},
    }

    try:
        safe_print("Loading inputs...")
        normalized_rows = read_jsonl(normalized_path)
        assignments = read_jsonl(assignments_path)
        grouped = json.loads(grouped_path.read_text(encoding="utf-8"))
        report_files = list_report_files(security_root)
        evidence_index = EvidenceIndex(report_files)

        row_to_group, group_meta = derive_group_indexes(assignments, grouped if isinstance(grouped, dict) else {})
        assignment_keys = set(row_to_group.keys())

        group_sizes: Dict[str, int] = defaultdict(int)
        for row in assignments:
            group_id = normalize_text(row.get("group_id"))
            if group_id:
                group_sizes[group_id] += 1

        safe_print(f"Loaded {len(normalized_rows)} findings, {len(assignments)} group assignments, {len(report_files)} markdown evidence files.")

        ledger: List[Dict[str, Any]] = []
        retained: List[Dict[str, Any]] = []
        removed_ids = set()
        family_counts = Counter()
        protocol_family_counts: Dict[str, Counter] = defaultdict(Counter)

        for finding in normalized_rows:
            record_id = normalize_text(finding.get("record_id"))
            artifact_id = normalize_text(finding.get("artifact_id"))
            group_id = row_to_group.get(artifact_id)
            source_context, source_pointer = read_source_window(finding.get("location_file", ""), finding.get("location_line"))
            group_size = group_sizes.get(group_id or "", 1)
            anchors = {
                "has_group_assignment": artifact_id in assignment_keys,
                "has_group_id": bool(group_id),
                "report_backed_group": bool(group_meta.get(group_id or "", {}).get("report_backed")) if group_id else False,
                "has_local_evidence_pointer": bool(finding.get("evidence_pointers")),
            }
            match = apply_rules(finding, group_id, evidence_index, source_context, group_size)
            if match:
                removed_ids.add(record_id)
                family_counts[match.family] += 1
                protocol_family_counts[normalize_text(finding.get("protocol"))][match.family] += 1
                ledger.append(match.to_ledger_entry(finding, group_id, anchors, source_context))
                continue

            retained_finding = dict(finding)
            retained_finding["boundary_rule_group_id"] = group_id
            retained_finding["boundary_anchor_flags"] = anchors
            retained.append(retained_finding)

        if not retained:
            raise RuntimeError("Boundary filtering removed all findings; inventory must remain non-empty.")

        total = len(normalized_rows)
        removed = len(ledger)
        retained_count = len(retained)
        assigned_total = sum(1 for row in normalized_rows if normalize_text(row.get("artifact_id")) in assignment_keys)
        retained_assigned = sum(1 for row in retained if normalize_text(row.get("artifact_id")) in assignment_keys)
        retained_report_backed = sum(
            1
            for row in retained
            if row.get("boundary_rule_group_id") and bool(group_meta.get(row["boundary_rule_group_id"], {}).get("report_backed"))
        )
        removed_report_backed = sum(
            1
            for row in ledger
            if row.get("group_id") and bool(group_meta.get(row["group_id"], {}).get("report_backed"))
        )

        anchor_retention = {
            "input_total_findings": total,
            "retained_total_findings": retained_count,
            "removed_total_findings": removed,
            "group_assignment_input_count": assigned_total,
            "group_assignment_retained_count": retained_assigned,
            "group_assignment_retention_rate": round(retained_assigned / assigned_total, 6) if assigned_total else None,
            "report_backed_retained_count": retained_report_backed,
            "report_backed_removed_count": removed_report_backed,
            "report_backed_groups_total": sum(1 for group in group_meta.values() if group.get("report_backed")),
            "anchor_retention_ok": bool(retained_count > 0 and (assigned_total == 0 or (retained_assigned / assigned_total) >= 0.5)),
        }

        family_summary = {
            "rule_families_configured": RULE_FAMILIES,
            "removed_count_by_rule_family": dict(sorted(family_counts.items())),
            "removed_count_by_protocol_and_rule_family": {
                protocol: dict(sorted(counter.items()))
                for protocol, counter in sorted(protocol_family_counts.items(), key=lambda item: item[0].lower())
            },
            "totals": {
                "input_findings": total,
                "removed_findings": removed,
                "retained_findings": retained_count,
                "removal_rate": round(removed / total, 6) if total else 0.0,
            },
        }

        boundary_filtered = {
            "metadata": {
                "task": "false_positive_boundary_rule_engine",
                "generated_by": "run.py",
                "input_total_findings": total,
                "retained_total_findings": retained_count,
                "removed_total_findings": removed,
            },
            "retained_findings": retained,
        }

        write_json(here / "boundary_filtered_findings.json", boundary_filtered)
        write_jsonl(here / "false_positive_boundary_ledger.jsonl", ledger)
        write_json(here / "rule_family_summary.json", family_summary)
        write_json(here / "anchor_retention_prelim.json", anchor_retention)

        results["status"] = "success"
        results["outputs"] = {
            "boundary_filtered_findings": "boundary_filtered_findings.json",
            "false_positive_boundary_ledger": "false_positive_boundary_ledger.jsonl",
            "rule_family_summary": "rule_family_summary.json",
            "anchor_retention_prelim": "anchor_retention_prelim.json",
        }
        results["metrics"] = {
            "input_findings": total,
            "retained_findings": retained_count,
            "removed_findings": removed,
            "removal_rate": round(removed / total, 6) if total else 0.0,
            "group_assignment_input_count": assigned_total,
            "group_assignment_retained_count": retained_assigned,
            "group_assignment_retention_rate": anchor_retention["group_assignment_retention_rate"],
            "report_backed_removed_count": removed_report_backed,
            "report_backed_retained_count": retained_report_backed,
            "rule_families_triggered": len(family_counts),
        }
        results["anchor_retention_prelim"] = anchor_retention

        research_seed_path = here / "research_seed.json"
        research_seeds_path = here / "research_seeds.json"
        if anchor_retention["anchor_retention_ok"] is False:
            seed = {
                "title": "Boundary rules remove too many grouped anchors",
                "summary": "Deterministic false-positive rules materially reduce grouped evidence retention below the preliminary threshold, suggesting an unstable tradeoff between scanner cleanup and evidence coverage.",
                "seed_type": "broken_assumption",
                "trigger": {
                    "group_assignment_retention_rate": anchor_retention["group_assignment_retention_rate"],
                    "retention_threshold": 0.5,
                },
                "follow_up_questions": [
                    "Which rule families are disproportionately removing report-backed findings?",
                    "Can protocol-specific exceptions preserve more anchors without restoring clear false positives?",
                ],
                "tags": ["boundary-filtering", "evidence-retention", "blockchain-security", "false-positives"],
                "confidence": "medium",
                "evidence_paths": [
                    str(here / "anchor_retention_prelim.json"),
                    str(here / "rule_family_summary.json"),
                    str(here / "false_positive_boundary_ledger.jsonl"),
                ],
            }
            write_json(research_seed_path, seed)
            results["research_seed"] = seed
        else:
            remove_if_exists(research_seed_path)
            remove_if_exists(research_seeds_path)

        write_json(here / "results.json", results)
        safe_print("Finished.")
        safe_print(json.dumps(results["metrics"], indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        results["status"] = "failure"
        results["error"] = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
        write_json(here / "results.json", results)
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())