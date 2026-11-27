from pathlib import Path
import csv
import json
import math
from collections import Counter, defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch, Patch
from matplotlib.ticker import MaxNLocator, PercentFormatter


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"


ARTIFACTS = {
    "task03_status": project_root
    / "exp/revrun_20260724_074808_r02_task_03/.ara_codex_status.json",
    "task03_results": project_root
    / "exp/revrun_20260724_074808_r02_task_03/results.json",
    "task02_status": project_root
    / "exp/revrun_20260724_074808_r02_task_02/.ara_codex_status.json",
    "task01_results": project_root
    / "exp/revrun_20260724_074808_r02_task_01/results.json",
    "research_seed": project_root
    / "exp/revrun_20260724_074808_r02_task_01/research_seed.json",
    "prompt_audit": project_root
    / (
        "exp/revrun_20260724_074808_r02_task_01/"
        "remediation/task_01/legacy_prompt_audit.csv"
    ),
    "model_specs": project_root
    / (
        "exp/revrun_20260724_074808_r02_task_01/"
        "remediation/task_01/model_specifications_54.csv"
    ),
    "data_model": project_root
    / (
        "exp/revrun_20260724_074808_r02_task_01/"
        "remediation/task_01/authoritative_data_model_spec.json"
    ),
}


BLUE = "#3B6FB6"
BLUE_LIGHT = "#E7EFF9"
GREEN = "#2A9D6F"
GREEN_LIGHT = "#E4F4ED"
ORANGE = "#E28E2C"
ORANGE_LIGHT = "#FBF0DF"
DARK = "#26333D"
MID_GREY = "#66727C"
GRID = "#D8DEE5"
WHITE = "#FFFFFF"

OUTPUT_DPI = 360
QUALITY_FIGSIZE = (14.8, 7.8)
DIAGNOSTICS_FIGSIZE = (14.8, 10.8)
OUTPUT_PADDING = 0.14


def configure_style():
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
            "mathtext.fontset": "dejavuserif",
            "font.size": 11,
            "axes.titlesize": 13,
            "axes.titleweight": "semibold",
            "axes.labelsize": 11.5,
            "axes.linewidth": 0.85,
            "axes.edgecolor": DARK,
            "axes.labelcolor": DARK,
            "axes.axisbelow": True,
            "xtick.color": DARK,
            "ytick.color": DARK,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "legend.fontsize": 9,
            "legend.title_fontsize": 9.5,
            "lines.linewidth": 2.0,
            "lines.markersize": 6,
            "figure.facecolor": WHITE,
            "axes.facecolor": WHITE,
            "savefig.facecolor": WHITE,
            "savefig.dpi": OUTPUT_DPI,
            "axes.unicode_minus": False,
        }
    )


def load_json(path, required_keys=()):
    if not path.is_file():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    missing = [key for key in required_keys if key not in payload]
    if missing:
        raise ValueError(f"{path} lacks required keys: {missing}")
    return payload


