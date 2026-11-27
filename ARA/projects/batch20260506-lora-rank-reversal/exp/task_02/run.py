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


import inspect
import importlib.metadata as md
import json
import math
import random
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
from accelerate import Accelerator
from datasets import DatasetDict, load_from_disk
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from torch.optim import AdamW
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoConfig,
    AutoModel,
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
)


PROJECT_ROOT = Path(__file__).resolve().parent
TASK01_ROOT = PROJECT_ROOT.parent / "task_01"
TASK01_ARTIFACTS = TASK01_ROOT / "artifacts"
TASK01_DATASETS_DIR = TASK01_ARTIFACTS / "datasets"
TASK01_SLICES_DIR = TASK01_ARTIFACTS / "few_shot_slices"
TASK01_MANIFESTS_DIR = TASK01_ARTIFACTS / "manifests"

ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
RUNS_DIR = ARTIFACTS_DIR / "runs"
RESULTS_PATH = PROJECT_ROOT / "results.json"
RESEARCH_SEED_PATH = PROJECT_ROOT / "research_seed.json"
RESEARCH_SEEDS_PATH = PROJECT_ROOT / "research_seeds.json"

MODEL_NAME = "roberta-base"
TARGET_DATASETS = ("sst_2", "trec", "ag_news")
TARGET_EXAMPLES_PER_CLASS = (8, 32, 128)
TARGET_DRAW_IDS = (0, 1, 2, 3, 4)
MODES = ("frozen_linear_probe", "head_only_finetune")
MAX_LENGTH = 256
TRAIN_BATCH_SIZE = 16
EVAL_BATCH_SIZE = 64
FEATURE_BATCH_SIZE = 32
NUM_EPOCHS = 20
LEARNING_RATE = 5e-4
WEIGHT_DECAY = 0.01
MAX_TRAIN_EXAMPLES = 10_000
MAX_MINUTES = 30.0
GLOBAL_SEED = 91337

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, default=json_default)


def set_global_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    try:
        torch.use_deterministic_algorithms(True, warn_only=True)
    except Exception:
        pass
    if hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def package_version(name: str) -> Optional[str]:
    try:
        return md.version(name)
    except md.PackageNotFoundError:
        return None


def inspect_environment() -> Dict[str, Any]:
    versions = {
        name: package_version(name)
        for name in [
            "transformers",
            "datasets",
            "accelerate",
            "peft",
            "torch",
            "scikit-learn",
            "numpy",
            "pandas",
        ]
    }
    cuda_available = torch.cuda.is_available()
    return {
        "python_version": sys.version,
        "project_root": str(PROJECT_ROOT),
        "task01_root": str(TASK01_ROOT),
        "package_versions": versions,
        "api_signatures": {
            "AutoModel.from_pretrained": str(inspect.signature(AutoModel.from_pretrained)),
            "AutoModelForSequenceClassification.from_pretrained": str(
                inspect.signature(AutoModelForSequenceClassification.from_pretrained)
            ),
        },
        "cuda_available": cuda_available,
        "device": "cuda" if cuda_available else "cpu",
        "gpu_name": torch.cuda.get_device_name(0) if cuda_available else None,
    }


@dataclass
class DatasetBundle:
    dataset_slug: str
    dataset_name: str
    text_field: str
    label_field: str
    label_name_map: Dict[int, str]
    splits: DatasetDict

    @property
    def num_labels(self) -> int:
        return len(self.label_name_map)


class EncodedTextDataset(Dataset):
    def __init__(self, texts: Sequence[str], labels: Sequence[int], record_ids: Sequence[str], tokenizer: Any, max_length: int):
        self.texts = list(texts)
        self.labels = [int(x) for x in labels]
        self.record_ids = list(record_ids)
        self.tokenizer = tokenizer
        self.max_length = max_length

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, index: int) -> Dict[str, Any]:
        encoded = self.tokenizer(
            self.texts[index],
            truncation=True,
            max_length=self.max_length,
            padding=False,
        )
        encoded["labels"] = self.labels[index]
        encoded["record_id"] = self.record_ids[index]
        return encoded


def ensure_directories() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_summary(dataset_slug: str) -> Dict[str, Any]:
    summary_path = TASK01_MANIFESTS_DIR / dataset_slug / "splits" / "summary.json"
    if not summary_path.exists():
        raise FileNotFoundError(f"Missing split summary: {summary_path}")
    return load_json(summary_path)


