from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.ticker import PercentFormatter


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

RESULTS_SUMMARY_PATH = project_root / "exp/results_summary.json"
STATUS_PATH = project_root / "exp/rev01_task_01/.ara_codex_status.json"
ARTIFACT_SCHEMA_SUMMARY_PATH = project_root / "exp/rev01_task_01/artifact_schema_summary.csv"
AUDIT_LOG_PATH = project_root / "exp/rev01_task_01/audit_log.csv"
BASELINE_COMPARISON_PATH = project_root / "exp/rev01_task_01/baseline_comparison.csv"
METHOD_LEVEL_SUMMARY_PATH = project_root / "exp/rev01_task_01/method_level_summary.csv"
METHOD_SUMMARY_PATH = project_root / "exp/rev01_task_01/method_summary.csv"

QUALITY_OUTPUT_PATH = figures_dir / "quality_by_task.png"
DIAGNOSTIC_OUTPUT_PATH = figures_dir / "mechanism_diagnostics.png"

METHOD_ORDER = [
    "raw_max_probability",
    "raw_margin",
    "temperature_scaling",
    "vector_scaling",
    "classwise_zscore",
    "classwise_quantile",
]
METHOD_LABELS = {
    "raw_max_probability": "Raw max probability",
    "raw_margin": "Raw margin",
    "temperature_scaling": "Temperature scaling",
    "vector_scaling": "Vector scaling",
    "classwise_zscore": "Classwise z-score",
    "classwise_quantile": "Classwise quantile",
}
METHOD_COLORS = {
    "raw_max_probability": "#2F6DA3",
    "raw_margin": "#6EA5D7",
    "temperature_scaling": "#E38D2C",
    "vector_scaling": "#C36B1D",
    "classwise_zscore": "#3E8E5A",
    "classwise_quantile": "#1E6B45",
}
DETAILED_METHOD_ORDER = [
    "temperature_scaling_maxprob",
    "classwise_zscore_maxprob",
    "classwise_percentile_maxprob",
    "temperature_scaling_margin",
    "classwise_zscore_margin",
    "classwise_percentile_margin",
]
DETAILED_METHOD_LABELS = {
    "temperature_scaling_maxprob": "Temp. scaling (max prob.)",
    "classwise_zscore_maxprob": "Classwise z-score (max prob.)",
    "classwise_percentile_maxprob": "Classwise quantile (max prob.)",
    "temperature_scaling_margin": "Temp. scaling (margin)",
    "classwise_zscore_margin": "Classwise z-score (margin)",
    "classwise_percentile_margin": "Classwise quantile (margin)",
}
RAW_BASELINES = {
    "max_probability": "raw_max_probability",
    "margin": "raw_margin",
}


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Times", "Nimbus Roman", "DejaVu Serif"],
            "mathtext.fontset": "dejavuserif",
            "axes.titlesize": 12.5,
            "axes.titleweight": "semibold",
            "axes.labelsize": 11,
            "axes.linewidth": 0.9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.axisbelow": True,
            "grid.color": "#D8DEE8",
            "grid.linewidth": 0.65,
            "grid.alpha": 0.9,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "legend.fontsize": 8.8,
            "legend.frameon": False,
            "legend.handlelength": 2.4,
            "lines.linewidth": 2.1,
            "savefig.dpi": 300,
            "savefig.bbox": "tight",
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )


def ensure_exists(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Required artifact does not exist: {path}")


def ensure_columns(fieldnames: list[str] | None, required: list[str], path: Path) -> None:
    missing = [column for column in required if not fieldnames or column not in fieldnames]
    if missing:
        raise ValueError(f"Missing required columns {missing} in {path}")


def load_json(path: Path) -> dict:
    ensure_exists(path)
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected a top-level JSON object in {path}")
    return data


def load_csv_rows(path: Path, required: list[str]) -> tuple[list[dict[str, str]], list[str]]:
    ensure_exists(path)
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fieldnames = list(reader.fieldnames or [])
    ensure_columns(fieldnames, required, path)
    return rows, fieldnames


def safe_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed):
        return None
    return parsed


def safe_int(value: object) -> int | None:
    numeric = safe_float(value)
    if numeric is None:
        return None
    return int(round(numeric))


