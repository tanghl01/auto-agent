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
import gzip
import json
import math
import os
import struct
import sys
import traceback
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


_PRINT_ENABLED = True


def safe_print(*args, **kwargs):
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        print(*args, **kwargs)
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


EPS = 1e-15
CALIBRATOR_VERSION = 1


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def mean(values):
    return sum(values) / len(values) if values else None


def ensure_dir(path):
    path.mkdir(parents=True, exist_ok=True)


def frac_tag(value):
    return f"frac_{int(round(float(value) * 100)):02d}"


def infer_project_paths():
    root = Path(__file__).resolve().parent
    exp_root = root.parent
    task_01_root = exp_root / "task_01"
    task_02_root = exp_root / "task_02"
    return {
        "task_root": root,
        "exp_root": exp_root,
        "task_01_root": task_01_root,
        "task_02_root": task_02_root,
        "manifest_path": task_01_root / "datasets" / "manifest.json",
        "predictions_root": task_02_root / "artifacts" / "predictions",
        "split_cases_root": task_02_root / "artifacts" / "split_cases",
    }


def read_manifest(path):
    obj = json.loads(path.read_text(encoding="utf-8"))
    datasets = obj.get("datasets", [])
    by_slug = {item["dataset_slug"]: item for item in datasets if "dataset_slug" in item}
    return obj, by_slug


def load_npy_from_handle(handle):
    if handle.read(6) != b"\x93NUMPY":
        raise ValueError("bad npy magic header")
    version = handle.read(2)
    if version == b"\x01\x00":
        header_len = struct.unpack("<H", handle.read(2))[0]
    elif version in (b"\x02\x00", b"\x03\x00"):
        header_len = struct.unpack("<I", handle.read(4))[0]
    else:
        raise ValueError(f"unsupported npy version {version!r}")
    header = ast.literal_eval(handle.read(header_len).decode("latin1"))
    shape = header["shape"]
    descr = header["descr"]
    fortran_order = header["fortran_order"]
    raw = handle.read()
    if descr[1] in ("S", "U"):
        width = int(descr[2:])
        out = []
        for i in range(int(math.prod(shape or (1,)))):
            chunk = raw[i * width : (i + 1) * width]
            if descr[1] == "U":
                out.append(chunk.decode("utf-32le", "ignore").rstrip("\x00 "))
            else:
                out.append(chunk.decode("latin1", "ignore").rstrip("\x00 "))
    else:
        kind = descr[1]
        size = int(descr[2:])
        mapping = {
            ("b", 1): "?",
            ("i", 1): "b",
            ("u", 1): "B",
            ("i", 2): "h",
            ("u", 2): "H",
            ("i", 4): "i",
            ("u", 4): "I",
            ("i", 8): "q",
            ("u", 8): "Q",
            ("f", 4): "f",
            ("f", 8): "d",
        }
        if (kind, size) not in mapping:
            raise ValueError(f"unsupported dtype {descr}")
        endian = "<" if descr[0] in ("<", "|", "=") else ">"
        count = int(math.prod(shape or (1,)))
        fmt = endian + mapping[(kind, size)] * count
        out = list(struct.unpack(fmt, raw[: struct.calcsize(fmt)]))
    if shape == ():
        return out[0]
    if len(shape) == 1:
        return out
    if fortran_order:
        return reshape_flat_fortran(out, shape)
    return reshape_flat(out, shape)


def reshape_flat(values, shape):
    if len(shape) == 1:
        return list(values)
    step = int(math.prod(shape[1:]))
    chunks = []
    for i in range(shape[0]):
        chunk = values[i * step : (i + 1) * step]
        chunks.append(reshape_flat(chunk, shape[1:]))
    return chunks


def reshape_flat_fortran(values, shape):
    if len(shape) == 1:
        return list(values)
    if len(shape) == 2:
        rows, cols = shape
        out = [[0.0] * cols for _ in range(rows)]
        idx = 0
        for col in range(cols):
            for row in range(rows):
                out[row][col] = values[idx]
                idx += 1
        return out
    total = int(math.prod(shape))
    if total != len(values):
        raise ValueError("fortran reshape size mismatch")
    mapping = {}
    for flat_idx, value in enumerate(values):
        coords = []
        remainder = flat_idx
        for dim in shape:
            coords.append(remainder % dim)
            remainder //= dim
        mapping[tuple(coords)] = value
    return build_nested_from_coords(mapping, shape, ())


