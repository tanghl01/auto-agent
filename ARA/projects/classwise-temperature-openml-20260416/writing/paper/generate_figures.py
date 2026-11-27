from __future__ import annotations

import csv
import json
import math
import os
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-classwise-temperature-paper")

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)

QUALITY_OUTPUT_PATH = figures_dir / "quality_by_task.png"
MECHANISM_OUTPUT_PATH = figures_dir / "mechanism_diagnostics.png"
SAVE_DPI = 300

RESULTS_SUMMARY_REL = Path("exp/results_summary.json")
TASK03_RESULTS_REL = Path("exp/revrun_20260420_122434_r01_task_03/results.json")
PER_METHOD_METRICS_REL = Path("exp/revrun_20260420_122434_r01_task_01/tables/per_method_metrics.csv")
PROTOCOL_AUDIT_CSV_REL = Path("exp/revrun_20260420_122434_r01_task_01/tables/protocol_audit.csv")
PROTOCOL_AUDIT_JSON_REL = Path("exp/revrun_20260420_122434_r01_task_01/tables/protocol_audit.json")
AGGREGATE_METHOD_METRICS_REL = Path("exp/revrun_20260420_122434_r01_task_02/aggregate_method_metrics.csv")

METHOD_ORDER = [
    "raw_confidence",
    "global_temperature_scaling",
    "classwise_temperature_scaling",
    "shrinkage_classwise_scaling",
    "frequency_aware_shrinkage",
    "vector_scaling",
]

AUDITED_METHOD_ORDER = [
    "raw_confidence",
    "global_temperature_scaling",
    "classwise_temperature_scaling",
    "shrinkage_classwise_scaling",
    "frequency_aware_shrinkage",
]

COMPARISON_METHODS = [
    "global_temperature_scaling",
    "classwise_temperature_scaling",
    "shrinkage_classwise_scaling",
    "frequency_aware_shrinkage",
]

METHOD_LABELS = {
    "raw_confidence": "Raw confidence",
    "global_temperature_scaling": "Global TS",
    "classwise_temperature_scaling": "Classwise TS",
    "shrinkage_classwise_scaling": "Shrinkage CTS",
    "frequency_aware_shrinkage": "Freq-aware CTS",
    "vector_scaling": "Vector scaling",
}

METHOD_COLORS = {
    "raw_confidence": "#4C78A8",
    "global_temperature_scaling": "#59A14F",
    "classwise_temperature_scaling": "#F28E2B",
    "shrinkage_classwise_scaling": "#D3722C",
    "frequency_aware_shrinkage": "#72B7B2",
    "vector_scaling": "#2F4B7C",
}

METHOD_MARKERS = {
    "raw_confidence": "o",
    "global_temperature_scaling": "s",
    "classwise_temperature_scaling": "D",
    "shrinkage_classwise_scaling": "^",
    "frequency_aware_shrinkage": "P",
    "vector_scaling": "X",
}

MODEL_LABELS = {
    "hist_gradient_boosting": "HGB",
    "ft_transformer": "FT",
    "mlp": "MLP",
    "logistic_regression": "LR",
}

DELTA_CMAP = LinearSegmentedColormap.from_list(
    "blue_orange_delta",
    ["#2C6BAA", "#C7DCEE", "#F7F7F7", "#F4D2B5", "#D97B2B"],
)

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
        "mathtext.fontset": "dejavuserif",
        "axes.titlesize": 13.0,
        "axes.labelsize": 11.0,
        "axes.linewidth": 0.9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.labelsize": 9.0,
        "ytick.labelsize": 9.2,
        "legend.fontsize": 8.8,
        "figure.titlesize": 14.0,
        "lines.linewidth": 2.0,
        "lines.markersize": 6.0,
        "grid.color": "#D9D9D9",
        "grid.alpha": 0.65,
        "grid.linewidth": 0.7,
        "savefig.facecolor": "white",
        "figure.facecolor": "white",
    }
)


def artifact_path(rel_path: str | Path) -> Path:
    path = project_root / Path(rel_path)
    if not path.exists():
        raise FileNotFoundError(f"Missing required artifact: {path}")
    return path


