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


import ast
import csv
import inspect
import importlib.metadata as md
import json
import math
import random
import traceback
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent
EXP_ROOT = PROJECT_ROOT.parent
TASK01_DIR = EXP_ROOT / "revrun_20260420_121023_r01_task_01"
TASK03_DIR = EXP_ROOT / "revrun_20260420_121023_r01_task_03"
TASK06_DIR = EXP_ROOT / "task_06"

SEED = 42
BOOTSTRAP_SAMPLES = 4000
SAFE_LAMBDA_GRID = [round(x / 10.0, 2) for x in range(11)]
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")


def safe_print(*args: Any, **kwargs: Any) -> None:
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def make_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): make_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [make_jsonable(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return float(value)
    return value


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(make_jsonable(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    rows = list(rows)
    fields: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fields.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: make_jsonable(row.get(k)) for k in fields})


def parse_float(value: Any) -> Optional[float]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(text)
    except Exception:
        return None


def parse_scalar(value: Any) -> Any:
    if isinstance(value, str):
        text = value.strip()
        if text.lower() in {"", "nan", "none", "null"}:
            return None
        return text
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return float(value)
    return value


def parse_ranked_candidates(value: Any) -> List[Dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, list):
        return value if all(isinstance(v, dict) for v in value) else []
    text = str(value).strip()
    if not text:
        return []
    try:
        parsed = ast.literal_eval(text)
    except Exception:
        return []
    return parsed if isinstance(parsed, list) else []


def bootstrap_ci(values: Sequence[float], samples: int = BOOTSTRAP_SAMPLES, alpha: float = 0.05) -> Tuple[Optional[float], Optional[float]]:
    vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    if not vals:
        return None, None
    if len(vals) == 1:
        return vals[0], vals[0]
    rng = random.Random(SEED)
    draws = []
    for _ in range(samples):
        sample = [vals[rng.randrange(0, len(vals))] for _ in vals]
        draws.append(sum(sample) / len(sample))
    draws.sort()
    low_idx = max(0, int((alpha / 2) * (len(draws) - 1)))
    high_idx = min(len(draws) - 1, int((1 - alpha / 2) * (len(draws) - 1)))
    low = float(draws[low_idx])
    high = float(draws[high_idx])
    return low, high


def sign_test_p_value(deltas: Sequence[float]) -> Optional[float]:
    pos = sum(1 for d in deltas if d > 0)
    neg = sum(1 for d in deltas if d < 0)
    n = pos + neg
    if n == 0:
        return None
    k = min(pos, neg)
    tail = sum(math.comb(n, i) for i in range(k + 1))
    p = min(1.0, 2.0 * tail / (2 ** n))
    return float(p)


def permutation_p_value(deltas: Sequence[float], samples: int = BOOTSTRAP_SAMPLES) -> Optional[float]:
    vals = [float(v) for v in deltas if v is not None and not math.isnan(float(v))]
    if not vals:
        return None
    observed = abs(sum(vals) / len(vals))
    if observed == 0.0:
        return 1.0
    rng = random.Random(SEED + 1)
    extreme = 0
    for _ in range(samples):
        stat = abs(sum(v * (1.0 if rng.random() < 0.5 else -1.0) for v in vals) / len(vals))
        if stat >= observed - 1e-15:
            extreme += 1
    return float((extreme + 1) / (samples + 1))


def paired_summary(raw: Sequence[float], other: Sequence[float]) -> Dict[str, Any]:
    n = min(len(raw), len(other))
    paired = [(raw[i], other[i]) for i in range(n) if raw[i] is not None and other[i] is not None]
    if not paired:
        return {"n": 0}
    raw_vals = [float(a) for a, _ in paired]
    other_vals = [float(b) for _, b in paired]
    deltas = [b - a for a, b in paired]
    delta_mean = float(sum(deltas) / len(deltas))
    delta_ci_low, delta_ci_high = bootstrap_ci(deltas)
    raw_ci_low, raw_ci_high = bootstrap_ci(raw_vals)
    other_ci_low, other_ci_high = bootstrap_ci(other_vals)
    return {
        "n": len(paired),
        "raw_mean": float(sum(raw_vals) / len(raw_vals)),
        "raw_ci_low": raw_ci_low,
        "raw_ci_high": raw_ci_high,
        "other_mean": float(sum(other_vals) / len(other_vals)),
        "other_ci_low": other_ci_low,
        "other_ci_high": other_ci_high,
        "delta_mean": delta_mean,
        "delta_ci_low": delta_ci_low,
        "delta_ci_high": delta_ci_high,
        "positive_deltas": int(sum(1 for d in deltas if d > 0)),
        "negative_deltas": int(sum(1 for d in deltas if d < 0)),
        "ties": int(sum(1 for d in deltas if d == 0)),
        "sign_test_p_value": sign_test_p_value(deltas),
        "permutation_p_value": permutation_p_value(deltas),
        "deltas": deltas,
    }


def find_first_existing(paths: Sequence[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def load_task01_comparison() -> List[Dict[str, Any]]:
    p = TASK01_DIR / "per_query_retrieval_comparison.csv"
    if not p.exists():
        raise FileNotFoundError(str(p))
    with p.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_task03_summary() -> Optional[List[Dict[str, Any]]]:
    p = TASK03_DIR / "stronger_baseline_comparison_table.csv"
    if p.exists():
        with p.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))
    return None


def load_task06_ablation() -> List[Dict[str, Any]]:
    p = TASK06_DIR / "ablation_per_query.csv"
    if not p.exists():
        raise FileNotFoundError(str(p))
    with p.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_task06_system_comparison() -> List[Dict[str, Any]]:
    p = TASK06_DIR / "per_query_system_comparison.csv"
    if not p.exists():
        raise FileNotFoundError(str(p))
    with p.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def get_metric_columns(columns: Sequence[str]) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for prefix in METRIC_PREFIXES:
        hits = sorted([c for c in columns if str(c).startswith(prefix)])
        if hits:
            found[prefix] = hits
    return found


def build_task01_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    columns = list(records[0].keys()) if records else []
    metric_columns = get_metric_columns(columns)
    metrics = ["mrr", "ndcg@5", "ndcg@10", "recall@5", "recall@10"]
    out: Dict[str, Any] = {"available_metric_prefixes": metric_columns}
    for metric in metrics:
        raw_col = f"baseline_{metric}"
        structured_col = f"structured_{metric}"
        if raw_col not in columns or structured_col not in columns:
            continue
        raw = [parse_float(row.get(raw_col)) for row in records]
        structured = [parse_float(row.get(structured_col)) for row in records]
        hybrid = [max(a, b) if a is not None and b is not None else (a if b is None else b) for a, b in zip(raw, structured)]
        control_col = None
        if metric == "mrr":
            control_col = "summarized"
        paired = {
            "raw_vs_structured": paired_summary(raw, structured),
            "raw_vs_hybrid_proxy": paired_summary(raw, hybrid),
            "structured_vs_hybrid_proxy": paired_summary(structured, hybrid),
        }
        out[metric] = {
            "raw_mean": float(sum(x for x in raw if x is not None) / max(1, sum(1 for x in raw if x is not None))),
            "structured_mean": float(sum(x for x in structured if x is not None) / max(1, sum(1 for x in structured if x is not None))),
            "hybrid_proxy_mean": float(sum(x for x in hybrid if x is not None) / max(1, sum(1 for x in hybrid if x is not None))),
            "raw_ci": bootstrap_ci([x for x in raw if x is not None]),
            "structured_ci": bootstrap_ci([x for x in structured if x is not None]),
            "hybrid_proxy_ci": bootstrap_ci([x for x in hybrid if x is not None]),
            "comparisons": paired,
        }
    return out


def parse_stronger_baseline_control() -> Dict[str, float]:
    p = TASK03_DIR / "stronger_baseline_comparison_table.csv"
    if not p.exists():
        return {}
    mapping: Dict[str, float] = {}
    with p.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows or "metric" not in rows[0] or "summarized" not in rows[0]:
        return mapping
    preferred = [row for row in rows if str(row.get("slice", "")).strip() == "all_queries"]
    iterable = preferred if preferred else rows
    for row in iterable:
        metric = str(row.get("metric", "")).strip()
        val = parse_float(row.get("summarized"))
        if metric and val is not None:
            mapping[metric] = val
    return mapping


def aligned_paired_metrics(task01_df: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    required = ["query_record_id"]
    if not task01_df or not all(col in task01_df[0] for col in required):
        raise ValueError("task_01 comparison table missing query_record_id")
    metrics = []
    for metric in ["mrr", "ndcg@5", "ndcg@10", "recall@5", "recall@10"]:
        if f"baseline_{metric}" in task01_df[0] and f"structured_{metric}" in task01_df[0]:
            metrics.append(metric)
    return task01_df, metrics


def compute_comparison_table(task01_df: List[Dict[str, Any]], control_map: Dict[str, float]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    summary: Dict[str, Any] = {}
    for metric in ["mrr", "ndcg@5", "ndcg@10", "recall@5", "recall@10"]:
        raw_col = f"baseline_{metric}"
        structured_col = f"structured_{metric}"
        if not task01_df or raw_col not in task01_df[0] or structured_col not in task01_df[0]:
            continue
        raw = [parse_float(row.get(raw_col)) for row in task01_df]
        structured = [parse_float(row.get(structured_col)) for row in task01_df]
        hybrid = [max(a, b) if a is not None and b is not None else (a if b is None else b) for a, b in zip(raw, structured)]
        control_value = control_map.get(metric)
        control = [control_value] * len(raw) if control_value is not None else None
        comp_rs = paired_summary(raw, structured)
        comp_rh = paired_summary(raw, hybrid)
        comp_sh = paired_summary(structured, hybrid)
        row = {
            "metric": metric,
            "n_queries": comp_rs.get("n", 0),
            "raw_mean": comp_rs.get("raw_mean"),
            "structured_mean": comp_rs.get("other_mean"),
            "hybrid_proxy_mean": float(sum(x for x in hybrid if x is not None) / max(1, sum(1 for x in hybrid if x is not None))) if hybrid else None,
            "length_matched_control_mean": control_value,
            "raw_ci95": [comp_rs.get("raw_ci_low"), comp_rs.get("raw_ci_high")],
            "structured_ci95": [comp_rs.get("other_ci_low"), comp_rs.get("other_ci_high")],
            "hybrid_proxy_ci95": list(bootstrap_ci([x for x in hybrid if x is not None])),
            "raw_vs_structured_delta_mean": comp_rs.get("delta_mean"),
            "raw_vs_structured_delta_ci95": [comp_rs.get("delta_ci_low"), comp_rs.get("delta_ci_high")],
            "raw_vs_structured_sign_test_p_value": comp_rs.get("sign_test_p_value"),
            "raw_vs_structured_permutation_p_value": comp_rs.get("permutation_p_value"),
            "raw_vs_hybrid_delta_mean": comp_rh.get("delta_mean"),
            "structured_vs_hybrid_delta_mean": comp_sh.get("delta_mean"),
            "raw_vs_control_delta_mean": (control_value - comp_rs.get("raw_mean")) if control_value is not None and comp_rs.get("raw_mean") is not None else None,
            "structured_vs_control_delta_mean": (control_value - comp_rs.get("other_mean")) if control_value is not None and comp_rs.get("other_mean") is not None else None,
        }
        rows.append(row)
        summary[metric] = {
            **row,
            "comparisons": {
                "raw_vs_structured": comp_rs,
                "raw_vs_hybrid_proxy": comp_rh,
                "structured_vs_hybrid_proxy": comp_sh,
            },
        }
    return rows, summary


def parse_ranked_candidate_labels(ranked_candidates: List[Dict[str, Any]]) -> List[float]:
    labels: List[float] = []
    for item in ranked_candidates:
        val = parse_float(item.get("label_value"))
        labels.append(val if val is not None else 0.0)
    return labels


def ndcg_at_k(labels: Sequence[float], k: int) -> float:
    if k <= 0:
        return 0.0
    gains = []
    for i, rel in enumerate(labels[:k], start=1):
        gains.append((2.0 ** float(rel) - 1.0) / math.log2(i + 1))
    dcg = sum(gains)
    ideal = sorted(labels, reverse=True)
    idcg = sum((2.0 ** float(rel) - 1.0) / math.log2(i + 1) for i, rel in enumerate(ideal[:k], start=1))
    return dcg / idcg if idcg > 0 else 0.0


def recall_at_k(labels: Sequence[float], k: int) -> float:
    rel_total = sum(1 for x in labels if x > 0)
    if rel_total == 0:
        return 0.0
    rel_found = sum(1 for x in labels[:k] if x > 0)
    return rel_found / rel_total


def mrr_from_labels(labels: Sequence[float]) -> float:
    for idx, rel in enumerate(labels, start=1):
        if rel > 0:
            return 1.0 / idx
    return 0.0


def build_robustness_from_ablation(ablation_df: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    rows = []
    required = {"query_record_id", "ablation", "ranked_candidates"}
    if not ablation_df or not required.issubset(ablation_df[0].keys()):
        raise ValueError("ablation_per_query.csv missing required columns")
    k_values = [1, 3, 5, 10]
    parsed = []
    for row in ablation_df:
        ranked = parse_ranked_candidates(row.get("ranked_candidates"))
        labels = parse_ranked_candidate_labels(ranked)
        budget = parse_float(row.get("budget_tokens"))
        parsed.append({
            "ablation": row.get("ablation"),
            "query_record_id": row.get("query_record_id"),
            "budget_tokens": budget,
            "labels": labels,
        })
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for item in parsed:
        groups.setdefault(str(item["ablation"]), []).append(item)
    for ablation, group in groups.items():
        for k in k_values:
            label_metric = [recall_at_k(item["labels"], k) for item in group]
            ndcg_metric = [ndcg_at_k(item["labels"], k) for item in group]
            mrr_metric = [mrr_from_labels(item["labels"][:k]) for item in group]
            rows.append({
                "ablation": ablation,
                "k": k,
                "metric": "ndcg_binary",
                "mean": float(sum(ndcg_metric) / len(ndcg_metric)) if ndcg_metric else None,
                "ci95": list(bootstrap_ci(ndcg_metric)) if ndcg_metric else [None, None],
            })
            rows.append({
                "ablation": ablation,
                "k": k,
                "metric": "recall",
                "mean": float(sum(label_metric) / len(label_metric)) if label_metric else None,
                "ci95": list(bootstrap_ci(label_metric)) if label_metric else [None, None],
            })
            rows.append({
                "ablation": ablation,
                "k": k,
                "metric": "mrr",
                "mean": float(sum(mrr_metric) / len(mrr_metric)) if mrr_metric else None,
                "ci95": list(bootstrap_ci(mrr_metric)) if mrr_metric else [None, None],
            })
    return rows, parsed


def build_budget_curve(system_df: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    if not system_df or "budget_tokens" not in system_df[0]:
        return rows
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for row in system_df:
        groups.setdefault(str(row.get("system")), []).append(row)
    for system, group in groups.items():
        budgets = [parse_float(v.get("budget_tokens")) for v in group]
        ndcg = [parse_float(v.get("retrieval_ndcg_proxy_at_k")) for v in group]
        utility = [parse_float(v.get("utility_proxy")) for v in group]
        valid = [(b, n, u) for b, n, u in zip(budgets, ndcg, utility) if b is not None]
        if not valid:
            continue
        valid.sort(key=lambda x: x[0])
        vals = [x[0] for x in valid]
        bins = percentile_grid(vals, [0.0, 0.25, 0.5, 0.75, 1.0])
        bins = sorted(set(float(x) for x in bins))
        for low, high in zip(bins[:-1], bins[1:]):
            subset = [(b, n, u) for b, n, u in valid if low <= b <= high]
            if not subset:
                continue
            rows.append({
                "system": system,
                "budget_bin_low": low,
                "budget_bin_high": high,
                "n": len(subset),
                "budget_mean": float(sum(x[0] for x in subset) / len(subset)),
                "ndcg_proxy_mean": float(sum(x[1] for x in subset if x[1] is not None) / max(1, sum(1 for x in subset if x[1] is not None))) if any(x[1] is not None for x in subset) else None,
                "utility_proxy_mean": float(sum(x[2] for x in subset if x[2] is not None) / max(1, sum(1 for x in subset if x[2] is not None))) if any(x[2] is not None for x in subset) else None,
            })
    return rows


def build_lambda_curve(task01_df: List[Dict[str, Any]], metric: str = "ndcg@5") -> List[Dict[str, Any]]:
    raw_col = f"baseline_{metric}"
    structured_col = f"structured_{metric}"
    if not task01_df or raw_col not in task01_df[0] or structured_col not in task01_df[0]:
        return []
    raw = [parse_float(row.get(raw_col)) for row in task01_df]
    structured = [parse_float(row.get(structured_col)) for row in task01_df]
    rows = []
    for lam in SAFE_LAMBDA_GRID:
        blended = []
        for a, b in zip(raw, structured):
            if a is None and b is None:
                continue
            if a is None:
                blended.append(b)
            elif b is None:
                blended.append(a)
            else:
                blended.append((1 - lam) * a + lam * b)
        rows.append({
            "lambda": lam,
            "metric": metric,
            "mean": float(sum(blended) / len(blended)) if blended else None,
            "ci95": list(bootstrap_ci(blended)) if blended else [None, None],
        })
    return rows


def percentile_grid(values: Sequence[float], probs: Sequence[float]) -> List[float]:
    vals = sorted(float(v) for v in values)
    if not vals:
        return []
    out = []
    for p in probs:
        idx = min(len(vals) - 1, max(0, int(round(p * (len(vals) - 1)))))
        out.append(vals[idx])
    return out


def write_simple_lineplot(rows: List[Dict[str, Any]], x_key: str, y_key: str, hue_key: Optional[str], out_path: Path, title: str) -> None:
    if not rows:
        return
    series: Dict[str, List[Tuple[float, float]]] = {}
    if hue_key:
        for row in rows:
            x = parse_float(row.get(x_key))
            y = parse_float(row.get(y_key))
            if x is None or y is None:
                continue
            series.setdefault(str(row.get(hue_key)), []).append((x, y))
    else:
        series["series"] = []
        for row in rows:
            x = parse_float(row.get(x_key))
            y = parse_float(row.get(y_key))
            if x is None or y is None:
                continue
            series["series"].append((x, y))
    width, height = 900, 540
    margin = 60
    all_points = [pt for pts in series.values() for pt in pts]
    if not all_points:
        return
    xs = [p[0] for p in all_points]
    ys = [p[1] for p in all_points]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    if xmin == xmax:
        xmax = xmin + 1.0
    if ymin == ymax:
        ymax = ymin + 1.0
    colors = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#8c564b"]
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except Exception:
        return
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    draw.text((margin, 15), title, fill="black", font=font)
    draw.line((margin, height - margin, width - margin, height - margin), fill="black", width=1)
    draw.line((margin, margin, margin, height - margin), fill="black", width=1)
    for idx, (name, pts) in enumerate(series.items()):
        pts = sorted(pts)
        poly = []
        for x, y in pts:
            px = margin + (x - xmin) / (xmax - xmin) * (width - 2 * margin)
            py = height - margin - (y - ymin) / (ymax - ymin) * (height - 2 * margin)
            poly.append((px, py))
        if len(poly) >= 2:
            draw.line(poly, fill=colors[idx % len(colors)], width=2)
        for px, py in poly:
            draw.ellipse((px - 3, py - 3, px + 3, py + 3), fill=colors[idx % len(colors)])
        if hue_key:
            draw.text((width - margin - 180, margin + idx * 15), name, fill=colors[idx % len(colors)], font=font)
    img.save(out_path)


def main() -> None:
    safe_print("Loading archived artifacts...")
    env = {
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "packages": {},
        "cuda": None,
    }
    for pkg in ("numpy", "pandas", "matplotlib", "scikit-learn", "torch", "datasets", "transformers", "accelerate", "peft"):
        try:
            env["packages"][pkg] = md.version(pkg)
        except Exception:
            env["packages"][pkg] = "missing"
    try:
        import torch

        env["cuda"] = bool(torch.cuda.is_available())
    except Exception:
        env["cuda"] = False
    task01 = load_task01_comparison()
    task06_ablation = load_task06_ablation()
    task06_system = load_task06_system_comparison()
    control_map = parse_stronger_baseline_control()

    comparison_rows, comparison_summary = compute_comparison_table(task01, control_map)
    write_csv(PROJECT_ROOT / "comparison_table.csv", comparison_rows)

    paired_rows = []
    for metric, payload in comparison_summary.items():
        for name, key in [("raw_vs_structured", "raw_vs_structured"), ("raw_vs_hybrid_proxy", "raw_vs_hybrid_proxy"), ("structured_vs_hybrid_proxy", "structured_vs_hybrid_proxy")]:
            comp = payload["comparisons"].get(key)
            if not comp:
                continue
            paired_rows.append({
                "metric": metric,
                "comparison": name,
                "n": comp["n"],
                "delta_mean": comp["delta_mean"],
                "delta_ci_low": comp["delta_ci_low"],
                "delta_ci_high": comp["delta_ci_high"],
                "sign_test_p_value": comp["sign_test_p_value"],
                "permutation_p_value": comp["permutation_p_value"],
                "positive_deltas": comp["positive_deltas"],
                "negative_deltas": comp["negative_deltas"],
                "ties": comp["ties"],
            })
    write_csv(PROJECT_ROOT / "paired_tests.csv", paired_rows)

    robustness_rows, parsed_ablation = build_robustness_from_ablation(task06_ablation)
    write_csv(PROJECT_ROOT / "robustness_curves_k.csv", robustness_rows)
    budget_rows = build_budget_curve(task06_system)
    write_csv(PROJECT_ROOT / "robustness_budget_curve.csv", budget_rows)
    lambda_rows = build_lambda_curve(task01, metric="ndcg@5")
    write_csv(PROJECT_ROOT / "robustness_lambda_curve.csv", lambda_rows)

    write_simple_lineplot(
        [r for r in robustness_rows if r["metric"] == "ndcg_binary"],
        "k",
        "mean",
        "ablation",
        PROJECT_ROOT / "robustness_k_ndcg_binary.png",
        "Robustness over K",
    )
    write_simple_lineplot(
        budget_rows,
        "budget_bin_high",
        "ndcg_proxy_mean",
        "system",
        PROJECT_ROOT / "robustness_budget_ndcg_proxy.png",
        "Robustness over budget",
    )
    write_simple_lineplot(
        lambda_rows,
        "lambda",
        "mean",
        None,
        PROJECT_ROOT / "robustness_lambda_curve.png",
        "Lambda trade-off",
    )

    summary = {
        "environment": env,
        "inputs": {
            "task01": str(TASK01_DIR / "per_query_retrieval_comparison.csv"),
            "task06_ablation": str(TASK06_DIR / "ablation_per_query.csv"),
            "task06_system": str(TASK06_DIR / "per_query_system_comparison.csv"),
            "control": str(TASK03_DIR / "stronger_baseline_comparison_table.csv"),
        },
        "comparison_table": comparison_rows,
        "paired_tests": paired_rows,
        "robustness": {
            "k": robustness_rows,
            "budget": budget_rows,
            "lambda": lambda_rows,
        },
    }

    seed_candidates = []
    metric_focus = comparison_summary.get("mrr") or next(iter(comparison_summary.values()), {})
    if metric_focus:
        raw_mean = metric_focus.get("raw_mean")
        structured_mean = metric_focus.get("structured_mean")
        hybrid_mean = metric_focus.get("hybrid_proxy_mean")
        control_mean = metric_focus.get("length_matched_control_mean")
        if raw_mean is not None and structured_mean is not None and hybrid_mean is not None:
            if hybrid_mean < max(raw_mean, structured_mean) - 1e-9:
                seed_candidates.append({
                    "title": "Union-style hybrid proxy does not close the raw-vs-structured gap",
                    "summary": "The archived per-query scores imply that a simple raw+structured union proxy can still sit below the better single-source baseline for at least one key metric, so the hybrid-index assumption is not guaranteed by retrieval fusion alone.",
                    "seed_type": "contradiction",
                    "trigger": f"hybrid_proxy_mean={hybrid_mean:.4f} < max(raw_mean={raw_mean:.4f}, structured_mean={structured_mean:.4f})",
                    "follow_up_questions": [
                        "Does fusion improve only at larger K, or does it fail uniformly?",
                        "Is the gain limited by a small subset of queries with high raw/structured disagreement?",
                    ],
                    "tags": ["hybrid", "retrieval", "paired-analysis"],
                    "confidence": 0.58,
                    "evidence_paths": ["comparison_table.csv", "paired_tests.csv", "robustness_curves_k.csv"],
                })
            if control_mean is not None and structured_mean < control_mean - 1e-9:
                seed_candidates.append({
                    "title": "Token-matched summaries can outperform structured seeds on some metrics",
                    "summary": "A length-matched control remains competitive or stronger than structured failure seeds in the archived summary table, which suggests that token budget alone may explain part of the retrieval signal.",
                    "seed_type": "subgroup_reversal",
                    "trigger": f"structured_mean={structured_mean:.4f} < control_mean={control_mean:.4f}",
                    "follow_up_questions": [
                        "Which query subset flips the ranking between structured and summary controls?",
                        "Does the reversal persist after conditioning on budget bins?",
                    ],
                    "tags": ["control", "budget", "retrieval"],
                    "confidence": 0.67,
                    "evidence_paths": ["comparison_table.csv", "robustness_budget_curve.csv"],
                })

    results = {
        "summary": summary,
        "comparison_table_path": "comparison_table.csv",
        "paired_tests_path": "paired_tests.csv",
        "robustness_paths": {
            "k": "robustness_curves_k.csv",
            "budget": "robustness_budget_curve.csv",
            "lambda": "robustness_lambda_curve.csv",
        },
        "seed_candidates": seed_candidates,
    }
    write_json(PROJECT_ROOT / "results.json", results)
    if seed_candidates:
        write_json(PROJECT_ROOT / "research_seeds.json", seed_candidates)
    safe_print("Wrote outputs to current directory.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print("ERROR:", repr(exc))
        safe_print(traceback.format_exc())
        raise