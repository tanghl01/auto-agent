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
from typing import Any, Callable


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.casefold()
    if isinstance(value, (int, float, bool)):
        return str(value).casefold()
    if isinstance(value, list):
        return " ".join(normalize_text(item) for item in value)
    if isinstance(value, dict):
        parts = []
        for key in sorted(value):
            parts.append(f"{normalize_text(key)} {normalize_text(value[key])}")
        return " ".join(parts)
    return str(value).casefold()


def maybe_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        stripped = value.strip()
        if stripped and re.fullmatch(r"-?\d+", stripped):
            return int(stripped)
    return None


def string_contains(haystack: Any, needle: str) -> bool:
    return needle.casefold() in normalize_text(haystack)


def regex_matches(value: Any, pattern: str) -> bool:
    return re.search(pattern, normalize_text(value), flags=re.IGNORECASE) is not None


def file_basename(value: Any) -> str:
    if not value:
        return ""
    return Path(str(value)).name.casefold()


def make_field_getter(field: str) -> Callable[[dict[str, Any]], Any]:
    if field == "line":
        return lambda alert: alert.get("line_start")
    if field == "line_span":
        return lambda alert: (alert.get("line_start"), alert.get("line_end"))
    if field == "file_basename":
        return lambda alert: file_basename(alert.get("file"))
    return lambda alert: alert.get(field)


def op_exact(field: str, expected_values: list[Any]) -> Callable[[dict[str, Any]], bool]:
    getter = make_field_getter(field)
    expected = {normalize_text(value) for value in expected_values}
    return lambda alert: normalize_text(getter(alert)) in expected


def op_contains_any(field: str, needles: list[str]) -> Callable[[dict[str, Any]], bool]:
    getter = make_field_getter(field)
    lowered = [needle.casefold() for needle in needles if str(needle).strip()]
    return lambda alert: any(needle in normalize_text(getter(alert)) for needle in lowered)


def op_regex_any(field: str, patterns: list[str]) -> Callable[[dict[str, Any]], bool]:
    getter = make_field_getter(field)
    compiled = [re.compile(pattern, flags=re.IGNORECASE) for pattern in patterns if str(pattern).strip()]
    return lambda alert: any(pattern.search(normalize_text(getter(alert))) for pattern in compiled)


def op_line_range(min_line: int | None = None, max_line: int | None = None) -> Callable[[dict[str, Any]], bool]:
    def predicate(alert: dict[str, Any]) -> bool:
        line_start = maybe_int(alert.get("line_start"))
        line_end = maybe_int(alert.get("line_end")) or line_start
        if line_start is None or line_end is None:
            return False
        if min_line is not None and line_end < min_line:
            return False
        if max_line is not None and line_start > max_line:
            return False
        return True

    return predicate


def op_equals_line(target_line: int) -> Callable[[dict[str, Any]], bool]:
    return op_line_range(target_line, target_line)


def combine_all(predicates: list[Callable[[dict[str, Any]], bool]]) -> Callable[[dict[str, Any]], bool]:
    return lambda alert: all(predicate(alert) for predicate in predicates)


def combine_any(predicates: list[Callable[[dict[str, Any]], bool]]) -> Callable[[dict[str, Any]], bool]:
    return lambda alert: any(predicate(alert) for predicate in predicates)


@dataclass(frozen=True)
class CitationEvidence:
    source_path: str
    citation: str
    section: str
    reason_categories: tuple[str, ...]
    matched_marker: str | None = None
    snippet: str | None = None


