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
from typing import Any, Dict, List, Optional, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


@dataclass
class EvidenceSpan:
    span_id: str
    rule_family: str
    rationale_type: str
    source_path: str
    source_name: str
    section: str
    heading_level: int
    line_start: int
    line_end: int
    text: str
    matched_keywords: List[str]
    normalized_reason_categories: List[str]
    citation: str


RULE_SPECS: List[Dict[str, Any]] = [
    {
        "rule_id": "R001_public_erc20_entrypoint",
        "family": "public_erc20_entrypoint",
        "description": "Suppress access-control alerts on standard ERC-20 transfer entrypoints that are intentionally public.",
        "analyzers": ["access_control"],
        "categories": ["SC-02:access_control"],
        "reason_categories": ["intentional_public_api", "erc20_standard_behavior"],
        "title_any": ["transfer", "transferfrom", "unprotected"],
        "function_any": ["transfer", "transferFrom"],
        "text_markers": ["intentionally public", "standard erc-20", "false positives"],
    },
    {
        "rule_id": "R002_onlypool_or_equivalent_modifier",
        "family": "implementation_has_onlyPool_or_equivalent",
        "description": "Suppress access-control alerts when the implementation includes a pool-gating modifier missed by the analyzer.",
        "analyzers": ["access_control"],
        "categories": ["SC-02:access_control"],
        "reason_categories": ["modifier_blindness", "implementation_interface_mismatch"],
        "title_any": ["unprotected", "access control", "mint", "burn"],
        "function_any": ["mint", "burn", "transferUnderlyingTo"],
        "file_any": ["AToken.sol"],
        "text_markers": ["onlypool", "implementation does include", "interface definition analyzed"],
    },
    {
        "rule_id": "R003_duplicate_callback_cross_function_expansion",
        "family": "duplicate_callback_or_cross_function_expansion",
        "description": "Collapse duplicate reentrancy paths produced by callback-heavy or cross-function expansion when the report states they are over-reported.",
        "analyzers": ["reentrancy"],
        "categories": ["SC-01:reentrancy"],
        "reason_categories": ["duplicate_reporting", "callback_path_expansion"],
        "title_any": ["cei violation", "reentrancy", "cross-function", "callback"],
        "function_any": ["deposit", "flash", "uniswapV3FlashCallback", "depositBufferedEther"],
        "text_markers": ["duplicates", "over-reported", "cross-function reentrancy", "callback"],
    },
    {
        "rule_id": "R004_interface_or_declaration_only_source",
        "family": "interface_or_declaration_only_source",
        "description": "Suppress alerts rooted in interface declarations or declaration-only sources rather than executable implementations.",
        "analyzers": ["reentrancy", "access_control"],
        "categories": ["SC-01:reentrancy", "SC-02:access_control"],
        "reason_categories": ["interface_only_source", "declaration_only_artifact"],
        "title_any": ["reentrancy", "unprotected", "interface"],
        "file_any": ["Interface", "I"],
        "text_markers": ["interface declaration", "only the interface", "interface definition analyzed"],
    },
    {
        "rule_id": "R005_pure_or_view_non_stateful",
        "family": "pure_or_view_reentrancy_non_stateful",
        "description": "Downgrade or suppress reentrancy alerts on pure/view paths or non-stateful reads when the evidence explicitly frames them as scanner noise.",
        "analyzers": ["reentrancy"],
        "categories": ["SC-01:reentrancy"],
        "reason_categories": ["view_only_path", "non_stateful_read", "read_only_reentrancy_noise"],
        "title_any": ["read-only reentrancy", "stale data", "balanceOf"],
        "function_any": ["balanceOf", "getUserAccountData", "stEthPerToken", "tokensPerStEth"],
        "text_markers": ["pure/view functions", "view functions", "read-only reentrancy", "stale data"],
    },
    {
        "rule_id": "R006_constant_denominator",
        "family": "constant_denominator",
        "description": "Suppress division-by-zero alerts when the denominator is an immutable constant explicitly documented as non-zero.",
        "analyzers": ["arithmetic"],
        "categories": ["SC-06:arithmetic"],
        "reason_categories": ["constant_nonzero_denominator"],
        "title_any": ["division by zero", "potential division by zero"],
        "function_any": [],
        "text_markers": ["constant (10000) and cannot be zero", "cannot be zero", "basis_points is a constant", "10000 = 100%"],
    },
    {
        "rule_id": "R007_explicit_zero_guard_before_division",
        "family": "explicit_zero_guard_before_division",
        "description": "Suppress arithmetic zero-denominator alerts when the report points to an explicit pre-check guarding the divisor.",
        "analyzers": ["arithmetic"],
        "categories": ["SC-06:arithmetic"],
        "reason_categories": ["explicit_precondition_guard", "guarded_division"],
        "title_any": ["division by zero", "potential division by zero"],
        "function_any": [],
        "text_markers": ["zero-checks", "if (_totalShares == 0) return 0", "guard", "allows this"],
    },
    {
        "rule_id": "R008_fee_basis_point_denominator_pattern",
        "family": "fee_basis_point_denominator_pattern",
        "description": "Reclassify arithmetic alerts on basis-point fee denominators as low-noise constant-pattern cases unless a separate edge case is documented.",
        "analyzers": ["arithmetic"],
        "categories": ["SC-06:arithmetic"],
        "reason_categories": ["fee_denominator_pattern", "basis_points_constant"],
        "title_any": ["division by zero", "fee", "basis point", "hardcoded"],
        "function_any": [],
        "text_markers": ["basis_points", "max_fee_basis_points", "10000", "fee distribution"],
    },
    {
        "rule_id": "R009_trusted_architecture_assumption",
        "family": "trusted_architecture_assumption",
        "description": "Tag findings that depend on a documented trust boundary over designated architectural components rather than missing local validation.",
        "analyzers": ["access_control", "reentrancy"],
        "categories": ["SC-02:access_control", "SC-01:reentrancy"],
        "reason_categories": ["architecture_trust_assumption"],
        "title_any": ["unprotected", "reentrancy", "oracle", "trust"],
        "function_any": [],
        "text_markers": ["trust assumption", "immutable", "admin-gated", "protocol design choices"],
    },
]


