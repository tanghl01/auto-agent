"""
Generate publication-quality figures for the temperature-task interaction paper.

Outputs:
  - figures/quality_by_task.png
  - figures/mechanism_diagnostics.png
"""

from __future__ import annotations

import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import matplotlib.ticker as mticker


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)


TASK_ORDER = ["math", "json", "creative"]
TASK_LABELS = {"math": "Math", "json": "JSON", "creative": "Creative"}
TASK_COLORS = {
    "math": "#1f77b4",
    "json": "#ff8c1a",
    "creative": "#2ca25f",
}
TASK_LIGHT = {
    "math": "#7fb3d5",
    "json": "#f7c57a",
    "creative": "#8fd19e",
}
COMPLEXITY_ORDER = ["low", "medium", "high", "very_high"]
COMPLEXITY_LABELS = {
    "low": "low",
    "medium": "med",
    "high": "high",
    "very_high": "v.high",
}
TEMPERATURES = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
TEMP_LABELS = ["0.0", "0.2", "0.4", "0.6", "0.8", "1.0"]


def configure_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.size": 11,
            "axes.linewidth": 0.8,
            "axes.edgecolor": "#2b2b2b",
            "axes.labelcolor": "#222222",
            "xtick.color": "#2b2b2b",
            "ytick.color": "#2b2b2b",
            "text.color": "#222222",
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "legend.frameon": False,
            "legend.fontsize": 9.5,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.08,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def read_json(path: Path):
    with path.open() as f:
        return json.load(f)


def as_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"na", "nan", "none", "null"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def safe_mean(values: list[float]) -> float:
    return statistics.mean(values) if values else float("nan")


def safe_min(values: list[float]) -> float:
    return min(values) if values else float("nan")


def safe_max(values: list[float]) -> float:
    return max(values) if values else float("nan")


def group_numeric(
    rows: list[dict[str, str]],
    key_fields: list[str],
    value_fields: list[str],
) -> dict[tuple, dict[str, list[float]]]:
    grouped: dict[tuple, dict[str, list[float]]] = defaultdict(
        lambda: {field: [] for field in value_fields}
    )
    for row in rows:
        key = tuple(row[field] for field in key_fields)
        bucket = grouped[key]
        for field in value_fields:
            value = as_float(row.get(field))
            if value is not None:
                bucket[field].append(value)
    return grouped


def summarize_grouped(
    grouped: dict[tuple, dict[str, list[float]]]
) -> dict[tuple, dict[str, dict[str, float]]]:
    summary: dict[tuple, dict[str, dict[str, float]]] = {}
    for key, fields in grouped.items():
        summary[key] = {}
        for field, values in fields.items():
            if values:
                summary[key][field] = {
                    "mean": safe_mean(values),
                    "min": safe_min(values),
                    "max": safe_max(values),
                    "n": float(len(values)),
                }
    return summary


def load_baseline_metrics(
    project_root: Path,
    quality_rows: list[dict[str, str]],
    diversity_rows: list[dict[str, str]],
) -> list[dict[str, float]]:
    baseline_path = project_root / "exp/rev01_task_01/baseline_metrics.csv"
    if baseline_path.exists():
        rows = read_csv_rows(baseline_path)
        required = {"task_type", "complexity", "temperature"}
        if required.issubset(rows[0].keys() if rows else set()):
            return [
                {
                    "task_type": row["task_type"],
                    "complexity": row["complexity"],
                    "temperature": as_float(row["temperature"]),
                    "Q": as_float(row.get("Q")),
                    "D": as_float(row.get("D")),
                    "U": as_float(row.get("U")),
                    "mean_sigma": as_float(row.get("mean_sigma")),
                    "mean_latent_quality_q": as_float(row.get("mean_latent_quality_q")),
                }
                for row in rows
            ]

    # Fallback: aggregate from the raw quality/diversity tables if the baseline
    # summary file is unavailable.
    quality_grouped = summarize_grouped(
        group_numeric(quality_rows, ["task_type", "complexity", "temperature"], ["quality_score"])
    )
    diversity_grouped = summarize_grouped(
        group_numeric(
            diversity_rows,
            ["task_type", "complexity", "temperature"],
            ["semantic_diversity", "distinct_n", "self_bleu"],
        )
    )

    merged: list[dict[str, float]] = []
    for key, qstats in quality_grouped.items():
        task, complexity, temperature = key
        dstats = diversity_grouped.get(key, {})
        q_mean = qstats["quality_score"]["mean"]
        d_mean = dstats.get("semantic_diversity", {}).get("mean", float("nan"))
        merged.append(
            {
                "task_type": task,
                "complexity": complexity,
                "temperature": as_float(temperature),
                "Q": q_mean,
                "D": d_mean,
                "U": q_mean * d_mean if not math.isnan(q_mean) and not math.isnan(d_mean) else float("nan"),
                "mean_sigma": float("nan"),
                "mean_latent_quality_q": q_mean,
            }
        )
    return merged


