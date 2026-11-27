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

import csv
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def read_text_head(path: Path, limit: int = 5000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except Exception:
        return ""


def is_probably_text(path: Path) -> bool:
    suffix = path.suffix.lower()
    return suffix in {".csv", ".json", ".jsonl", ".txt", ".md", ".tsv"}


def list_candidate_roots(script_dir: Path) -> list[Path]:
    roots = []
    seen = set()
    for base in [script_dir] + list(script_dir.parents):
        for rel in [
            Path("paper"),
            Path("reports"),
            Path("writing/paper"),
            Path("writing/revisions"),
            Path("exp"),
            Path("idea"),
            Path("root_artifacts_archive"),
        ]:
            candidate = (base / rel).resolve()
            if candidate.exists() and candidate not in seen:
                seen.add(candidate)
                roots.append(candidate)
    return roots


def infer_tabular_schema(path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    schema: dict[str, Any] = {"columns": [], "row_count": None, "metric_columns": {}}
    try:
        if suffix == ".csv":
            with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                df_columns = reader.fieldnames or []
                df = rows
        elif suffix == ".tsv":
            with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
                reader = csv.DictReader(f, delimiter="\t")
                rows = list(reader)
                df_columns = reader.fieldnames or []
                df = rows
        elif suffix == ".parquet":
            try:
                import pandas as pd  # type: ignore

                df_obj = pd.read_parquet(path)
                df_columns = [str(c) for c in df_obj.columns.tolist()]
                df = df_obj
            except Exception as e:
                schema["error"] = f"{type(e).__name__}: {e}"
                return schema
        elif suffix == ".jsonl":
            rows = []
            with path.open("r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    obj = json.loads(line)
                    rows.append(obj if isinstance(obj, dict) else {"value": obj})
            df_columns = sorted({k for row in rows if isinstance(row, dict) for k in row.keys()})
            df = rows
        elif suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, list):
                rows = data
            elif isinstance(data, dict):
                if all(isinstance(v, list) for v in data.values()):
                    rows = [dict(zip(data.keys(), values)) for values in zip(*data.values())]
                else:
                    rows = [data]
            else:
                rows = [{"value": data}]
            df_columns = sorted({k for row in rows if isinstance(row, dict) for k in row.keys()})
            df = rows
        else:
            return schema
        schema["columns"] = [str(c) for c in df_columns]
        schema["row_count"] = int(len(df))
        prefixes = ["risk_at_cov_", "coverage_", "threshold_", "delta_"]
        metric_columns = {}
        for prefix in prefixes:
            cols = sorted([c for c in df_columns if str(c).startswith(prefix)], key=str)
            if cols:
                metric_columns[prefix] = cols
        schema["metric_columns"] = metric_columns
        if suffix in {".csv", ".tsv"} and df:
            numeric_columns = []
            sample = df[: min(50, len(df))]
            for col in df_columns:
                values = [row.get(col) for row in sample if isinstance(row, dict)]
                parsed = 0
                total = 0
                for v in values:
                    if v in (None, ""):
                        continue
                    total += 1
                    try:
                        float(v)
                        parsed += 1
                    except Exception:
                        pass
                if total and parsed / total >= 0.8:
                    numeric_columns.append(str(col))
            if numeric_columns:
                schema["numeric_columns"] = numeric_columns
    except Exception as e:
        schema["error"] = f"{type(e).__name__}: {e}"
    return schema


def classify_artifact(path: Path) -> str:
    p = str(path).lower()
    if any(x in p for x in ["/paper/", "\\paper\\", "/writing/paper/", "\\writing\\paper\\"]):
        return "paper_output"
    if "/reports/" in p or "\\reports\\" in p:
        return "reports_output"
    if "root_artifacts_archive" in p:
        return "archived_root_artifact"
    if "/exp/" in p or "\\exp\\" in p:
        return "experiment_output"
    if "/idea/" in p or "\\idea\\" in p:
        return "idea_asset"
    return "other"


def comparison_support(name: str, schema: dict[str, Any], path: Path) -> dict[str, Any]:
    cols = set(schema.get("columns", []))
    text = " ".join([path.name.lower(), " ".join(cols).lower()])
    support = {
        "raw": any(k in text for k in ["raw", "failure", "baseline", "input", "record_id", "query", "split", "test"]),
        "structured": any(k in text for k in ["structured", "seed", "hypothesis", "memory", "retrieval", "rerank"]),
        "hybrid": any(k in text for k in ["hybrid", "comparison", "delta", "paired", "ablation", "proxy", "delta_"]),
    }
    if any(prefix in schema.get("metric_columns", {}) for prefix in ["risk_at_cov_", "coverage_", "threshold_", "delta_"]):
        support["hybrid"] = True
    return support


def summarize_manifest(artifacts: list[dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(a["category"] for a in artifacts)
    support_counts = Counter()
    comparison_hits = defaultdict(list)
    for a in artifacts:
        for kind, ok in a["comparison_support"].items():
            if ok:
                support_counts[kind] += 1
                comparison_hits[kind].append(a["relative_path"])
    return {
        "artifact_count": len(artifacts),
        "category_counts": dict(counts),
        "comparison_support_counts": dict(support_counts),
        "comparison_support_examples": {k: v[:10] for k, v in comparison_hits.items()},
    }


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def load_json_safely(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    safe_print(f"Scanning from {script_dir}")

    roots = list_candidate_roots(script_dir)
    if not roots:
        safe_print("No candidate roots found.")
        roots = [script_dir]

    files: list[Path] = []
    seen = set()
    for root in roots:
        for path in root.rglob("*"):
            if path.is_file() and path not in seen:
                seen.add(path)
                files.append(path)

    interesting_suffixes = {".csv", ".json", ".jsonl", ".parquet", ".png", ".pdf", ".svg", ".tsv", ".txt", ".md"}
    artifacts = []
    for path in sorted(files):
        if path.suffix.lower() not in interesting_suffixes:
            continue
        try:
            rel = str(path.relative_to(script_dir))
        except Exception:
            rel = str(path)
        schema = infer_tabular_schema(path) if path.suffix.lower() in {".csv", ".json", ".jsonl", ".parquet", ".tsv"} else {}
        artifact = {
            "path": str(path),
            "relative_path": rel,
            "name": path.name,
            "suffix": path.suffix.lower(),
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "mtime_utc": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(),
            "category": classify_artifact(path),
            "schema": schema,
            "comparison_support": comparison_support(path.name, schema, path),
        }
        if path.suffix.lower() in {".png", ".pdf", ".svg"}:
            artifact["is_figure"] = True
        artifacts.append(artifact)

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "script_dir": str(script_dir),
        "scan_roots": [str(p) for p in roots],
        "artifacts": artifacts,
        "summary": summarize_manifest(artifacts),
    }

    manifest_json_path = script_dir / "artifact_manifest.json"
    manifest_csv_path = script_dir / "artifact_manifest.csv"
    audit_csv_path = script_dir / "protocol_audit.csv"
    audit_json_path = script_dir / "protocol_audit.json"
    input_index_csv_path = script_dir / "input_index.csv"
    input_index_json_path = script_dir / "input_index.json"
    results_path = script_dir / "results.json"

    with manifest_json_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)

    manifest_rows = []
    for a in artifacts:
        schema = a.get("schema", {})
        manifest_rows.append(
            {
                "relative_path": a["relative_path"],
                "category": a["category"],
                "suffix": a["suffix"],
                "size_bytes": a["size_bytes"],
                "sha256": a["sha256"],
                "row_count": schema.get("row_count"),
                "columns": "|".join(schema.get("columns", [])),
                "metric_prefixes": "|".join(sorted(schema.get("metric_columns", {}).keys())),
                "raw_support": a["comparison_support"]["raw"],
                "structured_support": a["comparison_support"]["structured"],
                "hybrid_support": a["comparison_support"]["hybrid"],
            }
        )
    write_csv(
        manifest_csv_path,
        manifest_rows,
        ["relative_path", "category", "suffix", "size_bytes", "sha256", "row_count", "columns", "metric_prefixes", "raw_support", "structured_support", "hybrid_support"],
    )

    audit_rows = []
    needed = [
        "reports/root_artifacts_archive/20260421_root_cleanup",
        "paper/",
        "reports/",
        "writing/paper/",
        "writing/revisions/",
    ]
    lower_paths = [a["relative_path"].lower() for a in artifacts]
    for req in needed:
        present = any(req.lower().rstrip("/") in p for p in lower_paths)
        audit_rows.append({"surface": req, "present": present})
    comp_support = Counter()
    for a in artifacts:
        for k, v in a["comparison_support"].items():
            comp_support[k] += int(bool(v))
    comparisons = {
        "raw": bool(comp_support["raw"]),
        "structured": bool(comp_support["structured"]),
        "hybrid": bool(comp_support["hybrid"]),
    }
    missing_pieces = [r["surface"] for r in audit_rows if not r["present"]]
    write_csv(audit_csv_path, audit_rows, ["surface", "present"])
    audit = {
        "available_comparisons": comparisons,
        "missing_pieces": missing_pieces,
        "surface_audit": audit_rows,
        "artifact_categories": dict(Counter(a["category"] for a in artifacts)),
    }
    with audit_json_path.open("w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2, sort_keys=True)

    input_index = []
    for a in artifacts:
        schema = a.get("schema", {})
        input_index.append(
            {
                "artifact_path": a["relative_path"],
                "category": a["category"],
                "role": (
                    "manifest_source"
                    if a["category"] in {"archived_root_artifact", "experiment_output", "paper_output", "reports_output"}
                    else "supporting_asset"
                ),
                "row_count": schema.get("row_count"),
                "columns": schema.get("columns", []),
                "metric_columns": schema.get("metric_columns", {}),
            }
        )
    write_csv(
        input_index_csv_path,
        [
            {
                "artifact_path": x["artifact_path"],
                "category": x["category"],
                "role": x["role"],
                "row_count": x["row_count"],
                "columns": "|".join(x["columns"] or []),
                "metric_columns": json.dumps(x["metric_columns"], sort_keys=True),
            }
            for x in input_index
        ],
        ["artifact_path", "category", "role", "row_count", "columns", "metric_columns"],
    )
    with input_index_json_path.open("w", encoding="utf-8") as f:
        json.dump({"inputs": input_index}, f, indent=2, sort_keys=True)

    paper_related = [a for a in artifacts if a["category"] in {"paper_output", "reports_output", "archived_root_artifact"}]
    structured = [a for a in artifacts if a["comparison_support"]["structured"]]
    raw = [a for a in artifacts if a["comparison_support"]["raw"]]
    hybrid = [a for a in artifacts if a["comparison_support"]["hybrid"]]
    results = {
        "status": "ok",
        "generated_at_utc": manifest["generated_at_utc"],
        "artifact_manifest_json": str(manifest_json_path.name),
        "artifact_manifest_csv": str(manifest_csv_path.name),
        "protocol_audit_json": str(audit_json_path.name),
        "protocol_audit_csv": str(audit_csv_path.name),
        "input_index_json": str(input_index_json_path.name),
        "input_index_csv": str(input_index_csv_path.name),
        "counts": {
            "total_artifacts": len(artifacts),
            "paper_related_artifacts": len(paper_related),
            "raw_support_artifacts": len(raw),
            "structured_support_artifacts": len(structured),
            "hybrid_support_artifacts": len(hybrid),
        },
        "available_comparisons": comparisons,
        "missing_pieces": missing_pieces,
    }
    with results_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)

    safe_print(f"Wrote {manifest_json_path.name}, {manifest_csv_path.name}, {audit_json_path.name}, {audit_csv_path.name}, {input_index_json_path.name}, {input_index_csv_path.name}, results.json")
    safe_print(f"Artifacts found: {len(artifacts)}")
    safe_print(f"Available comparisons: {comparisons}")
    if missing_pieces:
        safe_print("Missing pieces:", ", ".join(missing_pieces))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())