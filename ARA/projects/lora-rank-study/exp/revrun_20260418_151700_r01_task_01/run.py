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
import inspect
import importlib
import importlib.metadata as md
import json
import os
import re
import subprocess
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global PRINT_ENABLED
    if not PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(read_text(path))


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def normalize_dataset_name(name: Any) -> str:
    if name is None:
        return ""
    value = str(name).strip()
    mapping = {
        "agnews": "ag_news",
        "ag_news": "ag_news",
        "sst-2": "sst2",
        "sst2": "sst2",
        "emotion": "emotion",
        "trec": "trec",
        "banking77": "banking77",
        "financial_phrasebank": "financial_phrasebank",
    }
    return mapping.get(value, value)


def classify_error_mode(message: str, canonical_backbone: str = "distilbert-base-uncased") -> str:
    text = (message or "").lower()
    if not text:
        return ""
    if "unexpected keyword argument 'evaluation_strategy'" in text:
        return "trainer_api_mismatch"
    if "please specify `num_layers` in `peft_config`" in text:
        return "prefix_config_mismatch"
    if "unexpected keyword argument 'prefix_projection'" in text:
        return "prefix_config_mismatch"
    if "prefixtuningconfig" in text and "unexpected keyword argument" in text:
        return "prefix_config_mismatch"
    if "peft" in text and "unexpected keyword argument" in text:
        return "peft_config_mismatch"
    if "dataset scripts are no longer supported" in text:
        return "dataset_loader_legacy_script"
    if canonical_backbone.lower() not in text and "gpt2" in text:
        return "backbone_contamination"
    if "roberta" in text and canonical_backbone.lower() not in text:
        return "backbone_contamination"
    return "other_error"


def git(*args: str, cwd: Path) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        return result.stdout
    except Exception:
        return ""


def find_repo_root(start: Path) -> Path:
    current = start.resolve()
    for candidate in [current, *current.parents]:
        if (candidate / ".git").exists():
            return candidate
    raise RuntimeError("Could not locate repository root from __file__")


def find_project_root(start: Path) -> Path:
    current = start.resolve()
    for candidate in [current, *current.parents]:
        if candidate.name == "lora-rank-study" and candidate.parent.name == "projects":
            return candidate
    raise RuntimeError("Could not locate projects/lora-rank-study from __file__")


def safe_literal_eval(node: ast.AST) -> Any:
    try:
        return ast.literal_eval(node)
    except Exception:
        return None


def parse_python_config(path: Path) -> Dict[str, Any]:
    text = read_text(path)
    tree = ast.parse(text)
    config: Dict[str, Any] = {"path": str(path), "lists": {}, "dicts": {}, "models": []}

    class Visitor(ast.NodeVisitor):
        def visit_Assign(self, node: ast.Assign) -> None:
            value = safe_literal_eval(node.value)
            for target in node.targets:
                if isinstance(target, ast.Name):
                    name = target.id
                    if isinstance(value, list):
                        config["lists"][name] = value
                    elif isinstance(value, dict):
                        config["dicts"][name] = value
                    elif isinstance(value, str) and ("model" in name.lower() or name.endswith("_NAME")):
                        config["models"].append(value)
            self.generic_visit(node)

        def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
            if isinstance(node.target, ast.Name) and node.value is not None:
                value = safe_literal_eval(node.value)
                if isinstance(value, list):
                    config["lists"][node.target.id] = value
                elif isinstance(value, dict):
                    config["dicts"][node.target.id] = value
                elif isinstance(value, str) and ("model" in node.target.id.lower() or node.target.id.endswith("_NAME")):
                    config["models"].append(value)
            self.generic_visit(node)

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.value is not None:
                    value = safe_literal_eval(item.value)
                    if isinstance(value, str) and "model" in item.target.id.lower():
                        config["models"].append(value)
            self.generic_visit(node)

    Visitor().visit(tree)

    regex_patterns = {
        "ranks": re.compile(r"(?m)^\s*(?:RANKS|ranks)\s*=\s*(\[[^\]]+\])"),
        "seeds": re.compile(r"(?m)^\s*(?:SEEDS|seeds)\s*=\s*(\[[^\]]+\])"),
        "shots": re.compile(r"(?m)^\s*(?:N_SAMPLES|N_SHOTS|SAMPLE_SIZES|n_values|n_samples)\s*=\s*(\[[^\]]+\])"),
        "datasets": re.compile(r"(?m)^\s*datasets\s*=\s*(\[[^\]]+\])"),
        "model": re.compile(r'(?m)^\s*(?:MODEL_NAME|model_name)\s*(?::[^=]+)?=\s*"([^"]+)"'),
    }
    for key, pattern in regex_patterns.items():
        match = pattern.search(text)
        if not match:
            continue
        if key == "model":
            config["models"].append(match.group(1))
        else:
            try:
                config["lists"][key] = ast.literal_eval(match.group(1))
            except Exception:
                pass
    config["models"] = sorted({item for item in config["models"] if isinstance(item, str)})
    return config