def load_json(rel_path: str | Path):
    with artifact_path(rel_path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_csv_rows(rel_path: str | Path) -> list[dict]:
    with artifact_path(rel_path).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def require_columns(rows: list[dict], required: list[str], name: str) -> None:
    if not rows:
        raise ValueError(f"{name} is empty.")
    available = set(rows[0].keys())
    missing = [column for column in required if column not in available]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def first_present(columns: list[str], candidates: list[str], label: str) -> str:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    raise ValueError(f"Could not find a column for {label}. Tried: {candidates}")


def safe_float(value) -> float:
    if value is None:
        return math.nan
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return math.nan
    try:
        return float(text)
    except ValueError:
        return math.nan


def pretty_method(method: str) -> str:
    return METHOD_LABELS.get(method, method.replace("_", " ").title())


def dataset_display(row: dict) -> str:
    dataset_name = str(row.get("dataset_name", "")).strip()
    if dataset_name:
        return dataset_name.replace("_", " ")
    slug = str(row.get("dataset_slug", "")).strip()
    parts = slug.split("-", 1)
    cleaned = parts[1] if len(parts) == 2 and parts[0].isdigit() else slug
    return cleaned.replace("_", " ")


def model_display(model_name: str) -> str:
    return MODEL_LABELS.get(model_name, model_name.replace("_", " ").title())


def short_unit_label(row: dict) -> str:
    dataset = dataset_display(row)
    model = model_display(str(row.get("model_name", "")).strip())
    if len(dataset) > 18:
        dataset = dataset[:16] + "..."
    return f"{dataset}\n{model}"


def add_panel_label(ax: plt.Axes, label: str) -> None:
    ax.text(
        -0.10,
        1.03,
        label,
        transform=ax.transAxes,
        fontsize=13.5,
        fontweight="bold",
        ha="left",
        va="bottom",
    )


def method_sort_key(method: str) -> tuple[int, str]:
    try:
        return (METHOD_ORDER.index(method), method)
    except ValueError:
        return (999, method)


def build_lookup(rows: list[dict]) -> dict[str, dict[str, dict]]:
    lookup: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in rows:
        run_name = str(row.get("run_name", "")).strip()
        method = str(row.get("method", "")).strip()
        if run_name and method:
            lookup[run_name][method] = row
    return lookup


def sorted_units(rows: list[dict], sort_metric: str = "test_aurc") -> list[str]:
    lookup = build_lookup(rows)
    scored_units = []
    for run_name, method_rows in lookup.items():
        raw_row = method_rows.get("raw_confidence")
        raw_score = safe_float(raw_row.get(sort_metric)) if raw_row else math.nan
        scored_units.append((raw_score, run_name))
    scored_units.sort(key=lambda item: (math.inf if not math.isfinite(item[0]) else item[0], item[1]))
    return [run_name for _, run_name in scored_units]


def extract_heatmap_matrix(
    rows: list[dict],
    metric: str,
    base_method: str = "raw_confidence",
    compare_methods: list[str] | None = None,
) -> tuple[list[str], list[str], np.ndarray]:
    if compare_methods is None:
        compare_methods = COMPARISON_METHODS
    lookup = build_lookup(rows)
    units = sorted_units(rows, sort_metric=metric)
    labels = []
    matrix = np.full((len(compare_methods), len(units)), np.nan, dtype=float)

    for unit_idx, run_name in enumerate(units):
        unit_rows = lookup.get(run_name, {})
        base_row = unit_rows.get(base_method)
        if base_row is None:
            labels.append(run_name)
            continue
        labels.append(short_unit_label(base_row))
        base_value = safe_float(base_row.get(metric))
        for method_idx, method in enumerate(compare_methods):
            candidate_row = unit_rows.get(method)
            candidate_value = safe_float(candidate_row.get(metric)) if candidate_row else math.nan
            if math.isfinite(base_value) and math.isfinite(candidate_value):
                matrix[method_idx, unit_idx] = candidate_value - base_value
    return units, labels, matrix


def extract_main_table(task03_results: dict, aggregate_rows: list[dict]) -> list[dict]:
    main_table = task03_results.get("main_table")
    if isinstance(main_table, list) and main_table:
        return main_table
    require_columns(
        aggregate_rows,
        ["method", "mean_test_aurc", "mean_test_nll", "mean_test_ece_15"],
        "aggregate_method_metrics.csv",
    )
    rebuilt = []
    for row in aggregate_rows:
        rebuilt.append(
            {
                "method": row["method"],
                "label": pretty_method(row["method"]),
                "mean_test_aurc": safe_float(row.get("mean_test_aurc")),
                "mean_test_nll": safe_float(row.get("mean_test_nll")),
                "mean_test_ece_15": safe_float(row.get("mean_test_ece_15")),
                "n_units": row.get("n_units", ""),
            }
        )
    return rebuilt


def draw_delta_heatmap(
    ax: plt.Axes,
    matrix: np.ndarray,
    row_labels: list[str],
    col_labels: list[str],
    title: str,
    colorbar_label: str,
) -> None:
    finite = matrix[np.isfinite(matrix)]
    bound = np.nanpercentile(np.abs(finite), 95) if finite.size else 1.0
    if not math.isfinite(bound) or bound <= 0:
        bound = 1e-6
    norm = TwoSlopeNorm(vcenter=0.0, vmin=-bound, vmax=bound)

    image = ax.imshow(matrix, cmap=DELTA_CMAP, norm=norm, aspect="equal", interpolation="nearest")
    ax.set_title(title)
    ax.set_yticks(np.arange(len(row_labels)))
    ax.set_yticklabels(row_labels)
    ax.set_xticks(np.arange(len(col_labels)))
    ax.set_xticklabels(col_labels, rotation=60, ha="right")
    ax.set_xlabel("Retained dataset-model unit")
    ax.grid(False)

    for spine in ax.spines.values():
        spine.set_visible(False)

    cbar = plt.colorbar(image, ax=ax, fraction=0.046, pad=0.02)
    cbar.set_label(colorbar_label)


def plot_quality_by_task(
    task03_results: dict,
    aggregate_rows: list[dict],
    per_method_rows: list[dict],
) -> None:
    main_table = extract_main_table(task03_results, aggregate_rows)
    _, unit_labels, aurc_matrix = extract_heatmap_matrix(per_method_rows, metric="test_aurc")
    _, _, nll_matrix = extract_heatmap_matrix(per_method_rows, metric="test_nll")

    fig = plt.figure(figsize=(14.5, 10.5), constrained_layout=True)
    grid = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.25])

    ax_scatter = fig.add_subplot(grid[0, :])
    ax_aurc = fig.add_subplot(grid[1, 0])
    ax_nll = fig.add_subplot(grid[1, 1])

    scatter_rows = [row for row in main_table if row.get("method") in METHOD_ORDER]
    scatter_rows.sort(key=lambda row: method_sort_key(str(row.get("method"))))

    x_values = [safe_float(row.get("mean_test_aurc")) for row in scatter_rows]
    y_values = [safe_float(row.get("mean_test_nll")) for row in scatter_rows]

    for row in scatter_rows:
        method = str(row.get("method"))
        x = safe_float(row.get("mean_test_aurc"))
        y = safe_float(row.get("mean_test_nll"))
        if not (math.isfinite(x) and math.isfinite(y)):
            continue
        ax_scatter.scatter(
            x,
            y,
            s=110,
            color=METHOD_COLORS.get(method, "#777777"),
            marker=METHOD_MARKERS.get(method, "o"),
            edgecolor="black",
            linewidth=0.5,
            zorder=3,
        )
        ax_scatter.annotate(
            pretty_method(method),
            xy=(x, y),
            xytext=(6, 5),
            textcoords="offset points",
            fontsize=9.0,
        )

    if x_values and y_values:
        finite_x = np.asarray([x for x in x_values if math.isfinite(x)], dtype=float)
        finite_y = np.asarray([y for y in y_values if math.isfinite(y)], dtype=float)
        if finite_x.size and finite_y.size:
            x_pad = max(0.0015, 0.08 * (finite_x.max() - finite_x.min() + 1e-6))
            y_pad = max(0.02, 0.10 * (finite_y.max() - finite_y.min() + 1e-6))
            ax_scatter.set_xlim(finite_x.min() - x_pad, finite_x.max() + x_pad)
            ax_scatter.set_ylim(finite_y.min() - y_pad, finite_y.max() + y_pad)

    retained_units = task03_results.get("summary", {}).get("retained_units", "")
    candidate_units = task03_results.get("summary", {}).get("candidate_units", "")
    ax_scatter.set_title(
        f"Aggregate retained-slice quality across methods ({retained_units} of {candidate_units} audited units retained)"
    )
    ax_scatter.set_xlabel("Mean test AURC")
    ax_scatter.set_ylabel("Mean test NLL")
    ax_scatter.grid(True, axis="both")

    draw_delta_heatmap(
        ax_aurc,
        aurc_matrix,
        [pretty_method(method) for method in COMPARISON_METHODS],
        unit_labels,
        "Task-level change in selective risk",
        r"$\Delta$ test AURC relative to raw confidence",
    )
    draw_delta_heatmap(
        ax_nll,
        nll_matrix,
        [pretty_method(method) for method in COMPARISON_METHODS],
        unit_labels,
        "Task-level change in log loss",
        r"$\Delta$ test NLL relative to raw confidence",
    )

    add_panel_label(ax_scatter, "A")
    add_panel_label(ax_aurc, "B")
    add_panel_label(ax_nll, "C")

    fig.savefig(QUALITY_OUTPUT_PATH, dpi=SAVE_DPI, bbox_inches="tight")
    plt.close(fig)


