from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter

RESULTS_PATH = project_root / (
    "exp/revrun_20260724_124608_r02_task_03/results.json"
)
CLAIM_STATUS_PATH = project_root / (
    "exp/revrun_20260724_124608_r02_task_03/"
    "artifacts/remediation/claim_status.json"
)
DIAGNOSTIC_PATH = project_root / (
    "exp/revrun_20260724_124608_r02_task_03/"
    "artifacts/remediation/tables/diagnostic_optimism_source.csv"
)
OBJECTIVE_PATH = project_root / (
    "exp/revrun_20260724_124608_r02_task_03/"
    "artifacts/remediation/tables/objective_and_pareto_sensitivity.csv"
)

PALETTE = {
    "blue": "#2C6EAA",
    "light_blue": "#73A9D3",
    "green": "#2A9D6F",
    "light_green": "#79C99E",
    "orange": "#E6862A",
    "light_orange": "#F2B66D",
    "ink": "#30343B",
    "gray": "#777777",
    "light_gray": "#D9D9D9",
}

ACTION_COLORS = {
    "raw": PALETTE["blue"],
    "temperature_scaled": PALETTE["orange"],
    "diagonal_calibrated": PALETTE["green"],
}

POLICY_COLORS = {
    "raw": PALETTE["ink"],
    "always_diagonal_calibrated": PALETTE["light_orange"],
    "always_temperature_scaled": PALETTE["orange"],
    "direct_crossfitted_validation_selector": PALETTE["light_blue"],
    "direct_crossfitted_reselected": PALETTE["light_blue"],
    "existing_skip_policy": PALETTE["blue"],
    "same_split_selector": PALETTE["green"],
}

METRIC_LABELS = {
    "accuracy_normalized_excess_aurc": "Accuracy-normalized\nexcess AURC",
    "aurc": "AURC",
    "error_detection_auroc": "Error-detection AUROC",
    "excess_aurc": "Excess AURC",
    "frozen_label_accuracy_normalized_excess_aurc": (
        "Frozen-label normalized\nexcess AURC"
    ),
    "frozen_label_aurc": "Frozen-label AURC",
    "frozen_label_error_detection_auroc": (
        "Frozen-label error-\ndetection AUROC"
    ),
    "nll": "Negative log likelihood",
    "top1_error": "Top-1 error",
}

POLICY_LABELS = {
    "raw": "Raw",
    "always_diagonal_calibrated": "Diagonal calibration",
    "always_temperature_scaled": "Temperature scaling",
    "direct_crossfitted_validation_selector": "Cross-fitted selector",
    "direct_crossfitted_reselected": "Reselected cross-fitted rule",
    "existing_skip_policy": "Skip policy",
    "same_split_selector": "Same-split selector",
    "three_action_test_oracle": "Three-action test oracle",
}

ACTION_LABELS = {
    "raw": "Raw",
    "temperature_scaled": "Temperature scaled",
    "diagonal_calibrated": "Diagonal calibrated",
}

TREATMENT_LABELS = {
    "complete_case": "Complete cases",
    "conservative_raw_default": "Raw default",
    "missing_indicator_fold_median": "Missing indicator",
}

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": [
            "DejaVu Serif",
            "Liberation Serif",
            "Times New Roman",
            "Times",
        ],
        "mathtext.fontset": "dejavuserif",
        "font.size": 9.5,
        "axes.titlesize": 11,
        "axes.titleweight": "semibold",
        "axes.labelsize": 9.5,
        "axes.linewidth": 0.8,
        "axes.edgecolor": PALETTE["ink"],
        "axes.labelcolor": PALETTE["ink"],
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "xtick.color": PALETTE["ink"],
        "ytick.color": PALETTE["ink"],
        "xtick.major.width": 0.7,
        "ytick.major.width": 0.7,
        "xtick.major.size": 3.5,
        "ytick.major.size": 3.5,
        "legend.fontsize": 8,
        "legend.frameon": False,
        "lines.linewidth": 1.7,
        "lines.markersize": 5.5,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "savefig.dpi": 300,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    }
)


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Required experiment artifact not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise TypeError(f"Expected a JSON object in {path}")
    return data