def load_csv(path):
    if not path.is_file():
        raise FileNotFoundError(f"Required artifact not found: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"Artifact contains no data rows: {path}")
    return rows


def require_columns(rows, required, artifact_name):
    available = set(rows[0])
    missing = [column for column in required if column not in available]
    if missing:
        raise ValueError(
            f"{artifact_name} lacks required columns {missing}; "
            f"available columns are {sorted(available)}"
        )


def first_available_column(rows, preferred, fallbacks=()):
    available = set(rows[0])
    for column in (preferred, *fallbacks):
        if column in available:
            return column
    return None


def as_float(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def humanize(value):
    return str(value).replace("_", " ").strip().title()


def style_numeric_axis(ax, grid_axis="y"):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.7, alpha=0.75)


def extract_missing_paths(message):
    if not isinstance(message, str):
        return []
    start = message.find("[")
    end = message.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        values = json.loads(message[start : end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(values, list):
        return []
    return [value for value in values if isinstance(value, str)]


def rate_from_row(row, rate_column, count_column):
    rate = as_float(row.get(rate_column))
    if rate is not None:
        return rate
    count = as_float(row.get(count_column))
    n_rows = as_float(row.get("n_rows"))
    if count is not None and n_rows not in (None, 0):
        return count / n_rows
    return None


def draw_status_box(ax, x, y, headline, detail, facecolor, edgecolor):
    width, height = 0.82, 0.62
    patch = FancyBboxPatch(
        (x - width / 2, y - height / 2),
        width,
        height,
        boxstyle="round,pad=0.035,rounding_size=0.045",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=1.35,
    )
    ax.add_patch(patch)
    ax.text(
        x,
        y + 0.105,
        headline,
        ha="center",
        va="center",
        color=DARK,
        fontsize=11,
        fontweight="semibold",
    )
    ax.text(
        x,
        y - 0.105,
        detail,
        ha="center",
        va="center",
        color=MID_GREY,
        fontsize=9.2,
        linespacing=1.25,
    )


def make_quality_figure(
    task01_results,
    task02_status,
    task03_status,
    task03_results,
):
    registered_outputs = len(task01_results.get("outputs", {}))
    validations = task01_results.get("validations", {})
    validation_total = len(validations)
    validation_passed = sum(bool(value) for value in validations.values())

    missing_inputs = extract_missing_paths(task03_results.get("error", ""))
    expected_outputs = task03_results.get("expected_outputs", [])
    expected_output_count = (
        len(expected_outputs) if isinstance(expected_outputs, list) else 0
    )

    task01_success = bool(task01_results.get("success"))
    task03_success = bool(task03_results.get("success"))
    task02_rescued = bool(task02_status.get("completed_via_timeout_rescue"))
    task03_rescued = bool(task03_status.get("completed_via_timeout_rescue"))

    task01_evidence_supported = (
        task01_success
        and registered_outputs > 0
        and validation_total > 0
        and validation_passed == validation_total
    )

    fig, ax = plt.subplots(
        figsize=QUALITY_FIGSIZE,
        constrained_layout=True,
    )

    task_labels = [
        "Task 1\nDesign and provenance",
        "Task 2\nPrompt-corrected inputs",
        "Task 3\nPredictive comparison",
    ]

    task01_state = humanize(task01_results.get("status", "unknown"))
    task02_state = humanize(task02_status.get("state", "unknown"))
    task03_result_state = humanize(task03_results.get("status", "unknown"))
    task03_wrapper_state = humanize(task03_status.get("state", "unknown"))

    draw_status_box(
        ax,
        0,
        1,
        task01_state,
        "analysis result",
        GREEN_LIGHT if task01_success else ORANGE_LIGHT,
        GREEN if task01_success else ORANGE,
    )
    draw_status_box(
        ax,
        1,
        1,
        task02_state,
        "wrapper state"
        + ("\ntimeout rescue" if task02_rescued else ""),
        BLUE_LIGHT,
        BLUE,
    )
    draw_status_box(
        ax,
        2,
        1,
        task03_result_state,
        f"wrapper: {task03_wrapper_state.lower()}"
        + ("\ntimeout rescue" if task03_rescued else ""),
        GREEN_LIGHT if task03_success else ORANGE_LIGHT,
        GREEN if task03_success else ORANGE,
    )

    task01_detail = (
        f"{registered_outputs} registered artifacts\n"
        f"{validation_passed}/{validation_total} checks passed"
    )
    draw_status_box(
        ax,
        0,
        0,
        "Artifact-supported" if task01_evidence_supported else "Incomplete",
        task01_detail,
        GREEN_LIGHT if task01_evidence_supported else ORANGE_LIGHT,
        GREEN if task01_evidence_supported else ORANGE,
    )

    if missing_inputs:
        task02_detail = f"{len(missing_inputs)} required inputs\nreported missing"
    else:
        task02_detail = humanize(
            task03_results.get("error_type", "upstream evidence unverified")
        )
    draw_status_box(
        ax,
        1,
        0,
        "Unavailable" if missing_inputs else "Unverified",
        task02_detail,
        ORANGE_LIGHT,
        ORANGE,
    )

    task03_detail = (
        f"{expected_output_count} expected outputs\nblocked upstream"
        if expected_output_count
        else "blocked upstream"
    )
    draw_status_box(
        ax,
        2,
        0,
        "Available" if task03_success else "Not estimated",
        task03_detail,
        GREEN_LIGHT if task03_success else ORANGE_LIGHT,
        GREEN if task03_success else ORANGE,
    )

    for left, right in ((0, 1), (1, 2)):
        ax.annotate(
            "",
            xy=(right - 0.46, 0),
            xytext=(left + 0.46, 0),
            arrowprops={
                "arrowstyle": "-|>",
                "color": MID_GREY,
                "linewidth": 1.15,
                "linestyle": "--",
                "shrinkA": 1,
                "shrinkB": 1,
            },
            zorder=0,
        )

    ax.set_xlim(-0.58, 2.58)
    ax.set_ylim(-0.58, 2.02)
    ax.set_xticks(range(3), task_labels)
    ax.set_yticks([0, 1], ["Scientific evidence", "Recorded task state"])
    ax.tick_params(axis="x", length=0, pad=10)
    ax.tick_params(axis="y", length=0, pad=9)
    ax.set_xlabel("Registered workflow stage", labelpad=12)
    ax.set_title(
        "Completion labels did not establish predictive-evidence readiness",
        loc="left",
        pad=15,
    )

    legend_handles = [
        Patch(
            facecolor=GREEN_LIGHT,
            edgecolor=GREEN,
            linewidth=1.2,
            label="Artifact-supported",
        ),
        Patch(
            facecolor=BLUE_LIGHT,
            edgecolor=BLUE,
            linewidth=1.2,
            label="Administrative completion only",
        ),
        Patch(
            facecolor=ORANGE_LIGHT,
            edgecolor=ORANGE,
            linewidth=1.2,
            label="Unavailable or failed",
        ),
    ]
    ax.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.975),
        ncol=3,
        frameon=False,
        columnspacing=1.8,
        handlelength=1.4,
    )
    for spine in ax.spines.values():
        spine.set_visible(False)

    fig.savefig(
        figures_dir / "quality_by_task.png",
        dpi=OUTPUT_DPI,
        bbox_inches="tight",
        pad_inches=OUTPUT_PADDING,
    )
    plt.close(fig)


def get_fold_counts(task01_results, data_model):
    preferred = task01_results.get("key_metrics", {}).get(
        "analysis_fold_counts"
    )
    fallback = (
        data_model.get("data", {})
        .get("cohort", {})
        .get("fold_counts_included")
    )
    raw = preferred if isinstance(preferred, dict) and preferred else fallback
    if not isinstance(raw, dict) or not raw:
        raise ValueError(
            "No fold-count mapping is available in the listed artifacts."
        )

    parsed = []
    for fold, count in raw.items():
        numeric_count = as_float(count)
        if numeric_count is not None:
            parsed.append((str(fold), int(round(numeric_count))))
    if not parsed:
        raise ValueError("Fold-count mapping contains no numeric counts.")

    def fold_sort_key(item):
        value = as_float(item[0])
        return (0, value) if value is not None else (1, item[0])

    return sorted(parsed, key=fold_sort_key)


def get_overall_audit_row(audit_rows):
    require_columns(
        audit_rows,
        ["scope", "n_rows"],
        "legacy_prompt_audit.csv",
    )
    for row in audit_rows:
        if str(row.get("scope", "")).strip().lower() == "overall":
            return row

    condition_rows = [
        row
        for row in audit_rows
        if str(row.get("scope", "")).strip().lower() == "condition"
    ]
    if not condition_rows:
        raise ValueError(
            "Prompt audit has neither an overall nor condition rows."
        )

    total = sum(as_float(row.get("n_rows")) or 0 for row in condition_rows)
    if total <= 0:
        raise ValueError(
            "Prompt-audit row counts are nonnumeric or zero."
        )

    aggregate = {"scope": "derived_overall", "n_rows": str(total)}
    pairs = [
        ("instruction_rate", "instruction_n"),
        ("question_rate", "question_n"),
        ("context_label_rate", "context_label_n"),
        ("answer_cue_rate", "answer_cue_n"),
        ("all_fixed_fields_rate", "all_fixed_fields_n"),
        ("was_truncated_rate", "was_truncated_n"),
        (
            "corrected_all_fixed_fields_rate",
            "corrected_all_fixed_fields_n",
        ),
    ]
    for rate_column, count_column in pairs:
        numerator = 0.0
        supported = True
        for row in condition_rows:
            count = as_float(row.get(count_column))
            n_rows = as_float(row.get("n_rows"))
            if count is None:
                rate = as_float(row.get(rate_column))
                if rate is None or n_rows is None:
                    supported = False
                    break
                count = rate * n_rows
            numerator += count
        if supported:
            aggregate[rate_column] = str(numerator / total)
    return aggregate


def prompt_survival_items(overall_row, research_seed, data_model):
    candidates = [
        ("Instruction", "instruction_rate", "instruction_n", BLUE),
        ("Question", "question_rate", "question_n", BLUE),
        (
            "Context label",
            "context_label_rate",
            "context_label_n",
            BLUE,
        ),
        ("Answer cue", "answer_cue_rate", "answer_cue_n", ORANGE),
        (
            "All fixed fields",
            "all_fixed_fields_rate",
            "all_fixed_fields_n",
            ORANGE,
        ),
        (
            "All fixed fields (corrected)",
            "corrected_all_fixed_fields_rate",
            "corrected_all_fixed_fields_n",
            GREEN,
        ),
    ]

    items = []
    for label, rate_column, count_column, color in candidates:
        value = rate_from_row(overall_row, rate_column, count_column)
        if value is not None:
            items.append(
                (
                    label,
                    min(max(value, 0.0), 1.0),
                    color,
                )
            )

    labels = {item[0] for item in items}
    if "Answer cue" not in labels:
        fallback = (
            research_seed.get("trigger", {})
            .get("legacy_complete_answer_cue_survival_rate")
        )
        value = as_float(fallback)
        if value is not None:
            items.append(
                (
                    "Answer cue",
                    min(max(value, 0.0), 1.0),
                    ORANGE,
                )
            )

    if "All fixed fields (corrected)" not in labels:
        fallback = (
            data_model.get("readers", {})
            .get("legacy_prompt_failure", {})
            .get("corrected_all_fixed_fields_survival_rate")
        )
        value = as_float(fallback)
        if value is not None:
            items.append(
                (
                    "All fixed fields (corrected)",
                    min(max(value, 0.0), 1.0),
                    GREEN,
                )
            )

    if not items:
        truncation = rate_from_row(
            overall_row,
            "was_truncated_rate",
            "was_truncated_n",
        )
        if truncation is None:
            raise ValueError(
                "No usable prompt-survival diagnostic is available."
            )
        items = [
            ("Rows not truncated", 1.0 - truncation, ORANGE),
            ("Rows truncated", truncation, BLUE),
        ]
    return items


def truncation_count(row):
    n_rows = as_float(row.get("n_rows"))
    if n_rows is None or n_rows <= 0:
        return None, None

    count = as_float(row.get("was_truncated_n"))
    if count is not None:
        return count, n_rows

    rate = as_float(row.get("was_truncated_rate"))
    if rate is not None:
        return rate * n_rows, n_rows

    fixed_fields_rate = as_float(row.get("all_fixed_fields_rate"))
    if fixed_fields_rate is not None:
        return (1.0 - fixed_fields_rate) * n_rows, n_rows

    return None, None


def aggregate_truncation(audit_rows):
    require_columns(
        audit_rows,
        ["scope", "dataset", "n_rows"],
        "legacy_prompt_audit.csv",
    )
    grouping_column = first_available_column(
        audit_rows,
        "nominal_retention",
        ("compressor_condition",),
    )
    if grouping_column is None:
        raise ValueError(
            "Prompt audit lacks nominal_retention and compressor_condition."
        )

    aggregated = defaultdict(lambda: [0.0, 0.0])
    for row in audit_rows:
        if str(row.get("scope", "")).strip().lower() != "condition":
            continue
        dataset = str(row.get("dataset", "")).strip()
        raw_group = str(row.get(grouping_column, "")).strip()
        if not dataset or not raw_group:
            continue

        if grouping_column == "nominal_retention":
            group = as_float(raw_group)
            if group is None:
                continue
        else:
            group = raw_group

        numerator, denominator = truncation_count(row)
        if numerator is None or denominator is None:
            continue
        aggregated[(dataset, group)][0] += numerator
        aggregated[(dataset, group)][1] += denominator

    if not aggregated:
        raise ValueError(
            "No usable condition-level truncation data are available."
        )

    series = defaultdict(dict)
    for (dataset, group), (numerator, denominator) in aggregated.items():
        series[dataset][group] = numerator / denominator

    return grouping_column, series


def short_predictor_label(label):
    normalized = str(label).strip()
    replacements = {
        "Nominal retention": "Nominal",
        "Final-visible retention": "Final-visible",
        "Native saliency retention": "Native saliency",
    }
    return replacements.get(
        normalized,
        normalized.replace(" retention", ""),
    )


def short_endpoint_label(endpoint):
    labels = {
        "em_delta": "EM Δ",
        "f1_delta": "F1 Δ",
        "em_drop_1": "EM drop ≥ 1",
        "f1_drop_ge_0_05": "F1 drop ≥ .05",
        "f1_drop_ge_0_10": "F1 drop ≥ .10",
        "f1_drop_ge_0_20": "F1 drop ≥ .20",
    }
    return labels.get(
        str(endpoint),
        str(endpoint).replace("_", " "),
    )


def ordered_unique(values):
    return list(dict.fromkeys(values))


def draw_registry_panel(ax, specification_rows):
    predictor_column = first_available_column(
        specification_rows,
        "predictor_label",
        ("predictor_id", "predictor_source_column"),
    )
    endpoint_column = first_available_column(
        specification_rows,
        "endpoint_id",
        ("endpoint_type", "regime_id"),
    )

    if predictor_column is None or endpoint_column is None:
        fallback_column = first_available_column(
            specification_rows,
            "status",
            ("endpoint_type", "regime_id"),
        )
        if fallback_column is None:
            raise ValueError(
                "No usable model-registry grouping columns are available."
            )
        counts = Counter(
            row[fallback_column] for row in specification_rows
        )
        labels = list(counts)
        values = [counts[label] for label in labels]
        ax.bar(
            range(len(labels)),
            values,
            color=BLUE,
            edgecolor=WHITE,
            linewidth=0.7,
        )
        ax.set_xticks(
            range(len(labels)),
            [humanize(label) for label in labels],
        )
        ax.set_ylabel("Registered specifications")
        ax.set_title(
            (
                "D | Registered model grid "
                f"({len(specification_rows)} specifications)"
            ),
            loc="left",
        )
        style_numeric_axis(ax, "y")
        return

    predictors = ordered_unique(
        row[predictor_column] for row in specification_rows
    )
    endpoints = ordered_unique(
        row[endpoint_column] for row in specification_rows
    )
    counts = Counter(
        (row[predictor_column], row[endpoint_column])
        for row in specification_rows
    )
    matrix = [
        [
            counts[(predictor, endpoint)]
            for endpoint in endpoints
        ]
        for predictor in predictors
    ]

    maximum = max(max(row) for row in matrix) if matrix else 1
    registry_cmap = LinearSegmentedColormap.from_list(
        "registry_blue",
        ["#F4F7FB", BLUE],
    )
    image = ax.imshow(
        matrix,
        cmap=registry_cmap,
        vmin=0,
        vmax=max(maximum, 1),
        interpolation="nearest",
        aspect="equal",
    )

    for row_index, row in enumerate(matrix):
        for column_index, value in enumerate(row):
            text_color = (
                WHITE if value >= 0.58 * maximum else DARK
            )
            ax.text(
                column_index,
                row_index,
                f"{value}",
                ha="center",
                va="center",
                color=text_color,
                fontsize=10,
                fontweight="semibold",
            )

    ax.set_xticks(
        range(len(endpoints)),
        [
            short_endpoint_label(endpoint)
            for endpoint in endpoints
        ],
        rotation=28,
        ha="right",
        rotation_mode="anchor",
    )
    ax.set_yticks(
        range(len(predictors)),
        [
            short_predictor_label(label)
            for label in predictors
        ],
    )
    ax.set_xlabel("Endpoint")
    ax.set_ylabel("Predictor")
    ax.set_title(
        (
            "D | Registered model grid "
            f"({len(specification_rows)} specifications)"
        ),
        loc="left",
    )
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_color(WHITE)
        spine.set_linewidth(1.0)

    colorbar = ax.figure.colorbar(
        image,
        ax=ax,
        fraction=0.045,
        pad=0.035,
    )
    colorbar.set_label("Registered regimes")
    colorbar.ax.yaxis.set_major_locator(
        MaxNLocator(integer=True)
    )
    colorbar.outline.set_linewidth(0.7)


def make_diagnostics_figure(
    task01_results,
    research_seed,
    audit_rows,
    specification_rows,
    data_model,
):
    fold_counts = get_fold_counts(task01_results, data_model)
    overall_row = get_overall_audit_row(audit_rows)
    survival_items = prompt_survival_items(
        overall_row,
        research_seed,
        data_model,
    )
    grouping_column, truncation_series = aggregate_truncation(
        audit_rows
    )

    fig, axes = plt.subplots(
        2,
        2,
        figsize=DIAGNOSTICS_FIGSIZE,
        constrained_layout=True,
    )
    ax_a, ax_b, ax_c, ax_d = axes.flat

    fold_labels = [fold for fold, _ in fold_counts]
    fold_values = [count for _, count in fold_counts]
    positions = list(range(len(fold_values)))
    bars = ax_a.bar(
        positions,
        fold_values,
        width=0.68,
        color=BLUE,
        edgecolor=WHITE,
        linewidth=0.8,
    )
    for bar, value in zip(bars, fold_values):
        ax_a.text(
            bar.get_x() + bar.get_width() / 2,
            value + max(fold_values) * 0.018,
            f"{value:,}",
            ha="center",
            va="bottom",
            color=DARK,
            fontsize=9.5,
        )
    mean_count = sum(fold_values) / len(fold_values)
    spread = max(fold_values) - min(fold_values)
    ax_a.axhline(
        mean_count,
        color=ORANGE,
        linewidth=1.5,
        linestyle="--",
        label=f"Mean = {mean_count:.1f}",
    )
    ax_a.text(
        0.98,
        0.91,
        f"Total = {sum(fold_values):,}\nSpread = {spread}",
        transform=ax_a.transAxes,
        ha="right",
        va="top",
        color=MID_GREY,
        fontsize=9.5,
    )
    ax_a.set_xticks(positions, fold_labels)
    ax_a.set_xlabel("Identifier fold")
    ax_a.set_ylabel("Locked identifiers")
    ax_a.set_ylim(0, max(fold_values) * 1.19)
    ax_a.set_title(
        "A | Outcome-independent fold balance",
        loc="left",
    )
    ax_a.legend(
        loc="upper left",
        frameon=False,
    )
    style_numeric_axis(ax_a, "y")

    labels = [item[0] for item in survival_items]
    values = [item[1] for item in survival_items]
    colors = [item[2] for item in survival_items]
    y_positions = list(range(len(labels)))
    bars = ax_b.barh(
        y_positions,
        values,
        height=0.64,
        color=colors,
        edgecolor=WHITE,
        linewidth=0.8,
    )
    for bar, value in zip(bars, values):
        ax_b.text(
            min(value + 0.018, 1.075),
            bar.get_y() + bar.get_height() / 2,
            f"{100 * value:.1f}%",
            ha="left",
            va="center",
            color=DARK,
            fontsize=9.3,
        )
    ax_b.set_yticks(y_positions, labels)
    ax_b.invert_yaxis()
    ax_b.set_xlim(0, 1.12)
    ax_b.set_xticks([0, 0.25, 0.50, 0.75, 1.00])
    ax_b.xaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=0)
    )
    ax_b.set_xlabel("Rows retaining the field completely")
    ax_b.set_title(
        "B | Prompt-field survival before and after correction",
        loc="left",
    )
    style_numeric_axis(ax_b, "x")

    palette = [BLUE, GREEN, ORANGE]
    markers = ["o", "s", "^"]
    if grouping_column == "nominal_retention":
        all_groups = sorted(
            {
                group
                for dataset_values in truncation_series.values()
                for group in dataset_values
            }
        )
        for index, (dataset, values_by_group) in enumerate(
            sorted(truncation_series.items())
        ):
            x_values = sorted(values_by_group)
            y_values = [
                values_by_group[value] for value in x_values
            ]
            ax_c.plot(
                x_values,
                y_values,
                color=palette[index % len(palette)],
                marker=markers[index % len(markers)],
                markeredgecolor=WHITE,
                markeredgewidth=0.7,
                label=humanize(dataset),
            )
        ax_c.set_xticks(all_groups)
        ax_c.xaxis.set_major_formatter(
            PercentFormatter(1.0, decimals=0)
        )
        ax_c.set_xlabel("Nominal retention")
    else:
        all_groups = ordered_unique(
            group
            for dataset_values in truncation_series.values()
            for group in dataset_values
        )
        group_positions = {
            group: index
            for index, group in enumerate(all_groups)
        }
        for index, (dataset, values_by_group) in enumerate(
            sorted(truncation_series.items())
        ):
            groups = sorted(
                values_by_group,
                key=group_positions.get,
            )
            ax_c.plot(
                [
                    group_positions[group]
                    for group in groups
                ],
                [
                    values_by_group[group]
                    for group in groups
                ],
                color=palette[index % len(palette)],
                marker=markers[index % len(markers)],
                markeredgecolor=WHITE,
                markeredgewidth=0.7,
                label=humanize(dataset),
            )
        ax_c.set_xticks(
            range(len(all_groups)),
            [humanize(group) for group in all_groups],
            rotation=25,
            ha="right",
        )
        ax_c.set_xlabel("Compressor condition")

    caps = sorted(
        {
            int(value)
            for row in audit_rows
            if (
                value := as_float(row.get("reader_cap"))
            )
            is not None
        }
    )
    cap_label = (
        f"Rows truncated at the {caps[0]}-token cap"
        if len(caps) == 1
        else "Rows truncated at the reader cap"
    )
    ax_c.set_ylim(0, 1.05)
    ax_c.set_yticks([0, 0.25, 0.50, 0.75, 1.00])
    ax_c.yaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=0)
    )
    ax_c.set_ylabel(cap_label)
    ax_c.set_title(
        "C | Legacy cap saturation across retention budgets",
        loc="left",
    )
    ax_c.text(
        0.02,
        0.06,
        "Weighted over available compressor conditions",
        transform=ax_c.transAxes,
        ha="left",
        va="bottom",
        color=MID_GREY,
        fontsize=8.8,
    )
    ax_c.legend(
        title="Dataset",
        loc="lower right",
        frameon=False,
    )
    style_numeric_axis(ax_c, "both")

    draw_registry_panel(ax_d, specification_rows)

    fig.savefig(
        figures_dir / "mechanism_diagnostics.png",
        dpi=OUTPUT_DPI,
        bbox_inches="tight",
        pad_inches=OUTPUT_PADDING,
    )
    plt.close(fig)


