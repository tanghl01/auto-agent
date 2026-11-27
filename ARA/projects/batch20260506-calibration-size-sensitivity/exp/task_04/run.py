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
import json
import math
import random
import statistics
import struct
import traceback
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


EPS = 1e-15
BOOTSTRAP_ROUNDS = 200
BOOTSTRAP_SEED = 42


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def ensure_dir(path):
    path.mkdir(parents=True, exist_ok=True)


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def mean(values):
    return sum(values) / len(values) if values else None


def stdev(values):
    return statistics.pstdev(values) if len(values) >= 2 else 0.0 if values else None


def quantile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = clamp(float(q), 0.0, 1.0) * (len(ordered) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return ordered[lo]
    frac = pos - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=False), encoding="utf-8")


def write_csv(path, rows):
    fieldnames = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def infer_paths():
    task_root = Path(__file__).resolve().parent
    exp_root = task_root.parent
    task01 = exp_root / "task_01"
    task02 = exp_root / "task_02"
    task03 = exp_root / "task_03"
    return {
        "task_root": task_root,
        "exp_root": exp_root,
        "task01": task01,
        "task02": task02,
        "task03": task03,
        "manifest": task01 / "datasets" / "manifest.json",
        "task01_results": task01 / "results.json",
        "predictions_root": task02 / "artifacts" / "predictions",
        "split_cases_root": task02 / "artifacts" / "split_cases",
        "sweep_csv": task03 / "calibration_sweep_results.csv",
        "harm_csv": task03 / "case_harm_table.csv",
        "oracle_csv": task03 / "oracle_best_by_case.csv",
        "summary_csv": task03 / "calibrator_summary.csv",
    }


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
    if len(shape) == 2:
        rows, cols = shape
        return [out[i * cols : (i + 1) * cols] for i in range(rows)]
    raise ValueError(f"unsupported array shape: {shape}")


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
    temperature = max(float(temperature), 1e-6)
    power = 1.0 / temperature
    scores = [power * math.log(clamp(float(p), EPS, 1.0)) for p in probs]
    return softmax_from_scores(scores)


def temperature_objective(y_true, probs, temperature):
    calibrated = [apply_temperature_row(row, temperature) for row in probs]
    return multiclass_nll(y_true, calibrated)


def fit_temperature_scaling(y_true, probs):
    lo = math.log(0.05)
    hi = math.log(20.0)
    phi = (1.0 + 5.0**0.5) / 2.0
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
    return {"temperature": math.exp((lo + hi) / 2.0)}


def apply_temperature_scaling(probs, params):
    return [apply_temperature_row(row, params["temperature"]) for row in probs]


def dirichlet_forward(log_probs, scales, bias):
    return softmax_from_scores([bias[c] + scales[c] * log_probs[c] for c in range(len(scales))])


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
            scales[c] -= lr * (grad_s[c] / n + l2 * (scales[c] - 1.0))
    return {"scales": scales, "bias": bias}


def apply_dirichlet_multiclass(probs, params):
    scales = params["scales"]
    bias = params["bias"]
    out = []
    for row in probs:
        log_row = [math.log(clamp(float(p), EPS, 1.0)) for p in row]
        out.append(dirichlet_forward(log_row, scales, bias))
    return out


def get_supported_calibrators(n_classes):
    calibrators = {
        "raw": lambda probs, params=None: probs,
        "temperature_scaling": (fit_temperature_scaling, apply_temperature_scaling),
    }
    if n_classes > 2:
        calibrators["dirichlet_calibration"] = (fit_dirichlet_multiclass, apply_dirichlet_multiclass)
    return calibrators


def parse_maybe_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    if text == "":
        return None
    try:
        if any(ch in text for ch in (".", "e", "E")):
            return float(text)
        return int(text)
    except Exception:
        return value


def infer_metric_columns(rows):
    keys = set()
    for row in rows:
        keys.update(row.keys())
    families = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        families[prefix] = sorted(key for key in keys if key.startswith(prefix))
    return families


def rankdata_desc(values):
    order = sorted(range(len(values)), key=lambda i: (-values[i], i))
    ranks = [0.0] * len(values)
    pos = 0
    while pos < len(order):
        end = pos + 1
        val = values[order[pos]]
        while end < len(order) and values[order[end]] == val:
            end += 1
        avg_rank = (pos + end - 1) / 2.0 + 1.0
        for idx in order[pos:end]:
            ranks[idx] = avg_rank
        pos = end
    return ranks


