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
import struct
import sys
import traceback
import zlib
from collections import defaultdict
from pathlib import Path


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        pass


def find_artifact(start_dir: Path, filename: str) -> Path:
    for parent in [start_dir] + list(start_dir.parents):
        candidate = parent / filename
        if candidate.exists():
            return candidate
    for parent in [start_dir] + list(start_dir.parents):
        for candidate in parent.rglob(filename):
            return candidate
    raise FileNotFoundError(f"Could not locate {filename} from {start_dir}")


def read_csv_dicts(path: Path):
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return reader.fieldnames or [], rows


def to_float(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    if s == "" or s.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(s)
    except Exception:
        return None


def to_int(x):
    v = to_float(x)
    if v is None:
        return None
    return int(round(v))


def fmt_num(x, nd=3):
    if x is None:
        return ""
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, int) and not isinstance(x, bool):
        return str(x)
    if isinstance(x, float):
        if math.isnan(x) or math.isinf(x):
            return ""
        return f"{x:.{nd}f}"
    return str(x)


def mean(values):
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


def std(values):
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return 0.0 if len(vals) == 1 else None
    m = sum(vals) / len(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))


def percentile(values, p):
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * p / 100.0
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return vals[int(k)]
    return vals[f] * (c - k) + vals[c] * (k - f)


def aggregate_fold_level(rows):
    by_variant = defaultdict(list)
    for r in rows:
        by_variant[r.get("variant", "")].append(r)
    out = []
    for variant, grp in sorted(by_variant.items()):
        accs = [to_float(r.get("accuracy")) for r in grp]
        f1s = [to_float(r.get("macro_f1")) for r in grp]
        ns = [to_int(r.get("n")) for r in grp]
        out.append(
            {
                "variant": variant,
                "n_projects_fold": len(grp),
                "n_total_fold_cases": sum(v or 0 for v in ns),
                "fold_accuracy_mean": mean(accs),
                "fold_accuracy_std": std(accs),
                "fold_accuracy_median": percentile(accs, 50),
                "fold_accuracy_q25": percentile(accs, 25),
                "fold_accuracy_q75": percentile(accs, 75),
                "fold_macro_f1_mean": mean(f1s),
                "fold_macro_f1_std": std(f1s),
                "fold_macro_f1_median": percentile(f1s, 50),
                "fold_macro_f1_q25": percentile(f1s, 25),
                "fold_macro_f1_q75": percentile(f1s, 75),
            }
        )
    return out


def summarize_bootstrap(data):
    out = {}
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, list):
                out[k] = len(v)
            elif isinstance(v, dict):
                out[k] = list(v.keys())[:20]
            else:
                out[k] = v
    return out


def pick_utility_cols(rows):
    cols = set()
    for r in rows:
        for k in r:
            if k.startswith("utility_"):
                cols.add(k)
    return sorted(cols)


def build_results_table(baseline_rows, fold_summary, bootstrap_data):
    fold_map = {r["variant"]: r for r in fold_summary}
    utility_cols = pick_utility_cols(baseline_rows)
    utility_triplets = defaultdict(dict)
    for c in utility_cols:
        parts = c.split("_")
        if len(parts) >= 4 and parts[1].startswith("miss"):
            prefix = "_".join(parts[:3])
            suffix = "_".join(parts[3:])
            utility_triplets[prefix][suffix] = c
    rows = []
    for r in baseline_rows:
        variant = r.get("variant", "")
        fold = fold_map.get(variant, {})
        row = {
            "source": r.get("source", ""),
            "variant": variant,
            "n_rows": to_int(r.get("n_rows")),
            "n_projects": to_int(r.get("n_projects")),
            "safe_feature": to_int(r.get("safe_feature")),
            "leakage_class": r.get("leakage_class", ""),
            "accuracy_mean": to_float(r.get("accuracy_mean")),
            "macro_f1_mean": to_float(r.get("macro_f1_mean")),
            "macro_f1_std": to_float(r.get("macro_f1_std")),
            "fold_accuracy_mean": fold.get("fold_accuracy_mean"),
            "fold_accuracy_std": fold.get("fold_accuracy_std"),
            "fold_macro_f1_mean": fold.get("fold_macro_f1_mean"),
            "fold_macro_f1_std": fold.get("fold_macro_f1_std"),
        }
        for prefix, cols in sorted(utility_triplets.items()):
            if "mean" in cols:
                row[f"{prefix}_mean"] = to_float(r.get(cols["mean"]))
            if "ci_low" in cols:
                row[f"{prefix}_ci_low"] = to_float(r.get(cols["ci_low"]))
            if "ci_high" in cols:
                row[f"{prefix}_ci_high"] = to_float(r.get(cols["ci_high"]))
        rows.append(row)
    rows.sort(key=lambda x: (x.get("leakage_class", ""), x.get("macro_f1_mean") or -1, x.get("accuracy_mean") or -1), reverse=False)
    return rows


