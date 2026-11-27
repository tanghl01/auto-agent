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
import os
import sys
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    return str(value)


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True, default=json_default), encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    rows = list(rows)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = sorted({key for row in rows for key in row.keys()})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def load_csv(path: Path) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    safe_print(f"[load] csv {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [dict(row) for row in reader]
        columns = list(reader.fieldnames or [])
    schema = inspect_columns(columns)
    safe_print(f"[schema] {path.name}: {columns}")
    return rows, schema


def load_json(path: Path) -> Tuple[Any, Dict[str, Any]]:
    safe_print(f"[load] json {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list) and payload and isinstance(payload[0], dict):
        columns = sorted({key for row in payload for key in row.keys()})
    elif isinstance(payload, dict):
        columns = sorted(payload.keys())
    else:
        columns = []
    schema = inspect_columns(columns)
    if columns:
        safe_print(f"[schema] {path.name}: {columns}")
    return payload, schema


def inspect_columns(columns: Sequence[str]) -> Dict[str, Any]:
    families = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        matches = sorted(col for col in columns if col.startswith(prefix))
        if matches:
            families[prefix] = matches
    return {"columns": list(columns), "metric_families": families}


def infer_paths() -> Dict[str, Path]:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    if task_dir.name.endswith("_task_03"):
        prefix = task_dir.name[: -len("_task_03")]
        task01_dir = exp_dir / f"{prefix}_task_01"
        task02_dir = exp_dir / f"{prefix}_task_02"
    else:
        raise RuntimeError(f"Cannot derive sibling task directories from {task_dir.name}")
    project_root = task_dir.parents[1]
    return {
        "project_root": project_root,
        "exp_dir": exp_dir,
        "task_dir": task_dir,
        "task01_dir": task01_dir,
        "task02_dir": task02_dir,
        "figures_dir": task_dir / "figures",
    }


def to_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except Exception:
        return None


def to_int(value: Any) -> Optional[int]:
    numeric = to_float(value)
    if numeric is None:
        return None
    return int(round(numeric))


def clean_text(value: Any) -> str:
    return str(value or "").strip()


def choose_keys(columns: Sequence[str]) -> List[str]:
    ordered = ["model", "dataset", "prompt_style", "decoding", "model_role"]
    return [key for key in ordered if key in columns]


def condition_key(row: Dict[str, Any], keys: Sequence[str]) -> Tuple[str, ...]:
    return tuple(clean_text(row.get(key)) for key in keys)


def mean(values: Iterable[float]) -> Optional[float]:
    seq = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not seq:
        return None
    return sum(seq) / len(seq)


def sample_std(values: Iterable[float]) -> Optional[float]:
    seq = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    n = len(seq)
    if n < 2:
        return 0.0 if n == 1 else None
    mu = sum(seq) / n
    return math.sqrt(sum((v - mu) ** 2 for v in seq) / (n - 1))


def t_critical_95(df: int) -> float:
    lookup = {
        1: 12.706,
        2: 4.303,
        3: 3.182,
        4: 2.776,
        5: 2.571,
        6: 2.447,
        7: 2.365,
        8: 2.306,
        9: 2.262,
        10: 2.228,
        11: 2.201,
        12: 2.179,
        13: 2.160,
        14: 2.145,
        15: 2.131,
        16: 2.120,
        17: 2.110,
        18: 2.101,
        19: 2.093,
        20: 2.086,
        21: 2.080,
        22: 2.074,
        23: 2.069,
        24: 2.064,
        25: 2.060,
        26: 2.056,
        27: 2.052,
        28: 2.048,
        29: 2.045,
        30: 2.042,
    }
    if df <= 0:
        return 1.96
    if df in lookup:
        return lookup[df]
    return 1.96


def confidence_interval(values: Iterable[float]) -> Tuple[Optional[float], Optional[float], Optional[float], int]:
    seq = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    n = len(seq)
    if n == 0:
        return None, None, None, 0
    mu = sum(seq) / n
    if n == 1:
        return mu, mu, mu, 1
    sd = sample_std(seq)
    if sd is None:
        return mu, None, None, n
    half_width = t_critical_95(n - 1) * sd / math.sqrt(n)
    return mu, mu - half_width, mu + half_width, n


def round_or_none(value: Optional[float], digits: int = 6) -> Optional[float]:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), digits)


def pretty_condition_label(row: Dict[str, Any]) -> str:
    parts = [clean_text(row.get("model"))]
    role = clean_text(row.get("model_role"))
    if role:
        parts.append(role)
    dataset = clean_text(row.get("dataset"))
    if dataset:
        parts.append(dataset)
    prompt_style = clean_text(row.get("prompt_style"))
    if prompt_style:
        parts.append(prompt_style)
    decoding = clean_text(row.get("decoding"))
    if decoding:
        parts.append(decoding)
    return " | ".join(part for part in parts if part)