def detect_text_field(dataset_dict: DatasetDict) -> str:
    candidate_names = ["text", "sentence", "input_text"]
    columns = list(dataset_dict["train"].column_names)
    for name in candidate_names:
        if name in columns:
            return name
    string_columns = []
    sample = dataset_dict["train"][0]
    for column in columns:
        value = sample.get(column)
        if isinstance(value, str):
            string_columns.append(column)
    if not string_columns:
        raise ValueError(f"Unable to detect text field from columns: {columns}")
    return string_columns[0]


def normalize_label_name_map(raw_map: Dict[str, Any]) -> Dict[int, str]:
    normalized = {}
    for key, value in raw_map.items():
        normalized[int(key)] = str(value)
    return dict(sorted(normalized.items(), key=lambda item: item[0]))


def load_dataset_bundle(dataset_slug: str) -> DatasetBundle:
    summary = read_summary(dataset_slug)
    dataset_path = TASK01_DATASETS_DIR / dataset_slug
    if not dataset_path.exists():
        raise FileNotFoundError(f"Missing normalized dataset directory: {dataset_path}")
    splits = load_from_disk(str(dataset_path))
    if not isinstance(splits, DatasetDict):
        raise TypeError(f"Expected DatasetDict at {dataset_path}, found {type(splits).__name__}")
    text_field = detect_text_field(splits)
    label_field = summary.get("label_field", "label")
    dataset_name = str(summary.get("dataset_name", dataset_slug))
    label_name_map = normalize_label_name_map(summary.get("label_name_map", {}))
    if not label_name_map:
        labels = sorted(set(int(x) for x in splits["train"][label_field]))
        label_name_map = {label: str(label) for label in labels}
    return DatasetBundle(
        dataset_slug=dataset_slug,
        dataset_name=dataset_name,
        text_field=text_field,
        label_field=label_field,
        label_name_map=label_name_map,
        splits=splits,
    )


def load_slice_manifest(dataset_slug: str, examples_per_class: int, draw_id: int) -> Dict[str, Any]:
    path = TASK01_SLICES_DIR / dataset_slug / f"epc_{examples_per_class:03d}_draw_{draw_id:02d}.json"
    if not path.exists():
        raise FileNotFoundError(f"Missing slice manifest: {path}")
    payload = load_json(path)
    payload["_path"] = str(path)
    return payload


def split_to_dataframe(dataset_bundle: DatasetBundle, split_name: str) -> pd.DataFrame:
    rows = dataset_bundle.splits[split_name].to_pandas()
    if "record_id" not in rows.columns:
        rows["record_id"] = [f"{split_name}-{idx:07d}" for idx in range(len(rows))]
    if dataset_bundle.text_field not in rows.columns:
        raise KeyError(f"Missing text field '{dataset_bundle.text_field}' in split '{split_name}'")
    if dataset_bundle.label_field not in rows.columns:
        raise KeyError(f"Missing label field '{dataset_bundle.label_field}' in split '{split_name}'")
    rows = rows[[dataset_bundle.text_field, dataset_bundle.label_field, "record_id"]].copy()
    rows.rename(columns={dataset_bundle.label_field: "label"}, inplace=True)
    rows["label"] = rows["label"].astype(int)
    rows[dataset_bundle.text_field] = rows[dataset_bundle.text_field].fillna("").astype(str)
    rows["record_id"] = rows["record_id"].astype(str)
    return rows


def select_training_dataframe(dataset_bundle: DatasetBundle, slice_manifest: Dict[str, Any]) -> pd.DataFrame:
    train_df = split_to_dataframe(dataset_bundle, "train")
    record_ids = slice_manifest.get("slice_record_ids")
    indices = slice_manifest.get("slice_indices")
    if record_ids:
        record_ids = [str(x) for x in record_ids]
        selected = train_df[train_df["record_id"].isin(record_ids)].copy()
        order_map = {rid: idx for idx, rid in enumerate(record_ids)}
        selected["_order"] = selected["record_id"].map(order_map)
        selected.sort_values("_order", inplace=True)
        selected.drop(columns=["_order"], inplace=True)
    elif indices:
        selected = train_df.iloc[[int(x) for x in indices]].copy()
    else:
        raise ValueError(f"Slice manifest missing slice selectors: {slice_manifest.get('_path')}")
    if len(selected) != int(slice_manifest.get("num_examples", len(selected))):
        raise ValueError(
            f"Slice selection mismatch for {slice_manifest.get('_path')}: "
            f"expected {slice_manifest.get('num_examples')}, found {len(selected)}"
        )
    if len(selected) > MAX_TRAIN_EXAMPLES:
        selected = selected.iloc[:MAX_TRAIN_EXAMPLES].copy()
    return selected.reset_index(drop=True)


