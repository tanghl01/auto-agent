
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


import hashlib
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from datasets import Dataset, DatasetDict, load_dataset
from sklearn.compose import ColumnTransformer
from sklearn.datasets import fetch_openml, load_breast_cancer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def stable_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, data: Any) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)


def read_env_json_list(name: str, default: List[Any], cast_fn) -> List[Any]:
    raw = os.environ.get(name)
    if not raw:
        return list(default)
    try:
        data = json.loads(raw)
        if not isinstance(data, list):
            raise ValueError(f"{name} must decode to a list")
        return [cast_fn(x) for x in data]
    except Exception as e:
        safe_print(f"Warning: invalid {name}={raw!r}; using default. Error: {e}")
        return list(default)


def sanitize_prevalence(p: float) -> float:
    p = float(p)
    if not (0.0 < p < 1.0):
        raise ValueError(f"Prevalence must be in (0,1), got {p}")
    return p


def sanitize_seed(x: Any) -> int:
    return int(x)


def sanitize_val_size(x: Any) -> int:
    x = int(x)
    if x <= 0:
        raise ValueError(f"Validation size must be positive, got {x}")
    return x


def infer_positive_label(y: pd.Series) -> Any:
    uniques = [u for u in pd.Series(y).dropna().unique().tolist()]
    if len(uniques) != 2:
        raise ValueError(f"Expected binary target, found classes={uniques}")
    text_uniques = {str(u).strip().lower(): u for u in uniques}
    for preferred in ["1", "true", "yes", ">50k", "positive", "pos", "good"]:
        if preferred in text_uniques:
            return text_uniques[preferred]
    sorted_uniques = sorted(uniques, key=lambda z: str(z))
    return sorted_uniques[-1]


def binarize_target(y: pd.Series, positive_label: Optional[Any] = None) -> np.ndarray:
    y = pd.Series(y)
    if positive_label is None:
        positive_label = infer_positive_label(y)
    return (y == positive_label).astype(np.int64).to_numpy()


def save_npz(path: Path, **arrays) -> None:
    ensure_dir(path.parent)
    np.savez_compressed(path, **arrays)


def subset_to_prevalence_indices(
    y: np.ndarray,
    target_prevalence: float,
    rng: np.random.RandomState,
    min_size: int,
) -> np.ndarray:
    y = np.asarray(y).astype(np.int64)
    pos_idx = np.flatnonzero(y == 1)
    neg_idx = np.flatnonzero(y == 0)
    if len(pos_idx) == 0 or len(neg_idx) == 0:
        raise ValueError("Cannot subsample prevalence when one class is absent")

    cur_prev = float(y.mean())
    total = len(y)

    if abs(cur_prev - target_prevalence) < 1e-12:
        indices = np.arange(total)
        rng.shuffle(indices)
        return indices

    if target_prevalence <= cur_prev:
        n_pos = len(pos_idx)
        n_neg = int(math.floor(n_pos * (1.0 - target_prevalence) / target_prevalence))
        n_neg = min(n_neg, len(neg_idx))
        n_pos = int(math.floor(n_neg * target_prevalence / (1.0 - target_prevalence)))
        n_pos = min(n_pos, len(pos_idx))
    else:
        n_neg = len(neg_idx)
        n_pos = int(math.floor(n_neg * target_prevalence / (1.0 - target_prevalence)))
        n_pos = min(n_pos, len(pos_idx))
        n_neg = int(math.floor(n_pos * (1.0 - target_prevalence) / target_prevalence))
        n_neg = min(n_neg, len(neg_idx))

    if n_pos <= 0 or n_neg <= 0:
        raise ValueError(
            f"Requested prevalence {target_prevalence} is infeasible for class counts "
            f"pos={len(pos_idx)} neg={len(neg_idx)}"
        )

    chosen_pos = rng.choice(pos_idx, size=n_pos, replace=False)
    chosen_neg = rng.choice(neg_idx, size=n_neg, replace=False)
    indices = np.concatenate([chosen_pos, chosen_neg])
    rng.shuffle(indices)

    if len(indices) < min_size:
        raise ValueError(
            f"Subsample too small for requested split sizes: got {len(indices)}, need at least {min_size}"
        )
    return indices


