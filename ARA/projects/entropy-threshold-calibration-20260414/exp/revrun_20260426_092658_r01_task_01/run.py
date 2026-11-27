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
import math
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent


def find_ancestor_named(start: Path, name: str) -> Optional[Path]:
    for parent in [start] + list(start.parents):
        if parent.name == name:
            return parent
    return None


def find_project_root(start: Path, project_dir_name: str) -> Optional[Path]:
    for parent in [start] + list(start.parents):
        if parent.name == project_dir_name:
            return parent
    for parent in [start] + list(start.parents):
        if parent.parent is not None and parent.parent.name == "projects":
            return parent
    return None


PROJECTS_DIR = find_ancestor_named(ROOT, "projects") or ROOT.parents[3]
WORKSPACE_DIR = PROJECTS_DIR.parent
PROJECT_A = find_project_root(ROOT, "entropy-abstention-openml-20260415") or (PROJECTS_DIR / "entropy-abstention-openml-20260415")
PROJECT_B = find_project_root(ROOT, "entropy-threshold-calibration-20260414") or (PROJECTS_DIR / "entropy-threshold-calibration-20260414")
ARCHIVE = WORKSPACE_DIR / "reports" / "root_artifacts_archive"


def sha256_file(path: Path, limit: Optional[int] = None) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        if limit is None:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        else:
            h.update(f.read(limit))
    return h.hexdigest()


def read_text(path: Path, limit: int = 4000) -> str:
    try:
        return path.read_text(errors="replace")[:limit]
    except Exception:
        return ""


def try_json(path: Path) -> Optional[Any]:
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def discover_files(root: Path) -> List[Path]:
    if not root.exists():
        return []
    return [p for p in root.rglob("*") if p.is_file() and not p.name.startswith(".")]


def infer_kind(path: Path) -> str:
    s = path.name.lower()
    if s.endswith(".csv"):
        return "csv"
    if s.endswith(".json"):
        return "json"
    if s.endswith(".jsonl"):
        return "jsonl"
    if s.endswith(".md"):
        return "md"
    if s.endswith(".txt"):
        return "txt"
    if s.endswith(".png") or s.endswith(".svg") or s.endswith(".pdf"):
        return "binary"
    return "other"


def compact_rel(path: Path) -> str:
    for base in [PROJECT_A, PROJECT_B, ARCHIVE, ROOT]:
        try:
            return str(path.relative_to(base))
        except Exception:
            pass
    return str(path)