def aggregate_task_curves(
    baseline_rows: list[dict[str, float]]
) -> dict[str, dict[float, dict[str, dict[str, float]]]]:
    grouped: dict[tuple[str, str, float], dict[str, list[float]]] = defaultdict(
        lambda: {"Q": [], "U": [], "D": [], "mean_sigma": [], "mean_latent_quality_q": []}
    )
    for row in baseline_rows:
        task = row["task_type"]
        complexity = row["complexity"]
        temperature = row["temperature"]
        key = (task, complexity, temperature)
        for field in ["Q", "U", "D", "mean_sigma", "mean_latent_quality_q"]:
            value = row.get(field)
            if value is not None and not math.isnan(value):
                grouped[key][field].append(value)

    collapsed: dict[tuple[str, str, float], dict[str, float]] = {}
    for key, fields in grouped.items():
        collapsed[key] = {
            field: safe_mean(values)
            for field, values in fields.items()
            if values
        }

    task_curves: dict[str, dict[float, dict[str, list[float]]]] = {
        task: {
            temp: {"Q": [], "U": [], "D": [], "mean_sigma": [], "mean_latent_quality_q": []}
            for temp in TEMPERATURES
        }
        for task in TASK_ORDER
    }
    for (task, _complexity, temperature), values in collapsed.items():
        if task not in task_curves or temperature not in task_curves[task]:
            continue
        for field in task_curves[task][temperature]:
            value = values.get(field)
            if value is not None and not math.isnan(value):
                task_curves[task][temperature][field].append(value)

    summary: dict[str, dict[float, dict[str, dict[str, float]]]] = {
        task: {} for task in TASK_ORDER
    }
    for task, temp_map in task_curves.items():
        for temp, field_map in temp_map.items():
            summary[task][temp] = {}
            for field, values in field_map.items():
                if values:
                    summary[task][temp][field] = {
                        "mean": safe_mean(values),
                        "min": safe_min(values),
                        "max": safe_max(values),
                        "n": float(len(values)),
                    }
    return summary


def compute_cliff(series: list[float], temperatures: list[float], baseline_ratio: float = 0.8):
    if not series:
        return None
    baseline = series[0]
    if baseline is None or math.isnan(baseline):
        return None
    threshold = baseline * baseline_ratio
    for temp, value in zip(temperatures, series):
        if value is not None and not math.isnan(value) and value <= threshold:
            return temp
    return None


def best_temperature(series: list[float], temperatures: list[float]):
    valid = [
        (temp, value)
        for temp, value in zip(temperatures, series)
        if value is not None and not math.isnan(value)
    ]
    if not valid:
        return None, None
    temp, value = max(valid, key=lambda pair: pair[1])
    return temp, value


def compute_task_summary(task_curves: dict[str, dict[float, dict[str, dict[str, float]]]]):
    out = {}
    for task in TASK_ORDER:
        temps = TEMPERATURES
        q_series = [task_curves[task][temp]["Q"]["mean"] for temp in temps]
        u_series = [task_curves[task][temp]["U"]["mean"] for temp in temps]
        d_series = [task_curves[task][temp]["D"]["mean"] for temp in temps]
        cliff = compute_cliff(q_series, temps)
        best_u_temp, best_u = best_temperature(u_series, temps)
        out[task] = {
            "temps": temps,
            "Q": q_series,
            "U": u_series,
            "D": d_series,
            "cliff": cliff,
            "best_u_temp": best_u_temp,
            "best_u": best_u,
        }
    return out


def task_cliff_label(cliff):
    if cliff is None:
        return "no cliff"
    return f"80% cliff: T≈{cliff:.1f}"