def extract_risk_coverage_rows(task03_results: dict) -> list[dict]:
    rows = task03_results.get("risk_coverage_summary")
    return rows if isinstance(rows, list) else []


def plot_risk_coverage(ax: plt.Axes, risk_rows: list[dict]) -> None:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in risk_rows:
        method = str(row.get("method", "")).strip()
        if method:
            grouped[method].append(row)

    for method in METHOD_ORDER:
        rows = grouped.get(method, [])
        if not rows:
            continue
        rows = sorted(rows, key=lambda row: safe_float(row.get("coverage")))
        coverage = np.asarray([safe_float(row.get("coverage")) for row in rows], dtype=float)
        mean_risk = np.asarray([safe_float(row.get("mean_risk")) for row in rows], dtype=float)
        ci_low = np.asarray([safe_float(row.get("risk_ci_low")) for row in rows], dtype=float)
        ci_high = np.asarray([safe_float(row.get("risk_ci_high")) for row in rows], dtype=float)

        mask = np.isfinite(coverage) & np.isfinite(mean_risk)
        if not mask.any():
            continue
        ax.plot(
            coverage[mask],
            mean_risk[mask],
            color=METHOD_COLORS.get(method, "#777777"),
            marker=METHOD_MARKERS.get(method, "o"),
            label=pretty_method(method),
        )
        if np.isfinite(ci_low).any() and np.isfinite(ci_high).any():
            ci_mask = np.isfinite(coverage) & np.isfinite(ci_low) & np.isfinite(ci_high)
            ax.fill_between(
                coverage[ci_mask],
                ci_low[ci_mask],
                ci_high[ci_mask],
                color=METHOD_COLORS.get(method, "#777777"),
                alpha=0.10,
            )

    ax.set_title("Aggregate risk-coverage curves")
    ax.set_xlabel("Coverage")
    ax.set_ylabel("Mean selective risk")
    ax.set_xlim(0.08, 1.02)
    ax.grid(True, axis="both")
    ax.legend(loc="upper left", ncol=2, frameon=False)