def split_indices_binary(
    y: np.ndarray,
    seed: int,
    val_size: int,
    test_frac: float = 0.2,
) -> Dict[str, np.ndarray]:
    y = np.asarray(y).astype(np.int64)
    n = len(y)
    if n < val_size + 10:
        raise ValueError(f"Dataset too small for val_size={val_size}; n={n}")

    all_idx = np.arange(n)
    test_size = max(1, int(round(n * test_frac)))
    if test_size >= n - val_size:
        test_size = max(1, n - val_size - 1)
    if test_size <= 0:
        raise ValueError(f"Invalid test size for n={n}, val_size={val_size}")

    train_val_idx, test_idx = train_test_split(
        all_idx,
        test_size=test_size,
        random_state=seed,
        stratify=y,
    )

    y_train_val = y[train_val_idx]
    if val_size >= len(train_val_idx):
        raise ValueError(
            f"Validation size too large after test split: val_size={val_size}, train_val={len(train_val_idx)}"
        )

    train_idx_rel, val_idx_rel = train_test_split(
        np.arange(len(train_val_idx)),
        test_size=val_size,
        random_state=seed + 1,
        stratify=y_train_val,
    )

    train_idx = train_val_idx[train_idx_rel]
    val_idx = train_val_idx[val_idx_rel]

    parts = {"train": train_idx, "validation": val_idx, "test": test_idx}
    for name, idx in parts.items():
        yy = y[idx]
        if len(np.unique(yy)) < 2:
            raise ValueError(f"{name} split lost a class for seed={seed}, val_size={val_size}")
    return parts


def fit_tabular_preprocessor(df: pd.DataFrame) -> ColumnTransformer:
    cat_cols = [c for c in df.columns if df[c].dtype == "object" or str(df[c].dtype).startswith("category")]
    num_cols = [c for c in df.columns if c not in cat_cols]

    numeric_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )

    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipe, num_cols),
            ("cat", categorical_pipe, cat_cols),
        ],
        remainder="drop",
    )


def save_tabular_base_dataset(
    name: str,
    X_df: pd.DataFrame,
    y: np.ndarray,
    out_dir: Path,
    source_meta: Dict[str, Any],
) -> Dict[str, Any]:
    safe_print(f"[tabular] preprocessing {name} with {len(X_df)} rows")
    preprocessor = fit_tabular_preprocessor(X_df)
    X_proc = preprocessor.fit_transform(X_df)
    X_proc = np.asarray(X_proc, dtype=np.float32)
    y = np.asarray(y, dtype=np.int64)

    feature_names = []
    try:
        feature_names = [str(x) for x in preprocessor.get_feature_names_out()]
    except Exception:
        feature_names = [f"f{i}" for i in range(X_proc.shape[1])]

    dataset_dir = out_dir / name
    ensure_dir(dataset_dir)
    save_npz(dataset_dir / "base.npz", X=X_proc, y=y)
    write_json(
        dataset_dir / "base_meta.json",
        {
            "name": name,
            "task_type": "binary_classification",
            "n_samples": int(X_proc.shape[0]),
            "n_features": int(X_proc.shape[1]),
            "positive_prevalence": float(y.mean()),
            "feature_names": feature_names,
            "source": source_meta,
        },
    )

    return {
        "name": name,
        "kind": "tabular_public",
        "path": str((dataset_dir / "base.npz").relative_to(out_dir.parent)),
        "meta_path": str((dataset_dir / "base_meta.json").relative_to(out_dir.parent)),
        "n_samples": int(X_proc.shape[0]),
        "n_features": int(X_proc.shape[1]),
        "positive_prevalence": float(y.mean()),
        "source": source_meta,
    }