def metric_display_name(metric: str) -> str:
    overrides = {
        "answer_rate": "Answer Rate",
        "parseable_output": "Parseability",
        "parseability": "Parseability",
        "exact_schema_compliance": "Schema Compliance",
        "exact_match": "Exact Match",
        "truncation_rate": "Truncation Rate",
        "input_tokens": "Input Tokens",
        "output_tokens": "Output Tokens",
        "total_tokens": "Total Tokens",
        "prompt_length_chars": "Prompt Chars",
        "output_length_chars": "Output Chars",
        "generation_error_count": "Generation Errors",
        "marker_rate": "Marker Rate",
    }
    return overrides.get(metric, metric.replace("_", " ").title())


def latex_escape(text: Any) -> str:
    value = str(text)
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
    for old, new in replacements.items():
        value = value.replace(old, new)
    return value


def format_num(value: Optional[float], digits: int = 3) -> str:
    if value is None or not math.isfinite(value):
        return ""
    return f"{value:.{digits}f}"


def load_all_artifacts(paths: Dict[str, Path]) -> Dict[str, Any]:
    task01_dir = paths["task01_dir"]
    task02_dir = paths["task02_dir"]
    artifacts = {}
    artifacts["task01_condition"], artifacts["task01_condition_schema"] = load_csv(task01_dir / "per_condition_metrics.csv")
    artifacts["task01_seed"], artifacts["task01_seed_schema"] = load_csv(task01_dir / "per_seed_metrics.csv")
    artifacts["task01_examples"], artifacts["task01_examples_schema"] = load_json(task01_dir / "per_example_results.json")
    artifacts["task01_results"], artifacts["task01_results_schema"] = load_json(task01_dir / "results.json")
    artifacts["task02_condition"], artifacts["task02_condition_schema"] = load_csv(task02_dir / "outputs" / "per_condition_metrics.csv")
    artifacts["task02_seed"], artifacts["task02_seed_schema"] = load_csv(task02_dir / "outputs" / "per_seed_metrics.csv")
    artifacts["task02_examples"], artifacts["task02_examples_schema"] = load_json(task02_dir / "outputs" / "per_example_results.json")
    artifacts["task02_compact"], artifacts["task02_compact_schema"] = load_csv(task02_dir / "outputs" / "compact_baseline_table.csv")
    artifacts["task02_comparison"], artifacts["task02_comparison_schema"] = load_csv(task02_dir / "outputs" / "baseline_comparison_table.csv")
    artifacts["task02_results"], artifacts["task02_results_schema"] = load_json(task02_dir / "results.json")
    return artifacts