def parse_csv_schema(path: Path, max_rows: int = 3) -> Dict[str, Any]:
    try:
        with path.open(newline="", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            rows = []
            for i, row in enumerate(reader):
                if i >= max_rows:
                    break
                rows.append(row)
            return {"columns": reader.fieldnames or [], "sample_rows": rows, "row_count_sampled": len(rows)}
    except Exception as e:
        return {"error": str(e), "columns": []}


def flatten_json_keys(obj: Any, prefix: str = "", depth: int = 2) -> List[str]:
    keys = []
    if depth < 0:
        return keys
    if isinstance(obj, dict):
        for k, v in obj.items():
            kp = f"{prefix}.{k}" if prefix else str(k)
            keys.append(kp)
            keys.extend(flatten_json_keys(v, kp, depth - 1))
    elif isinstance(obj, list) and obj and depth > 0:
        keys.extend(flatten_json_keys(obj[0], prefix + "[]", depth - 1))
    return keys


def extract_seed_info(obj: Any) -> Dict[str, Any]:
    info = {}
    if isinstance(obj, dict):
        for k in ["seed", "repeat_seed", "data_seed", "random_state"]:
            if k in obj:
                info[k] = obj[k]
        if "seeds" in obj:
            info["seeds"] = obj["seeds"]
        if "seed_file" in obj:
            info["seed_file"] = obj["seed_file"]
    return info


def find_matching_files(files: Sequence[Path], patterns: Sequence[str]) -> List[Path]:
    out = []
    for p in files:
        low = p.name.lower()
        if any(pat in low for pat in patterns):
            out.append(p)
    return out


def scan_root(root: Path) -> Dict[str, Any]:
    files = discover_files(root)
    records = []
    json_records = []
    csv_records = []
    for p in files:
        kind = infer_kind(p)
        rec = {
            "path": str(p),
            "relpath": compact_rel(p),
            "kind": kind,
            "size": p.stat().st_size,
            "sha256": sha256_file(p) if p.stat().st_size <= 20_000_000 else None,
        }
        records.append(rec)
        if kind == "json":
            obj = try_json(p)
            if isinstance(obj, dict):
                json_records.append(
                    {
                        **rec,
                        "top_keys": sorted(list(obj.keys()))[:50],
                        "seed_info": extract_seed_info(obj),
                        "schema_keys": flatten_json_keys(obj, depth=1)[:80],
                    }
                )
        if kind == "csv":
            csv_records.append({**rec, **parse_csv_schema(p)})
    return {"root": str(root), "files": records, "json": json_records, "csv": csv_records}


def analyze_reproducibility(project_scans: Dict[str, Any], archive_scan: Dict[str, Any]) -> Dict[str, Any]:
    all_files = project_scans["files"] + archive_scan["files"]
    by_name = defaultdict(list)
    for r in all_files:
        by_name[Path(r["path"]).name].append(r)

    manifest_patterns = ["manifest", "split", "seed", "metadata", "provenance"]
    result_patterns = ["results.json", "summary.json", "results.csv", "summary.csv"]
    manifest_files = [r for r in all_files if any(p in Path(r["path"]).name.lower() for p in manifest_patterns)]
    result_files = [r for r in all_files if any(p in Path(r["path"]).name.lower() for p in result_patterns)]
    seed_files = [r for r in all_files if "seed" in Path(r["path"]).name.lower()]

    missing_seed_artifacts = []
    missing_split_manifests = []
    reproducible = []
    non_reproducible = []
    exact_regen_candidates = []

    for r in result_files:
        p = Path(r["path"])
        parent_names = {a.name.lower() for a in p.parent.iterdir()} if p.parent.exists() else set()
        has_seed = any("seed" in n for n in parent_names) or any("seed" in n for n in p.name.lower().split("_"))
        has_manifest = any("manifest" in n or "split" in n for n in parent_names) or any("manifest" in n or "split" in n for n in p.name.lower().split("_"))
        if has_seed and has_manifest:
            reproducible.append(r)
            exact_regen_candidates.append({"result": r["relpath"], "reason": "co-located seed/split manifest artifacts"})
        else:
            non_reproducible.append(r)
            if not has_seed:
                missing_seed_artifacts.append(r)
            if not has_manifest:
                missing_split_manifests.append(r)

    # Identify likely repeated-resampling outputs.
    resampling_markers = []
    for r in all_files:
        name = Path(r["path"]).name.lower()
        if any(k in name for k in ["all_runs", "multi_run", "bootstrap", "resampl", "repeat", "paired", "threshold"]):
            resampling_markers.append(r)

    json_with_seeds = []
    for jr in project_scans["json"] + archive_scan["json"]:
        if jr["seed_info"]:
            json_with_seeds.append(jr)

    # Simple finite-population diagnostics from task_05.
    fp_diag = {}
    task5_json = None
    for r in project_scans["json"]:
        if r["relpath"].endswith("task_05/results.json"):
            task5_json = try_json(Path(r["path"]))
            break
    if isinstance(task5_json, dict):
        fp_diag["task5_summary"] = task5_json.get("summary", {})
    all_runs_path = PROJECT_B / "exp" / "task_05" / "all_runs.jsonl"
    if all_runs_path.exists():
        try:
            rows = []
            with all_runs_path.open() as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        continue
            if rows:
                cov = [float(x.get("coverage", 0.0)) for x in rows if isinstance(x, dict) and "coverage" in x]
                val_sizes = [int(x.get("val_size", 0)) for x in rows if isinstance(x, dict) and "val_size" in x]
                total_counts = [int(x.get("total_count", 0)) for x in rows if isinstance(x, dict) and "total_count" in x]
                fp_diag["all_runs_rows"] = len(rows)
                fp_diag["coverage_range"] = [min(cov), max(cov)] if cov else None
                fp_diag["mean_val_size"] = sum(val_sizes) / len(val_sizes) if val_sizes else None
                if cov and total_counts and val_sizes:
                    # conservative approximate finite-population correction for without-replacement sampling
                    fpcs = []
                    for n, N in zip(val_sizes[: len(cov)], total_counts[: len(cov)]):
                        if N > 1 and n > 0:
                            fpcs.append(max(0.0, 1.0 - (n - 1) / (N - 1)))
                    fp_diag["finite_population_correction_range"] = [min(fpcs), max(fpcs)] if fpcs else None
        except Exception as e:
            fp_diag["error"] = str(e)

    return {
        "file_counts": {
            "project_scanned": len(project_scans["files"]),
            "archive": len(archive_scan["files"]),
            "seed_files": len(seed_files),
            "manifest_files": len(manifest_files),
            "result_files": len(result_files),
        },
        "manifest_files": [r["relpath"] for r in manifest_files[:200]],
        "seed_files": [r["relpath"] for r in seed_files[:200]],
        "result_files": [r["relpath"] for r in result_files[:200]],
        "json_with_seeds": json_with_seeds[:100],
        "reproducible_results": [r["relpath"] for r in reproducible[:200]],
        "non_reproducible_results": [r["relpath"] for r in non_reproducible[:200]],
        "missing_seed_artifacts": [r["relpath"] for r in missing_seed_artifacts[:200]],
        "missing_split_manifests": [r["relpath"] for r in missing_split_manifests[:200]],
        "exact_regen_candidates": exact_regen_candidates[:100],
        "resampling_markers": [r["relpath"] for r in resampling_markers[:200]],
        "finite_population_diagnostics": fp_diag,
    }


def build_checklist(audit: Dict[str, Any]) -> str:
    lines = []
    lines.append("# Reproducibility Checklist")
    lines.append("")
    lines.append(f"- Archive scanned: `{ARCHIVE}`")
    lines.append(f"- Project roots scanned: `{PROJECT_A}` and `{PROJECT_B}`")
    lines.append(f"- Result files found: {len(audit['result_files'])}")
    lines.append(f"- Seed-related files found: {len(audit['seed_files'])}")
    lines.append(f"- Split/manifest files found: {len(audit['manifest_files'])}")
    lines.append("")
    lines.append("## Minimal citation checklist")
    lines.append("- Save the exact `results.json` for each experiment stage.")
    lines.append("- Save the seed file or seed field for every stochastic run.")
    lines.append("- Save split manifests for every repeated-resampling or without-replacement protocol.")
    lines.append("- Record calibration/training configs, data version, and any fixed test-set declaration.")
    lines.append("- For resampling-without-replacement, report the validation fraction and note finite-population correction when sampling fraction is non-trivial.")
    lines.append("")
    lines.append("## Audit status")
    if audit["missing_seed_artifacts"]:
        lines.append(f"- Missing seed artifacts for {len(audit['missing_seed_artifacts'])} result files.")
    else:
        lines.append("- No obvious missing seed artifacts in scanned result files.")
    if audit["missing_split_manifests"]:
        lines.append(f"- Missing split manifests for {len(audit['missing_split_manifests'])} result files.")
    else:
        lines.append("- No obvious missing split manifests in scanned result files.")
    lines.append(f"- Fully reproducible candidates: {len(audit['reproducible_results'])}.")
    lines.append("")
    return "\n".join(lines)


def build_fpc_note(audit: Dict[str, Any]) -> str:
    fp = audit.get("finite_population_diagnostics", {})
    cov = fp.get("coverage_range")
    fpc = fp.get("finite_population_correction_range")
    lines = []
    lines.append("# Finite-Population Correction Note")
    lines.append("")
    lines.append("Sampling without replacement reduces variance relative to an infinite-population approximation.")
    if cov:
        lines.append(f"- Observed coverage range in repeated-resampling outputs: {cov[0]:.4f} to {cov[1]:.4f}.")
    if fpc:
        lines.append(f"- Approximate finite-population correction range: {fpc[0]:.4f} to {fpc[1]:.4f}.")
    lines.append("- Deviations matter most when the validation/sample fraction is large, the pool is small, or repeated resamples reuse a substantial fraction of the population.")
    lines.append("- When the sample fraction is small, the correction is near 1 and the infinite-population approximation is usually adequate.")
    lines.append("- For this protocol, treat any result derived from `all_runs.jsonl` as conditional on the exact split IDs and validation sizes; changing those invalidates exact regeneration.")
    return "\n".join(lines)


def main() -> int:
    safe_print("Starting artifact audit...")
    project_a_scan = scan_root(PROJECT_A)
    project_b_scan = scan_root(PROJECT_B)
    archive_scan = scan_root(ARCHIVE)
    audit = analyze_reproducibility(
        {
            "files": project_a_scan["files"] + project_b_scan["files"],
            "json": project_a_scan["json"] + project_b_scan["json"],
            "csv": project_a_scan["csv"] + project_b_scan["csv"],
        },
        archive_scan,
    )

    results = {
        "project_roots": [str(PROJECT_A), str(PROJECT_B), str(ARCHIVE)],
        "audit": audit,
        "counts": {
            "project_files": len(project_a_scan["files"]) + len(project_b_scan["files"]),
            "archive_files": len(archive_scan["files"]),
            "reproducible_results": len(audit["reproducible_results"]),
            "missing_seed_artifacts": len(audit["missing_seed_artifacts"]),
            "missing_split_manifests": len(audit["missing_split_manifests"]),
        },
    }

    if audit["missing_seed_artifacts"] or audit["missing_split_manifests"]:
        seed = {
            "title": "Incomplete provenance for repeated-resampling protocol",
            "summary": "Some result artifacts do not have obvious co-located seed or split-manifest evidence, so exact regeneration may not be guaranteed from the scanned files alone.",
            "seed_type": "reproducibility_risk",
            "trigger": "missing provenance artifacts in scanned experiment outputs",
            "follow_up_questions": [
                "Can the missing seed and split manifests be recovered from upstream pipeline logs or the original task outputs?",
                "Should the paper explicitly distinguish exact regeneration from approximate reconstruction?",
            ],
            "tags": ["reproducibility", "provenance", "splits", "seeds"],
            "confidence": 0.78,
            "evidence_paths": audit["missing_seed_artifacts"][:5] + audit["missing_split_manifests"][:5],
        }
        results["research_seed"] = seed
        with (ROOT / "research_seed.json").open("w", encoding="utf-8") as f:
            json.dump(seed, f, indent=2, sort_keys=True)

    checklist = build_checklist(audit)
    fpc_note = build_fpc_note(audit)

    with (ROOT / "protocol_audit.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)
    with (ROOT / "results.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)
    with (ROOT / "reproducibility_checklist.md").open("w", encoding="utf-8") as f:
        f.write(checklist + "\n")
    with (ROOT / "finite_population_correction_note.md").open("w", encoding="utf-8") as f:
        f.write(fpc_note + "\n")

    safe_print("Wrote protocol_audit.json, results.json, reproducibility_checklist.md, and finite_population_correction_note.md")
    safe_print(f"Reproducible candidates: {len(audit['reproducible_results'])}")
    safe_print(f"Missing seed artifacts: {len(audit['missing_seed_artifacts'])}")
    safe_print(f"Missing split manifests: {len(audit['missing_split_manifests'])}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass
        raise SystemExit(0)
    except Exception as e:
        safe_print(f"ERROR: {e}")
        raise SystemExit(1)