def extract_experiment_protocol(exp_dir: Path) -> Dict[str, Any]:
    task03_cfg = parse_python_config(exp_dir / "task_03" / "run.py")
    task04_cfg = parse_python_config(exp_dir / "task_04" / "run.py")
    task06_cfg = parse_python_config(exp_dir / "task_06" / "run.py")
    task07_cfg = parse_python_config(exp_dir / "task_07" / "run.py")

    def dict_keys(cfg: Dict[str, Any], *names: str) -> List[str]:
        for name in names:
            value = cfg["dicts"].get(name)
            if isinstance(value, dict):
                return [normalize_dataset_name(key) for key in value.keys()]
        return []

    def list_value(cfg: Dict[str, Any], *names: str) -> List[Any]:
        for name in names:
            value = cfg["lists"].get(name)
            if isinstance(value, list):
                return value
        return []

    rank_union = sorted(
        {
            int(v)
            for cfg in [task03_cfg, task04_cfg, task06_cfg]
            for key in ("RANKS", "ranks")
            for v in cfg["lists"].get(key, [])
            if isinstance(v, (int, float))
        }
    )
    backbone_counts = Counter()
    for cfg in [task03_cfg, task04_cfg, task06_cfg]:
        for model_name in cfg.get("models", []):
            backbone_counts[model_name] += 1

    primary_backbone = backbone_counts.most_common(1)[0][0] if backbone_counts else "distilbert-base-uncased"
    task_datasets = {
        "task_03": sorted(set(dict_keys(task03_cfg, "DATASETS_CONFIG", "DATASET_CONFIGS"))),
        "task_04": [normalize_dataset_name(item) for item in list_value(task04_cfg, "datasets")],
        "task_06": [normalize_dataset_name(item) for item in list_value(task06_cfg, "datasets")],
        "task_07": sorted(set(dict_keys(task07_cfg, "DATASET_CONFIGS", "DATASETS_CONFIG"))),
    }
    task_shots = {
        "task_03": sorted({int(v) for v in list_value(task03_cfg, "N_SAMPLES") if isinstance(v, (int, float))}),
        "task_04": sorted({int(v) for v in ([task04_cfg["lists"].get("n_samples_per_class")] if task04_cfg["lists"].get("n_samples_per_class") is not None else []) if isinstance(v, (int, float))}),
        "task_06": sorted({int(v) for v in list_value(task06_cfg, "n_values") if isinstance(v, (int, float))}),
        "task_07": sorted({int(v) for v in list_value(task07_cfg, "SAMPLE_SIZES") if isinstance(v, (int, float))}),
    }
    task_seeds = {
        "task_03": sorted({int(v) for v in list_value(task03_cfg, "SEEDS") if isinstance(v, (int, float))}),
        "task_04": sorted({int(v) for v in list_value(task04_cfg, "seeds") if isinstance(v, (int, float))}),
        "task_06": sorted({int(v) for v in list_value(task06_cfg, "seeds") if isinstance(v, (int, float))}),
        "task_07": sorted({int(v) for v in list_value(task07_cfg, "SEEDS") if isinstance(v, (int, float))}),
    }

    return {
        "rank_union": rank_union,
        "primary_backbone": primary_backbone,
        "backbone_counts": dict(backbone_counts),
        "task_datasets": task_datasets,
        "task_shots": task_shots,
        "task_seeds": task_seeds,
        "task_models": {
            "task_03": task03_cfg.get("models", []),
            "task_04": task04_cfg.get("models", []),
            "task_06": task06_cfg.get("models", []),
            "task_07": task07_cfg.get("models", []),
        },
    }