def pearson_corr(xs, ys):
    if not xs or len(xs) != len(ys):
        return None
    mx = mean(xs)
    my = mean(ys)
    num = 0.0
    dx = 0.0
    dy = 0.0
    for x, y in zip(xs, ys):
        ax = x - mx
        ay = y - my
        num += ax * ay
        dx += ax * ax
        dy += ay * ay
    if dx <= 0.0 or dy <= 0.0:
        return 1.0 if dx <= 0.0 and dy <= 0.0 else 0.0
    return num / math.sqrt(dx * dy)


def spearman_corr(xs, ys):
    return pearson_corr(rankdata_desc(xs), rankdata_desc(ys))


def bootstrap_delta_nll(y_true, raw_probs, cal_probs, rounds=BOOTSTRAP_ROUNDS, seed=BOOTSTRAP_SEED):
    n = len(y_true)
    if n == 0:
        return {}
    raw_losses = [-math.log(clamp(float(raw_probs[i][int(y_true[i])]), EPS, 1.0)) for i in range(n)]
    cal_losses = [-math.log(clamp(float(cal_probs[i][int(y_true[i])]), EPS, 1.0)) for i in range(n)]
    observed = sum(cal_losses[i] - raw_losses[i] for i in range(n)) / n
    rng = random.Random(seed + n)
    samples = []
    for _ in range(rounds):
        total = 0.0
        for _j in range(n):
            idx = rng.randrange(n)
            total += cal_losses[idx] - raw_losses[idx]
        samples.append(total / n)
    samples.sort()
    lower = samples[int(0.025 * (len(samples) - 1))]
    upper = samples[int(0.975 * (len(samples) - 1))]
    return {
        "delta_nll_cal_observed": observed,
        "delta_nll_cal_boot_mean": mean(samples),
        "delta_nll_cal_boot_std": stdev(samples),
        "delta_nll_cal_boot_ci_lower": lower,
        "delta_nll_cal_boot_ci_upper": upper,
        "delta_nll_cal_boot_p_improve": sum(1 for x in samples if x < 0.0) / len(samples),
        "delta_nll_cal_boot_p_harm": sum(1 for x in samples if x > 0.0) / len(samples),
    }


def top_confidences(probs):
    return [max(float(x) for x in row) for row in probs]


def argmaxes(probs):
    return [max(range(len(row)), key=row.__getitem__) for row in probs]


def compute_rank_distortion(raw_probs, cal_probs):
    raw_conf = top_confidences(raw_probs)
    cal_conf = top_confidences(cal_probs)
    n = len(raw_conf)
    raw_ranks = rankdata_desc(raw_conf)
    cal_ranks = rankdata_desc(cal_conf)
    denom = max(1.0, n - 1.0)
    rank_abs = [abs(a - b) / denom for a, b in zip(raw_ranks, cal_ranks)]
    raw_pred = argmaxes(raw_probs)
    cal_pred = argmaxes(cal_probs)
    topk = max(1, int(math.ceil(0.1 * n)))
    raw_top = set(sorted(range(n), key=lambda i: raw_conf[i], reverse=True)[:topk])
    cal_top = set(sorted(range(n), key=lambda i: cal_conf[i], reverse=True)[:topk])
    inter = len(raw_top & cal_top)
    union = len(raw_top | cal_top)
    return {
        "confidence_spearman_raw_vs_cal": spearman_corr(raw_conf, cal_conf),
        "confidence_pearson_raw_vs_cal": pearson_corr(raw_conf, cal_conf),
        "mean_abs_conf_shift": mean([abs(a - b) for a, b in zip(raw_conf, cal_conf)]),
        "median_abs_conf_shift": quantile([abs(a - b) for a, b in zip(raw_conf, cal_conf)], 0.5),
        "max_abs_conf_shift": max([abs(a - b) for a, b in zip(raw_conf, cal_conf)]) if raw_conf else None,
        "mean_rank_distortion": mean(rank_abs),
        "median_rank_distortion": quantile(rank_abs, 0.5),
        "top1_prediction_change_rate": sum(1 for a, b in zip(raw_pred, cal_pred) if a != b) / n if n else None,
        "top10_confidence_jaccard": inter / union if union else 1.0,
    }


def compute_class_stats(y_true, n_classes):
    counts = [0] * n_classes
    for y in y_true:
        counts[int(y)] += 1
    positives = [c for c in counts if c > 0]
    return {
        "class_count": n_classes,
        "class_counts_json": json.dumps(counts),
        "min_class_count": min(counts) if counts else None,
        "max_class_count": max(counts) if counts else None,
        "mean_class_count": mean(counts),
        "samples_per_class_min": min(positives) if positives else 0,
        "samples_per_class_mean": mean(positives) if positives else 0.0,
        "samples_per_class_max": max(positives) if positives else 0,
        "classes_observed_in_calibration": sum(1 for c in counts if c > 0),
        "imbalance_ratio": (max(positives) / min(positives)) if positives and min(positives) > 0 else None,
        "missing_class_fraction_in_calibration": (sum(1 for c in counts if c == 0) / n_classes) if n_classes else None,
    }