def build_nested_from_coords(mapping, shape, prefix):
    if len(prefix) == len(shape):
        return mapping[prefix]
    axis = len(prefix)
    return [build_nested_from_coords(mapping, shape, prefix + (i,)) for i in range(shape[axis])]


def load_npz(path, wanted_keys=None):
    wanted = set(wanted_keys) if wanted_keys is not None else None
    with zipfile.ZipFile(path) as zf:
        out = {}
        for name in zf.namelist():
            if not name.endswith(".npy"):
                continue
            key = name[:-4]
            if wanted is not None and key not in wanted:
                continue
            with zf.open(name) as handle:
                out[key] = load_npy_from_handle(handle)
        return out


def normalize_prob_row(row):
    clean = []
    bad = False
    for value in row:
        try:
            x = float(value)
        except Exception:
            x = 0.0
            bad = True
        if not math.isfinite(x):
            x = 0.0
            bad = True
        if x < 0.0:
            x = 0.0
            bad = True
        clean.append(x)
    total = sum(clean)
    if total <= 0.0:
        k = max(1, len(clean))
        return [1.0 / k] * k, True
    return [x / total for x in clean], bad or abs(total - 1.0) > 1e-8


def normalize_probabilities(rows):
    normalized = []
    changed = 0
    for row in rows:
        fixed, flag = normalize_prob_row(row)
        normalized.append(fixed)
        if flag:
            changed += 1
    return normalized, changed


def one_hot(label, n_classes):
    out = [0.0] * n_classes
    out[int(label)] = 1.0
    return out


def multiclass_nll(y_true, probs):
    total = 0.0
    for label, row in zip(y_true, probs):
        total -= math.log(clamp(float(row[int(label)]), EPS, 1.0))
    return total / len(y_true) if y_true else None


def accuracy(y_true, probs):
    hits = 0
    for label, row in zip(y_true, probs):
        pred = max(range(len(row)), key=row.__getitem__)
        if pred == int(label):
            hits += 1
    return hits / len(y_true) if y_true else None


def multiclass_brier(y_true, probs):
    total = 0.0
    if not y_true:
        return None
    n_classes = len(probs[0])
    for label, row in zip(y_true, probs):
        truth = one_hot(int(label), n_classes)
        total += sum((float(row[i]) - truth[i]) ** 2 for i in range(n_classes))
    return total / len(y_true)


def multiclass_ece(y_true, probs, bins=15):
    if not y_true:
        return None
    rows = []
    for label, row in zip(y_true, probs):
        pred = max(range(len(row)), key=row.__getitem__)
        conf = float(row[pred])
        correct = 1.0 if pred == int(label) else 0.0
        rows.append((conf, correct))
    total = 0.0
    n = len(rows)
    for b in range(bins):
        lo = b / bins
        hi = (b + 1) / bins
        bucket = [item for item in rows if (lo <= item[0] < hi) or (b == bins - 1 and item[0] == 1.0)]
        if not bucket:
            continue
        avg_conf = sum(item[0] for item in bucket) / len(bucket)
        avg_acc = sum(item[1] for item in bucket) / len(bucket)
        total += abs(avg_conf - avg_acc) * len(bucket) / n
    return total


def aurc(y_true, probs):
    if not y_true:
        return None
    scored = []
    for label, row in zip(y_true, probs):
        pred = max(range(len(row)), key=row.__getitem__)
        conf = float(row[pred])
        correct = 1.0 if pred == int(label) else 0.0
        scored.append((conf, correct))
    scored.sort(key=lambda x: x[0], reverse=True)
    cumulative_errors = 0.0
    total = 0.0
    for idx, (_, correct) in enumerate(scored, start=1):
        cumulative_errors += 1.0 - correct
        total += cumulative_errors / idx
    return total / len(scored)


def compute_metrics(y_true, probs):
    return {
        "n_samples": len(y_true),
        "accuracy": accuracy(y_true, probs),
        "nll": multiclass_nll(y_true, probs),
        "brier": multiclass_brier(y_true, probs),
        "ece": multiclass_ece(y_true, probs),
        "aurc": aurc(y_true, probs),
    }


def softmax_from_scores(scores):
    m = max(scores)
    exps = [math.exp(clamp(s - m, -700.0, 700.0)) for s in scores]
    total = sum(exps)
    if total <= 0.0:
        return [1.0 / len(scores)] * len(scores)
    return [x / total for x in exps]