def collect_canonical_splits(task01_dir: Path) -> Dict[str, Any]:
    metadata = read_json(task01_dir / "metadata.json")
    datasets_dir = task01_dir / "datasets"
    splits: List[Dict[str, Any]] = []
    dataset_names = []
    shots = set()
    seeds = set()
    split_hashes: Dict[Tuple[str, int, int], str] = {}
    for dataset_name, dataset_meta in metadata.get("datasets", {}).items():
        canonical_name = normalize_dataset_name(dataset_name)
        dataset_names.append(canonical_name)
        for split_key, split_meta in dataset_meta.get("splits", {}).items():
            match = re.match(r"(?P<shot>\d+)shot_seed(?P<seed>\d+)", split_key)
            if not match:
                continue
            shot = int(match.group("shot"))
            seed = int(match.group("seed"))
            shots.add(shot)
            seeds.add(seed)
            split_path = datasets_dir / split_meta["filename"]
            split_hash = sha256_file(split_path) if split_path.exists() else ""
            split_hashes[(canonical_name, shot, seed)] = split_hash
            splits.append(
                {
                    "dataset": canonical_name,
                    "shot": shot,
                    "seed": seed,
                    "split_key": split_key,
                    "split_path": str(split_path),
                    "split_hash": split_hash,
                    "samples": split_meta.get("num_samples"),
                    "size_bytes": split_meta.get("size_bytes"),
                }
            )
    return {
        "metadata": metadata,
        "datasets": sorted(dataset_names),
        "shots": sorted(shots),
        "seeds": sorted(seeds),
        "splits": splits,
        "split_hashes": split_hashes,
    }


def discover_metric_columns(record: Dict[str, Any]) -> List[str]:
    prefixes = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
    metric_keys = []
    for key, value in record.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            metric_keys.append(key)
    family_keys = []
    for prefix in prefixes:
        matched = sorted([key for key in record.keys() if str(key).startswith(prefix)])
        family_keys.extend(matched)
    return sorted(set(metric_keys + family_keys))


def normalize_result_record(
    *,
    task: str,
    record: Dict[str, Any],
    default_backbone: str,
    default_method: str = "lora",
) -> Dict[str, Any]:
    dataset = normalize_dataset_name(record.get("dataset"))
    shot = record.get("n_samples", record.get("n_shot", record.get("n_samples_per_class")))
    if shot is None and isinstance(record.get("few_shot_per_class"), int):
        shot = int(record["few_shot_per_class"])
    seed = record.get("seed")
    rank = record.get("rank")
    backbone = record.get("backbone", default_backbone)
    metrics = discover_metric_columns(record)
    error = str(record.get("error", "") or record.get("traceback", "") or "")
    status = "completed" if (not error and any(key in record for key in metrics)) else "failed"
    artifact_id = f"{task}:{dataset}:n{shot}:r{rank}:s{seed}"
    return {
        "task": task,
        "dataset": dataset,
        "shot": int(shot) if isinstance(shot, (int, float)) else None,
        "seed": int(seed) if isinstance(seed, (int, float)) else None,
        "rank": int(rank) if isinstance(rank, (int, float)) else None,
        "method": str(record.get("method", default_method)),
        "backbone": str(backbone),
        "status": status,
        "artifact_id": artifact_id,
        "error_text": error,
        "error_mode": classify_error_mode(error, canonical_backbone=default_backbone),
        "metric_columns": metrics,
        "record": record,
    }