def extract_paired_rows(task02_summary: dict) -> list[dict]:
    paired = task02_summary.get("paired_comparisons")
    return paired if isinstance(paired, list) else []


def plot_paired_effects(ax: plt.Axes, paired_rows: list[dict]) -> None:
    selected = []
    for row in paired_rows:
        metric = str(row.get("metric", "")).strip()
        method_a = str(row.get("method_a", "")).strip()
        method_b = str(row.get("method_b", "")).strip()
        if metric != "test_aurc":
            continue
        if method_b == "raw_confidence" and method_a in METHOD_ORDER:
            selected.append(
                (
                    method_a,
                    safe_float(row.get("mean_delta_a_minus_b")),
                    safe_float(row.get("t_ci_low")),
                    safe_float(row.get("t_ci_high")),
                )
            )
        elif method_a == "raw_confidence" and method_b in METHOD_ORDER:
            mean_delta = -safe_float(row.get("mean_delta_a_minus_b"))
            ci_low = -safe_float(row.get("t_ci_high"))
            ci_high = -safe_float(row.get("t_ci_low"))
            selected.append((method_b, mean_delta, ci_low, ci_high))

    selected.sort(key=lambda item: method_sort_key(item[0]))
    y_positions = np.arange(len(selected))[::-1]

    for idx, (method, mean_delta, ci_low, ci_high) in enumerate(selected):
        if not math.isfinite(mean_delta):
            continue
        left = mean_delta - ci_low if math.isfinite(ci_low) else 0.0
        right = ci_high - mean_delta if math.isfinite(ci_high) else 0.0
        ax.errorbar(
            x=mean_delta,
            y=y_positions[idx],
            xerr=np.array([[left], [right]]),
            fmt=METHOD_MARKERS.get(method, "o"),
            color=METHOD_COLORS.get(method, "#777777"),
            ecolor=METHOD_COLORS.get(method, "#777777"),
            elinewidth=1.6,
            capsize=3.0,
            markersize=7.0,
        )

    ax.axvline(0.0, color="#444444", linewidth=1.0, linestyle="--")
    ax.set_yticks(y_positions)
    ax.set_yticklabels([pretty_method(method) for method, _, _, _ in selected])
    ax.set_xlabel(r"Mean $\Delta$AURC vs raw confidence (candidate - raw)")
    ax.set_title("Paired retained-unit AURC differences")
    ax.grid(True, axis="x")


