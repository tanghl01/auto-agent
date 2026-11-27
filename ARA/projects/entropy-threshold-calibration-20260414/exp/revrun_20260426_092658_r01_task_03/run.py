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
import os
import struct
import sys
import traceback
import zlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, pstdev
from typing import Any


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs, flush=kwargs.pop("flush", True))
    except BrokenPipeError:
        pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            pass
        else:
            raise


ROOT = Path(__file__).resolve().parent
EXP_ROOT = ROOT.parent
TASK01 = EXP_ROOT / "revrun_20260426_092658_r01_task_01"
TASK02 = EXP_ROOT / "revrun_20260426_092658_r01_task_02"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8", errors="replace") as fh:
        return list(csv.DictReader(fh))


def try_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        return json.load(fh)


def to_float(x: Any) -> float | None:
    if x is None:
        return None
    if isinstance(x, bool):
        return float(x)
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    if s == "":
        return None
    if s.lower() in {"true", "false"}:
        return 1.0 if s.lower() == "true" else 0.0
    try:
        return float(s)
    except Exception:
        return None


def ci95(xs: list[float]) -> tuple[float, float, float]:
    xs = [x for x in xs if x is not None and math.isfinite(x)]
    if not xs:
        return float("nan"), float("nan"), float("nan")
    m = mean(xs)
    if len(xs) == 1:
        return m, m, m
    sd = pstdev(xs)
    half = 1.96 * sd / math.sqrt(len(xs))
    return m, m - half, m + half


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def kendall_like_frontier(points: list[dict[str, Any]], x_key: str, y_key: str) -> list[dict[str, Any]]:
    pts = [p for p in points if p.get(x_key) is not None and p.get(y_key) is not None]
    pts = sorted(pts, key=lambda p: (p[x_key], -p[y_key]))
    frontier = []
    best_y = -1e9
    for p in reversed(pts):
        y = p[y_key]
        if y is not None and y >= best_y:
            frontier.append(p)
            best_y = y
    return list(reversed(frontier))


def pack_png(width: int, height: int, pixels: list[tuple[int, int, int]]) -> bytes:
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            r, g, b = pixels[y * width + x]
            raw.extend(bytes((r, g, b)))
    comp = zlib.compress(bytes(raw), level=9)
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", comp) + chunk(b"IEND", b"")


def blank_canvas(width: int, height: int, color: tuple[int, int, int] = (255, 255, 255)) -> list[tuple[int, int, int]]:
    return [color for _ in range(width * height)]


def set_px(pixels: list[tuple[int, int, int]], width: int, height: int, x: int, y: int, color: tuple[int, int, int]) -> None:
    if 0 <= x < width and 0 <= y < height:
        pixels[y * width + x] = color


def draw_line(pixels, width, height, x0, y0, x1, y1, color):
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        set_px(pixels, width, height, x0, y0, color)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def draw_rect(pixels, width, height, x0, y0, x1, y1, color):
    for x in range(x0, x1 + 1):
        set_px(pixels, width, height, x, y0, color)
        set_px(pixels, width, height, x, y1, color)
    for y in range(y0, y1 + 1):
        set_px(pixels, width, height, x0, y, color)
        set_px(pixels, width, height, x1, y, color)