def apply_temperature_row(probs, temperature):
    if temperature <= 0.0:
        temperature = 1e-6
    power = 1.0 / temperature
    scores = [power * math.log(clamp(float(p), EPS, 1.0)) for p in probs]
    return softmax_from_scores(scores)


def temperature_objective(y_true, probs, temperature):
    calibrated = [apply_temperature_row(row, temperature) for row in probs]
    return multiclass_nll(y_true, calibrated)


def fit_temperature_scaling(y_true, probs):
    lo = math.log(0.05)
    hi = math.log(20.0)
    phi = (1.0 + 5.0 ** 0.5) / 2.0
    invphi = 1.0 / phi
    x1 = hi - (hi - lo) * invphi
    x2 = lo + (hi - lo) * invphi
    f1 = temperature_objective(y_true, probs, math.exp(x1))
    f2 = temperature_objective(y_true, probs, math.exp(x2))
    for _ in range(48):
        if abs(hi - lo) < 1e-4:
            break
        if f1 <= f2:
            hi = x2
            x2 = x1
            f2 = f1
            x1 = hi - (hi - lo) * invphi
            f1 = temperature_objective(y_true, probs, math.exp(x1))
        else:
            lo = x1
            x1 = x2
            f1 = f2
            x2 = lo + (hi - lo) * invphi
            f2 = temperature_objective(y_true, probs, math.exp(x2))
    best_t = math.exp((lo + hi) / 2.0)
    return {"temperature": best_t}


def apply_temperature_scaling(probs, params):
    temperature = float(params["temperature"])
    return [apply_temperature_row(row, temperature) for row in probs]


def fit_isotonic_binary(y_true, pos_probs):
    pairs = sorted((float(p), int(y)) for p, y in zip(pos_probs, y_true))
    blocks = []
    for p, y in pairs:
        blocks.append({"sum_w": 1.0, "sum_y": float(y), "avg": float(y), "x_lo": p, "x_hi": p})
        while len(blocks) >= 2 and blocks[-2]["avg"] > blocks[-1]["avg"]:
            b2 = blocks.pop()
            b1 = blocks.pop()
            merged_w = b1["sum_w"] + b2["sum_w"]
            merged_y = b1["sum_y"] + b2["sum_y"]
            blocks.append(
                {
                    "sum_w": merged_w,
                    "sum_y": merged_y,
                    "avg": merged_y / merged_w if merged_w else 0.5,
                    "x_lo": b1["x_lo"],
                    "x_hi": b2["x_hi"],
                }
            )
    thresholds = []
    values = []
    for block in blocks:
        thresholds.append(float(block["x_hi"]))
        values.append(clamp(float(block["avg"]), EPS, 1.0 - EPS))
    return {"thresholds": thresholds, "values": values}


def isotonic_predict_one(prob, params):
    thresholds = params["thresholds"]
    values = params["values"]
    for threshold, value in zip(thresholds, values):
        if prob <= threshold:
            return value
    return values[-1]


def apply_isotonic_binary(probs, params):
    out = []
    for row in probs:
        p1 = isotonic_predict_one(float(row[1]), params)
        out.append([1.0 - p1, p1])
    return out


def sigmoid(x):
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def fit_binary_logistic_features(y_true, features, l2=1e-3, max_iter=300, lr=0.05):
    if not features:
        return {"weights": [], "bias": 0.0}
    dim = len(features[0])
    weights = [0.0] * dim
    bias = 0.0
    for _ in range(max_iter):
        grad_w = [0.0] * dim
        grad_b = 0.0
        for y, feats in zip(y_true, features):
            score = bias
            for j in range(dim):
                score += weights[j] * feats[j]
            pred = sigmoid(score)
            err = pred - float(y)
            grad_b += err
            for j in range(dim):
                grad_w[j] += err * feats[j]
        n = float(len(features))
        for j in range(dim):
            grad_w[j] = grad_w[j] / n + l2 * weights[j]
            weights[j] -= lr * grad_w[j]
        grad_b /= n
        bias -= lr * grad_b
    return {"weights": weights, "bias": bias}


def predict_binary_logistic_features(features, params):
    weights = params["weights"]
    bias = params["bias"]
    out = []
    for feats in features:
        score = bias
        for j in range(len(weights)):
            score += weights[j] * feats[j]
        p1 = clamp(sigmoid(score), EPS, 1.0 - EPS)
        out.append([1.0 - p1, p1])
    return out


def fit_platt_binary(y_true, probs):
    feats = []
    for row in probs:
        p1 = clamp(float(row[1]), EPS, 1.0 - EPS)
        feats.append([math.log(p1 / (1.0 - p1))])
    return fit_binary_logistic_features(y_true, feats)