class EvidenceResolver:
    def __init__(self) -> None:
        self._text_cache: dict[str, str | None] = {}

    def _read_text(self, source_path: str) -> str | None:
        if source_path not in self._text_cache:
            try:
                self._text_cache[source_path] = Path(source_path).read_text(encoding="utf-8")
            except Exception:
                self._text_cache[source_path] = None
        return self._text_cache[source_path]

    def choose(
        self,
        rule: dict[str, Any],
        supporting_markers: list[str],
        reason_categories: list[str],
    ) -> dict[str, Any]:
        citations = rule.get("evidence_citations") or []
        normalized_rule_reasons = {normalize_text(item) for item in reason_categories}
        markers = [marker for marker in supporting_markers if str(marker).strip()]
        best: CitationEvidence | None = None
        best_score = -1
        for raw in citations:
            source_path = str(raw.get("source_path", ""))
            citation = str(raw.get("citation", ""))
            section = str(raw.get("section", ""))
            citation_reasons = tuple(str(item) for item in (raw.get("reason_categories") or []))
            text = self._read_text(source_path) if source_path else None
            matched_marker = None
            snippet = None
            marker_score = 0
            if text:
                lowered = text.casefold()
                for marker in markers:
                    idx = lowered.find(marker.casefold())
                    if idx >= 0:
                        matched_marker = marker
                        start = max(0, idx - 80)
                        end = min(len(text), idx + len(marker) + 160)
                        snippet = " ".join(text[start:end].split())
                        marker_score = 4
                        break
            reason_overlap = len(normalized_rule_reasons & {normalize_text(item) for item in citation_reasons})
            populated_score = 1 if citation or source_path else 0
            score = marker_score + (2 if reason_overlap else 0) + populated_score
            candidate = CitationEvidence(
                source_path=source_path,
                citation=citation,
                section=section,
                reason_categories=citation_reasons,
                matched_marker=matched_marker,
                snippet=snippet,
            )
            if score > best_score:
                best_score = score
                best = candidate
        if best is None:
            return {
                "source_path": None,
                "citation": None,
                "section": None,
                "matched_marker": None,
                "snippet": None,
            }
        return {
            "source_path": best.source_path or None,
            "citation": best.citation or None,
            "section": best.section or None,
            "matched_marker": best.matched_marker,
            "snippet": best.snippet,
        }


def build_signal_predicates(signals: dict[str, Any]) -> list[Callable[[dict[str, Any]], bool]]:
    predicates: list[Callable[[dict[str, Any]], bool]] = []
    exact_key_map = {
        "analyzers": "analyzer",
        "categories": "category",
        "protocols": "protocol",
        "severities": "severity",
    }
    contains_key_map = {
        "protocol_contains_any": "protocol",
        "analyzer_contains_any": "analyzer",
        "title_contains_any": "title",
        "file_contains_any": "file",
        "file_basename_contains_any": "file_basename",
        "function_contains_any": "function",
        "category_contains_any": "category",
        "severity_contains_any": "severity",
    }
    regex_key_map = {
        "title_regex_any": "title",
        "file_regex_any": "file",
        "function_regex_any": "function",
        "protocol_regex_any": "protocol",
        "analyzer_regex_any": "analyzer",
        "category_regex_any": "category",
    }

    for key, field in exact_key_map.items():
        values = signals.get(key) or []
        if values:
            predicates.append(op_exact(field, list(values)))

    for key, field in contains_key_map.items():
        values = signals.get(key) or []
        if values:
            predicates.append(op_contains_any(field, list(values)))

    for key, field in regex_key_map.items():
        values = signals.get(key) or []
        if values:
            predicates.append(op_regex_any(field, list(values)))

    if signals.get("file_exact_any"):
        predicates.append(op_exact("file", list(signals["file_exact_any"])))
    if signals.get("function_exact_any"):
        predicates.append(op_exact("function", list(signals["function_exact_any"])))
    if signals.get("protocol_exact_any"):
        predicates.append(op_exact("protocol", list(signals["protocol_exact_any"])))
    if signals.get("title_exact_any"):
        predicates.append(op_exact("title", list(signals["title_exact_any"])))

    if isinstance(signals.get("line_equals_any"), list) and signals["line_equals_any"]:
        predicates.append(combine_any([op_equals_line(int(item)) for item in signals["line_equals_any"]]))

    if isinstance(signals.get("line_range_any"), list) and signals["line_range_any"]:
        range_predicates: list[Callable[[dict[str, Any]], bool]] = []
        for item in signals["line_range_any"]:
            if isinstance(item, dict):
                range_predicates.append(op_line_range(maybe_int(item.get("min")), maybe_int(item.get("max"))))
        if range_predicates:
            predicates.append(combine_any(range_predicates))

    return predicates