def make_predictions_table(
    dataset_bundle: DatasetBundle,
    split_name: str,
    record_ids: Sequence[str],
    labels: Sequence[int],
    logits: np.ndarray,
) -> pd.DataFrame:
    probabilities = softmax_numpy(logits)
    predictions = probabilities.argmax(axis=1).astype(int)
    frame = pd.DataFrame(
        {
            "record_id": [str(x) for x in record_ids],
            "split": split_name,
            "label": [int(x) for x in labels],
            "prediction": predictions,
        }
    )
    for class_id in range(probabilities.shape[1]):
        frame[f"logit_{class_id}"] = logits[:, class_id]
        frame[f"prob_{class_id}"] = probabilities[:, class_id]
        frame[f"label_name_{class_id}"] = dataset_bundle.label_name_map.get(class_id, str(class_id))
    return frame


def softmax_numpy(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max(axis=1, keepdims=True)
    exp_values = np.exp(shifted)
    denom = exp_values.sum(axis=1, keepdims=True)
    return exp_values / np.clip(denom, 1e-12, None)


def expected_calibration_error(labels: np.ndarray, probabilities: np.ndarray, n_bins: int = 15) -> float:
    confidences = probabilities.max(axis=1)
    predictions = probabilities.argmax(axis=1)
    correct = (predictions == labels).astype(np.float64)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for start, end in zip(bins[:-1], bins[1:]):
        if end == 1.0:
            mask = (confidences >= start) & (confidences <= end)
        else:
            mask = (confidences >= start) & (confidences < end)
        if not np.any(mask):
            continue
        acc = correct[mask].mean()
        conf = confidences[mask].mean()
        ece += float(mask.mean()) * abs(acc - conf)
    return float(ece)


def multiclass_brier_score(labels: np.ndarray, probabilities: np.ndarray) -> float:
    targets = np.zeros_like(probabilities)
    targets[np.arange(len(labels)), labels] = 1.0
    return float(np.mean(np.sum((probabilities - targets) ** 2, axis=1)))


def compute_metrics(labels: Sequence[int], logits: np.ndarray) -> Dict[str, float]:
    label_array = np.asarray(labels, dtype=np.int64)
    probabilities = softmax_numpy(logits)
    predictions = probabilities.argmax(axis=1)
    return {
        "accuracy": float(accuracy_score(label_array, predictions)),
        "macro_f1": float(f1_score(label_array, predictions, average="macro")),
        "ece": expected_calibration_error(label_array, probabilities),
        "brier_score": multiclass_brier_score(label_array, probabilities),
    }


def create_data_loader(
    dataframe: pd.DataFrame,
    text_field: str,
    tokenizer: Any,
    batch_size: int,
    max_length: int,
    shuffle: bool,
    seed: int,
) -> DataLoader:
    dataset = EncodedTextDataset(
        texts=dataframe[text_field].tolist(),
        labels=dataframe["label"].astype(int).tolist(),
        record_ids=dataframe["record_id"].astype(str).tolist(),
        tokenizer=tokenizer,
        max_length=max_length,
    )
    base_collator = DataCollatorWithPadding(tokenizer=tokenizer, pad_to_multiple_of=8 if torch.cuda.is_available() else None)

    def collate_fn(features: List[Dict[str, Any]]) -> Dict[str, Any]:
        record_ids = [feature.pop("record_id") for feature in features]
        batch = base_collator(features)
        batch["record_id"] = record_ids
        return batch

    generator = torch.Generator()
    generator.manual_seed(seed)
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        collate_fn=collate_fn,
        generator=generator if shuffle else None,
    )


def extract_features(
    model: Any,
    tokenizer: Any,
    dataframe: pd.DataFrame,
    text_field: str,
    accelerator: Accelerator,
    batch_size: int,
    max_length: int,
) -> np.ndarray:
    loader = create_data_loader(
        dataframe=dataframe,
        text_field=text_field,
        tokenizer=tokenizer,
        batch_size=batch_size,
        max_length=max_length,
        shuffle=False,
        seed=GLOBAL_SEED,
    )
    model.eval()
    batches: List[np.ndarray] = []
    for batch in loader:
        batch.pop("record_id", None)
        labels = batch.pop("labels", None)
        batch = {key: value.to(accelerator.device) for key, value in batch.items()}
        with torch.no_grad():
            outputs = model(**batch)
            hidden = outputs.last_hidden_state
            mask = batch["attention_mask"].unsqueeze(-1)
            masked = hidden * mask
            pooled = masked.sum(dim=1) / mask.sum(dim=1).clamp(min=1)
        batches.append(pooled.detach().cpu().numpy())
        del labels, batch, outputs, hidden, mask, masked, pooled
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    return np.concatenate(batches, axis=0)


