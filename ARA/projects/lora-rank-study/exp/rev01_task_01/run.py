
import os as __ara_os
import sys as __ara_sys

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
import re
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        try:
            return path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""


def load_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        return {"_load_error": f"{type(e).__name__}: {e}", "_path": str(path)}


def dump_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)


def ensure_list(x):
    if x is None:
        return []
    if isinstance(x, list):
        return x
    return [x]


def norm_key(s: Any) -> str:
    s = "" if s is None else str(s)
    s = s.strip().lower()
    s = s.replace("-", "_").replace(" ", "_")
    s = re.sub(r"__+", "_", s)
    return s


def canonical_dataset(name: Any) -> str:
    s = norm_key(name)
    mapping = {
        "agnews": "ag_news",
        "ag_news": "ag_news",
        "sst_2": "sst2",
        "sst2": "sst2",
        "emotion": "emotion",
        "trec": "trec",
        "banking77": "banking77",
        "financial_phrasebank": "financial_phrasebank",
        "imdb": "imdb",
    }
    return mapping.get(s, s)


def canonical_model(name: Any) -> str:
    s = norm_key(name)
    mapping = {
        "distilbert": "distilbert-base-uncased",
        "distilbert_base_uncased": "distilbert-base-uncased",
        "roberta": "roberta-base",
        "roberta_base": "roberta-base",
        "roberta_base_uncased": "roberta-base",
        "roberta-base": "roberta-base",
        "distilbert-base-uncased": "distilbert-base-uncased",
    }
    return mapping.get(s, str(name).strip() if name is not None else "")


def parse_ints_from_text(text: str) -> List[int]:
    vals = []
    for m in re.finditer(r"\b\d+\b", text):
        try:
            vals.append(int(m.group(0)))
        except Exception:
            pass
    return vals


def extract_first_int(pattern: str, text: str) -> Optional[int]:
    m = re.search(pattern, text, flags=re.I | re.S)
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None


def guess_project_root(script_path: Path) -> Path:
    cur = script_path.resolve().parent
    candidates = [cur] + list(cur.parents)
    for cand in candidates:
        if (cand / "projects" / "lora-rank-study" / "exp" / "results_summary.json").exists():
            return cand
        if (cand / "exp" / "results_summary.json").exists() and (cand / "writing" / "revisions").exists():
            return cand
    return cur


def discover_exp_dir(root: Path) -> Path:
    candidates = [
        root / "projects" / "lora-rank-study" / "exp",
        root / "exp",
        root,
    ]
    for cand in candidates:
        if (cand / "results_summary.json").exists():
            return cand
    return root / "exp"