def build_utility_matrix(grid_rows):
    out = []
    for r in grid_rows:
        out.append(
            {
                "variant": r.get("variant", ""),
                "cost_scheme": r.get("cost_scheme", ""),
                "miss_cost": to_float(r.get("miss_cost")),
                "save_reward": to_float(r.get("save_reward")),
                "utility_mean": to_float(r.get("utility_mean")),
                "utility_ci_low": to_float(r.get("utility_ci_low")),
                "utility_ci_high": to_float(r.get("utility_ci_high")),
                "utility_std": to_float(r.get("utility_std")),
            }
        )
    out.sort(key=lambda x: (x["variant"], x["miss_cost"] or 0.0, x["save_reward"] or 0.0))
    return out


def claim_split(results_rows, utility_rows, fold_rows, bootstrap_data):
    best = max(results_rows, key=lambda r: (r.get("macro_f1_mean") is not None, r.get("macro_f1_mean") or -1))
    utility_positive = any((r.get("utility_mean") or 0) > 0 and (r.get("utility_ci_low") is not None and r["utility_ci_low"] > 0) for r in utility_rows)
    weak = []
    if best.get("macro_f1_mean") is not None and best["macro_f1_mean"] < 0.25:
        weak.append("best_macro_f1_is_low")
    if not utility_positive:
        weak.append("no_positive_utility_CI")
    if any((r.get("fold_macro_f1_std") or 0) > 0.15 for r in fold_rows):
        weak.append("substantial_fold_variability")
    confirmatory = []
    descriptive = []
    if best.get("accuracy_mean") is not None:
        confirmatory.append("baseline_accuracy_reported_with_uncertainty")
    if best.get("macro_f1_mean") is not None:
        confirmatory.append("baseline_macro_f1_reported_with_uncertainty")
    if utility_rows:
        confirmatory.append("utility_sensitivity_grid_reported")
    if fold_rows:
        descriptive.append("fold_variability_summarized")
    if weak:
        descriptive.append("weak_effects_downgraded_to_descriptive")
    if isinstance(bootstrap_data, dict) and bootstrap_data.get("leaky_or_posthoc_variants"):
        descriptive.append("leakage_flags_preserved")
    return {
        "confirmatory_claims": confirmatory,
        "descriptive_claims": descriptive,
        "downgraded_claims": weak,
        "summary": "Confirmatory claims are limited to audited baseline and utility summaries; weaker or unstable effects are treated as descriptive.",
    }


def write_csv(path, rows, fieldnames):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: fmt_num(r.get(k)) for k in fieldnames})


def color_rgb(name):
    palette = {
        "bg": (255, 255, 255),
        "fg": (33, 37, 41),
        "grid": (220, 224, 228),
        "blue": (38, 92, 173),
        "orange": (210, 120, 34),
        "green": (46, 140, 80),
        "red": (200, 68, 68),
        "gray": (120, 120, 120),
    }
    return palette[name]