def create_quality_by_task_figure(task_summary: dict[str, dict[str, list[float]]]) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.9), sharex=True)

    quality_proxy = Line2D([0], [0], color="#333333", lw=2.2, linestyle="-")
    utility_proxy = Line2D([0], [0], color="#333333", lw=2.2, linestyle="--")
    band_proxy = Patch(facecolor="#666666", alpha=0.14, edgecolor="none")
    fig.legend(
        [quality_proxy, utility_proxy, band_proxy],
        ["Mean quality", "Mean utility", "Complexity range"],
        loc="lower center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, -0.01),
    )

    for ax, task in zip(axes, TASK_ORDER):
        color = TASK_COLORS[task]
        light = TASK_LIGHT[task]
        temps = task_summary[task]["temps"]
        q_series = task_summary[task]["Q"]
        u_series = task_summary[task]["U"]
        cliff = task_summary[task]["cliff"]
        best_u_temp = task_summary[task]["best_u_temp"]
        best_u = task_summary[task]["best_u"]

        q_low = []
        q_high = []
        u_low = []
        u_high = []
        for temp in temps:
            q_stats = task_summary[task]["Q_stats"][temp]
            u_stats = task_summary[task]["U_stats"][temp]
            q_low.append(q_stats["min"])
            q_high.append(q_stats["max"])
            u_low.append(u_stats["min"])
            u_high.append(u_stats["max"])

        ax2 = ax.twinx()

        ax.fill_between(temps, q_low, q_high, color=light, alpha=0.18, linewidth=0)
        ax2.fill_between(temps, u_low, u_high, color=light, alpha=0.10, linewidth=0)

        ax.plot(temps, q_series, color=color, lw=2.2, marker="o", ms=4.6)
        ax2.plot(temps, u_series, color=color, lw=2.0, linestyle="--", marker="s", ms=4.0)

        if best_u_temp is not None and best_u is not None:
            ax2.scatter([best_u_temp], [best_u], marker="*", s=110, color=color, edgecolors="white", linewidths=0.6, zorder=5)

        if cliff is not None:
            ax.axvline(cliff, color="#6f6f6f", lw=1.0, linestyle=":", alpha=0.75)
        ax.text(
            0.02,
            0.97,
            task_cliff_label(cliff),
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=8.5,
            color="#555555",
        )

        ax.set_title(TASK_LABELS[task], fontsize=12, fontweight="bold", loc="left")
        ax.set_xlabel("Temperature")
        ax.set_xlim(-0.02, 1.02)
        ax.set_xticks(TEMPERATURES)
        ax.set_xticklabels(TEMP_LABELS)
        ax.yaxis.set_major_locator(mticker.MultipleLocator(0.2))
        ax2.yaxis.set_major_locator(mticker.MultipleLocator(0.1))
        ax.set_ylim(0.0, 1.05)
        ax2.set_ylim(0.0, 0.45)
        ax.set_ylabel("Quality")
        if task == "creative":
            ax2.set_ylabel("Utility")
        else:
            ax2.set_ylabel("")
        ax.grid(axis="y", color="#d9d9d9", linewidth=0.6, alpha=0.8)
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax2.spines["top"].set_visible(False)

    axes[0].set_ylabel("Quality")
    axes[1].set_ylabel("Quality")
    axes[2].set_ylabel("Quality")
    fig.suptitle(
        "Task-specific temperature effects on quality and utility",
        fontsize=13,
        y=1.02,
    )
    fig.savefig(figures_dir / "quality_by_task.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_matrix(
    source: dict[str, dict[str, dict[str, float]]],
    metric: str,
) -> list[list[float]]:
    matrix: list[list[float]] = []
    for task in TASK_ORDER:
        row = []
        for complexity in COMPLEXITY_ORDER:
            cell = source.get(f"{task}_{complexity}", {})
            row.append(cell.get(metric, float("nan")))
        matrix.append(row)
    return matrix


