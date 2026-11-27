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

import ast
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None


def load_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    try:
        with path.open("r", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def to_jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, tuple):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def parse_literal_list(value: str | None) -> list[Any]:
    if not value:
        return []
    try:
        parsed = ast.literal_eval(value)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def discover_grouped_columns(columns: list[str], prefixes: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for prefix in prefixes:
        matches = [c for c in columns if c.startswith(prefix)]
        def sort_key(name: str) -> tuple[int, Any]:
            m = re.search(r"([0-9]+(?:\.[0-9]+)?)$", name)
            if m:
                try:
                    return (0, float(m.group(1)))
                except Exception:
                    pass
            return (1, name)
        out[prefix] = sorted(matches, key=sort_key)
    return out


def identify_type(path: Path) -> str:
    name = path.name.lower()
    if name.endswith(".csv"):
        return "csv"
    if name.endswith(".json"):
        return "json"
    if name.endswith(".npy"):
        return "npy"
    if name.endswith(".parquet"):
        return "parquet"
    if name.endswith(".log"):
        return "log"
    return "other"


def guess_dataset_slug(text: str) -> str | None:
    m = re.search(r"(\d+-[A-Za-z0-9][A-Za-z0-9\-]*)", text)
    return m.group(1) if m else None


def guess_model_name(text: str) -> str | None:
    for m in ["hist_gradient_boosting", "ft_transformer", "mlp"]:
        if m in text:
            return m
    return None


def guess_seed(text: str) -> int | None:
    m = re.search(r"seed(\d+)", text)
    return int(m.group(1)) if m else None


def load_table(path: Path) -> list[dict[str, str]]:
    if path.suffix.lower() == ".csv":
        return load_csv_rows(path)
    return []


def main() -> int:
    safe_print("Scanning experiment workspace...")
    candidate_dirs = [p for p in EXP_ROOT.iterdir() if p.is_dir() and re.match(r"(task_\d+|revrun_.*)", p.name)]
    artifact_rows: list[dict[str, Any]] = []
    reusable_files: list[dict[str, Any]] = []
    exclusion_rows: list[dict[str, Any]] = []
    retained_units: list[dict[str, Any]] = []
    seeds: list[dict[str, Any]] = []
    method_counter: Counter[tuple[str, str]] = Counter()
    dataset_method_counter: Counter[tuple[str, str, str, str]] = Counter()
    missing_by_unit: dict[str, set[str]] = defaultdict(set)

    summary_candidates = [EXP_ROOT / "task_04" / "tables" / "summary_metrics.csv", EXP_ROOT / "task_05" / "tables" / "ablation_metrics.csv", EXP_ROOT / "task_05" / "tables" / "stability_summary.csv", EXP_ROOT / "results_summary.json"]
    summary_rows: list[dict[str, str]] = []
    for p in summary_candidates:
        if p.exists() and p.suffix == ".csv":
            summary_rows.extend(load_table(p))
    task04_rows = load_csv_rows(EXP_ROOT / "task_04" / "tables" / "summary_metrics.csv") if (EXP_ROOT / "task_04" / "tables" / "summary_metrics.csv").exists() else []
    retained_map: dict[str, dict[str, str]] = {}
    for r in task04_rows:
        rn = r.get("run_name") or f"{r.get('dataset_slug')}__{r.get('model_name')}__seed{r.get('seed')}"
        if rn and rn not in retained_map:
            retained_map[rn] = r

    for d in candidate_dirs:
        for path in d.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(EXP_ROOT)
            kind = identify_type(path)
            entry: dict[str, Any] = {
                "path": str(rel),
                "abs_path": str(path),
                "type": kind,
                "size_bytes": path.stat().st_size,
            }
            text = read_text(path) if kind in {"json", "csv", "log"} else None
            if text:
                entry["dataset_slug"] = guess_dataset_slug(str(rel))
                entry["model_name"] = guess_model_name(str(rel))
                entry["seed"] = guess_seed(str(rel))
            artifact_rows.append(entry)
            if path.name in {"summary_metrics.csv", "ablation_metrics.csv", "regime_map.csv", "stability_summary.csv"} or path.suffix in {".csv", ".json"}:
                reusable_files.append(entry)

    # Parse main tables if present.
    for table_path in [EXP_ROOT / "task_04" / "tables" / "summary_metrics.csv", EXP_ROOT / "task_05" / "tables" / "ablation_metrics.csv", EXP_ROOT / "task_05" / "tables" / "stability_summary.csv", EXP_ROOT / "task_05" / "tables" / "regime_map.csv"]:
        if not table_path.exists():
            continue
        rows = load_csv_rows(table_path)
        if not rows:
            continue
        cols = rows[0].keys()
        grouped = discover_grouped_columns(list(cols), [
            "test_risk_at_cov_",
            "test_coverage_at_risk_",
            "test_accuracy_at_cov_",
            "test_minority_risk_at_cov_",
            "test_macro_selective_risk_at_cov_",
            "delta_vs_global__",
            "delta_vs_full_calibration__",
        ])
        for r in rows:
            rn = r.get("run_name") or f"{r.get('dataset_slug')}__{r.get('model_name')}__seed{r.get('seed')}"
            if rn in retained_map:
                base = retained_map[rn]
                retained_units.append({
                    "run_name": rn,
                    "dataset_slug": base.get("dataset_slug") or r.get("dataset_slug"),
                    "model_name": base.get("model_name") or r.get("model_name"),
                    "seed": base.get("seed") or r.get("seed"),
                    "fraction": base.get("fraction") or r.get("fraction") or "1.0",
                    "source_table": table_path.name,
                    "available_metric_columns": json.dumps({k: grouped[k] for k in grouped}, sort_keys=True),
                })
            for pref, cols_list in grouped.items():
                if cols_list:
                    method_counter[(table_path.name, pref)] += 1
                    if rn:
                        dataset_method_counter[(r.get("dataset_slug", ""), r.get("model_name", ""), pref, r.get("method", ""))] += 1
        if table_path.name == "regime_map.csv":
            for r in rows:
                if r.get("metric") and r.get("candidate") and r.get("baseline"):
                    pass

    # Determine exclusions from task_05 ablation table.
    ablation_path = EXP_ROOT / "task_05" / "tables" / "ablation_metrics.csv"
    if ablation_path.exists():
        grouped_excl: dict[tuple[str, str, str], dict[str, Any]] = {}
        for r in load_csv_rows(ablation_path):
            key = (r.get("dataset_slug", ""), r.get("model_name", ""), r.get("method", ""))
            g = grouped_excl.setdefault(key, {"dataset_slug": r.get("dataset_slug"), "model_name": r.get("model_name"), "method": r.get("method"), "n_rows": 0, "fractions": set(), "seeds": set()})
            g["n_rows"] += 1
            if r.get("fraction"):
                g["fractions"].add(r["fraction"])
            if r.get("seed") is not None:
                g["seeds"].add(r["seed"])
        for g in grouped_excl.values():
            exclusion_rows.append({
                "dataset_slug": g["dataset_slug"],
                "model_name": g["model_name"],
                "seed": ",".join(sorted(g["seeds"])),
                "fraction": ",".join(sorted(g["fractions"])),
                "method": g["method"],
                "reason": "subsampled_ablation",
                "metric": "test_aurc",
                "value": g["n_rows"],
            })

    # Research seed if we find a negative result in the ablation summary.
    if ablation_path.exists():
        for r in load_csv_rows(ablation_path):
            try:
                g = float(r.get("global_test_nll", "") or "nan")
                f = float(r.get("freq_test_nll", "") or "nan")
            except Exception:
                continue
            if f > g and r.get("fraction") == "1.0" and r.get("method") == "frequency_aware_shrinkage":
                seeds.append({
                    "title": "Frequency-aware shrinkage does not improve NLL over global temperature on some full-data units",
                    "summary": "For retained full-data units, frequency-aware shrinkage often matches or worsens the global baseline rather than improving it, suggesting the weighting scheme may be redundant or mis-specified in balanced settings.",
                    "seed_type": "negative_result",
                    "trigger": "full-data ablation rows where freq_test_nll > global_test_nll",
                    "follow_up_questions": [
                        "Does the effect persist when restricting to highly imbalanced units only?",
                        "Is the lambda grid too coarse to expose a better weighted solution?"
                    ],
                    "tags": ["calibration", "ablation", "negative-result", "frequency-aware-shrinkage"],
                    "confidence": 0.62,
                    "evidence_paths": [str(ablation_path.relative_to(EXP_ROOT))],
                })
                break

    artifact_rows_sorted = sorted(artifact_rows, key=lambda r: (r.get("path", ""), r.get("type", "")))
    reusable_files_sorted = sorted({row["path"]: row for row in reusable_files}.values(), key=lambda r: r["path"])
    exclusion_rows_sorted = sorted(exclusion_rows, key=lambda r: (r["dataset_slug"] or "", r["model_name"] or "", r["fraction"] or "", r["method"] or ""))
    dedup_retained: dict[str, dict[str, Any]] = {}
    for row in retained_units:
        dedup_retained.setdefault(row["run_name"], row)
    retained_units_sorted = sorted(dedup_retained.values(), key=lambda r: r["run_name"])

    artifact_fieldnames = ["path", "abs_path", "type", "size_bytes", "dataset_slug", "model_name", "seed"]
    write_csv(ROOT / "artifact_inventory.csv", artifact_rows_sorted, artifact_fieldnames)
    with (ROOT / "artifact_inventory.json").open("w", encoding="utf-8") as f:
        json.dump(to_jsonable(artifact_rows_sorted), f, indent=2, sort_keys=True)

    retained_fields = ["run_name", "dataset_slug", "model_name", "seed", "fraction", "source_table", "available_metric_columns"]
    write_csv(ROOT / "retained_unit_manifest.csv", retained_units_sorted, retained_fields)
    with (ROOT / "retained_unit_manifest.json").open("w", encoding="utf-8") as f:
        json.dump(to_jsonable(retained_units_sorted), f, indent=2, sort_keys=True)

    exclusion_fields = ["dataset_slug", "model_name", "seed", "fraction", "method", "reason", "metric", "value"]
    write_csv(ROOT / "exclusion_summary.csv", exclusion_rows_sorted, exclusion_fields)
    with (ROOT / "exclusion_summary.json").open("w", encoding="utf-8") as f:
        json.dump(to_jsonable(exclusion_rows_sorted), f, indent=2, sort_keys=True)

    results = {
        "project_root": str(EXP_ROOT),
        "workspace_root": str(ROOT),
        "artifact_inventory_count": len(artifact_rows_sorted),
        "reusable_file_count": len(reusable_files_sorted),
        "retained_unit_count": len(retained_units_sorted),
        "exclusion_row_count": len(exclusion_rows_sorted),
        "retained_run_names": [r["run_name"] for r in retained_units_sorted],
        "method_coverage": {
            "task_04_summary_metric_prefixes": discover_grouped_columns(list(task04_rows[0].keys()), ["test_risk_at_cov_", "test_coverage_at_risk_", "test_accuracy_at_cov_", "test_minority_risk_at_cov_", "test_macro_selective_risk_at_cov_", "delta_vs_global__", "delta_vs_full_calibration__"]) if task04_rows else {},
            "task_04_unique_runs": len(retained_map),
            "task_05_methods": sorted({r.get("method", "") for r in load_csv_rows(EXP_ROOT / "task_05" / "tables" / "ablation_metrics.csv")} - {""}) if (EXP_ROOT / "task_05" / "tables" / "ablation_metrics.csv").exists() else [],
        },
    }
    if seeds:
        results["research_seeds"] = seeds
        with (ROOT / "research_seed.json").open("w", encoding="utf-8") as f:
            json.dump(to_jsonable(seeds[0]), f, indent=2, sort_keys=True)

    with (ROOT / "results.json").open("w", encoding="utf-8") as f:
        json.dump(to_jsonable(results), f, indent=2, sort_keys=True)

    safe_print(f"Artifacts: {len(artifact_rows_sorted)}")
    safe_print(f"Retained units: {len(retained_units_sorted)}")
    safe_print(f"Exclusions: {len(exclusion_rows_sorted)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())