def generate_split_manifests_for_tabular(
    dataset_name: str,
    X: np.ndarray,
    y: np.ndarray,
    out_dir: Path,
    seeds: List[int],
    val_sizes: List[int],
    prevalences: List[float],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    manifests = []
    metrics = []

    for prevalence in prevalences:
        for seed in seeds:
            rng = np.random.RandomState(seed)
            min_needed = max(val_sizes) + 16
            subset_idx = subset_to_prevalence_indices(y, prevalence, rng, min_needed)
            y_sub = y[subset_idx]

            for val_size in val_sizes:
                try:
                    split_idx_rel = split_indices_binary(y_sub, seed=seed, val_size=val_size, test_frac=0.2)
                except Exception as e:
                    safe_print(
                        f"[tabular] skipping {dataset_name} prevalence={prevalence} seed={seed} "
                        f"val_size={val_size}: {e}"
                    )
                    metrics.append(
                        {
                            "dataset": dataset_name,
                            "prevalence": prevalence,
                            "seed": seed,
                            "val_size": val_size,
                            "status": "skipped",
                            "error": str(e),
                        }
                    )
                    continue

                split_id = stable_hash(
                    {
                        "dataset": dataset_name,
                        "seed": seed,
                        "val_size": val_size,
                        "prevalence": prevalence,
                    }
                )

                split_dir = out_dir / dataset_name / "splits" / split_id
                ensure_dir(split_dir)

                abs_indices = {
                    part: subset_idx[idx_rel].astype(np.int64)
                    for part, idx_rel in split_idx_rel.items()
                }
                save_npz(
                    split_dir / "indices.npz",
                    train=abs_indices["train"],
                    validation=abs_indices["validation"],
                    test=abs_indices["test"],
                )

                manifest = {
                    "split_id": split_id,
                    "dataset": dataset_name,
                    "kind": "tabular_public",
                    "seed": seed,
                    "val_size": val_size,
                    "requested_prevalence": prevalence,
                    "realized_prevalence_subset": float(y[subset_idx].mean()),
                    "indices_path": str((split_dir / "indices.npz").relative_to(out_dir.parent)),
                    "sizes": {k: int(len(v)) for k, v in abs_indices.items()},
                    "prevalences": {k: float(y[v].mean()) for k, v in abs_indices.items()},
                }
                write_json(split_dir / "manifest.json", manifest)
                manifests.append(manifest)

                metrics.append(
                    {
                        "dataset": dataset_name,
                        "prevalence": prevalence,
                        "seed": seed,
                        "val_size": val_size,
                        "status": "ok",
                        "sizes": manifest["sizes"],
                        "split_id": split_id,
                    }
                )
    return manifests, metrics


def save_text_dataset(
    name: str,
    train_texts: List[str],
    train_labels: np.ndarray,
    test_texts: List[str],
    test_labels: np.ndarray,
    out_dir: Path,
    source_meta: Dict[str, Any],
) -> Dict[str, Any]:
    dataset_dir = out_dir / name
    ensure_dir(dataset_dir)

    train_df = pd.DataFrame({"text": train_texts, "label": train_labels.astype(int)})
    test_df = pd.DataFrame({"text": test_texts, "label": test_labels.astype(int)})
    train_df.to_json(dataset_dir / "train_base.jsonl", orient="records", lines=True, force_ascii=False)
    test_df.to_json(dataset_dir / "test_base.jsonl", orient="records", lines=True, force_ascii=False)

    write_json(
        dataset_dir / "base_meta.json",
        {
            "name": name,
            "task_type": "binary_text_classification",
            "n_train": int(len(train_df)),
            "n_test": int(len(test_df)),
            "train_positive_prevalence": float(train_labels.mean()) if len(train_labels) else None,
            "test_positive_prevalence": float(test_labels.mean()) if len(test_labels) else None,
            "source": source_meta,
        },
    )

    return {
        "name": name,
        "kind": "text_public",
        "train_path": str((dataset_dir / "train_base.jsonl").relative_to(out_dir.parent)),
        "test_path": str((dataset_dir / "test_base.jsonl").relative_to(out_dir.parent)),
        "meta_path": str((dataset_dir / "base_meta.json").relative_to(out_dir.parent)),
        "n_train": int(len(train_df)),
        "n_test": int(len(test_df)),
        "source": source_meta,
    }


def generate_split_manifests_for_text(
    dataset_name: str,
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    out_dir: Path,
    seeds: List[int],
    val_sizes: List[int],
    prevalences: List[float],
    max_train_examples: int = 10000,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    manifests = []
    metrics = []

    y_train_full = train_df["label"].to_numpy(dtype=np.int64)

    for prevalence in prevalences:
        for seed in seeds:
            rng = np.random.RandomState(seed)
            min_needed = max(val_sizes) + 16
            try:
                subset_idx = subset_to_prevalence_indices(y_train_full, prevalence, rng, min_needed)
            except Exception as e:
                safe_print(f"[text] skipping subset for {dataset_name}, prevalence={prevalence}, seed={seed}: {e}")
                metrics.append(
                    {
                        "dataset": dataset_name,
                        "prevalence": prevalence,
                        "seed": seed,
                        "status": "skipped",
                        "error": str(e),
                    }
                )
                continue

            subset_df = train_df.iloc[subset_idx].reset_index(drop=True)
            y_sub = subset_df["label"].to_numpy(dtype=np.int64)

            for val_size in val_sizes:
                try:
                    split_rel = split_indices_binary(y_sub, seed=seed, val_size=val_size, test_frac=0.0)
                except Exception:
                    try:
                        all_idx = np.arange(len(y_sub))
                        train_rel, val_rel = train_test_split(
                            all_idx,
                            test_size=val_size,
                            random_state=seed + 1,
                            stratify=y_sub,
                        )
                        split_rel = {
                            "train": train_rel,
                            "validation": val_rel,
                            "test": np.arange(len(test_df), dtype=np.int64),
                        }
                    except Exception as e:
                        safe_print(
                            f"[text] skipping {dataset_name} prevalence={prevalence} seed={seed} "
                            f"val_size={val_size}: {e}"
                        )
                        metrics.append(
                            {
                                "dataset": dataset_name,
                                "prevalence": prevalence,
                                "seed": seed,
                                "val_size": val_size,
                                "status": "skipped",
                                "error": str(e),
                            }
                        )
                        continue

                train_part = subset_df.iloc[split_rel["train"]].reset_index(drop=True)
                if len(train_part) > max_train_examples:
                    train_part = train_part.sample(n=max_train_examples, random_state=seed).reset_index(drop=True)

                val_part = subset_df.iloc[split_rel["validation"]].reset_index(drop=True)
                test_part = test_df.reset_index(drop=True)

                split_id = stable_hash(
                    {
                        "dataset": dataset_name,
                        "seed": seed,
                        "val_size": val_size,
                        "prevalence": prevalence,
                        "text": True,
                    }
                )
                split_dir = out_dir / dataset_name / "splits" / split_id
                ensure_dir(split_dir)

                train_part.to_json(split_dir / "train.jsonl", orient="records", lines=True, force_ascii=False)
                val_part.to_json(split_dir / "validation.jsonl", orient="records", lines=True, force_ascii=False)
                test_part.to_json(split_dir / "test.jsonl", orient="records", lines=True, force_ascii=False)

                manifest = {
                    "split_id": split_id,
                    "dataset": dataset_name,
                    "kind": "text_public",
                    "seed": seed,
                    "val_size": val_size,
                    "requested_prevalence": prevalence,
                    "realized_prevalence_subset": float(subset_df["label"].mean()),
                    "paths": {
                        "train": str((split_dir / "train.jsonl").relative_to(out_dir.parent)),
                        "validation": str((split_dir / "validation.jsonl").relative_to(out_dir.parent)),
                        "test": str((split_dir / "test.jsonl").relative_to(out_dir.parent)),
                    },
                    "sizes": {
                        "train": int(len(train_part)),
                        "validation": int(len(val_part)),
                        "test": int(len(test_part)),
                    },
                    "prevalences": {
                        "train": float(train_part["label"].mean()),
                        "validation": float(val_part["label"].mean()),
                        "test": float(test_part["label"].mean()),
                    },
                }
                write_json(split_dir / "manifest.json", manifest)
                manifests.append(manifest)

                metrics.append(
                    {
                        "dataset": dataset_name,
                        "prevalence": prevalence,
                        "seed": seed,
                        "val_size": val_size,
                        "status": "ok",
                        "sizes": manifest["sizes"],
                        "split_id": split_id,
                    }
                )

    return manifests, metrics


def make_synthetic_dataset(
    name: str,
    n_samples: int,
    n_features: int,
    seed: int,
    out_dir: Path,
) -> Dict[str, Any]:
    safe_print(f"[synthetic] generating {name}")
    rng = np.random.RandomState(seed)
    X = rng.normal(size=(n_samples, n_features)).astype(np.float32)

    if name == "synthetic_logistic_linear":
        w = rng.normal(size=n_features)
        b = -0.3
        logits = X @ w + b
    elif name == "synthetic_logistic_nonlinear":
        z1 = 1.2 * X[:, 0] - 0.9 * X[:, 1] ** 2 + 0.7 * np.sin(X[:, 2]) + 0.4 * X[:, 3] * X[:, 4]
        z2 = -0.6 * np.abs(X[:, 5]) + 0.5 * X[:, 6] * X[:, 7] - 0.3
        logits = z1 + z2
    else:
        raise ValueError(f"Unknown synthetic dataset {name}")

    p = 1.0 / (1.0 + np.exp(-logits))
    y = rng.binomial(1, p).astype(np.int64)

    dataset_dir = out_dir / name
    ensure_dir(dataset_dir)
    save_npz(dataset_dir / "base.npz", X=X, y=y, posterior=p.astype(np.float32), logits=logits.astype(np.float32))
    write_json(
        dataset_dir / "base_meta.json",
        {
            "name": name,
            "kind": "synthetic",
            "n_samples": int(n_samples),
            "n_features": int(n_features),
            "positive_prevalence": float(y.mean()),
            "oracle_posterior_available": True,
            "seed": seed,
        },
    )

    return {
        "name": name,
        "kind": "synthetic",
        "path": str((dataset_dir / "base.npz").relative_to(out_dir.parent)),
        "meta_path": str((dataset_dir / "base_meta.json").relative_to(out_dir.parent)),
        "n_samples": int(n_samples),
        "n_features": int(n_features),
        "positive_prevalence": float(y.mean()),
        "oracle_posterior_available": True,
    }


def load_adult() -> Tuple[pd.DataFrame, np.ndarray, Dict[str, Any]]:
    ds = fetch_openml(name="adult", version=2, as_frame=True)
    X = ds.data.copy()
    y = binarize_target(ds.target, positive_label=">50K")
    return X, y, {"source": "openml", "openml_name": "adult", "version": 2}


def load_breast_cancer_df() -> Tuple[pd.DataFrame, np.ndarray, Dict[str, Any]]:
    ds = load_breast_cancer(as_frame=True)
    X = ds.data.copy()
    y = ds.target.astype(np.int64).to_numpy()
    return X, y, {"source": "sklearn", "name": "breast_cancer"}


def load_credit_default() -> Tuple[pd.DataFrame, np.ndarray, Dict[str, Any]]:
    candidates = [
        {"name": "default-of-credit-card-clients", "version": 1},
        {"name": "Default-of-Credit-Card-Clients-Dataset", "version": 1},
        {"data_id": 42477},
    ]
    last_error = None
    for spec in candidates:
        try:
            ds = fetch_openml(as_frame=True, **spec)
            X = ds.data.copy()
            y = binarize_target(ds.target)
            return X, y, {"source": "openml", **spec}
        except Exception as e:
            last_error = e
    raise RuntimeError(f"Unable to fetch credit default dataset from OpenML: {last_error}")


def load_binary_text_dataset() -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    attempts = []

    try:
        ds = load_dataset("imdb")
        train_df = ds["train"].to_pandas()[["text", "label"]]
        test_df = ds["test"].to_pandas()[["text", "label"]]
        train_df["label"] = train_df["label"].astype(int)
        test_df["label"] = test_df["label"].astype(int)
        return train_df, test_df, {"source": "huggingface_datasets", "name": "imdb"}
    except Exception as e:
        attempts.append(f"imdb: {e}")

    try:
        ds = load_dataset("ag_news")
        train_df = ds["train"].to_pandas()[["text", "label"]]
        test_df = ds["test"].to_pandas()[["text", "label"]]
        train_df["label"] = train_df["label"].isin([0, 2]).astype(int)
        test_df["label"] = test_df["label"].isin([0, 2]).astype(int)
        return train_df, test_df, {"source": "huggingface_datasets", "name": "ag_news_binary_0_2"}
    except Exception as e:
        attempts.append(f"ag_news: {e}")

    raise RuntimeError("Unable to load text dataset. Attempts: " + " | ".join(attempts))


def save_text_hf_dataset_views(dataset_name: str, out_dir: Path) -> Optional[str]:
    dataset_dir = out_dir / dataset_name
    split_root = dataset_dir / "hf_dataset_views"
    if not dataset_dir.exists():
        return None

    ensure_dir(split_root)
    created = 0
    for split_manifest_path in (dataset_dir / "splits").glob("*/manifest.json"):
        with split_manifest_path.open("r", encoding="utf-8") as f:
            manifest = json.load(f)
        split_id = manifest["split_id"]
        target_dir = split_root / split_id
        if target_dir.exists():
            continue
        try:
            ds = DatasetDict(
                {
                    "train": Dataset.from_json(str(out_dir.parent / manifest["paths"]["train"])),
                    "validation": Dataset.from_json(str(out_dir.parent / manifest["paths"]["validation"])),
                    "test": Dataset.from_json(str(out_dir.parent / manifest["paths"]["test"])),
                }
            )
            ds.save_to_disk(str(target_dir))
            created += 1
        except Exception as e:
            safe_print(f"[text] failed to save HF DatasetDict for {split_id}: {e}")
    return str(split_root.relative_to(out_dir.parent)) if created >= 0 else None


def main():
    start_time = time.time()
    project_root = Path(__file__).resolve().parent
    data_root = project_root / "data"
    ensure_dir(data_root)

    seeds = read_env_json_list("SPLIT_SEEDS", [0, 1, 2], sanitize_seed)
    val_sizes = read_env_json_list("VAL_SIZES", [50, 100, 250, 500, 1000], sanitize_val_size)
    prevalences = read_env_json_list("PREVALENCES", [0.5, 0.2, 0.1, 0.05], sanitize_prevalence)

    results: Dict[str, Any] = {
        "status": "ok",
        "project_root": str(project_root),
        "data_root": str(data_root),
        "config": {
            "split_seeds": seeds,
            "validation_sizes": val_sizes,
            "prevalences": prevalences,
        },
        "datasets": [],
        "split_manifests": [],
        "metrics": [],
        "errors": [],
    }

    registry: Dict[str, Any] = {
        "version": "1.0",
        "generated_at_unix": time.time(),
        "project_root": str(project_root),
        "data_root": str(data_root),
        "config": results["config"],
        "datasets": [],
        "split_manifests": [],
    }

    tabular_loaders = [
        ("adult_income", load_adult),
        ("breast_cancer_wisconsin", load_breast_cancer_df),
        ("default_credit_card_clients", load_credit_default),
    ]

    for dataset_name, loader in tabular_loaders:
        try:
            safe_print(f"[start] loading {dataset_name}")
            X_df, y, source_meta = loader()
            ds_info = save_tabular_base_dataset(dataset_name, X_df, y, data_root, source_meta)
            results["datasets"].append(ds_info)
            registry["datasets"].append(ds_info)

            base = np.load(data_root / dataset_name / "base.npz")
            manifests, metrics = generate_split_manifests_for_tabular(
                dataset_name=dataset_name,
                X=base["X"],
                y=base["y"],
                out_dir=data_root,
                seeds=seeds,
                val_sizes=val_sizes,
                prevalences=prevalences,
            )
            registry["split_manifests"].extend(manifests)
            results["split_manifests"].extend(manifests)
            results["metrics"].extend(metrics)
            safe_print(f"[done] {dataset_name}: {len(manifests)} split manifests")
        except Exception as e:
            err = {
                "dataset": dataset_name,
                "stage": "tabular_public",
                "error": str(e),
                "traceback": traceback.format_exc(limit=5),
            }
            results["errors"].append(err)
            safe_print(f"[error] {dataset_name}: {e}")

    try:
        dataset_name = "text_binary"
        safe_print(f"[start] loading {dataset_name}")
        train_df, test_df, source_meta = load_binary_text_dataset()
        ds_info = save_text_dataset(
            name=dataset_name,
            train_texts=train_df["text"].astype(str).tolist(),
            train_labels=train_df["label"].to_numpy(dtype=np.int64),
            test_texts=test_df["text"].astype(str).tolist(),
            test_labels=test_df["label"].to_numpy(dtype=np.int64),
            out_dir=data_root,
            source_meta=source_meta,
        )
        results["datasets"].append(ds_info)
        registry["datasets"].append(ds_info)

        manifests, metrics = generate_split_manifests_for_text(
            dataset_name=dataset_name,
            train_df=train_df[["text", "label"]],
            test_df=test_df[["text", "label"]],
            out_dir=data_root,
            seeds=seeds,
            val_sizes=val_sizes,
            prevalences=prevalences,
            max_train_examples=10000,
        )
        registry["split_manifests"].extend(manifests)
        results["split_manifests"].extend(manifests)
        results["metrics"].extend(metrics)

        hf_view_path = save_text_hf_dataset_views(dataset_name, data_root)
        if hf_view_path is not None:
            for ds in registry["datasets"]:
                if ds["name"] == dataset_name:
                    ds["hf_views_root"] = hf_view_path
            for ds in results["datasets"]:
                if ds["name"] == dataset_name:
                    ds["hf_views_root"] = hf_view_path

        safe_print(f"[done] {dataset_name}: {len(manifests)} split manifests")
    except Exception as e:
        err = {
            "dataset": "text_binary",
            "stage": "text_public",
            "error": str(e),
            "traceback": traceback.format_exc(limit=5),
        }
        results["errors"].append(err)
        safe_print(f"[error] text_binary: {e}")

    synthetic_specs = [
        ("synthetic_logistic_linear", 12000, 12, 123),
        ("synthetic_logistic_nonlinear", 12000, 12, 456),
    ]

    for dataset_name, n_samples, n_features, seed in synthetic_specs:
        try:
            ds_info = make_synthetic_dataset(
                name=dataset_name,
                n_samples=n_samples,
                n_features=n_features,
                seed=seed,
                out_dir=data_root,
            )
            results["datasets"].append(ds_info)
            registry["datasets"].append(ds_info)

            base = np.load(data_root / dataset_name / "base.npz")
            manifests, metrics = generate_split_manifests_for_tabular(
                dataset_name=dataset_name,
                X=base["X"],
                y=base["y"],
                out_dir=data_root,
                seeds=seeds,
                val_sizes=val_sizes,
                prevalences=prevalences,
            )
            registry["split_manifests"].extend(manifests)
            results["split_manifests"].extend(manifests)
            results["metrics"].extend(metrics)
            safe_print(f"[done] {dataset_name}: {len(manifests)} split manifests")
        except Exception as e:
            err = {
                "dataset": dataset_name,
                "stage": "synthetic",
                "error": str(e),
                "traceback": traceback.format_exc(limit=5),
            }
            results["errors"].append(err)
            safe_print(f"[error] {dataset_name}: {e}")

    write_json(data_root / "dataset_registry.json", registry)

    success_count = sum(1 for m in results["metrics"] if m.get("status") == "ok")
    skipped_count = sum(1 for m in results["metrics"] if m.get("status") == "skipped")
    results["summary"] = {
        "num_datasets": len(results["datasets"]),
        "num_split_manifests": len(results["split_manifests"]),
        "num_successful_regimes": success_count,
        "num_skipped_regimes": skipped_count,
        "num_errors": len(results["errors"]),
        "dataset_registry_path": str((data_root / "dataset_registry.json").relative_to(project_root)),
        "elapsed_seconds": round(time.time() - start_time, 3),
        "cuda_available": False,
    }

    try:
        import torch

        results["summary"]["cuda_available"] = bool(torch.cuda.is_available())
    except Exception:
        pass

    if results["errors"]:
        results["status"] = "partial_success"
    if not results["datasets"]:
        results["status"] = "failed"

    write_json(project_root / "results.json", results)

    safe_print(
        f"[complete] status={results['status']} datasets={results['summary']['num_datasets']} "
        f"splits={results['summary']['num_split_manifests']} errors={results['summary']['num_errors']}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        fallback = {
            "status": "failed",
            "error": str(e),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", fallback)
        except Exception:
            pass
        safe_print(f"[fatal] {e}")
        sys.exit(1)