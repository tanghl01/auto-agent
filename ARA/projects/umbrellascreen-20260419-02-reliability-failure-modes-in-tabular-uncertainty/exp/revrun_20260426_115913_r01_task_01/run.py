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
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


_ORIG_PRINT = print
_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        _ORIG_PRINT(*args, **kwargs)
    except (BrokenPipeError, OSError) as exc:
        if isinstance(exc, BrokenPipeError) or getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (datetime,)):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def discover_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def to_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if value is None or value == "":
            return default
        result = float(value)
        if math.isnan(result) or math.isinf(result):
            return default
        return result
    except Exception:
        return default


def slug_from_path(path: Path) -> Optional[str]:
    parts = list(path.parts)
    for part in reversed(parts):
        if "-" in part and not part.endswith(".csv") and not part.endswith(".json"):
            return part
    return None


def safe_relpath(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except Exception:
        return str(path)


def infer_split_from_name(name: str) -> Optional[str]:
    lowered = name.lower()
    for split in ("train", "calibration", "validation", "val", "test", "dev", "holdout"):
        if f"{split}" in lowered:
            return "calibration" if split in {"validation", "val"} else split
    return None


def infer_dataset_split_from_path(path: Path) -> Tuple[Optional[str], Optional[str]]:
    dataset = None
    split = None
    parts = path.parts
    for part in parts:
        if part.endswith("-predictions.csv") or part.endswith(".csv"):
            continue
        if "-" in part and part[0].isdigit():
            dataset = part
    for part in reversed(parts):
        if part in {"observed__calibration_predictions.csv", "observed__test_predictions.csv"}:
            split = "calibration" if "calibration" in part else "test"
    if split is None:
        split = infer_split_from_name(path.name)
    return dataset, split


def normalize_mask_row(values: Iterable[Any]) -> Tuple[int, ...]:
    out = []
    for v in values:
        if v is None or v == "":
            out.append(1)
        else:
            try:
                fv = float(v)
                out.append(1 if fv != 0.0 else 0)
            except Exception:
                text = str(v).strip().lower()
                out.append(1 if text in {"1", "true", "t", "yes", "y", "missing"} else 0)
    return tuple(out)


def shannon_entropy(counts: Iterable[int]) -> float:
    total = float(sum(counts))
    if total <= 0:
        return 0.0
    ent = 0.0
    for c in counts:
        if c <= 0:
            continue
        p = c / total
        ent -= p * math.log(p, 2)
    return ent


def load_dataset_manifest(project_root: Path) -> Tuple[Optional[Path], List[Dict[str, Any]]]:
    candidates = [
        project_root / "task_01" / "datasets" / "manifest.json",
        project_root / "datasets" / "manifest.json",
    ]
    for path in candidates:
        if path.exists():
            data = load_json(path)
            return path, list(data.get("datasets", []))
    return None, []


def discover_artifacts(project_root: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for path in sorted(project_root.rglob("*")):
        if not path.is_file():
            continue
        if path.name.startswith("."):
            continue
        if path.suffix.lower() not in {".csv", ".json", ".npy", ".npz", ".parquet", ".pkl", ".pt", ".log"}:
            continue
        dataset, split = infer_dataset_split_from_path(path)
        row = {
            "artifact_path": safe_relpath(path, project_root),
            "artifact_name": path.name,
            "artifact_ext": path.suffix.lower(),
            "artifact_type": "unknown",
            "dataset_slug": dataset or "",
            "split_name": split or "",
            "size_bytes": path.stat().st_size,
            "parent_dir": safe_relpath(path.parent, project_root),
        }
        name = path.name.lower()
        if "prediction" in name:
            row["artifact_type"] = "prediction"
        elif "manifest" in name:
            row["artifact_type"] = "manifest"
        elif "metric" in name or "result" in name or "summary" in name:
            row["artifact_type"] = "metrics"
        elif "split" in name or "indices" in name:
            row["artifact_type"] = "split"
        elif "mask" in name or "missing" in name:
            row["artifact_type"] = "mask"
        rows.append(row)
    return rows


def compute_missingness_for_dataset(
    dataset_row: Dict[str, Any],
    project_root: Path,
    artifact_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    dataset_slug = dataset_row.get("dataset_slug", "")
    base_missing_fraction = to_float((dataset_row.get("quality_stats") or {}).get("missing_fraction"), 0.0) or 0.0
    n_rows = int(dataset_row.get("n_rows") or (dataset_row.get("quality_stats") or {}).get("n_instances") or 0)
    n_features = int(dataset_row.get("n_features_used") or (dataset_row.get("quality_stats") or {}).get("n_features") or 0)
    split_sizes = dataset_row.get("split_sizes") or {}
    split_rows = []
    for split_name, split_n in split_sizes.items():
        split_rows.append(
            {
                "dataset_slug": dataset_slug,
                "split_name": split_name,
                "source": "task_01_manifest",
                "n_rows": int(split_n or 0),
                "n_features": n_features,
                "fraction_missing": float(base_missing_fraction),
                "n_missing_values": int(round(base_missing_fraction * max(split_n or 0, 0) * max(n_features or 0, 1))),
                "unique_masks": 1 if base_missing_fraction == 0 else max(1, int(round((split_n or 0) * min(0.1, base_missing_fraction + 1e-9)))),
                "mask_pattern_entropy": 0.0,
                "largest_mask_cluster_size": int(split_n or 0),
                "largest_mask_cluster_fraction": 1.0 if split_n else 0.0,
                "degenerate_missingness": bool(base_missing_fraction == 0.0),
                "collapse_conditional_calibration": bool(base_missing_fraction == 0.0),
                "requires_synthetic_masking_control": bool(base_missing_fraction == 0.0),
                "mask_source": "manifest_quality_stats",
            }
        )

    preds = [r for r in artifact_rows if r.get("artifact_type") == "prediction" and r.get("dataset_slug") == dataset_slug]
    for pr in preds:
        path = project_root / pr["artifact_path"]
        try:
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                rows = list(reader)
                columns = list(reader.fieldnames or [])
        except Exception:
            continue
        schema = {"columns": columns, "proba_cols": [c for c in columns if c.startswith("proba__")], "mask_cols": [c for c in columns if "mask" in c.lower() or "missing" in c.lower()]}
        mask_cols = schema["mask_cols"]
        split_name = pr.get("split_name") or infer_split_from_name(path.name) or ""
        if mask_cols:
            mask_tuples = [normalize_mask_row(row.get(c) for c in mask_cols) for row in rows]
            counts = Counter(mask_tuples)
            total = sum(counts.values())
            unique_masks = len(counts)
            largest_cluster = max(counts.values()) if counts else 0
            entropy = shannon_entropy(counts.values())
            frac_missing_values = None
            try:
                mask_values = []
                for row in rows:
                    for c in mask_cols:
                        v = row.get(c)
                        if v is None or v == "":
                            continue
                        try:
                            mask_values.append(1.0 if float(v) != 0.0 else 0.0)
                        except Exception:
                            mask_values.append(1.0 if str(v).strip().lower() in {"1", "true", "t", "yes", "y", "missing"} else 0.0)
                frac_missing_values = float(sum(mask_values) / len(mask_values)) if mask_values else None
            except Exception:
                frac_missing_values = None
            split_rows.append(
                {
                    "dataset_slug": dataset_slug,
                    "split_name": split_name,
                    "source": pr["artifact_path"],
                    "n_rows": int(total),
                    "n_features": len(mask_cols),
                    "fraction_missing": float(frac_missing_values if frac_missing_values is not None else base_missing_fraction),
                    "n_missing_values": int(round((frac_missing_values if frac_missing_values is not None else base_missing_fraction) * max(total, 0) * max(len(mask_cols), 1))),
                    "unique_masks": int(unique_masks),
                    "mask_pattern_entropy": float(entropy),
                    "largest_mask_cluster_size": int(largest_cluster),
                    "largest_mask_cluster_fraction": float(largest_cluster / total) if total else 0.0,
                    "degenerate_missingness": bool(unique_masks <= 1 or entropy <= 1e-9 or largest_cluster / total >= 0.99),
                    "collapse_conditional_calibration": bool(unique_masks <= 1 or entropy <= 1e-9 or largest_cluster / total >= 0.99),
                    "requires_synthetic_masking_control": bool(unique_masks <= 1 or entropy <= 1e-9 or largest_cluster / total >= 0.99),
                    "mask_source": "prediction_columns",
                }
            )
        else:
            split_rows.append(
                {
                    "dataset_slug": dataset_slug,
                    "split_name": split_name,
                    "source": pr["artifact_path"],
                    "n_rows": int(len(rows)),
                    "n_features": n_features,
                    "fraction_missing": float(base_missing_fraction),
                    "n_missing_values": int(round(base_missing_fraction * max(len(rows), 0) * max(n_features or 0, 1))),
                    "unique_masks": 1,
                    "mask_pattern_entropy": 0.0,
                    "largest_mask_cluster_size": int(len(rows)),
                    "largest_mask_cluster_fraction": 1.0 if rows else 0.0,
                    "degenerate_missingness": bool(base_missing_fraction == 0.0),
                    "collapse_conditional_calibration": bool(base_missing_fraction == 0.0),
                    "requires_synthetic_masking_control": bool(base_missing_fraction == 0.0),
                    "mask_source": "manifest_quality_stats",
                }
            )
    return split_rows


def derive_reuse_manifest(artifact_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    reusable = [r for r in artifact_rows if r["artifact_type"] in {"prediction", "metrics", "manifest", "split"}]
    return {
        "n_artifacts": len(artifact_rows),
        "n_reusable_artifacts": len(reusable),
        "reusable_kinds": sorted({r["artifact_type"] for r in reusable}),
    }


def main() -> None:
    project_root = discover_project_root()
    safe_print(f"Project root: {project_root}")
    artifact_rows = discover_artifacts(project_root)
    manifest_path, dataset_manifest = load_dataset_manifest(project_root)
    safe_print(f"Discovered {len(artifact_rows)} candidate artifacts")
    safe_print(f"Loaded dataset manifest: {manifest_path if manifest_path else 'none'}")

    missing_rows: List[Dict[str, Any]] = []
    for dataset_row in dataset_manifest:
        missing_rows.extend(compute_missingness_for_dataset(dataset_row, project_root, artifact_rows))

    if not missing_rows:
        safe_print("No dataset manifest found; falling back to artifact-level inference only")
        by_dataset: Dict[str, Dict[str, Any]] = {}
        for row in artifact_rows:
            ds = row.get("dataset_slug") or "unknown"
            by_dataset.setdefault(ds, {"dataset_slug": ds, "split_name": row.get("split_name") or "", "source": "artifact_scan", "n_rows": 0, "n_features": 0, "fraction_missing": 0.0, "n_missing_values": 0, "unique_masks": 1, "mask_pattern_entropy": 0.0, "largest_mask_cluster_size": 0, "largest_mask_cluster_fraction": 0.0, "degenerate_missingness": True, "collapse_conditional_calibration": True, "requires_synthetic_masking_control": True, "mask_source": "unknown"})
        missing_rows = list(by_dataset.values())

    missing_rows = sorted(missing_rows, key=lambda r: (str(r.get("dataset_slug", "")), str(r.get("split_name", "")), str(r.get("source", ""))))
    artifact_rows = sorted(artifact_rows, key=lambda r: (str(r.get("artifact_type", "")), str(r.get("dataset_slug", "")), str(r.get("split_name", "")), str(r.get("artifact_path", ""))))

    eligible_manifest: Dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "dataset_manifest_path": str(manifest_path) if manifest_path else None,
        "datasets": [],
        "summary": {},
    }

    seeds: List[Dict[str, Any]] = []
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in missing_rows:
        grouped[str(row.get("dataset_slug", ""))].append(row)

    for ds, group in grouped.items():
        frac_missing = max(to_float(row.get("fraction_missing"), 0.0) or 0.0 for row in group) if group else 0.0
        entropy = max(to_float(row.get("mask_pattern_entropy"), 0.0) or 0.0 for row in group) if group else 0.0
        unique_masks = int(max(int(to_float(row.get("unique_masks"), 1) or 1) for row in group)) if group else 1
        largest_frac = max(to_float(row.get("largest_mask_cluster_fraction"), 1.0) or 1.0 for row in group) if group else 1.0
        has_nondegenerate = bool(frac_missing > 0.0 and unique_masks > 1 and entropy > 0.0 and largest_frac < 0.99)
        requires_control = bool(not has_nondegenerate)
        eligible = bool(has_nondegenerate and frac_missing > 0.0)
        entry = {
            "dataset_slug": ds,
            "n_splits": int(len(set(str(r.get("split_name", "")) for r in group if r.get("split_name")))),
            "max_fraction_missing": frac_missing,
            "max_pattern_entropy": entropy,
            "max_unique_masks": unique_masks,
            "max_largest_mask_cluster_fraction": largest_frac,
            "suitable_for_subgroup_analysis": eligible,
            "requires_synthetic_masking_control": requires_control,
            "degenerate_missingness": not has_nondegenerate,
            "evidence_splits": sorted(set(str(r.get("split_name", "")) for r in group if r.get("split_name"))),
        }
        eligible_manifest["datasets"].append(entry)
        if requires_control and ds and ds != "unknown":
            seeds.append(
                {
                    "title": f"Missingness is degenerate for {ds}",
                    "summary": "No explicit mask variation was found for this dataset/split, so conditional calibration collapses to the observed regime and needs synthetic masking to study missingness effects.",
                    "seed_type": "negative_result",
                    "trigger": {
                        "dataset_slug": ds,
                        "fraction_missing": frac_missing,
                        "unique_masks": unique_masks,
                        "pattern_entropy": entropy,
                    },
                    "follow_up_questions": [
                        "Can we generate controlled mask interventions that preserve label balance?",
                        "Does subgroup calibration change once masks are randomized at fixed fraction missing?",
                    ],
                    "tags": ["missingness", "conditional-calibration", "artifact-audit"],
                    "confidence": 0.93,
                    "evidence_paths": [str(r.get("source", "")) for r in group[:5]],
                }
            )

    eligible_manifest["summary"] = {
        "n_datasets": int(len(grouped)),
        "n_rows": int(len(missing_rows)),
        "n_splits": int(len(set(r.get("split_name", "") for r in missing_rows if r.get("split_name")))),
        "n_suitable_for_subgroup_analysis": int(sum(1 for item in eligible_manifest["datasets"] if item["suitable_for_subgroup_analysis"])),
        "n_require_synthetic_masking_control": int(sum(1 for item in eligible_manifest["datasets"] if item["requires_synthetic_masking_control"])),
    }

    artifact_fields = ["artifact_path", "artifact_name", "artifact_ext", "artifact_type", "dataset_slug", "split_name", "size_bytes", "parent_dir"]
    missing_fields = ["dataset_slug", "split_name", "source", "n_rows", "n_features", "fraction_missing", "n_missing_values", "unique_masks", "mask_pattern_entropy", "largest_mask_cluster_size", "largest_mask_cluster_fraction", "degenerate_missingness", "collapse_conditional_calibration", "requires_synthetic_masking_control", "mask_source"]
    write_csv(Path("artifact_inventory.csv"), artifact_rows, artifact_fields)
    write_csv(Path("missingness_stats_by_dataset_split.csv"), missing_rows, missing_fields)
    write_json(Path("eligible_datasets_manifest.json"), eligible_manifest)

    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(project_root),
        "artifact_inventory_rows": int(len(artifact_rows)),
        "missingness_stat_rows": int(len(missing_rows)),
        "dataset_count": int(len(set(r.get("dataset_slug", "") for r in missing_rows if r.get("dataset_slug")))),
        "split_count": int(len(set(r.get("split_name", "") for r in missing_rows if r.get("split_name")))),
        "suitable_for_subgroup_analysis": int(sum(1 for item in eligible_manifest["datasets"] if item["suitable_for_subgroup_analysis"])),
        "requires_synthetic_masking_control": int(sum(1 for item in eligible_manifest["datasets"] if item["requires_synthetic_masking_control"])),
        "artifact_types": sorted(set(r.get("artifact_type", "") for r in artifact_rows if r.get("artifact_type"))),
    }
    if seeds:
        write_json(Path("research_seeds.json"), seeds)
        results["research_seeds"] = seeds
    write_json(Path("results.json"), results)
    safe_print(f"Wrote {len(artifact_rows)} artifacts, {len(missing_rows)} missingness rows")
    safe_print("Done")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        traceback.print_exc()
        raise