def case_key(row):
    return (
        row["dataset_slug"],
        row["model"],
        float(row["fraction"]),
        int(row["resample"]),
    )


def row_to_case_key(row):
    return (
        row["dataset_slug"],
        row["model"],
        float(row["fraction"]),
        int(row["resample"]),
    )


def build_dataset_meta(paths):
    manifest = read_json(paths["manifest"])
    results = read_json(paths["task01_results"])
    manifest_items = {item["dataset_slug"]: item for item in manifest.get("datasets", [])}
    result_items = {item["dataset_slug"]: item for item in results.get("datasets", [])}
    merged = {}
    for slug in set(manifest_items) | set(result_items):
        item = {}
        item.update(manifest_items.get(slug, {}))
        item.update(result_items.get(slug, {}))
        merged[slug] = item
    return merged


def load_split_case_lookup(paths):
    lookup = {}
    for split_path in sorted(paths["split_cases_root"].glob("*/split_cases.json")):
        dataset_slug = split_path.parent.name
        for item in read_json(split_path):
            lookup[(dataset_slug, float(item["fraction"]), int(item["resample"]))] = item
    return lookup


def load_task03_rows(paths):
    rows = read_csv(paths["sweep_csv"])
    parsed = []
    for row in rows:
        item = {k: parse_maybe_number(v) for k, v in row.items()}
        parsed.append(item)
    return parsed


def load_oracle_rows(paths):
    rows = read_csv(paths["oracle_csv"])
    parsed = []
    for row in rows:
        item = {k: parse_maybe_number(v) for k, v in row.items()}
        parsed.append(item)
    return parsed


def load_case_results_by_calibrator(paths):
    rows = load_task03_rows(paths)
    by_case = {}
    metric_columns = infer_metric_columns(rows)
    safe_print(f"[{utc_now()}] discovered task_03 metric families: {json.dumps(metric_columns, sort_keys=True)}")
    for row in rows:
        if row.get("status") != "ok":
            continue
        by_case.setdefault(row_to_case_key(row), {})[row["calibrator"]] = row
    return by_case


def fit_and_apply_calibrator(name, y_cal, raw_cal_probs):
    n_classes = len(raw_cal_probs[0]) if raw_cal_probs else 0
    calibrators = get_supported_calibrators(n_classes)
    spec = calibrators.get(name)
    if spec is None:
        raise ValueError(f"unsupported calibrator for class count {n_classes}: {name}")
    if name == "raw":
        return raw_cal_probs, {"name": "raw"}
    fit_fn, apply_fn = spec
    params = fit_fn(y_cal, raw_cal_probs)
    cal_probs = apply_fn(raw_cal_probs, params)
    cal_probs, _ = normalize_probabilities(cal_probs)
    return cal_probs, params


