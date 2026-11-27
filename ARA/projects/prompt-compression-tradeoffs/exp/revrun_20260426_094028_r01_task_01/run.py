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
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


_PRINT_OK = True


def safe_print(*args, **kwargs):
    global _PRINT_OK
    if not _PRINT_OK:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        _PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def find_repo_root(start: Path) -> Path:
    for p in [start, *start.parents]:
        if (p / "projects").exists():
            return p
    return start.parent


def safe_read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def as_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    if isinstance(value, str):
        s = value.strip()
        if s == "":
            return None
        try:
            if s.lower() in {"nan", "none", "null"}:
                return None
            if any(ch in s for ch in [".", "e", "E"]):
                return float(s)
            return int(s)
        except Exception:
            return None
    return None


def safe_mean(values):
    vals = [v for v in values if isinstance(v, (int, float))]
    if not vals:
        return None
    return sum(vals) / len(vals)


def is_jsonl(path: Path) -> bool:
    return path.suffix.lower() == ".jsonl"


def is_csv(path: Path) -> bool:
    return path.suffix.lower() == ".csv"


def read_csv_schema(path: Path):
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        rows = []
        for idx, row in enumerate(reader):
            if idx < 3:
                rows.append(row)
            else:
                break
        return reader.fieldnames or [], rows


def read_jsonl_schema(path: Path):
    keys = set()
    rows = []
    with path.open(encoding="utf-8", errors="replace") as f:
        for idx, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if isinstance(obj, dict):
                keys.update(obj.keys())
                if idx < 3:
                    rows.append(obj)
    return sorted(keys), rows


def infer_artifact_kind(name: str, columns: list[str], path: Path) -> str:
    lower = name.lower()
    colset = set(columns)
    if "budget" in lower or {"method", "task", "example_id"} <= colset:
        return "per_example_or_comparison_table"
    if "summary" in lower or "metrics" in lower or "rank" in lower:
        return "summary_table"
    if "manifest" in lower or "prompt" in lower:
        return "prompt_manifest_or_metadata"
    if is_jsonl(path):
        return "jsonl_log"
    return "table_or_metadata"


def discover_metric_columns(columns: list[str]):
    prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_", "f1", "rouge", "em", "accuracy", "quality", "retention"]
    discovered = {}
    for prefix in prefixes:
        matched = sorted([c for c in columns if c.startswith(prefix)])
        if matched:
            discovered[prefix] = matched
    return discovered


def inventory_artifacts(root: Path):
    candidates = []
    seen = set()
    for exp_dir in sorted((root / "projects" / "prompt-compression-tradeoffs" / "exp").glob("*")):
        if not exp_dir.is_dir():
            continue
        for path in sorted(exp_dir.iterdir()):
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".csv", ".json", ".jsonl", ".md", ".txt"}:
                continue
            rel = path.relative_to(root)
            if rel.as_posix() in seen:
                continue
            seen.add(rel.as_posix())
            candidates.append(path)
    return candidates


def maybe_collect_metrics(path: Path, columns: list[str]):
    if not columns:
        return {}
    metric_cols = [c for c in columns if any(
        c == base or c.startswith(base + "_") or c.startswith(base)
        for base in ["em", "f1", "rouge", "accuracy", "quality", "retention", "cost", "latency", "realized_ratio", "target_ratio"]
    )]
    return {
        "metric_columns": sorted(metric_cols),
        "metric_prefix_groups": discover_metric_columns(columns),
    }


def summarize_schema(path: Path):
    try:
        if is_csv(path):
            columns, sample_rows = read_csv_schema(path)
        elif is_jsonl(path):
            columns, sample_rows = read_jsonl_schema(path)
        elif path.suffix.lower() == ".json":
            obj = json.loads(safe_read_text(path))
            if isinstance(obj, dict):
                columns = sorted(obj.keys())
                sample_rows = [obj]
            else:
                columns = []
                sample_rows = [obj]
        else:
            columns = []
            sample_rows = []
        return {
            "columns": columns,
            "sample_rows": sample_rows,
            "schema_type": "csv" if is_csv(path) else "jsonl" if is_jsonl(path) else path.suffix.lower().lstrip(".") or "text",
        }
    except Exception as e:
        return {
            "columns": [],
            "sample_rows": [],
            "schema_type": "unknown",
            "schema_error": f"{type(e).__name__}: {e}",
        }