def heatmap(
    ax,
    data: list[list[float]],
    xlabels: list[str],
    ylabels: list[str],
    cmap,
    vmin: float,
    vmax: float,
    title: str,
    cbar_label: str,
    fmt: str = "{:.1f}",
    nan_label: str = "—",
):
    numeric = np.array(
        [
            [
                float("nan")
                if value is None or (isinstance(value, float) and math.isnan(value))
                else float(value)
                for value in row
            ]
            for row in data
        ],
        dtype=float,
    )
    im = ax.imshow(numeric, cmap=cmap, vmin=vmin, vmax=vmax, aspect="equal")
    ax.set_xticks(range(len(xlabels)))
    ax.set_xticklabels(xlabels)
    ax.set_yticks(range(len(ylabels)))
    ax.set_yticklabels(ylabels)
    ax.set_title(title, fontsize=11, fontweight="bold", loc="left")
    for i, row in enumerate(data):
        for j, value in enumerate(row):
            if value is None or (isinstance(value, float) and math.isnan(value)):
                text = nan_label
                color = "#555555"
            else:
                text = fmt.format(value)
                color = "white" if value >= (vmin + vmax) / 2 else "#222222"
            ax.text(j, i, text, ha="center", va="center", fontsize=8.5, color=color)
    cbar = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label(cbar_label, fontsize=9)
    cbar.ax.tick_params(labelsize=8)
    ax.tick_params(axis="x", labelsize=8.5)
    ax.tick_params(axis="y", labelsize=8.5)
    return im