def build_diagnostic_rows(paths):
    dataset_meta = build_dataset_meta(paths)
    split_lookup = load_split_case_lookup(paths)
    case_rows = load_case_results_by_calibrator(paths)
    oracle_rows = load_oracle_rows(paths)
    oracle_lookup = {row_to_case_key(row): row for row in oracle_rows}
    diagnostics = []
    errors = []
    total = len(case_rows)
    for idx, (key, result_map) in enumerate(sorted(case_rows.items()), start=1):
        dataset_slug, model, fraction, resample = key
        safe_print(f"[{utc_now()}] diagnostics case {idx}/{total}: {dataset_slug} {model} frac={fraction} resample={resample}")
        try:
            raw_row = result_map.get("raw")
            if raw_row is None:
                raise KeyError("missing raw baseline row in task_03 results")
            cal_path = paths["predictions_root"] / dataset_slug / model / f"frac_{int(round(fraction * 100)):02d}_resample_{resample}_calibration.npz"
            if not cal_path.exists():
                raise FileNotFoundError(f"missing calibration artifact: {cal_path}")
            art = load_npz(cal_path, wanted_keys={"y_true", "probabilities"})
            y_cal = [int(x) for x in art["y_true"]]
            raw_cal_probs, normalized_rows = normalize_probabilities(art["probabilities"])
            meta = dataset_meta.get(dataset_slug, {})
            split_meta = split_lookup.get((dataset_slug, fraction, resample), {})
            oracle = oracle_lookup.get(key, {})
            n_classes = len(raw_cal_probs[0]) if raw_cal_probs else int(raw_row["n_classes"])
            shared = {
                "dataset_slug": dataset_slug,
                "task_id": raw_row.get("task_id"),
                "data_id": raw_row.get("data_id"),
                "dataset_name": raw_row.get("dataset_name"),
                "model": model,
                "fraction": fraction,
                "resample": resample,
                "task_type": raw_row.get("task_type"),
                "calibration_size": len(y_cal),
                "calibration_rows": len(y_cal),
                "calibration_prob_rows_normalized": normalized_rows,
                "proper_train_size": split_meta.get("proper_train_size"),
                "test_size": split_meta.get("test_size"),
                "task_n_rows": meta.get("n_rows"),
                "task_n_classes": meta.get("n_classes"),
                "task_n_features_used": meta.get("n_features_used"),
                "task_n_numeric_features": meta.get("n_numeric_features"),
                "task_n_categorical_features": meta.get("n_categorical_features"),
                "task_missing_fraction": ((meta.get("quality_stats") or {}).get("missing_fraction") if isinstance(meta.get("quality_stats"), dict) else None),
                "oracle_best_nll": oracle.get("oracle_best_nll"),
                "oracle_best_aurc": oracle.get("oracle_best_aurc"),
            }
            shared.update(compute_class_stats(y_cal, n_classes))
            for calibrator, calibrated_result in sorted(result_map.items()):
                if calibrator == "raw":
                    continue
                if calibrated_result.get("status") != "ok":
                    continue
                cal_cal_probs, params = fit_and_apply_calibrator(calibrator, y_cal, raw_cal_probs)
                raw_cal_metrics = compute_metrics(y_cal, raw_cal_probs)
                cal_cal_metrics = compute_metrics(y_cal, cal_cal_probs)
                boot = bootstrap_delta_nll(y_cal, raw_cal_probs, cal_cal_probs)
                rank = compute_rank_distortion(raw_cal_probs, cal_cal_probs)
                row = dict(shared)
                row.update(
                    {
                        "calibrator": calibrator,
                        "fit_params_json": json.dumps(params),
                        "raw_cal_nll": raw_cal_metrics["nll"],
                        "raw_cal_aurc": raw_cal_metrics["aurc"],
                        "calibrated_cal_nll": cal_cal_metrics["nll"],
                        "calibrated_cal_aurc": cal_cal_metrics["aurc"],
                        "delta_nll_calibration": cal_cal_metrics["nll"] - raw_cal_metrics["nll"] if raw_cal_metrics["nll"] is not None else None,
                        "delta_aurc_calibration": cal_cal_metrics["aurc"] - raw_cal_metrics["aurc"] if raw_cal_metrics["aurc"] is not None else None,
                        "delta_nll_test_vs_raw": calibrated_result.get("delta_nll_vs_raw"),
                        "delta_aurc_test_vs_raw": calibrated_result.get("delta_aurc_vs_raw"),
                        "raw_test_nll": raw_row.get("nll"),
                        "raw_test_aurc": raw_row.get("aurc"),
                        "calibrated_test_nll": calibrated_result.get("nll"),
                        "calibrated_test_aurc": calibrated_result.get("aurc"),
                        "nll_help_on_test": calibrated_result.get("delta_nll_vs_raw") is not None and calibrated_result.get("delta_nll_vs_raw") < 0.0,
                        "aurc_help_on_test": calibrated_result.get("delta_aurc_vs_raw") is not None and calibrated_result.get("delta_aurc_vs_raw") < 0.0,
                        "harmed_test_nll": calibrated_result.get("delta_nll_vs_raw") is not None and calibrated_result.get("delta_nll_vs_raw") > 0.0,
                        "harmed_test_aurc": calibrated_result.get("delta_aurc_vs_raw") is not None and calibrated_result.get("delta_aurc_vs_raw") > 0.0,
                    }
                )
                row.update(boot)
                row.update(rank)
                diagnostics.append(row)
        except Exception as exc:
            errors.append(
                {
                    "dataset_slug": dataset_slug,
                    "model": model,
                    "fraction": fraction,
                    "resample": resample,
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                }
            )
    return diagnostics, errors


def get_candidate_thresholds(values, fallback):
    clean = sorted({v for v in values if isinstance(v, (int, float)) and math.isfinite(v)})
    if not clean:
        return [fallback]
    cands = {quantile(clean, q) for q in (0.2, 0.35, 0.5, 0.65, 0.8)}
    cands.add(clean[0])
    cands.add(clean[-1])
    return sorted(cands)


def apply_rule(row, rule):
    if row["samples_per_class_min"] < rule["min_samples_per_class"]:
        return False
    if row["delta_nll_cal_boot_ci_upper"] is None or row["delta_nll_cal_boot_ci_upper"] > rule["max_ci_upper"]:
        return False
    if row["confidence_spearman_raw_vs_cal"] is None or row["confidence_spearman_raw_vs_cal"] < rule["min_rank_corr"]:
        return False
    return True