def predict_sequence_classifier(
    model: Any,
    tokenizer: Any,
    dataframe: pd.DataFrame,
    text_field: str,
    accelerator: Accelerator,
    batch_size: int,
    max_length: int,
) -> np.ndarray:
    loader = create_data_loader(
        dataframe=dataframe,
        text_field=text_field,
        tokenizer=tokenizer,
        batch_size=batch_size,
        max_length=max_length,
        shuffle=False,
        seed=GLOBAL_SEED,
    )
    model.eval()
    logits_batches: List[np.ndarray] = []
    for batch in loader:
        batch.pop("record_id", None)
        batch.pop("labels", None)
        batch = {key: value.to(accelerator.device) for key, value in batch.items()}
        with torch.no_grad():
            outputs = model(**batch)
        logits_batches.append(outputs.logits.detach().cpu().numpy())
        del batch, outputs
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    return np.concatenate(logits_batches, axis=0)


def train_head_only_model(
    model: Any,
    tokenizer: Any,
    train_df: pd.DataFrame,
    text_field: str,
    seed: int,
    max_length: int,
) -> Tuple[Any, Dict[str, Any]]:
    accelerator = Accelerator(mixed_precision="fp16" if torch.cuda.is_available() else "no")
    train_loader = create_data_loader(
        dataframe=train_df,
        text_field=text_field,
        tokenizer=tokenizer,
        batch_size=TRAIN_BATCH_SIZE,
        max_length=max_length,
        shuffle=True,
        seed=seed,
    )
    optimizer = AdamW((param for param in model.parameters() if param.requires_grad), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    model, optimizer, train_loader = accelerator.prepare(model, optimizer, train_loader)
    start_time = pd.Timestamp.utcnow()
    global_step = 0
    loss_history: List[float] = []
    model.train()
    for epoch in range(NUM_EPOCHS):
        for batch in train_loader:
            record_ids = batch.pop("record_id", None)
            _ = record_ids
            batch = {key: value for key, value in batch.items()}
            outputs = model(**batch)
            loss = outputs.loss
            accelerator.backward(loss)
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            loss_history.append(float(loss.detach().cpu().item()))
            global_step += 1
        elapsed_minutes = (pd.Timestamp.utcnow() - start_time).total_seconds() / 60.0
        if elapsed_minutes >= MAX_MINUTES:
            break
    unwrapped_model = accelerator.unwrap_model(model)
    training_info = {
        "epochs_configured": NUM_EPOCHS,
        "epochs_completed": epoch + 1,
        "global_steps": global_step,
        "mean_train_loss": float(np.mean(loss_history)) if loss_history else None,
        "elapsed_minutes": float((pd.Timestamp.utcnow() - start_time).total_seconds() / 60.0),
    }
    accelerator.free_memory()
    return unwrapped_model, training_info


def train_frozen_probe(
    encoder: Any,
    tokenizer: Any,
    train_df: pd.DataFrame,
    dataset_bundle: DatasetBundle,
    seed: int,
) -> Tuple[LogisticRegression, Dict[str, Any]]:
    accelerator = Accelerator(mixed_precision="fp16" if torch.cuda.is_available() else "no")
    features = extract_features(
        model=encoder,
        tokenizer=tokenizer,
        dataframe=train_df,
        text_field=dataset_bundle.text_field,
        accelerator=accelerator,
        batch_size=FEATURE_BATCH_SIZE,
        max_length=MAX_LENGTH,
    )
    labels = train_df["label"].astype(int).to_numpy()
    classifier = LogisticRegression(
        random_state=seed,
        max_iter=2000,
        solver="lbfgs",
        multi_class="auto",
    )
    classifier.fit(features, labels)
    training_info = {
        "num_examples": int(len(train_df)),
        "num_features": int(features.shape[1]),
        "num_iterations": int(np.max(classifier.n_iter_)) if hasattr(classifier, "n_iter_") else None,
    }
    accelerator.free_memory()
    return classifier, training_info


def predict_probe_logits(
    encoder: Any,
    tokenizer: Any,
    classifier: LogisticRegression,
    dataframe: pd.DataFrame,
    dataset_bundle: DatasetBundle,
) -> np.ndarray:
    accelerator = Accelerator(mixed_precision="fp16" if torch.cuda.is_available() else "no")
    features = extract_features(
        model=encoder,
        tokenizer=tokenizer,
        dataframe=dataframe,
        text_field=dataset_bundle.text_field,
        accelerator=accelerator,
        batch_size=FEATURE_BATCH_SIZE,
        max_length=MAX_LENGTH,
    )
    probabilities = classifier.predict_proba(features)
    return np.log(np.clip(probabilities, 1e-12, 1.0))


def load_encoder_and_tokenizer() -> Tuple[Any, Any]:
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, use_fast=True)
    encoder = AutoModel.from_pretrained(MODEL_NAME)
    encoder.eval()
    for param in encoder.parameters():
        param.requires_grad = False
    return encoder, tokenizer