def safe_bool(value: object) -> bool | None:
    if value in (None, ""):
        return None
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def sort_methods(methods: list[str]) -> list[str]:
    return sorted(methods, key=lambda m: (METHOD_ORDER.index(m) if m in METHOD_ORDER else 999, m))


def sort_detailed_methods(methods: list[str]) -> list[str]:
    return sorted(methods, key=lambda m: (DETAILED_METHOD_ORDER.index(m) if m in DETAILED_METHOD_ORDER else 999, m))


def extract_threshold_columns(fieldnames: list[str], primary_prefix: str, fallback_prefix: str) -> list[tuple[float, str]]:
    chosen: list[tuple[float, str]] = []
    for prefix in (primary_prefix, fallback_prefix):
        chosen.clear()
        for column in fieldnames:
            if column.startswith(prefix):
                suffix = column[len(prefix) :]
                threshold = safe_float(suffix)
                if threshold is not None:
                    chosen.append((threshold, column))
        if chosen:
            chosen.sort(key=lambda item: item[0])
            return chosen
    raise ValueError(f"Could not find columns matching {primary_prefix} or {fallback_prefix}")


def short_dataset_label(slug: str) -> str:
    label = slug.replace("41027-", "").replace("40670-", "").replace("40499-", "").replace("554-", "")
    if len(label) <= 18:
        return label
    return label[:15] + "..."


def mean(values: list[float]) -> float | None:
    clean = [value for value in values if value is not None and math.isfinite(value)]
    if not clean:
        return None
    return sum(clean) / len(clean)


def method_summary_to_rows(method_summary_rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    return {row["method"]: row for row in method_summary_rows if row.get("method")}


def build_main_figure(
    results_summary: dict,
    method_summary_rows: list[dict[str, str]],
    method_summary_fields: list[str],
) -> None:
    method_rows = method_summary_to_rows(method_summary_rows)
    available_methods = sort_methods([method for method in method_rows if method in METHOD_LABELS])

    risk_columns = extract_threshold_columns(
        method_summary_fields,
        primary_prefix="mean_risk_at_cov_",
        fallback_prefix="median_risk_at_cov_",
    )
    coverage_columns = extract_threshold_columns(
        method_summary_fields,
        primary_prefix="mean_coverage_at_risk_",
        fallback_prefix="median_coverage_at_risk_",
    )
    aurc_column = "mean_aurc" if "mean_aurc" in method_summary_fields else "median_aurc"
    aurc_secondary = "median_aurc" if aurc_column == "mean_aurc" and "median_aurc" in method_summary_fields else None

    task_info = results_summary.get("tasks", {}).get("task_01", {})
    datasets = task_info.get("datasets", [])
    dataset_count = len(datasets)

    fig, axes = plt.subplots(1, 3, figsize=(18.5, 7.4), constrained_layout=True)

    ax = axes[0]
    for method in available_methods:
        row = method_rows[method]
        xs = [target for target, _ in risk_columns]
        ys = [safe_float(row.get(column)) for _, column in risk_columns]
        ax.plot(
            xs,
            ys,
            marker="o",
            markersize=4.7,
            color=METHOD_COLORS.get(method, "#444444"),
            label=METHOD_LABELS.get(method, method),
        )
    ax.set_title("Selective risk at target coverage")
    ax.set_xlabel("Target coverage")
    ax.set_ylabel("Mean selective risk")
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlim(min(x for x, _ in risk_columns) - 0.01, max(x for x, _ in risk_columns) + 0.005)

    ax = axes[1]
    for method in available_methods:
        row = method_rows[method]
        xs = [target for target, _ in coverage_columns]
        ys = [safe_float(row.get(column)) for _, column in coverage_columns]
        ax.plot(
            xs,
            ys,
            marker="o",
            markersize=4.7,
            color=METHOD_COLORS.get(method, "#444444"),
            label=METHOD_LABELS.get(method, method),
        )
    ax.set_title("Coverage at target risk")
    ax.set_xlabel("Target risk")
    ax.set_ylabel("Mean achievable coverage")
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlim(min(x for x, _ in coverage_columns) - 0.002, max(x for x, _ in coverage_columns) + 0.005)
    ax.set_ylim(0.62, 1.01)

    ax = axes[2]
    aurc_methods = []
    aurc_values = []
    aurc_secondary_values = []
    for method in available_methods:
        aurc = safe_float(method_rows[method].get(aurc_column))
        if aurc is None:
            continue
        aurc_methods.append(method)
        aurc_values.append(aurc)
        aurc_secondary_values.append(safe_float(method_rows[method].get(aurc_secondary)) if aurc_secondary else None)
    order = np.argsort(aurc_values)
    ordered_methods = [aurc_methods[i] for i in order]
    ordered_aurc = [aurc_values[i] for i in order]
    ordered_secondary = [aurc_secondary_values[i] for i in order]
    y_positions = np.arange(len(ordered_methods))
    bar_colors = [METHOD_COLORS.get(method, "#777777") for method in ordered_methods]
    ax.barh(y_positions, ordered_aurc, color=bar_colors, alpha=0.92, height=0.68)
    if aurc_secondary:
        secondary_x = [value if value is not None else np.nan for value in ordered_secondary]
        ax.scatter(secondary_x, y_positions, s=28, color="#1F2D3D", zorder=3, label=aurc_secondary.replace("_", " "))
    ax.set_yticks(y_positions)
    ax.set_yticklabels([METHOD_LABELS.get(method, method) for method in ordered_methods])
    ax.set_title("AURC summary")
    ax.set_xlabel("Mean AURC")
    ax.set_ylabel("")
    ax.invert_yaxis()

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.05))
    fig.suptitle(
        f"Aggregate selective-classification quality across {dataset_count} tabular benchmarks",
        y=1.08,
        fontsize=13.2,
        fontweight="semibold",
    )

    figures_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(QUALITY_OUTPUT_PATH, dpi=300, bbox_inches="tight")
    plt.close(fig)