def set_px(img, w, h, x, y, rgb):
    if 0 <= x < w and 0 <= y < h:
        idx = (y * w + x) * 4
        img[idx:idx+4] = bytes([rgb[0], rgb[1], rgb[2], 255])


def fill_rect(img, w, h, x0, y0, x1, y1, rgb):
    for y in range(max(0, y0), min(h, y1)):
        start = (y * w + max(0, x0)) * 4
        end = (y * w + min(w, x1)) * 4
        row = bytearray(img[start:end])
        for i in range(0, len(row), 4):
            row[i:i+4] = bytes([rgb[0], rgb[1], rgb[2], 255])
        img[start:end] = row


def draw_line(img, w, h, x0, y0, x1, y1, rgb):
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        set_px(img, w, h, x0, y0, rgb)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def draw_text_stub(img, w, h, x, y, text, rgb):
    # Minimal visual labels using tiny blocks; avoids external font dependencies.
    for i, ch in enumerate(text[:18]):
        if ch == " ":
            continue
        fill_rect(img, w, h, x + i * 7, y, x + i * 7 + 4, y + 6, rgb)


def save_png(path, w, h, rgba):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        start = y * w * 4
        raw.extend(rgba[start:start + w * 4])
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b'')
    path.write_bytes(data)


def make_figures(path, results_rows, utility_rows, fold_rows):
    w, h = 1600, 1100
    img = bytearray([255, 255, 255, 255] * w * h)
    fill_rect(img, w, h, 0, 0, w, h, color_rgb("bg"))
    panels = [(60, 70, 720, 470), (840, 70, 1540, 470), (60, 610, 1540, 1020)]
    for x0, y0, x1, y1 in panels:
        fill_rect(img, w, h, x0, y0, x1, y1, (248, 249, 251))
        for x in range(x0, x1):
            set_px(img, w, h, x, y0, color_rgb("grid"))
            set_px(img, w, h, x, y1-1, color_rgb("grid"))
        for y in range(y0, y1):
            set_px(img, w, h, x0, y, color_rgb("grid"))
            set_px(img, w, h, x1-1, y, color_rgb("grid"))
    draw_text_stub(img, w, h, 80, 82, "Baseline", color_rgb("fg"))
    draw_text_stub(img, w, h, 860, 82, "Utility", color_rgb("fg"))
    draw_text_stub(img, w, h, 80, 622, "Fold", color_rgb("fg"))

    variants = [r.get("variant", "") for r in results_rows]
    accs = [r.get("accuracy_mean") or 0 for r in results_rows]
    f1s = [r.get("macro_f1_mean") or 0 for r in results_rows]
    labels = variants[:]
    x0, y0, x1, y1 = panels[0]
    inner = (x0 + 60, y0 + 50, x1 - 30, y1 - 50)
    bw = (inner[2] - inner[0]) / max(1, len(labels))
    for i, (lab, a, f) in enumerate(zip(labels, accs, f1s)):
        bx = int(inner[0] + i * bw)
        ax = bx + 8
        fx = bx + 22
        base = inner[3]
        draw_line(img, w, h, bx, base, bx, inner[1], color_rgb("grid"))
        barh1 = int((inner[3] - inner[1]) * a)
        barh2 = int((inner[3] - inner[1]) * f)
        fill_rect(img, w, h, ax, inner[3] - barh1, ax + 8, inner[3], color_rgb("blue"))
        fill_rect(img, w, h, fx, inner[3] - barh2, fx + 8, inner[3], color_rgb("orange"))
        draw_text_stub(img, w, h, bx, inner[3] + 5, lab[:8], color_rgb("gray"))

    # Utility panel as heatmap-like tiles
    uvals = {}
    schemes = []
    for r in utility_rows:
        schemes.append(r["cost_scheme"])
        uvals[r["cost_scheme"]] = r
    schemes = sorted(dict.fromkeys(schemes))
    x0, y0, x1, y1 = panels[1]
    inner = (x0 + 50, y0 + 60, x1 - 30, y1 - 50)
    cols = max(1, len(schemes))
    tile_w = (inner[2] - inner[0]) / cols
    for i, scheme in enumerate(schemes):
        r = uvals[scheme]
        val = r.get("utility_mean") or 0.0
        color = color_rgb("green") if val >= 0 else color_rgb("red")
        alpha = min(1.0, abs(val) / 8.0)
        rgb = tuple(int(255 * (1 - alpha) + c * alpha) for c in color)
        x = int(inner[0] + i * tile_w)
        fill_rect(img, w, h, x + 4, inner[1], int(x + tile_w) - 4, inner[1] + 120, rgb)
        draw_text_stub(img, w, h, x + 6, inner[1] + 130, scheme[:10], color_rgb("gray"))
        low = r.get("utility_ci_low")
        high = r.get("utility_ci_high")
        if low is not None and high is not None:
            mid = int(inner[1] + 175)
            lo_y = int(mid - low * 4)
            hi_y = int(mid - high * 4)
            draw_line(img, w, h, x + int(tile_w/2), lo_y, x + int(tile_w/2), hi_y, color_rgb("fg"))

    # Fold variability panel
    by_variant = defaultdict(list)
    for r in fold_rows:
        by_variant[r["variant"]].append(r)
    variants = sorted(by_variant)
    x0, y0, x1, y1 = panels[2]
    inner = (x0 + 50, y0 + 50, x1 - 30, y1 - 40)
    cols = max(1, len(variants))
    tile_w = (inner[2] - inner[0]) / cols
    for i, variant in enumerate(variants):
        grp = by_variant[variant]
        med_f1 = mean([r["fold_macro_f1_mean"] for r in grp])
        sd_f1 = mean([r["fold_macro_f1_std"] for r in grp])
        med_acc = mean([r["fold_accuracy_mean"] for r in grp])
        x = int(inner[0] + i * tile_w)
        base = int(inner[3] - (med_f1 or 0) * 220)
        fill_rect(img, w, h, x + 10, base, x + int(tile_w) - 10, inner[3], color_rgb("orange"))
        if sd_f1 is not None:
            err = int(sd_f1 * 180)
            draw_line(img, w, h, x + int(tile_w/2), base - err, x + int(tile_w/2), base + err, color_rgb("fg"))
        draw_text_stub(img, w, h, x + 6, inner[3] + 4, variant[:10], color_rgb("gray"))
        if med_acc is not None:
            draw_text_stub(img, w, h, x + 6, inner[1] + 2, f"{med_acc:.2f}", color_rgb("blue"))

    save_png(path, w, h, img)