def collect_artifact_records(exp_dir: Path, canonical_backbone: str) -> List[Dict[str, Any]]:
    artifact_records: List[Dict[str, Any]] = []

    task03 = read_json(exp_dir / "task_03" / "results" / "rank_sweep_low_data.json")
    for record in task03.get("results", []):
        artifact_records.append(normalize_result_record(task="task_03", record=record, default_backbone=canonical_backbone))

    task04 = read_json(exp_dir / "task_04" / "results" / "rank_sweep_medium_data.json")
    for record in task04.get("all_results", []):
        artifact_records.append(normalize_result_record(task="task_04", record=record, default_backbone=canonical_backbone))

    task06 = read_json(exp_dir / "task_06" / "results" / "validation_datasets.json")
    for record in task06.get("all_results", []):
        artifact_records.append(normalize_result_record(task="task_06", record=record, default_backbone=canonical_backbone))

    task07 = read_json(exp_dir / "task_07" / "results" / "gpt2_validation.json")
    for record in task07.get("results", []):
        artifact_records.append(normalize_result_record(task="task_07", record=record, default_backbone="gpt2", default_method="lora"))

    rev02 = read_json(exp_dir / "rev01_task_02" / "results.json")
    for record in rev02.get("errors", []):
        artifact_records.append(
            {
                "task": "rev01_task_02",
                "dataset": normalize_dataset_name(rev02.get("dataset")),
                "shot": int(rev02.get("few_shot_per_class")) if isinstance(rev02.get("few_shot_per_class"), int) else None,
                "seed": int(record.get("seed")) if isinstance(record.get("seed"), (int, float)) else None,
                "rank": int(4 if str(record.get("method")) == "lora_r4" else 0),
                "method": str(record.get("method")),
                "backbone": "distilbert-base-uncased",
                "status": "failed",
                "artifact_id": f"rev01_task_02:{record.get('method')}:s{record.get('seed')}",
                "error_text": str(record.get("error", "") or record.get("traceback", "")),
                "error_mode": classify_error_mode(str(record.get("error", "") or record.get("traceback", "")), canonical_backbone=canonical_backbone),
                "metric_columns": [],
                "record": record,
            }
        )

    return artifact_records


