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
import importlib
import importlib.metadata as md
import json
import math
import statistics
import traceback
from collections import Counter, defaultdict
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        pass


def derive_paths():
    script_path = Path(__file__).resolve()
    task_dir = script_path.parent
    exp_dir = None
    for candidate in [task_dir] + list(task_dir.parents):
        if candidate.name == "exp":
            exp_dir = candidate
            break
    if exp_dir is None:
        raise RuntimeError("Could not derive project exp directory from __file__.")
    project_root = exp_dir.parent
    return {
        "script_path": script_path,
        "task_dir": task_dir,
        "exp_dir": exp_dir,
        "project_root": project_root,
        "task01_dir": exp_dir / "revrun_20260418_160227_r01_task_01",
        "task02_dir": exp_dir / "revrun_20260418_160227_r01_task_02",
        "task_plan": exp_dir / "revrun_20260418_160227_round_1_task_plan.json",
        "results_summary": exp_dir / "results_summary.json",
    }


def inspect_runtime():
    package_names = [
        "numpy",
        "pandas",
        "matplotlib",
        "scikit-learn",
        "torch",
        "transformers",
        "datasets",
        "peft",
        "accelerate",
    ]
    packages = {}
    for name in package_names:
        try:
            packages[name] = {"installed": True, "version": md.version(name)}
        except md.PackageNotFoundError:
            packages[name] = {"installed": False, "version": None}
    signatures = {}
    for module_name, attr_path in [("transformers", "TrainingArguments.__init__")]:
        try:
            module = importlib.import_module(module_name)
            target = module
            for part in attr_path.split("."):
                target = getattr(target, part)
            signatures[f"{module_name}.{attr_path}"] = str(inspect.signature(target))
        except Exception as exc:
            signatures[f"{module_name}.{attr_path}"] = f"unavailable: {exc}"
    return {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "packages": packages,
        "signatures": signatures,
    }


