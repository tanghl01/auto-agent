#!/usr/bin/env python3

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
import re
import sys
import time
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

try:
    import pandas as pd
except Exception:  # pragma: no cover
    pd = None


def safe_print(*args, **kwargs):
    try:
        if "flush" not in kwargs:
            kwargs["flush"] = True
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def json_default(value):
    if isinstance(value, Path):
        return str(value)
    if np is not None and isinstance(value, np.generic):
        return value.item()
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, default=json_default)
        handle.write("\n")


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write(text)


def write_csv(path, rows, fieldnames):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def read_json(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_jsonl(path):
    rows = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            raw = line.strip()
            if not raw:
                continue
            try:
                rows.append(json.loads(raw))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_no} of {path}: {exc}") from exc
    return rows


def safe_float(value):
    try:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        result = float(value)
        if not math.isfinite(result):
            return None
        return result
    except Exception:
        return None


def slugify(text):
    text = "" if text is None else str(text).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_")


def normalize_label(value):
    key = slugify(value)
    aliases = {
        "supported": "supported",
        "support": "supported",
        "partial": "partial",
        "partially_supported": "partial",
        "unsupported": "unsupported",
        "not_supported": "unsupported",
        "fabricated": "fabricated",
        "hallucinated": "fabricated",
        "fake": "fabricated",
        "abstain": "abstained",
        "abstained": "abstained",
        "missing": "abstained",
        "unknown": "abstained",
        "confused": "confused",
    }
    return aliases.get(key, key)


def normalize_split(value):
    key = slugify(value)
    aliases = {
        "train": "train",
        "dev": "dev",
        "valid": "dev",
        "validation": "dev",
        "calibration": "calibration",
        "calib": "calibration",
        "threshold": "threshold",
        "tuning": "threshold",
        "test": "test",
        "holdout": "test",
        "eval": "eval",
    }
    return aliases.get(key, key)


def candidate_roots(task_dir):
    roots = [task_dir, task_dir.parent]
    seen = set()
    ordered = []
    for root in roots:
        root = root.resolve()
        if str(root) not in seen and root.exists():
            seen.add(str(root))
            ordered.append(root)
    return ordered


def discover_files(task_dir):
    exts = {
        ".csv",
        ".json",
        ".jsonl",
        ".npy",
        ".npz",
        ".parquet",
        ".txt",
        ".log",
    }
    files = []
    for root in candidate_roots(task_dir):
        try:
            for path in root.rglob("*"):
                if path.is_file() and path.suffix.lower() in exts:
                    if path.name in {"run.py", "results.json", "research_seed.json", "research_seeds.json"}:
                        continue
                    files.append(path.resolve())
        except Exception:
            continue
    unique = []
    seen = set()
    for path in sorted(files, key=lambda p: (len(str(p)), str(p))):
        if str(path) not in seen:
            seen.add(str(path))
            unique.append(path)
    return unique


def infer_kind(path):
    name = path.name.lower()
    parts = set(slugify(p) for p in path.parts)
    if "annotation" in name or "annot" in name or "label" in name or "gold" in name:
        return "annotation"
    if "metric" in name or "result" in name or "score" in name or "eval" in name:
        return "evaluation"
    if "log" in name or "stderr" in name or "stdout" in name:
        return "log"
    if "retrieval" in name or "retriev" in name:
        return "retrieval"
    if "output" in name or "prediction" in name or "pred" in name:
        return "model_output"
    if any(token in parts for token in {"benchmark", "benchmarks", "data", "dataset"}):
        return "benchmark"
    return "artifact"


def load_tabular(path):
    suffix = path.suffix.lower()
    if suffix == ".csv":
        if pd is None:
            with path.open("r", encoding="utf-8", newline="") as handle:
                return list(csv.DictReader(handle))
        return pd.read_csv(path)
    if suffix == ".parquet":
        if pd is None:
            raise RuntimeError("pandas is unavailable for parquet loading")
        return pd.read_parquet(path)
    raise ValueError(f"Unsupported tabular format: {path}")