def apply_platt_binary(probs, params):
    feats = []
    for row in probs:
        p1 = clamp(float(row[1]), EPS, 1.0 - EPS)
        feats.append([math.log(p1 / (1.0 - p1))])
    return predict_binary_logistic_features(feats, params)


def fit_beta_binary(y_true, probs):
    feats = []
    for row in probs:
        p1 = clamp(float(row[1]), EPS, 1.0 - EPS)
        feats.append([math.log(p1), math.log(1.0 - p1)])
    return fit_binary_logistic_features(y_true, feats)


def apply_beta_binary(probs, params):
    feats = []
    for row in probs:
        p1 = clamp(float(row[1]), EPS, 1.0 - EPS)
        feats.append([math.log(p1), math.log(1.0 - p1)])
    return predict_binary_logistic_features(feats, params)


def dirichlet_forward(log_probs, scales, bias):
    scores = []
    for c in range(len(scales)):
        scores.append(bias[c] + scales[c] * log_probs[c])
    return softmax_from_scores(scores)


def fit_dirichlet_multiclass(y_true, probs, max_iter=40, lr=0.05, l2=1e-4):
    n_classes = len(probs[0])
    scales = [1.0] * n_classes
    bias = [0.0] * n_classes
    log_rows = [[math.log(clamp(float(p), EPS, 1.0)) for p in row] for row in probs]
    n = float(len(log_rows))
    for _ in range(max_iter):
        grad_s = [0.0] * n_classes
        grad_b = [0.0] * n_classes
        for label, log_row in zip(y_true, log_rows):
            pred = dirichlet_forward(log_row, scales, bias)
            for c in range(n_classes):
                err = pred[c] - (1.0 if c == int(label) else 0.0)
                grad_b[c] += err
                grad_s[c] += err * log_row[c]
        for c in range(n_classes):
            grad_b[c] /= n
            bias[c] -= lr * grad_b[c]
            penalty = l2 * (scales[c] - 1.0)
            grad = grad_s[c] / n + penalty
            scales[c] -= lr * grad
    return {"scales": scales, "bias": bias, "variant": "diagonal_softmax_log_probs"}


def apply_dirichlet_multiclass(probs, params):
    scales = params["scales"]
    bias = params["bias"]
    out = []
    for row in probs:
        log_row = [math.log(clamp(float(p), EPS, 1.0)) for p in row]
        out.append(dirichlet_forward(log_row, scales, bias))
    return out


def get_supported_calibrators(n_classes):
    calibrators = [
        {
            "name": "raw",
            "task_type": "all",
            "fit": None,
            "apply": lambda probs, params=None: probs,
            "notes": "Uncalibrated baseline.",
        },
        {
            "name": "temperature_scaling",
            "task_type": "all",
            "fit": fit_temperature_scaling,
            "apply": apply_temperature_scaling,
            "notes": "Scalar temperature on log probabilities.",
        },
    ]
    if n_classes == 2:
        calibrators.extend(
            [
                {
                    "name": "isotonic_regression",
                    "task_type": "binary",
                    "fit": lambda y, p: fit_isotonic_binary(y, [row[1] for row in p]),
                    "apply": apply_isotonic_binary,
                    "notes": "Pair-adjacent violators on positive-class probability.",
                },
                {
                    "name": "platt_scaling",
                    "task_type": "binary",
                    "fit": fit_platt_binary,
                    "apply": apply_platt_binary,
                    "notes": "Logistic regression on logit(probability).",
                },
                {
                    "name": "beta_scaling",
                    "task_type": "binary",
                    "fit": fit_beta_binary,
                    "apply": apply_beta_binary,
                    "notes": "Logistic regression on log p and log (1-p).",
                },
            ]
        )
    if n_classes > 2:
        calibrators.append(
            {
                "name": "dirichlet_calibration",
                "task_type": "multiclass",
                "fit": fit_dirichlet_multiclass,
                "apply": apply_dirichlet_multiclass,
                "notes": "Multiclass softmax linear map on log probabilities.",
            }
        )
    return calibrators


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=False), encoding="utf-8")


def write_csv(path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def serialize_probabilities(path, meta, probs):
    ensure_dir(path.parent)
    payload = {"meta": meta, "probabilities": probs}
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle)


def find_metric_families(rows):
    keys = set()
    for row in rows:
        keys.update(row.keys())
    families = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        families[prefix] = sorted(key for key in keys if key.startswith(prefix))
    return families