def infer_score_family(row: dict[str, str]) -> str | None:
    family = row.get("score_family", "")
    if family in RAW_BASELINES:
        return family
    method = row.get("method", "")
    if method.endswith("_margin") or method == "raw_margin":
        return "margin"
    if "maxprob" in method or method == "raw_max_probability":
        return "max_probability"
    return None


def prepare_diagnostic_tables(
    baseline_rows: list[dict[str, str]],
) -> tuple[
    dict[tuple[str, str], float],
    dict[tuple[str, str], float],
    dict[str, dict[str, float]],
    str | None,
    str | None,
]:
    paired_groups: dict[tuple[str, str, str, str], dict[str, dict[str, str]]] = defaultdict(dict)
    aurc_by_dataset_model_method: dict[tuple[str, str, str], list[float]] = defaultdict(list)

    for row in baseline_rows:
        dataset_slug = row.get("dataset_slug", "")
        model_name = row.get("model_name", "")
        method = row.get("method", "")
        target_coverage = row.get("target_coverage", "")
        score_family = infer_score_family(row)
        if not dataset_slug or not model_name or not method or not target_coverage or score_family is None:
            continue
        paired_groups[(dataset_slug, model_name, target_coverage, score_family)][method] = row
        aurc = safe_float(row.get("aurc"))
        if aurc is not None:
            aurc_by_dataset_model_method[(dataset_slug, model_name, method)].append(aurc)

    risk_delta: dict[tuple[str, str], list[float]] = defaultdict(list)
    abs_dev: dict[tuple[str, str], list[float]] = defaultdict(list)
    per_dataset_risk_delta: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

    for (dataset_slug, model_name, target_coverage, score_family), rows_by_method in paired_groups.items():
        baseline_method = RAW_BASELINES.get(score_family)
        baseline_row = rows_by_method.get(baseline_method)
        if baseline_row is None:
            continue
        baseline_risk = safe_float(baseline_row.get("test_selective_risk"))
        for method, row in rows_by_method.items():
            if method == baseline_method:
                continue
            current_risk = safe_float(row.get("test_selective_risk"))
            if baseline_risk is not None and current_risk is not None:
                risk_delta[(method, target_coverage)].append(current_risk - baseline_risk)
                per_dataset_risk_delta[method][dataset_slug].append(current_risk - baseline_risk)
            current_dev = safe_float(row.get("absolute_target_deviation"))
            if current_dev is not None:
                abs_dev[(method, target_coverage)].append(current_dev)

    risk_delta_mean = {key: mean(values) for key, values in risk_delta.items() if mean(values) is not None}
    abs_dev_mean = {key: mean(values) for key, values in abs_dev.items() if mean(values) is not None}

    preferred_pairs = [
        ("classwise_percentile_maxprob", "raw_max_probability", "Classwise quantile vs raw max probability"),
        ("classwise_zscore_maxprob", "raw_max_probability", "Classwise z-score vs raw max probability"),
        ("temperature_scaling_maxprob", "raw_max_probability", "Temperature scaling vs raw max probability"),
    ]
    dataset_aurc_delta: dict[str, dict[str, float]] = {}
    chosen_label = None
    chosen_method = None

    aurc_mean_lookup = {
        key: mean(values)
        for key, values in aurc_by_dataset_model_method.items()
        if mean(values) is not None
    }
    for variant_method, baseline_method, label in preferred_pairs:
        candidate: dict[str, list[float]] = defaultdict(list)
        for (dataset_slug, model_name, method), method_aurc in aurc_mean_lookup.items():
            if method != variant_method:
                continue
            baseline_aurc = aurc_mean_lookup.get((dataset_slug, model_name, baseline_method))
            if baseline_aurc is None:
                continue
            candidate[dataset_slug].append(method_aurc - baseline_aurc)
        if candidate:
            dataset_aurc_delta = {
                dataset_slug: {"delta_aurc": mean(values)}
                for dataset_slug, values in candidate.items()
                if mean(values) is not None
            }
            chosen_label = label
            chosen_method = variant_method
            break

    return risk_delta_mean, abs_dev_mean, dataset_aurc_delta, chosen_label, chosen_method