def choose_action_for_case(case_rows, rule):
    passing = [row for row in case_rows if row["calibrator"] == rule["calibrator"] and apply_rule(row, rule)]
    return passing[0]["calibrator"] if passing else "raw"


def summarize_policy(policy_rows):
    if not policy_rows:
        return {}
    selected = [row for row in policy_rows if row["selected_action"] != "raw"]
    selected_count = len(selected)
    avoidable_harm_cases = [row for row in policy_rows if row["best_nonraw_delta_nll"] is not None and row["best_nonraw_delta_nll"] > 0.0]
    avoided = [row for row in avoidable_harm_cases if row["selected_action"] == "raw"]
    return {
        "n_cases": len(policy_rows),
        "selection_rate": selected_count / len(policy_rows),
        "mean_delta_nll_vs_raw": mean([row["selected_delta_nll_vs_raw"] for row in policy_rows if row["selected_delta_nll_vs_raw"] is not None]),
        "mean_delta_aurc_vs_raw": mean([row["selected_delta_aurc_vs_raw"] for row in policy_rows if row["selected_delta_aurc_vs_raw"] is not None]),
        "mean_nll_regret_to_oracle": mean([row["nll_regret_to_oracle"] for row in policy_rows if row["nll_regret_to_oracle"] is not None]),
        "mean_aurc_regret_to_oracle": mean([row["aurc_regret_to_oracle"] for row in policy_rows if row["aurc_regret_to_oracle"] is not None]),
        "harm_rate_nll": mean([1.0 if row["selected_delta_nll_vs_raw"] and row["selected_delta_nll_vs_raw"] > 0.0 else 0.0 for row in policy_rows if row["selected_delta_nll_vs_raw"] is not None]),
        "harm_rate_aurc": mean([1.0 if row["selected_delta_aurc_vs_raw"] and row["selected_delta_aurc_vs_raw"] > 0.0 else 0.0 for row in policy_rows if row["selected_delta_aurc_vs_raw"] is not None]),
        "harm_avoidance_rate": (len(avoided) / len(avoidable_harm_cases)) if avoidable_harm_cases else None,
    }


def evaluate_rule_on_cases(case_groups, rule, split_name):
    rows = []
    for case_key_value, group in sorted(case_groups.items()):
        raw_row = next((r for r in group if r["calibrator"] == "raw"), None)
        nonraw = [r for r in group if r["calibrator"] != "raw"]
        if raw_row is None:
            continue
        selected_action = choose_action_for_case(group, rule)
        selected_row = raw_row if selected_action == "raw" else next((r for r in nonraw if r["calibrator"] == selected_action), raw_row)
        oracle_nll = min([r["selected_test_nll"] for r in group if r["selected_test_nll"] is not None], default=None)
        oracle_aurc = min([r["selected_test_aurc"] for r in group if r["selected_test_aurc"] is not None], default=None)
        best_nonraw_delta_nll = min([r["delta_nll_test_vs_raw"] for r in nonraw if r["delta_nll_test_vs_raw"] is not None], default=None)
        rows.append(
            {
                "split": split_name,
                "dataset_slug": raw_row["dataset_slug"],
                "task_id": raw_row["task_id"],
                "model": raw_row["model"],
                "fraction": raw_row["fraction"],
                "resample": raw_row["resample"],
                "rule_name": rule["rule_name"],
                "rule_calibrator": rule["calibrator"],
                "selected_action": selected_action,
                "selected_delta_nll_vs_raw": selected_row["delta_nll_test_vs_raw"],
                "selected_delta_aurc_vs_raw": selected_row["delta_aurc_test_vs_raw"],
                "selected_test_nll": selected_row["selected_test_nll"],
                "selected_test_aurc": selected_row["selected_test_aurc"],
                "raw_test_nll": raw_row["selected_test_nll"],
                "raw_test_aurc": raw_row["selected_test_aurc"],
                "oracle_test_nll": oracle_nll,
                "oracle_test_aurc": oracle_aurc,
                "nll_regret_to_oracle": (selected_row["selected_test_nll"] - oracle_nll) if oracle_nll is not None and selected_row["selected_test_nll"] is not None else None,
                "aurc_regret_to_oracle": (selected_row["selected_test_aurc"] - oracle_aurc) if oracle_aurc is not None and selected_row["selected_test_aurc"] is not None else None,
                "best_nonraw_delta_nll": best_nonraw_delta_nll,
            }
        )
    return rows, summarize_policy(rows)