def compute_baseline_control_columns(all_columns):
    control_tokens = ["baseline", "control", "uncompressed", "oracle", "score_baseline", "select_first", "truncation"]
    matched = sorted([c for c in all_columns if any(tok in c.lower() for tok in control_tokens)])
    return matched


def main():
    here = Path(__file__).resolve().parent
    repo_root = find_repo_root(here)
    exp_root = repo_root / "projects" / "prompt-compression-tradeoffs" / "exp"
    if not exp_root.exists():
        raise FileNotFoundError(f"Missing experiment root: {exp_root}")

    safe_print(f"[scan] experiment root: {exp_root}")
    artifacts = inventory_artifacts(repo_root)
    if not artifacts:
        raise FileNotFoundError("No experiment artifacts found under projects/prompt-compression-tradeoffs/exp/")

    manifest_rows = []
    all_columns = set()
    reusable_files = []
    validation = {
        "csv": 0,
        "jsonl": 0,
        "json": 0,
        "other": 0,
    }
    task_dirs = Counter()
    task_files = defaultdict(list)
    task_protocol_notes = []

    for path in artifacts:
        rel = path.relative_to(repo_root).as_posix()
        schema = summarize_schema(path)
        columns = schema.get("columns", [])
        all_columns.update(columns)
        kind = infer_artifact_kind(path.name, columns, path)
        suffix = path.suffix.lower()
        if suffix == ".csv":
            validation["csv"] += 1
        elif suffix == ".jsonl":
            validation["jsonl"] += 1
        elif suffix == ".json":
            validation["json"] += 1
        else:
            validation["other"] += 1
        task_dir = path.parent.name
        task_dirs[task_dir] += 1
        task_files[task_dir].append(path.name)

        has_required_reusable = (
            kind in {"per_example_or_comparison_table", "summary_table", "jsonl_log"}
            and len(columns) > 0
        )
        if has_required_reusable:
            reusable_files.append(rel)

        row = {
            "relative_path": rel,
            "file_name": path.name,
            "parent_dir": task_dir,
            "size_bytes": path.stat().st_size,
            "modified_utc": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(),
            "artifact_kind": kind,
            "schema_type": schema.get("schema_type", ""),
            "column_count": len(columns),
            "columns": "|".join(columns),
            "has_sample_rows": bool(schema.get("sample_rows")),
            "schema_error": schema.get("schema_error", ""),
            "reusable_for_qa_or_summarization": bool(has_required_reusable),
        }
        metrics = maybe_collect_metrics(path, columns)
        row["metric_columns"] = "|".join(metrics.get("metric_columns", []))
        row["metric_prefix_groups"] = json.dumps(metrics.get("metric_prefix_groups", {}), sort_keys=True)
        manifest_rows.append(row)

    baseline_control_columns = compute_baseline_control_columns(sorted(all_columns))
    realized_budget_columns = sorted([c for c in all_columns if any(tok in c.lower() for tok in [
        "realized_ratio", "target_ratio", "target_retention", "achieved_retention", "retention", "budget", "kept_tokens", "orig_tokens",
        "original_tokens", "compressed_tokens", "total_input_tokens", "total_output_tokens"
    ])])
    per_example_outcome_columns = sorted([c for c in all_columns if any(tok in c.lower() for tok in [
        "example_id", "prediction", "reference", "question", "answer", "em", "f1", "rouge", "accuracy", "quality_scalar", "latency", "compress_error"
    ])])
    seed_columns = sorted([c for c in all_columns if "seed" in c.lower() or "run_id" in c.lower() or "trial" in c.lower()])

    local_reusable_files = sorted(set(reusable_files))
    qa_summary_candidates = [r for r in manifest_rows if r["reusable_for_qa_or_summarization"]]
    matched_budget_local = any(
        any(c in all_columns for c in ["realized_ratio", "target_ratio", "target_retention", "achieved_retention"])
        and any(c in all_columns for c in ["example_id", "method", "strategy"])
        and any(c in all_columns for c in ["em", "f1", "rouge1", "rougel", "quality_scalar"])
        for _ in [0]
    )

    protocol_note_lines = [
        "# Protocol Note",
        "",
        "Audited subset: local experiment outputs under `projects/prompt-compression-tradeoffs/exp/`.",
        "Reusable artifacts were limited to summary/comparison tables and per-example logs in CSV/JSONL/JSON format.",
        "",
        "Matched-budget comparisons can be computed locally when artifacts expose example identifiers, method/strategy labels, and realized budget columns.",
        f"Local audit found `{ 'yes' if matched_budget_local else 'no' }` evidence that matched-budget comparisons are computable without new inference.",
        "",
        "Observed audited column families:",
        f"- Realized budgets: {', '.join(realized_budget_columns) if realized_budget_columns else 'none found'}",
        f"- Per-example outcomes: {', '.join(per_example_outcome_columns) if per_example_outcome_columns else 'none found'}",
        f"- Seed-related fields: {', '.join(seed_columns) if seed_columns else 'none found'}",
        f"- Baseline/control fields: {', '.join(baseline_control_columns) if baseline_control_columns else 'none found'}",
        "",
        "The manifest records only files that can be reused for QA/summarization auditing and downstream table synthesis.",
    ]
    protocol_note = "\n".join(protocol_note_lines)

    manifest_csv_path = here / "artifact_manifest.csv"
    with manifest_csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()))
        writer.writeheader()
        for row in manifest_rows:
            writer.writerow(row)

    manifest_json = {
        "repo_root": str(repo_root),
        "experiment_root": str(exp_root),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "artifact_count": len(manifest_rows),
        "reusable_files": local_reusable_files,
        "column_inventory": {
            "realized_budget_columns": realized_budget_columns,
            "per_example_outcome_columns": per_example_outcome_columns,
            "seed_columns": seed_columns,
            "baseline_control_columns": baseline_control_columns,
            "all_columns": sorted(all_columns),
        },
        "task_dir_counts": dict(sorted(task_dirs.items())),
    }

    (here / "artifact_manifest.json").write_text(json.dumps(manifest_json, indent=2, sort_keys=True), encoding="utf-8")
    (here / "protocol_note.md").write_text(protocol_note, encoding="utf-8")

    results = {
        "status": "ok",
        "repo_root": str(repo_root),
        "experiment_root": str(exp_root),
        "artifact_count": len(manifest_rows),
        "reusable_file_count": len(local_reusable_files),
        "reusable_files": local_reusable_files,
        "validation_counts": validation,
        "column_inventory": manifest_json["column_inventory"],
        "matched_budget_computable_locally": matched_budget_local,
        "qa_summarization_artifacts": [r["relative_path"] for r in qa_summary_candidates],
        "protocol_note_path": "protocol_note.md",
        "manifest_json_path": "artifact_manifest.json",
        "manifest_csv_path": "artifact_manifest.csv",
        "file_types_seen": sorted({Path(r["relative_path"]).suffix.lower() for r in manifest_rows}),
    }

    if matched_budget_local:
        results["research_seeds"] = []

    (here / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")

    safe_print(f"[done] artifacts scanned: {len(manifest_rows)}")
    safe_print(f"[done] reusable files: {len(local_reusable_files)}")
    safe_print(f"[done] manifest written to {manifest_csv_path.name}, artifact_manifest.json, protocol_note.md, results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        err = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        Path("results.json").write_text(json.dumps(err, indent=2, sort_keys=True), encoding="utf-8")
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        sys.exit(1)