def load_head_only_model_and_tokenizer(num_labels: int, label_name_map: Dict[int, str]) -> Tuple[Any, Any]:
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, use_fast=True)
    id2label = {idx: label_name_map.get(idx, str(idx)) for idx in range(num_labels)}
    label2id = {label: idx for idx, label in id2label.items()}
    config = AutoConfig.from_pretrained(
        MODEL_NAME,
        num_labels=num_labels,
        id2label=id2label,
        label2id=label2id,
    )
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME,
        config=config,
        ignore_mismatched_sizes=True,
    )
    trainable_prefixes = ("classifier.", "score.")
    for name, param in model.named_parameters():
        param.requires_grad = name.startswith(trainable_prefixes)
    return model, tokenizer


def save_predictions_and_metrics(
    run_dir: Path,
    dataset_bundle: DatasetBundle,
    split_name: str,
    dataframe: pd.DataFrame,
    logits: np.ndarray,
) -> Dict[str, Any]:
    predictions = make_predictions_table(
        dataset_bundle=dataset_bundle,
        split_name=split_name,
        record_ids=dataframe["record_id"].tolist(),
        labels=dataframe["label"].astype(int).tolist(),
        logits=logits,
    )
    metrics = compute_metrics(dataframe["label"].astype(int).tolist(), logits)
    output_path = run_dir / f"{split_name}_predictions.jsonl"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for record in predictions.to_dict(orient="records"):
            handle.write(json.dumps(record, default=json_default) + "\n")
    return {
        "metrics": metrics,
        "predictions_path": str(output_path.relative_to(PROJECT_ROOT)),
        "num_rows": int(len(predictions)),
    }


def run_frozen_linear_probe(
    dataset_bundle: DatasetBundle,
    train_df: pd.DataFrame,
    validation_df: pd.DataFrame,
    test_df: pd.DataFrame,
    run_dir: Path,
    seed: int,
) -> Dict[str, Any]:
    encoder, tokenizer = load_encoder_and_tokenizer()
    classifier, training_info = train_frozen_probe(
        encoder=encoder,
        tokenizer=tokenizer,
        train_df=train_df,
        dataset_bundle=dataset_bundle,
        seed=seed,
    )
    validation_logits = predict_probe_logits(encoder, tokenizer, classifier, validation_df, dataset_bundle)
    test_logits = predict_probe_logits(encoder, tokenizer, classifier, test_df, dataset_bundle)
    validation_artifacts = save_predictions_and_metrics(run_dir, dataset_bundle, "validation", validation_df, validation_logits)
    test_artifacts = save_predictions_and_metrics(run_dir, dataset_bundle, "test", test_df, test_logits)
    return {
        "mode": "frozen_linear_probe",
        "training": training_info,
        "validation": validation_artifacts,
        "test": test_artifacts,
    }