def attach_raw_rows(diagnostics):
    groups = defaultdict(list)
    by_case = defaultdict(list)
    for row in diagnostics:
        by_case[case_key(row)].append(row)
    for key, rows in by_case.items():
        exemplar = rows[0]
        raw = dict(exemplar)
        raw.update(
            {
                "calibrator": "raw",
                "fit_params_json": json.dumps({"name": "raw"}),
                "raw_cal_nll": exemplar["raw_cal_nll"],
                "raw_cal_aurc": exemplar["raw_cal_aurc"],
                "calibrated_cal_nll": exemplar["raw_cal_nll"],
                "calibrated_cal_aurc": exemplar["raw_cal_aurc"],
                "delta_nll_calibration": 0.0,
                "delta_aurc_calibration": 0.0,
                "delta_nll_test_vs_raw": 0.0,
                "delta_aurc_test_vs_raw": 0.0,
                "raw_test_nll": exemplar["raw_test_nll"],
                "raw_test_aurc": exemplar["raw_test_aurc"],
                "calibrated_test_nll": exemplar["raw_test_nll"],
                "calibrated_test_aurc": exemplar["raw_test_aurc"],
                "selected_test_nll": exemplar["raw_test_nll"],
                "selected_test_aurc": exemplar["raw_test_aurc"],
                "nll_help_on_test": False,
                "aurc_help_on_test": False,
                "harmed_test_nll": False,
                "harmed_test_aurc": False,
                "delta_nll_cal_observed": 0.0,
                "delta_nll_cal_boot_mean": 0.0,
                "delta_nll_cal_boot_std": 0.0,
                "delta_nll_cal_boot_ci_lower": 0.0,
                "delta_nll_cal_boot_ci_upper": 0.0,
                "delta_nll_cal_boot_p_improve": 0.0,
                "delta_nll_cal_boot_p_harm": 0.0,
                "confidence_spearman_raw_vs_cal": 1.0,
                "confidence_pearson_raw_vs_cal": 1.0,
                "mean_abs_conf_shift": 0.0,
                "median_abs_conf_shift": 0.0,
                "max_abs_conf_shift": 0.0,
                "mean_rank_distortion": 0.0,
                "median_rank_distortion": 0.0,
                "top1_prediction_change_rate": 0.0,
                "top10_confidence_jaccard": 1.0,
            }
        )
        groups[key].append(raw)
        for row in rows:
            row = dict(row)
            row["selected_test_nll"] = row["calibrated_test_nll"]
            row["selected_test_aurc"] = row["calibrated_test_aurc"]
            groups[key].append(row)
    return groups


def fit_rule_family(train_groups):
    nonraw_rows = [r for group in train_groups.values() for r in group if r["calibrator"] != "raw"]
    calibrators = sorted({r["calibrator"] for r in nonraw_rows})
    candidates = []
    for calibrator in calibrators:
        rows = [r for r in nonraw_rows if r["calibrator"] == calibrator]
        spc_vals = [r["samples_per_class_min"] for r in rows]
        ci_vals = [r["delta_nll_cal_boot_ci_upper"] for r in rows]
        corr_vals = [r["confidence_spearman_raw_vs_cal"] for r in rows]
        for spc in get_candidate_thresholds(spc_vals, 0.0):
            for ci_up in get_candidate_thresholds(ci_vals, 0.0):
                for corr in get_candidate_thresholds(corr_vals, 0.8):
                    candidates.append(
                        {
                            "rule_name": f"skip_{calibrator}_if_spc_lt_{round(spc, 4)}_or_ci_gt_{round(ci_up, 6)}_or_rank_lt_{round(corr, 4)}",
                            "calibrator": calibrator,
                            "min_samples_per_class": spc,
                            "max_ci_upper": ci_up,
                            "min_rank_corr": corr,
                        }
                    )
    if not candidates:
        return {"rule_name": "always_raw", "calibrator": "none", "min_samples_per_class": 10**9, "max_ci_upper": -10**9, "min_rank_corr": 2.0}
    best_rule = None
    best_score = None
    for rule in candidates:
        policy_rows, summary = evaluate_rule_on_cases(train_groups, rule, "train")
        score = (
            summary.get("mean_delta_nll_vs_raw") if summary.get("mean_delta_nll_vs_raw") is not None else float("inf"),
            summary.get("mean_nll_regret_to_oracle") if summary.get("mean_nll_regret_to_oracle") is not None else float("inf"),
            summary.get("harm_rate_nll") if summary.get("harm_rate_nll") is not None else float("inf"),
            summary.get("mean_delta_aurc_vs_raw") if summary.get("mean_delta_aurc_vs_raw") is not None else float("inf"),
        )
        if best_score is None or score < best_score:
            best_score = score
            best_rule = rule
    return best_rule