def read_json(path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, payload):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_csv(path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def maybe_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if math.isnan(number) or math.isinf(number):
            return None
        return number
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        number = float(text)
    except Exception:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def maybe_int(value):
    number = maybe_float(value)
    if number is None:
        return None
    rounded = int(round(number))
    return rounded


def maybe_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def parse_literal(value):
    if value is None:
        return None
    if isinstance(value, (list, dict, tuple)):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return ast.literal_eval(text)
    except Exception:
        return text


def discover_metric_columns(fieldnames, rows):
    discovered = []
    family_columns = defaultdict(list)
    excluded = {
        "seed",
        "shot",
        "rank",
        "train_samples",
        "test_samples",
        "runs_completed",
        "runs_expected",
        "elapsed_seconds",
    }
    family_prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    for name in fieldnames:
        if name in excluded:
            continue
        values = [maybe_float(row.get(name)) for row in rows]
        numeric_values = [value for value in values if value is not None]
        if numeric_values:
            discovered.append(name)
            for prefix in family_prefixes:
                if name.startswith(prefix):
                    family_columns[prefix].append(name)
    discovered.sort()
    for prefix in list(family_columns):
        family_columns[prefix] = sorted(family_columns[prefix])
    return discovered, dict(family_columns)


def choose_primary_metric(seed_rows, seed_fieldnames, summary_rows, summary_fieldnames):
    candidates = []
    for row in summary_rows:
        name = str(row.get("primary_metric_name", "")).strip()
        if name:
            candidates.append(name)
    for row in seed_rows:
        name = str(row.get("primary_metric_name", "")).strip()
        if name:
            candidates.append(name)
    ordered_unique = []
    seen = set()
    for name in candidates + ["primary_metric", "test_accuracy", "test_f1_macro", "train_accuracy", "train_f1_macro"]:
        if name and name not in seen:
            seen.add(name)
            ordered_unique.append(name)
    available_numeric, family_columns = discover_metric_columns(seed_fieldnames, seed_rows)
    for name in ordered_unique:
        if name in available_numeric:
            return name, available_numeric, family_columns
    return (available_numeric[0] if available_numeric else None), available_numeric, family_columns


def mean(values):
    return sum(values) / len(values) if values else None


def sample_std(values):
    if len(values) < 2:
        return 0.0
    return statistics.stdev(values)


def ci95(values):
    if not values:
        return (None, None)
    m = mean(values)
    if len(values) == 1:
        return (m, m)
    se = sample_std(values) / math.sqrt(len(values))
    margin = 1.96 * se
    return (m - margin, m + margin)


def median(values):
    if not values:
        return None
    return statistics.median(values)


def exact_sign_flip_pvalue(differences):
    values = [diff for diff in differences if diff is not None]
    n = len(values)
    if n == 0:
        return None
    observed = abs(sum(values) / n)
    total = 1 << n
    extreme = 0
    for mask in range(total):
        signed_sum = 0.0
        for index, value in enumerate(values):
            sign = -1.0 if (mask >> index) & 1 else 1.0
            signed_sum += sign * value
        if abs(signed_sum / n) >= observed - 1e-15:
            extreme += 1
    return extreme / total


def format_float(value, digits=6):
    if value is None:
        return ""
    return f"{value:.{digits}f}"


def normalize_text(value):
    return str(value).strip() if value is not None else ""


def build_status_accounting(manifest_rows):
    by_dataset_shot = defaultdict(list)
    for row in manifest_rows:
        key = (normalize_text(row.get("dataset")), normalize_text(row.get("shot")))
        by_dataset_shot[key].append(row)
    output = []
    for (dataset, shot), rows in sorted(by_dataset_shot.items()):
        counter = Counter(normalize_text(row.get("status")) for row in rows)
        gold_rows = sum(1 for row in rows if maybe_bool(row.get("gold_row_eligible")))
        recoverable_rows = sum(1 for row in rows if normalize_text(row.get("status")) in {"partial", "mismatched"})
        output.append(
            {
                "dataset": dataset,
                "shot": shot,
                "expected_runs": len(rows),
                "status_complete": counter.get("complete", 0) + counter.get("completed", 0),
                "status_partial": counter.get("partial", 0),
                "status_mismatched": counter.get("mismatched", 0),
                "status_missing": counter.get("missing", 0),
                "gold_row_eligible": gold_rows,
                "recoverable_rows": recoverable_rows,
            }
        )
    return output


def build_provenance_summary(manifest_rows, prov_rows):
    artifact_columns = [
        name
        for name in (list(prov_rows[0].keys()) if prov_rows else [])
        if name.endswith("_artifact")
    ]
    rows = []
    groups = defaultdict(lambda: {"manifest": [], "prov": []})
    for row in manifest_rows:
        key = (
            normalize_text(row.get("dataset")),
            normalize_text(row.get("shot")),
            normalize_text(row.get("method")),
            normalize_text(row.get("backbone")),
        )
        groups[key]["manifest"].append(row)
    for row in prov_rows:
        key = (
            normalize_text(row.get("dataset")),
            normalize_text(row.get("shot")),
            "lora",
            normalize_text(row.get("backbone")),
        )
        groups[key]["prov"].append(row)
    for key in sorted(groups):
        dataset, shot, method, backbone = key
        manifest_group = groups[key]["manifest"]
        prov_group = groups[key]["prov"]
        status_counts = Counter(normalize_text(row.get("status")) for row in manifest_group)
        reason_counts = Counter(normalize_text(row.get("status_reason")) for row in manifest_group if normalize_text(row.get("status_reason")))
        source_counts = Counter(normalize_text(row.get("provenance_source")) for row in manifest_group if normalize_text(row.get("provenance_source")))
        error_counts = Counter()
        artifact_presence = {name: 0 for name in artifact_columns}
        for row in prov_group:
            parsed_errors = parse_literal(row.get("error_modes"))
            if isinstance(parsed_errors, list):
                for item in parsed_errors:
                    error_counts[str(item)] += 1
            elif parsed_errors:
                error_counts[str(parsed_errors)] += 1
            for name in artifact_columns:
                if normalize_text(row.get(name)):
                    artifact_presence[name] += 1
        top_reason = reason_counts.most_common(1)[0][0] if reason_counts else ""
        top_error = error_counts.most_common(1)[0][0] if error_counts else ""
        rows.append(
            {
                "dataset": dataset,
                "shot": shot,
                "method": method,
                "backbone": backbone,
                "target_rows": len(manifest_group),
                "gold_row_eligible": sum(1 for row in manifest_group if maybe_bool(row.get("gold_row_eligible"))),
                "status_complete": status_counts.get("complete", 0) + status_counts.get("completed", 0),
                "status_partial": status_counts.get("partial", 0),
                "status_mismatched": status_counts.get("mismatched", 0),
                "status_missing": status_counts.get("missing", 0),
                "recoverable_rows": status_counts.get("partial", 0) + status_counts.get("mismatched", 0),
                "top_status_reason": top_reason,
                "top_error_mode": top_error,
                "provenance_sources": ";".join(f"{name}:{count}" for name, count in sorted(source_counts.items())),
                "artifact_columns_present": ";".join(
                    f"{name}:{artifact_presence[name]}" for name in sorted(artifact_presence)
                ),
            }
        )
    return rows


def summarize_methods(seed_rows, metric_columns):
    method_groups = defaultdict(list)
    for row in seed_rows:
        method_groups[normalize_text(row.get("method"))].append(row)
    rows = []
    for method in sorted(method_groups):
        group = method_groups[method]
        base = {
            "method": method,
            "runs": len(group),
            "dataset_values": ";".join(sorted({normalize_text(row.get("dataset")) for row in group if normalize_text(row.get("dataset"))})),
            "shot_values": ";".join(sorted({normalize_text(row.get("shot")) for row in group if normalize_text(row.get("shot"))})),
            "seed_values": ";".join(sorted({normalize_text(row.get("seed")) for row in group if normalize_text(row.get("seed"))})),
            "status_values": ";".join(sorted({normalize_text(row.get("status")) for row in group if normalize_text(row.get("status"))})),
        }
        for metric in metric_columns:
            values = [maybe_float(row.get(metric)) for row in group]
            values = [value for value in values if value is not None]
            if not values:
                continue
            low, high = ci95(values)
            base[f"{metric}_mean"] = format_float(mean(values))
            base[f"{metric}_std"] = format_float(sample_std(values))
            base[f"{metric}_ci95_low"] = format_float(low)
            base[f"{metric}_ci95_high"] = format_float(high)
            base[f"{metric}_median"] = format_float(median(values))
        rows.append(base)
    return rows


def matched_seed_pairs(seed_rows, metric_name):
    grouped = defaultdict(dict)
    methods = set()
    for row in seed_rows:
        dataset = normalize_text(row.get("dataset"))
        shot = normalize_text(row.get("shot"))
        seed = normalize_text(row.get("seed"))
        method = normalize_text(row.get("method"))
        metric_value = maybe_float(row.get(metric_name))
        if not dataset or not shot or not seed or not method or metric_value is None:
            continue
        methods.add(method)
        grouped[(dataset, shot, seed)][method] = metric_value
    pair_rows = []
    methods = sorted(methods)
    for index, method_a in enumerate(methods):
        for method_b in methods[index + 1 :]:
            matched = []
            for key, by_method in grouped.items():
                if method_a in by_method and method_b in by_method:
                    dataset, shot, seed = key
                    value_a = by_method[method_a]
                    value_b = by_method[method_b]
                    matched.append((dataset, shot, seed, value_a, value_b, value_a - value_b))
            if not matched:
                continue
            differences = [item[-1] for item in matched]
            ci_low, ci_high = ci95(differences)
            win_count = sum(1 for diff in differences if diff > 0)
            loss_count = sum(1 for diff in differences if diff < 0)
            tie_count = len(differences) - win_count - loss_count
            pair_rows.append(
                {
                    "metric": metric_name,
                    "method_a": method_a,
                    "method_b": method_b,
                    "matched_pairs": len(matched),
                    "pair_ids": ";".join(f"{dataset}:{shot}:seed{seed}" for dataset, shot, seed, *_ in matched),
                    "mean_difference_a_minus_b": format_float(mean(differences)),
                    "difference_std": format_float(sample_std(differences)),
                    "difference_ci95_low": format_float(ci_low),
                    "difference_ci95_high": format_float(ci_high),
                    "permutation_pvalue_two_sided": format_float(exact_sign_flip_pvalue(differences)),
                    "wins_a": win_count,
                    "wins_b": loss_count,
                    "ties": tie_count,
                    "descriptive_direction": "a_gt_b" if mean(differences) and mean(differences) > 0 else ("a_lt_b" if mean(differences) and mean(differences) < 0 else "tie"),
                }
            )
    return pair_rows


def claim_scope_from_pair(pair_row):
    matched_pairs = maybe_int(pair_row.get("matched_pairs")) or 0
    pvalue = maybe_float(pair_row.get("permutation_pvalue_two_sided"))
    low = maybe_float(pair_row.get("difference_ci95_low"))
    high = maybe_float(pair_row.get("difference_ci95_high"))
    if matched_pairs >= 3 and pvalue is not None and low is not None and high is not None:
        if pvalue <= 0.05 and not (low <= 0 <= high):
            return "confirmatory"
        return "descriptive"
    return "descriptive"


def build_claim_discipline(seed_rows, metric_name, primary_pair_rows, manifest_rows, reviewer_context):
    dataset_values = sorted({normalize_text(row.get("dataset")) for row in seed_rows if normalize_text(row.get("dataset"))})
    shot_values = sorted({normalize_text(row.get("shot")) for row in seed_rows if normalize_text(row.get("shot"))})
    method_values = sorted({normalize_text(row.get("method")) for row in seed_rows if normalize_text(row.get("method"))})
    manifest_counter = Counter(normalize_text(row.get("status")) for row in manifest_rows)
    pair_map = {(row["method_a"], row["method_b"]): row for row in primary_pair_rows}
    reverse_pair_map = {(row["method_b"], row["method_a"]): row for row in primary_pair_rows}

    low_rank_vs_baseline = pair_map.get(("lora_r2", "full_ft")) or reverse_pair_map.get(("lora_r2", "full_ft"))
    low_rank_vs_standard = pair_map.get(("lora_r2", "lora_r8")) or reverse_pair_map.get(("lora_r2", "lora_r8"))

    claims = []
    claims.append(
        {
            "claim_id": "benchmark_accounting",
            "scope": "confirmatory",
            "statement": (
                f"The reconciled canonical manifest accounts for {len(manifest_rows)} expected rows: "
                f"{manifest_counter.get('missing', 0)} missing, {manifest_counter.get('partial', 0)} partial, "
                f"{manifest_counter.get('mismatched', 0)} mismatched, and "
                f"{manifest_counter.get('complete', 0) + manifest_counter.get('completed', 0)} complete."
            ),
            "evidence": "canonical_run_manifest.csv",
        }
    )
    claims.append(
        {
            "claim_id": "benchmark_slice_scope",
            "scope": "confirmatory",
            "statement": (
                f"The recovered benchmark slice with seed-level metrics is limited to dataset(s) {dataset_values} at shot(s) {shot_values}, "
                f"covering methods {method_values} and metric '{metric_name}'."
            ),
            "evidence": "seed_metrics.csv",
        }
    )

    if low_rank_vs_baseline:
        direction = "higher" if maybe_float(low_rank_vs_baseline.get("mean_difference_a_minus_b")) and maybe_float(low_rank_vs_baseline.get("mean_difference_a_minus_b")) > 0 else "lower"
        claims.append(
            {
                "claim_id": "low_rank_vs_baseline",
                "scope": claim_scope_from_pair(low_rank_vs_baseline),
                "statement": (
                    f"On the recovered slice, low-rank LoRA (`lora_r2`) is descriptively {direction} than `full_ft` on {metric_name} "
                    f"by {low_rank_vs_baseline.get('mean_difference_a_minus_b')} across {low_rank_vs_baseline.get('matched_pairs')} matched seeds."
                ),
                "evidence": "paired_method_comparisons.csv",
            }
        )
    if low_rank_vs_standard:
        direction = "higher" if maybe_float(low_rank_vs_standard.get("mean_difference_a_minus_b")) and maybe_float(low_rank_vs_standard.get("mean_difference_a_minus_b")) > 0 else "lower"
        claims.append(
            {
                "claim_id": "low_rank_vs_standard_rank",
                "scope": claim_scope_from_pair(low_rank_vs_standard),
                "statement": (
                    f"On the recovered slice, `lora_r2` is descriptively {direction} than `lora_r8` on {metric_name} "
                    f"by {low_rank_vs_standard.get('mean_difference_a_minus_b')} across {low_rank_vs_standard.get('matched_pairs')} matched seeds."
                ),
                "evidence": "paired_method_comparisons.csv",
            }
        )
    claims.append(
        {
            "claim_id": "paper_scope_guidance",
            "scope": "descriptive",
            "statement": (
                "Maintain confirmatory statements only for run accounting and for the exact recovered benchmark slice. "
                "Treat cross-dataset, cross-shot, or broad superiority claims as unsupported here and narrow them to benchmark-conditional guidance."
            ),
            "evidence": reviewer_context,
        }
    )
    return claims


def escape_xml(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_figure_svg(path, method_rows, pair_rows, metric_name):
    width = 1100
    height = 640
    left = 90
    right = 40
    top = 70
    bottom = 85
    plot_width = 450
    gap = 80
    right_panel_x = left + plot_width + gap
    plot_height = height - top - bottom
    methods = [row["method"] for row in method_rows]
    metric_values = [maybe_float(row.get(f"{metric_name}_mean")) for row in method_rows]
    low_values = [maybe_float(row.get(f"{metric_name}_ci95_low")) for row in method_rows]
    high_values = [maybe_float(row.get(f"{metric_name}_ci95_high")) for row in method_rows]
    value_candidates = [value for value in metric_values + low_values + high_values if value is not None]
    if value_candidates:
        y_min = min(value_candidates)
        y_max = max(value_candidates)
    else:
        y_min, y_max = 0.0, 1.0
    pad = max(0.01, (y_max - y_min) * 0.15)
    y_min -= pad
    y_max += pad
    if y_max <= y_min:
        y_max = y_min + 1.0

    colors = {
        "confirmatory": "#1b9e77",
        "descriptive": "#d95f02",
        "unsupported": "#7570b3",
        "default": "#4c78a8",
    }

    def y_to_px(value):
        return top + (y_max - value) / (y_max - y_min) * plot_height

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white" />',
        '<text x="40" y="35" font-size="22" font-family="Helvetica,Arial,sans-serif" font-weight="700">Recovered benchmark evidence: confirmatory accounting, descriptive method comparison</text>',
        f'<text x="40" y="58" font-size="13" font-family="Helvetica,Arial,sans-serif" fill="#555">Left: {escape_xml(metric_name)} means with 95% CIs across matched seeds. Right: claim-scope classification from paired matched-seed comparisons.</text>',
    ]
    for tick in range(5):
        value = y_min + (y_max - y_min) * tick / 4.0
        y = y_to_px(value)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_width}" y2="{y:.1f}" stroke="#e0e0e0" stroke-width="1"/>')
        parts.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" font-size="12" font-family="Helvetica,Arial,sans-serif" fill="#555">{value:.3f}</text>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_height}" stroke="#333" stroke-width="1.5"/>')
    parts.append(f'<line x1="{left}" y1="{top + plot_height}" x2="{left + plot_width}" y2="{top + plot_height}" stroke="#333" stroke-width="1.5"/>')

    slot = plot_width / max(1, len(methods))
    for index, row in enumerate(method_rows):
        method = row["method"]
        x = left + slot * (index + 0.5)
        mean_value = maybe_float(row.get(f"{metric_name}_mean"))
        low = maybe_float(row.get(f"{metric_name}_ci95_low"))
        high = maybe_float(row.get(f"{metric_name}_ci95_high"))
        if mean_value is None:
            continue
        y_mean = y_to_px(mean_value)
        y_low = y_to_px(low if low is not None else mean_value)
        y_high = y_to_px(high if high is not None else mean_value)
        parts.append(f'<line x1="{x:.1f}" y1="{y_low:.1f}" x2="{x:.1f}" y2="{y_high:.1f}" stroke="{colors["default"]}" stroke-width="2"/>')
        parts.append(f'<line x1="{x - 12:.1f}" y1="{y_low:.1f}" x2="{x + 12:.1f}" y2="{y_low:.1f}" stroke="{colors["default"]}" stroke-width="2"/>')
        parts.append(f'<line x1="{x - 12:.1f}" y1="{y_high:.1f}" x2="{x + 12:.1f}" y2="{y_high:.1f}" stroke="{colors["default"]}" stroke-width="2"/>')
        parts.append(f'<circle cx="{x:.1f}" cy="{y_mean:.1f}" r="6" fill="{colors["default"]}" />')
        parts.append(f'<text x="{x:.1f}" y="{top + plot_height + 24}" text-anchor="middle" font-size="13" font-family="Helvetica,Arial,sans-serif">{escape_xml(method)}</text>')
        parts.append(f'<text x="{x:.1f}" y="{top + plot_height + 42}" text-anchor="middle" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#666">{mean_value:.3f}</text>')

    parts.append(f'<text x="{left + plot_width / 2:.1f}" y="{height - 24}" text-anchor="middle" font-size="13" font-family="Helvetica,Arial,sans-serif">Methods on matched recovered slice</text>')
    parts.append(f'<text x="22" y="{top + plot_height / 2:.1f}" transform="rotate(-90 22 {top + plot_height / 2:.1f})" text-anchor="middle" font-size="13" font-family="Helvetica,Arial,sans-serif">{escape_xml(metric_name)}</text>')

    parts.append(f'<rect x="{right_panel_x}" y="{top}" width="{width - right_panel_x - right}" height="{plot_height}" fill="#fafafa" stroke="#d0d0d0"/>')
    parts.append(f'<text x="{right_panel_x + 18}" y="{top + 28}" font-size="16" font-family="Helvetica,Arial,sans-serif" font-weight="700">Claim discipline</text>')
    parts.append(f'<text x="{right_panel_x + 18}" y="{top + 50}" font-size="12" font-family="Helvetica,Arial,sans-serif" fill="#555">Confirmatory requires matched-seed evidence plus non-zero CI and p ≤ 0.05.</text>')

    row_y = top + 90
    for pair_row in pair_rows:
        scope = claim_scope_from_pair(pair_row)
        color = colors.get(scope, colors["default"])
        label = f'{pair_row["method_a"]} vs {pair_row["method_b"]}'
        summary = (
            f'delta={pair_row["mean_difference_a_minus_b"]}, '
            f'p={pair_row["permutation_pvalue_two_sided"]}, '
            f'n={pair_row["matched_pairs"]}'
        )
        parts.append(f'<rect x="{right_panel_x + 18}" y="{row_y - 18}" width="14" height="14" fill="{color}" />')
        parts.append(f'<text x="{right_panel_x + 42}" y="{row_y - 6}" font-size="13" font-family="Helvetica,Arial,sans-serif">{escape_xml(label)}</text>')
        parts.append(f'<text x="{right_panel_x + 42}" y="{row_y + 12}" font-size="11" font-family="Helvetica,Arial,sans-serif" fill="#666">{escape_xml(scope)} | {escape_xml(summary)}</text>')
        row_y += 42

    if not pair_rows:
        parts.append(f'<text x="{right_panel_x + 18}" y="{top + 90}" font-size="13" font-family="Helvetica,Arial,sans-serif">No matched-seed comparisons were available.</text>')

    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def build_results_summary(runtime_info, paths, manifest_rows, prov_rows, seed_rows, summary_rows, metric_name, metric_columns, family_columns, status_rows, provenance_rows, method_rows, pair_rows, claim_rows):
    manifest_counter = Counter(normalize_text(row.get("status")) for row in manifest_rows)
    dataset_values = sorted({normalize_text(row.get("dataset")) for row in seed_rows if normalize_text(row.get("dataset"))})
    shot_values = sorted({normalize_text(row.get("shot")) for row in seed_rows if normalize_text(row.get("shot"))})
    seed_values = sorted({normalize_text(row.get("seed")) for row in seed_rows if normalize_text(row.get("seed"))})
    reviewer_items = {
        "what_was_actually_run": {
            "canonical_manifest_rows": len(manifest_rows),
            "manifest_status_counts": dict(manifest_counter),
            "recovered_seed_metric_rows": len(seed_rows),
            "recovered_slice": {"datasets": dataset_values, "shots": shot_values, "seeds": seed_values},
        },
        "what_remains_missing": {
            "missing_runs": manifest_counter.get("missing", 0),
            "partial_runs": manifest_counter.get("partial", 0),
            "mismatched_runs": manifest_counter.get("mismatched", 0),
            "gold_row_eligible": sum(1 for row in manifest_rows if maybe_bool(row.get("gold_row_eligible"))),
        },
        "does_low_rank_help_on_canonical_slice": {
            "metric": metric_name,
            "method_summaries": method_rows,
            "paired_comparisons": pair_rows,
        },
        "claim_discipline": claim_rows,
    }
    return {
        "runtime": runtime_info,
        "inputs": {
            "task01_manifest": str(paths["task01_dir"] / "canonical_run_manifest.csv"),
            "task01_reconciliation": str(paths["task01_dir"] / "provenance_reconciliation_table.csv"),
            "task02_seed_metrics": str(paths["task02_dir"] / "seed_metrics.csv"),
            "task02_summary_metrics": str(paths["task02_dir"] / "summary_metrics.csv"),
        },
        "schema": {
            "manifest_columns": list(manifest_rows[0].keys()) if manifest_rows else [],
            "reconciliation_columns": list(prov_rows[0].keys()) if prov_rows else [],
            "seed_metric_columns": list(seed_rows[0].keys()) if seed_rows else [],
            "summary_metric_columns": list(summary_rows[0].keys()) if summary_rows else [],
            "discovered_metric_columns": metric_columns,
            "metric_family_columns": family_columns,
            "selected_primary_metric": metric_name,
        },
        "reviewer_items": reviewer_items,
        "outputs": {
            "provenance_table_csv": "final_provenance_table.csv",
            "gold_tier_accounting_csv": "gold_tier_accounting_table.csv",
            "seed_uncertainty_csv": "seed_uncertainty_summary.csv",
            "paired_comparisons_csv": "paired_method_comparisons.csv",
            "claim_discipline_json": "claim_discipline_summary.json",
            "figure_svg": "method_comparison_claims_figure.svg",
        },
    }