def load_csv(path: Path) -> tuple[list[dict[str, str]], set[str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required experiment artifact not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV artifact has no header: {path}")
        rows = list(reader)
        fields = set(reader.fieldnames)
    if not rows:
        raise ValueError(f"CSV artifact is empty: {path}")
    return rows, fields


def require_columns(
    fields: set[str], required: Iterable[str], source: Path
) -> None:
    missing = sorted(set(required) - fields)
    if missing:
        raise ValueError(
            f"{source} is missing required columns: {', '.join(missing)}"
        )


def as_float(value: Any) -> float:
    if value is None:
        return math.nan
    text = str(value).strip()
    if not text:
        return math.nan
    try:
        result = float(text)
    except (TypeError, ValueError):
        return math.nan
    return result if math.isfinite(result) else math.nan


def finite_mean(values: Iterable[float]) -> float:
    usable = [value for value in values if math.isfinite(value)]
    return sum(usable) / len(usable) if usable else math.nan


def humanize(value: str) -> str:
    return value.replace("_", " ").replace("-", " ").strip().title()


def style_axis(ax: plt.Axes, grid_axis: str = "x") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(direction="out")
    ax.set_axisbelow(True)
    ax.grid(
        axis=grid_axis,
        color=PALETTE["light_gray"],
        linewidth=0.65,
        alpha=0.72,
    )


def horizontal_interval(
    ax: plt.Axes,
    point: float,
    lower: float,
    upper: float,
    y: float,
    color: str,
    marker: str = "o",
    filled: bool = True,
) -> None:
    lower_error = max(0.0, point - lower)
    upper_error = max(0.0, upper - point)
    ax.errorbar(
        point,
        y,
        xerr=np.asarray([[lower_error], [upper_error]]),
        fmt=marker,
        color=color,
        ecolor=color,
        elinewidth=1.25,
        capsize=2.6,
        capthick=1.0,
        markerfacecolor=color if filled else "white",
        markeredgecolor=color,
        markeredgewidth=0.9,
        zorder=3,
    )


def build_claim_index(
    claim_status: dict[str, Any],
) -> dict[tuple[str, str], dict[str, Any]]:
    required_top = {"confirmatory_findings", "descriptive_findings"}
    missing_top = required_top - set(claim_status)
    if missing_top:
        raise ValueError(
            "claim_status.json is missing keys: " + ", ".join(sorted(missing_top))
        )

    required_row = {
        "contrast_id",
        "metric_name",
        "family_macro_effect_target_minus_reference",
        "family_cluster_ci_95",
    }
    indexed: dict[tuple[str, str], dict[str, Any]] = {}
    status_rank = {"descriptive": 0, "confirmatory": 1}

    for status, key in (
        ("descriptive", "descriptive_findings"),
        ("confirmatory", "confirmatory_findings"),
    ):
        records = claim_status[key]
        if not isinstance(records, list):
            raise TypeError(f"{key} must be a list")
        for record in records:
            missing = required_row - set(record)
            if missing:
                raise ValueError(
                    f"A {key} row is missing: {', '.join(sorted(missing))}"
                )
            item = dict(record)
            item["_status"] = status
            row_key = (str(item["contrast_id"]), str(item["metric_name"]))
            previous = indexed.get(row_key)
            if previous is None or status_rank[status] > status_rank[
                previous["_status"]
            ]:
                indexed[row_key] = item
    return indexed


def orient_claim(
    record: dict[str, Any],
    metric_directions: dict[str, Any],
    scale: float = 1.0,
) -> tuple[float, float, float]:
    point = as_float(record["family_macro_effect_target_minus_reference"])
    ci = record.get("family_cluster_ci_95")
    if not isinstance(ci, (list, tuple)) or len(ci) != 2:
        lower = upper = point
    else:
        lower, upper = as_float(ci[0]), as_float(ci[1])
        if not math.isfinite(lower):
            lower = point
        if not math.isfinite(upper):
            upper = point

    metric = str(record["metric_name"])
    if metric in metric_directions:
        lower_is_better = bool(metric_directions[metric])
    else:
        lower_is_better = (
            "auroc" not in metric and metric != "top1_accuracy"
        )

    factor = -1.0 if lower_is_better else 1.0
    transformed = [factor * lower * scale, factor * upper * scale]
    return (
        factor * point * scale,
        min(transformed),
        max(transformed),
    )


def coverage_from_metric(metric: str) -> float:
    match = re.fullmatch(r"risk_at_cov_([0-9.]+)", metric)
    return as_float(match.group(1)) if match else math.nan


def make_quality_figure(
    results: dict[str, Any],
    claims: dict[tuple[str, str], dict[str, Any]],
) -> None:
    metric_directions = (
        results.get("configuration", {}).get("metric_directions", {})
    )
    if not isinstance(metric_directions, dict):
        metric_directions = {}

    fig = plt.figure(figsize=(13.8, 8.7), constrained_layout=True)
    grid = fig.add_gridspec(
        2,
        2,
        width_ratios=(1.16, 1.0),
        height_ratios=(1.0, 1.0),
    )
    ax_a = fig.add_subplot(grid[:, 0])
    ax_b = fig.add_subplot(grid[0, 1])
    ax_c = fig.add_subplot(grid[1, 1])

    ranking_contrast = "existing_skip_policy_vs_same_split_selector"
    ranking_order = [
        "aurc",
        "accuracy_normalized_excess_aurc",
        "excess_aurc",
        "error_detection_auroc",
        "frozen_label_aurc",
        "frozen_label_accuracy_normalized_excess_aurc",
        "frozen_label_error_detection_auroc",
    ]
    ranking_rows = [
        (metric, claims[(ranking_contrast, metric)])
        for metric in ranking_order
        if (ranking_contrast, metric) in claims
    ]
    if not ranking_rows:
        ranking_rows = sorted(
            (
                (metric, row)
                for (contrast, metric), row in claims.items()
                if contrast == ranking_contrast
                and metric != "nll"
                and not metric.startswith("risk_at_cov_")
            ),
            key=lambda item: item[0],
        )
    if not ranking_rows:
        raise ValueError(
            "No ranking-quality effects are available in claim_status.json"
        )

    y_positions = np.arange(len(ranking_rows), dtype=float)
    present_groups: set[str] = set()
    for y, (metric, record) in zip(y_positions, ranking_rows):
        point, lower, upper = orient_claim(
            record, metric_directions, scale=100.0
        )
        frozen = metric.startswith("frozen_label")
        group = "Frozen labels" if frozen else "Observed labels"
        present_groups.add(group)
        color = PALETTE["green"] if frozen else PALETTE["blue"]
        horizontal_interval(
            ax_a,
            point,
            lower,
            upper,
            y,
            color,
            filled=record["_status"] == "confirmatory",
        )

    ax_a.axvline(0.0, color=PALETTE["ink"], linewidth=0.9, zorder=1)
    ax_a.set_yticks(y_positions)
    ax_a.set_yticklabels(
        [METRIC_LABELS.get(metric, humanize(metric)) for metric, _ in ranking_rows]
    )
    ax_a.invert_yaxis()
    ax_a.set_xlabel("Benefit of skip policy (effect × 100; positive favors skip)")
    ax_a.set_title(
        "A   Ranking quality: skip policy versus same-split selection",
        loc="left",
        pad=10,
    )
    ax_a.xaxis.set_major_locator(MaxNLocator(6))
    style_axis(ax_a, "x")

    group_handles = []
    if "Observed labels" in present_groups:
        group_handles.append(
            Line2D(
                [0],
                [0],
                marker="o",
                linestyle="none",
                color=PALETTE["blue"],
                label="Observed labels",
            )
        )
    if "Frozen labels" in present_groups:
        group_handles.append(
            Line2D(
                [0],
                [0],
                marker="o",
                linestyle="none",
                color=PALETTE["green"],
                label="Frozen labels",
            )
        )
    ax_a.legend(handles=group_handles, loc="lower right")

    nll_targets = [
        (
            "always_diagonal_calibrated_vs_raw",
            "always_diagonal_calibrated",
        ),
        (
            "always_temperature_scaled_vs_raw",
            "always_temperature_scaled",
        ),
        (
            "direct_crossfitted_validation_selector_vs_raw",
            "direct_crossfitted_validation_selector",
        ),
        ("existing_skip_policy_vs_raw", "existing_skip_policy"),
        ("same_split_selector_vs_raw", "same_split_selector"),
    ]
    nll_rows = [
        (policy, claims[(contrast, "nll")])
        for contrast, policy in nll_targets
        if (contrast, "nll") in claims
    ]
    if not nll_rows:
        nll_rows = [
            (contrast.removesuffix("_vs_raw"), row)
            for (contrast, metric), row in sorted(claims.items())
            if metric == "nll" and contrast.endswith("_vs_raw")
        ]
    if not nll_rows:
        raise ValueError("No NLL-versus-raw effects are available")

    nll_y = np.arange(len(nll_rows), dtype=float)
    for y, (policy, record) in zip(nll_y, nll_rows):
        point, lower, upper = orient_claim(record, metric_directions)
        color = POLICY_COLORS.get(policy, PALETTE["blue"])
        horizontal_interval(
            ax_b,
            point,
            lower,
            upper,
            y,
            color,
            filled=record["_status"] == "confirmatory",
        )

    ax_b.axvline(0.0, color=PALETTE["ink"], linewidth=0.9, zorder=1)
    ax_b.set_yticks(nll_y)
    ax_b.set_yticklabels(
        [POLICY_LABELS.get(policy, humanize(policy)) for policy, _ in nll_rows]
    )
    ax_b.invert_yaxis()
    ax_b.set_xlabel("NLL reduction relative to raw")
    ax_b.set_title("B   Probabilistic quality", loc="left", pad=10)
    ax_b.xaxis.set_major_locator(MaxNLocator(6))
    style_axis(ax_b, "x")

    coverage_contrasts = [
        ("existing_skip_policy_vs_raw", "versus raw", PALETTE["blue"]),
        (
            "existing_skip_policy_vs_same_split_selector",
            "versus same-split selector",
            PALETTE["green"],
        ),
        (
            "existing_skip_policy_vs_always_temperature_scaled",
            "versus temperature scaling",
            PALETTE["orange"],
        ),
    ]

    plotted_coverage = 0
    confirmation_label_used = False
    for contrast, label, color in coverage_contrasts:
        records = []
        for (candidate_contrast, metric), record in claims.items():
            coverage = coverage_from_metric(metric)
            if candidate_contrast == contrast and math.isfinite(coverage):
                records.append((coverage, record))
        records.sort(key=lambda item: item[0])
        if not records:
            continue

        x_values = np.asarray([coverage for coverage, _ in records])
        estimates = [
            orient_claim(record, metric_directions, scale=100.0)
            for _, record in records
        ]
        points = np.asarray([value[0] for value in estimates])
        lowers = np.asarray([value[1] for value in estimates])
        uppers = np.asarray([value[2] for value in estimates])

        ax_c.fill_between(
            x_values,
            lowers,
            uppers,
            color=color,
            alpha=0.11,
            linewidth=0,
        )
        ax_c.plot(
            x_values,
            points,
            color=color,
            marker="o",
            markerfacecolor="white",
            markeredgewidth=1.1,
            label=label,
        )

        for x, point, (_, record) in zip(x_values, points, records):
            if record["_status"] == "confirmatory":
                ax_c.plot(
                    x,
                    point,
                    marker="*",
                    markersize=9,
                    linestyle="none",
                    color=color,
                    markeredgecolor="white",
                    markeredgewidth=0.5,
                    label=(
                        "Holm-confirmatory"
                        if not confirmation_label_used
                        else "_nolegend_"
                    ),
                    zorder=5,
                )
                confirmation_label_used = True
        plotted_coverage += 1

    if plotted_coverage == 0:
        raise ValueError("No fixed-coverage claim effects are available")

    ax_c.axhline(0.0, color=PALETTE["ink"], linewidth=0.9, zorder=1)
    ax_c.set_xticks([0.50, 0.70, 0.80, 0.90, 0.95])
    ax_c.set_xticklabels(["50", "70", "80", "90", "95"])
    ax_c.set_xlabel("Coverage target (%)")
    ax_c.set_ylabel("Selective-risk reduction (percentage points)")
    ax_c.set_title(
        "C   Fixed-coverage selective-risk effects",
        loc="left",
        pad=10,
    )
    ax_c.yaxis.set_major_locator(MaxNLocator(6))
    style_axis(ax_c, "y")
    ax_c.legend(loc="best", ncol=2, columnspacing=1.1, handlelength=2.0)

    fig.savefig(
        figures_dir / "quality_by_task.png",
        dpi=300,
        bbox_inches="tight",
        facecolor="white",
    )
    plt.close(fig)


def diagnostic_estimate(
    row: dict[str, str],
) -> tuple[float, float, float]:
    point = as_float(
        row.get("equal_family_macro_bias_vs_independent_test_gain")
    )
    lower = as_float(row.get("family_cluster_ci_95_lower"))
    upper = as_float(row.get("family_cluster_ci_95_upper"))

    if not math.isfinite(point):
        if math.isfinite(lower) and math.isfinite(upper):
            point = 0.5 * (lower + upper)
        elif math.isfinite(lower):
            point = lower
        elif math.isfinite(upper):
            point = upper

    if not math.isfinite(point):
        return math.nan, math.nan, math.nan
    if not math.isfinite(lower):
        lower = point
    if not math.isfinite(upper):
        upper = point
    return point, min(lower, upper), max(lower, upper)


def build_diagnostic_index(
    rows: list[dict[str, str]],
) -> dict[tuple[str, str, str], tuple[float, float, float]]:
    grouped: dict[
        tuple[str, str, str], list[tuple[float, float, float]]
    ] = defaultdict(list)

    for row in rows:
        estimate = diagnostic_estimate(row)
        if not math.isfinite(estimate[0]):
            continue
        key = (
            row["metric_name"],
            row["action"],
            row["diagnostic_method"],
        )
        grouped[key].append(estimate)

    aggregated = {}
    for key, values in grouped.items():
        point = finite_mean(value[0] for value in values)
        lower = finite_mean(value[1] for value in values)
        upper = finite_mean(value[2] for value in values)
        aggregated[key] = (point, min(lower, upper), max(lower, upper))
    return aggregated


def extract_action_frequencies(
    rows: list[dict[str, str]],
    fields: set[str],
) -> tuple[dict[tuple[str, str, str], float], str]:
    buckets: dict[tuple[str, str, str], list[float]] = defaultdict(list)

    if {"row_type", "policy", "action"} <= fields:
        task_rows = [
            row for row in rows if row["row_type"] == "task02_action_frequency"
        ]
        for row in task_rows:
            frequency = (
                as_float(row.get("action_frequency"))
                if "action_frequency" in fields
                else math.nan
            )
            if not math.isfinite(frequency) and {
                "action_count",
                "eligible_cell_count",
            } <= fields:
                count = as_float(row.get("action_count"))
                eligible = as_float(row.get("eligible_cell_count"))
                if math.isfinite(count) and math.isfinite(eligible) and eligible > 0:
                    frequency = count / eligible
            if math.isfinite(frequency):
                key = (
                    row["policy"],
                    row.get("missing_feature_treatment", "reported"),
                    row["action"],
                )
                buckets[key].append(frequency)

    if buckets:
        return (
            {key: finite_mean(values) for key, values in buckets.items()},
            "reported missing-feature treatments",
        )

    fallback_columns = {
        "raw": "raw_action_frequency",
        "temperature_scaled": "temperature_scaled_action_frequency",
        "diagonal_calibrated": "diagonal_calibrated_action_frequency",
    }
    if not {"policy", "nll_weight", "scale_estimator"} <= fields:
        raise ValueError(
            "Objective artifact lacks both long and wide action-frequency fields"
        )
    available_fallbacks = {
        action: column
        for action, column in fallback_columns.items()
        if column in fields
    }
    if not available_fallbacks:
        raise ValueError("No real action-frequency columns are available")

    candidate_rows = [
        row
        for row in rows
        if row.get("row_type") == "weighted_normalized_regret"
    ]
    weights = sorted(
        {
            as_float(row.get("nll_weight"))
            for row in candidate_rows
            if math.isfinite(as_float(row.get("nll_weight")))
        }
    )
    scales = sorted(
        {
            row.get("scale_estimator", "")
            for row in candidate_rows
            if row.get("scale_estimator", "")
        }
    )
    if not weights or not scales:
        raise ValueError("No weighted objective rows support frequency fallback")

    selected_weight = weights[len(weights) // 2]
    selected_scale = "sd" if "sd" in scales else scales[0]
    treatment = f"{selected_scale.upper()}, NLL weight {selected_weight:g}"

    for row in candidate_rows:
        if (
            as_float(row.get("nll_weight")) != selected_weight
            or row.get("scale_estimator") != selected_scale
        ):
            continue
        for action, column in available_fallbacks.items():
            frequency = as_float(row.get(column))
            if math.isfinite(frequency):
                buckets[(row["policy"], treatment, action)].append(frequency)

    if not buckets:
        raise ValueError("Action-frequency fallback produced no usable rows")
    return (
        {key: finite_mean(values) for key, values in buckets.items()},
        treatment,
    )


def select_numeric_column(
    rows: list[dict[str, str]],
    fields: set[str],
    candidates: Iterable[str],
) -> str:
    for column in candidates:
        if column in fields and any(
            math.isfinite(as_float(row.get(column))) for row in rows
        ):
            return column
    raise ValueError(
        "None of the real numeric fallback columns are populated: "
        + ", ".join(candidates)
    )


def make_mechanism_figure(
    diagnostic_rows: list[dict[str, str]],
    diagnostic_fields: set[str],
    objective_rows: list[dict[str, str]],
    objective_fields: set[str],
) -> None:
    require_columns(
        diagnostic_fields,
        {"metric_name", "action", "diagnostic_method"},
        DIAGNOSTIC_PATH,
    )
    require_columns(
        objective_fields,
        {"row_type", "policy"},
        OBJECTIVE_PATH,
    )

    diagnostics = build_diagnostic_index(diagnostic_rows)
    if not diagnostics:
        raise ValueError("No usable diagnostic estimates were found")

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(14.2, 10.4),
        constrained_layout=True,
    )
    ax_a, ax_b, ax_c, ax_d = axes.flat

    available_metrics = sorted({key[0] for key in diagnostics})
    primary_metric = "nll" if "nll" in available_metrics else available_metrics[0]
    preferred_combinations = [
        ("diagonal_calibrated", "apparent"),
        ("diagonal_calibrated", "crossfitted_oof"),
        ("temperature_scaled", "apparent"),
        ("temperature_scaled", "crossfitted_oof"),
    ]
    combinations = [
        combination
        for combination in preferred_combinations
        if (primary_metric, *combination) in diagnostics
    ]
    if not combinations:
        combinations = sorted(
            {
                (action, method)
                for metric, action, method in diagnostics
                if metric == primary_metric
            }
        )

    y_positions = np.arange(len(combinations), dtype=float)
    method_labels = {
        "apparent": "apparent",
        "crossfitted_oof": "cross-fitted OOF",
    }
    for y, (action, method) in zip(y_positions, combinations):
        point, lower, upper = diagnostics[(primary_metric, action, method)]
        color = ACTION_COLORS.get(action, PALETTE["blue"])
        marker = "o" if method == "apparent" else "s"
        horizontal_interval(
            ax_a,
            point,
            lower,
            upper,
            y,
            color,
            marker=marker,
            filled=method == "apparent",
        )

    ax_a.axvline(0.0, color=PALETTE["ink"], linewidth=0.9)
    ax_a.set_yticks(y_positions)
    ax_a.set_yticklabels(
        [
            f"{ACTION_LABELS.get(action, humanize(action))} — "
            f"{method_labels.get(method, humanize(method))}"
            for action, method in combinations
        ]
    )
    ax_a.invert_yaxis()
    ax_a.set_xlabel("Diagnostic gain − independent-test gain")
    metric_title = METRIC_LABELS.get(primary_metric, humanize(primary_metric))
    ax_a.set_title(
        f"A   Diagnostic bias in {metric_title.lower()}",
        loc="left",
        pad=10,
    )
    ax_a.text(
        0.02,
        0.04,
        "negative = optimistic",
        transform=ax_a.transAxes,
        color=PALETTE["gray"],
        fontsize=7.8,
        ha="left",
        va="bottom",
    )
    ax_a.xaxis.set_major_locator(MaxNLocator(6))
    style_axis(ax_a, "x")

    coverage_metrics = sorted(
        (
            (coverage_from_metric(metric), metric)
            for metric in available_metrics
            if math.isfinite(coverage_from_metric(metric))
        ),
        key=lambda item: item[0],
    )
    coverage_mode = bool(coverage_metrics)
    if coverage_mode:
        x_base = np.asarray([item[0] for item in coverage_metrics])
        diagnostic_metrics = [item[1] for item in coverage_metrics]
    else:
        diagnostic_metrics = [
            metric for metric in available_metrics if metric != primary_metric
        ][:5]
        x_base = np.arange(len(diagnostic_metrics), dtype=float)

    series = [
        combination
        for combination in preferred_combinations
        if any(
            (metric, *combination) in diagnostics
            for metric in diagnostic_metrics
        )
    ]
    if not series:
        raise ValueError("No diagnostic series are available for panel B")

    if len(x_base) > 1:
        spacing = float(np.min(np.diff(x_base)))
    else:
        spacing = 1.0
    offsets = np.linspace(-0.09 * spacing, 0.09 * spacing, len(series))

    for offset, (action, method) in zip(offsets, series):
        x_values = []
        points = []
        lower_errors = []
        upper_errors = []
        for x, metric in zip(x_base, diagnostic_metrics):
            key = (metric, action, method)
            if key not in diagnostics:
                continue
            point, lower, upper = diagnostics[key]
            scale = 100.0 if coverage_mode else 1.0
            x_values.append(x + offset)
            points.append(point * scale)
            lower_errors.append(max(0.0, (point - lower) * scale))
            upper_errors.append(max(0.0, (upper - point) * scale))

        if not x_values:
            continue
        color = ACTION_COLORS.get(action, PALETTE["blue"])
        marker = "o" if method == "apparent" else "s"
        linestyle = "-" if method == "apparent" else "--"
        ax_b.errorbar(
            x_values,
            points,
            yerr=np.asarray([lower_errors, upper_errors]),
            color=color,
            marker=marker,
            linestyle=linestyle,
            markerfacecolor=color if method == "apparent" else "white",
            markeredgecolor=color,
            markeredgewidth=0.9,
            elinewidth=0.9,
            capsize=2.0,
            label=(
                f"{ACTION_LABELS.get(action, humanize(action))}, "
                f"{method_labels.get(method, humanize(method))}"
            ),
        )

    ax_b.axhline(0.0, color=PALETTE["ink"], linewidth=0.9)
    ax_b.set_xticks(x_base)
    if coverage_mode:
        ax_b.set_xticklabels([f"{100 * value:.0f}" for value in x_base])
        ax_b.set_xlabel("Coverage target (%)")
        ax_b.set_ylabel("Bias in selective-risk gain (percentage points)")
        panel_b_title = "B   Diagnostic bias across selective coverage"
    else:
        ax_b.set_xticklabels(
            [METRIC_LABELS.get(metric, humanize(metric)) for metric in diagnostic_metrics],
            rotation=18,
            ha="right",
        )
        ax_b.set_xlabel("Metric")
        ax_b.set_ylabel("Bias versus independent-test gain")
        panel_b_title = "B   Diagnostic bias across metrics"

    ax_b.set_title(panel_b_title, loc="left", pad=10)
    ax_b.text(
        0.02,
        0.04,
        "negative = optimistic",
        transform=ax_b.transAxes,
        color=PALETTE["gray"],
        fontsize=7.8,
        ha="left",
        va="bottom",
    )
    ax_b.yaxis.set_major_locator(MaxNLocator(6))
    style_axis(ax_b, "y")
    ax_b.legend(loc="best", ncol=2, columnspacing=1.0, handlelength=2.2)

    frequencies, frequency_source = extract_action_frequencies(
        objective_rows, objective_fields
    )
    available_policies = sorted({key[0] for key in frequencies})
    preferred_policies = [
        "existing_skip_policy",
        "direct_crossfitted_validation_selector",
        "same_split_selector",
    ]
    selected_policies = [
        policy for policy in preferred_policies if policy in available_policies
    ]
    selected_policies.extend(
        policy
        for policy in available_policies
        if policy not in selected_policies
        and not policy.startswith("always_")
        and policy != "raw"
    )
    selected_policies = selected_policies[:3]
    if not selected_policies:
        selected_policies = available_policies[:3]

    available_treatments = sorted({key[1] for key in frequencies})
    preferred_treatments = [
        "complete_case",
        "conservative_raw_default",
        "missing_indicator_fold_median",
    ]
    selected_treatments = [
        treatment
        for treatment in preferred_treatments
        if treatment in available_treatments
    ]
    selected_treatments.extend(
        treatment
        for treatment in available_treatments
        if treatment not in selected_treatments
    )

    entries: list[tuple[float, str, str]] = []
    position = 0.0
    for policy in selected_policies:
        for treatment in selected_treatments:
            if any(
                (policy, treatment, action) in frequencies
                for action in ACTION_LABELS
            ):
                entries.append((position, policy, treatment))
                position += 1.0
        position += 0.45

    if not entries:
        raise ValueError("No action-frequency entries are available")

    action_order = ["raw", "temperature_scaled", "diagonal_calibrated"]
    action_hatches = {
        "raw": "",
        "temperature_scaled": "//",
        "diagonal_calibrated": "..",
    }
    legend_handles = []
    for action in action_order:
        legend_handles.append(
            plt.Rectangle(
                (0, 0),
                1,
                1,
                facecolor=ACTION_COLORS[action],
                edgecolor="white",
                hatch=action_hatches[action],
                label=ACTION_LABELS[action],
            )
        )

    for y, policy, treatment in entries:
        left = 0.0
        for action in action_order:
            key = (policy, treatment, action)
            if key not in frequencies:
                continue
            value = frequencies[key]
            if not math.isfinite(value) or value < 0:
                continue
            ax_c.barh(
                y,
                value,
                left=left,
                height=0.68,
                color=ACTION_COLORS[action],
                edgecolor="white",
                linewidth=0.7,
                hatch=action_hatches[action],
            )
            if value >= 0.14:
                ax_c.text(
                    left + value / 2.0,
                    y,
                    f"{100 * value:.0f}%",
                    ha="center",
                    va="center",
                    color="white",
                    fontsize=7.1,
                    fontweight="semibold",
                )
            left += value

    ax_c.set_yticks([entry[0] for entry in entries])
    ax_c.set_yticklabels(
        [
            f"{POLICY_LABELS.get(policy, humanize(policy))} · "
            f"{TREATMENT_LABELS.get(treatment, treatment)}"
            for _, policy, treatment in entries
        ]
    )
    ax_c.invert_yaxis()
    ax_c.set_xlim(0.0, 1.0)
    ax_c.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
    ax_c.set_xlabel("Fraction of eligible task cells")
    ax_c.set_title("C   Selected calibration actions", loc="left", pad=10)
    ax_c.legend(
        handles=legend_handles,
        loc="lower right",
        ncol=3,
        columnspacing=0.9,
        handlelength=1.5,
    )
    ax_c.text(
        0.99,
        0.02,
        frequency_source,
        transform=ax_c.transAxes,
        ha="right",
        va="bottom",
        fontsize=7.5,
        color=PALETTE["gray"],
    )
    style_axis(ax_c, "x")

    require_columns(
        objective_fields,
        {"nll_weight", "scale_estimator"},
        OBJECTIVE_PATH,
    )
    objective_column = select_numeric_column(
        objective_rows,
        objective_fields,
        (
            "equal_family_macro_objective_regret",
            "dataset_macro_objective_regret",
            "cell_macro_objective_regret",
        ),
    )

    weighted_rows = [
        row
        for row in objective_rows
        if row["row_type"] == "weighted_normalized_regret"
        and math.isfinite(as_float(row.get("nll_weight")))
        and math.isfinite(as_float(row.get(objective_column)))
    ]
    if not weighted_rows:
        weighted_rows = [
            row
            for row in objective_rows
            if math.isfinite(as_float(row.get("nll_weight")))
            and math.isfinite(as_float(row.get(objective_column)))
        ]
    if not weighted_rows:
        raise ValueError("No objective-sensitivity rows are available")

    scale_estimators = sorted(
        {
            row["scale_estimator"]
            for row in weighted_rows
            if row.get("scale_estimator")
        }
    )
    selected_scale = "sd" if "sd" in scale_estimators else scale_estimators[0]
    weighted_rows = [
        row for row in weighted_rows if row["scale_estimator"] == selected_scale
    ]

    objective_buckets: dict[tuple[str, float], list[float]] = defaultdict(list)
    for row in weighted_rows:
        weight = as_float(row.get("nll_weight"))
        value = as_float(row.get(objective_column))
        if math.isfinite(weight) and math.isfinite(value):
            objective_buckets[(row["policy"], weight)].append(value)

    objective_values = {
        key: finite_mean(values) for key, values in objective_buckets.items()
    }
    available_objective_policies = sorted(
        {policy for policy, _ in objective_values}
    )
    preferred_objective_policies = [
        "raw",
        "always_temperature_scaled",
        "existing_skip_policy",
        "same_split_selector",
        "direct_crossfitted_reselected",
    ]
    selected_objective_policies = [
        policy
        for policy in preferred_objective_policies
        if policy in available_objective_policies
    ]
    selected_objective_policies.extend(
        policy
        for policy in available_objective_policies
        if policy not in selected_objective_policies
        and policy != "three_action_test_oracle"
    )
    selected_objective_policies = selected_objective_policies[:5]

    policy_markers = {
        "raw": "o",
        "always_temperature_scaled": "^",
        "existing_skip_policy": "s",
        "same_split_selector": "D",
        "direct_crossfitted_reselected": "P",
    }
    for policy in selected_objective_policies:
        points = sorted(
            (
                (weight, value)
                for (candidate_policy, weight), value in objective_values.items()
                if candidate_policy == policy
            ),
            key=lambda item: item[0],
        )
        if not points:
            continue
        x_values = [item[0] for item in points]
        y_values = [item[1] for item in points]
        ax_d.plot(
            x_values,
            y_values,
            color=POLICY_COLORS.get(policy, PALETTE["blue"]),
            marker=policy_markers.get(policy, "o"),
            linestyle="--" if policy == "direct_crossfitted_reselected" else "-",
            markerfacecolor=(
                "white" if policy == "direct_crossfitted_reselected"
                else POLICY_COLORS.get(policy, PALETTE["blue"])
            ),
            markeredgewidth=0.9,
            label=POLICY_LABELS.get(policy, humanize(policy)),
        )

    all_weights = sorted({weight for _, weight in objective_values})
    ax_d.set_xticks(all_weights)
    ax_d.set_xlabel("NLL weight in normalized objective")
    y_label_by_column = {
        "equal_family_macro_objective_regret": (
            "Equal-family normalized objective regret"
        ),
        "dataset_macro_objective_regret": (
            "Dataset-macro normalized objective regret"
        ),
        "cell_macro_objective_regret": (
            "Cell-macro normalized objective regret"
        ),
    }
    ax_d.set_ylabel(
        y_label_by_column.get(objective_column, humanize(objective_column))
    )
    ax_d.set_title(
        f"D   Objective-weight sensitivity ({selected_scale.upper()} scale)",
        loc="left",
        pad=10,
    )
    ax_d.yaxis.set_major_locator(MaxNLocator(6))
    ax_d.margins(x=0.03)
    style_axis(ax_d, "y")
    ax_d.legend(loc="best", ncol=2, columnspacing=1.0, handlelength=2.1)

    fig.savefig(
        figures_dir / "mechanism_diagnostics.png",
        dpi=300,
        bbox_inches="tight",
        facecolor="white",
    )
    plt.close(fig)


def main() -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)

    results = load_json(RESULTS_PATH)
    claim_status = load_json(CLAIM_STATUS_PATH)
    diagnostic_rows, diagnostic_fields = load_csv(DIAGNOSTIC_PATH)
    objective_rows, objective_fields = load_csv(OBJECTIVE_PATH)

    claims = build_claim_index(claim_status)
    make_quality_figure(results, claims)
    make_mechanism_figure(
        diagnostic_rows,
        diagnostic_fields,
        objective_rows,
        objective_fields,
    )


if __name__ == "__main__":
    main()