def inspect_schema(path):
    suffix = path.suffix.lower()
    info = {"path": str(path), "suffix": suffix, "kind": infer_kind(path)}
    try:
        stat = path.stat()
        info["size_bytes"] = stat.st_size
        info["mtime_utc"] = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
    except Exception:
        pass

    try:
        if suffix in {".csv", ".parquet"}:
            df = load_tabular(path)
            if pd is not None and hasattr(df, "columns"):
                info["rows"] = int(len(df))
                info["columns"] = list(df.columns)
                info["column_count"] = int(len(df.columns))
                info["schema"] = {col: str(dtype) for col, dtype in df.dtypes.items()}
                numeric_cols = []
                for col in df.columns:
                    if pd.api.types.is_numeric_dtype(df[col]):
                        numeric_cols.append(col)
                info["numeric_columns"] = numeric_cols
                info["sample_rows"] = df.head(3).replace({np.nan: None}).to_dict(orient="records") if np is not None else df.head(3).to_dict(orient="records")
            else:
                info["rows"] = int(len(df))
                info["columns"] = sorted({key for row in df for key in row.keys()})
                info["column_count"] = len(info["columns"])
                info["schema"] = {col: "unknown" for col in info["columns"]}
                info["numeric_columns"] = []
                info["sample_rows"] = df[:3]
        elif suffix == ".json":
            data = read_json(path)
            info["json_type"] = type(data).__name__
            if isinstance(data, dict):
                info["keys"] = sorted(list(data.keys()))
                info["key_count"] = len(data)
            elif isinstance(data, list):
                info["length"] = len(data)
                if data and isinstance(data[0], dict):
                    key_counter = Counter()
                    for item in data[:100]:
                        if isinstance(item, dict):
                            key_counter.update(item.keys())
                    info["keys"] = sorted(key_counter.keys())
                    info["key_count"] = len(key_counter)
                    info["sample_rows"] = data[:3]
            else:
                info["value_preview"] = str(data)[:500]
        elif suffix == ".jsonl":
            rows = read_jsonl(path)
            info["json_type"] = "jsonl"
            info["length"] = len(rows)
            if rows and isinstance(rows[0], dict):
                key_counter = Counter()
                for item in rows[:100]:
                    if isinstance(item, dict):
                        key_counter.update(item.keys())
                info["keys"] = sorted(key_counter.keys())
                info["key_count"] = len(key_counter)
                info["sample_rows"] = rows[:3]
        elif suffix == ".npy":
            arr = np.load(path, allow_pickle=True)
            info["array_shape"] = list(arr.shape)
            info["array_dtype"] = str(arr.dtype)
        elif suffix == ".npz":
            arr = np.load(path, allow_pickle=True)
            info["npz_keys"] = sorted(list(arr.files))
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            info["line_count"] = len(lines)
            info["preview"] = lines[:5]
    except Exception as exc:
        info["inspect_error"] = f"{type(exc).__name__}: {exc}"
    return info


def gather_artifacts(task_dir):
    rows = [inspect_schema(path) for path in discover_files(task_dir)]
    return rows


def choose_primary_dataset(artifacts):
    scored = []
    for art in artifacts:
        cols = {c.lower() for c in art.get("columns", [])}
        keys = {k.lower() for k in art.get("keys", [])}
        score = 0
        if art.get("kind") == "annotation":
            score += 4
        if art.get("kind") in {"benchmark", "evaluation"}:
            score += 2
        if any(token in cols or token in keys for token in ["label", "labels", "annotation", "gold", "support", "verdict"]):
            score += 3
        if any(token in cols or token in keys for token in ["id", "example_id", "claim_id", "paper_id"]):
            score += 1
        if art["suffix"] in {".csv", ".parquet", ".json", ".jsonl"}:
            score += 1
        scored.append((score, art))
    scored.sort(key=lambda item: (-item[0], item[1]["path"]))
    return scored[0][1] if scored else None


