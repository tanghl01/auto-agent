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
import hashlib
import importlib.metadata as importlib_metadata
import inspect
import json
import os
import re
import subprocess
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def read_json(path: Path) -> Optional[Any]:
    try:
        return json.loads(read_text(path))
    except Exception:
        return None


def relpath(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except Exception:
        return str(path)


def parse_python_list_constant(source: str, name: str) -> List[Any]:
    pattern = re.compile(rf"(?m)^{re.escape(name)}\s*=\s*(.+)$")
    match = pattern.search(source)
    if not match:
        return []
    rhs = match.group(1).strip()
    try:
        value = ast.literal_eval(rhs)
    except Exception:
        return []
    return list(value) if isinstance(value, (list, tuple)) else []


def parse_model_name(source: str) -> Optional[str]:
    for pattern in [
        r'(?m)^MODEL_NAME\s*=\s*["\']([^"\']+)["\']',
        r'from_pretrained\(\s*["\']([^"\']+)["\']',
    ]:
        match = re.search(pattern, source)
        if match:
            return match.group(1)
    return None


def parse_dataset_names(source: str) -> List[str]:
    names: List[str] = []
    config_match = re.search(r"DATASETS?_CONFIG\s*=\s*\{", source)
    if config_match:
        try:
            tree = ast.parse(source)
            for node in tree.body:
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id in {"DATASETS_CONFIG", "DATASET_CONFIGS"}:
                            value = ast.literal_eval(node.value)
                            if isinstance(value, dict):
                                names.extend(str(k) for k in value.keys())
        except Exception:
            pass
    for var_name in ["datasets", "DATASETS"]:
        names.extend(str(x) for x in parse_python_list_constant(source, var_name))
    return sorted({x for x in names if x})


def parse_task_runpy(path: Path) -> Dict[str, Any]:
    source = read_text(path)
    ranks = [int(x) for x in parse_python_list_constant(source, "RANKS") if str(x).isdigit()]
    if not ranks:
        ranks = [int(x) for x in parse_python_list_constant(source, "ranks") if str(x).isdigit()]
    shots = [int(x) for x in parse_python_list_constant(source, "N_SAMPLES") if str(x).isdigit()]
    if not shots:
        shots = [int(x) for x in parse_python_list_constant(source, "SAMPLE_SIZES") if str(x).isdigit()]
    if not shots:
        shots = [int(x) for x in parse_python_list_constant(source, "n_values") if str(x).isdigit()]
    seeds = [int(x) for x in parse_python_list_constant(source, "SEEDS") if str(x).isdigit()]
    if not seeds:
        seeds = [int(x) for x in parse_python_list_constant(source, "seeds") if str(x).isdigit()]
    result = {
        "path": str(path),
        "datasets": parse_dataset_names(source),
        "ranks": ranks,
        "shots": shots,
        "seeds": seeds,
        "backbone": parse_model_name(source),
        "config_hash": sha256_text(source) if source else None,
    }
    return result


def classify_error(error_text: str) -> str:
    text = (error_text or "").lower()
    if not text:
        return ""
    if "unexpected keyword argument 'evaluation_strategy'" in text:
        return "trainer_api_mismatch"
    if "dataset scripts are no longer supported" in text:
        return "dataset_loader_mismatch"
    if "original column name" in text and "not in the dataset" in text:
        return "label_column_mismatch"
    if "401" in text or "403" in text or "unauthenticated" in text:
        return "hub_auth_or_download_issue"
    return "runtime_error"


def load_task_result_records(task_name: str, task_dir: Path, root: Path) -> List[Dict[str, Any]]:
    candidates = sorted(task_dir.glob("results/**/*.json")) + sorted(task_dir.glob("*.json"))
    records: List[Dict[str, Any]] = []
    for path in candidates:
        payload = read_json(path)
        if not isinstance(payload, dict):
            continue
        result_lists: List[Tuple[str, List[Any]]] = []
        for key in ["results", "all_results"]:
            if isinstance(payload.get(key), list):
                result_lists.append((key, payload[key]))
        if not result_lists and isinstance(payload.get("summary"), dict):
            continue
        for source_key, items in result_lists:
            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                row = dict(item)
                row["_task"] = task_name
                row["_path"] = relpath(path, root)
                row["_source_key"] = source_key
                row["_row_index"] = idx
                row["_artifact_id"] = f"{task_name}:{relpath(path, root)}:{source_key}:{idx}"
                records.append(row)
    return records


def extract_smoke_signals(task_dir: Path, task_name: str, root: Path) -> List[Dict[str, Any]]:
    signals: List[Dict[str, Any]] = []
    for file_name in ["stdout.txt", "stderr.txt"]:
        path = task_dir / file_name
        if not path.exists():
            continue
        text = read_text(path)
        if not text:
            continue
        matches = re.findall(
            r"Starting experiment:\s*([a-zA-Z0-9_\-]+),\s*n=(\d+),\s*r=(\d+),\s*seed=(\d+)",
            text,
        )
        for dataset, shot, rank, seed in matches:
            snippet = ""
            marker = f"Starting experiment: {dataset}, n={shot}, r={rank}, seed={seed}"
            idx = text.find(marker)
            if idx >= 0:
                snippet = text[idx : idx + 600]
            error = ""
            error_match = re.search(r"ERROR in experiment:\s*(.+)", snippet)
            if error_match:
                error = error_match.group(1).strip()
            signals.append(
                {
                    "_task": task_name,
                    "_path": relpath(path, root),
                    "_artifact_id": f"{task_name}:{relpath(path, root)}:{dataset}:n{shot}:r{rank}:s{seed}",
                    "dataset": dataset,
                    "n_samples": int(shot),
                    "rank": int(rank),
                    "seed": int(seed),
                    "error": error,
                    "_stderr_stdout_signal": True,
                }
            )
    return signals


def run_git(args: List[str], cwd: Path) -> str:
    try:
        proc = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return proc.stdout.strip()
        return proc.stderr.strip()
    except Exception:
        return ""


def inspect_environment() -> Dict[str, Any]:
    env: Dict[str, Any] = {"versions": {}, "signatures": {}}
    for pkg in ["transformers", "datasets", "accelerate", "peft", "torch", "numpy", "pandas", "scikit-learn"]:
        try:
            env["versions"][pkg] = importlib_metadata.version(pkg)
        except importlib_metadata.PackageNotFoundError:
            env["versions"][pkg] = None
    try:
        from transformers import TrainingArguments  # type: ignore

        env["signatures"]["TrainingArguments.__init__"] = str(inspect.signature(TrainingArguments.__init__))
    except Exception as exc:
        env["signatures"]["TrainingArguments.__init__"] = f"unavailable: {exc}"
    try:
        from peft import LoraConfig  # type: ignore

        env["signatures"]["LoraConfig.__init__"] = str(inspect.signature(LoraConfig.__init__))
    except Exception as exc:
        env["signatures"]["LoraConfig.__init__"] = f"unavailable: {exc}"
    return env


def build_canonical_spec(exp_dir: Path) -> Dict[str, Any]:
    metadata_path = exp_dir / "task_01" / "metadata.json"
    metadata = read_json(metadata_path) or {}
    datasets = sorted(metadata.get("datasets", {}).keys())
    shots = sorted(int(x) for x in metadata.get("n_shots", []))
    seeds = sorted(int(x) for x in metadata.get("seeds", []))

    task_specs = {}
    for task_name in ["task_03", "task_04", "task_06", "task_07"]:
        run_py = exp_dir / task_name / "run.py"
        if run_py.exists():
            task_specs[task_name] = parse_task_runpy(run_py)
    result_metadata_fallbacks = {
        "task_03": exp_dir / "task_03" / "results" / "rank_sweep_low_data.json",
        "task_04": exp_dir / "task_04" / "results" / "rank_sweep_medium_data.json",
        "task_06": exp_dir / "task_06" / "results" / "validation_datasets.json",
        "task_07": exp_dir / "task_07" / "results" / "gpt2_validation.json",
    }
    for task_name, result_path in result_metadata_fallbacks.items():
        payload = read_json(result_path)
        if not isinstance(payload, dict) or task_name not in task_specs:
            continue
        spec = task_specs[task_name]
        metadata_blocks = [payload, payload.get("metadata"), payload.get("experiment_info")]
        for block in metadata_blocks:
            if not isinstance(block, dict):
                continue
            if not spec.get("datasets") and isinstance(block.get("datasets"), list):
                spec["datasets"] = [str(x) for x in block["datasets"]]
            if not spec.get("ranks") and isinstance(block.get("ranks"), list):
                spec["ranks"] = [int(x) for x in block["ranks"] if str(x).isdigit()]
            if not spec.get("shots"):
                for key in ["n_samples", "n_values"]:
                    if isinstance(block.get(key), list):
                        spec["shots"] = [int(x) for x in block[key] if str(x).isdigit()]
                        break
            if not spec.get("seeds") and isinstance(block.get("seeds"), list):
                spec["seeds"] = [int(x) for x in block["seeds"] if str(x).isdigit()]
            if not spec.get("backbone"):
                for key in ["model", "model_name"]:
                    if block.get(key):
                        spec["backbone"] = str(block[key])
                        break

    rank_union = set()
    for spec in task_specs.values():
        if spec.get("backbone") == "distilbert-base-uncased":
            rank_union.update(spec.get("ranks", []))
    for result_path in [
        exp_dir / "task_03" / "results" / "rank_sweep_low_data.json",
        exp_dir / "task_04" / "results" / "rank_sweep_medium_data.json",
        exp_dir / "task_06" / "results" / "validation_datasets.json",
    ]:
        payload = read_json(result_path)
        if not isinstance(payload, dict):
            continue
        candidate_lists = []
        for key in ["ranks"]:
            if isinstance(payload.get(key), list):
                candidate_lists.append(payload.get(key))
        metadata = payload.get("metadata")
        if isinstance(metadata, dict) and isinstance(metadata.get("ranks"), list):
            candidate_lists.append(metadata.get("ranks"))
        experiment_info = payload.get("experiment_info")
        if isinstance(experiment_info, dict) and isinstance(experiment_info.get("ranks"), list):
            candidate_lists.append(experiment_info.get("ranks"))
        for values in candidate_lists:
            rank_union.update(int(x) for x in values if str(x).isdigit())
    rank_union = sorted(rank_union)
    if not rank_union:
        rank_union = [1, 2, 4, 8, 16, 32]

    backbone_counts = Counter(spec.get("backbone") for spec in task_specs.values() if spec.get("backbone"))
    backbone = backbone_counts.most_common(1)[0][0] if backbone_counts else "distilbert-base-uncased"

    return {
        "datasets": datasets,
        "shots": shots,
        "seeds": seeds,
        "ranks": rank_union,
        "backbone": backbone,
        "method": "lora",
        "split_metadata_path": relpath(metadata_path, exp_dir.parent),
        "task_protocols": task_specs,
    }


def normalize_observed_records(records: Iterable[Dict[str, Any]], canonical: Dict[str, Any]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    canonical_backbone = canonical["backbone"]
    for record in records:
        dataset = record.get("dataset")
        if not dataset:
            continue
        shot = record.get("n_samples", record.get("shot"))
        rank = record.get("rank")
        seed = record.get("seed")
        try:
            shot = int(shot)
            rank = int(rank)
            seed = int(seed)
        except Exception:
            continue
        task_name = record.get("_task", "")
        backbone = canonical_backbone
        if task_name == "task_07":
            backbone = "gpt2"
        elif task_name and canonical["task_protocols"].get(task_name, {}).get("backbone"):
            backbone = canonical["task_protocols"][task_name]["backbone"]
        error = str(record.get("error", "") or "")
        status = "complete" if not error else "partial"
        normalized.append(
            {
                "dataset": str(dataset),
                "shot": shot,
                "rank": rank,
                "seed": seed,
                "method": "lora",
                "backbone": backbone,
                "task": task_name,
                "artifact_path": record.get("_path", ""),
                "artifact_id": record.get("_artifact_id", ""),
                "error": error,
                "error_mode": classify_error(error),
                "status": status,
                "raw_record": record,
            }
        )
    return normalized


def provenance_sources_for_row(row: Dict[str, Any], exp_dir: Path) -> Dict[str, Any]:
    dataset = row["dataset"]
    shot = row["shot"]
    seed = row["seed"]
    task_name = row["task"]
    task_dir = exp_dir / task_name if task_name else None
    split_rel = ""
    split_path = exp_dir / "task_01" / "datasets" / f"{dataset}_{shot}shot_seed{seed}.parquet"
    if split_path.exists():
        split_rel = relpath(split_path, exp_dir.parent)
    config_rel = relpath(task_dir / "run.py", exp_dir.parent) if task_dir and (task_dir / "run.py").exists() else ""
    stdout_rel = relpath(task_dir / "stdout.txt", exp_dir.parent) if task_dir and (task_dir / "stdout.txt").exists() else ""
    stderr_rel = relpath(task_dir / "stderr.txt", exp_dir.parent) if task_dir and (task_dir / "stderr.txt").exists() else ""
    result_rel = row.get("artifact_path", "")
    checkpoint_dir = ""
    if task_dir and (task_dir / "checkpoints").exists():
        checkpoint_dir = relpath(task_dir / "checkpoints", exp_dir.parent)
    return {
        "split_artifact": split_rel,
        "config_artifact": config_rel,
        "result_artifact": result_rel,
        "stdout_artifact": stdout_rel,
        "stderr_artifact": stderr_rel,
        "checkpoint_artifact": checkpoint_dir,
    }


def main() -> None:
    task_dir = Path(__file__).resolve().parent
    exp_dir = task_dir.parent
    repo_root = exp_dir.parent.parent

    safe_print("Building provenance reconciliation manifest...")
    canonical = build_canonical_spec(exp_dir)

    expected_formula = (
        f"{len(canonical['datasets'])} datasets * {len(canonical['shots'])} shots * "
        f"{len(canonical['seeds'])} seeds * {len(canonical['ranks'])} ranks * 1 backbone"
    )
    expected_total = (
        len(canonical["datasets"])
        * len(canonical["shots"])
        * len(canonical["seeds"])
        * len(canonical["ranks"])
    )

    safe_print(f"Canonical grid: {expected_formula} = {expected_total} expected runs")

    raw_records: List[Dict[str, Any]] = []
    for task_name in ["task_03", "task_04", "task_06", "task_07"]:
        task_path = exp_dir / task_name
        if not task_path.exists():
            continue
        raw_records.extend(load_task_result_records(task_name, task_path, exp_dir.parent))
        raw_records.extend(extract_smoke_signals(task_path, task_name, exp_dir.parent))

    observed = normalize_observed_records(raw_records, canonical)
    exact_lookup: Dict[Tuple[str, int, int, int], List[Dict[str, Any]]] = defaultdict(list)
    nearby_lookup: Dict[Tuple[str, int, int], List[Dict[str, Any]]] = defaultdict(list)
    for row in observed:
        exact_lookup[(row["dataset"], row["shot"], row["rank"], row["seed"])].append(row)
        nearby_lookup[(row["dataset"], row["shot"], row["rank"])].append(row)

    manifest_rows: List[Dict[str, Any]] = []
    mismatch_counter: Counter[str] = Counter()
    status_counter: Counter[str] = Counter()

    for dataset in canonical["datasets"]:
        for shot in canonical["shots"]:
            for seed in canonical["seeds"]:
                for rank in canonical["ranks"]:
                    key = (dataset, shot, rank, seed)
                    exact_matches = exact_lookup.get(key, [])
                    nearby_matches = nearby_lookup.get((dataset, shot, rank), [])
                    status = "missing"
                    reason = "missing_artifact"
                    selected: List[Dict[str, Any]] = []

                    if exact_matches:
                        selected = exact_matches
                        if any(match["status"] == "complete" for match in exact_matches):
                            status = "complete"
                            reason = "exact_complete_match"
                        else:
                            status = "partial"
                            reason = "exact_partial_match"
                    elif nearby_matches:
                        selected = nearby_matches
                        status = "mismatched"
                        mismatch_kinds = set()
                        for match in nearby_matches:
                            if match["dataset"] != dataset:
                                mismatch_kinds.add("dataset_mismatch")
                            if match["backbone"] != canonical["backbone"]:
                                mismatch_kinds.add("backbone_mismatch")
                            if match["seed"] != seed:
                                mismatch_kinds.add("seed_mismatch")
                            if match["shot"] != shot:
                                mismatch_kinds.add("shot_mismatch")
                            if match["rank"] != rank:
                                mismatch_kinds.add("rank_mismatch")
                        if not mismatch_kinds:
                            mismatch_kinds.add("protocol_mismatch")
                        reason = "|".join(sorted(mismatch_kinds))
                        for kind in mismatch_kinds:
                            mismatch_counter[kind] += 1

                    provenance = {}
                    if selected:
                        provenance = provenance_sources_for_row(selected[0], exp_dir)
                    else:
                        split_path = exp_dir / "task_01" / "datasets" / f"{dataset}_{shot}shot_seed{seed}.parquet"
                        provenance = {
                            "split_artifact": relpath(split_path, exp_dir.parent) if split_path.exists() else "",
                            "config_artifact": "",
                            "result_artifact": "",
                            "stdout_artifact": "",
                            "stderr_artifact": "",
                            "checkpoint_artifact": "",
                        }

                    error_messages = sorted({match["error"] for match in selected if match.get("error")})
                    error_modes = sorted({match["error_mode"] for match in selected if match.get("error_mode")})
                    matched_backbones = sorted({match["backbone"] for match in selected if match.get("backbone")})
                    matched_datasets = sorted({match["dataset"] for match in selected if match.get("dataset")})
                    matched_seeds = sorted({match["seed"] for match in selected if "seed" in match})

                    gold_row = (
                        status == "complete"
                        and bool(provenance.get("split_artifact"))
                        and bool(provenance.get("config_artifact"))
                        and bool(provenance.get("result_artifact"))
                        and bool(provenance.get("stdout_artifact") or provenance.get("stderr_artifact"))
                        and bool(provenance.get("checkpoint_artifact"))
                    )

                    row = {
                        "dataset": dataset,
                        "shot": shot,
                        "seed": seed,
                        "rank": rank,
                        "method": canonical["method"],
                        "backbone": canonical["backbone"],
                        "status": status,
                        "status_reason": reason,
                        "matched_artifact_count": len(selected),
                        "matched_artifact_ids": [match["artifact_id"] for match in selected],
                        "matched_tasks": sorted({match["task"] for match in selected if match.get("task")}),
                        "matched_backbones": matched_backbones,
                        "matched_datasets": matched_datasets,
                        "matched_seeds": matched_seeds,
                        "error_modes": error_modes,
                        "error_messages": error_messages,
                        "gold_row_eligible": gold_row,
                        "provenance_source": "exact_artifact" if selected else "canonical_grid_only",
                    }
                    row.update(provenance)
                    manifest_rows.append(row)
                    status_counter[status] += 1

    manifest_rows = sorted(
        manifest_rows,
        key=lambda row: (row["dataset"], row["shot"], row["seed"], row["rank"]),
    )

    reconciliation_columns = [
        "dataset",
        "shot",
        "seed",
        "rank",
        "backbone",
        "status",
        "status_reason",
        "gold_row_eligible",
        "provenance_source",
        "split_artifact",
        "config_artifact",
        "result_artifact",
        "stdout_artifact",
        "stderr_artifact",
        "checkpoint_artifact",
        "matched_tasks",
        "matched_backbones",
        "matched_datasets",
        "matched_seeds",
        "error_modes",
        "error_messages",
        "matched_artifact_ids",
    ]
    reconciliation_rows = [{column: row.get(column) for column in reconciliation_columns} for row in manifest_rows]

    manifest_csv = task_dir / "canonical_run_manifest.csv"
    manifest_json = task_dir / "canonical_run_manifest.json"
    reconciliation_csv = task_dir / "provenance_reconciliation_table.csv"
    reconciliation_json = task_dir / "provenance_reconciliation_table.json"
    smoke_json = task_dir / "environment_smoke_test_report.json"

    with manifest_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(manifest_rows[0].keys()) if manifest_rows else [])
        if manifest_rows:
            writer.writeheader()
            writer.writerows(manifest_rows)
    with reconciliation_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=reconciliation_columns)
        writer.writeheader()
        writer.writerows(reconciliation_rows)
    manifest_json.write_text(json.dumps(manifest_rows, indent=2), encoding="utf-8")
    reconciliation_json.write_text(json.dumps(reconciliation_rows, indent=2), encoding="utf-8")

    safe_print(f"Wrote manifest rows: {len(manifest_rows)}")

    env_info = inspect_environment()
    git_top = Path(run_git(["git", "rev-parse", "--show-toplevel"], repo_root) or str(repo_root))
    earliest_commit = run_git(
        ["git", "log", "--reverse", "--format=%H\t%ad\t%s", "--date=short", "--", "projects/lora-rank-study/exp/task_01", "projects/lora-rank-study/exp/task_06"],
        git_top,
    ).splitlines()
    earliest_commit_info = {"commit": None, "date": None, "subject": None}
    if earliest_commit:
        parts = earliest_commit[0].split("\t", 2)
        if len(parts) == 3:
            earliest_commit_info = {"commit": parts[0], "date": parts[1], "subject": parts[2]}

    smoke_report = {
        "repo_root": str(git_top),
        "requirements_path": relpath(exp_dir / "task_01" / "requirements.txt", git_top),
        "requirements": read_text(exp_dir / "task_01" / "requirements.txt").splitlines(),
        "current_environment": env_info,
        "earliest_commit_with_relevant_slice": earliest_commit_info,
        "slice_definition": {
            "dataset": canonical["datasets"][0] if canonical["datasets"] else None,
            "shot": canonical["shots"][0] if canonical["shots"] else None,
            "ranks": canonical["ranks"][:2],
            "seeds": canonical["seeds"],
            "backbone": canonical["backbone"],
        },
        "evidence": [
            "task_01 metadata defines canonical datasets, shots, and seeds",
            "task_06 run.py exposes distilbert-based validation slice with ranks [2, 8, 16] and seeds [42, 43, 44]",
            "task_01 requirements pin transformers==4.36.2 and peft==0.7.1",
        ],
        "current_env_risk_flags": [],
    }
    missing_packages = sorted(pkg for pkg, version in env_info["versions"].items() if not version)
    if missing_packages:
        smoke_report["current_env_risk_flags"].append(
            "Current interpreter is missing expected packages: " + ", ".join(missing_packages)
        )
    training_sig = env_info["signatures"].get("TrainingArguments.__init__", "")
    if "evaluation_strategy" not in training_sig and "eval_strategy" in training_sig:
        smoke_report["current_env_risk_flags"].append("TrainingArguments uses eval_strategy instead of evaluation_strategy")
    smoke_report_path = smoke_json
    smoke_report_path.write_text(json.dumps(smoke_report, indent=2), encoding="utf-8")

    summary = {
        "canonical_protocol": {
            "datasets": canonical["datasets"],
            "shots": canonical["shots"],
            "seeds": canonical["seeds"],
            "ranks": canonical["ranks"],
            "backbone": canonical["backbone"],
            "method": canonical["method"],
            "expected_total_formula": expected_formula,
            "expected_total": expected_total,
            "task_protocols": canonical["task_protocols"],
        },
        "counts": dict(status_counter),
        "missing_run_count": int(status_counter.get("missing", 0)),
        "partial_run_count": int(status_counter.get("partial", 0)),
        "mismatched_run_count": int(status_counter.get("mismatched", 0)),
        "complete_run_count": int(status_counter.get("complete", 0)),
        "mismatch_breakdown": dict(mismatch_counter),
        "gold_row_eligible_count": int(sum(1 for row in manifest_rows if row.get("gold_row_eligible"))),
        "manifest_outputs": {
            "csv": manifest_csv.name,
            "json": manifest_json.name,
            "reconciliation_csv": reconciliation_csv.name,
            "reconciliation_json": reconciliation_json.name,
            "smoke_test_json": smoke_json.name,
        },
        "environment_smoke_test": smoke_report,
    }

    results_path = task_dir / "results.json"
    results_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    safe_print(f"Saved summary to {results_path.name}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        Path("results.json").write_text(json.dumps(error_payload, indent=2), encoding="utf-8")
        safe_print(f"Fatal error: {exc}", file=sys.stderr)
        sys.exit(1)