def summarize_examples(
    examples: Sequence[Dict[str, Any]],
    source_task: str,
    preferred_metrics: Sequence[str],
) -> Dict[Tuple[str, ...], Dict[str, Any]]:
    if not examples:
        return {}
    columns = sorted({key for row in examples for key in row.keys()})
    keys = choose_keys(columns)
    present_metrics = [metric for metric in preferred_metrics if metric in columns]
    grouped: Dict[Tuple[str, ...], Dict[str, Any]] = {}
    bucket_values: Dict[Tuple[str, ...], Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    bucket_meta: Dict[Tuple[str, ...], Dict[str, Any]] = {}
    invalid_counts: Dict[Tuple[str, ...], Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in examples:
        key = condition_key(row, keys)
        bucket_meta[key] = {field: clean_text(row.get(field)) for field in keys}
        for metric in present_metrics:
            numeric = to_float(row.get(metric))
            if numeric is not None:
                bucket_values[key][metric].append(numeric)
        category = clean_text(row.get("invalid_output_category"))
        if category:
            invalid_counts[key][category] += 1
    for key, metric_map in bucket_values.items():
        record = dict(bucket_meta.get(key, {}))
        record["source_task"] = source_task
        record["n_examples"] = len(next(iter(metric_map.values()))) if metric_map else 0
        record["invalid_output_counts"] = dict(sorted(invalid_counts.get(key, {}).items()))
        for metric, values in metric_map.items():
            record[metric] = round_or_none(mean(values))
        input_tokens = record.get("input_tokens")
        output_tokens = record.get("output_tokens")
        if input_tokens is not None and output_tokens is not None:
            record["total_tokens"] = round_or_none(input_tokens + output_tokens)
        parseability = record.get("parseability")
        if parseability is None and record.get("parseable_output") is not None:
            record["parseability"] = record["parseable_output"]
        schema = record.get("exact_schema_compliance")
        exact = record.get("exact_match")
        answer = record.get("answer_rate")
        if parseability is not None and schema is not None:
            record["schema_given_parseable_gap"] = round_or_none(parseability - schema)
        if schema not in (None, 0) and exact is not None:
            record["correct_given_schema"] = round_or_none(exact / schema)
        if answer not in (None, 0) and exact is not None:
            record["correct_given_answer"] = round_or_none(exact / answer)
        grouped[key] = record
    return grouped


def summarize_seeds(
    seed_rows: Sequence[Dict[str, Any]],
    source_task: str,
    preferred_metrics: Sequence[str],
) -> Dict[Tuple[str, ...], Dict[str, Any]]:
    if not seed_rows:
        return {}
    columns = sorted({key for row in seed_rows for key in row.keys()})
    keys = choose_keys(columns)
    present_metrics = [metric for metric in preferred_metrics if metric in columns]
    bucket_values: Dict[Tuple[str, ...], Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))
    bucket_meta: Dict[Tuple[str, ...], Dict[str, Any]] = {}
    for row in seed_rows:
        key = condition_key(row, keys)
        bucket_meta[key] = {field: clean_text(row.get(field)) for field in keys}
        for metric in present_metrics:
            numeric = to_float(row.get(metric))
            if numeric is not None:
                bucket_values[key][metric].append(numeric)
    summaries = {}
    for key, metric_map in bucket_values.items():
        summary = dict(bucket_meta.get(key, {}))
        summary["source_task"] = source_task
        metric_count = 0
        for metric, values in metric_map.items():
            mu, lo, hi, n = confidence_interval(values)
            summary[f"{metric}_seed_mean"] = round_or_none(mu)
            summary[f"{metric}_ci_low"] = round_or_none(lo)
            summary[f"{metric}_ci_high"] = round_or_none(hi)
            summary[f"{metric}_n_seeds"] = n
            metric_count = max(metric_count, n)
        summary["n_seeds"] = metric_count
        summaries[key] = summary
    return summaries


def summarize_conditions(
    condition_rows: Sequence[Dict[str, Any]],
    source_task: str,
    preferred_metrics: Sequence[str],
) -> Dict[Tuple[str, ...], Dict[str, Any]]:
    if not condition_rows:
        return {}
    columns = sorted({key for row in condition_rows for key in row.keys()})
    keys = choose_keys(columns)
    present_metrics = [metric for metric in preferred_metrics if metric in columns]
    grouped = {}
    for row in condition_rows:
        key = condition_key(row, keys)
        summary = {field: clean_text(row.get(field)) for field in keys}
        summary["source_task"] = source_task
        for metric in present_metrics:
            numeric = to_float(row.get(metric))
            if numeric is not None:
                summary[metric] = round_or_none(numeric)
            if f"{metric}_seed_std" in row:
                summary[f"{metric}_seed_std"] = round_or_none(to_float(row.get(f"{metric}_seed_std")))
        for extra in ("n_seeds", "n_examples_per_seed_mean", "generation_error_count_total", "invalid_count__generation_error", "zero_token_anomalies_total"):
            if extra in row:
                numeric = to_float(row.get(extra))
                summary[extra] = round_or_none(numeric)
        input_tokens = summary.get("input_tokens")
        output_tokens = summary.get("output_tokens")
        if input_tokens is not None and output_tokens is not None:
            summary["total_tokens"] = round_or_none(input_tokens + output_tokens)
        parseability = summary.get("parseability")
        schema = summary.get("exact_schema_compliance")
        exact = summary.get("exact_match")
        answer = summary.get("answer_rate")
        if parseability is not None and schema is not None:
            summary["schema_given_parseable_gap"] = round_or_none(parseability - schema)
        if schema not in (None, 0) and exact is not None:
            summary["correct_given_schema"] = round_or_none(exact / schema)
        if answer not in (None, 0) and exact is not None:
            summary["correct_given_answer"] = round_or_none(exact / answer)
        grouped[key] = summary
    return grouped


def merge_summaries(
    condition_summary: Dict[Tuple[str, ...], Dict[str, Any]],
    seed_summary: Dict[Tuple[str, ...], Dict[str, Any]],
    example_summary: Dict[Tuple[str, ...], Dict[str, Any]],
) -> List[Dict[str, Any]]:
    merged_rows: List[Dict[str, Any]] = []
    for key in sorted(set(condition_summary) | set(seed_summary) | set(example_summary)):
        row: Dict[str, Any] = {}
        for source in (condition_summary.get(key, {}), seed_summary.get(key, {}), example_summary.get(key, {})):
            for name, value in source.items():
                if name in row and row[name] not in ("", None) and value not in ("", None) and row[name] != value:
                    if f"{name}_condition" not in row:
                        row[f"{name}_condition"] = row[name]
                    row[f"{name}_aux"] = value
                else:
                    row[name] = value
        row["condition_label"] = pretty_condition_label(row)
        merged_rows.append(row)
    merged_rows.sort(
        key=lambda item: (
            clean_text(item.get("source_task")),
            clean_text(item.get("dataset")),
            clean_text(item.get("model")),
            clean_text(item.get("model_role")),
            clean_text(item.get("prompt_style")),
            clean_text(item.get("decoding")),
        )
    )
    return merged_rows


def build_main_results_table(summary_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    metrics = [
        "exact_match",
        "answer_rate",
        "parseability",
        "exact_schema_compliance",
        "truncation_rate",
        "input_tokens",
        "output_tokens",
        "total_tokens",
    ]
    rows = []
    for row in summary_rows:
        item = {
            "source_task": row.get("source_task"),
            "model": row.get("model"),
            "model_role": row.get("model_role"),
            "dataset": row.get("dataset"),
            "prompt_style": row.get("prompt_style"),
            "decoding": row.get("decoding"),
            "condition_label": row.get("condition_label"),
            "n_seeds": row.get("n_seeds"),
            "n_examples": row.get("n_examples") or row.get("n_examples_per_seed_mean"),
        }
        for metric in metrics:
            item[metric] = row.get(metric)
            item[f"{metric}_ci_low"] = row.get(f"{metric}_ci_low")
            item[f"{metric}_ci_high"] = row.get(f"{metric}_ci_high")
        item["correct_given_schema"] = row.get("correct_given_schema")
        item["correct_given_answer"] = row.get("correct_given_answer")
        item["schema_given_parseable_gap"] = row.get("schema_given_parseable_gap")
        rows.append(item)
    return rows


def build_claim_summary(summary_rows: Sequence[Dict[str, Any]], comparison_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    claims: List[Dict[str, Any]] = []
    exact_values = [to_float(row.get("exact_match")) for row in summary_rows]
    schema_values = [to_float(row.get("exact_schema_compliance")) for row in summary_rows]
    total_values = [to_float(row.get("total_tokens")) for row in summary_rows]
    prompt_styles = sorted({clean_text(row.get("prompt_style")) for row in summary_rows if clean_text(row.get("prompt_style"))})
    if exact_values and all((value or 0.0) == 0.0 for value in exact_values):
        claims.append(
            {
                "claim_id": "C1",
                "status": "confirmatory",
                "finding": "All synthesized rerun conditions have zero exact-match accuracy.",
                "evidence_basis": "final combined condition summary",
            }
        )
    if schema_values and all((value or 0.0) == 0.0 for value in schema_values):
        claims.append(
            {
                "claim_id": "C2",
                "status": "confirmatory",
                "finding": "All synthesized rerun conditions have zero schema-compliance / adherence.",
                "evidence_basis": "final combined condition summary",
            }
        )
    if total_values and prompt_styles:
        claims.append(
            {
                "claim_id": "C3",
                "status": "confirmatory",
                "finding": "Prompt-format conditions differ in total-token cost and are directly visualized against accuracy and truncation.",
                "evidence_basis": "length-efficiency and truncation figures",
            }
        )
    delta_columns = sorted(
        {
            key
            for row in comparison_rows
            for key in row.keys()
            if key.startswith("delta_") or "_delta_" in key
        }
    )
    zero_delta_columns = []
    for column in delta_columns:
        values = [to_float(row.get(column)) for row in comparison_rows]
        finite = [value for value in values if value is not None]
        if finite and all(value == 0.0 for value in finite):
            zero_delta_columns.append(column)
    if zero_delta_columns:
        claims.append(
            {
                "claim_id": "C4",
                "status": "confirmatory",
                "finding": "Instruction-versus-base comparison deltas are zero for the discovered reported metrics in the rerun artifact.",
                "evidence_basis": ", ".join(zero_delta_columns[:6]),
            }
        )
    claims.append(
        {
            "claim_id": "D1",
            "status": "descriptive",
            "finding": "Any narrative about adherence causing accuracy changes should be treated as descriptive only unless supported by nonzero variation in future reruns.",
            "evidence_basis": "current rerun has no positive adherence/correctness mass",
        }
    )
    claims.append(
        {
            "claim_id": "R1",
            "status": "remove",
            "finding": "Mechanism claims about compressed or verbose reasoning preserving correctness should be removed from the manuscript for this rerun package.",
            "evidence_basis": "no observed correctness or adherence support in the current synthesis",
        }
    )
    return claims


def build_instruction_delta_table(comparison_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for row in comparison_rows:
        base = {
            "dataset": row.get("dataset"),
            "prompt_style": row.get("prompt_style"),
            "decoding": row.get("decoding"),
            "base_model": row.get("base_model"),
            "instruction_model": row.get("instruction_model"),
        }
        for key, value in row.items():
            if key.startswith("delta_") or "_delta_" in key:
                base[key] = round_or_none(to_float(value))
        rows.append(base)
    rows.sort(
        key=lambda item: (
            clean_text(item.get("dataset")),
            clean_text(item.get("prompt_style")),
            clean_text(item.get("decoding")),
            clean_text(item.get("base_model")),
        )
    )
    return rows


def build_latex_table(rows: Sequence[Dict[str, Any]], max_rows: int = 18) -> str:
    headers = [
        "dataset",
        "model",
        "model_role",
        "prompt_style",
        "decoding",
        "exact_match",
        "exact_schema_compliance",
        "truncation_rate",
        "total_tokens",
    ]
    available = [header for header in headers if any(header in row for row in rows)]
    lines = [
        r"\begin{tabular}{%s}" % ("l" * len(available)),
        r"\hline",
        " & ".join(latex_escape(metric_display_name(header)) for header in available) + r" \\",
        r"\hline",
    ]
    for row in list(rows)[:max_rows]:
        values = []
        for header in available:
            value = row.get(header)
            if isinstance(value, float):
                values.append(format_num(value))
            else:
                values.append(latex_escape(value))
        lines.append(" & ".join(values) + r" \\")
    lines.append(r"\hline")
    lines.append(r"\end{tabular}")
    return "\n".join(lines) + "\n"


def svg_escape(text: Any) -> str:
    value = str(text)
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def color_for_prompt(prompt_style: str) -> str:
    mapping = {
        "direct": "#1f77b4",
        "verbose_cot": "#d62728",
        "compressed_cot": "#2ca02c",
    }
    return mapping.get(prompt_style, "#6b7280")


def color_for_role(role: str) -> str:
    mapping = {
        "base": "#4c78a8",
        "instruction_tuned": "#f58518",
        "": "#6b7280",
    }
    return mapping.get(role, "#6b7280")


def svg_begin(width: int, height: int, title: str) -> List[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<title>{svg_escape(title)}</title>',
        '<rect x="0" y="0" width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#111827} .small{font-size:11px} .axis{font-size:12px} .title{font-size:18px;font-weight:bold} .label{font-size:12px} .tick{font-size:11px;fill:#4b5563}</style>',
    ]


def svg_end(lines: List[str]) -> str:
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def linear_scale(value: float, domain_min: float, domain_max: float, range_min: float, range_max: float) -> float:
    if domain_max <= domain_min:
        return (range_min + range_max) / 2.0
    fraction = (value - domain_min) / (domain_max - domain_min)
    return range_min + fraction * (range_max - range_min)


def add_axes(lines: List[str], x0: float, y0: float, x1: float, y1: float, x_label: str, y_label: str, title: str) -> None:
    lines.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#111827" stroke-width="1.2"/>')
    lines.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}" stroke="#111827" stroke-width="1.2"/>')
    lines.append(f'<text class="title" x="{(x0 + x1) / 2:.1f}" y="{y0 - 26:.1f}" text-anchor="middle">{svg_escape(title)}</text>')
    lines.append(f'<text class="axis" x="{(x0 + x1) / 2:.1f}" y="{y1 + 40:.1f}" text-anchor="middle">{svg_escape(x_label)}</text>')
    lines.append(f'<text class="axis" x="{x0 - 48:.1f}" y="{(y0 + y1) / 2:.1f}" text-anchor="middle" transform="rotate(-90 {x0 - 48:.1f},{(y0 + y1) / 2:.1f})">{svg_escape(y_label)}</text>')


def write_svg(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def render_length_accuracy_plot(summary_rows: Sequence[Dict[str, Any]], figures_dir: Path) -> Optional[str]:
    plot_rows = []
    for row in summary_rows:
        accuracy = to_float(row.get("exact_match"))
        total_tokens = to_float(row.get("total_tokens"))
        truncation = to_float(row.get("truncation_rate"))
        if accuracy is None or total_tokens is None:
            continue
        plot_rows.append(
            {
                "label": pretty_condition_label(row),
                "accuracy": accuracy,
                "total_tokens": total_tokens,
                "truncation_rate": truncation or 0.0,
                "prompt_style": clean_text(row.get("prompt_style")),
            }
        )
    if not plot_rows:
        return None
    width, height = 1180, 760
    left, top, right, bottom = 110, 90, width - 60, height - 120
    x_min = min(row["total_tokens"] for row in plot_rows)
    x_max = max(row["total_tokens"] for row in plot_rows)
    if x_min == x_max:
        x_min, x_max = x_min - 1.0, x_max + 1.0
    lines = svg_begin(width, height, "Length Efficiency")
    add_axes(lines, left, top, right, bottom, "Total Tokens", "Exact Match", "Length Efficiency: Accuracy vs Total Tokens")
    for fraction in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = linear_scale(fraction, 0.0, 1.0, bottom, top)
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        lines.append(f'<text class="tick" x="{left - 12:.1f}" y="{y + 4:.1f}" text-anchor="end">{fraction:.2f}</text>')
    for fraction in (0.0, 0.25, 0.5, 0.75, 1.0):
        tick_value = x_min + fraction * (x_max - x_min)
        x = linear_scale(tick_value, x_min, x_max, left, right)
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="#f3f4f6" stroke-width="1"/>')
        lines.append(f'<text class="tick" x="{x:.1f}" y="{bottom + 18:.1f}" text-anchor="middle">{tick_value:.1f}</text>')
    for row in plot_rows:
        x = linear_scale(row["total_tokens"], x_min, x_max, left, right)
        y = linear_scale(row["accuracy"], 0.0, 1.0, bottom, top)
        radius = 5.0 + 18.0 * max(0.0, min(1.0, row["truncation_rate"]))
        color = color_for_prompt(row["prompt_style"])
        lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{color}" fill-opacity="0.55" stroke="#111827" stroke-width="0.9"/>')
        lines.append(f'<text class="small" x="{x + 8:.1f}" y="{y - 8:.1f}">{svg_escape(row["label"])}</text>')
    legend_x = right - 220
    legend_y = top + 8
    lines.append(f'<rect x="{legend_x}" y="{legend_y}" width="200" height="88" fill="white" stroke="#d1d5db"/>')
    for idx, prompt_style in enumerate(sorted({row["prompt_style"] for row in plot_rows})):
        cy = legend_y + 20 + idx * 20
        lines.append(f'<circle cx="{legend_x + 16}" cy="{cy}" r="6" fill="{color_for_prompt(prompt_style)}" fill-opacity="0.7" stroke="#111827"/>')
        lines.append(f'<text class="small" x="{legend_x + 30}" y="{cy + 4}">{svg_escape(prompt_style or "unspecified")}</text>')
    lines.append(f'<text class="small" x="{legend_x + 10}" y="{legend_y + 76}">Point size = truncation rate</text>')
    content = svg_end(lines)
    output = figures_dir / "length_accuracy_scatter.svg"
    write_svg(output, content)
    return str(output)


def render_truncation_plot(summary_rows: Sequence[Dict[str, Any]], figures_dir: Path) -> Optional[str]:
    rows = []
    for row in summary_rows:
        truncation = to_float(row.get("truncation_rate"))
        if truncation is None:
            continue
        rows.append(
            {
                "label": pretty_condition_label(row),
                "truncation_rate": truncation,
                "role": clean_text(row.get("model_role")),
            }
        )
    if not rows:
        return None
    rows = sorted(rows, key=lambda item: (item["truncation_rate"], item["label"]))
    bar_h = 24
    height = 110 + bar_h * len(rows) + 80
    width = 1220
    left, top, right = 340, 70, width - 60
    bottom = height - 80
    lines = svg_begin(width, height, "Truncation Rates")
    add_axes(lines, left, top, right, bottom, "Truncation Rate", "", "Truncation Rate by Condition")
    for fraction in (0.0, 0.25, 0.5, 0.75, 1.0):
        x = linear_scale(fraction, 0.0, 1.0, left, right)
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="#f3f4f6" stroke-width="1"/>')
        lines.append(f'<text class="tick" x="{x:.1f}" y="{bottom + 18:.1f}" text-anchor="middle">{fraction:.2f}</text>')
    for idx, row in enumerate(rows):
        y = top + idx * bar_h + 8
        x2 = linear_scale(row["truncation_rate"], 0.0, 1.0, left, right)
        fill = color_for_role(row["role"])
        lines.append(f'<text class="small" x="{left - 10}" y="{y + 11:.1f}" text-anchor="end">{svg_escape(row["label"])}</text>')
        lines.append(f'<rect x="{left}" y="{y:.1f}" width="{max(0.0, x2 - left):.1f}" height="14" fill="{fill}" fill-opacity="0.78"/>')
        lines.append(f'<text class="small" x="{x2 + 6:.1f}" y="{y + 11:.1f}">{row["truncation_rate"]:.3f}</text>')
    content = svg_end(lines)
    output = figures_dir / "truncation_rate_chart.svg"
    write_svg(output, content)
    return str(output)


def render_adherence_plot(summary_rows: Sequence[Dict[str, Any]], figures_dir: Path) -> Optional[str]:
    rows = []
    for row in summary_rows:
        exact = to_float(row.get("exact_match"))
        schema = to_float(row.get("exact_schema_compliance"))
        parseability = to_float(row.get("parseability"))
        answer_rate = to_float(row.get("answer_rate"))
        if exact is None and schema is None and parseability is None and answer_rate is None:
            continue
        rows.append(
            {
                "label": pretty_condition_label(row),
                "answer_rate": answer_rate or 0.0,
                "parseability": parseability or 0.0,
                "schema": schema or 0.0,
                "exact": exact or 0.0,
            }
        )
    if not rows:
        return None
    rows = sorted(rows, key=lambda item: item["label"])
    width = 1260
    row_h = 28
    height = 120 + row_h * len(rows) + 80
    left, top, right = 360, 80, width - 70
    bottom = height - 80
    lines = svg_begin(width, height, "Adherence vs Correctness")
    add_axes(lines, left, top, right, bottom, "Rate", "", "Adherence Versus Correctness Decomposition")
    for fraction in (0.0, 0.25, 0.5, 0.75, 1.0):
        x = linear_scale(fraction, 0.0, 1.0, left, right)
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="#f3f4f6" stroke-width="1"/>')
        lines.append(f'<text class="tick" x="{x:.1f}" y="{bottom + 18:.1f}" text-anchor="middle">{fraction:.2f}</text>')
    colors = {
        "answer_rate": "#9ca3af",
        "parseability": "#60a5fa",
        "schema": "#34d399",
        "exact": "#f59e0b",
    }
    for idx, row in enumerate(rows):
        y = top + idx * row_h + 8
        lines.append(f'<text class="small" x="{left - 12}" y="{y + 12:.1f}" text-anchor="end">{svg_escape(row["label"])}</text>')
        x_answer = linear_scale(row["answer_rate"], 0.0, 1.0, left, right)
        x_parse = linear_scale(row["parseability"], 0.0, 1.0, left, right)
        x_schema = linear_scale(row["schema"], 0.0, 1.0, left, right)
        x_exact = linear_scale(row["exact"], 0.0, 1.0, left, right)
        lines.append(f'<line x1="{left}" y1="{y + 7:.1f}" x2="{x_answer:.1f}" y2="{y + 7:.1f}" stroke="{colors["answer_rate"]}" stroke-width="3"/>')
        lines.append(f'<line x1="{left}" y1="{y + 11:.1f}" x2="{x_parse:.1f}" y2="{y + 11:.1f}" stroke="{colors["parseability"]}" stroke-width="3"/>')
        lines.append(f'<line x1="{left}" y1="{y + 15:.1f}" x2="{x_schema:.1f}" y2="{y + 15:.1f}" stroke="{colors["schema"]}" stroke-width="3"/>')
        lines.append(f'<line x1="{left}" y1="{y + 19:.1f}" x2="{x_exact:.1f}" y2="{y + 19:.1f}" stroke="{colors["exact"]}" stroke-width="3"/>')
    legend_x = right - 170
    legend_y = top + 6
    lines.append(f'<rect x="{legend_x}" y="{legend_y}" width="150" height="94" fill="white" stroke="#d1d5db"/>')
    legend_items = [("answer_rate", "Answer"), ("parseability", "Parseable"), ("schema", "Schema"), ("exact", "Correct")]
    for idx, (key, label) in enumerate(legend_items):
        y = legend_y + 20 + idx * 18
        lines.append(f'<line x1="{legend_x + 12}" y1="{y}" x2="{legend_x + 32}" y2="{y}" stroke="{colors[key]}" stroke-width="4"/>')
        lines.append(f'<text class="small" x="{legend_x + 40}" y="{y + 4}">{svg_escape(label)}</text>')
    content = svg_end(lines)
    output = figures_dir / "adherence_vs_correctness_chart.svg"
    write_svg(output, content)
    return str(output)


def render_main_results_plot(summary_rows: Sequence[Dict[str, Any]], figures_dir: Path) -> Optional[str]:
    rows = []
    for row in summary_rows:
        exact = to_float(row.get("exact_match"))
        if exact is None:
            continue
        lo = to_float(row.get("exact_match_ci_low"))
        hi = to_float(row.get("exact_match_ci_high"))
        rows.append(
            {
                "label": pretty_condition_label(row),
                "value": exact,
                "lo": lo if lo is not None else exact,
                "hi": hi if hi is not None else exact,
                "prompt_style": clean_text(row.get("prompt_style")),
            }
        )
    if not rows:
        return None
    rows = sorted(rows, key=lambda item: item["label"])
    width = 1240
    row_h = 28
    height = 120 + row_h * len(rows) + 80
    left, top, right = 360, 80, width - 70
    bottom = height - 80
    lines = svg_begin(width, height, "Main Results")
    add_axes(lines, left, top, right, bottom, "Exact Match", "", "Main Quantitative Results with 95% Intervals")
    for fraction in (0.0, 0.25, 0.5, 0.75, 1.0):
        x = linear_scale(fraction, 0.0, 1.0, left, right)
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{bottom}" stroke="#f3f4f6" stroke-width="1"/>')
        lines.append(f'<text class="tick" x="{x:.1f}" y="{bottom + 18:.1f}" text-anchor="middle">{fraction:.2f}</text>')
    for idx, row in enumerate(rows):
        y = top + idx * row_h + 7
        x_value = linear_scale(row["value"], 0.0, 1.0, left, right)
        x_lo = linear_scale(row["lo"], 0.0, 1.0, left, right)
        x_hi = linear_scale(row["hi"], 0.0, 1.0, left, right)
        color = color_for_prompt(row["prompt_style"])
        lines.append(f'<text class="small" x="{left - 12}" y="{y + 12:.1f}" text-anchor="end">{svg_escape(row["label"])}</text>')
        lines.append(f'<line x1="{x_lo:.1f}" y1="{y + 10:.1f}" x2="{x_hi:.1f}" y2="{y + 10:.1f}" stroke="#111827" stroke-width="1.6"/>')
        lines.append(f'<rect x="{left}" y="{y:.1f}" width="{max(0.0, x_value - left):.1f}" height="12" fill="{color}" fill-opacity="0.78"/>')
        lines.append(f'<text class="small" x="{x_hi + 6:.1f}" y="{y + 11:.1f}">{row["value"]:.3f}</text>')
    content = svg_end(lines)
    output = figures_dir / "main_result_bar_error_plot.svg"
    write_svg(output, content)
    return str(output)


def build_results_payload(
    paths: Dict[str, Path],
    artifacts: Dict[str, Any],
    summary_rows: Sequence[Dict[str, Any]],
    claim_summary: Sequence[Dict[str, Any]],
    output_files: Dict[str, Any],
) -> Dict[str, Any]:
    exact_values = [to_float(row.get("exact_match")) for row in summary_rows if to_float(row.get("exact_match")) is not None]
    schema_values = [to_float(row.get("exact_schema_compliance")) for row in summary_rows if to_float(row.get("exact_schema_compliance")) is not None]
    total_tokens = [to_float(row.get("total_tokens")) for row in summary_rows if to_float(row.get("total_tokens")) is not None]
    return {
        "status": "ok",
        "created_at": utc_now_iso(),
        "paths": {key: str(value) for key, value in paths.items() if key.endswith("_dir") or key.endswith("_root")},
        "input_schemas": {
            name: artifacts[name]
            for name in artifacts
            if name.endswith("_schema")
        },
        "summary": {
            "n_conditions": len(summary_rows),
            "datasets": sorted({clean_text(row.get("dataset")) for row in summary_rows if clean_text(row.get("dataset"))}),
            "models": sorted({clean_text(row.get("model")) for row in summary_rows if clean_text(row.get("model"))}),
            "prompt_styles": sorted({clean_text(row.get("prompt_style")) for row in summary_rows if clean_text(row.get("prompt_style"))}),
            "decodings": sorted({clean_text(row.get("decoding")) for row in summary_rows if clean_text(row.get("decoding"))}),
            "max_exact_match": round_or_none(max(exact_values) if exact_values else None),
            "max_schema_compliance": round_or_none(max(schema_values) if schema_values else None),
            "min_total_tokens": round_or_none(min(total_tokens) if total_tokens else None),
            "max_total_tokens": round_or_none(max(total_tokens) if total_tokens else None),
            "claim_status_counts": {
                status: sum(1 for item in claim_summary if item.get("status") == status)
                for status in sorted({item.get("status") for item in claim_summary})
            },
        },
        "output_files": output_files,
    }


def main() -> None:
    paths = infer_paths()
    paths["figures_dir"].mkdir(parents=True, exist_ok=True)
    safe_print("[start] synthesizing remediation evidence package")
    preferred_metrics = [
        "answer_rate",
        "parseable_output",
        "parseability",
        "exact_schema_compliance",
        "exact_match",
        "truncation_rate",
        "input_tokens",
        "output_tokens",
        "prompt_length_chars",
        "output_length_chars",
        "generation_error_count",
        "marker_rate",
    ]
    artifacts = load_all_artifacts(paths)
    task01_condition_summary = summarize_conditions(artifacts["task01_condition"], "task_01", preferred_metrics)
    task01_seed_summary = summarize_seeds(artifacts["task01_seed"], "task_01", preferred_metrics)
    task01_example_summary = summarize_examples(artifacts["task01_examples"], "task_01", preferred_metrics)
    task02_condition_summary = summarize_conditions(artifacts["task02_condition"], "task_02", preferred_metrics)
    task02_seed_summary = summarize_seeds(artifacts["task02_seed"], "task_02", preferred_metrics)
    task02_example_summary = summarize_examples(artifacts["task02_examples"], "task_02", preferred_metrics)
    summary_rows = merge_summaries(task01_condition_summary, task01_seed_summary, task01_example_summary)
    summary_rows.extend(merge_summaries(task02_condition_summary, task02_seed_summary, task02_example_summary))
    summary_rows.sort(
        key=lambda item: (
            clean_text(item.get("source_task")),
            clean_text(item.get("dataset")),
            clean_text(item.get("model")),
            clean_text(item.get("model_role")),
            clean_text(item.get("prompt_style")),
            clean_text(item.get("decoding")),
        )
    )
    main_results_rows = build_main_results_table(summary_rows)
    instruction_delta_rows = build_instruction_delta_table(artifacts["task02_comparison"])
    claim_summary = build_claim_summary(summary_rows, artifacts["task02_comparison"])
    figures = {
        "length_accuracy_scatter": render_length_accuracy_plot(summary_rows, paths["figures_dir"]),
        "truncation_rate_chart": render_truncation_plot(summary_rows, paths["figures_dir"]),
        "adherence_vs_correctness_chart": render_adherence_plot(summary_rows, paths["figures_dir"]),
        "main_result_bar_error_plot": render_main_results_plot(summary_rows, paths["figures_dir"]),
    }
    claim_summary_text = "\n".join(
        f"[{item['status'].upper()}] {item['claim_id']}: {item['finding']} ({item['evidence_basis']})"
        for item in claim_summary
    ) + "\n"
    write_csv(paths["task_dir"] / "paper_summary_table.csv", main_results_rows)
    write_json(paths["task_dir"] / "paper_summary_table.json", main_results_rows)
    write_text(paths["task_dir"] / "paper_summary_table.tex", build_latex_table(main_results_rows))
    write_csv(paths["task_dir"] / "instruction_vs_base_summary.csv", instruction_delta_rows)
    write_json(paths["task_dir"] / "instruction_vs_base_summary.json", instruction_delta_rows)
    write_json(paths["task_dir"] / "claim_summary.json", claim_summary)
    write_text(paths["task_dir"] / "claim_summary.txt", claim_summary_text)
    output_files = {
        "paper_summary_table_csv": "paper_summary_table.csv",
        "paper_summary_table_json": "paper_summary_table.json",
        "paper_summary_table_tex": "paper_summary_table.tex",
        "instruction_vs_base_summary_csv": "instruction_vs_base_summary.csv",
        "instruction_vs_base_summary_json": "instruction_vs_base_summary.json",
        "claim_summary_json": "claim_summary.json",
        "claim_summary_txt": "claim_summary.txt",
        "figures": figures,
    }
    results_payload = build_results_payload(paths, artifacts, summary_rows, claim_summary, output_files)
    write_json(paths["task_dir"] / "results.json", results_payload)
    safe_print(f"[done] wrote {paths['task_dir'] / 'results.json'}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "created_at": utc_now_iso(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        raise