def load_dataset_rows(path):
    suffix = path.suffix.lower()
    if suffix in {".csv", ".parquet"}:
        df = load_tabular(path)
        if pd is not None and hasattr(df, "to_dict"):
            return df.replace({np.nan: None}).to_dict(orient="records") if np is not None else df.to_dict(orient="records"), list(df.columns)
        cols = sorted({key for row in df for key in row.keys()})
        return df, cols
    if suffix == ".json":
        data = read_json(path)
        if isinstance(data, list):
            if data and isinstance(data[0], dict):
                return data, sorted({k for row in data if isinstance(row, dict) for k in row.keys()})
            return [{"value": item} for item in data], ["value"]
        if isinstance(data, dict):
            if all(isinstance(v, (dict, list)) for v in data.values()):
                rows = []
                for key, value in data.items():
                    if isinstance(value, dict):
                        row = {"group": key, **value}
                    else:
                        row = {"group": key, "value": value}
                    rows.append(row)
                cols = sorted({k for row in rows for k in row.keys()})
                return rows, cols
            return [{"key": k, "value": v} for k, v in data.items()], ["key", "value"]
        return [{"value": data}], ["value"]
    if suffix == ".jsonl":
        rows = read_jsonl(path)
        cols = sorted({k for row in rows if isinstance(row, dict) for k in row.keys()})
        return rows, cols
    if suffix == ".npy":
        arr = np.load(path, allow_pickle=True)
        rows = [{"index": i, "value": arr[i].item() if hasattr(arr[i], "item") else arr[i]} for i in range(len(arr))]
        return rows, ["index", "value"]
    if suffix == ".npz":
        arr = np.load(path, allow_pickle=True)
        rows = [{"key": key, "shape": list(arr[key].shape), "dtype": str(arr[key].dtype)} for key in arr.files]
        return rows, ["key", "shape", "dtype"]
    raise ValueError(f"Unsupported dataset format: {path}")


def clean_snapshot_rows(rows, columns):
    cleaned = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        cleaned_row = {}
        for col in columns:
            value = row.get(col)
            if np is not None and isinstance(value, np.generic):
                value = value.item()
            if isinstance(value, float) and not math.isfinite(value):
                value = None
            if isinstance(value, (list, dict)):
                cleaned_row[col] = value
            elif value is None:
                cleaned_row[col] = None
            else:
                cleaned_row[col] = value
        cleaned.append(cleaned_row)
    return cleaned


def detect_metric_columns(columns):
    families = {
        "fabrication": [],
        "support": [],
        "confusion": [],
        "lambda": [],
        "coverage": [],
        "threshold": [],
        "delta": [],
    }
    for col in columns:
        lower = col.lower()
        if lower.startswith(("risk_at_cov_", "coverage_", "threshold_", "delta_")):
            if lower.startswith("coverage_"):
                families["coverage"].append(col)
            elif lower.startswith("threshold_"):
                families["threshold"].append(col)
            elif lower.startswith("delta_"):
                families["delta"].append(col)
            else:
                families["coverage"].append(col)
        if "fabricat" in lower or "hallucin" in lower or "unsupported" in lower:
            families["fabrication"].append(col)
        if "support" in lower or "supported" in lower:
            families["support"].append(col)
        if "confus" in lower or "confound" in lower or "mistake" in lower:
            families["confusion"].append(col)
        if "lambda" in lower or re.search(r"(^|_)l(_|$)", lower):
            families["lambda"].append(col)
    for key in families:
        families[key] = sorted(set(families[key]))
    return families


def extract_metric_definitions(columns):
    families = detect_metric_columns(columns)
    definitions = {
        "fabrication_categories": {
            "supported": "Claim is directly supported by retrieved or cited evidence.",
            "partial": "Claim is partially supported but requires synthesis or inference.",
            "unsupported": "Claim is not supported by evidence but is not necessarily invented.",
            "fabricated": "Claim or citation is invented, mismatched, or hallucinated.",
            "abstained": "Model declined, omitted, or could not produce an answer.",
        },
        "confusion_categories": {
            "supported_vs_partial": "Borderline support errors where evidence exists but response overstates certainty.",
            "unsupported_vs_fabricated": "Real but unsupported statements versus invented ones.",
            "abstention_vs_rejection": "Missing answers versus explicit refusal or rejection.",
        },
        "lambda_sensitivity_inputs": families["lambda"],
        "metric_families": families,
    }
    return definitions