KEYWORD_REASON_MAP: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bfalse positives?\b", re.I), "explicit_false_positive"),
    (re.compile(r"\bduplicates?\b|\bover-reported\b", re.I), "duplicate_reporting"),
    (re.compile(r"\bintentionally public\b|\bstandard erc-20\b", re.I), "intentional_public_api"),
    (re.compile(r"\bonlypool\b|\bmodifier\b", re.I), "modifier_blindness"),
    (re.compile(r"\binterface\b|\bdeclaration\b", re.I), "interface_only_source"),
    (re.compile(r"\bview functions?\b|\bpure/view\b|\bread-only reentrancy\b", re.I), "view_only_path"),
    (re.compile(r"\bcannot be zero\b|\bconstant\s*\(10000\)\b", re.I), "constant_nonzero_denominator"),
    (re.compile(r"\bzero-checks?\b|\breturn 0\b|\bguard\b", re.I), "guarded_division"),
    (re.compile(r"\bbasis[_ -]?points\b|\b10000\b", re.I), "basis_points_constant"),
    (re.compile(r"\btrust assumption\b|\bimmutable\b|\badmin-gated\b", re.I), "architecture_trust_assumption"),
]


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_markdown(path: Path) -> List[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def parse_markdown_sections(lines: List[str]) -> List[Dict[str, Any]]:
    sections: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    for idx, line in enumerate(lines, start=1):
        heading_match = re.match(r"^(#{1,6})\s+(.*\S)\s*$", line)
        if heading_match:
            if current is not None:
                current["line_end"] = idx - 1
                current["text"] = "\n".join(current["content_lines"]).strip()
                sections.append(current)
            current = {
                "heading": heading_match.group(2).strip(),
                "level": len(heading_match.group(1)),
                "line_start": idx,
                "line_end": idx,
                "content_lines": [],
            }
        else:
            if current is None:
                current = {
                    "heading": "Preamble",
                    "level": 0,
                    "line_start": 1,
                    "line_end": idx,
                    "content_lines": [],
                }
            current["content_lines"].append(line)
    if current is not None:
        current["line_end"] = len(lines)
        current["text"] = "\n".join(current["content_lines"]).strip()
        sections.append(current)
    return sections


def sentence_split(text: str) -> List[str]:
    chunks = re.split(r"(?<=[.!?])\s+(?=[A-Z`*])|\n{2,}", text)
    return [chunk.strip() for chunk in chunks if chunk.strip()]


def window_text(lines: List[str], start: int, end: int, pad: int = 1) -> Tuple[int, int, str]:
    lo = max(1, start - pad)
    hi = min(len(lines), end + pad)
    text = "\n".join(lines[lo - 1 : hi]).strip()
    return lo, hi, text


def infer_rule_families(text: str) -> List[str]:
    lowered = text.lower()
    families: List[str] = []
    for spec in RULE_SPECS:
        markers = spec.get("text_markers", [])
        if any(marker.lower() in lowered for marker in markers):
            families.append(spec["family"])
            continue
        if spec["family"] == "public_erc20_entrypoint" and "transfer" in lowered and "intentionally public" in lowered:
            families.append(spec["family"])
        elif spec["family"] == "implementation_has_onlyPool_or_equivalent" and "onlypool" in lowered:
            families.append(spec["family"])
        elif spec["family"] == "duplicate_callback_or_cross_function_expansion" and ("cross-function" in lowered or "duplicates" in lowered):
            families.append(spec["family"])
        elif spec["family"] == "interface_or_declaration_only_source" and "interface" in lowered:
            families.append(spec["family"])
        elif spec["family"] == "pure_or_view_reentrancy_non_stateful" and ("view function" in lowered or "read-only reentrancy" in lowered):
            families.append(spec["family"])
        elif spec["family"] == "constant_denominator" and ("cannot be zero" in lowered or "constant (10000)" in lowered):
            families.append(spec["family"])
        elif spec["family"] == "explicit_zero_guard_before_division" and ("zero-checks" in lowered or "return 0" in lowered):
            families.append(spec["family"])
        elif spec["family"] == "fee_basis_point_denominator_pattern" and ("basis_points" in lowered or "10000" in lowered):
            families.append(spec["family"])
        elif spec["family"] == "trusted_architecture_assumption" and ("trust assumption" in lowered or "immutable" in lowered or "admin-gated" in lowered):
            families.append(spec["family"])
    unique: List[str] = []
    for family in families:
        if family not in unique:
            unique.append(family)
    return unique


def infer_reason_categories(text: str) -> List[str]:
    categories: List[str] = []
    for pattern, label in KEYWORD_REASON_MAP:
        if pattern.search(text):
            categories.append(label)
    return categories


def extract_spans_from_source(path: Path) -> List[EvidenceSpan]:
    lines = read_markdown(path)
    sections = parse_markdown_sections(lines)
    spans: List[EvidenceSpan] = []
    seen = set()
    counter = 0
    for section in sections:
        section_text = section.get("text", "")
        candidates = sentence_split(section_text)
        for sentence in candidates:
            lowered = sentence.lower()
            if not any(
                token in lowered
                for token in [
                    "false positive",
                    "duplicates",
                    "duplicate",
                    "intentionally public",
                    "onlypool",
                    "interface declaration",
                    "only the interface",
                    "interface definition analyzed",
                    "view function",
                    "pure/view",
                    "read-only reentrancy",
                    "cannot be zero",
                    "constant (10000)",
                    "zero-check",
                    "return 0",
                    "trust assumption",
                    "admin-gated",
                    "immutable",
                    "over-reported",
                ]
            ):
                continue
            rule_families = infer_rule_families(sentence)
            reason_categories = infer_reason_categories(sentence)
            if not rule_families and not reason_categories:
                continue
            matched_line_numbers = [
                i
                for i in range(section["line_start"], section["line_end"] + 1)
                if sentence[:80].strip() and sentence[:80].strip() in lines[i - 1]
            ]
            if matched_line_numbers:
                start_line = min(matched_line_numbers)
                end_line = max(matched_line_numbers)
            else:
                start_line = section["line_start"]
                end_line = min(section["line_end"], section["line_start"] + max(2, sentence.count("\n")))
            start_line, end_line, text = window_text(lines, start_line, end_line, pad=1)
            key = (path.as_posix(), start_line, end_line, tuple(rule_families))
            if key in seen:
                continue
            seen.add(key)
            counter += 1
            for family in rule_families or ["unclassified"]:
                matched_keywords = [
                    label for pattern, label in KEYWORD_REASON_MAP if pattern.search(text)
                ]
                span = EvidenceSpan(
                    span_id=f"span_{counter:03d}_{slugify(family)}",
                    rule_family=family,
                    rationale_type="explicit_report_rationale" if "false positive" in lowered or "duplicates" in lowered or "over-reported" in lowered else "supporting_context",
                    source_path=path.as_posix(),
                    source_name=path.name,
                    section=section["heading"],
                    heading_level=section["level"],
                    line_start=start_line,
                    line_end=end_line,
                    text=text,
                    matched_keywords=sorted(set(matched_keywords)),
                    normalized_reason_categories=sorted(set(reason_categories)),
                    citation=f"{path.name}:{start_line}-{end_line}",
                )
                spans.append(span)
    return spans


def resolve_inputs(base_dir: Path) -> Dict[str, Path]:
    project_root = base_dir.resolve().parents[1]
    candidates = {
        "normalized_findings": [
            base_dir / "task_01/normalized_findings.json",
            base_dir.parent / "task_01/normalized_findings.json",
            project_root / "exp/task_01/normalized_findings.json",
        ],
        "summary": [
            base_dir / "../blockchain-security/findings/summary.md",
            project_root.parent / "blockchain-security/findings/summary.md",
            Path("/home/biostar/work/projects/blockchain-security/findings/summary.md"),
        ],
        "lido_report": [
            base_dir / "../blockchain-security/reports/01_lido_audit.md",
            project_root.parent / "blockchain-security/reports/01_lido_audit.md",
            Path("/home/biostar/work/projects/blockchain-security/reports/01_lido_audit.md"),
        ],
        "aave_report": [
            base_dir / "../blockchain-security/reports/02_aave_audit.md",
            project_root.parent / "blockchain-security/reports/02_aave_audit.md",
            Path("/home/biostar/work/projects/blockchain-security/reports/02_aave_audit.md"),
        ],
    }
    resolved: Dict[str, Path] = {}
    for key, paths in candidates.items():
        for path in paths:
            if path.exists():
                resolved[key] = path.resolve()
                break
    return resolved


def match_rule_to_finding(spec: Dict[str, Any], finding: Dict[str, Any]) -> bool:
    analyzer = normalize_text(finding.get("analyzer")).lower()
    category = normalize_text(finding.get("category"))
    title = normalize_text(finding.get("title")).lower()
    function = normalize_text(finding.get("function")).lower()
    file_name = Path(normalize_text(finding.get("file"))).name.lower()

    analyzers = [a.lower() for a in spec.get("analyzers", [])]
    if analyzers and analyzer not in analyzers:
        return False

    categories = spec.get("categories", [])
    if categories and category not in categories:
        return False

    title_any = [t.lower() for t in spec.get("title_any", []) if t]
    if title_any and not any(token in title for token in title_any):
        return False

    function_any = [f.lower() for f in spec.get("function_any", []) if f]
    if function_any and function and not any(token.lower() == function or token.lower() in function for token in function_any):
        return False
    if function_any and not function:
        return False

    file_any = [f.lower() for f in spec.get("file_any", []) if f]
    if file_any and not any(token in file_name for token in file_any):
        return False

    if spec["family"] == "public_erc20_entrypoint":
        return (
            analyzer == "access_control"
            and function in {"transfer", "transferfrom"}
            and "unprotected sensitive function" in title
        )

    if spec["family"] == "implementation_has_onlyPool_or_equivalent":
        return (
            analyzer == "access_control"
            and file_name == "atoken.sol".lower()
            and function in {"mint", "burn", "transferunderlyingto"}
            and "unprotected sensitive function" in title
        )

    if spec["family"] == "duplicate_callback_or_cross_function_expansion":
        return analyzer == "reentrancy" and (
            "cei violation" in title
            and (
                "flash" in function
                or "callback" in title
                or function in {"deposit", "depositbufferedether", "flashloan", "flashloansimple", "uniswapv3flashcallback"}
            )
        )

    if spec["family"] == "interface_or_declaration_only_source":
        if "interface" not in title and not file_name.startswith("i"):
            return False
        return analyzer in {"reentrancy", "access_control"}

    if spec["family"] == "pure_or_view_reentrancy_non_stateful":
        return analyzer == "reentrancy" and (
            "read-only reentrancy risk" in title
            or function in {"balanceof", "getuseraccountdata", "_calculateuseraccountdata", "stethpertoken", "tokenspersteth"}
        )

    if spec["family"] == "constant_denominator":
        return analyzer == "arithmetic" and (
            "potential division by zero" in title
            and any(token in title for token in ["/ fee_denominator", "/ basis_points", "/ percentage_factor", "/ ray", "/ 1e6)"])
        )

    if spec["family"] == "explicit_zero_guard_before_division":
        return analyzer == "arithmetic" and (
            "potential division by zero" in title
            and any(token in title for token in ["/ expscale", "/ exchangeRateMantissa".lower(), "/ total_supply"])
        )

    if spec["family"] == "fee_basis_point_denominator_pattern":
        return analyzer == "arithmetic" and (
            any(token in title for token in ["/ fee_denominator", "/ basis_points", "/ percentage_factor"])
            or "hardcoded 6 decimals assumption" in title
            or "hardcoded 18 decimals assumption" in title
        )

    if spec["family"] == "trusted_architecture_assumption":
        return analyzer == "access_control" and (
            "unprotected sensitive function" in title
            and function in {"mint", "burn", "transferunderlyingto", "mintallowed", "mintverify", "transferallowed"}
        )

    return True


def build_rule_taxonomy(
    spans: List[EvidenceSpan], findings: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    spans_by_family: Dict[str, List[EvidenceSpan]] = defaultdict(list)
    for span in spans:
        spans_by_family[span.rule_family].append(span)

    rule_taxonomy: List[Dict[str, Any]] = []
    candidate_examples: List[Dict[str, Any]] = []
    research_seeds: List[Dict[str, Any]] = []

    for spec in RULE_SPECS:
        family = spec["family"]
        family_spans = spans_by_family.get(family, [])
        matched_findings = [f for f in findings if match_rule_to_finding(spec, f)]
        top_protocols = Counter(normalize_text(f.get("protocol")) for f in matched_findings)
        evidence_citations = [
            {
                "citation": span.citation,
                "source_path": span.source_path,
                "section": span.section,
                "reason_categories": span.normalized_reason_categories,
            }
            for span in family_spans[:8]
        ]
        predicate_signals = {
            "analyzers": spec["analyzers"],
            "categories": spec["categories"],
            "title_contains_any": spec.get("title_any", []),
            "function_contains_any": spec.get("function_any", []),
            "file_contains_any": spec.get("file_any", []),
            "supporting_text_markers": spec.get("text_markers", []),
        }
        rule_taxonomy.append(
            {
                "rule_id": spec["rule_id"],
                "family": family,
                "description": spec["description"],
                "rationale_text": family_spans[0].text if family_spans else "",
                "target_analyzers": spec["analyzers"],
                "target_categories": spec["categories"],
                "predicate_signals": predicate_signals,
                "normalized_reason_categories": spec["reason_categories"],
                "evidence_citations": evidence_citations,
                "evidence_count": len(family_spans),
                "candidate_match_count": len(matched_findings),
                "candidate_protocols": [
                    {"protocol": protocol, "count": count}
                    for protocol, count in top_protocols.most_common()
                    if protocol
                ],
                "deterministic": True,
                "ready_for_programmatic_matching": bool(evidence_citations),
            }
        )

        example_rows = []
        for finding in matched_findings[:12]:
            example_rows.append(
                {
                    "alert_id": finding.get("alert_id"),
                    "protocol": finding.get("protocol"),
                    "analyzer": finding.get("analyzer"),
                    "category": finding.get("category"),
                    "title": finding.get("title"),
                    "function": finding.get("function"),
                    "file": finding.get("file"),
                    "line_start": finding.get("line_start"),
                    "line_end": finding.get("line_end"),
                }
            )
        candidate_examples.append(
            {
                "rule_id": spec["rule_id"],
                "family": family,
                "example_count": len(matched_findings),
                "examples": example_rows,
                "evidence_citations": [span.citation for span in family_spans[:5]],
            }
        )

    empty_families = [row["family"] for row in rule_taxonomy if row["candidate_match_count"] == 0]
    if empty_families:
        research_seeds.append(
            {
                "title": "Taxonomy families with report evidence but zero normalized alert matches",
                "summary": "Several rule families are supported by local report text but do not match the current normalized findings schema, suggesting either upstream normalization drift or missing scanner inventories for those families.",
                "seed_type": "schema_gap",
                "trigger": {"families": empty_families},
                "follow_up_questions": [
                    "Are additional protocol findings missing from normalized_findings.json?",
                    "Did upstream normalization collapse interface-only or trust-boundary alerts into other categories?",
                    "Would matching on raw scanner output recover these families more faithfully?",
                ],
                "tags": ["taxonomy", "false-positive-boundaries", "schema-drift", "blockchain-security"],
                "confidence": "medium",
                "evidence_paths": ["rule_taxonomy.json", "audit_rationale_spans.json", "../task_01/normalized_findings.json"],
            }
        )
    return rule_taxonomy, candidate_examples, research_seeds


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    results: Dict[str, Any] = {
        "status": "started",
        "base_dir": base_dir.as_posix(),
        "outputs": {},
        "input_resolution": {},
        "metrics": {},
        "errors": [],
    }
    try:
        safe_print("Resolving inputs...")
        resolved = resolve_inputs(base_dir)
        results["input_resolution"] = {k: v.as_posix() for k, v in resolved.items()}
        required = ["normalized_findings", "summary", "lido_report", "aave_report"]
        missing = [key for key in required if key not in resolved]
        if missing:
            raise FileNotFoundError(f"Missing required inputs: {missing}")

        safe_print("Loading normalized findings...")
        findings_obj = load_json(resolved["normalized_findings"])
        if not isinstance(findings_obj, list):
            raise TypeError("normalized_findings.json must be a list")
        findings = [row for row in findings_obj if isinstance(row, dict)]
        results["metrics"]["normalized_findings_count"] = len(findings)
        results["metrics"]["available_finding_keys"] = sorted(
            {key for row in findings[:50] for key in row.keys()}
        )
        results["metrics"]["finding_analyzer_counts"] = Counter(
            normalize_text(row.get("analyzer")) for row in findings
        )

        safe_print("Extracting rationale spans from markdown reports...")
        source_paths = [resolved["summary"], resolved["lido_report"], resolved["aave_report"]]
        all_spans: List[EvidenceSpan] = []
        for source_path in source_paths:
            source_spans = extract_spans_from_source(source_path)
            safe_print(f"  {source_path.name}: {len(source_spans)} rationale spans")
            all_spans.extend(source_spans)

        span_rows = [
            {
                "span_id": span.span_id,
                "rule_family": span.rule_family,
                "rationale_type": span.rationale_type,
                "source_path": span.source_path,
                "source_name": span.source_name,
                "section": span.section,
                "heading_level": span.heading_level,
                "line_start": span.line_start,
                "line_end": span.line_end,
                "citation": span.citation,
                "matched_keywords": span.matched_keywords,
                "normalized_reason_categories": span.normalized_reason_categories,
                "text": span.text,
            }
            for span in all_spans
        ]

        safe_print("Building rule taxonomy and candidate examples...")
        rule_taxonomy, candidate_examples, research_seeds = build_rule_taxonomy(all_spans, findings)

        audit_rationale_path = base_dir / "audit_rationale_spans.json"
        rule_taxonomy_path = base_dir / "rule_taxonomy.json"
        candidate_examples_path = base_dir / "rule_candidate_examples.json"
        results_path = base_dir / "results.json"

        audit_rationale_path.write_text(json.dumps(span_rows, indent=2), encoding="utf-8")
        rule_taxonomy_path.write_text(json.dumps(rule_taxonomy, indent=2), encoding="utf-8")
        candidate_examples_path.write_text(json.dumps(candidate_examples, indent=2), encoding="utf-8")

        if research_seeds:
            research_seed_path = base_dir / "research_seeds.json"
            research_seed_path.write_text(json.dumps(research_seeds, indent=2), encoding="utf-8")
            results["outputs"]["research_seeds"] = research_seed_path.name
            results["research_seeds"] = research_seeds

        results["status"] = "ok"
        results["outputs"].update(
            {
                "rule_taxonomy": rule_taxonomy_path.name,
                "audit_rationale_spans": audit_rationale_path.name,
                "rule_candidate_examples": candidate_examples_path.name,
            }
        )
        family_counts = Counter(span.rule_family for span in all_spans)
        results["metrics"].update(
            {
                "rationale_span_count": len(all_spans),
                "rule_family_span_counts": dict(family_counts),
                "rule_family_count": len(rule_taxonomy),
                "families_with_evidence": sum(1 for row in rule_taxonomy if row["evidence_count"] > 0),
                "families_with_candidate_examples": sum(1 for row in rule_taxonomy if row["candidate_match_count"] > 0),
                "rule_candidate_match_counts": {
                    row["rule_id"]: row["candidate_match_count"] for row in rule_taxonomy
                },
            }
        )
        results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
        safe_print("Completed successfully.")
        return 0
    except Exception as exc:
        results["status"] = "error"
        results["errors"].append({"type": type(exc).__name__, "message": str(exc)})
        results["traceback"] = traceback.format_exc()
        (base_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        safe_print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())