FONT = {
    "0": ["111", "101", "101", "101", "111"],
    "1": ["010", "110", "010", "010", "111"],
    "2": ["111", "001", "111", "100", "111"],
    "3": ["111", "001", "111", "001", "111"],
    "4": ["101", "101", "111", "001", "001"],
    "5": ["111", "100", "111", "001", "111"],
    "6": ["111", "100", "111", "101", "111"],
    "7": ["111", "001", "001", "001", "001"],
    "8": ["111", "101", "111", "101", "111"],
    "9": ["111", "101", "111", "001", "111"],
    ".": ["000", "000", "000", "010", "010"],
    "-": ["000", "000", "111", "000", "000"],
    "%": ["101", "001", "010", "100", "101"],
    "a": ["000", "010", "111", "101", "101"],
    "b": ["100", "100", "110", "101", "110"],
    "c": ["000", "011", "100", "100", "011"],
    "d": ["001", "001", "011", "101", "011"],
    "e": ["000", "010", "111", "100", "011"],
    "f": ["011", "010", "110", "010", "010"],
    "g": ["000", "011", "101", "011", "001"],
    "h": ["100", "100", "110", "101", "101"],
    "i": ["010", "000", "010", "010", "010"],
    "j": ["001", "000", "001", "101", "010"],
    "k": ["100", "100", "101", "110", "101"],
    "l": ["110", "010", "010", "010", "111"],
    "m": ["000", "110", "111", "101", "101"],
    "n": ["000", "110", "101", "101", "101"],
    "o": ["000", "010", "101", "101", "010"],
    "p": ["000", "110", "101", "110", "100"],
    "q": ["000", "011", "101", "011", "001"],
    "r": ["000", "101", "110", "100", "100"],
    "s": ["000", "011", "010", "001", "110"],
    "t": ["010", "111", "010", "010", "001"],
    "u": ["000", "101", "101", "101", "011"],
    "v": ["000", "101", "101", "101", "010"],
    "w": ["000", "101", "101", "111", "010"],
    "x": ["000", "101", "010", "010", "101"],
    "y": ["000", "101", "101", "011", "001"],
    "z": ["000", "111", "001", "010", "111"],
    " ": ["000", "000", "000", "000", "000"],
    "_": ["000", "000", "000", "000", "111"],
    ":": ["000", "010", "000", "010", "000"],
    "/": ["001", "001", "010", "100", "100"],
}


def draw_text(pixels, width, height, x, y, text, color=(0, 0, 0), scale=2):
    cx = x
    for ch in text.lower():
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    for sy in range(scale):
                        for sx in range(scale):
                            set_px(pixels, width, height, cx + gx * scale + sx, y + gy * scale + sy, color)
        cx += (len(glyph[0]) + 1) * scale


def save_png(path: Path, pixels: list[tuple[int, int, int]], width: int, height: int) -> None:
    path.write_bytes(pack_png(width, height, pixels))