def infer_split_protocol(artifacts, columns):
    text_hits = []
    split_candidates = []
    for art in artifacts:
        path_text = art["path"].lower()
        if any(token in path_text for token in ["calib", "threshold", "dev", "valid", "validation", "train", "test", "holdout"]):
            text_hits.append(art["path"])
    for col in columns:
        if "split" in col.lower() or "fold" in col.lower() or "subset" in col.lower():
            split_candidates.append(col)
    return {
        "available_split_columns": sorted(split_candidates),
        "calibration_or_threshold_artifacts": sorted(text_hits),
        "protocol": "If split columns exist, use calibration/dev for threshold selection and reserve test/holdout for final reporting; otherwise treat the discovered split labels as immutable and document the split source path in the manifest.",
    }


def build_manifest(artifacts):
    manifest = []
    for art in artifacts:
        record = {
            "path": art["path"],
            "kind": art.get("kind"),
            "suffix": art.get("suffix"),
            "size_bytes": art.get("size_bytes"),
            "mtime_utc": art.get("mtime_utc"),
            "rows": art.get("rows"),
            "columns": art.get("columns"),
            "keys": art.get("keys"),
            "schema": art.get("schema"),
            "numeric_columns": art.get("numeric_columns"),
            "inspect_error": art.get("inspect_error"),
        }
        manifest.append(record)
    return manifest


def build_protocol_note(task_dir, manifest, snapshot_meta, metric_defs, split_protocol):
    lines = []
    lines.append(f"Artifact audit timestamp: {utc_now()}")
    lines.append(f"Task directory: {task_dir.resolve()}")
    lines.append("")
    lines.append("Discovered artifact families:")
    for item in manifest[:200]:
        lines.append(f"- {item['kind']}: {item['path']}")
    lines.append("")
    lines.append("Metric definitions:")
    lines.append(json.dumps(metric_defs, indent=2, ensure_ascii=False, default=json_default))
    lines.append("")
    lines.append("Split protocol:")
    lines.append(json.dumps(split_protocol, indent=2, ensure_ascii=False, default=json_default))
    lines.append("")
    lines.append("Snapshot:")
    lines.append(json.dumps(snapshot_meta, indent=2, ensure_ascii=False, default=json_default))
    return "\n".join(lines) + "\n"


