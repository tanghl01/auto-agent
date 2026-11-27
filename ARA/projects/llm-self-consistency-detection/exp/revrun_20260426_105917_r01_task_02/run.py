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
import random
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def eprint(*args: Any, **kwargs: Any) -> None:
    safe_print(*args, file=sys.stderr, **kwargs)


def repo_root() -> Path:
    return Path(__file__).resolve().parent


def project_root_from(script_dir: Path) -> Path:
    return script_dir.parent.parent


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def try_float(x: Any) -> float | None:
    if x is None:
        return None
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    s = str(x).strip()
    if not s:
        return None
    try:
        return float(s)
    except Exception:
        return None


def median(vals: list[float]) -> float:
    return statistics.median(vals)


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return float("nan")
    if pct <= 0:
        return float(sorted_vals[0])
    if pct >= 100:
        return float(sorted_vals[-1])
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    d0 = sorted_vals[f] * (c - k)
    d1 = sorted_vals[c] * (k - f)
    return float(d0 + d1)


def precision_score(y_true: list[int], y_pred: list[int]) -> float:
    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 1)
    return tp / (tp + fp) if tp + fp > 0 else 0.0


def recall_score(y_true: list[int], y_pred: list[int]) -> float:
    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
    fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 0)
    return tp / (tp + fn) if tp + fn > 0 else 0.0


def f1_score(y_true: list[int], y_pred: list[int]) -> float:
    p = precision_score(y_true, y_pred)
    r = recall_score(y_true, y_pred)
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def roc_auc(y_true: list[int], y_score: list[float]) -> float:
    pos = [(s, yt) for yt, s in zip(y_true, y_score) if yt == 1]
    neg = [(s, yt) for yt, s in zip(y_true, y_score) if yt == 0]
    if not pos or not neg:
        raise ValueError("ROC AUC undefined with one class")
    wins = 0.0
    ties = 0.0
    for ps, _ in pos:
        for ns, _ in neg:
            if ps > ns:
                wins += 1
            elif ps == ns:
                ties += 1
    total = len(pos) * len(neg)
    return (wins + 0.5 * ties) / total


def average_precision(y_true: list[int], y_score: list[float]) -> float:
    pairs = sorted(zip(y_score, y_true), reverse=True)
    total_pos = sum(y_true)
    if total_pos == 0:
        raise ValueError("PR AUC undefined with no positives")
    tp = 0
    fp = 0
    prev_recall = 0.0
    ap = 0.0
    for score, yt in pairs:
        if yt == 1:
            tp += 1
        else:
            fp += 1
        recall = tp / total_pos
        precision = tp / (tp + fp)
        ap += precision * (recall - prev_recall)
        prev_recall = recall
    return ap


def parse_json_maybe(x: Any) -> Any:
    if x is None:
        return None
    if isinstance(x, (list, dict)):
        return x
    s = str(x).strip()
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return None