def create_mechanism_diagnostics(
    anova_results: dict,
    cliffs: dict,
    optimal: dict,
    baseline_rows: list[dict[str, float]],
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(13.8, 10.2), constrained_layout=True)

    # (a) Effect sizes
    ax = axes[0, 0]
    effect_sizes = anova_results.get("effect_sizes_eta_squared", {})
    effect_items = [
        ("Task type", effect_sizes.get("task_type", float("nan")), TASK_COLORS["creative"]),
        ("Temperature", effect_sizes.get("temperature", float("nan")), TASK_COLORS["math"]),
        ("Complexity", effect_sizes.get("complexity", float("nan")), TASK_COLORS["json"]),
    ]
    effect_items = sorted(effect_items, key=lambda item: item[1], reverse=True)
    labels = [item[0] for item in effect_items]
    values = [item[1] for item in effect_items]
    colors = [item[2] for item in effect_items]
    bars = ax.barh(labels[::-1], values[::-1], color=colors[::-1], edgecolor="white", linewidth=0.7)
    for bar, value in zip(bars, values[::-1]):
        ax.text(
            bar.get_width() + 0.01,
            bar.get_y() + bar.get_height() / 2,
            f"{value:.3f}",
            va="center",
            fontsize=9,
        )
    ax.set_xlim(0, 0.45)
    ax.xaxis.set_major_locator(mticker.MultipleLocator(0.1))
    ax.set_xlabel(r"Partial effect size ($\eta^2$)")
    ax.set_title("(a) Main effects", fontsize=11, fontweight="bold", loc="left")
    interaction = anova_results.get("task_x_temperature", {})
    ax.text(
        0.98,
        0.06,
        f"Task×Temp: F={interaction.get('F', 'NA')}, p={interaction.get('p', 'NA')}",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.5,
        color="#555555",
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # (b) Cliff temperatures
    ax = axes[0, 1]
    cliff_matrix = make_matrix(cliffs, "cliff_temperature")
    cliff_cmap = LinearSegmentedColormap.from_list(
        "cliff_blue",
        ["#f7fbff", "#c6dbef", "#6baed6", "#2171b5"],
        N=256,
    )
    heatmap(
        ax,
        cliff_matrix,
        [COMPLEXITY_LABELS[c] for c in COMPLEXITY_ORDER],
        [TASK_LABELS[t] for t in TASK_ORDER],
        cliff_cmap,
        vmin=0.0,
        vmax=1.0,
        title="(b) 80% quality cliff by family",
        cbar_label="Cliff temperature",
        fmt="{:.1f}",
    )

    # (c) Optimal temperatures
    ax = axes[1, 0]
    optimal_matrix = make_matrix(optimal, "optimal_temperature")
    opt_cmap = LinearSegmentedColormap.from_list(
        "opt_blue",
        ["#ffffff", "#dce9f7", "#9ecae1", "#3182bd"],
        N=256,
    )
    heatmap(
        ax,
        optimal_matrix,
        [COMPLEXITY_LABELS[c] for c in COMPLEXITY_ORDER],
        [TASK_LABELS[t] for t in TASK_ORDER],
        opt_cmap,
        vmin=0.0,
        vmax=1.0,
        title="(c) Utility-optimal temperature",
        cbar_label="Best T",
        fmt="{:.1f}",
    )

    # (d) Latent quality reference vs observed quality
    ax = axes[1, 1]
    task_series: dict[str, dict[float, dict[str, list[float]]]] = defaultdict(
        lambda: defaultdict(lambda: {"Q": [], "mean_latent_quality_q": []})
    )
    for row in baseline_rows:
        task = row["task_type"]
        temp = row["temperature"]
        q = row.get("Q")
        latent = row.get("mean_latent_quality_q")
        if q is not None and latent is not None and not math.isnan(q) and not math.isnan(latent):
            task_series[task][temp]["Q"].append(q)
            task_series[task][temp]["mean_latent_quality_q"].append(latent)

    for task in TASK_ORDER:
        temps = sorted(task_series[task].keys())
        xs = [safe_mean(task_series[task][temp]["mean_latent_quality_q"]) for temp in temps]
        ys = [safe_mean(task_series[task][temp]["Q"]) for temp in temps]
        ax.plot(xs, ys, color=TASK_COLORS[task], lw=2.0, marker="o", ms=4.8, label=TASK_LABELS[task])
        if xs and ys:
            ax.annotate(
                "T=0",
                xy=(xs[0], ys[0]),
                xytext=(-12, 5),
                textcoords="offset points",
                fontsize=8,
                color=TASK_COLORS[task],
            )
            ax.annotate(
                "T=1",
                xy=(xs[-1], ys[-1]),
                xytext=(4, -7),
                textcoords="offset points",
                fontsize=8,
                color=TASK_COLORS[task],
            )

    x_vals = [as_float(row.get("mean_latent_quality_q")) for row in baseline_rows if as_float(row.get("mean_latent_quality_q")) is not None]
    y_vals = [as_float(row.get("Q")) for row in baseline_rows if as_float(row.get("Q")) is not None]
    if x_vals and y_vals:
        lo = min(min(x_vals), min(y_vals))
        hi = max(max(x_vals), max(y_vals))
        ax.plot([lo, hi], [lo, hi], linestyle="--", color="#777777", lw=1.0, alpha=0.75)
    ax.set_xlabel("Mean latent quality $q$")
    ax.set_ylabel("Observed quality $Q$")
    ax.set_title("(d) Simulator reference calibration", fontsize=11, fontweight="bold", loc="left")
    ax.legend(loc="lower right", fontsize=8.5)
    ax.set_xlim(0.0, 1.02)
    ax.set_ylim(0.0, 1.02)
    ax.xaxis.set_major_locator(mticker.MultipleLocator(0.2))
    ax.yaxis.set_major_locator(mticker.MultipleLocator(0.2))
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(color="#d9d9d9", linewidth=0.6, alpha=0.8)
    ax.set_axisbelow(True)

    fig.savefig(figures_dir / "mechanism_diagnostics.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    configure_style()

    quality_path = project_root / "exp/results/quality_metrics.csv"
    diversity_path = project_root / "exp/results/diversity_metrics.csv"
    anova_path = project_root / "exp/results/anova_results.json"
    cliffs_path = project_root / "exp/results/quality_cliffs.json"
    optimal_path = project_root / "exp/results/optimal_temperatures.json"

    quality_rows = read_csv_rows(quality_path)
    diversity_rows = read_csv_rows(diversity_path)
    baseline_rows = load_baseline_metrics(project_root, quality_rows, diversity_rows)

    task_curves = aggregate_task_curves(baseline_rows)
    task_summary = compute_task_summary(task_curves)

    for task in TASK_ORDER:
        task_summary[task]["Q_stats"] = {temp: task_curves[task][temp]["Q"] for temp in TEMPERATURES}
        task_summary[task]["U_stats"] = {temp: task_curves[task][temp]["U"] for temp in TEMPERATURES}

    anova_results = read_json(anova_path)
    cliffs = read_json(cliffs_path)
    optimal = read_json(optimal_path)

    create_quality_by_task_figure(task_summary)
    create_mechanism_diagnostics(anova_results, cliffs, optimal, baseline_rows)


if __name__ == "__main__":
    main()