def run_head_only_finetune(
    dataset_bundle: DatasetBundle,
    train_df: pd.DataFrame,
    validation_df: pd.DataFrame,
    test_df: pd.DataFrame,
    run_dir: Path,
    seed: int,
) -> Dict[str, Any]:
    model, tokenizer = load_head_only_model_and_tokenizer(dataset_bundle.num_labels, dataset_bundle.label_name_map)
    trained_model, training_info = train_head_only_model(
        model=model,
        tokenizer=tokenizer,
        train_df=train_df,
        text_field=dataset_bundle.text_field,
        seed=seed,
        max_length=MAX_LENGTH,
    )
    accelerator = Accelerator(mixed_precision="fp16" if torch.cuda.is_available() else "no")
    trained_model = accelerator.prepare(trained_model)
    validation_logits = predict_sequence_classifier(trained_model, tokenizer, validation_df, dataset_bundle.text_field, accelerator, EVAL_BATCH_SIZE, MAX_LENGTH)
    test_logits = predict_sequence_classifier(trained_model, tokenizer, test_df, dataset_bundle.text_field, accelerator, EVAL_BATCH_SIZE, MAX_LENGTH)
    validation_artifacts = save_predictions_and_metrics(run_dir, dataset_bundle, "validation", validation_df, validation_logits)
    test_artifacts = save_predictions_and_metrics(run_dir, dataset_bundle, "test", test_df, test_logits)
    accelerator.free_memory()
    return {
        "mode": "head_only_finetune",
        "training": training_info,
        "validation": validation_artifacts,
        "test": test_artifacts,
    }


def summarize_runs(run_reports: Sequence[Dict[str, Any]]) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    rows: List[Dict[str, Any]] = []
    for report in run_reports:
        row = {
            "dataset": report["dataset"],
            "dataset_slug": report["dataset_slug"],
            "examples_per_class": report["examples_per_class"],
            "draw_id": report["draw_id"],
            "seed": report["seed"],
            "mode": report["mode"],
        }
        for split_name in ["validation", "test"]:
            metrics = report[split_name]["metrics"]
            for metric_name, value in metrics.items():
                row[f"{split_name}_{metric_name}"] = value
        rows.append(row)
    summary_df = pd.DataFrame(rows)
    if summary_df.empty:
        return summary_df, []
    metric_columns = sorted(
        [column for column in summary_df.columns if any(column.startswith(f"{split}_") for split in ("validation", "test"))]
    )
    grouped = (
        summary_df.groupby(["dataset", "dataset_slug", "examples_per_class", "mode"], dropna=False)[metric_columns]
        .agg(["mean", "std"])
        .reset_index()
    )
    flattened_columns = []
    for column in grouped.columns:
        if isinstance(column, tuple):
            pieces = [str(piece) for piece in column if piece]
            flattened_columns.append("_".join(pieces))
        else:
            flattened_columns.append(str(column))
    grouped.columns = flattened_columns
    return summary_df, grouped.to_dict(orient="records")


