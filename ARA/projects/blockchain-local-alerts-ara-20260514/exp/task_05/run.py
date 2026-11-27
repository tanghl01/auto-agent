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
import re
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL in {path} at line {line_no}: {exc}") from exc
    return rows


def ensure_list_of_dicts(value: Any, name: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise TypeError(f"{name} must be a list, got {type(value).__name__}")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(value):
        if not isinstance(item, dict):
            raise TypeError(f"{name}[{idx}] must be an object, got {type(item).__name__}")
        out.append(item)
    return out


def normalize_text(text: Any) -> str:
    text = "" if text is None else str(text)
    text = text.lower()
    text = re.sub(r"`+", "", text)
    text = re.sub(r"[^a-z0-9_./ -]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def token_set(text: Any) -> set[str]:
    return {tok for tok in re.split(r"[^a-z0-9]+", normalize_text(text)) if len(tok) >= 3}


def basename(path: Any) -> str:
    if not path:
        return ""
    return Path(str(path)).name.lower()


def slug_from_report_name(name: str) -> str:
    name = name.lower()
    for protocol in ["lido", "aave", "uniswap", "curve", "compound", "morpho", "euler", "bonqdao", "lendf", "uwu", "balancer", "beanstalk", "mirror", "cream", "fei", "cetus"]:
        if protocol in name:
            return "lendfme" if protocol == "lendf" else protocol
    return ""


def parse_line_numbers(text: str) -> list[int]:
    values = []
    for number in re.findall(r"\d+", text or ""):
        try:
            values.append(int(number))
        except ValueError:
            continue
    return values


def parse_markdown_table(lines: list[str], start_idx: int) -> tuple[list[dict[str, str]], int]:
    header = [cell.strip() for cell in lines[start_idx].strip().strip("|").split("|")]
    if start_idx + 1 >= len(lines):
        return [], start_idx
    divider = lines[start_idx + 1].strip()
    if "|" not in divider:
        return [], start_idx
    rows: list[dict[str, str]] = []
    idx = start_idx + 2
    while idx < len(lines):
        line = lines[idx].rstrip("\n")
        if "|" not in line or not line.strip().startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != len(header):
            break
        rows.append(dict(zip(header, cells)))
        idx += 1
    return rows, idx - 1


def extract_field(block: str, field_name: str) -> str:
    patterns = [
        rf"\*\*{re.escape(field_name)}\*\*:\s*([^\n]+)",
        rf"\|\s*\*\*{re.escape(field_name)}\*\*\s*\|\s*([^\n|]+)\|",
        rf"\|\s*{re.escape(field_name)}\s*\|\s*([^\n|]+)\|",
    ]
    for pattern in patterns:
        match = re.search(pattern, block, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return ""


def build_anchor(
    source_type: str,
    protocol: str,
    report_path: Path,
    section: str,
    anchor_id: str,
    title: str,
    severity: str = "",
    category: str = "",
    contract: str = "",
    location_text: str = "",
    lines_text: str = "",
) -> dict[str, Any]:
    line_numbers = parse_line_numbers(location_text or lines_text)
    contract_name = contract.replace("`", "").strip()
    file_base = basename(contract_name) if contract_name else basename(location_text)
    function_names = re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", title)
    if not function_names and location_text:
        function_names = re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", location_text)
    title_norm = normalize_text(title)
    return {
        "anchor_id": anchor_id,
        "source_type": source_type,
        "protocol": protocol,
        "report_path": str(report_path),
        "section": section,
        "title": title.strip(),
        "severity": severity.replace("`", "").strip(),
        "category": category.replace("`", "").strip(),
        "contract": contract_name,
        "file_basename": file_base,
        "location_text": location_text.strip(),
        "line_numbers": line_numbers,
        "function_hints": sorted(set(function_names)),
        "title_tokens": sorted(token_set(title_norm)),
    }


def parse_report_anchors(report_path: Path) -> list[dict[str, Any]]:
    text = report_path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    protocol = slug_from_report_name(report_path.name)
    anchors: list[dict[str, Any]] = []

    for idx, line in enumerate(lines):
        striped = line.strip()
        if striped.startswith("### "):
            heading = striped[4:].strip()
            if re.match(r"(?:[A-Z]+(?:-[A-Z0-9]+)?-\d+|[A-Z]+-\d+|H-\d+|M-\d+|L-\d+|CRIT-\d+|HIGH-\d+|MED-\d+|LOW-\d+|FINDING-\d+):", heading):
                block_lines = []
                j = idx + 1
                while j < len(lines) and not lines[j].startswith("### "):
                    block_lines.append(lines[j])
                    j += 1
                block = "\n".join(block_lines[:80])
                severity = extract_field(block, "Severity")
                category = extract_field(block, "Category")
                contract = extract_field(block, "Contract")
                location = extract_field(block, "Location")
                line_text = extract_field(block, "Lines")
                anchor_id, _, title = heading.partition(":")
                anchors.append(
                    build_anchor(
                        source_type="manual_report",
                        protocol=protocol,
                        report_path=report_path,
                        section=heading,
                        anchor_id=anchor_id.strip(),
                        title=title.strip(),
                        severity=severity,
                        category=category,
                        contract=contract,
                        location_text=location,
                        lines_text=line_text,
                    )
                )

    for idx, line in enumerate(lines):
        if "Top Critical & High Findings Across All Protocols" in line:
            j = idx + 1
            while j < len(lines) and "|" not in lines[j]:
                j += 1
            if j < len(lines):
                rows, _ = parse_markdown_table(lines, j)
                for row in rows:
                    protocol = normalize_text(row.get("Protocol", ""))
                    anchors.append(
                        build_anchor(
                            source_type="claim_summary",
                            protocol=protocol,
                            report_path=report_path,
                            section="Top Critical & High Findings Across All Protocols",
                            anchor_id=row.get("ID", "").strip(),
                            title=row.get("Title", "").strip(),
                            severity=row.get("Severity", "").strip(),
                            category=row.get("Category", "").strip(),
                        )
                    )
            break

    return anchors


def canonical_alert(alert: dict[str, Any]) -> dict[str, Any]:
    title = str(alert.get("title", ""))
    file_path = str(alert.get("file", ""))
    return {
        **alert,
        "protocol_norm": normalize_text(alert.get("protocol", "")),
        "title_norm": normalize_text(title),
        "title_tokens": token_set(title),
        "file_basename": basename(file_path),
        "function_norm": normalize_text(alert.get("function", "")),
        "line_start_int": int(alert.get("line_start")) if isinstance(alert.get("line_start"), int) or str(alert.get("line_start", "")).isdigit() else None,
        "line_end_int": int(alert.get("line_end")) if isinstance(alert.get("line_end"), int) or str(alert.get("line_end", "")).isdigit() else None,
    }


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def score_anchor_to_alert(anchor: dict[str, Any], alert: dict[str, Any]) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    anchor_protocol = normalize_text(anchor.get("protocol", ""))
    if anchor_protocol and anchor_protocol != alert["protocol_norm"]:
        return -1.0, ["protocol_mismatch"]
    if anchor_protocol:
        score += 3.0
        reasons.append("protocol")

    anchor_file = normalize_text(anchor.get("file_basename", ""))
    if anchor_file and anchor_file == alert["file_basename"]:
        score += 3.0
        reasons.append("file")

    function_hints = [normalize_text(name) for name in anchor.get("function_hints", []) if name]
    if function_hints and alert["function_norm"] in function_hints:
        score += 3.0
        reasons.append("function")
    elif function_hints:
        for hint in function_hints:
            if hint and hint in alert["title_norm"]:
                score += 1.5
                reasons.append("function_in_title")
                break

    line_numbers = [n for n in anchor.get("line_numbers", []) if isinstance(n, int)]
    if line_numbers and alert["line_start_int"] is not None:
        distance = min(abs(alert["line_start_int"] - n) for n in line_numbers)
        if distance == 0:
            score += 3.0
            reasons.append("line_exact")
        elif distance <= 2:
            score += 2.0
            reasons.append("line_near")
        elif distance <= 5:
            score += 1.0
            reasons.append("line_loose")

    title_overlap = jaccard(set(anchor.get("title_tokens", [])), alert["title_tokens"])
    if title_overlap >= 0.6:
        score += 3.0
        reasons.append("title_high_overlap")
    elif title_overlap >= 0.35:
        score += 2.0
        reasons.append("title_medium_overlap")
    elif title_overlap >= 0.18:
        score += 1.0
        reasons.append("title_low_overlap")

    category = normalize_text(anchor.get("category", ""))
    if category and category in normalize_text(alert.get("category", "")):
        score += 1.0
        reasons.append("category")

    severity = normalize_text(anchor.get("severity", ""))
    if severity and severity == normalize_text(alert.get("severity", "")):
        score += 0.5
        reasons.append("severity")

    return score, reasons


def classify_mapping(best_score: float, second_score: float, best_reasons: list[str]) -> tuple[str, str]:
    if best_score < 0:
        return "unmatched", "no_protocol_compatible_candidates"
    if best_score >= 8.0 and best_score - second_score >= 2.0:
        return "exact", ",".join(best_reasons)
    if best_score >= 5.0 and best_score - second_score >= 1.0:
        return "plausible", ",".join(best_reasons)
    if best_score >= 4.0:
        return "ambiguous", ",".join(best_reasons)
    return "unmatched", ",".join(best_reasons) if best_reasons else "weak_signal"


def match_anchor(anchor: dict[str, Any], alerts: list[dict[str, Any]], retained_ids: set[str]) -> dict[str, Any]:
    scored: list[tuple[float, dict[str, Any], list[str]]] = []
    for alert in alerts:
        score, reasons = score_anchor_to_alert(anchor, alert)
        if score >= 0:
            scored.append((score, alert, reasons))
    scored.sort(key=lambda item: (item[0], item[1].get("alert_id", "")), reverse=True)
    if not scored:
        return {
            "mapping_status": "unmatched",
            "mapping_basis": "no_candidates",
            "best_alert_id": "",
            "best_score": 0.0,
            "candidate_count": 0,
            "top_candidates": [],
            "retained_in_filtered": False,
        }

    best_score, best_alert, best_reasons = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else float("-inf")
    status, basis = classify_mapping(best_score, second_score, best_reasons)
    top_candidates = [
        {
            "alert_id": candidate.get("alert_id", ""),
            "score": round(score, 3),
            "protocol": candidate.get("protocol", ""),
            "file": candidate.get("file", ""),
            "function": candidate.get("function", ""),
            "line_start": candidate.get("line_start"),
            "title": candidate.get("title", ""),
            "retained_in_filtered": candidate.get("alert_id", "") in retained_ids,
            "reasons": reasons,
        }
        for score, candidate, reasons in scored[:5]
    ]
    return {
        "mapping_status": status,
        "mapping_basis": basis,
        "best_alert_id": best_alert.get("alert_id", ""),
        "best_score": round(best_score, 3),
        "candidate_count": len(scored),
        "top_candidates": top_candidates,
        "retained_in_filtered": best_alert.get("alert_id", "") in retained_ids if status != "unmatched" else False,
    }


def summarize_retention(mapped_anchors: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for source_type in sorted({row["source_type"] for row in mapped_anchors}):
        subset = [row for row in mapped_anchors if row["source_type"] == source_type]
        denominator = len(subset)
        matched = [row for row in subset if row["mapping_status"] in {"exact", "plausible", "ambiguous"}]
        confident = [row for row in subset if row["mapping_status"] in {"exact", "plausible"}]
        ambiguous = [row for row in subset if row["mapping_status"] == "ambiguous"]
        retained_confident = [row for row in confident if row["retained_in_filtered"]]
        retained_possible = [row for row in matched if row["retained_in_filtered"]]
        summary[source_type] = {
            "anchor_count": denominator,
            "matched_count_including_ambiguous": len(matched),
            "confident_match_count": len(confident),
            "ambiguous_match_count": len(ambiguous),
            "retained_confident_count": len(retained_confident),
            "retained_possible_count_including_ambiguous": len(retained_possible),
            "retention_rate_confident": round(len(retained_confident) / len(confident), 4) if confident else None,
            "retention_rate_possible_upper_bound": round(len(retained_possible) / len(matched), 4) if matched else None,
            "coverage_rate_confident": round(len(confident) / denominator, 4) if denominator else None,
        }
    return summary


def maybe_make_research_seed(
    ablation_metrics: dict[str, Any],
    retention_metrics: dict[str, Any],
    review_rows: list[dict[str, Any]],
    output_dir: Path,
) -> dict[str, Any] | None:
    per_rule = ablation_metrics.get("per_rule", [])
    dominant_rule = max(per_rule, key=lambda row: row.get("unique_removed_count", 0), default=None)
    confidence_gap = retention_metrics.get("retention_summary", {}).get("claim_summary", {})
    confident = confidence_gap.get("retained_confident_count", 0)
    possible = confidence_gap.get("retained_possible_count_including_ambiguous", 0)
    ambiguous_claims = confidence_gap.get("ambiguous_match_count", 0)

    if not dominant_rule:
        return None

    unique_removed = dominant_rule.get("unique_removed_count", 0)
    total_removed = ablation_metrics.get("baseline", {}).get("removed_findings", 0)
    dominance_rate = unique_removed / total_removed if total_removed else 0.0

    if dominance_rate >= 0.45 and ambiguous_claims > confident and possible > confident:
        seed = {
            "title": "Boundary reductions are dominated by a few structural scanner-noise families while claim-level retention remains ambiguity-limited",
            "summary": (
                f"Rule {dominant_rule.get('rule_id')} alone accounts for {unique_removed} of {total_removed} removed findings "
                f"({dominance_rate:.1%}), but claim-summary retention remains underdetermined because ambiguous mappings "
                f"({ambiguous_claims}) outnumber confident retained claim matches ({confident})."
            ),
            "seed_type": "broken_assumption",
            "trigger": "Ablation shows concentration of reduction in one rule family while claim-level retention is bottlenecked by weak scanner-to-report alignment.",
            "follow_up_questions": [
                "Would a richer contract/function ontology reduce claim-summary ambiguity without changing rule precision?",
                "Are the dominant reduction families specific to this scanner mix or stable across analyzers/protocols?",
                "Does ambiguity cluster in architecture-level findings that are poorly localized to a single file/function alert?",
            ],
            "tags": ["ablation", "triage", "retention", "scanner-noise", "blockchain-security"],
            "confidence": "medium",
            "evidence_paths": [
                str(output_dir / "ablation_metrics.json"),
                str(output_dir / "plausible_retention.json"),
                str(output_dir / "anchor_mapping_review.csv"),
            ],
        }
        return seed
    return None


def main() -> int:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent

    normalized_path = exp_dir / "task_01" / "normalized_findings.json"
    taxonomy_path = exp_dir / "task_02" / "rule_taxonomy.json"
    filtered_path = exp_dir / "task_04" / "filtered_findings.json"
    ledger_path = exp_dir / "task_04" / "boundary_ledger.jsonl"
    rule_summary_path = exp_dir / "task_04" / "rule_match_summary.json"
    findings_summary_path = Path("/home/biostar/work/projects/blockchain-security/findings/summary.md")
    reports_dir = Path("/home/biostar/work/projects/blockchain-security/reports")

    required_paths = [normalized_path, taxonomy_path, filtered_path, ledger_path]
    missing = [str(path) for path in required_paths if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required input files: {missing}")

    safe_print("Loading inputs...")
    normalized_findings = [canonical_alert(item) for item in ensure_list_of_dicts(load_json(normalized_path), "normalized_findings")]
    taxonomy = ensure_list_of_dicts(load_json(taxonomy_path), "rule_taxonomy")
    filtered_findings = [canonical_alert(item) for item in ensure_list_of_dicts(load_json(filtered_path), "filtered_findings")]
    ledger_rows = ensure_list_of_dicts(load_jsonl(ledger_path), "boundary_ledger")
    rule_summary = load_json(rule_summary_path) if rule_summary_path.exists() else {}

    alert_by_id = {row.get("alert_id", ""): row for row in normalized_findings if row.get("alert_id")}
    filtered_ids = {row.get("alert_id", "") for row in filtered_findings if row.get("alert_id")}
    normalized_ids = {row.get("alert_id", "") for row in normalized_findings if row.get("alert_id")}
    removed_ids = normalized_ids - filtered_ids

    safe_print("Reconstructing rule ablations...")
    rule_order = []
    for row in taxonomy:
        rule_id = row.get("rule_id")
        if isinstance(rule_id, str) and rule_id:
            rule_order.append(rule_id)
    if not rule_order and isinstance(rule_summary, dict):
        rule_order = [rule for rule in rule_summary.get("rule_order", []) if isinstance(rule, str)]

    taxonomy_by_rule = {row.get("rule_id", ""): row for row in taxonomy if row.get("rule_id")}
    matched_ids_by_rule: dict[str, set[str]] = defaultdict(set)
    reason_counts_by_rule: dict[str, Counter[str]] = defaultdict(Counter)
    for row in ledger_rows:
        rule_id = row.get("matched_rule", "")
        alert_id = row.get("alert_id", "")
        if rule_id and alert_id:
            matched_ids_by_rule[rule_id].add(alert_id)
            reason = row.get("reason_category") or ",".join(row.get("reason_categories", [])[:3]) if isinstance(row.get("reason_categories"), list) else ""
            if reason:
                reason_counts_by_rule[rule_id][str(reason)] += 1

    precedence_owner: dict[str, str] = {}
    for rule_id in rule_order:
        for alert_id in sorted(matched_ids_by_rule.get(rule_id, set())):
            precedence_owner.setdefault(alert_id, rule_id)

    unique_removed_by_rule: dict[str, set[str]] = defaultdict(set)
    for alert_id, rule_id in precedence_owner.items():
        unique_removed_by_rule[rule_id].add(alert_id)

    all_rule_ids = list(dict.fromkeys(rule_order + sorted(matched_ids_by_rule)))
    baseline = {
        "input_findings": len(normalized_findings),
        "removed_findings": len(removed_ids),
        "retained_findings": len(filtered_findings),
        "ledger_rows": len(ledger_rows),
        "unique_removed_via_precedence": len(precedence_owner),
        "reconciled_removed_counts": len(precedence_owner) == len(removed_ids),
    }

    per_rule_metrics: list[dict[str, Any]] = []
    for rule_id in all_rule_ids:
        matched_ids = matched_ids_by_rule.get(rule_id, set())
        unique_ids = unique_removed_by_rule.get(rule_id, set())
        single_rule_removed = normalized_ids & matched_ids
        single_rule_retained = len(normalized_findings) - len(single_rule_removed)
        leave_one_out_removed = len(removed_ids - unique_ids)
        leave_one_out_retained = len(normalized_findings) - leave_one_out_removed
        overlap_count = len(matched_ids) - len(unique_ids)
        tax = taxonomy_by_rule.get(rule_id, {})
        per_rule_metrics.append(
            {
                "rule_id": rule_id,
                "family": tax.get("family"),
                "description": tax.get("description"),
                "matched_count": len(matched_ids),
                "unique_removed_count": len(unique_ids),
                "overlap_count": overlap_count,
                "single_rule_removed_count": len(single_rule_removed),
                "single_rule_retained_count": single_rule_retained,
                "single_rule_reduction_rate": round(len(single_rule_removed) / len(normalized_findings), 4) if normalized_findings else None,
                "leave_one_out_removed_count": leave_one_out_removed,
                "leave_one_out_retained_count": leave_one_out_retained,
                "leave_one_out_delta_removed_vs_baseline": len(unique_ids),
                "leave_one_out_delta_retained_vs_baseline": baseline["retained_findings"] - leave_one_out_retained,
                "marginal_share_of_all_removed": round(len(unique_ids) / baseline["removed_findings"], 4) if baseline["removed_findings"] else None,
                "top_reason_categories": [{"reason_category": key, "count": value} for key, value in reason_counts_by_rule.get(rule_id, Counter()).most_common(5)],
            }
        )

    cumulative_metrics: list[dict[str, Any]] = []
    cumulative_removed: set[str] = set()
    for idx, rule_id in enumerate(all_rule_ids, start=1):
        cumulative_removed |= unique_removed_by_rule.get(rule_id, set())
        cumulative_metrics.append(
            {
                "step": idx,
                "rule_id": rule_id,
                "cumulative_removed_count": len(cumulative_removed),
                "cumulative_retained_count": len(normalized_findings) - len(cumulative_removed),
                "cumulative_reduction_rate": round(len(cumulative_removed) / len(normalized_findings), 4) if normalized_findings else None,
                "incremental_removed_count": len(unique_removed_by_rule.get(rule_id, set())),
            }
        )

    ablation_metrics = {
        "baseline": baseline,
        "rule_order": all_rule_ids,
        "per_rule": per_rule_metrics,
        "cumulative": cumulative_metrics,
        "unmatched_removed_alerts": sorted(removed_ids - set(precedence_owner)),
        "notes": {
            "precedence_assumption": "If an alert matched multiple rules, the earliest rule in taxonomy order owns the removal.",
            "single_rule_definition": "Apply only this rule to the normalized finding set.",
            "leave_one_out_definition": "Apply all rules except this rule under the same precedence convention.",
        },
    }

    safe_print("Parsing local report and claim anchors...")
    anchors: list[dict[str, Any]] = []
    if findings_summary_path.exists():
        anchors.extend(parse_report_anchors(findings_summary_path))
    if reports_dir.exists():
        for report_path in sorted(reports_dir.glob("[0-9][0-9]_*.md")):
            anchors.extend(parse_report_anchors(report_path))

    deduped_anchors: list[dict[str, Any]] = []
    seen_anchor_keys: set[tuple[str, str, str, str]] = set()
    for anchor in anchors:
        key = (
            anchor.get("source_type", ""),
            normalize_text(anchor.get("protocol", "")),
            normalize_text(anchor.get("anchor_id", "")),
            normalize_text(anchor.get("title", "")),
        )
        if key in seen_anchor_keys:
            continue
        seen_anchor_keys.add(key)
        deduped_anchors.append(anchor)

    safe_print("Matching anchors to alerts...")
    review_rows: list[dict[str, Any]] = []
    for anchor in deduped_anchors:
        matched = match_anchor(anchor, normalized_findings, filtered_ids)
        row = {**anchor, **matched}
        review_rows.append(row)

    retention_summary = summarize_retention(review_rows)
    mapping_status_counts = Counter(row["mapping_status"] for row in review_rows)
    explicit_mapping_assumptions = [
        "Protocol must match when the anchor names a protocol; otherwise all normalized alerts are eligible.",
        "File basename, function hints, line proximity, category, severity, and title-token overlap contribute to a deterministic match score.",
        "Exact and plausible matches count as confident mappings; ambiguous matches are reported separately and excluded from confident-rate denominators.",
        "Retained plausible/manual findings are defined by whether the best matched scanner alert survives in filtered_findings.",
    ]

    plausible_retention = {
        "anchor_count": len(review_rows),
        "mapping_status_counts": dict(mapping_status_counts),
        "retention_summary": retention_summary,
        "explicit_mapping_assumptions": explicit_mapping_assumptions,
        "anchors": [
            {
                "anchor_id": row["anchor_id"],
                "source_type": row["source_type"],
                "protocol": row["protocol"],
                "title": row["title"],
                "severity": row["severity"],
                "mapping_status": row["mapping_status"],
                "mapping_basis": row["mapping_basis"],
                "best_alert_id": row["best_alert_id"],
                "best_score": row["best_score"],
                "retained_in_filtered": row["retained_in_filtered"],
                "candidate_count": row["candidate_count"],
                "top_candidates": row["top_candidates"][:3],
            }
            for row in review_rows
        ],
    }

    safe_print("Writing outputs...")
    (task_dir / "ablation_metrics.json").write_text(json.dumps(ablation_metrics, indent=2, sort_keys=True), encoding="utf-8")
    (task_dir / "plausible_retention.json").write_text(json.dumps(plausible_retention, indent=2, sort_keys=True), encoding="utf-8")

    csv_path = task_dir / "anchor_mapping_review.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        fieldnames = [
            "anchor_id",
            "source_type",
            "protocol",
            "severity",
            "category",
            "title",
            "contract",
            "file_basename",
            "location_text",
            "line_numbers",
            "function_hints",
            "mapping_status",
            "mapping_basis",
            "best_alert_id",
            "best_score",
            "candidate_count",
            "retained_in_filtered",
            "report_path",
            "section",
            "top_candidates",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in review_rows:
            out = {name: row.get(name) for name in fieldnames}
            out["line_numbers"] = json.dumps(row.get("line_numbers", []))
            out["function_hints"] = json.dumps(row.get("function_hints", []))
            out["top_candidates"] = json.dumps(row.get("top_candidates", []))
            writer.writerow(out)

    results = {
        "status": "ok",
        "inputs": {
            "normalized_findings": str(normalized_path),
            "rule_taxonomy": str(taxonomy_path),
            "filtered_findings": str(filtered_path),
            "boundary_ledger": str(ledger_path),
        },
        "outputs": {
            "ablation_metrics": str(task_dir / "ablation_metrics.json"),
            "plausible_retention": str(task_dir / "plausible_retention.json"),
            "anchor_mapping_review": str(csv_path),
        },
        "ablation_headline": {
            "input_findings": baseline["input_findings"],
            "removed_findings": baseline["removed_findings"],
            "retained_findings": baseline["retained_findings"],
            "top_rules_by_unique_removal": sorted(
                [
                    {
                        "rule_id": row["rule_id"],
                        "family": row.get("family"),
                        "unique_removed_count": row["unique_removed_count"],
                        "marginal_share_of_all_removed": row["marginal_share_of_all_removed"],
                    }
                    for row in per_rule_metrics
                ],
                key=lambda item: item["unique_removed_count"],
                reverse=True,
            )[:5],
        },
        "retention_headline": {
            "anchor_count": len(review_rows),
            "mapping_status_counts": dict(mapping_status_counts),
            "retention_summary": retention_summary,
        },
    }

    research_seed = maybe_make_research_seed(ablation_metrics, plausible_retention, review_rows, task_dir)
    if research_seed is not None:
        (task_dir / "research_seed.json").write_text(json.dumps(research_seed, indent=2, sort_keys=True), encoding="utf-8")
        results["research_seed"] = research_seed

    (task_dir / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
    safe_print("Completed.")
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
        Path(__file__).resolve().parent.joinpath("results.json").write_text(
            json.dumps(error_payload, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        safe_print(f"ERROR: {exc}", file=sys.stderr)
        raise