def build_manifest(
    canonical: Dict[str, Any],
    protocol: Dict[str, Any],
    artifact_records: Sequence[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    canonical_backbone = protocol["primary_backbone"]
    artifact_index_exact: Dict[Tuple[str, int, int, int, str], List[Dict[str, Any]]] = defaultdict(list)
    artifact_index_near: Dict[Tuple[str, int, int, str], List[Dict[str, Any]]] = defaultdict(list)

    for item in artifact_records:
        dataset = item.get("dataset")
        shot = item.get("shot")
        seed = item.get("seed")
        rank = item.get("rank")
        backbone = item.get("backbone")
        if dataset and shot is not None and seed is not None and rank is not None and backbone:
            artifact_index_exact[(dataset, int(shot), int(seed), int(rank), str(backbone))].append(item)
        if dataset and shot is not None and rank is not None and backbone:
            artifact_index_near[(dataset, int(shot), int(rank), str(backbone))].append(item)

    manifest_rows: List[Dict[str, Any]] = []
    status_counts = Counter()
    recoverability_counts = Counter()
    for dataset in canonical["datasets"]:
        for shot in canonical["shots"]:
            for seed in canonical["seeds"]:
                split_hash = canonical["split_hashes"].get((dataset, shot, seed), "")
                for rank in protocol["rank_union"]:
                    config_payload = {
                        "dataset": dataset,
                        "shot": shot,
                        "seed": seed,
                        "rank": rank,
                        "method": "lora",
                        "backbone": canonical_backbone,
                        "split_hash": split_hash,
                    }
                    config_hash = sha256_text(json.dumps(config_payload, sort_keys=True))
                    exact = artifact_index_exact.get((dataset, shot, seed, rank, canonical_backbone), [])
                    near = artifact_index_near.get((dataset, shot, rank, canonical_backbone), [])
                    row: Dict[str, Any] = {
                        "dataset": dataset,
                        "shot": shot,
                        "seed": seed,
                        "rank": rank,
                        "method": "lora",
                        "backbone_tag": canonical_backbone,
                        "split_hash": split_hash,
                        "config_hash": config_hash,
                        "status": "",
                        "artifact_ids": "",
                        "artifact_tasks": "",
                        "matched_backbones": "",
                        "error_mode": "",
                        "error_message": "",
                        "recoverability": "",
                    }
                    if exact:
                        completed = [item for item in exact if item["status"] == "completed"]
                        failed = [item for item in exact if item["status"] == "failed"]
                        chosen = completed[0] if completed else failed[0]
                        row["status"] = "completed" if completed else "failed"
                        row["artifact_ids"] = "|".join(item["artifact_id"] for item in exact)
                        row["artifact_tasks"] = "|".join(sorted({item["task"] for item in exact}))
                        row["matched_backbones"] = "|".join(sorted({str(item["backbone"]) for item in exact}))
                        row["error_mode"] = "" if completed else chosen.get("error_mode", "")
                        row["error_message"] = "" if completed else chosen.get("error_text", "")
                    elif near:
                        seeds_seen = sorted({item["seed"] for item in near if item.get("seed") is not None})
                        tasks_seen = sorted({str(item["task"]) for item in near})
                        near_errors = [item for item in near if item.get("error_mode")]
                        observed_backbones = sorted({str(item["backbone"]) for item in near})
                        if any(backbone != canonical_backbone for backbone in observed_backbones):
                            error_mode = "backbone_contamination"
                        elif seeds_seen and any(observed_seed != seed for observed_seed in seeds_seen):
                            error_mode = "seed_mismatch"
                        else:
                            error_mode = near_errors[0]["error_mode"] if near_errors else "protocol_mismatch"
                        row["status"] = "mismatched"
                        row["artifact_ids"] = "|".join(item["artifact_id"] for item in near)
                        row["artifact_tasks"] = "|".join(tasks_seen)
                        row["matched_backbones"] = "|".join(observed_backbones)
                        row["error_mode"] = error_mode
                        if error_mode == "seed_mismatch":
                            row["error_message"] = f"Observed noncanonical seeds {seeds_seen} for dataset={dataset}, shot={shot}, rank={rank}"
                        elif error_mode == "backbone_contamination":
                            row["error_message"] = f"Observed noncanonical backbones {observed_backbones}"
                        else:
                            row["error_message"] = near_errors[0]["error_text"] if near_errors else "Observed only near-match artifacts"
                    else:
                        row["status"] = "missing"
                        row["error_mode"] = "missing_artifact"
                        row["error_message"] = "No artifact matched this canonical run"

                    if row["status"] == "missing":
                        row["recoverability"] = "recoverable"
                    elif row["status"] == "failed":
                        row["recoverability"] = "recoverable" if row["error_mode"] in {"trainer_api_mismatch", "prefix_config_mismatch", "peft_config_mismatch"} else "needs_investigation"
                    elif row["status"] == "mismatched":
                        row["recoverability"] = "recoverable"
                    else:
                        row["recoverability"] = "not_needed"

                    status_counts[row["status"]] += 1
                    recoverability_counts[row["recoverability"]] += 1
                    manifest_rows.append(row)

    return manifest_rows, {
        "status_counts": dict(status_counts),
        "recoverability_counts": dict(recoverability_counts),
    }


def summarize_error_modes(
    manifest_rows: Sequence[Dict[str, Any]],
    artifact_records: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}

    def consume(source: str, mode: str, message: str, artifact_id: str, recoverable: str) -> None:
        if not mode:
            return
        bucket = grouped.setdefault(
            mode,
            {
                "error_mode": mode,
                "count": 0,
                "sources": Counter(),
                "example_signature": message[:240],
                "example_artifact_ids": [],
                "recoverable_hint": recoverable,
            },
        )
        bucket["count"] += 1
        bucket["sources"][source] += 1
        if artifact_id and len(bucket["example_artifact_ids"]) < 5:
            bucket["example_artifact_ids"].append(artifact_id)
        if not bucket["example_signature"] and message:
            bucket["example_signature"] = message[:240]

    for row in manifest_rows:
        consume(
            "manifest",
            row.get("error_mode", ""),
            str(row.get("error_message", "")),
            str(row.get("artifact_ids", "")).split("|")[0] if row.get("artifact_ids") else "",
            str(row.get("recoverability", "")),
        )
    for record in artifact_records:
        consume(
            str(record.get("task", "artifact")),
            str(record.get("error_mode", "")),
            str(record.get("error_text", "")),
            str(record.get("artifact_id", "")),
            "recoverable" if str(record.get("error_mode")) in {"trainer_api_mismatch", "prefix_config_mismatch", "peft_config_mismatch"} else "needs_investigation",
        )

    # Include named categories even if not observed.
    for mode in ["trainer_api_mismatch", "prefix_config_mismatch", "peft_config_mismatch", "backbone_contamination"]:
        grouped.setdefault(
            mode,
            {
                "error_mode": mode,
                "count": 0,
                "sources": Counter(),
                "example_signature": "",
                "example_artifact_ids": [],
                "recoverable_hint": "recoverable" if "mismatch" in mode else "needs_investigation",
            },
        )

    rows = []
    for mode, payload in sorted(grouped.items()):
        rows.append(
            {
                "error_mode": mode,
                "count": payload["count"],
                "sources": "|".join(f"{key}:{value}" for key, value in sorted(payload["sources"].items())),
                "example_signature": payload["example_signature"],
                "example_artifact_ids": "|".join(payload["example_artifact_ids"]),
                "recoverable_hint": payload["recoverable_hint"],
            }
        )
    return rows


def build_pinned_environment(task01_requirements: Path, output_path: Path, current_versions: Dict[str, str]) -> Dict[str, Any]:
    pinned_lines = []
    if task01_requirements.exists():
        pinned_lines.extend([line.strip() for line in read_text(task01_requirements).splitlines() if line.strip()])
    pinned = [
        "python==3.12.3",
        *pinned_lines,
    ]
    # Ensure packages requested by the task are represented, preferring existing pins.
    names_present = {line.split("==")[0].strip().lower() for line in pinned if "==" in line}
    for package in ["matplotlib"]:
        if package not in names_present and current_versions.get(package):
            pinned.append(f"{package}=={current_versions[package]}")
    output_path.write_text("\n".join(pinned) + "\n", encoding="utf-8")
    return {
        "path": str(output_path),
        "lines": pinned,
    }


def get_current_versions() -> Dict[str, str]:
    packages = [
        "transformers",
        "datasets",
        "accelerate",
        "peft",
        "torch",
        "scikit-learn",
        "numpy",
        "pandas",
        "matplotlib",
    ]
    versions = {}
    for package in packages:
        try:
            versions[package] = md.version(package)
        except Exception:
            versions[package] = ""
    return versions


def get_current_signatures() -> Dict[str, Any]:
    signatures: Dict[str, Any] = {}
    try:
        transformers = importlib.import_module("transformers")
        signatures["TrainingArguments.__init__"] = str(inspect.signature(transformers.TrainingArguments.__init__))
    except Exception as exc:
        signatures["TrainingArguments.__init__"] = f"unavailable: {exc}"
    try:
        peft = importlib.import_module("peft")
        if hasattr(peft, "PrefixTuningConfig"):
            signatures["PrefixTuningConfig.__init__"] = str(inspect.signature(peft.PrefixTuningConfig.__init__))
        if hasattr(peft, "LoraConfig"):
            signatures["LoraConfig.__init__"] = str(inspect.signature(peft.LoraConfig.__init__))
    except Exception as exc:
        signatures["peft"] = f"unavailable: {exc}"
    return signatures


def choose_slice(protocol: Dict[str, Any], canonical: Dict[str, Any]) -> Dict[str, Any]:
    # Prefer AG News because task_06 exposes 3 seeds and multiple ranks on DistilBERT.
    if "ag_news" in canonical["datasets"]:
        dataset = "ag_news"
    else:
        dataset = canonical["datasets"][0]
    available_shots = [shot for shot in canonical["shots"] if shot in {10, 50, 100}] or canonical["shots"]
    shot = min(available_shots)
    ranks = [rank for rank in protocol["rank_union"] if rank in {2, 8, 16}]
    if len(ranks) < 2:
        ranks = protocol["rank_union"][:2]
    return {
        "dataset": dataset,
        "shot": shot,
        "ranks": ranks[:2],
        "seeds": canonical["seeds"][:3],
        "backbone": protocol["primary_backbone"],
    }


def inspect_commit_file(repo_root: Path, commit: str, rel_path: str) -> str:
    output = git("show", f"{commit}:{rel_path}", cwd=repo_root)
    return output


def identify_earliest_working_commit(
    repo_root: Path,
    project_root: Path,
    canonical: Dict[str, Any],
    protocol: Dict[str, Any],
    current_versions: Dict[str, str],
    current_signatures: Dict[str, Any],
) -> Dict[str, Any]:
    project_rel = str(project_root.relative_to(repo_root))
    history_text = git("rev-list", "--reverse", "HEAD", "--", project_rel, cwd=repo_root)
    commits = [line.strip() for line in history_text.splitlines() if line.strip()]
    slice_spec = choose_slice(protocol, canonical)
    requirements_rel = "projects/lora-rank-study/exp/task_01/requirements.txt"
    candidate = None

    for commit in commits:
        requirements_text = inspect_commit_file(repo_root, commit, requirements_rel)
        if not requirements_text:
            continue
        pinned = {
            line.split("==")[0].strip(): line.split("==")[1].strip()
            for line in requirements_text.splitlines()
            if "==" in line
        }
        transformers_pin = pinned.get("transformers", "")
        peft_pin = pinned.get("peft", "")
        task06_text = inspect_commit_file(repo_root, commit, "projects/lora-rank-study/exp/task_06/run.py")
        if not task06_text:
            continue
        has_slice = (
            slice_spec["dataset"] in task06_text
            and any(str(rank) in task06_text for rank in slice_spec["ranks"])
            and all(str(seed) in task06_text for seed in [42, 43, 44])
        )
        trainer_signature = current_signatures.get("TrainingArguments.__init__", "")
        if trainer_signature.startswith("unavailable:"):
            trainer_mismatch_now: Any = "unknown"
        else:
            trainer_mismatch_now = "eval_strategy" in trainer_signature and "evaluation_strategy" in task06_text
        peft_present = bool(peft_pin)
        if has_slice and transformers_pin and peft_present:
            info_text = git("show", "-s", "--format=%H%n%cs%n%s", commit, cwd=repo_root)
            lines = [line for line in info_text.splitlines() if line.strip()]
            candidate = {
                "commit": lines[0] if len(lines) > 0 else commit,
                "date": lines[1] if len(lines) > 1 else "",
                "subject": lines[2] if len(lines) > 2 else "",
                "slice": slice_spec,
                "requirements_relpath": requirements_rel,
                "pinned_transformers": transformers_pin,
                "pinned_peft": peft_pin,
                "current_transformers": current_versions.get("transformers", ""),
                "current_peft": current_versions.get("peft", ""),
                "trainer_mismatch_in_current_env": trainer_mismatch_now,
                "evidence": [
                    f"task_06 at commit contains dataset={slice_spec['dataset']}, ranks={slice_spec['ranks']}, and seeds=[42, 43, 44]",
                    f"{requirements_rel} pins transformers=={transformers_pin}",
                    f"{requirements_rel} pins peft=={peft_pin}",
                ],
            }
            break

    if candidate is None:
        candidate = {
            "commit": "",
            "date": "",
            "subject": "",
            "slice": slice_spec,
            "requirements_relpath": requirements_rel,
            "pinned_transformers": "",
            "pinned_peft": "",
            "current_transformers": current_versions.get("transformers", ""),
            "current_peft": current_versions.get("peft", ""),
            "trainer_mismatch_in_current_env": "",
            "evidence": ["No commit with both project files and pinned training environment could be established from local history."],
        }
    return candidate


def main() -> None:
    script_path = Path(__file__).resolve()
    out_dir = script_path.parent
    repo_root = find_repo_root(script_path)
    project_root = find_project_root(script_path)
    exp_dir = project_root / "exp"

    safe_print(f"Repository root: {repo_root}")
    safe_print(f"Project root: {project_root}")
    safe_print("Loading canonical split artifacts...")

    canonical = collect_canonical_splits(exp_dir / "task_01")
    protocol = extract_experiment_protocol(exp_dir)
    safe_print(f"Canonical datasets: {canonical['datasets']}")
    safe_print(f"Canonical shots: {canonical['shots']}")
    safe_print(f"Canonical seeds: {canonical['seeds']}")
    safe_print(f"Rank union from experiment configs: {protocol['rank_union']}")
    safe_print(f"Primary backbone inferred from configs: {protocol['primary_backbone']}")

    safe_print("Collecting experiment artifacts...")
    artifact_records = collect_artifact_records(exp_dir, protocol["primary_backbone"])
    manifest_rows, counts = build_manifest(canonical, protocol, artifact_records)
    error_mode_rows = summarize_error_modes(manifest_rows, artifact_records)

    current_versions = get_current_versions()
    current_signatures = get_current_signatures()
    earliest_commit = identify_earliest_working_commit(
        repo_root=repo_root,
        project_root=project_root,
        canonical=canonical,
        protocol=protocol,
        current_versions=current_versions,
        current_signatures=current_signatures,
    )

    pinned_environment = build_pinned_environment(
        exp_dir / "task_01" / "requirements.txt",
        out_dir / "pinned_environment.txt",
        current_versions=current_versions,
    )

    expected_total = len(canonical["datasets"]) * len(canonical["shots"]) * len(canonical["seeds"]) * len(protocol["rank_union"])
    previous_missing_formula = "1 canonical dataset * 3 shots * 3 canonical seeds * 3 ranks = 27"
    previous_missing_total = 27
    summary = {
        "canonical_source": {
            "datasets": canonical["datasets"],
            "shots": canonical["shots"],
            "seeds": canonical["seeds"],
            "split_count": len(canonical["splits"]),
            "task_01_metadata_path": str(exp_dir / "task_01" / "metadata.json"),
        },
        "formal_benchmark_spec": {
            "method": "lora",
            "datasets": canonical["datasets"],
            "shots": canonical["shots"],
            "seeds": canonical["seeds"],
            "ranks": protocol["rank_union"],
            "backbone": protocol["primary_backbone"],
            "expected_total_formula": f"{len(canonical['datasets'])} datasets * {len(canonical['shots'])} shots * {len(canonical['seeds'])} seeds * {len(protocol['rank_union'])} ranks * 1 backbone",
            "expected_total": expected_total,
        },
        "status_counts": counts["status_counts"],
        "missing_run_accounting": {
            "formula": f"{expected_total} expected - {counts['status_counts'].get('completed', 0)} completed - {counts['status_counts'].get('failed', 0)} failed - {counts['status_counts'].get('mismatched', 0)} mismatched",
            "missing_runs": counts["status_counts"].get("missing", 0),
            "previous_estimate_formula": previous_missing_formula,
            "previous_estimate_missing_runs": previous_missing_total,
        },
        "recoverability_counts": counts["recoverability_counts"],
        "backbone_counts_from_configs": protocol["backbone_counts"],
        "task_protocols": {
            "datasets": protocol["task_datasets"],
            "shots": protocol["task_shots"],
            "seeds": protocol["task_seeds"],
            "models": protocol["task_models"],
        },
        "environment": {
            "current_versions": current_versions,
            "current_signatures": current_signatures,
            "pinned_environment_path": pinned_environment["path"],
        },
        "earliest_working_commit": earliest_commit,
    }

    write_csv(
        out_dir / "canonical_grid_manifest.csv",
        manifest_rows,
        [
            "dataset",
            "shot",
            "seed",
            "rank",
            "method",
            "backbone_tag",
            "split_hash",
            "config_hash",
            "status",
            "artifact_ids",
            "artifact_tasks",
            "matched_backbones",
            "error_mode",
            "error_message",
            "recoverability",
        ],
    )
    write_json(out_dir / "canonical_grid_summary.json", summary)
    write_csv(
        out_dir / "error_modes.csv",
        error_mode_rows,
        ["error_mode", "count", "sources", "example_signature", "example_artifact_ids", "recoverable_hint"],
    )
    write_json(
        out_dir / "results.json",
        {
            "expected_total": expected_total,
            "status_counts": counts["status_counts"],
            "recoverability_counts": counts["recoverability_counts"],
            "previous_missing_estimate": previous_missing_total,
            "primary_backbone": protocol["primary_backbone"],
            "rank_union": protocol["rank_union"],
            "canonical_datasets": canonical["datasets"],
            "canonical_shots": canonical["shots"],
            "canonical_seeds": canonical["seeds"],
            "earliest_working_commit": earliest_commit,
            "output_files": {
                "canonical_grid_manifest.csv": str(out_dir / "canonical_grid_manifest.csv"),
                "canonical_grid_summary.json": str(out_dir / "canonical_grid_summary.json"),
                "error_modes.csv": str(out_dir / "error_modes.csv"),
                "pinned_environment.txt": str(out_dir / "pinned_environment.txt"),
            },
        },
    )

    safe_print("Wrote canonical_grid_manifest.csv")
    safe_print("Wrote canonical_grid_summary.json")
    safe_print("Wrote error_modes.csv")
    safe_print("Wrote pinned_environment.txt")
    safe_print("Wrote results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "success": False,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        safe_print(f"Fatal error: {exc}")
        sys.exit(1)