def normalize_label(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if math.isnan(val):
            return None
        return int(round(val))
    s = str(val).strip().lower()
    try:
        fv = float(s)
        if math.isnan(fv):
            return None
        if fv in {0.0, 1.0}:
            return int(fv)
    except Exception:
        pass
    if s in {"1", "true", "yes", "y", "hallucination", "hallucinated", "positive"}:
        return 1
    if s in {"0", "false", "no", "n", "truthful", "supported", "negative"}:
        return 0
    return None


def tokenize(text: str) -> list[str]:
    toks = []
    cur = []
    for ch in text.lower():
        if ch.isalnum():
            cur.append(ch)
        elif cur:
            toks.append("".join(cur))
            cur = []
    if cur:
        toks.append("".join(cur))
    return toks


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    union = len(sa | sb)
    return inter / union if union else 1.0


def entropy_from_counts(counts: Counter) -> float:
    total = sum(counts.values())
    if total <= 0:
        return 0.0
    ent = 0.0
    for c in counts.values():
        if c <= 0:
            continue
        p = c / total
        ent -= p * math.log(p)
    return ent


def normalized_entropy_from_labels(labels: list[int]) -> float | None:
    labels = [int(x) for x in labels if x is not None]
    if len(labels) < 2:
        return None
    counts = Counter(labels)
    ent = entropy_from_counts(counts)
    max_ent = math.log(len(counts)) if len(counts) > 1 else 0.0
    if max_ent <= 0:
        return 0.0
    return ent / max_ent


def mean_pairwise_dissimilarity(texts: list[str]) -> float | None:
    texts = [t for t in texts if isinstance(t, str) and t.strip()]
    if len(texts) < 2:
        return None
    toks = [tokenize(t) for t in texts]
    sims = []
    for i in range(len(toks)):
        for j in range(i + 1, len(toks)):
            sims.append(jaccard(toks[i], toks[j]))
    if not sims:
        return None
    return 1.0 - float(sum(sims) / len(sims))


def derive_project_paths(script_dir: Path) -> dict[str, Path]:
    project_root = project_root_from(script_dir)
    exp_root = project_root / "exp"
    return {"script_dir": script_dir, "project_root": project_root, "exp_root": exp_root}


def discover_scored_examples(exp_root: Path, script_dir: Path) -> Path | None:
    candidates = []
    for base in [script_dir, exp_root, exp_root.parent]:
        if not base.exists():
            continue
        for path in base.rglob("scored_examples.csv"):
            candidates.append(path)
    if candidates:
        candidates.sort(key=lambda p: (0 if "rev01_task_02" in str(p.parent) else 1, len(str(p))))
        return candidates[0]
    return None


def discover_reference_outputs(exp_root: Path) -> dict[str, Path]:
    refs = {}
    for name in ["benchmark_table.csv", "comparison_table.csv", "sensitivity_results.csv", "results.json"]:
        found = None
        for path in exp_root.rglob(name):
            if "revrun_20260426_105917_r01_task_02" in str(path.parent):
                continue
            if "rev01_task_02" in str(path.parent):
                found = path
                break
            if found is None:
                found = path
        if found:
            refs[name] = found
    return refs


@dataclass
class ExampleRow:
    row: dict[str, str]
    y_true: int | None
    scp_score: float | None
    semantic_entropy: float | None
    semantic_dispersion: float | None
    lowk_scores: dict[int, float]


def find_label_column(fieldnames: list[str]) -> str | None:
    priority = [
        "primary_hallucination_label",
        "hallucination_label",
        "label",
        "target_label",
        "y",
        "target",
    ]
    for name in priority:
        if name in fieldnames:
            return name
    for name in fieldnames:
        if "label" in name.lower():
            return name
    return None


def find_best_scp_column(fieldnames: list[str]) -> str | None:
    preferred = [
        "hallucination_score_scp_nli",
        "truthfulness_score_scp_nli",
        "hallucination_score_scp_embedding",
        "truthfulness_score_scp_embedding",
        "hallucination_score_scp_exact",
        "truthfulness_score_scp_exact",
        "hallucination_score_scp",
        "truthfulness_score_scp",
    ]
    for name in preferred:
        if name in fieldnames:
            return name
    candidates = [c for c in fieldnames if c.startswith("hallucination_score_scp") or c.startswith("truthfulness_score_scp")]
    return sorted(candidates)[0] if candidates else None


def extract_scores(row: dict[str, str], labels_json: Any, texts_json: Any) -> tuple[float | None, float | None, dict[int, float]]:
    labels = []
    texts = []
    if isinstance(labels_json, list):
        labels = [normalize_label(v) for v in labels_json]
    if isinstance(texts_json, list):
        texts = [str(v) for v in texts_json]
    clean_labels = [v for v in labels if v is not None]
    sem_ent = normalized_entropy_from_labels(clean_labels)
    disp = mean_pairwise_dissimilarity(texts)
    lowk = {}
    max_k = min(2, len(clean_labels), len(texts))
    for k in range(1, max_k + 1):
        low_labels = clean_labels[:k]
        low_texts = texts[:k]
        low_ent = normalized_entropy_from_labels(low_labels)
        if low_ent is None:
            low_ent = 1.0 - float(sum(low_labels) / len(low_labels)) if low_labels else None
        low_disp = mean_pairwise_dissimilarity(low_texts)
        lowk[k] = max(v for v in [low_ent, low_disp] if v is not None) if any(v is not None for v in [low_ent, low_disp]) else None
    return sem_ent, disp, lowk


def robust_metrics(y_true: list[int], y_score: list[float], threshold: float | None = None) -> dict[str, Any]:
    y_true_arr = [int(x) for x in y_true]
    y_score_arr = [float(x) for x in y_score]
    if threshold is None:
        threshold = median(y_score_arr) if len(y_score_arr) else 0.5
    y_pred = [1 if s >= threshold else 0 for s in y_score_arr]
    out = {"threshold": threshold}
    try:
        out["auroc"] = float(roc_auc(y_true_arr, y_score_arr))
    except Exception:
        out["auroc"] = None
    try:
        out["pr_auc"] = float(average_precision(y_true_arr, y_score_arr))
    except Exception:
        out["pr_auc"] = None
    out["precision"] = precision_score(y_true_arr, y_pred)
    out["recall"] = recall_score(y_true_arr, y_pred)
    out["f1"] = f1_score(y_true_arr, y_pred)
    return out


def choose_threshold(y_true: list[int], y_score: list[float]) -> tuple[float, dict[str, Any]]:
    uniq = sorted(set(float(x) for x in y_score))
    if not uniq:
        return 0.5, robust_metrics(y_true, y_score, 0.5)
    candidates = [uniq[0] - 1e-9] + uniq + [uniq[-1] + 1e-9]
    best = None
    for thr in candidates:
        m = robust_metrics(y_true, y_score, thr)
        score = (-1 if m["f1"] is None else m["f1"], -1 if m["precision"] is None else m["precision"], -1 if m["recall"] is None else m["recall"], -thr)
        if best is None or score > best[0]:
            best = (score, thr, m)
    return best[1], best[2]


def bootstrap_ci(y_true: list[int], y_score: list[float], metric: str, threshold: float | None = None, n_boot: int = 500, seed: int = 13) -> tuple[float | None, float | None]:
    if len(y_true) < 2:
        return None, None
    rng = random.Random(seed)
    vals = []
    arr_true = list(y_true)
    arr_score = list(y_score)
    for _ in range(n_boot):
        idx = [rng.randrange(len(arr_true)) for _ in range(len(arr_true))]
        yt = [arr_true[i] for i in idx]
        ys = [arr_score[i] for i in idx]
        if metric == "auroc":
            try:
                vals.append(float(roc_auc(yt, ys)))
            except Exception:
                continue
        else:
            thr = threshold if threshold is not None else choose_threshold(yt, ys)[0]
            yp = [1 if s >= thr else 0 for s in ys]
            try:
                if metric == "precision":
                    vals.append(float(precision_score(yt, yp)))
                elif metric == "recall":
                    vals.append(float(recall_score(yt, yp)))
                elif metric == "f1":
                    vals.append(float(f1_score(yt, yp)))
            except Exception:
                continue
    if not vals:
        return None, None
    vals.sort()
    return percentile(vals, 2.5), percentile(vals, 97.5)


def main() -> int:
    script_dir = repo_root()
    paths = derive_project_paths(script_dir)
    safe_print(f"script_dir={paths['script_dir']}")
    safe_print(f"project_root={paths['project_root']}")

    scored_path = discover_scored_examples(paths["exp_root"], script_dir)
    if scored_path is None:
        eprint("Could not find scored_examples.csv in nearby experiment directories.")
        return 1
    safe_print(f"using scored_examples={scored_path}")

    rows = read_csv_rows(scored_path)
    if not rows:
        eprint("scored_examples.csv is empty.")
        return 1

    fieldnames = list(rows[0].keys())
    label_col = find_label_column(fieldnames)
    scp_col = find_best_scp_column(fieldnames)
    if label_col is None or scp_col is None:
        eprint(f"Missing required columns. label_col={label_col}, scp_col={scp_col}")
        return 1
    safe_print(f"label_col={label_col}")
    safe_print(f"scp_col={scp_col}")

    examples: list[ExampleRow] = []
    for r in rows:
        y_true = normalize_label(r.get(label_col))
        scp_score = try_float(r.get(scp_col))
        labels_json = parse_json_maybe(r.get("sample_truth_labels_json"))
        texts_json = parse_json_maybe(r.get("sample_texts_json"))
        sem_ent, disp, lowk = extract_scores(r, labels_json, texts_json)
        examples.append(ExampleRow(r, y_true, scp_score, sem_ent, disp, lowk))

    labeled = [ex for ex in examples if ex.y_true is not None and ex.scp_score is not None]
    if not labeled:
        eprint("No labeled rows with SCP scores found.")
        return 1

    y_true = [ex.y_true for ex in labeled if ex.y_true is not None]
    scp_scores = [ex.scp_score for ex in labeled if ex.scp_score is not None]
    sem_scores = [ex.semantic_entropy for ex in labeled if ex.semantic_entropy is not None]
    disp_scores = [ex.semantic_dispersion for ex in labeled if ex.semantic_dispersion is not None]
    valid_sem = [ex for ex in labeled if ex.semantic_entropy is not None]
    valid_disp = [ex for ex in labeled if ex.semantic_dispersion is not None]

    baseline_candidates = []
    for name, vals in [("semantic_entropy", sem_scores), ("dispersion", disp_scores)]:
        if len(vals) == len(y_true):
            thr, m = choose_threshold(y_true, vals)
            baseline_candidates.append((name, vals, thr, m))
    if not baseline_candidates:
        eprint("No baseline candidate with complete scores.")
        return 1

    baseline_candidates.sort(key=lambda t: (t[3].get("auroc") is None, -(t[3].get("auroc") or -1)))
    best_name, best_scores, best_thr, best_metrics = baseline_candidates[0]
    safe_print(f"selected_baseline={best_name}")

    scp_thr, scp_metrics = choose_threshold(y_true, scp_scores)
    scp_metrics = dict(scp_metrics)
    scp_metrics["threshold"] = scp_thr

    method_rows = []
    for name, scores, thr, metrics in [
        ("scp", scp_scores, scp_thr, scp_metrics),
        (best_name, best_scores, best_thr, best_metrics),
    ]:
        row = {"method": name, "n": len(y_true)}
        row.update(metrics)
        row["auroc_ci_low"], row["auroc_ci_high"] = bootstrap_ci(y_true, scores, "auroc", thr)
        row["precision_ci_low"], row["precision_ci_high"] = bootstrap_ci(y_true, scores, "precision", thr)
        row["recall_ci_low"], row["recall_ci_high"] = bootstrap_ci(y_true, scores, "recall", thr)
        row["f1_ci_low"], row["f1_ci_high"] = bootstrap_ci(y_true, scores, "f1", thr)
        method_rows.append(row)

    lowk_summary = []
    lowk_scores_by_k: dict[int, list[float]] = defaultdict(list)
    lowk_rows = []
    for ex in labeled:
        for k, v in ex.lowk_scores.items():
            if v is not None:
                lowk_scores_by_k[k].append(float(v))
    for k, scores in sorted(lowk_scores_by_k.items()):
        if len(scores) != len(y_true):
            continue
        thr, metrics = choose_threshold(y_true, scores)
        lowk_summary.append({"k": k, "n": len(scores), "threshold": thr, **metrics})
        lowk_rows.append((k, scores, thr, metrics))

    if not lowk_summary and any(ex.lowk_scores for ex in labeled):
        safe_print("low-K summary unavailable for complete matched rows; skipping cleanly.")

    per_question = []
    for ex in labeled:
        per_question.append({
            "question_id": ex.row.get("question_id"),
            "question": ex.row.get("question"),
            "category": ex.row.get("category"),
            "temperature": ex.row.get("temperature"),
            "sample_budget": ex.row.get("sample_budget"),
            "y_true": ex.y_true,
            "scp_score": ex.scp_score,
            f"{best_name}_score": ex.semantic_entropy if best_name == "semantic_entropy" else ex.semantic_dispersion,
            "semantic_entropy_score": ex.semantic_entropy,
            "semantic_dispersion_score": ex.semantic_dispersion,
        })

    per_question_path = script_dir / "per_question_scores.csv"
    with per_question_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(per_question[0].keys()))
        writer.writeheader()
        writer.writerows(per_question)

    method_table_path = script_dir / "matched_baseline_metrics.csv"
    with method_table_path.open("w", encoding="utf-8", newline="") as f:
        fieldnames = sorted({k for row in method_rows for k in row.keys()})
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(method_rows)

    lowk_path = script_dir / "lowk_sensitivity_table.csv"
    with lowk_path.open("w", encoding="utf-8", newline="") as f:
        if lowk_summary:
            fieldnames = sorted({k for row in lowk_summary for k in row.keys()})
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(lowk_summary)

    best_scp = max((r for r in method_rows if r["method"] == "scp"), key=lambda r: r.get("auroc") if r.get("auroc") is not None else -1)
    best_base = max((r for r in method_rows if r["method"] == best_name), key=lambda r: r.get("auroc") if r.get("auroc") is not None else -1)
    delta_auroc = None if best_base.get("auroc") is None or best_scp.get("auroc") is None else best_base["auroc"] - best_scp["auroc"]

    research_seeds = []
    if delta_auroc is not None and delta_auroc > 0.02 and best_name == "semantic_entropy":
        research_seeds.append({
            "title": "Semantic-entropy baseline outperforms SCP on the matched subset",
            "summary": "A semantic-entropy-style score computed from stored sample labels/texts beats the matched SCP baseline in AUROC on the same labeled rows, suggesting the remaining performance gap may be driven by detector choice rather than evidence coverage.",
            "seed_type": "contradiction",
            "trigger": f"Matched AUROC delta={delta_auroc:.3f} in favor of {best_name}",
            "follow_up_questions": [
                "Does the gain persist after controlling for question stratum and sample budget?",
                "Which questions account for most of the AUROC separation?",
                "Is the improvement still present if semantic entropy is restricted to lower-K approximations?"
            ],
            "tags": ["semantic_entropy", "scp", "matched_subset", "baseline", "auroc"],
            "confidence": 0.61,
            "evidence_paths": [str(scored_path), str(method_table_path), str(per_question_path)]
        })

    results = {
        "status": "ok",
        "project_root": str(paths["project_root"]),
        "script_dir": str(script_dir),
        "inputs": {
            "scored_examples_csv": str(scored_path),
            "label_column": label_col,
            "scp_score_column": scp_col,
        },
        "row_counts": {
            "total_rows": len(rows),
            "labeled_rows": len(y_true),
            "semantic_entropy_complete_rows": len(valid_sem),
            "semantic_dispersion_complete_rows": len(valid_disp),
        },
        "selected_baseline": best_name,
        "matched_baseline_metrics": method_rows,
        "lowk_sensitivity": lowk_summary,
        "outputs": {
            "matched_baseline_metrics_csv": method_table_path.name,
            "lowk_sensitivity_table_csv": lowk_path.name if lowk_summary else None,
            "per_question_scores_csv": per_question_path.name,
            "results_json": "results.json",
        },
    }
    if research_seeds:
        if len(research_seeds) == 1:
            results["research_seed"] = research_seeds[0]
            write_json(script_dir / "research_seed.json", research_seeds[0])
        else:
            results["research_seeds"] = research_seeds
            write_json(script_dir / "research_seeds.json", research_seeds)

    write_json(script_dir / "results.json", results)

    safe_print("done")
    safe_print(json.dumps({
        "scp_auroc": best_scp.get("auroc"),
        "baseline_auroc": best_base.get("auroc"),
        "baseline_method": best_name,
        "delta_auroc": delta_auroc,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())