def label_delta(value, tol=1e-12):
    if value is None:
        return "unknown"
    if value < -tol:
        return "helped"
    if value > tol:
        return "harmed"
    return "unchanged"


def summarize_harm(results_rows):
    grouped = defaultdict(list)
    for row in results_rows:
        if row["calibrator"] == "raw" or row["status"] != "ok":
            continue
        grouped[row["calibrator"]].append(row)
    summary = []
    for calibrator, rows in sorted(grouped.items()):
        delta_nlls = [row["delta_nll_vs_raw"] for row in rows if row.get("delta_nll_vs_raw") is not None]
        delta_aurcs = [row["delta_aurc_vs_raw"] for row in rows if row.get("delta_aurc_vs_raw") is not None]
        summary.append(
            {
                "calibrator": calibrator,
                "n_cases": len(rows),
                "mean_delta_nll_vs_raw": mean(delta_nlls),
                "mean_delta_aurc_vs_raw": mean(delta_aurcs),
                "prob_harm_nll": sum(1 for x in delta_nlls if x > 0.0) / len(delta_nlls) if delta_nlls else None,
                "prob_harm_aurc": sum(1 for x in delta_aurcs if x > 0.0) / len(delta_aurcs) if delta_aurcs else None,
                "prob_help_nll": sum(1 for x in delta_nlls if x < 0.0) / len(delta_nlls) if delta_nlls else None,
                "prob_help_aurc": sum(1 for x in delta_aurcs if x < 0.0) / len(delta_aurcs) if delta_aurcs else None,
            }
        )
    return summary


def detect_research_seeds(summary_rows, oracle_rows, output_paths):
    seeds = []
    for row in summary_rows:
        if row["prob_harm_nll"] is not None and row["prob_harm_aurc"] is not None:
            if row["prob_harm_nll"] <= 0.35 and row["prob_harm_aurc"] >= 0.65:
                seeds.append(
                    {
                        "title": f"{row['calibrator']} improves NLL but often harms AURC",
                        "summary": "A single post-hoc calibrator frequently reduces log-loss while worsening selective risk ranking, suggesting a conflict between probabilistic calibration and abstention utility.",
                        "seed_type": "metric_tradeoff",
                        "trigger": {
                            "calibrator": row["calibrator"],
                            "prob_harm_nll": row["prob_harm_nll"],
                            "prob_harm_aurc": row["prob_harm_aurc"],
                        },
                        "follow_up_questions": [
                            "Does this tradeoff depend on calibration set size or model family?",
                            "Would ranking-preserving calibrators reduce the AURC damage?",
                            "Are harms concentrated in overconfident or underconfident raw models?",
                        ],
                        "tags": ["calibration", "selective-classification", "aurc", "nll"],
                        "confidence": 0.72,
                        "evidence_paths": output_paths,
                    }
                )
    raw_oracle_wins = [row for row in oracle_rows if row.get("oracle_best_nll") == "raw" and row.get("oracle_best_aurc") == "raw"]
    if oracle_rows and len(raw_oracle_wins) / len(oracle_rows) >= 0.45:
        seeds.append(
            {
                "title": "Raw confidence remains joint oracle in a large share of cases",
                "summary": "Across many task-model-split combinations, none of the tested post-hoc calibrators beats the raw predictor simultaneously enough to dislodge raw confidence as the best NLL and AURC choice.",
                "seed_type": "negative_result",
                "trigger": {
                    "joint_raw_oracle_fraction": len(raw_oracle_wins) / len(oracle_rows),
                    "joint_raw_oracle_cases": len(raw_oracle_wins),
                    "total_cases": len(oracle_rows),
                },
                "follow_up_questions": [
                    "Which dataset properties predict raw-oracle dominance?",
                    "Does calibration quality depend more on data fraction than calibrator family?",
                    "Would richer calibrators help, or do they just overfit small calibration splits?",
                ],
                "tags": ["negative-result", "post-hoc-calibration", "robustness"],
                "confidence": 0.61,
                "evidence_paths": output_paths,
            }
        )
    return seeds