def plot_regime_strata(ax: plt.Axes, task06_summary: dict, protocol_audit_json: list[dict]) -> None:
    regime_rows = task06_summary.get("regime_by_stratum")
    if isinstance(regime_rows, list) and regime_rows:
        preferred_order = ["balanced", "moderate", "high", "extreme"]
        regime_rows = sorted(
            regime_rows,
            key=lambda row: preferred_order.index(row.get("imbalance_stratum"))
            if row.get("imbalance_stratum") in preferred_order
            else 999,
        )
        strata = [str(row.get("imbalance_stratum", "")).title() for row in regime_rows]
        global_counts = np.asarray([safe_float(row.get("global_sufficient")) for row in regime_rows], dtype=float)
        regularized_counts = np.asarray(
            [safe_float(row.get("regularization_necessary")) for row in regime_rows], dtype=float
        )
        totals = np.asarray([safe_float(row.get("n_units")) for row in regime_rows], dtype=float)
        x = np.arange(len(strata))

        ax.bar(x, global_counts, color="#4C78A8", width=0.7, label="Global sufficient")
        ax.bar(x, regularized_counts, bottom=global_counts, color="#59A14F", width=0.7, label="Regularization necessary")

        for idx, row in enumerate(regime_rows):
            ratio = safe_float(row.get("mean_imbalance_ratio"))
            total = totals[idx]
            if math.isfinite(total):
                ax.text(
                    x[idx],
                    total + 0.15,
                    f"mean ratio={ratio:.1f}",
                    ha="center",
                    va="bottom",
                    fontsize=8.2,
                )

        ax.set_xticks(x)
        ax.set_xticklabels(strata)
        ax.set_ylabel("Retained units")
        ax.set_title("Regime composition by imbalance stratum")
        ax.legend(loc="upper left", frameon=False)
        ax.set_ylim(0, max((global_counts + regularized_counts).max() + 1.0, 1.0))
        ax.grid(True, axis="y")
        return

    lambda_rows = []
    for row in protocol_audit_json:
        lambda_selection = row.get("lambda_selection", {})
        if not isinstance(lambda_selection, dict):
            continue
        for method in ("shrinkage_classwise_scaling", "frequency_aware_shrinkage"):
            method_info = lambda_selection.get(method, {})
            selected_lambda = safe_float(method_info.get("selected_lambda"))
            if math.isfinite(selected_lambda):
                lambda_rows.append((method, selected_lambda))

    grouped: dict[str, list[float]] = defaultdict(list)
    for method, value in lambda_rows:
        grouped[method].append(value)

    methods = sorted(grouped.keys(), key=method_sort_key)
    positions = np.arange(len(methods))
    means = [np.mean(grouped[method]) for method in methods] if methods else []

    ax.bar(
        positions,
        means,
        color=[METHOD_COLORS.get(method, "#777777") for method in methods],
        width=0.65,
    )
    ax.set_xticks(positions)
    ax.set_xticklabels([pretty_method(method) for method in methods], rotation=20, ha="right")
    ax.set_ylabel("Selected shrinkage lambda")
    ax.set_title("Fallback diagnostic: selected shrinkage strength")
    ax.grid(True, axis="y")