def make_rule_predicate(rule: dict[str, Any]) -> Callable[[dict[str, Any]], bool]:
    signals = dict(rule.get("predicate_signals") or {})
    structural_predicates = build_signal_predicates(signals)
    if not structural_predicates:
        return lambda alert: False
    return combine_all(structural_predicates)


def stable_json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: stable_json_value(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [stable_json_value(item) for item in value]
    return value


def main() -> int:
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    project_root = task_dir.parent
    findings_path = project_root / "task_01" / "normalized_findings.json"
    rules_path = project_root / "task_02" / "rule_taxonomy.json"

    safe_print(f"Loading findings from {findings_path}")
    safe_print(f"Loading rules from {rules_path}")

    findings = load_json(findings_path)
    rules = load_json(rules_path)

    if not isinstance(findings, list):
        raise ValueError(f"Expected findings list, got {type(findings).__name__}")
    if not isinstance(rules, list):
        raise ValueError(f"Expected rules list, got {type(rules).__name__}")

    for idx, finding in enumerate(findings):
        if not isinstance(finding, dict):
            raise ValueError(f"Finding at index {idx} is not an object")
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError(f"Rule at index {idx} is not an object")

    findings = [stable_json_value(item) for item in findings]
    rules = [stable_json_value(item) for item in rules]

    rule_predicates: dict[str, Callable[[dict[str, Any]], bool]] = {}
    for rule in rules:
        rule_id = str(rule.get("rule_id", "")).strip()
        if not rule_id:
            raise ValueError("Encountered rule without rule_id")
        rule_predicates[rule_id] = make_rule_predicate(rule)

    evidence_resolver = EvidenceResolver()
    all_removed_ids: set[str] = set()
    removed_alerts_by_id: dict[str, dict[str, Any]] = {}
    removed_order: list[str] = []
    rule_match_ids: dict[str, list[str]] = defaultdict(list)
    rule_removed_counts: Counter[str] = Counter()
    rule_overlap_counts: Counter[str] = Counter()
    rule_candidate_pool_counts: Counter[str] = Counter()
    rule_candidate_unmatched_counts: Counter[str] = Counter()
    ledger_entries: list[dict[str, Any]] = []
    match_matrix: dict[str, list[str]] = defaultdict(list)

    for rule in rules:
        rule_id = str(rule["rule_id"])
        predicate = rule_predicates[rule_id]
        matches = [finding for finding in findings if predicate(finding)]
        matched_ids = [str(finding.get("alert_id")) for finding in matches if finding.get("alert_id") is not None]
        rule_match_ids[rule_id] = matched_ids
        rule_candidate_pool_counts[rule_id] = len(matched_ids)

        for alert_id in matched_ids:
            match_matrix[alert_id].append(rule_id)

        unmatched_candidates = [alert_id for alert_id in matched_ids if alert_id not in all_removed_ids]
        rule_removed_counts[rule_id] = len(unmatched_candidates)
        rule_candidate_unmatched_counts[rule_id] = len(unmatched_candidates)
        rule_overlap_counts[rule_id] = len(matched_ids) - len(unmatched_candidates)

        supporting_markers = list((rule.get("predicate_signals") or {}).get("supporting_text_markers") or [])
        reason_categories = [str(item) for item in (rule.get("normalized_reason_categories") or [])]
        evidence_ref = evidence_resolver.choose(rule, supporting_markers, reason_categories)

        for finding in matches:
            alert_id = str(finding.get("alert_id"))
            if alert_id in all_removed_ids:
                continue
            all_removed_ids.add(alert_id)
            removed_order.append(alert_id)
            removed_alerts_by_id[alert_id] = finding
            ledger_entries.append(
                {
                    "alert_id": alert_id,
                    "matched_rule": rule_id,
                    "analyzer": finding.get("analyzer"),
                    "protocol": finding.get("protocol"),
                    "reason_category": reason_categories[0] if reason_categories else None,
                    "reason_categories": reason_categories,
                    "title": finding.get("title"),
                    "file": finding.get("file"),
                    "function": finding.get("function"),
                    "line_start": finding.get("line_start"),
                    "line_end": finding.get("line_end"),
                    "local_evidence_reference": evidence_ref,
                }
            )

    retained_findings = [finding for finding in findings if str(finding.get("alert_id")) not in all_removed_ids]

    unmatched_by_rule = []
    overmatch_rows = []
    for rule in rules:
        rule_id = str(rule["rule_id"])
        candidate_count = rule.get("candidate_match_count")
        observed_count = rule_candidate_pool_counts[rule_id]
        missing_count = None if not isinstance(candidate_count, int) else max(candidate_count - observed_count, 0)
        overmatch_count = None if not isinstance(candidate_count, int) else max(observed_count - candidate_count, 0)
        unmatched_rate = None
        if isinstance(candidate_count, int) and candidate_count >= 0:
            unmatched_rate = (missing_count / candidate_count) if candidate_count else 0.0
        row = {
            "rule_id": rule_id,
            "candidate_match_count_from_taxonomy": candidate_count,
            "observed_candidate_match_count": observed_count,
            "retained_match_count_after_precedence": rule_removed_counts[rule_id],
            "overlap_with_prior_rules": rule_overlap_counts[rule_id],
            "candidate_unmatched_count": missing_count,
            "candidate_unmatched_rate": unmatched_rate,
            "candidate_overmatch_count": overmatch_count,
        }
        unmatched_by_rule.append(row)
        if isinstance(candidate_count, int) and overmatch_count and overmatch_count > 0:
            overmatch_rows.append(row)

    overlap_examples = []
    for alert_id, matched_rules in sorted(match_matrix.items()):
        if len(matched_rules) > 1:
            alert = removed_alerts_by_id.get(alert_id)
            if alert is None:
                alert = next((item for item in findings if str(item.get("alert_id")) == alert_id), None)
            overlap_examples.append(
                {
                    "alert_id": alert_id,
                    "matched_rules": matched_rules,
                    "analyzer": alert.get("analyzer") if alert else None,
                    "protocol": alert.get("protocol") if alert else None,
                    "title": alert.get("title") if alert else None,
                }
            )

    rule_summary = []
    for rule, unmatched_metrics in zip(rules, unmatched_by_rule):
        rule_id = str(rule["rule_id"])
        rule_summary.append(
            {
                "rule_id": rule_id,
                "family": rule.get("family"),
                "description": rule.get("description"),
                "match_count": len(rule_match_ids[rule_id]),
                "removed_count": rule_removed_counts[rule_id],
                "overlap_count": rule_overlap_counts[rule_id],
                "matched_alert_ids": rule_match_ids[rule_id],
                **unmatched_metrics,
            }
        )

    analyzer_counts_before = Counter(str(item.get("analyzer")) for item in findings)
    analyzer_counts_retained = Counter(str(item.get("analyzer")) for item in retained_findings)
    analyzer_counts_removed = Counter(str(item.get("analyzer")) for item in removed_alerts_by_id.values())

    protocol_counts_before = Counter(str(item.get("protocol")) for item in findings)
    protocol_counts_retained = Counter(str(item.get("protocol")) for item in retained_findings)
    protocol_counts_removed = Counter(str(item.get("protocol")) for item in removed_alerts_by_id.values())

    summary_payload = {
        "rule_order": [str(rule["rule_id"]) for rule in rules],
        "per_rule": rule_summary,
        "overlaps": {
            "alerts_matching_multiple_rules": len(overlap_examples),
            "examples": overlap_examples[:50],
        },
        "unmatched_candidate_rates": unmatched_by_rule,
        "totals": {
            "input_findings": len(findings),
            "removed_findings": len(ledger_entries),
            "retained_findings": len(retained_findings),
            "reconciled": len(findings) == len(ledger_entries) + len(retained_findings),
        },
    }

    filtered_output_path = task_dir / "filtered_findings.json"
    ledger_output_path = task_dir / "boundary_ledger.jsonl"
    summary_output_path = task_dir / "rule_match_summary.json"
    results_output_path = task_dir / "results.json"

    safe_print(f"Writing {filtered_output_path.name}")
    write_json(filtered_output_path, retained_findings)

    safe_print(f"Writing {ledger_output_path.name}")
    with ledger_output_path.open("w", encoding="utf-8") as handle:
        for entry in ledger_entries:
            handle.write(json.dumps(entry, sort_keys=True))
            handle.write("\n")

    safe_print(f"Writing {summary_output_path.name}")
    write_json(summary_output_path, summary_payload)

    research_seeds = []
    severe_overmatch_rows = [
        row
        for row in overmatch_rows
        if row["candidate_match_count_from_taxonomy"] == 0
        or (
            row["candidate_match_count_from_taxonomy"] > 0
            and row["observed_candidate_match_count"] >= 2 * row["candidate_match_count_from_taxonomy"]
        )
    ]
    if severe_overmatch_rows:
        research_seeds.append(
            {
                "title": "Rule predicates materially overmatch taxonomy candidate counts",
                "summary": (
                    "Several executable boundary predicates matched far more alerts than the taxonomy expected, "
                    "suggesting the natural-language signals are too broad for deterministic filtering without "
                    "extra structural constraints."
                ),
                "seed_type": "broken_assumption",
                "trigger": {
                    "rules": severe_overmatch_rows,
                    "multi_rule_overlap_alerts": len(overlap_examples),
                },
                "follow_up_questions": [
                    "Which signal families drive the largest overmatch deltas: title substrings, function substrings, or broad analyzer/category gates?",
                    "Would adding protocol, file-basename, or line-range constraints recover the intended candidate sets without reducing true positive suppression?",
                    "Are some taxonomy families encoding rationale evidence rather than discriminative predicates?"
                ],
                "tags": [
                    "blockchain-security",
                    "deterministic-filtering",
                    "taxonomy-validation",
                    "false-positive-suppression",
                ],
                "confidence": "high",
                "evidence_paths": [
                    str(summary_output_path.relative_to(task_dir)),
                    str(ledger_output_path.relative_to(task_dir)),
                ],
            }
        )

    results = {
        "status": "success",
        "input_paths": {
            "normalized_findings": str(findings_path),
            "rule_taxonomy": str(rules_path),
        },
        "output_paths": {
            "filtered_findings": str(filtered_output_path.relative_to(task_dir)),
            "boundary_ledger": str(ledger_output_path.relative_to(task_dir)),
            "rule_match_summary": str(summary_output_path.relative_to(task_dir)),
        },
        "metrics": {
            "input_total": len(findings),
            "removed_total": len(ledger_entries),
            "retained_total": len(retained_findings),
            "reconciled_total": len(ledger_entries) + len(retained_findings),
            "reconciled": len(findings) == len(ledger_entries) + len(retained_findings),
            "rules_total": len(rules),
            "rules_with_matches": sum(1 for item in rule_summary if item["match_count"] > 0),
            "rules_with_removals": sum(1 for item in rule_summary if item["removed_count"] > 0),
            "multi_rule_overlap_alerts": len(overlap_examples),
        },
        "distributions": {
            "analyzer_before": dict(sorted(analyzer_counts_before.items())),
            "analyzer_removed": dict(sorted(analyzer_counts_removed.items())),
            "analyzer_retained": dict(sorted(analyzer_counts_retained.items())),
            "protocol_before": dict(sorted(protocol_counts_before.items())),
            "protocol_removed": dict(sorted(protocol_counts_removed.items())),
            "protocol_retained": dict(sorted(protocol_counts_retained.items())),
        },
    }
    if research_seeds:
        results["research_seeds"] = research_seeds
    write_json(results_output_path, results)

    if research_seeds:
        write_json(task_dir / "research_seeds.json", research_seeds)

    safe_print(
        json.dumps(
            {
                "status": results["status"],
                "input_total": results["metrics"]["input_total"],
                "removed_total": results["metrics"]["removed_total"],
                "retained_total": results["metrics"]["retained_total"],
                "reconciled": results["metrics"]["reconciled"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(json.dumps(error_payload, sort_keys=True))
        raise SystemExit(1)