def main():
    configure_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    task03_status = load_json(
        ARTIFACTS["task03_status"],
        required_keys=(
            "state",
            "completed_via_timeout_rescue",
        ),
    )
    task03_results = load_json(
        ARTIFACTS["task03_results"],
        required_keys=(
            "error",
            "error_type",
            "expected_outputs",
            "status",
            "success",
        ),
    )
    task02_status = load_json(
        ARTIFACTS["task02_status"],
        required_keys=(
            "state",
            "completed_via_timeout_rescue",
        ),
    )
    task01_results = load_json(
        ARTIFACTS["task01_results"],
        required_keys=(
            "key_metrics",
            "outputs",
            "status",
            "success",
            "validations",
        ),
    )
    research_seed = load_json(
        ARTIFACTS["research_seed"],
        required_keys=(
            "confidence",
            "summary",
            "trigger",
        ),
    )
    audit_rows = load_csv(ARTIFACTS["prompt_audit"])
    specification_rows = load_csv(ARTIFACTS["model_specs"])
    data_model = load_json(
        ARTIFACTS["data_model"],
        required_keys=(
            "data",
            "identifier_folds",
            "model_specifications",
            "readers",
        ),
    )

    require_columns(
        audit_rows,
        [
            "scope",
            "dataset",
            "compressor_condition",
            "n_rows",
        ],
        "legacy_prompt_audit.csv",
    )
    require_columns(
        specification_rows,
        [
            "spec_id",
            "predictor_id",
            "endpoint_id",
            "regime_id",
            "status",
        ],
        "model_specifications_54.csv",
    )

    make_quality_figure(
        task01_results,
        task02_status,
        task03_status,
        task03_results,
    )
    make_diagnostics_figure(
        task01_results,
        research_seed,
        audit_rows,
        specification_rows,
        data_model,
    )


if __name__ == "__main__":
    main()