def evaluate_baselines(case_groups):
    by_action_rows = defaultdict(list)
    for _, group in sorted(case_groups.items()):
        by_cal = {r["calibrator"]: r for r in group}
        available = sorted(by_cal)
        oracle_nll = min([r["selected_test_nll"] for r in group if r["selected_test_nll"] is not None], default=None)
        oracle_aurc = min([r["selected_test_aurc"] for r in group if r["selected_test_aurc"] is not None], default=None)
        best_nonraw_delta_nll = min([r["delta_nll_test_vs_raw"] for r in group if r["calibrator"] != "raw" and r["delta_nll_test_vs_raw"] is not None], default=None)
        for action in available:
            selected = by_cal[action]
            by_action_rows[action].append(
                {
                    "selected_action": action,
                    "selected_delta_nll_vs_raw": selected["delta_nll_test_vs_raw"],
                    "selected_delta_aurc_vs_raw": selected["delta_aurc_test_vs_raw"],
                    "selected_test_nll": selected["selected_test_nll"],
                    "selected_test_aurc": selected["selected_test_aurc"],
                    "nll_regret_to_oracle": (selected["selected_test_nll"] - oracle_nll) if oracle_nll is not None else None,
                    "aurc_regret_to_oracle": (selected["selected_test_aurc"] - oracle_aurc) if oracle_aurc is not None else None,
                    "best_nonraw_delta_nll": best_nonraw_delta_nll,
                }
            )
    summaries = {}
    for action, rows in sorted(by_action_rows.items()):
        summaries[f"always_{action}"] = summarize_policy(rows)
    return summaries


def detect_research_seed(policy_summary, baseline_summaries, evidence_paths):
    if not policy_summary:
        return None
    always_temp = baseline_summaries.get("always_temperature_scaling")
    always_dir = baseline_summaries.get("always_dirichlet_calibration")
    candidates = [x for x in (always_temp, always_dir) if x]
    if not candidates:
        return None
    best_always = min(candidates, key=lambda x: x.get("mean_delta_nll_vs_raw", float("inf")))
    if (
        policy_summary.get("mean_delta_nll_vs_raw") is not None
        and best_always.get("mean_delta_nll_vs_raw") is not None
        and policy_summary["mean_delta_nll_vs_raw"] < best_always["mean_delta_nll_vs_raw"] - 0.01
        and policy_summary.get("harm_avoidance_rate") is not None
        and policy_summary["harm_avoidance_rate"] >= 0.6
    ):
        return {
            "title": "Simple skip rules outperform unconditional calibration on held-out tasks",
            "summary": "A transparent skip policy keyed to calibration-set sample support, bootstrap uncertainty, and confidence-rank preservation beats fixed always-calibrate baselines while avoiding a substantial share of harmful calibration cases.",
            "seed_type": "broken_assumption",
            "trigger": {
                "policy_mean_delta_nll_vs_raw": policy_summary.get("mean_delta_nll_vs_raw"),
                "best_always_calibrate_mean_delta_nll_vs_raw": best_always.get("mean_delta_nll_vs_raw"),
                "policy_harm_avoidance_rate": policy_summary.get("harm_avoidance_rate"),
            },
            "follow_up_questions": [
                "Can the same rule family transfer across new calibrator classes or new model families?",
                "Does rank-distortion thresholding mainly protect AURC or also improve NLL robustness?",
                "Would a task-level meta-policy reduce variance further than a single global rule family?",
            ],
            "tags": ["calibration", "skip-policy", "negative-transfer", "diagnostics"],
            "confidence": 0.71,
            "evidence_paths": evidence_paths,
        }
    return None


