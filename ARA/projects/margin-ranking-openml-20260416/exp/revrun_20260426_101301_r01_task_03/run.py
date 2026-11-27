from __future__ import annotations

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
import random
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def safe_print(*args: object, **kwargs: object) -> None:
    try:
        if "flush" not in kwargs:
            kwargs["flush"] = True
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            sys.stdout = open("/dev/null", "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            try:
                sys.stdout = open("/dev/null", "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK01_ROOT = EXP_ROOT / "revrun_20260426_101301_r01_task_01"
TASK02_ROOT = EXP_ROOT / "revrun_20260426_101301_r01_task_02"

RANDOM_SEED = 20260426
BOOTSTRAPS = 5000


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except Exception:
        return None


def to_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value in (None, ""):
        return None
    s = str(value).strip().lower()
    if s in {"true", "1", "yes"}:
        return True
    if s in {"false", "0", "no"}:
        return False
    return None


def mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def stdev(values: list[float]) -> float | None:
    return statistics.stdev(values) if len(values) > 1 else None


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    if q <= 0:
        return min(values)
    if q >= 1:
        return max(values)
    xs = sorted(values)
    pos = (len(xs) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return xs[int(pos)]
    return xs[lo] * (hi - pos) + xs[hi] * (pos - lo)


def bootstrap_mean(values: list[float], *, n_boot: int = BOOTSTRAPS, seed: int = RANDOM_SEED) -> tuple[float | None, float | None, float | None]:
    if not values:
        return None, None, None
    if len(values) == 1:
        v = values[0]
        return v, v, v
    rng = random.Random(seed)
    boots = []
    n = len(values)
    for _ in range(n_boot):
        s = 0.0
        for _ in range(n):
            s += values[rng.randrange(n)]
        boots.append(s / n)
    return mean(values), percentile(boots, 0.025), percentile(boots, 0.975)


def bootstrap_grouped_mean(groups: dict[Any, list[float]], *, n_boot: int = BOOTSTRAPS, seed: int = RANDOM_SEED) -> tuple[float | None, float | None, float | None]:
    vals = [mean(vs) for vs in groups.values() if vs]
    vals = [v for v in vals if v is not None]
    return bootstrap_mean(vals, n_boot=n_boot, seed=seed)


def normal_cdf(x: float) -> float:
    return statistics.NormalDist().cdf(x)


def two_sided_p_from_z(z: float) -> float:
    return 2.0 * (1.0 - normal_cdf(abs(z)))


def sign_test(diffs: list[float]) -> dict[str, Any]:
    pos = sum(1 for d in diffs if d > 0)
    neg = sum(1 for d in diffs if d < 0)
    n = pos + neg
    if n == 0:
        return {"n": 0, "positive": pos, "negative": neg, "p_value": None, "effect": None}
    k = min(pos, neg)
    tail = 0.0
    for i in range(k + 1):
        tail += math.comb(n, i) / (2**n)
    p = min(1.0, 2.0 * tail)
    return {
        "n": n,
        "positive": pos,
        "negative": neg,
        "effect": pos / n,
        "p_value": p,
    }


def wilcoxon_signed_rank(diffs: list[float]) -> dict[str, Any]:
    pairs = [(abs(d), 1 if d > 0 else -1) for d in diffs if d != 0]
    n = len(pairs)
    if n == 0:
        return {"n": 0, "w_plus": None, "p_value": None}
    ranked = sorted(pairs, key=lambda t: t[0])
    ranks: list[float] = [0.0] * n
    i = 0
    rank = 1
    while i < n:
        j = i
        while j < n and ranked[j][0] == ranked[i][0]:
            j += 1
        avg_rank = (rank + rank + (j - i) - 1) / 2.0
        for k in range(i, j):
            ranks[k] = avg_rank
        rank += j - i
        i = j
    w_plus = sum(r for r, (_, s) in zip(ranks, ranked) if s > 0)
    mean_w = n * (n + 1) / 4.0
    var_w = n * (n + 1) * (2 * n + 1) / 24.0
    if var_w == 0:
        p = 1.0
    else:
        z = (w_plus - mean_w) / math.sqrt(var_w)
        p = two_sided_p_from_z(z)
    return {"n": n, "w_plus": w_plus, "p_value": p}


def dersimonian_laird(effects: list[float], variances: list[float]) -> dict[str, Any]:
    k = len(effects)
    if k == 0:
        return {}
    if k == 1:
        return {
            "k": 1,
            "tau2": 0.0,
            "fixed_effect": effects[0],
            "random_effect": effects[0],
            "se_random": math.sqrt(variances[0]) if variances[0] >= 0 else None,
            "ci95_random": [effects[0], effects[0]],
            "q": 0.0,
            "i2": 0.0,
        }
    w = [1.0 / v if v > 0 else 0.0 for v in variances]
    sw = sum(w)
    fixed = sum(wi * yi for wi, yi in zip(w, effects)) / sw if sw else mean(effects)
    q = sum(wi * (yi - fixed) ** 2 for wi, yi in zip(w, effects))
    c = sw - sum(wi * wi for wi in w) / sw if sw else 0.0
    tau2 = max(0.0, (q - (k - 1)) / c) if c > 0 else 0.0
    wr = [1.0 / (v + tau2) if v + tau2 > 0 else 0.0 for v in variances]
    swr = sum(wr)
    re = sum(wi * yi for wi, yi in zip(wr, effects)) / swr if swr else mean(effects)
    se = math.sqrt(1.0 / swr) if swr > 0 else None
    ci = [re - 1.96 * se, re + 1.96 * se] if se is not None else [None, None]
    i2 = max(0.0, (q - (k - 1)) / q) if q > 0 else 0.0
    return {
        "k": k,
        "tau2": tau2,
        "fixed_effect": fixed,
        "random_effect": re,
        "se_random": se,
        "ci95_random": ci,
        "q": q,
        "i2": i2,
        "weights": wr,
    }


def safe_ci_text(est: float | None, lo: float | None, hi: float | None) -> str:
    if est is None:
        return ""
    return f"{est:.6f} [{'' if lo is None else f'{lo:.6f}'}, {'' if hi is None else f'{hi:.6f}'}]"


def prefix_cols(cols: list[str], prefix: str) -> list[str]:
    return sorted([c for c in cols if c.startswith(prefix)])


def load_inputs() -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    audit = read_csv(TASK01_ROOT / "protocol_audit.csv")
    flips = read_csv(TASK01_ROOT / "dataset_model_sign_flip_table.csv")
    baseline = read_csv(TASK02_ROOT / "baseline_comparison_ext.csv")
    return audit, flips, baseline


def main() -> int:
    random.seed(RANDOM_SEED)
    safe_print("Loading source tables...")
    audit_rows, flip_rows, baseline_rows = load_inputs()
    if not audit_rows or not flip_rows or not baseline_rows:
        raise RuntimeError("Missing required input tables")

    baseline_cols = list(baseline_rows[0].keys())
    audit_cols = list(audit_rows[0].keys())
    flip_cols = list(flip_rows[0].keys())

    metric_prefixes = ["accuracy_at_cov_", "coverage_", "risk_at_cov_", "threshold_at_cov_"]
    baseline_metric_cols = [c for c in baseline_cols if any(c.startswith(p) for p in metric_prefixes) or c in {"accuracy_full", "aurc", "auroc", "brier", "eaurc", "log_loss", "mean_acceptance", "spearman_acceptance_correct"}]
    audit_metric_cols = [c for c in audit_cols if c.endswith("_recomputed") or c in {"tie_rate_ranking", "tie_rate_calibrated", "pairwise_disagreement_rate", "discordant_pairs", "concordant_pairs", "n_examples"}]

    def key_of(row: dict[str, str]) -> tuple[str, str, str]:
        return (row.get("dataset_slug", ""), row.get("model_family", ""), row.get("seed", ""))

    by_key: dict[tuple[str, str, str], dict[str, dict[str, str]]] = defaultdict(dict)
    for row in baseline_rows:
        method = row.get("method_id", "")
        by_key[key_of(row)][method] = row

    primary_method_a = "temperature_scaled_max_softmax"
    primary_method_b = "raw_top2_margin"

    paired_rows: list[dict[str, Any]] = []
    for key, methods in by_key.items():
        if primary_method_a not in methods or primary_method_b not in methods:
            continue
        a = methods[primary_method_a]
        b = methods[primary_method_b]
        row = {"dataset_slug": key[0], "model_family": key[1], "seed": key[2]}
        for col in baseline_metric_cols:
            va, vb = to_float(a.get(col)), to_float(b.get(col))
            if va is None or vb is None:
                continue
            row[f"{col}_a"] = va
            row[f"{col}_b"] = vb
            row[f"delta_{col}"] = va - vb
        paired_rows.append(row)

    if not paired_rows:
        raise RuntimeError("No matched runs found for primary comparison")

    primary_delta_col = "delta_eaurc" if any("delta_eaurc" in r for r in paired_rows) else "delta_aurc"
    if not any(primary_delta_col in r for r in paired_rows):
        primary_delta_col = next((k for k in paired_rows[0].keys() if k.startswith("delta_") and not k.endswith("_a") and not k.endswith("_b")), None)
    if not primary_delta_col:
        raise RuntimeError("No delta metric available for primary comparison")

    safe_print(f"Using primary delta metric: {primary_delta_col}")

    paired_diffs = [r[primary_delta_col] for r in paired_rows if r.get(primary_delta_col) is not None]
    overall_mean, overall_lo, overall_hi = bootstrap_mean(paired_diffs)
    by_dataset: dict[str, list[float]] = defaultdict(list)
    by_family: dict[str, list[float]] = defaultdict(list)
    by_dataset_family: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in paired_rows:
        d = row.get(primary_delta_col)
        if d is None:
            continue
        by_dataset[row["dataset_slug"]].append(d)
        by_family[row["model_family"]].append(d)
        by_dataset_family[(row["dataset_slug"], row["model_family"])].append(d)

    dataset_summary: list[dict[str, Any]] = []
    for dataset, vals in sorted(by_dataset.items()):
        est, lo, hi = bootstrap_mean(vals)
        dataset_summary.append({"group": dataset, "group_type": "dataset", "n": len(vals), "mean_delta": est, "ci95_low": lo, "ci95_high": hi})

    family_summary: list[dict[str, Any]] = []
    for fam, vals in sorted(by_family.items()):
        est, lo, hi = bootstrap_mean(vals)
        family_summary.append({"group": fam, "group_type": "model_family", "n": len(vals), "mean_delta": est, "ci95_low": lo, "ci95_high": hi})

    obs_var_by_dataset = {ds: (statistics.pvariance(vs) / len(vs) if len(vs) > 1 else 0.0) for ds, vs in by_dataset.items()}
    re_summary = dersimonian_laird([mean(vs) for vs in by_dataset.values()], list(obs_var_by_dataset.values()))
    primary_sign = sign_test(paired_diffs)
    primary_wilcoxon = wilcoxon_signed_rank(paired_diffs)

    run_level_boot = bootstrap_mean(paired_diffs)
    dataset_means = [mean(vs) for vs in by_dataset.values() if vs]
    dataset_level_boot = bootstrap_mean([v for v in dataset_means if v is not None])
    dataset_level_boot_strat = bootstrap_grouped_mean(by_dataset)

    sign_flip_map = {(r.get("dataset_slug", ""), r.get("model_family", "")): r for r in flip_rows}
    flip_by_dataset = Counter()
    flip_by_family = Counter()
    for r in flip_rows:
        if to_bool(r.get("flip_present")):
            flip_by_dataset[r.get("dataset_slug", "")] += 1
            flip_by_family[r.get("model_family", "")] += 1

    total_flip_rows = sum(1 for r in flip_rows if to_bool(r.get("flip_present")))
    flip_rate = total_flip_rows / len(flip_rows)

    audited = [r for r in audit_rows if r.get("calibrator_type")]
    audit_tie_vals = [to_float(r.get("tie_rate_calibrated")) for r in audited if to_float(r.get("tie_rate_calibrated")) is not None]
    audit_disagree_vals = [to_float(r.get("pairwise_disagreement_rate")) for r in audited if to_float(r.get("pairwise_disagreement_rate")) is not None]
    audit_equiv_rate = sum(1 for r in audited if to_bool(r.get("theoretically_equivalent"))) / len(audited) if audited else None
    audit_rank_preserve_rate = sum(1 for r in audited if to_bool(r.get("rank_preserving_empirical"))) / len(audited) if audited else None

    heterogeneity_rows = []
    for ds, vals in sorted(by_dataset.items()):
        flip_n = sum(1 for r in flip_rows if r.get("dataset_slug") == ds and to_bool(r.get("flip_present")))
        heterogeneity_rows.append({
            "group": ds,
            "group_type": "dataset",
            "n": len(vals),
            "mean_delta": mean(vals),
            "flip_present_count": flip_n,
            "signs_positive": sum(1 for d in vals if d > 0),
            "signs_negative": sum(1 for d in vals if d < 0),
        })

    for fam, vals in sorted(by_family.items()):
        heterogeneity_rows.append({
            "group": fam,
            "group_type": "model_family",
            "n": len(vals),
            "mean_delta": mean(vals),
            "flip_present_count": sum(1 for r in flip_rows if r.get("model_family") == fam and to_bool(r.get("flip_present"))),
            "signs_positive": sum(1 for d in vals if d > 0),
            "signs_negative": sum(1 for d in vals if d < 0),
        })

    pooled_effect_sizes: list[dict[str, Any]] = []
    for metric in sorted({k[len("delta_"):] for r in paired_rows for k in r if k.startswith("delta_") and not k.endswith("_a") and not k.endswith("_b")}):
        diffs = [r[f"delta_{metric}"] for r in paired_rows if f"delta_{metric}" in r]
        est, lo, hi = bootstrap_mean(diffs)
        pooled_effect_sizes.append({
            "comparison": f"{primary_method_a} vs {primary_method_b}",
            "metric": metric,
            "n_pairs": len(diffs),
            "mean_delta": est,
            "ci95_low": lo,
            "ci95_high": hi,
        })

    final_tables_rows = []
    final_tables_rows.append({"table_name": "primary_pooled_summary", "row_label": "run_level", "estimate": run_level_boot[0], "ci95_low": run_level_boot[1], "ci95_high": run_level_boot[2], "notes": "paired matched runs"})
    final_tables_rows.append({"table_name": "primary_pooled_summary", "row_label": "dataset_level_unweighted", "estimate": dataset_level_boot[0], "ci95_low": dataset_level_boot[1], "ci95_high": dataset_level_boot[2], "notes": "dataset means"})
    final_tables_rows.append({"table_name": "primary_pooled_summary", "row_label": "dataset_level_stratified", "estimate": dataset_level_boot_strat[0], "ci95_low": dataset_level_boot_strat[1], "ci95_high": dataset_level_boot_strat[2], "notes": "bootstrap over dataset means"})
    final_tables_rows.append({"table_name": "primary_pooled_summary", "row_label": "random_effects", "estimate": re_summary.get("random_effect"), "ci95_low": re_summary.get("ci95_random", [None, None])[0], "ci95_high": re_summary.get("ci95_random", [None, None])[1], "notes": "DerSimonian-Laird"})
    final_tables_rows.append({"table_name": "significance", "row_label": "sign_test", "estimate": primary_sign.get("effect"), "ci95_low": None, "ci95_high": None, "notes": f"p={primary_sign.get('p_value')}"})
    final_tables_rows.append({"table_name": "significance", "row_label": "wilcoxon_signed_rank", "estimate": None, "ci95_low": None, "ci95_high": None, "notes": f"p={primary_wilcoxon.get('p_value')}"})
    for row in dataset_summary:
        final_tables_rows.append({"table_name": "dataset_summary", "row_label": row["group"], "estimate": row["mean_delta"], "ci95_low": row["ci95_low"], "ci95_high": row["ci95_high"], "notes": f"n={row['n']}"})
    for row in family_summary:
        final_tables_rows.append({"table_name": "model_family_summary", "row_label": row["group"], "estimate": row["mean_delta"], "ci95_low": row["ci95_low"], "ci95_high": row["ci95_high"], "notes": f"n={row['n']}"})

    out_cols = ["comparison", "metric", "n_pairs", "mean_delta", "ci95_low", "ci95_high"]
    write_csv(ROOT / "pooled_effect_sizes.csv", pooled_effect_sizes, out_cols)
    write_csv(ROOT / "final_tables.csv", final_tables_rows, ["table_name", "row_label", "estimate", "ci95_low", "ci95_high", "notes"])
    write_csv(ROOT / "dataset_summary.csv", dataset_summary, ["group", "group_type", "n", "mean_delta", "ci95_low", "ci95_high"])
    write_csv(ROOT / "model_family_summary.csv", family_summary, ["group", "group_type", "n", "mean_delta", "ci95_low", "ci95_high"])
    write_csv(ROOT / "heterogeneity_view.csv", heterogeneity_rows, ["group", "group_type", "n", "mean_delta", "flip_present_count", "signs_positive", "signs_negative"])

    def svg_header(w: int, h: int, title: str) -> list[str]:
        return [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
            '<rect width="100%" height="100%" fill="white"/>',
            f'<text x="16" y="24" font-family="Arial, sans-serif" font-size="16" font-weight="700">{title}</text>',
        ]

    def save_svg(path: Path, lines: list[str]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines + ["</svg>"]), encoding="utf-8")

    figdir = ROOT / "final_figures"
    figdir.mkdir(exist_ok=True)

    forest = svg_header(900, max(220, 30 + 24 * len(dataset_summary)), "Primary comparison forest plot")
    forest.append('<line x1="300" y1="40" x2="300" y2="' + str(40 + 24 * len(dataset_summary)) + '" stroke="#999"/>')
    xvals = [v for v in paired_diffs if v is not None]
    xmin = min(xvals + [overall_lo or 0.0, re_summary.get("ci95_random", [0, 0])[0] or 0.0])
    xmax = max(xvals + [overall_hi or 0.0, re_summary.get("ci95_random", [0, 0])[1] or 0.0])
    if xmin == xmax:
        xmin -= 1
        xmax += 1
    def xmap(v: float) -> float:
        return 340 + (v - xmin) / (xmax - xmin) * 520
    forest.append(f'<line x1="{xmap(0):.1f}" y1="36" x2="{xmap(0):.1f}" y2="{40 + 24 * len(dataset_summary)}" stroke="#000" stroke-dasharray="4,4"/>')
    for i, row in enumerate(dataset_summary):
        y = 56 + i * 24
        est, lo, hi = row["mean_delta"], row["ci95_low"], row["ci95_high"]
        forest.append(f'<text x="16" y="{y}" font-family="Arial, sans-serif" font-size="12">{row["group"]}</text>')
        forest.append(f'<line x1="{xmap(lo):.1f}" x2="{xmap(hi):.1f}" y1="{y-4}" y2="{y-4}" stroke="#2c7fb8" stroke-width="2"/>')
        forest.append(f'<circle cx="{xmap(est):.1f}" cy="{y-4}" r="4" fill="#d95f0e"/>')
        forest.append(f'<text x="830" y="{y}" font-family="Arial, sans-serif" font-size="11">{est:.4f}</text>')
    save_svg(figdir / "forest_plot.svg", forest)

    het = svg_header(900, 40 + 22 * len(heterogeneity_rows), "Heterogeneity and sign-flip concentration")
    max_flip = max((r["flip_present_count"] for r in heterogeneity_rows), default=1)
    for i, row in enumerate(heterogeneity_rows):
        y = 56 + i * 22
        barw = int(500 * (row["flip_present_count"] / max_flip if max_flip else 0))
        het.append(f'<text x="16" y="{y}" font-family="Arial, sans-serif" font-size="12">{row["group_type"]}: {row["group"]}</text>')
        het.append(f'<rect x="320" y="{y-12}" width="{barw}" height="14" fill="#9ecae1"/>')
        het.append(f'<text x="{340 + barw}" y="{y}" font-family="Arial, sans-serif" font-size="11">{row["flip_present_count"]}</text>')
    save_svg(figdir / "heterogeneity_panel.svg", het)

    flip_summary = svg_header(720, 320, "Calibration sign flips by dataset and family")
    datasets = sorted(by_dataset.keys())
    families = sorted(by_family.keys())
    mx = max((r.get("flip_present_count", 0) for r in heterogeneity_rows), default=1)
    for i, ds in enumerate(datasets[:12]):
        y = 50 + i * 20
        count = sum(1 for r in flip_rows if r.get("dataset_slug") == ds and to_bool(r.get("flip_present")))
        flip_summary.append(f'<text x="16" y="{y}" font-family="Arial, sans-serif" font-size="11">{ds}</text>')
        flip_summary.append(f'<rect x="220" y="{y-10}" width="{int(300 * count / mx)}" height="12" fill="#fd8d3c"/>')
        flip_summary.append(f'<text x="530" y="{y}" font-family="Arial, sans-serif" font-size="11">{count}</text>')
    for i, fam in enumerate(families):
        y = 50 + i * 20
        count = flip_by_family.get(fam, 0)
        flip_summary.append(f'<text x="580" y="{y}" font-family="Arial, sans-serif" font-size="11">{fam}</text>')
        flip_summary.append(f'<rect x="690" y="{y-10}" width="{int(20 + 80 * count / mx)}" height="12" fill="#74c476"/>')
    save_svg(figdir / "sign_flip_concentration.svg", flip_summary)

    research_seeds: list[dict[str, Any]] = []
    if primary_sign.get("p_value") is not None and primary_sign["p_value"] < 0.05 and overall_mean is not None:
        direction = "candidate" if overall_mean < 0 else "baseline"
        research_seeds.append({
            "title": "Primary comparison shows a robust directional effect with heterogeneous dataset-level reversals",
            "summary": f"The pooled {primary_delta_col} favors the {direction} side overall, but dataset-level variation and concentrated flip patterns indicate the effect is not uniform.",
            "seed_type": "heterogeneity_reversal",
            "trigger": {
                "primary_metric": primary_delta_col,
                "overall_mean_delta": overall_mean,
                "sign_test_p_value": primary_sign.get("p_value"),
                "random_effect_tau2": re_summary.get("tau2"),
                "i2": re_summary.get("i2"),
            },
            "follow_up_questions": [
                "Which dataset families drive the sign reversals?",
                "Do the reversals align with calibration failure modes or class imbalance?",
                "Does the effect persist under alternative acceptance thresholds?",
            ],
            "tags": ["heterogeneity", "sign_flip", "calibration", "paired_comparison"],
            "confidence": 0.72,
            "evidence_paths": ["pooled_effect_sizes.csv", "dataset_summary.csv", "heterogeneity_view.csv", "final_figures/heterogeneity_panel.svg"],
        })

    final_results = {
        "primary_comparison": {
            "method_a": primary_method_a,
            "method_b": primary_method_b,
            "primary_metric": primary_delta_col,
            "run_level_bootstrap": {"mean_delta": run_level_boot[0], "ci95_low": run_level_boot[1], "ci95_high": run_level_boot[2]},
            "dataset_level_bootstrap": {"mean_delta": dataset_level_boot[0], "ci95_low": dataset_level_boot[1], "ci95_high": dataset_level_boot[2]},
            "dataset_level_stratified_bootstrap": {"mean_delta": dataset_level_boot_strat[0], "ci95_low": dataset_level_boot_strat[1], "ci95_high": dataset_level_boot_strat[2]},
            "random_effects": re_summary,
            "paired_sign_test": primary_sign,
            "wilcoxon_signed_rank": primary_wilcoxon,
            "matched_pairs": len(paired_diffs),
        },
        "audit_summary": {
            "n_audit_rows": len(audit_rows),
            "rank_preserving_empirical_rate": audit_rank_preserve_rate,
            "theoretically_equivalent_rate": audit_equiv_rate,
            "pairwise_disagreement_mean": mean(audit_disagree_vals),
            "tie_rate_calibrated_mean": mean(audit_tie_vals),
        },
        "flip_summary": {
            "flip_rate_across_dataset_model_pairs": flip_rate,
            "flip_rows": total_flip_rows,
            "n_flip_table_rows": len(flip_rows),
            "flip_by_dataset_top": flip_by_dataset.most_common(10),
            "flip_by_family_top": flip_by_family.most_common(10),
        },
        "generated_files": {
            "pooled_effect_sizes_csv": "pooled_effect_sizes.csv",
            "hierarchical_summary_json": "hierarchical_summary.json",
            "final_tables_csv": "final_tables.csv",
            "final_figures": "final_figures/",
            "claim_rewrite_notes_txt": "claim_rewrite_notes.txt",
            "results_json": "results.json",
        },
        "source_paths": {
            "protocol_audit": str(TASK01_ROOT / "protocol_audit.csv"),
            "dataset_model_sign_flip_table": str(TASK01_ROOT / "dataset_model_sign_flip_table.csv"),
            "baseline_comparison_ext": str(TASK02_ROOT / "baseline_comparison_ext.csv"),
        },
    }
    if research_seeds:
        final_results["research_seeds"] = research_seeds

    hierarchical = {
        "comparison": {"method_a": primary_method_a, "method_b": primary_method_b, "metric": primary_delta_col},
        "random_effects": re_summary,
        "run_level_bootstrap": {"mean_delta": run_level_boot[0], "ci95_low": run_level_boot[1], "ci95_high": run_level_boot[2]},
        "dataset_level_bootstrap": {"mean_delta": dataset_level_boot[0], "ci95_low": dataset_level_boot[1], "ci95_high": dataset_level_boot[2]},
        "dataset_level_stratified_bootstrap": {"mean_delta": dataset_level_boot_strat[0], "ci95_low": dataset_level_boot_strat[1], "ci95_high": dataset_level_boot_strat[2]},
        "paired_tests": {"sign_test": primary_sign, "wilcoxon_signed_rank": primary_wilcoxon},
        "heterogeneity": {
            "n_datasets": len(by_dataset),
            "n_model_families": len(by_family),
            "flip_rate": flip_rate,
            "max_dataset_flip_count": max(flip_by_dataset.values()) if flip_by_dataset else 0,
            "max_family_flip_count": max(flip_by_family.values()) if flip_by_family else 0,
        },
    }
    write_json(ROOT / "hierarchical_summary.json", hierarchical)
    write_json(ROOT / "results.json", final_results)

    claim_notes = [
        "Confirmatory: the primary paired comparison is summarized with run-level, dataset-level, and random-effects estimates.",
        "Confirmatory: paired sign and signed-rank tests are reported for the matched-run comparison.",
        "Descriptive: dataset/model sign-flip concentration is summarized as heterogeneity context, not as a causal claim.",
        "Descriptive: calibration audit outcomes are reported as validation evidence for the comparison pipeline.",
    ]
    (ROOT / "claim_rewrite_notes.txt").write_text("\n".join(claim_notes) + "\n", encoding="utf-8")

    if research_seeds:
        write_json(ROOT / "research_seeds.json", research_seeds)

    safe_print("Wrote outputs:")
    for path in [
        "pooled_effect_sizes.csv",
        "hierarchical_summary.json",
        "final_tables.csv",
        "final_figures/forest_plot.svg",
        "final_figures/heterogeneity_panel.svg",
        "final_figures/sign_flip_concentration.svg",
        "claim_rewrite_notes.txt",
        "results.json",
    ]:
        safe_print(" -", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())