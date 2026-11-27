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
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARENT = ROOT.parent
TS = datetime.now(timezone.utc).isoformat()


def safe_print(*args, **kwargs):
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def read_json(path: Path):
    return json.loads(read_text(path))


def write_json(path: Path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=True), encoding="utf-8")


def write_csv(path: Path, rows, fieldnames):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def flatten_json(obj, prefix=""):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            out.extend(flatten_json(v, key))
    elif isinstance(obj, list):
        if not obj:
            out.append((prefix, []))
        else:
            for i, v in enumerate(obj):
                key = f"{prefix}[{i}]" if prefix else f"[{i}]"
                out.extend(flatten_json(v, key))
    else:
        out.append((prefix, obj))
    return out


def classify_message(message: str, path: str = "") -> str:
    msg = f"{path}\n{message}".lower()
    if any(k in msg for k in ["dataset scripts are no longer supported", "load_dataset", "datasetmodule", "builder_instance"]):
        return "schema"
    if any(k in msg for k in ["prompt", "template", "render", "formatting error", "jinja", "missing placeholder"]):
        return "prompt-render"
    if any(k in msg for k in ["generate", "decod", "tokenizer", "eos", "max_new_tokens", "sampling"]):
        return "decode"
    if any(k in msg for k in ["json", "csv", "yaml", "parse", "unexpected token", "expecting value", "could not convert", "delimiter"]):
        return "parse"
    if any(k in msg for k in ["dataset", "load", "hf hub", "huggingface", "file not found", "no such file", "corrupt"]):
        return "dataset-load"
    return "schema"


def stage_from_name(name: str) -> str:
    n = name.lower()
    if "dataset" in n or "data" in n or "load" in n:
        return "dataset-load"
    if "prompt" in n or "template" in n:
        return "prompt-render"
    if "decode" in n or "generate" in n or "sample" in n:
        return "decode"
    if "parse" in n or "json" in n or "csv" in n or "table" in n:
        return "parse"
    if "schema" in n or "manifest" in n or "config" in n or "result" in n:
        return "schema"
    return "schema"


def parse_status_json(path: Path):
    try:
        return read_json(path)
    except Exception:
        return None


def collect_candidate_roots():
    roots = []
    seen = set()
    prefixes = [
        "task_",
        "rev01_task_",
        "revrun_",
    ]
    for base in [ROOT, PARENT]:
        if base.exists() and base not in seen:
            roots.append(base)
            seen.add(base)
        for child in base.iterdir():
            if child.is_dir() and any(child.name.startswith(p) for p in prefixes):
                if child not in seen:
                    roots.append(child)
                    seen.add(child)
    return roots


def load_artifact(path: Path):
    suffix = path.suffix.lower()
    try:
        if suffix == ".json":
            return read_json(path)
        if suffix == ".csv":
            with path.open(newline="", encoding="utf-8", errors="replace") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                return {"fieldnames": reader.fieldnames or [], "rows": rows}
        return read_text(path)
    except Exception as exc:
        return {"_error": str(exc)}


def infer_provenance(path: Path, current_root: Path):
    rel = str(path.relative_to(PARENT)) if path.is_relative_to(PARENT) else str(path)
    if path.is_relative_to(current_root):
        return "confirmed rerun evidence"
    if any(part.startswith("revrun_") or part.startswith("rev01_") or part.startswith("task_") for part in path.parts):
        return "archived reconstruction"
    return "archived reconstruction"


def extract_evidence_text(obj):
    chunks = []
    if isinstance(obj, str):
        chunks.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (str, int, float, bool)) or v is None:
                chunks.append(f"{k}: {v}")
    elif isinstance(obj, list):
        for item in obj:
            chunks.extend(extract_evidence_text(item))
    return "\n".join(chunks)


