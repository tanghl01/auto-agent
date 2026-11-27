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

import json
import math
import os
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import site

    user_site = site.getusersitepackages()
    if user_site and user_site not in sys.path:
        sys.path.insert(0, user_site)
    for extra in (
        "/home/biostar/.local/lib/python3.12/site-packages",
        "/home/biostar/.local/lib/python3.12/dist-packages",
    ):
        if os.path.isdir(extra) and extra not in sys.path:
            sys.path.insert(0, extra)
except Exception:
    pass

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression


_ORIG_PRINT = print
_PRINT_ENABLED = True


def print(*args, **kwargs):
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


EPS = 1e-12


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def json_default(obj: Any) -> Any:
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=False, default=json_default) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(x)))


def discover_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def find_first_existing(paths: Iterable[Path]) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def sigmoid(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    out = np.empty_like(x)
    pos = x >= 0
    out[pos] = 1.0 / (1.0 + np.exp(-x[pos]))
    neg = ~pos
    z = np.exp(x[neg])
    out[neg] = z / (1.0 + z)
    return out


def stable_log(x: np.ndarray) -> np.ndarray:
    return np.log(np.clip(x, EPS, 1.0))


def normalize_probs(probs: np.ndarray) -> np.ndarray:
    probs = np.asarray(probs, dtype=float)
    probs = np.clip(probs, 0.0, np.inf)
    s = probs.sum(axis=-1, keepdims=True)
    s = np.where(s <= 0.0, 1.0, s)
    return probs / s


def sorted_proba_columns(columns: Sequence[str]) -> List[str]:
    out = [c for c in columns if c.startswith("proba__")]
    return sorted(out, key=lambda x: int(x.split("__", 1)[1]) if x.split("__", 1)[1].isdigit() else x)


def canon_label(value: Any) -> str:
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    if text.endswith("."):
        text = text[:-1]
    return text


def label_key(value: Any) -> str:
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    if text.endswith("."):
        text = text[:-1]
    return text


def bootstrap_ci(values: np.ndarray, n_boot: int = 1000, alpha: float = 0.05, seed: int = 42) -> Dict[str, float]:
    values = np.asarray(values, dtype=float)
    if values.size == 0:
        return {"mean": float("nan"), "ci_low": float("nan"), "ci_high": float("nan")}
    rng = np.random.default_rng(seed)
    boot = []
    n = values.size
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        boot.append(float(np.mean(values[idx])))
    boot = np.asarray(boot)
    return {
        "mean": float(np.mean(values)),
        "ci_low": float(np.quantile(boot, alpha / 2.0)),
        "ci_high": float(np.quantile(boot, 1.0 - alpha / 2.0)),
    }


def paired_diff_ci(a: np.ndarray, b: np.ndarray, n_boot: int = 1000, alpha: float = 0.05, seed: int = 42) -> Dict[str, float]:
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    return bootstrap_ci(diff, n_boot=n_boot, alpha=alpha, seed=seed)


def classification_metrics(y_true: np.ndarray, probs: np.ndarray, labels: np.ndarray) -> Dict[str, float]:
    n = len(y_true)
    if n == 0:
        return {"n_examples": 0, "accuracy": float("nan"), "nll": float("nan"), "brier": float("nan"), "ece_15": float("nan")}
    pred_idx = np.argmax(probs, axis=1)
    pred_labels = labels[pred_idx]
    accuracy = float(np.mean(pred_labels == y_true))
    label_to_idx = {label: i for i, label in enumerate(labels.tolist())}
    true_idx = np.array([label_to_idx.get(v, -1) for v in y_true], dtype=int)
    valid = (true_idx >= 0) & (true_idx < probs.shape[1])
    true_prob = np.full(n, EPS, dtype=float)
    true_prob[valid] = probs[np.arange(n)[valid], true_idx[valid]]
    nll = float(np.mean(-np.log(np.clip(true_prob, EPS, 1.0))))
    target = np.zeros_like(probs)
    valid_rows = np.arange(n)[valid]
    target[valid_rows, true_idx[valid]] = 1.0
    brier = float(np.mean(np.sum((probs - target) ** 2, axis=1)))
    conf = np.max(probs, axis=1)
    correct = (pred_labels == y_true).astype(float)
    bins = np.minimum((conf * 15).astype(int), 14)
    ece = 0.0
    for b in range(15):
        mask = bins == b
        if not np.any(mask):
            continue
        ece += float(np.mean(mask)) * abs(float(np.mean(conf[mask])) - float(np.mean(correct[mask])))
    return {"n_examples": int(n), "accuracy": accuracy, "nll": nll, "brier": brier, "ece_15": float(ece)}


def load_prediction_frame(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    required = {"y_true", "y_pred", "confidence"}
    if not required.issubset(df.columns):
        raise ValueError(f"Missing required columns in {path}: {sorted(required - set(df.columns))}")
    proba_cols = sorted_proba_columns(df.columns)
    if not proba_cols:
        raise ValueError(f"No probability columns found in {path}")
    return df


def extract_arrays(df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    proba_cols = sorted_proba_columns(df.columns)
    labels = np.array([c.split("__", 1)[1] for c in proba_cols], dtype=object)
    key_to_label = {label_key(label): label for label in labels.tolist()}
    y_true = df["y_true"].map(lambda v: key_to_label.get(label_key(v), canon_label(v))).to_numpy()
    y_pred = df["y_pred"].map(lambda v: key_to_label.get(label_key(v), canon_label(v))).to_numpy()
    probs = np.zeros((len(df), len(labels)), dtype=float)
    label_to_idx = {label: i for i, label in enumerate(labels.tolist())}
    for col in proba_cols:
        label = canon_label(col.split("__", 1)[1])
        if label not in label_to_idx:
            continue
        probs[:, label_to_idx[label]] = df[col].to_numpy(dtype=float)
    probs = normalize_probs(probs)
    return y_true, y_pred, probs, labels


class TemperatureScaler:
    def __init__(self) -> None:
        self.temperature = 1.0

    def fit(self, probs: np.ndarray, y_true: np.ndarray, labels: np.ndarray) -> "TemperatureScaler":
        label_to_idx = {label: i for i, label in enumerate(labels.tolist())}
        idx = np.array([label_to_idx.get(v, -1) for v in y_true], dtype=int)
        valid = idx >= 0
        probs = probs[valid]
        idx = idx[valid]
        logits = stable_log(np.clip(probs, EPS, 1.0))

        def nll_for_t(t: float) -> float:
            scaled = normalize_probs(np.exp(logits / t))
            return float(np.mean(-np.log(np.clip(scaled[np.arange(len(idx)), idx], EPS, 1.0))))

        candidates = np.geomspace(0.25, 5.0, num=40)
        best_t = 1.0
        best_loss = float("inf")
        for t in candidates:
            loss = nll_for_t(float(t))
            if loss < best_loss:
                best_loss = loss
                best_t = float(t)
        lo = max(0.05, best_t / 3.0)
        hi = min(20.0, best_t * 3.0)
        for t in np.linspace(lo, hi, 80):
            loss = nll_for_t(float(t))
            if loss < best_loss:
                best_loss = loss
                best_t = float(t)
        self.temperature = best_t
        return self

    def predict(self, probs: np.ndarray) -> np.ndarray:
        logits = stable_log(np.clip(probs, EPS, 1.0))
        return normalize_probs(np.exp(logits / self.temperature))


class IsotonicTopLabelCalibrator:
    def __init__(self) -> None:
        self.models: Dict[int, IsotonicRegression] = {}
        self.fallback_temperature = 1.0

    def fit(self, probs: np.ndarray, y_true: np.ndarray, labels: np.ndarray) -> "IsotonicTopLabelCalibrator":
        top = np.argmax(probs, axis=1)
        conf = np.max(probs, axis=1)
        correct = (labels[top] == y_true).astype(float)
        self.models = {}
        for cls in np.unique(top):
            mask = top == cls
            if np.sum(mask) < 5 or len(np.unique(correct[mask])) < 2:
                continue
            model = IsotonicRegression(out_of_bounds="clip")
            model.fit(conf[mask], correct[mask])
            self.models[int(cls)] = model
        self.fallback_temperature = 1.0
        return self

    def predict(self, probs: np.ndarray, labels: np.ndarray) -> np.ndarray:
        top = np.argmax(probs, axis=1)
        conf = np.max(probs, axis=1)
        out = probs.copy()
        for i in range(len(probs)):
            cls = int(top[i])
            if cls in self.models:
                p = float(self.models[cls].predict([conf[i]])[0])
            else:
                p = float(conf[i])
            p = clamp(p, EPS, 1.0 - EPS)
            row = probs[i].copy()
            row_top = row[cls]
            if row_top >= 1.0 - EPS:
                rest = (1.0 - p) / max(1, len(row) - 1)
                row[:] = rest
                row[cls] = p
            else:
                scale = (1.0 - p) / max(EPS, 1.0 - row_top)
                row *= scale
                row[cls] = p
            out[i] = normalize_probs(row)
        return out


class BetaCalibrator:
    def __init__(self) -> None:
        self.model = None
        self.constant_probability = None

    def fit(self, probs: np.ndarray, y_true: np.ndarray, labels: np.ndarray) -> "BetaCalibrator":
        top = np.max(probs, axis=1)
        pred = labels[np.argmax(probs, axis=1)]
        correct = (pred == y_true).astype(int)
        if len(np.unique(correct)) < 2:
            self.constant_probability = clamp(float(np.mean(correct)), EPS, 1.0 - EPS)
            return self
        x1 = np.log(np.clip(top, EPS, 1.0))
        x2 = np.log(np.clip(1.0 - top, EPS, 1.0))
        X = np.column_stack([x1, x2])
        model = LogisticRegression(max_iter=200, solver="lbfgs")
        model.fit(X, correct)
        self.model = model
        return self

    def predict(self, probs: np.ndarray, labels: np.ndarray) -> np.ndarray:
        top_idx = np.argmax(probs, axis=1)
        top = np.max(probs, axis=1)
        if self.model is None:
            p = np.full(len(probs), self.constant_probability if self.constant_probability is not None else float(np.mean(top)))
        else:
            x = np.column_stack([np.log(np.clip(top, EPS, 1.0)), np.log(np.clip(1.0 - top, EPS, 1.0))])
            p = self.model.predict_proba(x)[:, 1]
        out = probs.copy()
        for i in range(len(out)):
            cls = int(top_idx[i])
            row = out[i].copy()
            row_top = row[cls]
            p_i = clamp(float(p[i]), EPS, 1.0 - EPS)
            if row_top >= 1.0 - EPS:
                row[:] = (1.0 - p_i) / max(1, len(row) - 1)
                row[cls] = p_i
            else:
                row *= (1.0 - p_i) / max(EPS, 1.0 - row_top)
                row[cls] = p_i
            out[i] = normalize_probs(row)
        return out


class DirichletCalibrator:
    def __init__(self) -> None:
        self.model = None
        self.classes_ = None
        self.constant_probs = None

    def fit(self, probs: np.ndarray, y_true: np.ndarray, labels: np.ndarray) -> "DirichletCalibrator":
        label_to_idx = {label: i for i, label in enumerate(labels.tolist())}
        idx = np.array([label_to_idx.get(v, -1) for v in y_true], dtype=int)
        valid = idx >= 0
        probs = probs[valid]
        idx = idx[valid]
        if len(idx) == 0 or len(np.unique(idx)) < 2:
            counts = np.ones(len(labels), dtype=float) * EPS
            for value in idx:
                if 0 <= int(value) < len(counts):
                    counts[int(value)] += 1.0
            self.constant_probs = normalize_probs(counts)
            return self
        X = np.log(np.clip(probs, EPS, 1.0))
        model = LogisticRegression(max_iter=300, solver="lbfgs")
        model.fit(X, idx)
        self.model = model
        self.classes_ = np.asarray(model.classes_, dtype=int)
        return self

    def predict(self, probs: np.ndarray, labels: np.ndarray) -> np.ndarray:
        if self.model is None:
            row = self.constant_probs if self.constant_probs is not None else normalize_probs(np.ones(len(labels)))
            return np.tile(row, (len(probs), 1))
        X = np.log(np.clip(probs, EPS, 1.0))
        partial = self.model.predict_proba(X)
        out = np.ones((len(probs), len(labels)), dtype=float) * EPS
        for j, cls in enumerate(self.classes_ if self.classes_ is not None else []):
            if 0 <= int(cls) < len(labels):
                out[:, int(cls)] = partial[:, j]
        return normalize_probs(out)


class ConditionalCalibrator:
    def __init__(self) -> None:
        self.model = None
        self.constant_probability = None

    def fit(self, score: np.ndarray, missing_fraction: np.ndarray, y: np.ndarray) -> "ConditionalCalibrator":
        y = y.astype(int)
        if len(np.unique(y)) < 2:
            self.constant_probability = clamp(float(np.mean(y)), EPS, 1.0 - EPS)
            return self
        X = np.column_stack([np.log(np.clip(score, EPS, 1.0)), missing_fraction])
        model = LogisticRegression(max_iter=200, solver="lbfgs")
        model.fit(X, y)
        self.model = model
        return self

    def predict(self, score: np.ndarray, missing_fraction: np.ndarray) -> np.ndarray:
        if self.model is None:
            return np.full(len(score), self.constant_probability if self.constant_probability is not None else 0.5)
        X = np.column_stack([np.log(np.clip(score, EPS, 1.0)), missing_fraction])
        return self.model.predict_proba(X)[:, 1]


@dataclass
class DatasetBundle:
    dataset_slug: str
    dataset_name: str
    calib_path: Path
    test_path: Path
    calib_df: pd.DataFrame
    test_df: pd.DataFrame
    calib_probs: np.ndarray
    test_probs: np.ndarray
    calib_y: np.ndarray
    test_y: np.ndarray
    labels: np.ndarray


def load_bundle(raw_dir: Path) -> List[DatasetBundle]:
    bundles: List[DatasetBundle] = []
    for calib_path in sorted(raw_dir.glob("*/*__calibration_predictions.csv")):
        slug = calib_path.parent.name
        test_path = calib_path.with_name(calib_path.name.replace("__calibration_predictions.csv", "__test_predictions.csv"))
        if not test_path.exists():
            continue
        calib_df = load_prediction_frame(calib_path)
        test_df = load_prediction_frame(test_path)
        calib_y, _, calib_probs, labels = extract_arrays(calib_df)
        test_y, _, test_probs, _ = extract_arrays(test_df)
        meta_path = raw_dir.parent.parent / "task_01" / "datasets" / slug / "metadata.json"
        dataset_name = slug
        if meta_path.exists():
            try:
                meta = read_json(meta_path)
                dataset_name = str(meta.get("dataset_name", dataset_name))
            except Exception:
                pass
        bundles.append(
            DatasetBundle(
                dataset_slug=slug,
                dataset_name=dataset_name,
                calib_path=calib_path,
                test_path=test_path,
                calib_df=calib_df,
                test_df=test_df,
                calib_probs=calib_probs,
                test_probs=test_probs,
                calib_y=calib_y,
                test_y=test_y,
                labels=labels,
            )
        )
    return bundles


def score_only_features(df: pd.DataFrame) -> np.ndarray:
    conf = df["confidence"].astype(float).to_numpy()
    pred_idx = df["predicted_class_index"].astype(int).to_numpy()
    true_idx = df["y_true"].astype(int).to_numpy()
    correct = (pred_idx == true_idx).astype(float)
    return np.column_stack([conf, correct])


def evaluate_methods(bundle: DatasetBundle) -> Dict[str, Any]:
    y_c, y_t = bundle.calib_y, bundle.test_y
    probs_c, probs_t = bundle.calib_probs, bundle.test_probs
    labels = bundle.labels
    metrics: Dict[str, Any] = {}
    metrics["raw_baseline"] = {
        "calibration": classification_metrics(y_c, probs_c, labels),
        "test": classification_metrics(y_t, probs_t, labels),
    }

    ts = TemperatureScaler().fit(probs_c, y_c, labels)
    p_ts = ts.predict(probs_t)
    metrics["temperature_scaling"] = {
        "temperature": ts.temperature,
        "calibration": classification_metrics(y_c, ts.predict(probs_c), labels),
        "test": classification_metrics(y_t, p_ts, labels),
    }

    iso = IsotonicTopLabelCalibrator().fit(probs_c, y_c, labels)
    p_iso = iso.predict(probs_t, labels)
    metrics["isotonic_regression"] = {
        "calibration": classification_metrics(y_c, iso.predict(probs_c, labels), labels),
        "test": classification_metrics(y_t, p_iso, labels),
    }

    beta = BetaCalibrator().fit(probs_c, y_c, labels)
    p_beta = beta.predict(probs_t, labels)
    metrics["beta_calibration"] = {
        "calibration": classification_metrics(y_c, beta.predict(probs_c, labels), labels),
        "test": classification_metrics(y_t, p_beta, labels),
    }

    dcal = DirichletCalibrator().fit(probs_c, y_c, labels)
    p_dir = dcal.predict(probs_t, labels)
    metrics["dirichlet_calibration"] = {
        "calibration": classification_metrics(y_c, dcal.predict(probs_c, labels), labels),
        "test": classification_metrics(y_t, p_dir, labels),
    }

    score_c = bundle.calib_df["confidence"].astype(float).to_numpy()
    score_t = bundle.test_df["confidence"].astype(float).to_numpy()
    ybin_c = (bundle.calib_df["y_pred"].astype(str).to_numpy() == bundle.calib_df["y_true"].astype(str).to_numpy()).astype(int)
    ybin_t = (bundle.test_df["y_pred"].astype(str).to_numpy() == bundle.test_df["y_true"].astype(str).to_numpy()).astype(int)
    cond = ConditionalCalibrator().fit(score_c, np.zeros_like(score_c), ybin_c)
    p_cond = cond.predict(score_t, np.zeros_like(score_t))
    cond_probs = probs_t.copy()
    top = np.argmax(cond_probs, axis=1)
    for i in range(len(cond_probs)):
        cls = int(top[i])
        row = cond_probs[i].copy()
        row_top = row[cls]
        p = clamp(float(p_cond[i]), EPS, 1.0 - EPS)
        if row_top >= 1.0 - EPS:
            row[:] = (1.0 - p) / max(1, len(row) - 1)
            row[cls] = p
        else:
            row *= (1.0 - p) / max(EPS, 1.0 - row_top)
            row[cls] = p
        cond_probs[i] = normalize_probs(row)
    metrics["conditional_score_only"] = {
        "calibration": classification_metrics(y_c, probs_c, labels),
        "test": classification_metrics(y_t, cond_probs, labels),
    }
    return metrics


def subsample_indices(n: int, k: int, rng: np.random.Generator) -> np.ndarray:
    k = max(2, min(int(k), n))
    return rng.choice(n, size=k, replace=False)


def calibration_size_sensitivity(bundle: DatasetBundle, sizes: Sequence[int], n_repeats: int = 20, seed: int = 42) -> pd.DataFrame:
    rows = []
    rng = np.random.default_rng(seed)
    y_c, y_t = bundle.calib_y, bundle.test_y
    probs_c, probs_t = bundle.calib_probs, bundle.test_probs
    labels = bundle.labels
    ybin_c = (bundle.calib_df["y_pred"].astype(str).to_numpy() == bundle.calib_df["y_true"].astype(str).to_numpy()).astype(int)
    ybin_t = (bundle.test_df["y_pred"].astype(str).to_numpy() == bundle.test_df["y_true"].astype(str).to_numpy()).astype(int)
    for size in sizes:
        for rep in range(n_repeats):
            idx = subsample_indices(len(y_c), size, rng)
            methods = {}
            ts = TemperatureScaler().fit(probs_c[idx], y_c[idx], labels)
            methods["temperature_scaling"] = classification_metrics(y_t, ts.predict(probs_t), labels)
            iso = IsotonicTopLabelCalibrator().fit(probs_c[idx], y_c[idx], labels)
            methods["isotonic_regression"] = classification_metrics(y_t, iso.predict(probs_t, labels), labels)
            beta = BetaCalibrator().fit(probs_c[idx], y_c[idx], labels)
            methods["beta_calibration"] = classification_metrics(y_t, beta.predict(probs_t, labels), labels)
            dcal = DirichletCalibrator().fit(probs_c[idx], y_c[idx], labels)
            methods["dirichlet_calibration"] = classification_metrics(y_t, dcal.predict(probs_t, labels), labels)
            cond = ConditionalCalibrator().fit(bundle.calib_df["confidence"].to_numpy()[idx], np.zeros(len(idx)), ybin_c[idx])
            p_cond = cond.predict(bundle.test_df["confidence"].to_numpy(), np.zeros(len(ybin_t)))
            cond_probs = probs_t.copy()
            top = np.argmax(cond_probs, axis=1)
            for i in range(len(cond_probs)):
                cls = int(top[i])
                row = cond_probs[i].copy()
                p = clamp(float(p_cond[i]), EPS, 1.0 - EPS)
                row_top = row[cls]
                if row_top >= 1.0 - EPS:
                    row[:] = (1.0 - p) / max(1, len(row) - 1)
                    row[cls] = p
                else:
                    row *= (1.0 - p) / max(EPS, 1.0 - row_top)
                    row[cls] = p
                cond_probs[i] = normalize_probs(row)
            methods["conditional_score_only"] = classification_metrics(y_t, cond_probs, labels)
            for method, m in methods.items():
                rows.append({"calibration_size": int(size), "repeat": int(rep), "method": method, "test_nll": m["nll"], "test_accuracy": m["accuracy"], "test_brier": m["brier"]})
    return pd.DataFrame(rows)


def masked_feature_matrix_from_probs(probs: np.ndarray, rng: np.random.Generator, mcar_rate: float = 0.2, mar_strength: float = 2.0) -> Tuple[np.ndarray, np.ndarray]:
    n, d = probs.shape
    base_missing = rng.uniform(size=(n, d)) < mcar_rate
    conf = np.max(probs, axis=1)
    mar_prob = sigmoid(mar_strength * (0.5 - conf))
    mar = rng.uniform(size=(n, d)) < mar_prob[:, None]
    missing = base_missing | mar
    return missing.astype(float), conf


def controlled_missingness_experiment(bundle: DatasetBundle, seed: int = 42) -> Tuple[pd.DataFrame, pd.DataFrame, Optional[Dict[str, Any]]]:
    rng = np.random.default_rng(seed)
    calib_probs = bundle.calib_probs
    test_probs = bundle.test_probs
    calib_y = bundle.calib_y
    test_y = bundle.test_y
    labels = bundle.labels
    calib_missing, calib_conf = masked_feature_matrix_from_probs(calib_probs, rng, mcar_rate=0.15, mar_strength=3.5)
    test_missing, test_conf = masked_feature_matrix_from_probs(test_probs, rng, mcar_rate=0.15, mar_strength=3.5)
    calib_missing_fraction = calib_missing.mean(axis=1)
    missing_fraction = test_missing.mean(axis=1)
    bins = pd.qcut(missing_fraction, q=min(5, len(np.unique(missing_fraction))), duplicates="drop")
    strata = pd.DataFrame({"stratum": bins.astype(str), "missing_fraction": missing_fraction, "confidence": test_conf, "correct": (bundle.test_df["y_pred"].astype(str).to_numpy() == bundle.test_df["y_true"].astype(str).to_numpy()).astype(int), "y_true": test_y})
    strata_rows = []
    for s, g in strata.groupby("stratum"):
        if len(g) == 0:
            continue
        strata_rows.append({"dataset_slug": bundle.dataset_slug, "stratum": s, "n_examples": int(len(g)), "mean_missing_fraction": float(g["missing_fraction"].mean()), "mean_confidence": float(g["confidence"].mean()), "accuracy": float(g["correct"].mean())})

    calib_correct = (bundle.calib_df["y_pred"].astype(str).to_numpy() == bundle.calib_df["y_true"].astype(str).to_numpy()).astype(int)
    cond = ConditionalCalibrator().fit(bundle.calib_df["confidence"].to_numpy(), calib_missing_fraction, calib_correct)
    ybin = (bundle.test_df["y_pred"].astype(str).to_numpy() == bundle.test_df["y_true"].astype(str).to_numpy()).astype(int)
    p_cond = cond.predict(bundle.test_df["confidence"].to_numpy(), missing_fraction)
    p_base = cond.predict(bundle.test_df["confidence"].to_numpy(), np.zeros_like(missing_fraction))
    cmp_df = pd.DataFrame(
        {
            "dataset_slug": bundle.dataset_slug,
            "method": ["conditional_with_masking", "conditional_without_masking"],
            "test_nll": [
                float(np.mean(-(ybin * np.log(np.clip(p_cond, EPS, 1.0)) + (1 - ybin) * np.log(np.clip(1 - p_cond, EPS, 1.0))))),
                float(np.mean(-(ybin * np.log(np.clip(p_base, EPS, 1.0)) + (1 - ybin) * np.log(np.clip(1 - p_base, EPS, 1.0))))),
            ],
            "test_accuracy": [
                float(np.mean((p_cond >= 0.5) == ybin)),
                float(np.mean((p_base >= 0.5) == ybin)),
            ],
            "mean_missing_fraction": [float(np.mean(missing_fraction)), 0.0],
        }
    )
    return cmp_df, pd.DataFrame(strata_rows), None


def summarize_pairwise(bundle: DatasetBundle, method_metrics: Dict[str, Any]) -> pd.DataFrame:
    rows = []
    base = method_metrics["raw_baseline"]["test"]
    for method, info in method_metrics.items():
        if method == "raw_baseline":
            continue
        test = info["test"]
        rows.append(
            {
                "dataset_slug": bundle.dataset_slug,
                "dataset_name": bundle.dataset_name,
                "method": method,
                "baseline_method": "raw_baseline",
                "test_nll": test["nll"],
                "baseline_test_nll": base["nll"],
                "delta_nll": test["nll"] - base["nll"],
                "test_accuracy": test["accuracy"],
                "baseline_test_accuracy": base["accuracy"],
                "delta_accuracy": test["accuracy"] - base["accuracy"],
                "test_brier": test["brier"],
                "baseline_test_brier": base["brier"],
                "delta_brier": test["brier"] - base["brier"],
            }
        )
    return pd.DataFrame(rows)


def main() -> int:
    try:
        project_root = discover_project_root()
        task_root = Path(__file__).resolve().parent
        raw_dir = project_root / "task_02" / "raw_prediction_files"
        manifest_path = project_root / "task_01" / "datasets" / "manifest.json"
        if not raw_dir.exists():
            raise FileNotFoundError(f"Missing raw prediction directory: {raw_dir}")
        if not manifest_path.exists():
            raise FileNotFoundError(f"Missing manifest: {manifest_path}")
        manifest = read_json(manifest_path)
        safe_print(f"Loaded manifest with {len(manifest.get('datasets', []))} datasets")
        bundles = load_bundle(raw_dir)
        if not bundles:
            raise RuntimeError("No dataset bundles discovered in raw prediction files")
        safe_print(f"Discovered {len(bundles)} prediction bundles")

        per_dataset_rows = []
        pairwise_frames = []
        method_summaries: Dict[str, List[float]] = {}
        chosen_control = max(bundles, key=lambda b: len(b.test_y))
        controlled_df = pd.DataFrame()
        strata_df = pd.DataFrame()
        seed_obj = None

        for bundle in bundles:
            safe_print(f"Evaluating {bundle.dataset_slug}")
            metrics = evaluate_methods(bundle)
            pairwise_frames.append(summarize_pairwise(bundle, metrics))
            for method, info in metrics.items():
                if method == "raw_baseline":
                    continue
                method_summaries.setdefault(method, []).append(info["test"]["nll"])
            per_dataset_rows.append(
                {
                    "dataset_slug": bundle.dataset_slug,
                    "dataset_name": bundle.dataset_name,
                    "n_calibration": int(len(bundle.calib_y)),
                    "n_test": int(len(bundle.test_y)),
                    "best_method": min((m for m in metrics.keys() if m != "raw_baseline"), key=lambda m: metrics[m]["test"]["nll"]),
                    "raw_test_nll": metrics["raw_baseline"]["test"]["nll"],
                    "raw_test_accuracy": metrics["raw_baseline"]["test"]["accuracy"],
                    "raw_test_brier": metrics["raw_baseline"]["test"]["brier"],
                    "temperature_test_nll": metrics["temperature_scaling"]["test"]["nll"],
                    "isotonic_test_nll": metrics["isotonic_regression"]["test"]["nll"],
                    "beta_test_nll": metrics["beta_calibration"]["test"]["nll"],
                    "dirichlet_test_nll": metrics["dirichlet_calibration"]["test"]["nll"],
                    "conditional_test_nll": metrics["conditional_score_only"]["test"]["nll"],
                    "conditional_minus_dirichlet_nll": metrics["conditional_score_only"]["test"]["nll"] - metrics["dirichlet_calibration"]["test"]["nll"],
                }
            )
            if bundle.dataset_slug == chosen_control.dataset_slug:
                controlled_df, strata_df, seed_obj = controlled_missingness_experiment(bundle)

        per_dataset_df = pd.DataFrame(per_dataset_rows).sort_values("dataset_slug")
        pairwise_df = pd.concat(pairwise_frames, ignore_index=True)

        sens_rows = []
        for bundle in bundles:
            sizes = sorted({max(40, len(bundle.calib_y) // 5), len(bundle.calib_y)})
            sizes = [s for s in sizes if s <= len(bundle.calib_y)]
            sens = calibration_size_sensitivity(bundle, sizes=sizes, n_repeats=2, seed=42)
            sens["dataset_slug"] = bundle.dataset_slug
            sens_rows.append(sens)
        sens_df = pd.concat(sens_rows, ignore_index=True)

        baseline_comparison_by_dataset = per_dataset_df.copy()
        baseline_comparison_by_dataset.to_csv("baseline_comparison_by_dataset.csv", index=False)
        sens_df.to_csv("calibration_size_sensitivity.csv", index=False)
        controlled_df.to_csv("controlled_missingness_results.csv", index=False)
        strata_df.to_csv("per_stratum_metrics.csv", index=False)

        summary = {
            "status": "success",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "project_root": str(project_root),
            "task_root": str(task_root),
            "dataset_count": int(len(bundles)),
            "outputs": {
                "baseline_comparison_by_dataset": "baseline_comparison_by_dataset.csv",
                "calibration_size_sensitivity": "calibration_size_sensitivity.csv",
                "controlled_missingness_results": "controlled_missingness_results.csv",
                "per_stratum_metrics": "per_stratum_metrics.csv",
                "results_json": "results.json",
            },
            "best_by_mean_test_nll": min(
                ((method, float(np.mean(vals))) for method, vals in method_summaries.items()),
                key=lambda x: x[1],
            ),
            "paired_summary": {
                "mean_delta_nll_vs_raw": {m: float(np.mean(pairwise_df.loc[pairwise_df["method"] == m, "delta_nll"])) for m in pairwise_df["method"].unique()},
                "mean_delta_accuracy_vs_raw": {m: float(np.mean(pairwise_df.loc[pairwise_df["method"] == m, "delta_accuracy"])) for m in pairwise_df["method"].unique()},
            },
            "controlled_missingness": {
                "dataset_slug": chosen_control.dataset_slug,
                "n_examples": int(len(controlled_df)),
                "identifiable": bool(seed_obj),
            },
        }
        write_json(Path("results.json"), summary)
        write_json(Path("baseline_metrics.json"), summary)
        safe_print("Finished successfully")
        return 0
    except Exception as exc:
        payload = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            write_json(Path("results.json"), payload)
        except Exception:
            pass
        safe_print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
