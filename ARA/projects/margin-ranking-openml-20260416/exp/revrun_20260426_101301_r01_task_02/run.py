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
import gzip
import json
import math
import struct
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from statistics import mean


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK02_ROOT = EXP_ROOT / "task_02"
TASK03_ROOT = EXP_ROOT / "task_03"
TASK04_ROOT = EXP_ROOT / "task_04"
TASK01_ROOT = EXP_ROOT / "task_01"
TASK06_ROOT = EXP_ROOT / "task_06"


def read_csv(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        json.dump(obj, f, indent=2, sort_keys=True)


def to_float(x):
    if x is None or x == "":
        return None
    if isinstance(x, bool):
        return float(x)
    return float(x)


def npy_load(fp):
    magic = fp.read(6)
    if magic != b"\x93NUMPY":
        raise ValueError("not a npy file")
    major = fp.read(1)[0]
    minor = fp.read(1)[0]
    if major == 1:
        header_len = struct.unpack("<H", fp.read(2))[0]
    elif major in (2, 3):
        header_len = struct.unpack("<I", fp.read(4))[0]
    else:
        raise ValueError(f"unsupported npy version {major}.{minor}")
    header = fp.read(header_len).decode("latin1").strip()
    header_dict = eval(header, {"__builtins__": {}})
    shape = header_dict["shape"]
    fortran = header_dict["fortran_order"]
    descr = header_dict["descr"]
    if fortran:
        raise ValueError("fortran order arrays are not supported")
    endian = descr[0]
    if len(descr) < 2:
        raise ValueError(f"unsupported dtype {descr}")
    kind = descr[1]
    size = descr[2:]
    if endian not in ("<", "|", "=", ">"):
        raise ValueError(f"unsupported endian {endian}")
    if kind == "i":
        sizes = {"1": "b", "2": "h", "4": "i", "8": "q"}
    elif kind == "u":
        sizes = {"1": "B", "2": "H", "4": "I", "8": "Q"}
    elif kind == "f":
        sizes = {"4": "f", "8": "d"}
    elif kind == "b":
        sizes = {"1": "?"}
    else:
        raise ValueError(f"unsupported dtype {descr}")
    if size not in sizes:
        raise ValueError(f"unsupported dtype size {descr}")
    count = 1
    for dim in shape:
        count *= dim
    fmt = ("<" if endian in ("<", "=") else ">") + sizes[size] * count
    data = fp.read(struct.calcsize(fmt))
    values = struct.unpack(fmt, data)
    if len(shape) == 0:
        return values[0]
    if len(shape) == 1:
        return list(values)
    out = list(values)
    step = 1
    for dim in shape[1:]:
        step *= dim
    result = []
    row_size = step
    if len(shape) == 2:
        for i in range(shape[0]):
            result.append(out[i * row_size : (i + 1) * row_size])
        return result
    return values


def load_npz(path):
    arrays = {}
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            try:
                with zf.open(name) as fp:
                    arrays[name[:-4]] = npy_load(fp)
            except Exception:
                continue
    return arrays


def softmax_row(logits):
    mx = max(logits)
    exps = [math.exp(x - mx) for x in logits]
    s = sum(exps)
    return [e / s for e in exps]


def derive_scores(probabilities, raw_scores):
    msp = []
    margin = []
    entropy = []
    energy = []
    for probs, logits in zip(probabilities, raw_scores):
        if probs is None:
            probs = softmax_row(logits)
        p_sorted = sorted(probs, reverse=True)
        p1 = p_sorted[0]
        p2 = p_sorted[1] if len(p_sorted) > 1 else 0.0
        msp.append(p1)
        margin.append(p1 - p2)
        ent = 0.0
        for p in probs:
            if p > 0:
                ent -= p * math.log(p)
        entropy.append(ent)
        mx = max(logits)
        energy.append(-(mx + math.log(sum(math.exp(x - mx) for x in logits))))
    return {
        "temperature_scaled_max_softmax": msp,
        "raw_top2_margin": margin,
        "predictive_entropy": [-x for x in entropy],
        "energy_score": [-x for x in energy],
    }


def auc_roc(labels, scores):
    pairs = sorted(zip(scores, labels), key=lambda x: x[0], reverse=True)
    pos = sum(labels)
    neg = len(labels) - pos
    if pos == 0 or neg == 0:
        return 0.5
    tp = fp = prev_tpr = prev_fpr = auc = 0.0
    for _, y in pairs:
        if y:
            tp += 1
        else:
            fp += 1
        tpr = tp / pos
        fpr = fp / neg
        auc += (fpr - prev_fpr) * (tpr + prev_tpr) / 2.0
        prev_tpr, prev_fpr = tpr, fpr
    return 1.0 - auc


def brier_score(labels, scores):
    return sum((s - y) ** 2 for s, y in zip(scores, labels)) / len(labels)


def log_loss(labels, scores):
    eps = 1e-15
    total = 0.0
    for y, s in zip(labels, scores):
        s = min(max(s, eps), 1 - eps)
        total += -(y * math.log(s) + (1 - y) * math.log(1 - s))
    return total / len(labels)


def selective_curve(labels, scores, coverages=(0.10, 0.25, 0.50, 0.75, 0.90, 1.00)):
    n = len(labels)
    order = sorted(range(n), key=lambda i: scores[i], reverse=True)
    out = {}
    for cov in coverages:
        k = max(1, min(n, int(round(cov * n))))
        sel = order[:k]
        correct = sum(labels[i] for i in sel)
        acc = correct / k
        risk = 1.0 - acc
        thr = scores[sel[-1]]
        out[cov] = {"coverage": k / n, "accuracy": acc, "risk": risk, "threshold": thr}
    return out


def aurc(labels, scores):
    n = len(labels)
    order = sorted(range(n), key=lambda i: scores[i], reverse=True)
    cum_err = 0
    area = 0.0
    for i, idx in enumerate(order, start=1):
        cum_err += 0 if labels[idx] else 1
        risk = cum_err / i
        area += risk / n
    return area


def spearman_simple(x, y):
    def rank(vals):
        order = sorted(range(len(vals)), key=lambda i: vals[i])
        r = [0.0] * len(vals)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
                j += 1
            avg = (i + j + 2) / 2.0
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    rx = rank(x)
    ry = rank(y)
    n = len(x)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    denx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    deny = math.sqrt(sum((b - my) ** 2 for b in ry))
    return num / (denx * deny) if denx and deny else 0.0


@dataclass
class Artifact:
    dataset_slug: str
    model_family: str
    seed: str
    split: str
    path: Path


def discover_artifacts():
    artifacts = []
    for root in [TASK03_ROOT / "artifacts", TASK02_ROOT / "artifacts"]:
        if not root.exists():
            continue
        for p in root.rglob("test_predictions.npz"):
            parts = p.relative_to(root).parts
            if len(parts) >= 3:
                if root == TASK03_ROOT / "artifacts":
                    dataset_slug, model_family, seed_dir = parts[:3]
                    seed = seed_dir.replace("seed_", "")
                else:
                    dataset_slug, seed_dir = parts[:2]
                    model_family = "unknown"
                    seed = seed_dir.replace("seed_", "")
                artifacts.append(Artifact(dataset_slug, model_family, seed, "test", p))
    return artifacts


def find_predictions(dataset_slug, model_family, seed, split):
    candidates = []
    if model_family != "unknown":
        candidates.append(TASK03_ROOT / "artifacts" / dataset_slug / model_family / f"seed_{seed}" / f"{split}_predictions.npz")
    candidates.append(TASK02_ROOT / "artifacts" / dataset_slug / f"seed_{seed}" / f"{split}_predictions.npz")
    for p in candidates:
        if p.exists():
            return p
    return None


def find_score_files(dataset_slug, model_family, seed, split):
    candidates = [
        TASK04_ROOT / "outputs" / dataset_slug / model_family / f"seed_{seed}" / f"{split}_scores.csv.gz",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def load_scores_csv(path):
    rows = []
    with gzip.open(path, "rt", newline="") as f:
        for row in csv.DictReader(f):
            rows.append(row)
    return rows


def get_method_rows(rows, method_id):
    return [r for r in rows if r.get("method_id") == method_id]


def build_metric_row(dataset_slug, model_family, seed, method_id, split, labels, scores, probs, raw_scores):
    label_binary = [1 if y == 1 or y is True else int(bool(y)) for y in labels]
    ranking_scores = scores
    accept_scores = scores
    full_acc = sum(label_binary) / len(label_binary) if label_binary else 0.0
    curve = selective_curve(label_binary, ranking_scores)
    aurc_v = aurc(label_binary, ranking_scores)
    eaurc_v = aurc_v - (1.0 - full_acc)
    auroc_v = auc_roc(label_binary, ranking_scores) if len(set(label_binary)) > 1 else 0.5
    brier_v = brier_score(label_binary, accept_scores)
    logloss_v = log_loss(label_binary, accept_scores)
    return {
        "dataset_slug": dataset_slug,
        "model_family": model_family,
        "seed": seed,
        "split": split,
        "method_id": method_id,
        "n_examples": len(label_binary),
        "accuracy_full": full_acc,
        "auroc": auroc_v,
        "brier": brier_v,
        "log_loss": logloss_v,
        "aurc": aurc_v,
        "eaurc": eaurc_v,
        "mean_acceptance": mean(accept_scores) if accept_scores else 0.0,
        "spearman_acceptance_correct": spearman_simple(ranking_scores, label_binary) if len(label_binary) > 1 else 0.0,
        **{f"coverage_{k:.2f}": curve[k]["coverage"] for k in curve},
        **{f"accuracy_at_cov_{k:.2f}": curve[k]["accuracy"] for k in curve},
        **{f"risk_at_cov_{k:.2f}": curve[k]["risk"] for k in curve},
        **{f"threshold_at_cov_{k:.2f}": curve[k]["threshold"] for k in curve},
    }


def pick_first(mapping, keys):
    for k in keys:
        if k in mapping:
            return mapping[k]
    return None


def main():
    safe_print("Scanning artifacts")
    score_manifest = []
    for p in sorted((TASK04_ROOT / "outputs").rglob("test_scores.csv.gz")):
        parts = p.relative_to(TASK04_ROOT / "outputs").parts
        if len(parts) >= 4:
            dataset_slug, model_family, seed_dir, fname = parts[:4]
            seed = seed_dir.replace("seed_", "")
            score_manifest.append((dataset_slug, model_family, seed))
    pairs = sorted(set(score_manifest))
    safe_print(f"Found {len(pairs)} dataset/model/seed pairs")

    all_rows = []
    rankings = []
    gains = []
    seed_notes = []
    coverage_points = ["0.10", "0.25", "0.50", "0.75", "0.90", "1.00"]
    methods = ["temperature_scaled_max_softmax", "raw_top2_margin", "predictive_entropy", "energy_score"]

    for dataset_slug, model_family, seed in pairs:
        test_path = find_predictions(dataset_slug, model_family, seed, "test")
        val_path = find_predictions(dataset_slug, model_family, seed, "validation")
        if not test_path or not val_path:
            continue
        test_npz = load_npz(test_path)
        val_npz = load_npz(val_path)
        test_probs = pick_first(test_npz, ["probabilities"])
        test_raw = pick_first(test_npz, ["raw_scores", "logits"])
        val_probs = pick_first(val_npz, ["probabilities"])
        val_raw = pick_first(val_npz, ["raw_scores", "logits"])
        if test_probs is None or test_raw is None or val_probs is None or val_raw is None:
            continue
        test_scores = derive_scores(test_probs, test_raw)
        val_scores = derive_scores(val_probs, val_raw)
        test_labels = pick_first(test_npz, ["y_true", "labels"])
        val_labels = pick_first(val_npz, ["y_true", "labels"])
        if test_labels is None or val_labels is None:
            continue

        score_rows = {}
        for method in methods:
            score_rows[method] = build_metric_row(dataset_slug, model_family, seed, method, "test", test_labels, test_scores[method], test_probs, test_raw)
            all_rows.append(score_rows[method])

        baseline = score_rows["temperature_scaled_max_softmax"]
        for method in methods[1:]:
            row = score_rows[method]
            gains.append({
                "dataset_slug": dataset_slug,
                "model_family": model_family,
                "seed": seed,
                "method_id": method,
                "delta_aurc_vs_temperature_scaled_max_softmax": row["aurc"] - baseline["aurc"],
                "delta_eaurc_vs_temperature_scaled_max_softmax": row["eaurc"] - baseline["eaurc"],
                "delta_auroc_vs_temperature_scaled_max_softmax": row["auroc"] - baseline["auroc"],
                "delta_brier_vs_temperature_scaled_max_softmax": row["brier"] - baseline["brier"],
                "delta_log_loss_vs_temperature_scaled_max_softmax": row["log_loss"] - baseline["log_loss"],
                "delta_accuracy_full_vs_temperature_scaled_max_softmax": row["accuracy_full"] - baseline["accuracy_full"],
            })

        for method in methods:
            rankings.append({
                "dataset_slug": dataset_slug,
                "model_family": model_family,
                "seed": seed,
                "split": "test",
                "method_id": method,
                "aurc": score_rows[method]["aurc"],
                "eaurc": score_rows[method]["eaurc"],
                "auroc": score_rows[method]["auroc"],
                "accuracy_full": score_rows[method]["accuracy_full"],
                "mean_acceptance": score_rows[method]["mean_acceptance"],
            })

        if score_rows["raw_top2_margin"]["aurc"] > score_rows["temperature_scaled_max_softmax"]["aurc"]:
            seed_notes.append({
                "title": "Top-2 margin underperforms temperature-scaled MSP on a held-out pair",
                "summary": f"{dataset_slug} / {model_family} / seed {seed}: top-2 margin AURC={score_rows['raw_top2_margin']['aurc']:.6f} vs MSP AURC={baseline['aurc']:.6f}.",
                "seed_type": "performance_reversal",
                "trigger": "paired_aurc_loss",
                "follow_up_questions": [
                    "Does the reversal persist on the validation split and across other seeds?",
                    "Is the reversal concentrated in class-imbalance or low-margin examples?",
                ],
                "tags": ["abstention", "top2_margin", "msp", "reversal"],
                "confidence": 0.75,
                "evidence_paths": [str(test_path), str(val_path)],
            })

    if not all_rows:
        raise RuntimeError("No comparable prediction artifacts were found")

    fieldnames = sorted({k for row in all_rows for k in row.keys()})
    write_csv(ROOT / "baseline_comparison_ext.csv", all_rows, fieldnames)
    write_csv(ROOT / "per_dataset_method_rankings.csv", rankings, sorted({k for row in rankings for k in row.keys()}))
    write_json(ROOT / "baseline_gain_summary.json", {"paired_deltas": gains})

    summary = {
        "n_rows": len(all_rows),
        "n_pairs": len(set((r["dataset_slug"], r["model_family"], r["seed"]) for r in all_rows)),
        "methods": methods,
        "coverage_points": coverage_points,
        "mean_aurc_by_method": {m: mean([r["aurc"] for r in all_rows if r["method_id"] == m]) for m in methods},
        "mean_delta_aurc_vs_msp_by_method": {m: mean([g["delta_aurc_vs_temperature_scaled_max_softmax"] for g in gains if g["method_id"] == m]) for m in methods[1:]},
    }
    if seed_notes:
        summary["research_seeds"] = seed_notes
        write_json(ROOT / "research_seeds.json", seed_notes)
    write_json(ROOT / "results.json", summary)
    safe_print("Wrote outputs")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        safe_print(f"ERROR: {exc}")
        raise