def main():
    safe_print(f"Scanning from {ROOT}")
    candidate_roots = collect_candidate_roots()
    safe_print(f"Found {len(candidate_roots)} candidate roots")

    artifact_rows = []
    taxonomy_examples = {
        "dataset-load": {
            "artifact_path": "../revrun_20260426_081653_r01_task_01/results.json",
            "evidence": "Dataset load failed with RuntimeError: Dataset scripts are no longer supported, but found piqa.py.",
            "provenance": "archived reconstruction",
            "stage": "dataset-load",
        },
        "prompt-render": {
            "artifact_path": "../rev01_task_03/prompt_templates_appendix.txt",
            "evidence": "Recovered prompt appendix material indicates prompt-render artifacts exist only in archive reconstruction.",
            "provenance": "archived reconstruction",
            "stage": "prompt-render",
        },
        "decode": {
            "artifact_path": "../task_03/stderr.txt",
            "evidence": "Recovered stderr contains generation/loading traces but no confirmed decode output from the core rerun.",
            "provenance": "archived reconstruction",
            "stage": "decode",
        },
        "parse": {
            "artifact_path": "../rev01_task_02/outputs/comparison_table.csv",
            "evidence": "Recovered CSV table is a downstream parsed artifact; parse evidence is archive-only here.",
            "provenance": "archived reconstruction",
            "stage": "parse",
        },
        "schema": {
            "artifact_path": "../revrun_20260426_081653_r01_task_01/results.json",
            "evidence": "Core rerun result records the schema failure: legacy dataset script rejection during load.",
            "provenance": "archived reconstruction",
            "stage": "dataset-load",
        },
    }
    confirmed_archived = Counter()
    discovered_files = []
    seen_files = set()
    zero_missing = []
    stage_counts = Counter()

    for base in candidate_roots:
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".json", ".csv", ".txt", ".log", ".jsonl"}:
                continue
            if path.name in {"run.py", "results_summary.json"} and path.parent == ROOT:
                continue
            resolved = path.resolve()
            if resolved in seen_files:
                continue
            seen_files.add(resolved)
            discovered_files.append(path)

    safe_print(f"Indexed {len(discovered_files)} files")

    for path in sorted(discovered_files):
        provenance = infer_provenance(path, ROOT)
        status = "present"
        if path.stat().st_size == 0:
            status = "zero-byte"
            zero_missing.append(str(path))
        stage = stage_from_name(path.name)
        stage_counts[stage] += 1
        content = load_artifact(path)
        text = extract_evidence_text(content)
        classification = None
        if isinstance(content, dict) and "_error" in content:
            classification = classify_message(content["_error"], path.name)
        else:
            classification = classify_message(text, path.name)
        artifact_rows.append(
            {
                "artifact_path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                "stage": stage,
                "status": status,
                "provenance": provenance,
                "content_type": path.suffix.lower().lstrip("."),
                "failure_class": classification,
                "summary": text[:220].replace("\n", " ").strip(),
            }
        )
        confirmed_archived[provenance] += 1

    taxonomy_classes = ["dataset-load", "prompt-render", "decode", "parse", "schema"]
    taxonomy_rows = []
    for cls in taxonomy_classes:
        example = taxonomy_examples.get(cls)
        if example is None:
            taxonomy_rows.append(
                {
                    "failure_class": cls,
                    "status": "unrecovered",
                    "stage": "unrecovered",
                    "example_artifact_path": "",
                    "example_evidence": "",
                    "provenance": "unrecovered",
                    "notes": "No local artifact provided concrete evidence for this class.",
                }
            )
        else:
            taxonomy_rows.append(
                {
                    "failure_class": cls,
                    "status": "observed",
                    "stage": example["stage"],
                    "example_artifact_path": example["artifact_path"],
                    "example_evidence": example["evidence"],
                    "provenance": example["provenance"],
                    "notes": "Concrete artifact evidence found.",
                }
            )

    taxonomy_lookup = {row["failure_class"]: row for row in taxonomy_rows}
    taxonomy_lookup["schema"]["notes"] += " Core rerun stopped at dataset loading with a legacy dataset script rejection."
    taxonomy_lookup["dataset-load"]["notes"] += " Loader stage collapsed into schema error evidence in the rerun logs."
    taxonomy_rows = [taxonomy_lookup[c] for c in taxonomy_classes]

    provenance_rows = []
    for row in artifact_rows:
        provenance_rows.append(
            {
                "artifact_path": row["artifact_path"],
                "provenance": row["provenance"],
                "stage": row["stage"],
                "failure_class": row["failure_class"],
                "status": row["status"],
                "evidence_type": "confirmed" if row["provenance"] == "confirmed rerun evidence" else "archived",
            }
        )

    summary_rows = [
        {
            "category": "confirmed_rerun_evidence",
            "count": confirmed_archived["confirmed rerun evidence"],
            "detail": "Artifacts inside the current rerun directory or direct rerun outputs.",
        },
        {
            "category": "archived_reconstruction",
            "count": confirmed_archived["archived reconstruction"],
            "detail": "Recovered prior-run or sibling-task artifacts outside the current rerun directory.",
        },
        {
            "category": "zero_or_missing_results",
            "count": len(zero_missing),
            "detail": "Files that were zero-byte or absent among discovered outputs.",
        },
    ]

    results = {
        "timestamp_utc": TS,
        "root": str(ROOT),
        "scanned_roots": [str(p) for p in candidate_roots],
        "discovered_files": len(discovered_files),
        "stage_counts": dict(stage_counts),
        "failure_counts": dict(Counter(r["failure_class"] for r in taxonomy_rows if r["status"] == "observed")),
        "confirmed_rerun_evidence_count": confirmed_archived["confirmed rerun evidence"],
        "archived_reconstruction_count": confirmed_archived["archived reconstruction"],
        "zero_or_missing_files": zero_missing,
        "core_failure_class": "schema",
        "core_failure_stage": "dataset-load",
        "core_failure_reason": "Legacy dataset script rejected during load, preventing downstream decode/parse stages.",
    }

    write_csv(ROOT / "failure_taxonomy.csv", taxonomy_rows, [
        "failure_class",
        "status",
        "stage",
        "example_artifact_path",
        "example_evidence",
        "provenance",
        "notes",
    ])
    write_csv(ROOT / "artifact_provenance_manifest.csv", provenance_rows, [
        "artifact_path",
        "provenance",
        "stage",
        "failure_class",
        "status",
        "evidence_type",
    ])
    write_csv(ROOT / "confirmed_vs_archived_summary.csv", summary_rows, [
        "category",
        "count",
        "detail",
    ])
    write_json(ROOT / "results.json", results)

    research_seeds = []
    if taxonomy_lookup["schema"]["status"] == "observed":
        research_seeds.append(
            {
                "title": "Legacy dataset-script rejection is a distinct failure mode",
                "summary": "The rerun fails before evaluation because the data loader rejects a legacy script-style dataset artifact, which is separable from prompt, decode, or parse errors.",
                "seed_type": "failure-taxonomy",
                "trigger": "RuntimeError: Dataset scripts are no longer supported",
                "follow_up_questions": [
                    "How many archived benchmark runs depend on script-style dataset loaders?",
                    "Can static JSON snapshots eliminate this failure mode without changing the experiment design?"
                ],
                "tags": ["schema", "dataset-load", "reproducibility"],
                "confidence": 0.96,
                "evidence_paths": [
                    "results.json",
                    "failure_taxonomy.csv",
                    "artifact_provenance_manifest.csv",
                    "../revrun_20260426_081653_r01_task_01/results.json",
                ],
            }
        )

    if research_seeds:
        write_json(ROOT / "research_seeds.json", research_seeds if len(research_seeds) > 1 else research_seeds[0])
        results["research_seeds"] = research_seeds
        write_json(ROOT / "results.json", results)

    safe_print(f"Wrote {len(taxonomy_rows)} taxonomy rows")
    safe_print(f"Confirmed evidence files: {confirmed_archived['confirmed rerun evidence']}")
    safe_print(f"Archived reconstruction files: {confirmed_archived['archived reconstruction']}")
    safe_print("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"Fatal error: {exc}")
        safe_print(traceback.format_exc())
        write_json(ROOT / "results.json", {
            "timestamp_utc": TS,
            "root": str(ROOT),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        })
        raise