def main():
    started_at = utc_now()
    paths = infer_paths()
    task_root = paths["task_root"]
    errors = []

    for required in ("manifest", "sweep_csv", "oracle_csv", "predictions_root", "split_cases_root"):
        if not paths[required].exists():
            raise FileNotFoundError(f"missing required input: {paths[required]}")

    safe_print(f"[{utc_now()}] starting calibration diagnostics and rule-based skip policy")
    diagnostics, diag_errors = build_diagnostic_rows(paths)
    errors.extend(diag_errors)
    safe_print(f"[{utc_now()}] built {len(diagnostics)} diagnostic rows")

    diagnostic_csv = task_root / "diagnostic_feature_table.csv"
    write_csv(diagnostic_csv, diagnostics)

    case_groups = attach_raw_rows(diagnostics)
    heldout_policy_rows = []
    heldout_rules = []
    grouped_by_task = defaultdict(dict)
    for key, group in case_groups.items():
        grouped_by_task[group[0]["task_id"]][key] = group

    for heldout_task_id in sorted(grouped_by_task):
        train_groups = {}
        test_groups = grouped_by_task[heldout_task_id]
        for task_id, groups in grouped_by_task.items():
            if task_id == heldout_task_id:
                continue
            train_groups.update(groups)
        rule = fit_rule_family(train_groups)
        heldout_rules.append({"heldout_task_id": heldout_task_id, **rule})
        test_rows, _summary = evaluate_rule_on_cases(test_groups, rule, "heldout")
        for row in test_rows:
            row["heldout_task_id"] = heldout_task_id
            heldout_policy_rows.append(row)
        safe_print(f"[{utc_now()}] held-out task {heldout_task_id}: rule={rule['rule_name']}")

    policy_csv = task_root / "policy_predictions.csv"
    write_csv(policy_csv, heldout_policy_rows)
    rules_csv = task_root / "selected_rules_by_holdout_task.csv"
    write_csv(rules_csv, heldout_rules)

    baseline_summaries = evaluate_baselines(case_groups)
    policy_summary = summarize_policy(heldout_policy_rows)

    policy_eval_rows = []
    policy_eval_rows.append({"policy_name": "rule_based_skip", **policy_summary})
    for name, summary in sorted(baseline_summaries.items()):
        policy_eval_rows.append({"policy_name": name, **summary})
    oracle_rows = []
    for _, group in sorted(case_groups.items()):
        oracle_nll = min([r["selected_test_nll"] for r in group if r["selected_test_nll"] is not None], default=None)
        oracle_aurc = min([r["selected_test_aurc"] for r in group if r["selected_test_aurc"] is not None], default=None)
        raw = next((r for r in group if r["calibrator"] == "raw"), None)
        best_nonraw_delta_nll = min([r["delta_nll_test_vs_raw"] for r in group if r["calibrator"] != "raw" and r["delta_nll_test_vs_raw"] is not None], default=None)
        oracle_rows.append(
            {
                "selected_action": "oracle",
                "selected_delta_nll_vs_raw": (oracle_nll - raw["selected_test_nll"]) if raw and oracle_nll is not None else None,
                "selected_delta_aurc_vs_raw": (oracle_aurc - raw["selected_test_aurc"]) if raw and oracle_aurc is not None else None,
                "selected_test_nll": oracle_nll,
                "selected_test_aurc": oracle_aurc,
                "nll_regret_to_oracle": 0.0 if oracle_nll is not None else None,
                "aurc_regret_to_oracle": 0.0 if oracle_aurc is not None else None,
                "best_nonraw_delta_nll": best_nonraw_delta_nll,
            }
        )
    policy_eval_rows.append({"policy_name": "oracle", **summarize_policy(oracle_rows)})
    policy_eval_csv = task_root / "policy_evaluation.csv"
    write_csv(policy_eval_csv, policy_eval_rows)

    evidence_paths = [str(diagnostic_csv.name), str(policy_csv.name), str(policy_eval_csv.name)]
    research_seed = detect_research_seed(policy_summary, baseline_summaries, evidence_paths)
    if research_seed is not None:
        write_json(task_root / "research_seed.json", research_seed)

    results = {
        "generated_at": utc_now(),
        "started_at": started_at,
        "project_root": str(paths["exp_root"]),
        "task_root": str(task_root),
        "inputs": {
            "manifest": str(paths["manifest"]),
            "task01_results": str(paths["task01_results"]),
            "predictions_root": str(paths["predictions_root"]),
            "split_cases_root": str(paths["split_cases_root"]),
            "task03_results_csv": str(paths["sweep_csv"]),
            "task03_oracle_csv": str(paths["oracle_csv"]),
        },
        "artifacts": {
            "diagnostic_feature_table": diagnostic_csv.name,
            "policy_predictions": policy_csv.name,
            "selected_rules_by_holdout_task": rules_csv.name,
            "policy_evaluation": policy_eval_csv.name,
        },
        "summary": {
            "n_diagnostic_rows": len(diagnostics),
            "n_policy_cases": len(heldout_policy_rows),
            "n_holdout_tasks": len(heldout_rules),
            "diagnostic_columns": sorted(diagnostics[0].keys()) if diagnostics else [],
            "policy_metrics": policy_summary,
            "baselines": baseline_summaries,
        },
        "selected_rules_by_holdout_task": heldout_rules,
        "errors": errors,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    write_json(task_root / "results.json", results)
    safe_print(json.dumps(results["summary"], indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        payload = {
            "generated_at": utc_now(),
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", payload)
        except Exception:
            pass
        safe_print(payload["error"])
        raise