def main():
    started = time.time()
    task_dir = Path(__file__).resolve().parent
    safe_print(f"[{utc_now()}] Starting artifact audit in {task_dir}")

    artifacts = gather_artifacts(task_dir)
    safe_print(f"[{utc_now()}] Discovered {len(artifacts)} candidate artifacts")

    manifest = build_manifest(artifacts)
    write_json("artifact_manifest.json", {"generated_at_utc": utc_now(), "artifacts": manifest})

    primary = choose_primary_dataset(artifacts)
    cleaned_rows = []
    snapshot_columns = []
    snapshot_source = None
    snapshot_meta = {"available": False}
    if primary:
        try:
            rows, columns = load_dataset_rows(Path(primary["path"]))
            cleaned_rows = clean_snapshot_rows(rows, columns)
            snapshot_columns = columns
            snapshot_source = primary["path"]
            snapshot_meta = {
                "available": True,
                "source_path": snapshot_source,
                "row_count": len(cleaned_rows),
                "column_count": len(snapshot_columns),
                "columns": snapshot_columns,
            }
            write_json("cleaned_evaluation_snapshot.json", {
                "generated_at_utc": utc_now(),
                "source_path": snapshot_source,
                "columns": snapshot_columns,
                "rows": cleaned_rows,
            })
            safe_print(f"[{utc_now()}] Wrote cleaned snapshot from {snapshot_source}")
        except Exception as exc:
            snapshot_meta = {
                "available": False,
                "source_path": primary["path"],
                "error": f"{type(exc).__name__}: {exc}",
            }
            safe_print(f"[{utc_now()}] Snapshot load failed for {primary['path']}: {exc}")
    else:
        write_json("cleaned_evaluation_snapshot.json", {
            "generated_at_utc": utc_now(),
            "source_path": None,
            "columns": [],
            "rows": [],
        })

    all_columns = snapshot_columns[:]
    metric_defs = extract_metric_definitions(all_columns)
    split_protocol = infer_split_protocol(artifacts, all_columns)

    protocol_note = build_protocol_note(task_dir, manifest, snapshot_meta, metric_defs, split_protocol)
    write_text("protocol_note.txt", protocol_note)

    research_seeds = []
    if primary and snapshot_meta.get("available") and cleaned_rows:
        df = pd.DataFrame(cleaned_rows) if pd is not None else None
        label_cols = []
        if df is not None:
            label_cols = [c for c in df.columns if "label" in c.lower() or "annotation" in c.lower() or "verdict" in c.lower() or "category" in c.lower()]
        else:
            columns = cleaned_rows[0].keys()
            label_cols = [c for c in columns if "label" in c.lower() or "annotation" in c.lower() or "verdict" in c.lower() or "category" in c.lower()]
        if label_cols:
            col = label_cols[0]
            values = [normalize_label(row.get(col)) for row in cleaned_rows if isinstance(row, dict)]
            counts = Counter(values)
            if "fabricated" in counts and counts.get("fabricated", 0) > 0 and counts.get("supported", 0) > 0:
                frac = counts["fabricated"] / max(1, sum(counts.values()))
                if frac >= 0.25:
                    research_seeds.append({
                        "title": "High fabrication mass despite mixed-support annotations",
                        "summary": "The discovered evaluation snapshot contains a substantial fabricated subset alongside supported examples, which may indicate a hard boundary failure rather than a uniform quality gap.",
                        "seed_type": "negative_result",
                        "trigger": f"fabricated_fraction={round(frac, 4)} from column={col}",
                        "follow_up_questions": [
                            "Does fabrication concentrate in a specific split, domain, or retrieval regime?",
                            "Is the effect driven by one annotation source or a calibration threshold?",
                            "Do borderline partial-support items collapse into fabrication under stricter scoring?",
                        ],
                        "tags": ["fabrication", "support", "split", "threshold"],
                        "confidence": round(min(0.95, 0.5 + frac / 2.0), 3),
                        "evidence_paths": [snapshot_source],
                    })

    output = {
        "success": True,
        "generated_at_utc": utc_now(),
        "task_directory": str(task_dir),
        "artifact_count": len(manifest),
        "manifest_path": "artifact_manifest.json",
        "snapshot_path": "cleaned_evaluation_snapshot.json",
        "protocol_note_path": "protocol_note.txt",
        "primary_snapshot_source": snapshot_source,
        "snapshot_available": snapshot_meta.get("available", False),
        "snapshot_rows": snapshot_meta.get("row_count", 0),
        "snapshot_columns": snapshot_meta.get("column_count", 0),
        "metric_definitions": metric_defs,
        "split_protocol": split_protocol,
        "discovered_artifacts": Counter(item.get("kind", "artifact") for item in manifest),
        "elapsed_seconds": round(time.time() - started, 6),
    }
    if research_seeds:
        write_json("research_seeds.json", research_seeds)
        output["research_seeds_path"] = "research_seeds.json"
        output["research_seeds"] = research_seeds

    write_json("results.json", output)
    safe_print(f"[{utc_now()}] Wrote results.json and supporting artifacts")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        raise SystemExit(0)
    except Exception as exc:
        safe_print(f"[{utc_now()}] ERROR: {type(exc).__name__}: {exc}")
        safe_print(traceback.format_exc())
        try:
            write_json("results.json", {
                "success": False,
                "generated_at_utc": utc_now(),
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            })
        except Exception:
            pass
        raise SystemExit(1)