def main():
    started_at = utc_now()
    paths = infer_project_paths()
    task_root = paths["task_root"]
    output_prob_root = task_root / "artifacts" / "calibrated_probabilities"
    ensure_dir(output_prob_root)

    errors = []
    results_rows = []
    case_harm_rows = []
    oracle_rows = []

    if not paths["manifest_path"].exists():
        raise FileNotFoundError(f"missing manifest: {paths['manifest_path']}")
    manifest, dataset_meta = read_manifest(paths["manifest_path"])
    dataset_slugs = sorted(dataset_meta.keys())

    safe_print(f"[{utc_now()}] loaded manifest with {len(dataset_slugs)} datasets")

    total_cases = 0
    completed_cases = 0
    supported_cases = 0

    for dataset_slug in dataset_slugs:
        meta = dataset_meta[dataset_slug]
        split_path = paths["split_cases_root"] / dataset_slug / "split_cases.json"
        if not split_path.exists():
            errors.append({"dataset_slug": dataset_slug, "error": "missing_split_cases_file", "path": str(split_path)})
            continue
        split_cases = json.loads(split_path.read_text(encoding="utf-8"))
        models_root = paths["predictions_root"] / dataset_slug
        if not models_root.exists():
            errors.append({"dataset_slug": dataset_slug, "error": "missing_prediction_dir", "path": str(models_root)})
            continue
        model_names = sorted([p.name for p in models_root.iterdir() if p.is_dir()])
        for split_case in split_cases:
            fraction = split_case.get("fraction")
            resample = split_case.get("resample")
            for model_name in model_names:
                total_cases += 1
                calibration_path = models_root / model_name / f"{frac_tag(fraction)}_resample_{resample}_calibration.npz"
                test_path = models_root / model_name / f"{frac_tag(fraction)}_resample_{resample}_test.npz"
                case_key = {
                    "dataset_slug": dataset_slug,
                    "task_id": meta.get("task_id"),
                    "data_id": meta.get("data_id"),
                    "dataset_name": meta.get("dataset_name"),
                    "model": model_name,
                    "fraction": fraction,
                    "resample": resample,
                }
                safe_print(
                    f"[{utc_now()}] case dataset={dataset_slug} model={model_name} frac={fraction} resample={resample}"
                )
                try:
                    if not calibration_path.exists() or not test_path.exists():
                        raise FileNotFoundError("missing calibration/test prediction artifact")
                    calibration_art = load_npz(calibration_path, wanted_keys={"y_true", "probabilities"})
                    test_art = load_npz(test_path, wanted_keys={"y_true", "probabilities"})
                    required = ("y_true", "probabilities")
                    for name, art in (("calibration", calibration_art), ("test", test_art)):
                        for key in required:
                            if key not in art:
                                raise KeyError(f"{name} artifact missing key {key}")
                    cal_probs, cal_fix_count = normalize_probabilities(calibration_art["probabilities"])
                    test_probs, test_fix_count = normalize_probabilities(test_art["probabilities"])
                    y_cal = [int(x) for x in calibration_art["y_true"]]
                    y_test = [int(x) for x in test_art["y_true"]]
                    if not cal_probs or not test_probs:
                        raise ValueError("empty probability arrays")
                    n_classes = len(cal_probs[0])
                    if n_classes != len(test_probs[0]):
                        raise ValueError("calibration/test class dimension mismatch")
                    classes = list(range(n_classes))
                    task_type = "binary" if n_classes == 2 else "multiclass"
                    calibrators = get_supported_calibrators(n_classes)
                    supported_cases += len(calibrators) - 1

                    raw_metrics = compute_metrics(y_test, test_probs)
                    raw_row = dict(case_key)
                    raw_row.update(
                        {
                            "task_type": task_type,
                            "n_classes": n_classes,
                            "calibrator": "raw",
                            "status": "ok",
                            "fit_error": None,
                            "calibration_path": str(calibration_path.relative_to(task_root.parent)),
                            "test_path": str(test_path.relative_to(task_root.parent)),
                            "probabilities_path": None,
                            "calibration_rows": len(y_cal),
                            "test_rows": len(y_test),
                            "calibration_prob_rows_normalized": cal_fix_count,
                            "test_prob_rows_normalized": test_fix_count,
                            "classes": json.dumps(classes),
                            "params_json": json.dumps({"name": "raw"}),
                            "notes": "uncalibrated baseline",
                        }
                    )
                    raw_row.update(raw_metrics)
                    raw_row["delta_nll_vs_raw"] = 0.0
                    raw_row["delta_aurc_vs_raw"] = 0.0
                    raw_row["delta_brier_vs_raw"] = 0.0
                    raw_row["delta_ece_vs_raw"] = 0.0
                    raw_row["nll_effect"] = "unchanged"
                    raw_row["aurc_effect"] = "unchanged"
                    results_rows.append(raw_row)

                    case_rows = [raw_row]

                    for calibrator in calibrators:
                        if calibrator["name"] == "raw":
                            continue
                        result_row = dict(case_key)
                        result_row.update(
                            {
                                "task_type": task_type,
                                "n_classes": n_classes,
                                "calibrator": calibrator["name"],
                                "status": "ok",
                                "fit_error": None,
                                "calibration_path": str(calibration_path.relative_to(task_root.parent)),
                                "test_path": str(test_path.relative_to(task_root.parent)),
                                "calibration_rows": len(y_cal),
                                "test_rows": len(y_test),
                                "calibration_prob_rows_normalized": cal_fix_count,
                                "test_prob_rows_normalized": test_fix_count,
                                "classes": json.dumps(classes),
                                "notes": calibrator["notes"],
                            }
                        )
                        try:
                            params = calibrator["fit"](y_cal, cal_probs)
                            calibrated_test_probs = calibrator["apply"](test_probs, params)
                            calibrated_test_probs, post_fix_count = normalize_probabilities(calibrated_test_probs)
                            metrics = compute_metrics(y_test, calibrated_test_probs)
                            result_row.update(metrics)
                            result_row["post_apply_rows_normalized"] = post_fix_count
                            result_row["params_json"] = json.dumps(params)
                            result_row["delta_nll_vs_raw"] = (
                                metrics["nll"] - raw_metrics["nll"] if metrics["nll"] is not None and raw_metrics["nll"] is not None else None
                            )
                            result_row["delta_aurc_vs_raw"] = (
                                metrics["aurc"] - raw_metrics["aurc"] if metrics["aurc"] is not None and raw_metrics["aurc"] is not None else None
                            )
                            result_row["delta_brier_vs_raw"] = (
                                metrics["brier"] - raw_metrics["brier"] if metrics["brier"] is not None and raw_metrics["brier"] is not None else None
                            )
                            result_row["delta_ece_vs_raw"] = (
                                metrics["ece"] - raw_metrics["ece"] if metrics["ece"] is not None and raw_metrics["ece"] is not None else None
                            )
                            result_row["nll_effect"] = label_delta(result_row["delta_nll_vs_raw"])
                            result_row["aurc_effect"] = label_delta(result_row["delta_aurc_vs_raw"])
                            prob_path = (
                                output_prob_root
                                / dataset_slug
                                / model_name
                                / calibrator["name"]
                                / f"{frac_tag(fraction)}_resample_{resample}_test_probs.json.gz"
                            )
                            serialize_probabilities(
                                prob_path,
                                {
                                    "created_at": utc_now(),
                                    "source_test_artifact": str(test_path.relative_to(task_root.parent)),
                                    "dataset_slug": dataset_slug,
                                    "model": model_name,
                                    "fraction": fraction,
                                    "resample": resample,
                                    "task_type": task_type,
                                    "calibrator": calibrator["name"],
                                    "params": params,
                                },
                                calibrated_test_probs,
                            )
                            result_row["probabilities_path"] = str(prob_path.relative_to(task_root))
                        except Exception as exc:
                            result_row["status"] = "error"
                            result_row["fit_error"] = f"{type(exc).__name__}: {exc}"
                            result_row["params_json"] = None
                            result_row["probabilities_path"] = None
                            result_row["n_samples"] = len(y_test)
                            result_row["accuracy"] = None
                            result_row["nll"] = None
                            result_row["brier"] = None
                            result_row["ece"] = None
                            result_row["aurc"] = None
                            result_row["delta_nll_vs_raw"] = None
                            result_row["delta_aurc_vs_raw"] = None
                            result_row["delta_brier_vs_raw"] = None
                            result_row["delta_ece_vs_raw"] = None
                            result_row["nll_effect"] = "unknown"
                            result_row["aurc_effect"] = "unknown"
                            errors.append(dict(case_key, calibrator=calibrator["name"], error=result_row["fit_error"]))
                        results_rows.append(result_row)
                        case_rows.append(result_row)

                    ok_rows = [row for row in case_rows if row["status"] == "ok"]
                    ok_nll_rows = [row for row in ok_rows if row.get("nll") is not None]
                    ok_aurc_rows = [row for row in ok_rows if row.get("aurc") is not None]
                    oracle_best_nll = min(ok_nll_rows, key=lambda row: row["nll"])["calibrator"] if ok_nll_rows else None
                    oracle_best_aurc = min(ok_aurc_rows, key=lambda row: row["aurc"])["calibrator"] if ok_aurc_rows else None
                    oracle_rows.append(
                        {
                            **case_key,
                            "task_type": task_type,
                            "n_classes": n_classes,
                            "oracle_best_nll": oracle_best_nll,
                            "oracle_best_aurc": oracle_best_aurc,
                            "available_calibrators": json.dumps([row["calibrator"] for row in ok_rows]),
                        }
                    )
                    for row in case_rows:
                        if row["calibrator"] == "raw":
                            continue
                        case_harm_rows.append(
                            {
                                **case_key,
                                "task_type": task_type,
                                "n_classes": n_classes,
                                "calibrator": row["calibrator"],
                                "status": row["status"],
                                "delta_nll_vs_raw": row.get("delta_nll_vs_raw"),
                                "delta_aurc_vs_raw": row.get("delta_aurc_vs_raw"),
                                "nll_effect": row.get("nll_effect"),
                                "aurc_effect": row.get("aurc_effect"),
                                "helped_both": row.get("nll_effect") == "helped" and row.get("aurc_effect") == "helped",
                                "harmed_both": row.get("nll_effect") == "harmed" and row.get("aurc_effect") == "harmed",
                                "oracle_best_nll": oracle_best_nll,
                                "oracle_best_aurc": oracle_best_aurc,
                            }
                        )
                    completed_cases += 1
                except Exception as exc:
                    tb = traceback.format_exc(limit=3)
                    errors.append({**case_key, "error": f"{type(exc).__name__}: {exc}", "traceback": tb})

    metric_families = find_metric_families(results_rows)
    summary_rows = summarize_harm(results_rows)

    results_csv = task_root / "calibration_sweep_results.csv"
    case_harm_csv = task_root / "case_harm_table.csv"
    oracle_csv = task_root / "oracle_best_by_case.csv"
    summary_csv = task_root / "calibrator_summary.csv"

    if results_rows:
        all_result_fields = sorted({key for row in results_rows for key in row.keys()})
        write_csv(results_csv, results_rows, all_result_fields)
    if case_harm_rows:
        write_csv(case_harm_csv, case_harm_rows, sorted({key for row in case_harm_rows for key in row.keys()}))
    if oracle_rows:
        write_csv(oracle_csv, oracle_rows, sorted({key for row in oracle_rows for key in row.keys()}))
    if summary_rows:
        write_csv(summary_csv, summary_rows, sorted({key for row in summary_rows for key in row.keys()}))

    output_paths = [str(p.relative_to(task_root)) for p in [results_csv, case_harm_csv, oracle_csv, summary_csv] if p.exists()]
    research_seeds = detect_research_seeds(summary_rows, oracle_rows, output_paths)

    results = {
        "generated_at": utc_now(),
        "started_at": started_at,
        "project_root": str(paths["exp_root"]),
        "task_root": str(task_root),
        "inputs": {
            "manifest_path": str(paths["manifest_path"]),
            "predictions_root": str(paths["predictions_root"]),
            "split_cases_root": str(paths["split_cases_root"]),
        },
        "summary": {
            "n_datasets": len(dataset_slugs),
            "total_case_pairs": total_cases,
            "completed_case_pairs": completed_cases,
            "supported_calibrator_fits": supported_cases,
            "result_rows": len(results_rows),
            "case_harm_rows": len(case_harm_rows),
            "error_count": len(errors),
            "metric_families": metric_families,
            "calibrators_seen": sorted({row["calibrator"] for row in results_rows}),
        },
        "artifacts": {
            "results_csv": str(results_csv.relative_to(task_root)) if results_csv.exists() else None,
            "case_harm_csv": str(case_harm_csv.relative_to(task_root)) if case_harm_csv.exists() else None,
            "oracle_csv": str(oracle_csv.relative_to(task_root)) if oracle_csv.exists() else None,
            "summary_csv": str(summary_csv.relative_to(task_root)) if summary_csv.exists() else None,
            "probabilities_root": str(output_prob_root.relative_to(task_root)),
        },
        "calibrator_summary": summary_rows,
        "research_seeds": research_seeds,
        "errors": errors,
    }
    write_json(task_root / "results.json", results)
    if research_seeds:
        seed_path = task_root / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json")
        write_json(seed_path, research_seeds[0] if len(research_seeds) == 1 else research_seeds)

    safe_print(json.dumps(results["summary"], indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_payload = {
            "generated_at": utc_now(),
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(json.dumps(error_payload, indent=2))
        raise