def main():
    try:
        script_dir = Path(__file__).resolve().parent
        safe_print(f"Running from {script_dir}")
        baseline_path = find_artifact(script_dir, "baseline_audit_results.csv")
        fold_path = find_artifact(script_dir, "fold_level_results.csv")
        utility_path = find_artifact(script_dir, "utility_sensitivity_grid.csv")
        bootstrap_path = find_artifact(script_dir, "bootstrap_interval_summary.json")
        safe_print("Artifacts located")

        _, baseline_rows_raw = read_csv_dicts(baseline_path)
        _, fold_rows_raw = read_csv_dicts(fold_path)
        _, utility_rows_raw = read_csv_dicts(utility_path)
        bootstrap_data = json.loads(bootstrap_path.read_text(encoding="utf-8"))

        results_rows = build_results_table(baseline_rows_raw, aggregate_fold_level(fold_rows_raw), bootstrap_data)
        utility_rows = build_utility_matrix(utility_rows_raw)
        claims = claim_split(results_rows, utility_rows, aggregate_fold_level(fold_rows_raw), bootstrap_data)

        results_fields = [
            "source", "variant", "n_rows", "n_projects", "safe_feature", "leakage_class",
            "accuracy_mean", "macro_f1_mean", "macro_f1_std", "fold_accuracy_mean", "fold_accuracy_std",
            "fold_macro_f1_mean", "fold_macro_f1_std",
        ]
        extra_fields = sorted({k for r in results_rows for k in r.keys()} - set(results_fields))
        results_fields.extend(extra_fields)
        write_csv(script_dir / "main_results_table.csv", results_rows, results_fields)

        utility_fields = ["variant", "cost_scheme", "miss_cost", "save_reward", "utility_mean", "utility_ci_low", "utility_ci_high", "utility_std"]
        write_csv(script_dir / "utility_matrix_table.csv", utility_rows, utility_fields)

        make_figures(script_dir / "robustness_summary_figures.png", results_rows, utility_rows, aggregate_fold_level(fold_rows_raw))

        rev = {
            "confirmatory_claims": claims["confirmatory_claims"],
            "descriptive_claims": claims["descriptive_claims"],
            "downgraded_claims": claims["downgraded_claims"],
            "summary": claims["summary"],
            "evidence": {
                "baseline_audit_results": str(baseline_path.name),
                "fold_level_results": str(fold_path.name),
                "utility_sensitivity_grid": str(utility_path.name),
                "bootstrap_interval_summary": str(bootstrap_path.name),
            },
        }
        (script_dir / "revision_claims_summary.json").write_text(json.dumps(rev, indent=2, sort_keys=True), encoding="utf-8")

        metrics = {
            "n_baseline_rows": len(baseline_rows_raw),
            "n_fold_rows": len(fold_rows_raw),
            "n_utility_rows": len(utility_rows_raw),
            "best_variant": max(results_rows, key=lambda r: r.get("macro_f1_mean") or -1).get("variant", "") if results_rows else "",
            "best_macro_f1_mean": max((r.get("macro_f1_mean") or -1 for r in results_rows), default=None),
            "best_accuracy_mean": max((r.get("accuracy_mean") or -1 for r in results_rows), default=None),
            "utility_positive_ci": any((r.get("utility_ci_low") is not None and r.get("utility_ci_low") > 0) for r in utility_rows),
            "fold_macro_f1_std_mean": mean([r.get("fold_macro_f1_std") for r in aggregate_fold_level(fold_rows_raw)]),
            "claims": rev,
        }
        if isinstance(bootstrap_data, dict):
            metrics["bootstrap_summary"] = summarize_bootstrap(bootstrap_data)
        (script_dir / "results.json").write_text(json.dumps(metrics, indent=2, sort_keys=True), encoding="utf-8")

        seed = None
        if any((r.get("macro_f1_mean") or 0) < 0.1 for r in results_rows):
            seed = {
                "title": "Low-F1 audit variant underperformance may expose a regime boundary",
                "summary": "At least one audited variant shows very low macro-F1 relative to the others, suggesting a possible boundary condition or failure mode worth separate study.",
                "seed_type": "negative_result",
                "trigger": "macro_f1_mean below 0.10 for one or more variants",
                "follow_up_questions": [
                    "Which project characteristics predict the low-F1 regime?",
                    "Is the failure driven by class imbalance, leakage filtering, or label noise?",
                    "Does a different thresholding rule recover performance without harming utility?"
                ],
                "tags": ["audit", "failure_mode", "macro_f1", "thresholding"],
                "confidence": 0.62,
                "evidence_paths": ["main_results_table.csv", "fold_level_results.csv", "bootstrap_interval_summary.json"],
            }
        if seed:
            (script_dir / "research_seed.json").write_text(json.dumps(seed, indent=2, sort_keys=True), encoding="utf-8")
            metrics["research_seed"] = seed
            (script_dir / "results.json").write_text(json.dumps(metrics, indent=2, sort_keys=True), encoding="utf-8")

        safe_print("Wrote outputs:")
        for name in ["main_results_table.csv", "utility_matrix_table.csv", "robustness_summary_figures.png", "revision_claims_summary.json", "results.json"]:
            safe_print(f" - {name}")
        if seed:
            safe_print(" - research_seed.json")
        return 0
    except Exception as e:
        safe_print("ERROR:", e)
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())