def plot_transfer_scatter(ax: plt.Axes, per_method_rows: list[dict]) -> None:
    require_columns(
        per_method_rows,
        ["run_name", "method", "calib_nll", "test_nll", "calib_ece_15", "test_ece_15", "calib_brier", "test_brier"],
        "per_method_metrics.csv",
    )
    columns = list(per_method_rows[0].keys())
    calib_metric = first_present(columns, ["calib_nll", "calib_ece_15", "calib_brier"], "calibration transfer x-axis")
    test_metric = first_present(columns, ["test_nll", "test_ece_15", "test_brier"], "calibration transfer y-axis")

    lookup = build_lookup(per_method_rows)
    for method in COMPARISON_METHODS:
        xs = []
        ys = []
        for unit_rows in lookup.values():
            raw_row = unit_rows.get("raw_confidence")
            candidate_row = unit_rows.get(method)
            if raw_row is None or candidate_row is None:
                continue
            raw_calib = safe_float(raw_row.get(calib_metric))
            cand_calib = safe_float(candidate_row.get(calib_metric))
            raw_test = safe_float(raw_row.get(test_metric))
            cand_test = safe_float(candidate_row.get(test_metric))
            if all(math.isfinite(value) for value in (raw_calib, cand_calib, raw_test, cand_test)):
                xs.append(raw_calib - cand_calib)
                ys.append(raw_test - cand_test)

        if xs and ys:
            ax.scatter(
                xs,
                ys,
                s=46,
                color=METHOD_COLORS.get(method, "#777777"),
                marker=METHOD_MARKERS.get(method, "o"),
                edgecolor="white",
                linewidth=0.5,
                alpha=0.95,
                label=pretty_method(method),
            )

    ax.axvline(0.0, color="#444444", linewidth=1.0, linestyle="--")
    ax.axhline(0.0, color="#444444", linewidth=1.0, linestyle="--")
    x_label_metric = calib_metric.replace("calib_", "")
    y_label_metric = test_metric.replace("test_", "")
    ax.set_xlabel(f"Raw - calibrated calibration {x_label_metric}")
    ax.set_ylabel(f"Raw - calibrated test {y_label_metric}")
    ax.set_title("Calibration improvement does not always transfer")
    ax.grid(True, axis="both")
    ax.legend(loc="lower right", frameon=False)


def plot_mechanism_diagnostics(
    task03_results: dict,
    results_summary: dict,
    per_method_rows: list[dict],
    protocol_audit_json: list[dict],
) -> None:
    task02_summary = results_summary.get("tasks", {}).get("revrun_20260420_122434_r01_task_02", {})
    task06_summary = results_summary.get("tasks", {}).get("task_06", {})

    fig, axes = plt.subplots(2, 2, figsize=(13.8, 10.4), constrained_layout=True)
    ax_rc, ax_pair, ax_regime, ax_transfer = axes.flat

    plot_risk_coverage(ax_rc, extract_risk_coverage_rows(task03_results))
    plot_paired_effects(ax_pair, extract_paired_rows(task02_summary))
    plot_regime_strata(ax_regime, task06_summary, protocol_audit_json)
    plot_transfer_scatter(ax_transfer, per_method_rows)

    add_panel_label(ax_rc, "A")
    add_panel_label(ax_pair, "B")
    add_panel_label(ax_regime, "C")
    add_panel_label(ax_transfer, "D")

    fig.savefig(MECHANISM_OUTPUT_PATH, dpi=SAVE_DPI, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    task03_results = load_json(TASK03_RESULTS_REL)
    results_summary = load_json(RESULTS_SUMMARY_REL)
    per_method_rows = load_csv_rows(PER_METHOD_METRICS_REL)
    aggregate_rows = load_csv_rows(AGGREGATE_METHOD_METRICS_REL)
    _ = load_csv_rows(PROTOCOL_AUDIT_CSV_REL)
    protocol_audit_json = load_json(PROTOCOL_AUDIT_JSON_REL)

    require_columns(
        per_method_rows,
        ["run_name", "dataset_slug", "dataset_name", "model_name", "method", "test_aurc", "test_nll"],
        "per_method_metrics.csv",
    )
    require_columns(
        aggregate_rows,
        ["method", "n_units", "mean_test_aurc", "mean_test_nll", "mean_test_ece_15"],
        "aggregate_method_metrics.csv",
    )

    plot_quality_by_task(task03_results, aggregate_rows, per_method_rows)
    plot_mechanism_diagnostics(task03_results, results_summary, per_method_rows, protocol_audit_json)


if __name__ == "__main__":
    main()