def ensure_files(paths):
    required = [
        paths["task01_dir"] / "canonical_run_manifest.csv",
        paths["task01_dir"] / "provenance_reconciliation_table.csv",
        paths["task02_dir"] / "seed_metrics.csv",
        paths["task02_dir"] / "summary_metrics.csv",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing required input files: " + ", ".join(missing))


def main():
    safe_print("Starting inferential repair analysis...")
    paths = derive_paths()
    ensure_files(paths)
    runtime_info = inspect_runtime()

    safe_print("Loading canonical manifest and benchmark results...")
    manifest_rows, manifest_fields = read_csv(paths["task01_dir"] / "canonical_run_manifest.csv")
    prov_rows, prov_fields = read_csv(paths["task01_dir"] / "provenance_reconciliation_table.csv")
    seed_rows, seed_fields = read_csv(paths["task02_dir"] / "seed_metrics.csv")
    summary_rows, summary_fields = read_csv(paths["task02_dir"] / "summary_metrics.csv")

    safe_print("Inspecting metric schema dynamically...")
    metric_name, metric_columns, family_columns = choose_primary_metric(seed_rows, seed_fields, summary_rows, summary_fields)
    if not metric_name:
        raise RuntimeError("No numeric metric column was found in seed_metrics.csv.")

    safe_print(f"Selected primary metric: {metric_name}")
    status_rows = build_status_accounting(manifest_rows)
    provenance_rows = build_provenance_summary(manifest_rows, prov_rows)
    method_rows = summarize_methods(seed_rows, [metric_name] + [name for name in metric_columns if name != metric_name and name.startswith("train_test_gap_")][:2])
    pair_rows = matched_seed_pairs(seed_rows, metric_name)

    reviewer_context = "revrun_20260418_160227_round_1_task_plan.json"
    claim_rows = build_claim_discipline(seed_rows, metric_name, pair_rows, manifest_rows, reviewer_context)

    safe_print("Writing tables and summaries...")
    write_csv(paths["task_dir"] / "gold_tier_accounting_table.csv", status_rows, list(status_rows[0].keys()) if status_rows else ["dataset", "shot"])
    write_csv(paths["task_dir"] / "final_provenance_table.csv", provenance_rows, list(provenance_rows[0].keys()) if provenance_rows else ["dataset", "shot", "method", "backbone"])
    write_csv(paths["task_dir"] / "seed_uncertainty_summary.csv", method_rows, list(method_rows[0].keys()) if method_rows else ["method", "runs"])
    write_csv(paths["task_dir"] / "paired_method_comparisons.csv", pair_rows, list(pair_rows[0].keys()) if pair_rows else ["metric", "method_a", "method_b"])
    write_json(paths["task_dir"] / "claim_discipline_summary.json", claim_rows)

    safe_print("Rendering publication-ready figure...")
    write_figure_svg(paths["task_dir"] / "method_comparison_claims_figure.svg", method_rows, pair_rows, metric_name)

    results = build_results_summary(
        runtime_info=runtime_info,
        paths=paths,
        manifest_rows=manifest_rows,
        prov_rows=prov_rows,
        seed_rows=seed_rows,
        summary_rows=summary_rows,
        metric_name=metric_name,
        metric_columns=metric_columns,
        family_columns=family_columns,
        status_rows=status_rows,
        provenance_rows=provenance_rows,
        method_rows=method_rows,
        pair_rows=pair_rows,
        claim_rows=claim_rows,
    )
    write_json(paths["task_dir"] / "results.json", results)
    safe_print("Analysis complete. Wrote results.json and companion tables/figure.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}")
        raise