def draw_heatmap(
    ax: plt.Axes,
    matrix: np.ndarray,
    row_labels: list[str],
    col_labels: list[str],
    cmap: LinearSegmentedColormap,
    title: str,
    cbar_label: str,
    annotate_fmt: str,
    symmetric: bool = False,
) -> None:
    plot_matrix = np.array(matrix, dtype=float)
    finite = plot_matrix[np.isfinite(plot_matrix)]
    if finite.size == 0:
        plot_matrix = np.zeros((len(row_labels), len(col_labels)))
        finite = plot_matrix.ravel()

    if symmetric:
        vmax = float(np.nanmax(np.abs(finite)))
        vmax = max(vmax, 1e-9)
        vmin = -vmax
    else:
        vmin = float(np.nanmin(finite))
        vmax = float(np.nanmax(finite))
        if math.isclose(vmin, vmax):
            vmin -= 1e-9
            vmax += 1e-9

    masked = np.ma.masked_invalid(plot_matrix)
    image = ax.imshow(masked, cmap=cmap, norm=Normalize(vmin=vmin, vmax=vmax), interpolation="nearest")
    ax.set_title(title)
    ax.set_xticks(np.arange(len(col_labels)))
    ax.set_xticklabels(col_labels)
    ax.set_yticks(np.arange(len(row_labels)))
    ax.set_yticklabels(row_labels)
    ax.set_xlabel("Target coverage")
    ax.set_box_aspect(len(row_labels) / max(len(col_labels), 1))
    ax.grid(False)

    for i in range(masked.shape[0]):
        for j in range(masked.shape[1]):
            value = masked[i, j]
            if np.ma.is_masked(value):
                continue
            ax.text(
                j,
                i,
                format(float(value), annotate_fmt),
                ha="center",
                va="center",
                fontsize=8.2,
                color="#1F2D3D",
            )

    cbar = plt.colorbar(image, ax=ax, fraction=0.046, pad=0.03)
    cbar.set_label(cbar_label, fontsize=9)
    cbar.ax.tick_params(labelsize=8.5)