def discover_revision_dir(root: Path) -> Path:
    candidates = [
        root / "projects" / "lora-rank-study" / "writing" / "revisions" / "round_1",
        root / "writing" / "revisions" / "round_1",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    return candidates[0]


def parse_manuscript_claims(revision_dir: Path) -> Dict[str, Any]:
    text_chunks = []
    file_map = {}
    for p in sorted(revision_dir.glob("*")):
        if p.suffix.lower() in {".tex", ".md", ".json"}:
            txt = read_text(p)
            file_map[p.name] = txt
            text_chunks.append(txt)
    full_text = "\n".join(text_chunks)
    lower = full_text.lower()

    datasets = sorted(set(canonical_dataset(x) for x in re.findall(r"\b(AG News|SST-2|Emotion|TREC|Banking77|Financial Phrasebank|IMDB)\b", full_text, flags=re.I)))
    seeds = sorted(set(int(x) for x in re.findall(r"\bseed(?:s)?\b[^0-9]{0,40}((?:\d+\s*,\s*)*\d+)", full_text, flags=re.I) for x in re.findall(r"\d+", x)))
    sample_sizes = sorted(set(int(x) for x in re.findall(r"\b(?:10|20|25|40|50|60|100)\b", full_text)))
    ranks = sorted(set(int(x) for x in re.findall(r"r\s*=\s*(\d+)", full_text)))
    backbone = None
    if "roberta-base" in lower or "roberta base" in lower:
        backbone = "roberta-base"
    elif "distilbert" in lower:
        backbone = "distilbert-base-uncased"

    lora_modules = []
    if "query, key, value, and output" in lower or "q,k,v,o" in lower or "qkv" in lower:
        lora_modules = ["query", "key", "value", "output"]
    elif "query and value" in lower or "q/v" in lower:
        lora_modules = ["query", "value"]

    claims = {
        "datasets": datasets,
        "seed_mentions": seeds,
        "sample_sizes_mentions": sample_sizes,
        "rank_mentions": ranks,
        "backbone": backbone,
        "lora_modules": lora_modules,
        "num_seed_mentions": len(seeds),
        "num_dataset_mentions": len(datasets),
        "files": list(file_map.keys()),
    }
    return claims


def extract_protocol_from_text(text: str) -> Dict[str, Any]:
    lower = text.lower()
    protocol = {}

    if "roberta-base" in lower:
        protocol["backbone"] = "roberta-base"
    elif "distilbert" in lower:
        protocol["backbone"] = "distilbert-base-uncased"

    if "query, key, value, and output" in lower or "all attention projection matrices" in lower:
        protocol["lora_placement"] = ["query", "key", "value", "output"]
    elif "query and value" in lower:
        protocol["lora_placement"] = ["query", "value"]
    elif "query/value" in lower or "q/v" in lower:
        protocol["lora_placement"] = ["query", "value"]

    dataset_pat = re.compile(r"\b(ag news|ag_news|sst-2|sst2|emotion|trec|banking77|financial phrasebank|financial_phrasebank|imdb)\b", re.I)
    protocol["datasets"] = sorted({canonical_dataset(m.group(1)) for m in dataset_pat.finditer(text)})

    sample_sizes = set()
    for m in re.finditer(r"\b(?:10|20|25|40|50|60|100)\b", text):
        try:
            sample_sizes.add(int(m.group(0)))
        except Exception:
            pass
    protocol["sample_sizes_per_class"] = sorted(sample_sizes)

    seeds = set()
    for m in re.finditer(r"\bseed(?:s)?\b[^0-9]{0,60}((?:\d+\s*(?:,|and)\s*)*\d+)", text, flags=re.I):
        for n in re.findall(r"\d+", m.group(1)):
            try:
                seeds.add(int(n))
            except Exception:
                pass
    protocol["seeds"] = sorted(seeds)

    ranks = set()
    for m in re.finditer(r"r\s*=\s*\{?([0-9,\s]+)\}?", text, flags=re.I):
        for n in re.findall(r"\d+", m.group(1)):
            try:
                ranks.add(int(n))
            except Exception:
                pass
    if not ranks:
        for n in re.findall(r"\br\s*=\s*(\d+)", text, flags=re.I):
            try:
                ranks.add(int(n))
            except Exception:
                pass
    protocol["ranks"] = sorted(ranks)

    n_epochs = extract_first_int(r"at most\s+(\d+)\s+epochs", text)
    if n_epochs is not None:
        protocol["max_epochs"] = n_epochs

    m = re.search(r"learning rate\s+\{([^}]+)\}", text, flags=re.I)
    if m:
        protocol["learning_rates"] = [s.strip() for s in m.group(1).split(",") if s.strip()]
    m = re.search(r"dropout\s+\{([^}]+)\}", text, flags=re.I)
    if m:
        protocol["dropouts"] = [s.strip() for s in m.group(1).split(",") if s.strip()]
    return protocol


def walk_json_files(exp_dir: Path) -> List[Path]:
    out = []
    for p in exp_dir.rglob("*.json"):
        out.append(p)
    return sorted(out)


def infer_task_name(path: Path, exp_dir: Path) -> str:
    try:
        rel = path.relative_to(exp_dir)
        return rel.parts[0]
    except Exception:
        return path.parent.name


def collect_task_artifacts(exp_dir: Path) -> Dict[str, Dict[str, Any]]:
    tasks = defaultdict(lambda: {
        "task_dir": None,
        "files": [],
        "status": None,
        "results": None,
        "metadata": None,
        "stdout": None,
        "stderr": None,
        "other_jsons": {},
        "runs": [],
    })

    for task_dir in sorted([p for p in exp_dir.iterdir() if p.is_dir()]):
        name = task_dir.name
        t = tasks[name]
        t["task_dir"] = str(task_dir)
        for p in sorted(task_dir.rglob("*")):
            if p.is_file():
                rel = p.relative_to(task_dir)
                t["files"].append(str(rel))
                if p.name == "status.json":
                    t["status"] = load_json(p)
                elif p.name == "results.json":
                    t["results"] = load_json(p)
                elif p.name == "metadata.json":
                    t["metadata"] = load_json(p)
                elif p.name == "stdout.txt":
                    t["stdout"] = read_text(p)
                elif p.name == "stderr.txt":
                    t["stderr"] = read_text(p)
                elif p.suffix.lower() == ".json":
                    t["other_jsons"][str(rel)] = load_json(p)
    return dict(tasks)


def summarize_run_status(task_name: str, task: Dict[str, Any]) -> Dict[str, Any]:
    status = task.get("status")
    results = task.get("results")
    metadata = task.get("metadata")
    summary = {
        "task": task_name,
        "status": None,
        "completed": 0,
        "failed": 0,
        "missing": 0,
        "total": 0,
        "notes": [],
        "errors": [],
    }

    if isinstance(status, dict) and status:
        summary["status"] = status.get("status", "unknown")
    elif isinstance(results, dict):
        for key in ["successful_runs", "completed_runs"]:
            if isinstance(results.get(key), int):
                summary["completed"] = results[key]
                break
        for key in ["failed_runs", "failed"]:
            if isinstance(results.get(key), int):
                summary["failed"] = results[key]
                break
        for key in ["total_experiments", "total_runs", "total_configurations"]:
            if isinstance(results.get(key), int):
                summary["total"] = results[key]
                break
        if summary["total"] == 0 and isinstance(results.get("results"), list):
            summary["total"] = len(results["results"])
        if summary["completed"] == 0 and summary["failed"] == 0 and isinstance(results.get("results"), list):
            # infer from per-run entries
            for r in results["results"]:
                if isinstance(r, dict):
                    if "error" in r and r.get("error"):
                        summary["failed"] += 1
                    else:
                        summary["completed"] += 1
            summary["total"] = len(results["results"])
        summary["status"] = "success" if summary["completed"] > 0 or summary["total"] == 0 else "failed"
    elif isinstance(metadata, dict):
        summary["status"] = "unknown"
    else:
        summary["status"] = "missing"

    if isinstance(results, dict):
        if results.get("error"):
            summary["errors"].append(results["error"])
        if isinstance(results.get("results"), list):
            errs = [r.get("error") for r in results["results"] if isinstance(r, dict) and r.get("error")]
            summary["errors"].extend([e for e in errs if e])
    if isinstance(task.get("stderr"), str) and task["stderr"].strip():
        st = task["stderr"]
        if "Traceback" in st or "Error" in st or "Exception" in st:
            summary["notes"].append("stderr contains traceback/error output")
    return summary


def parse_results_summary(exp_dir: Path) -> Dict[str, Any]:
    path = exp_dir / "results_summary.json"
    data = load_json(path)
    return data if isinstance(data, dict) else {"_raw": data}


def get_task_01_manifest(task01_results: Dict[str, Any], task01_meta: Dict[str, Any]) -> Dict[str, Any]:
    manifest = {
        "datasets": [],
        "splits": [],
        "errors": [],
    }
    ds = task01_results.get("datasets_processed") or []
    manifest["datasets"] = [canonical_dataset(x) for x in ds]
    splits = task01_results.get("splits_created") or []
    for split in splits:
        if not isinstance(split, dict):
            continue
        d = canonical_dataset(split.get("dataset"))
        n_shot = split.get("n_shot")
        seed = split.get("seed")
        samples = split.get("samples")
        manifest["splits"].append({
            "dataset": d,
            "n_shot": n_shot,
            "seed": seed,
            "samples": samples,
        })
    errs = task01_results.get("errors") or []
    manifest["errors"] = list(errs)
    if isinstance(task01_meta, dict) and "datasets" in task01_meta:
        manifest["dataset_metadata"] = task01_meta["datasets"]
    return manifest


def infer_canonical_protocol(exp_dir: Path, manuscript: Dict[str, Any], summary: Dict[str, Any], tasks: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    # Prefer completed artifact metadata over manuscript assertions.
    task01 = tasks.get("task_01", {})
    task01_results = task01.get("results") if isinstance(task01.get("results"), dict) else {}
    task01_meta = task01.get("metadata") if isinstance(task01.get("metadata"), dict) else {}

    split_manifest = get_task_01_manifest(task01_results if task01_results else {}, task01_meta if task01_meta else {})
    if split_manifest["splits"]:
        datasets = sorted({x["dataset"] for x in split_manifest["splits"]})
        sample_sizes = sorted({int(x["n_shot"]) for x in split_manifest["splits"] if x.get("n_shot") is not None})
        seeds = sorted({int(x["seed"]) for x in split_manifest["splits"] if x.get("seed") is not None})
    else:
        datasets = []
        sample_sizes = []
        seeds = []

    main_runs = []
    for task_name, task in tasks.items():
        results = task.get("results")
        if not isinstance(results, dict):
            continue
        if isinstance(results.get("results"), list):
            main_runs.extend([(task_name, r) for r in results["results"] if isinstance(r, dict)])
        if isinstance(results.get("all_results"), list):
            main_runs.extend([(task_name, r) for r in results["all_results"] if isinstance(r, dict)])

    completed_runs = []
    failed_runs = []
    for task_name, r in main_runs:
        entry = {
            "task": task_name,
            "dataset": canonical_dataset(r.get("dataset")),
            "n_samples": r.get("n_samples", r.get("n_samples_per_class", r.get("samples"))),
            "rank": r.get("rank"),
            "seed": r.get("seed"),
            "status": "failed" if r.get("error") else "completed",
            "error": r.get("error"),
        }
        if entry["status"] == "completed":
            completed_runs.append(entry)
        else:
            failed_runs.append(entry)

    # Canonical protocol is the one actually supported by the artifact split generation plus manuscript where consistent.
    canonical = {
        "datasets": datasets or manuscript.get("datasets", []),
        "sample_sizes_per_class": sample_sizes or manuscript.get("sample_sizes_mentions", []),
        "seeds": seeds or manuscript.get("seed_mentions", []),
        "backbone": summary_model(summary, manuscript, tasks),
        "lora_placement": summary_lora_placement(manuscript, tasks),
        "rank_grid": sorted({int(x.get("rank")) for _, x in main_runs if x.get("rank") is not None}),
        "run_status": {
            "completed_runs": len(completed_runs),
            "failed_runs": len(failed_runs),
            "missing_runs": estimate_missing_runs(exp_dir, tasks, summary, manuscript, datasets, sample_sizes, seeds),
        },
        "split_generation": split_manifest,
        "evidence": {
            "completed_examples": completed_runs[:25],
            "failed_examples": failed_runs[:25],
        },
    }
    return canonical


def summary_model(summary: Dict[str, Any], manuscript: Dict[str, Any], tasks: Dict[str, Dict[str, Any]]) -> str:
    candidates = []
    for task in tasks.values():
        meta = task.get("metadata")
        if isinstance(meta, dict):
            if meta.get("model"):
                candidates.append(canonical_model(meta["model"]))
        res = task.get("results")
        if isinstance(res, dict):
            for k in ["model", "backbone", "base_model"]:
                if res.get(k):
                    candidates.append(canonical_model(res[k]))
            meta2 = res.get("metadata")
            if isinstance(meta2, dict) and meta2.get("model"):
                candidates.append(canonical_model(meta2["model"]))
            info = res.get("experiment_info")
            if isinstance(info, dict) and info.get("model"):
                candidates.append(canonical_model(info["model"]))

    txt = "\n".join([read_text(p) for p in manuscript.get("files", [])]) if isinstance(manuscript.get("files"), list) else ""
    if "roberta-base" in txt.lower():
        candidates.append("roberta-base")
    if "distilbert" in txt.lower():
        candidates.append("distilbert-base-uncased")

    if not candidates:
        # results_summary weak signal
        for task in tasks.values():
            results = task.get("results")
            if isinstance(results, dict):
                if "distilbert-base-uncased" in json.dumps(results).lower():
                    candidates.append("distilbert-base-uncased")
    counts = Counter([c for c in candidates if c])
    if counts:
        return counts.most_common(1)[0][0]
    return ""


def summary_lora_placement(manuscript: Dict[str, Any], tasks: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    text = "\n".join([read_text(p) for p in manuscript.get("files", [])]) if isinstance(manuscript.get("files"), list) else ""
    lower = text.lower()
    placement = None
    if "query, key, value, and output" in lower or "all attention projection matrices" in lower:
        placement = ["query", "key", "value", "output"]
    elif "query and value" in lower or "q/v" in lower:
        placement = ["query", "value"]
    else:
        placement = []

    param_count_claim = None
    m = re.search(r"(\d{1,3}(?:,\d{3})+)\s*trainable parameters at r=1", lower)
    if m:
        param_count_claim = m.group(1)
    return {
        "modules": placement,
        "parameter_count_claim": param_count_claim,
    }


def estimate_missing_runs(exp_dir: Path, tasks: Dict[str, Dict[str, Any]], summary: Dict[str, Any], manuscript: Dict[str, Any], datasets: List[str], sample_sizes: List[int], seeds: List[int]) -> int:
    # Estimate missing as the manuscript's claimed main grid minus completed + failed observed in summary-run style outputs.
    # This is intentionally conservative and based on evidence in the artifacts.
    expected = 0
    if datasets and sample_sizes and seeds:
        # manuscript claims 5 ranks in main sweep
        ranks = manuscript.get("rank_mentions") or [1, 2, 4, 8, 16]
        expected = len(datasets) * len(sample_sizes) * len(seeds) * len(ranks)
    observed = 0
    for task in tasks.values():
        results = task.get("results")
        if isinstance(results, dict):
            if isinstance(results.get("results"), list):
                observed += len([r for r in results["results"] if isinstance(r, dict)])
            if isinstance(results.get("all_results"), list):
                observed += len([r for r in results["all_results"] if isinstance(r, dict)])
    if expected and observed <= expected:
        return max(expected - observed, 0)
    return 0


def build_mismatch_report(manuscript: Dict[str, Any], summary: Dict[str, Any], tasks: Dict[str, Dict[str, Any]], canonical: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []

    method_text = manuscript.get("method_text", "")
    exp_text = manuscript.get("experiments_text", "")
    all_text = manuscript.get("full_text", "")

    def add(section, claim, artifact, status, evidence):
        rows.append({
            "section": section,
            "claim": claim,
            "artifact": artifact,
            "status": status,
            "evidence": evidence,
        })

    # Backbone mismatch
    man_backbone = None
    if "roberta-base" in all_text.lower():
        man_backbone = "roberta-base"
    elif "distilbert" in all_text.lower():
        man_backbone = "distilbert-base-uncased"
    art_backbone = canonical.get("backbone") or ""
    if man_backbone and art_backbone and man_backbone != art_backbone:
        add("method/experiments", "Backbone should be consistent", art_backbone, "mismatch", f"manuscript={man_backbone}; artifact={art_backbone}")

    # Datasets
    man_datasets = set(canonical_dataset(x) for x in re.findall(r"\b(AG News|SST-2|Emotion|TREC|Banking77|Financial Phrasebank|IMDB)\b", all_text, flags=re.I))
    art_datasets = set(canonical.get("datasets") or [])
    if man_datasets and art_datasets and man_datasets != art_datasets:
        add("experiments", "Dataset set should match artifacts", ", ".join(sorted(art_datasets)), "mismatch", f"manuscript={sorted(man_datasets)}; artifact={sorted(art_datasets)}")
    if "trec" in json.dumps(summary).lower() or "trec" in all_text.lower():
        add("artifact_summary", "Artifact summary includes TREC-related failures", "task_03/task_04/task_06", "mismatch_or_failure", "failed tasks mention TREC, while manuscript main experiments center AG News/SST-2/Emotion")

    # Seeds
    man_seeds = sorted(set(int(x) for x in re.findall(r"\b(?:42|43|44|123|456)\b", all_text)))
    art_seeds = sorted(set(canonical.get("seeds") or []))
    if man_seeds and art_seeds and man_seeds != art_seeds:
        add("method/experiments", "Seed list should match artifacts", ", ".join(map(str, art_seeds)), "mismatch", f"manuscript={man_seeds}; artifact={art_seeds}")
    if 43 in man_seeds and 43 not in art_seeds:
        add("experiments", "Seed 43 appears in manuscript but not in actual split-generation artifacts", "task_01", "mismatch", "task_01 uses seeds 42, 123, 456")

    # Sample sizes
    man_samples = sorted(set(int(x) for x in re.findall(r"\b(?:10|20|25|40|50|60|100)\b", all_text)))
    art_samples = sorted(set(canonical.get("sample_sizes_per_class") or []))
    if man_samples and art_samples and man_samples != art_samples:
        add("method/experiments", "Few-shot sample sizes should be consistent", ", ".join(map(str, art_samples)), "mismatch", f"manuscript={man_samples}; artifact={art_samples}")

    # LoRA placement
    man_lora = []
    lower = all_text.lower()
    if "query, key, value, and output" in lower or "all attention projection matrices" in lower:
        man_lora = ["query", "key", "value", "output"]
    elif "query and value" in lower:
        man_lora = ["query", "value"]
    art_lora = canonical.get("lora_placement", {}).get("modules", [])
    if man_lora and art_lora and set(man_lora) != set(art_lora):
        add("method", "LoRA target modules should match across sections", ", ".join(art_lora), "mismatch", f"manuscript={man_lora}; artifact={art_lora}")

    # Run counts
    task_summaries = {name: summarize_run_status(name, task) for name, task in tasks.items()}
    total_completed = sum(v["completed"] for v in task_summaries.values())
    total_failed = sum(v["failed"] for v in task_summaries.values())
    if "225 reported runs" in lower and total_completed < 225:
        add("experiments", "Reported total runs should be substantiated", f"completed={total_completed}, failed={total_failed}", "mismatch", "manuscript claims 225 reported runs but artifacts do not show that many completed runs")
    if any(v["failed"] > 0 for v in task_summaries.values()):
        add("artifact_summary", "Failed runs exist in the experiment tree", f"failed={total_failed}", "failure", "several tasks contain zero completed runs and traceback/errors")

    # Specific artifact mismatches from summary
    rs = summary.get("tasks", {})
    t3 = rs.get("task_03", {})
    t4 = rs.get("task_04", {})
    t6 = rs.get("task_06", {})
    t2 = rs.get("task_02", {})
    if isinstance(t3, dict) and t3.get("metadata", {}).get("model") == "distilbert-base-uncased":
        add("artifact_summary", "Task 03 uses DistilBERT", "distilbert-base-uncased", "mismatch", "results_summary.json task_03 metadata model")
    if isinstance(t2, dict) and t2.get("total_configurations") == 0:
        add("artifact_summary", "Task 02 has no configurations", "total_configurations=0", "failure", "results_summary.json task_02")
    return rows


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def main():
    script_path = Path(__file__).resolve()
    root = guess_project_root(script_path)
    exp_dir = discover_exp_dir(root)
    rev_dir = discover_revision_dir(root)

    safe_print(f"[audit] script={script_path}")
    safe_print(f"[audit] root={root}")
    safe_print(f"[audit] exp_dir={exp_dir}")
    safe_print(f"[audit] revision_dir={rev_dir}")

    manuscript_files = {}
    for p in sorted(rev_dir.glob("*")):
        if p.suffix.lower() in {".tex", ".md", ".json"}:
            manuscript_files[p.name] = p

    full_text = "\n".join(read_text(p) for p in manuscript_files.values())
    method_text = read_text(rev_dir / "method.tex")
    experiments_text = read_text(rev_dir / "experiments.tex")

    manuscript = parse_manuscript_claims(rev_dir)
    manuscript["full_text"] = full_text
    manuscript["method_text"] = method_text
    manuscript["experiments_text"] = experiments_text

    summary = parse_results_summary(exp_dir)
    tasks = collect_task_artifacts(exp_dir)

    safe_print(f"[audit] discovered {len(tasks)} task directories")
    task_status = {name: summarize_run_status(name, task) for name, task in tasks.items()}
    for name in sorted(task_status):
        ts = task_status[name]
        safe_print(f"[audit] {name}: status={ts['status']} completed={ts['completed']} failed={ts['failed']} total={ts['total']}")

    canonical = infer_canonical_protocol(exp_dir, manuscript, summary, tasks)
    mismatch_rows = build_mismatch_report(manuscript, summary, tasks, canonical)

    # Build artifact audit summary
    audit = {
        "source_paths": {
            "exp_dir": str(exp_dir),
            "revision_dir": str(rev_dir),
            "results_summary": str(exp_dir / "results_summary.json"),
        },
        "task_summaries": task_status,
        "aggregate": {
            "tasks_seen": len(tasks),
            "completed_runs": sum(v["completed"] for v in task_status.values()),
            "failed_runs": sum(v["failed"] for v in task_status.values()),
            "missing_runs_estimate": canonical["run_status"]["missing_runs"],
            "tasks_with_errors": [name for name, v in task_status.items() if v["failed"] > 0 or v["status"] == "failed"],
        },
        "results_summary_overview": {
            "present": bool(summary),
            "task_keys": sorted(summary.get("tasks", {}).keys()) if isinstance(summary.get("tasks"), dict) else [],
        },
        "canonical_protocol": canonical,
        "manuscript_claims": {
            "datasets": manuscript.get("datasets", []),
            "backbone": manuscript.get("backbone"),
            "lora_modules": manuscript.get("lora_modules", []),
            "seed_mentions": manuscript.get("seed_mentions", []),
            "sample_size_mentions": manuscript.get("sample_sizes_mentions", []),
            "rank_mentions": manuscript.get("rank_mentions", []),
        },
    }

    manifest = {
        "canonical_protocol": canonical,
        "manuscript_claims": audit["manuscript_claims"],
        "artifact_sources": {
            "task_01_splits": task_01_sources(tasks),
            "results_summary": summary,
        },
        "reconciliation_notes": [
            "Canonical protocol is inferred from actual split-generation artifacts and task outputs, not from prose claims alone.",
            "The manuscript claims and artifact outputs are not fully consistent; see artifact_audit.json and protocol_mismatch_report.csv.",
        ],
    }

    # Metrics for results.json
    counts = Counter(row["status"] for row in mismatch_rows)
    results = {
        "tasks_seen": len(tasks),
        "mismatch_rows": len(mismatch_rows),
        "mismatch_counts": dict(counts),
        "completed_runs": audit["aggregate"]["completed_runs"],
        "failed_runs": audit["aggregate"]["failed_runs"],
        "missing_runs_estimate": audit["aggregate"]["missing_runs_estimate"],
        "canonical_backbone": canonical.get("backbone", ""),
        "canonical_datasets": canonical.get("datasets", []),
        "canonical_sample_sizes_per_class": canonical.get("sample_sizes_per_class", []),
        "canonical_seeds": canonical.get("seeds", []),
    }

    out_manifest = Path("reconciled_manifest.json")
    out_audit = Path("artifact_audit.json")
    out_csv = Path("protocol_mismatch_report.csv")
    out_results = Path("results.json")

    dump_json(out_manifest, manifest)
    dump_json(out_audit, audit)
    write_csv(out_csv, mismatch_rows, ["section", "claim", "artifact", "status", "evidence"])
    dump_json(out_results, results)

    safe_print(f"[audit] wrote {out_manifest}")
    safe_print(f"[audit] wrote {out_audit}")
    safe_print(f"[audit] wrote {out_csv}")
    safe_print(f"[audit] wrote {out_results}")
    safe_print(f"[audit] done: {results['mismatch_rows']} mismatch rows")



def task_01_sources(tasks: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    t = tasks.get("task_01", {})
    results = t.get("results") if isinstance(t.get("results"), dict) else {}
    metadata = t.get("metadata") if isinstance(t.get("metadata"), dict) else {}
    return {
        "results": results,
        "metadata": metadata,
    }


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
    except Exception as e:
        err = {
            "error": f"{type(e).__name__}: {e}",
        }
        try:
            dump_json(Path("results.json"), err)
        except Exception:
            pass
        safe_print(f"[fatal] {type(e).__name__}: {e}")
        raise