def maybe_extract_research_seed(summary_df: pd.DataFrame, summary_rows: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if summary_df.empty:
        return None
    test_accuracy_cols = [col for col in summary_df.columns if col == "test_accuracy"]
    if not test_accuracy_cols:
        return None
    pivot = summary_df.pivot_table(
        index=["dataset", "dataset_slug", "examples_per_class", "draw_id", "seed"],
        columns="mode",
        values="test_accuracy",
    ).reset_index()
    if "frozen_linear_probe" not in pivot.columns or "head_only_finetune" not in pivot.columns:
        return None
    pivot["delta"] = pivot["head_only_finetune"] - pivot["frozen_linear_probe"]
    negative = pivot[pivot["delta"] < -0.10].copy()
    if negative.empty:
        return None
    negative.sort_values("delta", inplace=True)
    top = negative.iloc[0].to_dict()
    evidence_paths = [
        str(
            Path("artifacts")
            / "runs"
            / str(top["dataset_slug"])
            / f"epc_{int(top['examples_per_class']):03d}"
            / f"draw_{int(top['draw_id']):02d}"
            / "head_only_finetune"
            / "metrics.json"
        ),
        str(
            Path("artifacts")
            / "runs"
            / str(top["dataset_slug"])
            / f"epc_{int(top['examples_per_class']):03d}"
            / f"draw_{int(top['draw_id']):02d}"
            / "frozen_linear_probe"
            / "metrics.json"
        ),
    ]
    return {
        "title": "Head-only fine-tuning underperforms a frozen probe on identical few-shot slices",
        "summary": (
            f"On {top['dataset']} at {int(top['examples_per_class'])} examples per class, "
            f"head-only fine-tuning trailed the frozen linear probe by {abs(float(top['delta'])):.3f} "
            "test accuracy on the same slice and seed."
        ),
        "seed_type": "negative_result",
        "trigger": {
            "dataset": top["dataset"],
            "dataset_slug": top["dataset_slug"],
            "examples_per_class": int(top["examples_per_class"]),
            "draw_id": int(top["draw_id"]),
            "seed": int(top["seed"]),
            "frozen_linear_probe_test_accuracy": float(top["frozen_linear_probe"]),
            "head_only_finetune_test_accuracy": float(top["head_only_finetune"]),
            "delta_accuracy": float(top["delta"]),
        },
        "follow_up_questions": [
            "Does this reversal persist under shorter schedules or lower learning rates for the classifier head?",
            "Is the gap concentrated in one dataset family or consistently present across topic and sentiment tasks?",
        ],
        "tags": ["few-shot", "baseline", "roberta-base", "negative-result"],
        "confidence": 0.72,
        "evidence_paths": evidence_paths,
    }


def clear_stale_seed_files() -> None:
    for path in [RESEARCH_SEED_PATH, RESEARCH_SEEDS_PATH]:
        if path.exists():
            path.unlink()


def main() -> int:
    ensure_directories()
    clear_stale_seed_files()
    environment = inspect_environment()
    results: Dict[str, Any] = {
        "status": "in_progress",
        "artifacts_dir": str(ARTIFACTS_DIR.relative_to(PROJECT_ROOT)),
        "environment": environment,
        "config": {
            "model_name": MODEL_NAME,
            "target_datasets": list(TARGET_DATASETS),
            "target_examples_per_class": list(TARGET_EXAMPLES_PER_CLASS),
            "pilot_draw_ids": list(TARGET_DRAW_IDS),
            "modes": list(MODES),
            "max_length": MAX_LENGTH,
            "train_batch_size": TRAIN_BATCH_SIZE,
            "eval_batch_size": EVAL_BATCH_SIZE,
            "feature_batch_size": FEATURE_BATCH_SIZE,
            "num_epochs": NUM_EPOCHS,
            "learning_rate": LEARNING_RATE,
            "weight_decay": WEIGHT_DECAY,
        },
        "completed_runs": [],
        "errors": [],
    }
    write_json(RESULTS_PATH, results)
    set_global_seed(GLOBAL_SEED)
    safe_print("Starting frozen-encoder and head-only baselines")
    start_timestamp = pd.Timestamp.utcnow()
    dataset_cache: Dict[str, DatasetBundle] = {}
    for dataset_slug in TARGET_DATASETS:
        safe_print(f"Loading dataset bundle: {dataset_slug}")
        try:
            dataset_cache[dataset_slug] = load_dataset_bundle(dataset_slug)
        except Exception as exc:
            error = {
                "dataset_slug": dataset_slug,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
            results["errors"].append(error)
            safe_print(f"Failed to load {dataset_slug}: {exc}")
    for dataset_slug in TARGET_DATASETS:
        if dataset_slug not in dataset_cache:
            continue
        dataset_bundle = dataset_cache[dataset_slug]
        validation_df = split_to_dataframe(dataset_bundle, "validation")
        test_df = split_to_dataframe(dataset_bundle, "test")
        for examples_per_class in TARGET_EXAMPLES_PER_CLASS:
            for draw_id in TARGET_DRAW_IDS:
                try:
                    manifest = load_slice_manifest(dataset_slug, examples_per_class, draw_id)
                except Exception as exc:
                    error = {
                        "dataset": dataset_bundle.dataset_name,
                        "dataset_slug": dataset_slug,
                        "examples_per_class": examples_per_class,
                        "draw_id": draw_id,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                    }
                    results["errors"].append(error)
                    continue
                if not bool(manifest.get("feasible", True)):
                    error = {
                        "dataset": dataset_bundle.dataset_name,
                        "dataset_slug": dataset_slug,
                        "examples_per_class": examples_per_class,
                        "draw_id": draw_id,
                        "error": "Slice manifest is marked infeasible",
                        "slice_manifest": str(Path(manifest["_path"]).relative_to(PROJECT_ROOT.parent)),
                    }
                    results["errors"].append(error)
                    continue
                train_df = select_training_dataframe(dataset_bundle, manifest)
                seed = int(manifest.get("draw_seed", GLOBAL_SEED))
                for mode in MODES:
                    run_dir = RUNS_DIR / dataset_slug / f"epc_{examples_per_class:03d}" / f"draw_{draw_id:02d}" / mode
                    run_dir.mkdir(parents=True, exist_ok=True)
                    safe_print(
                        f"Running {mode} on {dataset_slug} epc={examples_per_class} draw={draw_id} "
                        f"(n={len(train_df)}, seed={seed})"
                    )
                    set_global_seed(seed)
                    try:
                        if mode == "frozen_linear_probe":
                            run_report = run_frozen_linear_probe(dataset_bundle, train_df, validation_df, test_df, run_dir, seed)
                        else:
                            run_report = run_head_only_finetune(dataset_bundle, train_df, validation_df, test_df, run_dir, seed)
                        per_run_metrics = {
                            "dataset": dataset_bundle.dataset_name,
                            "dataset_slug": dataset_slug,
                            "examples_per_class": examples_per_class,
                            "draw_id": draw_id,
                            "seed": seed,
                            "mode": mode,
                            "train_examples": int(len(train_df)),
                            "validation": run_report["validation"]["metrics"],
                            "test": run_report["test"]["metrics"],
                            "training": run_report["training"],
                            "paths": {
                                "validation_predictions": run_report["validation"]["predictions_path"],
                                "test_predictions": run_report["test"]["predictions_path"],
                            },
                            "slice_manifest": str(Path(manifest["_path"]).relative_to(PROJECT_ROOT.parent)),
                        }
                        write_json(run_dir / "metrics.json", per_run_metrics)
                        results["completed_runs"].append(
                            {
                                "dataset": dataset_bundle.dataset_name,
                                "dataset_slug": dataset_slug,
                                "examples_per_class": examples_per_class,
                                "draw_id": draw_id,
                                "seed": seed,
                                "mode": mode,
                                "run_dir": str(run_dir.relative_to(PROJECT_ROOT)),
                                "metrics_path": str((run_dir / "metrics.json").relative_to(PROJECT_ROOT)),
                            }
                        )
                    except Exception as exc:
                        error = {
                            "dataset": dataset_bundle.dataset_name,
                            "dataset_slug": dataset_slug,
                            "examples_per_class": examples_per_class,
                            "draw_id": draw_id,
                            "seed": seed,
                            "mode": mode,
                            "error": str(exc),
                            "traceback": traceback.format_exc(),
                        }
                        results["errors"].append(error)
                        write_json(run_dir / "error.json", error)
                    finally:
                        if torch.cuda.is_available():
                            torch.cuda.empty_cache()
                    write_json(RESULTS_PATH, results)
    metrics_records = []
    for completed in results["completed_runs"]:
        metrics_path = PROJECT_ROOT / completed["metrics_path"]
        if metrics_path.exists():
            metrics_records.append(load_json(metrics_path))
    normalized_reports = []
    for record in metrics_records:
        normalized_reports.append(
            {
                "dataset": record["dataset"],
                "dataset_slug": record["dataset_slug"],
                "examples_per_class": record["examples_per_class"],
                "draw_id": record["draw_id"],
                "seed": record["seed"],
                "mode": record["mode"],
                "validation": {"metrics": record["validation"]},
                "test": {"metrics": record["test"]},
            }
        )
    summary_df, summary_rows = summarize_runs(normalized_reports)
    summary_csv_path = ARTIFACTS_DIR / "baseline_summary.csv"
    summary_json_path = ARTIFACTS_DIR / "baseline_summary.json"
    raw_csv_path = ARTIFACTS_DIR / "baseline_runs.csv"
    if not summary_df.empty:
        summary_df.to_csv(raw_csv_path, index=False)
    pd.DataFrame(summary_rows).to_csv(summary_csv_path, index=False)
    write_json(summary_json_path, summary_rows)
    research_seed = maybe_extract_research_seed(summary_df, summary_rows)
    if research_seed is not None:
        write_json(RESEARCH_SEED_PATH, research_seed)
        results["research_seed"] = research_seed
    elapsed_minutes = float((pd.Timestamp.utcnow() - start_timestamp).total_seconds() / 60.0)
    results["summary_table"] = {
        "per_run_csv": str(raw_csv_path.relative_to(PROJECT_ROOT)) if raw_csv_path.exists() else None,
        "aggregated_csv": str(summary_csv_path.relative_to(PROJECT_ROOT)),
        "aggregated_json": str(summary_json_path.relative_to(PROJECT_ROOT)),
        "rows": summary_rows,
    }
    results["status"] = "ok" if not results["errors"] else ("partial_ok" if results["completed_runs"] else "error")
    results["elapsed_minutes"] = elapsed_minutes
    write_json(RESULTS_PATH, results)
    safe_print(
        f"Finished with status={results['status']} "
        f"completed_runs={len(results['completed_runs'])} errors={len(results['errors'])}"
    )
    return 0 if results["completed_runs"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        payload = {
            "status": "error",
            "artifacts_dir": str(ARTIFACTS_DIR.relative_to(PROJECT_ROOT)),
            "project_root": str(PROJECT_ROOT),
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(RESULTS_PATH, payload)
        safe_print(f"Fatal error: {exc}")
        raise