def build_diagnostic_figure(
    results_summary: dict,
    baseline_rows: list[dict[str, str]],
    audit_rows: list[dict[str, str]],
    artifact_schema_rows: list[dict[str, str]],
) -> None:
    risk_delta_mean, abs_dev_mean, dataset_aurc_delta, scatter_label, scatter_method = prepare_diagnostic_tables(baseline_rows)

    dataset_meta = {}
    for dataset in results_summary.get("tasks", {}).get("task_01", {}).get("datasets", []):
        slug = dataset.get("dataset_slug")
        if slug:
            dataset_meta[slug] = {
                "n_rows": safe_int(dataset.get("n_rows")),
                "n_classes": safe_int(dataset.get("n_classes")),
            }

    target_coverages = sorted(
        {
            safe_float(row.get("target_coverage"))
            for row in baseline_rows
            if safe_float(row.get("target_coverage")) is not None
        }
    )
    target_coverage_labels = [f"{coverage:.2f}" for coverage in target_coverages]

    detailed_methods_present = sort_detailed_methods(
        list(
            {
                row.get("method", "")
                for row in baseline_rows
                if row.get("method") and row.get("method") not in {"raw_max_probability", "raw_margin"}
            }
        )
    )
    if not detailed_methods_present:
        detailed_methods_present = DETAILED_METHOD_ORDER[:]

    risk_matrix = []
    dev_matrix = []
    for method in detailed_methods_present:
        risk_row = []
        dev_row = []
        for coverage in target_coverages:
            coverage_key = str(coverage)
            risk_row.append(risk_delta_mean.get((method, coverage_key), np.nan))
            dev_row.append(abs_dev_mean.get((method, coverage_key), np.nan))
        risk_matrix.append(risk_row)
        dev_matrix.append(dev_row)

    fallback_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"fallback": 0, "total": 0})
    for row in audit_rows:
        method = row.get("method", "")
        if not method:
            continue
        fallback_counts[method]["total"] += 1
        if safe_bool(row.get("fallback_used")):
            fallback_counts[method]["fallback"] += 1

    schema_counts: dict[tuple[str, str], int] = defaultdict(int)
    for row in artifact_schema_rows:
        model_family = row.get("model_family", "")
        split = row.get("split", "")
        if model_family and split:
            schema_counts[(model_family, split)] += 1

    fallback_methods = sort_detailed_methods([method for method in fallback_counts if method in detailed_methods_present])
    fallback_rates = []
    fallback_labels = []
    fallback_text = []
    for method in fallback_methods:
        total = fallback_counts[method]["total"]
        fallback = fallback_counts[method]["fallback"]
        if total <= 0:
            continue
        fallback_labels.append(DETAILED_METHOD_LABELS.get(method, method))
        fallback_rates.append(fallback / total)
        fallback_text.append(f"{fallback}/{total}")

    fallback_title = "Fallback rate by variant"
    if schema_counts:
        validation_count = sum(count for (family, split), count in schema_counts.items() if split == "validation")
        test_count = sum(count for (family, split), count in schema_counts.items() if split == "test")
        fallback_title = f"Fallback rate by variant\n(validation artifacts={validation_count}, test artifacts={test_count})"

    fig, axes = plt.subplots(2, 2, figsize=(13.8, 10.6), constrained_layout=True)

    diverging_cmap = LinearSegmentedColormap.from_list(
        "orange_white_blue",
        ["#D87A1C", "#F7F4EE", "#2F6DA3"],
        N=256,
    )
    sequential_cmap = LinearSegmentedColormap.from_list(
        "white_to_green",
        ["#F8FBF8", "#DCEEDF", "#78B386", "#1E6B45"],
        N=256,
    )

    draw_heatmap(
        axes[0, 0],
        np.array(risk_matrix, dtype=float),
        [DETAILED_METHOD_LABELS.get(method, method) for method in detailed_methods_present],
        target_coverage_labels,
        cmap=diverging_cmap,
        title="Risk change relative to score-matched raw baseline",
        cbar_label="Delta selective risk",
        annotate_fmt=".3f",
        symmetric=True,
    )
    axes[0, 0].set_ylabel("Method variant")

    draw_heatmap(
        axes[0, 1],
        np.array(dev_matrix, dtype=float),
        [DETAILED_METHOD_LABELS.get(method, method) for method in detailed_methods_present],
        target_coverage_labels,
        cmap=sequential_cmap,
        title="Absolute target-coverage deviation",
        cbar_label="Absolute deviation",
        annotate_fmt=".3f",
        symmetric=False,
    )
    axes[0, 1].set_ylabel("Method variant")

    ax = axes[1, 0]
    scatter_points = []
    for dataset_slug, payload in dataset_aurc_delta.items():
        meta = dataset_meta.get(dataset_slug, {})
        n_classes = meta.get("n_classes")
        n_rows = meta.get("n_rows")
        delta_aurc = payload.get("delta_aurc")
        if n_classes is None or n_rows is None or delta_aurc is None:
            continue
        scatter_points.append((dataset_slug, n_classes, n_rows, delta_aurc))
    if scatter_points:
        x = np.array([item[1] for item in scatter_points], dtype=float)
        y = np.array([item[3] for item in scatter_points], dtype=float)
        sizes = np.array([40.0 + 0.35 * math.sqrt(item[2]) for item in scatter_points], dtype=float)
        colors = ["#2F6DA3" if value <= 0 else "#D87A1C" for value in y]
        ax.scatter(x, y, s=sizes, c=colors, edgecolor="#1F2D3D", linewidth=0.55, alpha=0.9)
        ax.axhline(0.0, color="#6B7785", linewidth=1.0, linestyle="--")
        top_indices = np.argsort(np.abs(y))[-4:]
        for index in top_indices:
            dataset_slug, n_classes, _, delta_aurc = scatter_points[int(index)]
            ax.annotate(
                short_dataset_label(dataset_slug),
                (n_classes, delta_aurc),
                xytext=(4, 4),
                textcoords="offset points",
                fontsize=8.2,
                color="#1F2D3D",
            )
        ax.set_xlim(max(0.5, min(x) - 1), max(x) + 1.5)
    ax.set_title(scatter_label or "Dataset-level AURC delta")
    ax.set_xlabel("Number of classes")
    ax.set_ylabel("Delta AURC")
    ax.grid(True, axis="both")
    legend_handles = [
        mpl.lines.Line2D([], [], marker="o", color="w", markerfacecolor="#2F6DA3", markeredgecolor="#1F2D3D", markersize=7, label="Improvement"),
        mpl.lines.Line2D([], [], marker="o", color="w", markerfacecolor="#D87A1C", markeredgecolor="#1F2D3D", markersize=7, label="Degradation"),
    ]
    ax.legend(handles=legend_handles, loc="best")

    ax = axes[1, 1]
    y_pos = np.arange(len(fallback_labels))
    ax.barh(y_pos, fallback_rates, color="#6EA5D7", edgecolor="#2F6DA3", height=0.68)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(fallback_labels)
    ax.invert_yaxis()
    ax.set_title(fallback_title)
    ax.set_xlabel("Fallback share")
    ax.set_ylabel("")
    ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax.set_xlim(0.0, max(0.05, (max(fallback_rates) if fallback_rates else 0.02) * 1.35))
    for y_index, (rate, text) in enumerate(zip(fallback_rates, fallback_text)):
        ax.text(
            rate + 0.002,
            y_index,
            text,
            va="center",
            ha="left",
            fontsize=8.3,
            color="#1F2D3D",
        )

    fig.suptitle(
        "Mechanism diagnostics for class-conditional score normalization",
        y=1.01,
        fontsize=13.2,
        fontweight="semibold",
    )

    figures_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(DIAGNOSTIC_OUTPUT_PATH, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    configure_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    results_summary = load_json(RESULTS_SUMMARY_PATH)
    _ = load_json(STATUS_PATH)

    method_summary_rows, method_summary_fields = load_csv_rows(
        METHOD_SUMMARY_PATH,
        required=["method", "mean_aurc", "median_aurc"],
    )
    baseline_rows, _ = load_csv_rows(
        BASELINE_COMPARISON_PATH,
        required=[
            "dataset_slug",
            "model_name",
            "method",
            "target_coverage",
            "test_selective_risk",
            "absolute_target_deviation",
            "aurc",
        ],
    )
    audit_rows, _ = load_csv_rows(
        AUDIT_LOG_PATH,
        required=["dataset_slug", "model_name", "method", "fallback_used"],
    )
    artifact_schema_rows, _ = load_csv_rows(
        ARTIFACT_SCHEMA_SUMMARY_PATH,
        required=["dataset_slug", "model_name", "model_family", "split", "path", "keys", "n_rows", "n_classes"],
    )
    _ = load_csv_rows(
        METHOD_LEVEL_SUMMARY_PATH,
        required=["method", "score_family", "normalizer", "mean_achieved_test_coverage", "mean_absolute_target_deviation", "mean_test_selective_risk", "mean_aurc"],
    )

    build_main_figure(results_summary, method_summary_rows, method_summary_fields)
    build_diagnostic_figure(results_summary, baseline_rows, audit_rows, artifact_schema_rows)


if __name__ == "__main__":
    main()