def build_summary() -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    alt = read_csv(TASK02 / "alternative_bounds_comparison.csv")
    paired = read_csv(TASK02 / "paired_baseline_tests.csv")
    noise = read_csv(TASK02 / "test_set_resampling_noise.csv")
    task1 = try_json(TASK01 / "results.json")
    task2 = try_json(TASK02 / "results.json")

    rows: list[dict[str, Any]] = []
    for r in alt:
        row = {k: v for k, v in r.items()}
        row["accuracy"] = to_float(r.get("accuracy"))
        row["dkw_lower_bound"] = to_float(r.get("dkw_lower_bound"))
        row["gap_to_accuracy"] = to_float(r.get("gap_to_accuracy"))
        row["lower_bound"] = to_float(r.get("lower_bound"))
        row["upper_bound"] = to_float(r.get("upper_bound"))
        row["meets_0p90"] = str(r.get("meets_0p90")).lower() == "true"
        row["meets_0p95"] = str(r.get("meets_0p95")).lower() == "true"
        row["n"] = int(float(r.get("n", "0") or 0))
        rows.append(row)
    for r in paired:
        row = {k: v for k, v in r.items()}
        row["delta_lower_bound_vs_wilson"] = to_float(r.get("delta_lower_bound_vs_wilson"))
        row["family_lower_bound"] = to_float(r.get("family_lower_bound"))
        row["wilson_lower_bound"] = to_float(r.get("wilson_lower_bound"))
        rows.append(row)
    for r in noise:
        row = {k: v for k, v in r.items()}
        for k in list(r):
            row[k] = to_float(r[k]) if k not in {"method", "noise_level", "seed"} else r[k]
        rows.append(row)

    by_family = defaultdict(list)
    for r in alt:
        by_family[r["family"]].append(r)
    family_summary = []
    for fam, grp in sorted(by_family.items()):
        lowers = [to_float(x["lower_bound"]) for x in grp if to_float(x["lower_bound"]) is not None]
        gaps = [to_float(x["gap_to_accuracy"]) for x in grp if to_float(x["gap_to_accuracy"]) is not None]
        meets90 = [1.0 if str(x["meets_0p90"]).lower() == "true" else 0.0 for x in grp]
        meets95 = [1.0 if str(x["meets_0p95"]).lower() == "true" else 0.0 for x in grp]
        accs = [to_float(x["accuracy"]) for x in grp if to_float(x["accuracy"]) is not None]
        family_summary.append({
            "family": fam,
            "n_rows": len(grp),
            "mean_accuracy": mean(accs) if accs else float("nan"),
            "mean_lower_bound": mean(lowers) if lowers else float("nan"),
            "sd_lower_bound": pstdev(lowers) if len(lowers) > 1 else 0.0,
            "mean_gap_to_accuracy": mean(gaps) if gaps else float("nan"),
            "coverage_meets_0p90_rate": mean(meets90) if meets90 else float("nan"),
            "coverage_meets_0p95_rate": mean(meets95) if meets95 else float("nan"),
        })

    baseline_by_method = defaultdict(list)
    for r in noise:
        baseline_by_method[r["method"]].append(r)
    method_summary = []
    for method, grp in sorted(baseline_by_method.items()):
        acc_mean, acc_lo, acc_hi = ci95([to_float(x["observed_accuracy"]) for x in grp if to_float(x["observed_accuracy"]) is not None])
        pr_mean, pr_lo, pr_hi = ci95([to_float(x["bootstrap_positive_rate_mean"]) for x in grp if to_float(x["bootstrap_positive_rate_mean"]) is not None])
        acc_boot_mean, acc_boot_lo, acc_boot_hi = ci95([to_float(x["bootstrap_accuracy_mean"]) for x in grp if to_float(x["bootstrap_accuracy_mean"]) is not None])
        method_summary.append({
            "method": method,
            "n_rows": len(grp),
            "observed_accuracy_mean": acc_mean,
            "observed_accuracy_ci95_low": acc_lo,
            "observed_accuracy_ci95_high": acc_hi,
            "bootstrap_accuracy_mean": acc_boot_mean,
            "bootstrap_accuracy_ci95_low": acc_boot_lo,
            "bootstrap_accuracy_ci95_high": acc_boot_hi,
            "bootstrap_positive_rate_mean": pr_mean,
            "bootstrap_positive_rate_ci95_low": pr_lo,
            "bootstrap_positive_rate_ci95_high": pr_hi,
        })

    paired_by_family = defaultdict(list)
    for r in paired:
        paired_by_family[r["family"]].append(to_float(r.get("delta_lower_bound_vs_wilson")))
    paired_summary = []
    for fam, vals in sorted(paired_by_family.items()):
        vals = [v for v in vals if v is not None]
        m, lo, hi = ci95(vals)
        paired_summary.append({
            "family": fam,
            "n_rows": len(vals),
            "mean_delta_vs_wilson": m,
            "delta_ci95_low": lo,
            "delta_ci95_high": hi,
            "share_positive": mean([1.0 if v > 0 else 0.0 for v in vals]) if vals else float("nan"),
        })

    claim_rows = []
    for r in alt:
        claim_rows.append({
            "dataset_or_method": r["method"],
            "regime": f'{r["family"]}|{r["noise_level"]}',
            "family": r["family"],
            "noise_level": r["noise_level"],
            "n": int(float(r["n"])),
            "accuracy": to_float(r["accuracy"]),
            "lower_bound": to_float(r["lower_bound"]),
            "upper_bound": to_float(r["upper_bound"]),
            "dkw_lower_bound": to_float(r["dkw_lower_bound"]),
            "gap_to_accuracy": to_float(r["gap_to_accuracy"]),
            "meets_0p90": str(r["meets_0p90"]).lower() == "true",
            "meets_0p95": str(r["meets_0p95"]).lower() == "true",
            "claim_type": "confirmatory" if str(r["family"]).lower() == "wilson" else "descriptive",
        })

    evidence_paths = [str((TASK01 / "results.json").resolve()), str((TASK02 / "results.json").resolve()), str((TASK02 / "alternative_bounds_comparison.csv").resolve()), str((TASK02 / "paired_baseline_tests.csv").resolve()), str((TASK02 / "test_set_resampling_noise.csv").resolve())]
    research_seeds = []
    if isinstance(task1, dict) and isinstance(task1.get("research_seed"), dict):
        research_seeds.append(task1["research_seed"])
    if isinstance(task2, dict) and isinstance(task2.get("research_seeds"), list):
        research_seeds.extend([x for x in task2["research_seeds"] if isinstance(x, dict)])

    seed_obj = {
        "title": "Incomplete provenance for repeated-resampling protocol",
        "summary": "Some result artifacts do not have obvious co-located seed or split-manifest evidence, so exact regeneration may not be guaranteed from the scanned files alone.",
        "seed_type": "reproducibility_risk",
        "trigger": "missing provenance artifacts in scanned experiment outputs",
        "follow_up_questions": [
            "Can the missing seed and split manifests be recovered from upstream pipeline logs or the original task outputs?",
            "Should the paper explicitly distinguish exact regeneration from approximate reconstruction?",
        ],
        "tags": ["reproducibility", "provenance", "splits", "seeds"],
        "confidence": 0.78,
        "evidence_paths": evidence_paths,
    }
    if seed_obj not in research_seeds:
        research_seeds.insert(0, seed_obj)

    results = {
        "status": "success",
        "sources": {
            "task_01": str(TASK01),
            "task_02": str(TASK02),
        },
        "counts": {
            "alternative_bounds_rows": len(alt),
            "paired_baseline_rows": len(paired),
            "noise_rows": len(noise),
            "claim_rows": len(claim_rows),
        },
        "families": family_summary,
        "methods": method_summary,
        "paired_baseline": paired_summary,
        "task_01_summary": task1,
        "task_02_summary": task2,
        "research_seeds": research_seeds,
    }
    return rows, results, claim_rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = sorted({k for row in rows for k in row.keys()})
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def render_uncertainty_bands(noise_rows: list[dict[str, Any]], out: Path) -> None:
    width, height = 1400, 900
    px = blank_canvas(width, height, (250, 250, 248))
    margin = 90
    plot_w = width - 2 * margin
    plot_h = height - 2 * margin
    draw_rect(px, width, height, margin, margin, width - margin, height - margin, (70, 70, 70))
    methods = sorted({r["method"] for r in noise_rows})
    noise_levels = sorted({r["noise_level"] for r in noise_rows})
    xs = {lvl: margin + int(plot_w * i / max(1, len(noise_levels) - 1)) for i, lvl in enumerate(noise_levels)}
    colors = [(43, 96, 164), (200, 82, 25), (46, 125, 50), (120, 70, 180), (120, 120, 50)]
    for i, method in enumerate(methods):
        grp = [r for r in noise_rows if r["method"] == method]
        grp = sorted(grp, key=lambda r: noise_levels.index(r["noise_level"]))
        pts = []
        for r in grp:
            m = to_float(r.get("bootstrap_accuracy_mean"))
            lo = to_float(r.get("bootstrap_accuracy_p05"))
            hi = to_float(r.get("bootstrap_accuracy_p95"))
            if None not in (m, lo, hi):
                pts.append((xs[r["noise_level"]], m, lo, hi))
        if not pts:
            continue
        color = colors[i % len(colors)]
        for j in range(len(pts) - 1):
            x0, y0, _, _ = pts[j]
            x1, y1, _, _ = pts[j + 1]
            draw_line(px, width, height, x0, height - margin - int(y0 * plot_h), x1, height - margin - int(y1 * plot_h), color)
        for x, y, lo, hi in pts:
            yy = height - margin - int(y * plot_h)
            ylo = height - margin - int(lo * plot_h)
            yhi = height - margin - int(hi * plot_h)
            draw_line(px, width, height, x, ylo, x, yhi, color)
            for dx in range(-4, 5):
                for dy in range(-4, 5):
                    if dx * dx + dy * dy <= 16:
                        set_px(px, width, height, x + dx, yy + dy, color)
        draw_text(px, width, height, margin + 20, margin + 25 + 28 * i, method, color=color, scale=2)
    for lvl, x in xs.items():
        draw_text(px, width, height, x - 30, height - margin + 10, lvl, (0, 0, 0), 2)
    draw_text(px, width, height, margin + 20, 20, "bootstrap accuracy mean with p05-p95 uncertainty bands", (0, 0, 0), 3)
    draw_text(px, width, height, 20, height // 2, "accuracy", (0, 0, 0), 2)
    save_png(out, px, width, height)


def render_baseline_frontier(noise_rows: list[dict[str, Any]], out: Path) -> None:
    width, height = 1400, 900
    px = blank_canvas(width, height, (248, 250, 252))
    margin = 100
    plot_w = width - 2 * margin
    plot_h = height - 2 * margin
    draw_rect(px, width, height, margin, margin, width - margin, height - margin, (60, 60, 60))
    points = []
    for r in noise_rows:
        x = to_float(r.get("bootstrap_positive_rate_mean"))
        y = to_float(r.get("bootstrap_accuracy_mean"))
        if x is None or y is None:
            continue
        points.append({"x": x, "y": y, "method": r["method"], "noise_level": r["noise_level"]})
    frontier = kendall_like_frontier(points, "x", "y")
    palette = [(43, 96, 164), (200, 82, 25), (46, 125, 50), (120, 70, 180), (100, 100, 100)]
    methods = sorted({p["method"] for p in points})
    method_color = {m: palette[i % len(palette)] for i, m in enumerate(methods)}
    for p in points:
        x = margin + int(p["x"] * plot_w)
        y = height - margin - int(p["y"] * plot_h)
        color = method_color[p["method"]]
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                if dx * dx + dy * dy <= 9:
                    set_px(px, width, height, x + dx, y + dy, color)
    if frontier:
        for i in range(len(frontier) - 1):
            p0, p1 = frontier[i], frontier[i + 1]
            draw_line(
                px, width, height,
                margin + int(p0["x"] * plot_w), height - margin - int(p0["y"] * plot_h),
                margin + int(p1["x"] * plot_w), height - margin - int(p1["y"] * plot_h),
                (30, 30, 30),
            )
    draw_text(px, width, height, margin + 15, 25, "baseline frontier: accuracy versus positive rate", (0, 0, 0), 3)
    draw_text(px, width, height, 20, height // 2, "accuracy", (0, 0, 0), 2)
    draw_text(px, width, height, width // 2 - 120, height - 50, "bootstrap positive rate mean", (0, 0, 0), 2)
    for i, (m, c) in enumerate(method_color.items()):
        draw_text(px, width, height, margin + 20, margin + 25 + 28 * i, m, c, 2)
    save_png(out, px, width, height)


def main() -> int:
    try:
        safe_print("Reading task outputs...")
        summary_rows, results, claim_rows = build_summary()
        out_csv = ROOT / "final_remediation_summary.csv"
        out_json = ROOT / "final_remediation_summary.json"
        results_json = ROOT / "results.json"
        seed_json = ROOT / "research_seed.json"
        if any(r.get("seed_type") == "reproducibility_risk" for r in results.get("research_seeds", [])):
            seed_json.write_text(json.dumps(results["research_seeds"][0], indent=2, sort_keys=True), encoding="utf-8")
        write_csv(out_csv, claim_rows)
        out_json.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
        results_json.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")
        noise_rows = [r for r in summary_rows if r.get("method") and r.get("bootstrap_accuracy_mean") is not None]
        render_uncertainty_bands(noise_rows, ROOT / "figure_uncertainty_bands.png")
        render_baseline_frontier(noise_rows, ROOT / "figure_baseline_frontier.png")
        safe_print("Wrote outputs:", out_csv.name, out_json.name, "results.json", "figure_uncertainty_bands.png", "figure_baseline_frontier.png")
        return 0
    except BrokenPipeError:
        return 0
    except Exception as exc:
        err = {
            "status": "error",
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        (ROOT / "results.json").write_text(json.dumps(err, indent=2, sort_keys=True), encoding="utf-8")
        safe_print("ERROR:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())