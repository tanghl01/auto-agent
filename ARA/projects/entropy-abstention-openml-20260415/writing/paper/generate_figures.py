from __future__ import annotations

import json
import math
import textwrap
from pathlib import Path
from typing import Any, Iterable

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"


ARTIFACT_PATHS = {
    "results": Path("exp/revrun_20260724_074808_r02_task_03/results.json"),
    "analysis_manifest": Path(
        "exp/revrun_20260724_074808_r02_task_03/remediation/final/"
        "final_analysis_manifest.json"
    ),
    "blockers": Path(
        "exp/revrun_20260724_074808_r02_task_03/remediation/final/"
        "reviewer_blocker_matrix.csv"
    ),
    "claims": Path(
        "exp/revrun_20260724_074808_r02_task_03/remediation/final/"
        "claim_disposition.json"
    ),
    "risk_coverage": Path(
        "exp/revrun_20260724_074808_r02_task_03/remediation/final/"
        "risk_coverage_summary.csv"
    ),
    "tie_sensitivity": Path(
        "exp/revrun_20260724_074808_r02_task_03/remediation/final/"
        "tie_bound_sensitivity.csv"
    ),
    "convergence": Path(
        "exp/revrun_20260724_074808_r02_task_03/remediation/final/"
        "convergence_stratified_results.csv"
    ),
    "heterogeneity": Path(
        "exp/revrun_20260724_074808_r02_task_03/remediation/final/"
        "learner_source_heterogeneity.csv"
    ),
    "leave_one_out": Path(
        "exp/revrun_20260724_074808_r02_task_03/remediation/final/"
        "leave_one_source_out.csv"
    ),
}


BLUE = "#3274A1"
DARK_BLUE = "#1E567A"
GREEN = "#2A9D8F"
DARK_GREEN = "#18786D"
PALE_GREEN = "#D8EFE9"
ORANGE = "#D9822B"
PALE_ORANGE = "#F7E1CC"
INK = "#262626"
MID_GRAY = "#707070"
LIGHT_GRAY = "#D9DEE3"


METHOD_LABELS = {
    "temperature": "Temperature scaling",
    "vector_scaling": "Vector scaling",
    "isotonic_ovr": "Isotonic OVR",
    "dirichlet_odir": "Dirichlet ODIR",
}


PUBLICATION_STYLE = {
    "font.family": "serif",
    "font.serif": [
        "DejaVu Serif",
        "Times New Roman",
        "Times",
        "STIXGeneral",
    ],
    "mathtext.fontset": "stix",
    "font.size": 10.2,
    "axes.titlesize": 12.2,
    "axes.titleweight": "semibold",
    "axes.labelsize": 10.5,
    "axes.linewidth": 0.8,
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "axes.axisbelow": True,
    "xtick.labelsize": 9.0,
    "ytick.labelsize": 9.0,
    "xtick.color": INK,
    "ytick.color": INK,
    "xtick.major.width": 0.7,
    "ytick.major.width": 0.7,
    "xtick.major.size": 3.5,
    "ytick.major.size": 3.5,
    "legend.fontsize": 8.6,
    "legend.frameon": False,
    "lines.linewidth": 1.8,
    "lines.markersize": 6.0,
    "grid.color": LIGHT_GRAY,
    "grid.linewidth": 0.65,
    "grid.alpha": 0.75,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "savefig.dpi": 300,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
}


def artifact_file(name: str) -> Path:
    if name not in ARTIFACT_PATHS:
        raise KeyError(f"Unknown artifact key: {name}")
    path = project_root / ARTIFACT_PATHS[name]
    if not path.is_file():
        raise FileNotFoundError(f"Required experiment artifact not found: {path}")
    return path


def load_json(name: str) -> dict[str, Any]:
    with artifact_file(name).open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{ARTIFACT_PATHS[name]} must contain a JSON object")
    return value


def load_csv(name: str) -> pd.DataFrame:
    frame = pd.read_csv(artifact_file(name))
    if len(frame.columns) == 0:
        raise ValueError(f"{ARTIFACT_PATHS[name]} has no CSV header")
    return frame


def require_mapping(
    parent: dict[str, Any],
    key: str,
    source: str,
) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"{source}.{key} must be a JSON object")
    return value


def require_list(
    parent: dict[str, Any],
    key: str,
    source: str,
) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        raise ValueError(f"{source}.{key} must be a JSON array")
    return value


def require_columns(
    frame: pd.DataFrame,
    columns: Iterable[str],
    source: str,
) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError(
            f"{source} is missing required columns: {', '.join(missing)}"
        )


def finite_number(value: Any) -> float | None:
    if isinstance(value, (bool, np.bool_)) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def count_value(value: Any, label: str) -> int:
    number = finite_number(value)
    if (
        number is None
        or number < 0
        or not math.isclose(number, round(number))
    ):
        raise ValueError(
            f"{label} must be a nonnegative integer; observed {value!r}"
        )
    return int(round(number))


def numeric_column(
    frame: pd.DataFrame,
    column: str,
    source: str,
) -> pd.Series:
    require_columns(frame, [column], source)
    values = pd.to_numeric(frame[column], errors="coerce").astype(float)
    values = values.replace([np.inf, -np.inf], np.nan)
    invalid = frame[column].notna() & values.isna()
    if invalid.any():
        raise ValueError(
            f"{source}.{column} contains nonnumeric recorded values"
        )
    return values


def parse_boolean(value: Any, label: str) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)) and int(value) in (0, 1):
        return bool(value)

    token = str(value).strip().lower()
    if token in {
        "true",
        "t",
        "yes",
        "y",
        "1",
        "pass",
        "passed",
        "met",
    }:
        return True
    if token in {
        "false",
        "f",
        "no",
        "n",
        "0",
        "fail",
        "failed",
        "not met",
        "blocked",
    }:
        return False
    raise ValueError(
        f"{label} is not a recognized Boolean value: {value!r}"
    )


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    try:
        if bool(pd.isna(value)):
            return ""
    except (TypeError, ValueError):
        pass
    return " ".join(str(value).split())


def humanize(value: Any) -> str:
    text = clean_text(value).replace("_", " ").replace("-", " ")
    return " ".join(text.split())


def wrapped(value: Any, width: int) -> str:
    return textwrap.fill(humanize(value), width=width)


def clipped(value: Any, limit: int = 20) -> str:
    text = clean_text(value)
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def method_label(value: Any) -> str:
    token = clean_text(value)
    return METHOD_LABELS.get(token, humanize(token).title())


def style_axis(axis: plt.Axes, grid_axis: str = "x") -> None:
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.grid(True, axis=grid_axis)
    axis.tick_params(direction="out")


def add_cell_grid(
    axis: plt.Axes,
    rows: int,
    columns: int,
) -> None:
    axis.set_xticks(np.arange(-0.5, columns, 1.0), minor=True)
    axis.set_yticks(np.arange(-0.5, rows, 1.0), minor=True)
    axis.grid(which="minor", color="white", linewidth=1.4)
    axis.tick_params(which="minor", bottom=False, left=False)
    for spine in axis.spines.values():
        spine.set_visible(False)


def metric_counts(
    results: dict[str, Any],
) -> list[tuple[str, int]]:
    metrics = require_mapping(results, "key_metrics", "results")
    specification = [
        ("Canonical metric rows", "canonical_metric_row_count"),
        (
            "Authoritative expected-tie rows",
            "authoritative_expected_tie_row_count",
        ),
        ("Verified ODIR metric rows", "verified_odir_metric_row_count"),
        ("Source-effect rows", "source_effect_row_count"),
        ("Estimated primary effects", "estimated_primary_effect_count"),
    ]

    counts: list[tuple[str, int]] = []
    for label, key in specification:
        if key not in metrics:
            raise ValueError(f"results.key_metrics lacks {key}")
        counts.append(
            (
                label,
                count_value(
                    metrics[key],
                    f"results.key_metrics.{key}",
                ),
            )
        )
    return counts


def ordered_effects(
    results: dict[str, Any],
) -> list[dict[str, Any]]:
    values = require_list(results, "primary_effects", "results")
    effects: list[dict[str, Any]] = []

    for index, value in enumerate(values):
        if not isinstance(value, dict):
            raise ValueError(
                f"results.primary_effects[{index}] must be an object"
            )
        for key in (
            "contrast_id",
            "calibration_method",
            "source_count",
            "paired_cell_count",
            "analysis_status",
        ):
            if key not in value:
                raise ValueError(
                    f"results.primary_effects[{index}] lacks {key}"
                )
        effects.append(value)

    def order_key(item: dict[str, Any]) -> float:
        ordinal = finite_number(item.get("contrast_ordinal"))
        return math.inf if ordinal is None else ordinal

    effects.sort(key=order_key)
    if not effects:
        raise ValueError(
            "results.primary_effects contains no contrast records"
        )
    return effects


def claim_lookup(
    claims_document: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    claims = require_list(
        claims_document,
        "claims",
        "claim_disposition",
    )
    lookup: dict[str, dict[str, Any]] = {}

    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            raise ValueError(
                f"claim_disposition.claims[{index}] must be an object"
            )
        contrast_id = clean_text(claim.get("contrast_id"))
        if not contrast_id:
            raise ValueError(
                f"claim_disposition.claims[{index}] lacks contrast_id"
            )
        if contrast_id in lookup:
            raise ValueError(
                f"Duplicate claim record for {contrast_id}"
            )
        lookup[contrast_id] = claim

    return lookup


def plot_evidence_attrition(
    axis: plt.Axes,
    stages: list[tuple[str, int]],
) -> None:
    labels = [label for label, _ in stages]
    values = np.asarray([value for _, value in stages], dtype=float)

    if values.size == 0:
        raise ValueError("No evidence-stage counts were recorded")

    maximum = float(values.max())
    if maximum <= 0:
        raise ValueError(
            "The evidence-stage chart requires at least one recorded row"
        )

    positions = np.arange(len(stages))
    colors = [
        BLUE if index == 0 else (GREEN if value > 0 else ORANGE)
        for index, value in enumerate(values)
    ]
    bars = axis.barh(
        positions,
        values,
        height=0.58,
        color=colors,
        edgecolor="white",
        linewidth=0.9,
        zorder=3,
    )

    zero_mask = values == 0
    if zero_mask.any():
        axis.scatter(
            np.zeros(int(zero_mask.sum())),
            positions[zero_mask],
            s=42,
            color=ORANGE,
            edgecolor="white",
            linewidth=0.8,
            zorder=4,
        )

    offset = maximum * 0.025
    for bar, value in zip(bars, values):
        axis.text(
            max(float(value) + offset, offset),
            bar.get_y() + bar.get_height() / 2,
            f"{int(round(value)):,}",
            ha="left",
            va="center",
            color=INK,
            fontsize=10,
            fontweight="semibold",
        )

    axis.set_yticks(positions)
    axis.set_yticklabels(
        [wrapped(label, 26) for label in labels]
    )
    axis.invert_yaxis()
    axis.set_xlim(0, maximum * 1.20)
    axis.set_xlabel("Recorded units at each analysis stage")
    axis.set_title(
        "(a) Attrition at the authority gate",
        loc="left",
        pad=11,
    )
    axis.xaxis.set_major_locator(
        MaxNLocator(nbins=6, integer=True)
    )
    style_axis(axis, grid_axis="x")


def plot_contrast_readiness(
    axis: plt.Axes,
    effects: list[dict[str, Any]],
    claims_by_id: dict[str, dict[str, Any]],
) -> None:
    column_labels = [
        "Source clusters",
        "Paired cells",
        "Effect estimate",
        "Holm p-value",
        "Confirmatory claim",
    ]
    matrix: list[list[int]] = []
    annotations: list[list[str]] = []
    row_labels: list[str] = []

    for index, effect in enumerate(effects):
        contrast_id = clean_text(effect.get("contrast_id"))
        if contrast_id not in claims_by_id:
            raise ValueError(
                f"No claim-disposition record for {contrast_id}"
            )

        claim = claims_by_id[contrast_id]
        sources = count_value(
            effect.get("source_count"),
            f"results.primary_effects[{index}].source_count",
        )
        paired = count_value(
            effect.get("paired_cell_count"),
            f"results.primary_effects[{index}].paired_cell_count",
        )
        estimate = finite_number(effect.get("estimate"))
        adjusted_p = finite_number(effect.get("p_value_holm"))
        confirmatory = parse_boolean(
            claim.get("confirmatory"),
            f"claim_disposition[{contrast_id}].confirmatory",
        )
        disposition = clean_text(claim.get("disposition"))
        if not disposition:
            raise ValueError(
                f"Claim disposition is missing for {contrast_id}"
            )

        matrix.append(
            [
                int(sources > 0),
                int(paired > 0),
                int(estimate is not None),
                int(adjusted_p is not None),
                int(confirmatory),
            ]
        )
        annotations.append(
            [
                f"{sources:,}",
                f"{paired:,}",
                "—" if estimate is None else f"{estimate:.3g}",
                "—" if adjusted_p is None else f"{adjusted_p:.3g}",
                humanize(disposition).title(),
            ]
        )
        row_labels.append(
            method_label(effect.get("calibration_method"))
        )

    image_values = np.asarray(matrix, dtype=int)
    color_map = ListedColormap([PALE_ORANGE, PALE_GREEN])
    axis.imshow(
        image_values,
        cmap=color_map,
        vmin=0,
        vmax=1,
        interpolation="nearest",
        aspect="equal",
    )

    for row in range(image_values.shape[0]):
        for column in range(image_values.shape[1]):
            axis.text(
                column,
                row,
                annotations[row][column],
                ha="center",
                va="center",
                color=INK,
                fontsize=8.8,
                fontweight=(
                    "semibold" if column < 2 else "normal"
                ),
            )

    axis.set_xticks(np.arange(len(column_labels)))
    axis.set_xticklabels(
        [wrapped(label, 15) for label in column_labels]
    )
    axis.tick_params(
        axis="x",
        top=True,
        labeltop=True,
        bottom=False,
        labelbottom=False,
        pad=6,
    )
    axis.set_yticks(np.arange(len(row_labels)))
    axis.set_yticklabels(row_labels)
    axis.set_title(
        f"(b) Contrast-level estimability "
        f"({len(effects)} frozen contrasts)",
        loc="left",
        pad=11,
    )
    add_cell_grid(
        axis,
        image_values.shape[0],
        image_values.shape[1],
    )
    axis.legend(
        handles=[
            Patch(
                facecolor=PALE_GREEN,
                edgecolor="none",
                label="Available",
            ),
            Patch(
                facecolor=PALE_ORANGE,
                edgecolor="none",
                label="Unavailable or blocked",
            ),
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.10),
        ncol=2,
        handlelength=1.4,
        columnspacing=1.4,
    )


def make_quality_figure(
    results: dict[str, Any],
    claims_document: dict[str, Any],
) -> None:
    stages = metric_counts(results)
    effects = ordered_effects(results)
    claims_by_id = claim_lookup(claims_document)

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(15.5, 7.3),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.0, 1.28]},
    )
    plot_evidence_attrition(axes[0], stages)
    plot_contrast_readiness(
        axes[1],
        effects,
        claims_by_id,
    )

    canonical_rows = stages[0][1]
    authoritative_rows = stages[1][1]
    fig.suptitle(
        f"Audit-gated evidence: {canonical_rows:,} canonical rows "
        f"and {authoritative_rows:,} authoritative expected-tie rows",
        fontsize=15,
        fontweight="semibold",
        y=0.97,
    )
    fig.savefig(
        figures_dir / "quality_by_task.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.16,
        facecolor="white",
    )
    plt.close(fig)


def plot_binary_status(
    axis: plt.Axes,
    labels: list[str],
    states: list[bool],
    annotations: list[str],
    title: str,
    negative_label: str,
    positive_label: str,
) -> None:
    if (
        not labels
        or not (
            len(labels)
            == len(states)
            == len(annotations)
        )
    ):
        raise ValueError(
            "Binary-status panel received inconsistent recorded values"
        )

    positions = np.arange(len(labels))
    x_values = np.asarray(
        [int(state) for state in states],
        dtype=float,
    )
    colors = [
        GREEN if state else ORANGE
        for state in states
    ]

    axis.hlines(
        positions,
        0,
        1,
        color=LIGHT_GRAY,
        linewidth=1.0,
        zorder=1,
    )
    axis.scatter(
        x_values,
        positions,
        s=66,
        color=colors,
        edgecolor="white",
        linewidth=0.9,
        zorder=3,
    )

    for x_value, y_value, state, annotation in zip(
        x_values,
        positions,
        states,
        annotations,
    ):
        direction = -1 if state else 1
        axis.text(
            x_value + direction * 0.075,
            y_value,
            clipped(annotation, 19),
            ha="right" if state else "left",
            va="center",
            fontsize=8.2,
            color=MID_GRAY,
        )

    axis.set_yticks(positions)
    axis.set_yticklabels(
        [wrapped(label, 28) for label in labels]
    )
    axis.set_xticks([0, 1])
    axis.set_xticklabels(
        [negative_label, positive_label]
    )
    axis.set_xlim(-0.30, 1.30)
    axis.set_ylim(len(labels) - 0.35, -0.65)
    axis.set_title(title, loc="left", pad=10)
    style_axis(axis, grid_axis="x")
    axis.spines["left"].set_visible(False)


def plot_blocker_audit(
    axis: plt.Axes,
    blockers: pd.DataFrame,
) -> None:
    require_columns(
        blockers,
        ["criterion", "required", "observed", "passed"],
        ARTIFACT_PATHS["blockers"].name,
    )
    if blockers.empty:
        raise ValueError(
            "The reviewer blocker matrix contains no audit criteria"
        )

    labels = [
        humanize(value).title()
        for value in blockers["criterion"]
    ]
    states = [
        parse_boolean(
            value,
            f"blockers.passed[{index}]",
        )
        for index, value in enumerate(blockers["passed"])
    ]
    annotations = [
        f"observed: {clean_text(value)}"
        for value in blockers["observed"]
    ]

    passed_count = sum(states)
    plot_binary_status(
        axis,
        labels,
        states,
        annotations,
        f"(a) Audit criteria "
        f"({passed_count}/{len(states)} met)",
        "Not met",
        "Met",
    )


def plot_manifest_inputs(
    axis: plt.Axes,
    manifest: dict[str, Any],
) -> None:
    inputs = require_mapping(
        manifest,
        "input_artifacts",
        "final_analysis_manifest",
    )
    if not inputs:
        raise ValueError(
            "final_analysis_manifest.input_artifacts is empty"
        )

    labels: list[str] = []
    states: list[bool] = []
    annotations: list[str] = []

    for name, record in inputs.items():
        if not isinstance(record, dict):
            raise ValueError(
                f"Input-artifact record {name} must be an object"
            )

        path_recorded = bool(
            clean_text(record.get("path"))
        )
        digest_recorded = bool(
            clean_text(record.get("sha256"))
        )
        state = path_recorded and digest_recorded

        labels.append(humanize(name).title())
        states.append(state)
        annotations.append(
            "path + digest" if state else "absent"
        )

    recorded_count = sum(states)
    plot_binary_status(
        axis,
        labels,
        states,
        annotations,
        f"(b) Inputs in the final manifest "
        f"({recorded_count}/{len(states)} recorded)",
        "Absent",
        "Recorded",
    )


def plot_convergence_matrix(
    axis: plt.Axes,
    convergence: pd.DataFrame,
) -> None:
    columns = [
        "cell_count",
        "performance_eligible_count",
        "paired_cell_count",
        "source_count",
    ]
    require_columns(
        convergence,
        ["convergence_stratum", *columns],
        ARTIFACT_PATHS["convergence"].name,
    )
    if convergence.empty:
        raise ValueError(
            "The convergence-stratified artifact has no strata"
        )

    numeric_parts = [
        numeric_column(
            convergence,
            column,
            ARTIFACT_PATHS["convergence"].name,
        )
        for column in columns
    ]
    matrix = np.column_stack(
        [
            part.to_numpy(dtype=float)
            for part in numeric_parts
        ]
    )
    if np.isnan(matrix).any() or (matrix < 0).any():
        raise ValueError(
            "Convergence counts must be complete and nonnegative"
        )

    transformed = np.log1p(matrix)
    upper = max(1.0, float(transformed.max()))
    axis.imshow(
        transformed,
        cmap="Blues",
        vmin=0,
        vmax=upper,
        interpolation="nearest",
        aspect="equal",
    )

    for row in range(matrix.shape[0]):
        for column in range(matrix.shape[1]):
            axis.text(
                column,
                row,
                f"{int(round(matrix[row, column])):,}",
                ha="center",
                va="center",
                color=INK,
                fontsize=9.4,
                fontweight="semibold",
            )

    x_labels = [
        "Cells",
        "Performance eligible",
        "Paired cells",
        "Sources",
    ]
    y_labels = [
        humanize(value).title()
        for value in convergence["convergence_stratum"]
    ]

    axis.set_xticks(np.arange(len(x_labels)))
    axis.set_xticklabels(
        [wrapped(label, 15) for label in x_labels]
    )
    axis.tick_params(
        axis="x",
        top=True,
        labeltop=True,
        bottom=False,
        labelbottom=False,
        pad=6,
    )
    axis.set_yticks(np.arange(len(y_labels)))
    axis.set_yticklabels(y_labels)

    total_cells = int(round(matrix[:, 0].sum()))
    axis.set_title(
        f"(c) ODIR convergence strata "
        f"({total_cells:,} recorded cells)",
        loc="left",
        pad=10,
    )
    add_cell_grid(
        axis,
        matrix.shape[0],
        matrix.shape[1],
    )


def sum_nonnegative_counts(
    values: pd.Series,
    label: str,
) -> int:
    present = values.dropna()
    if (present < 0).any():
        raise ValueError(
            f"{label} contains a negative count"
        )
    total = (
        float(present.sum())
        if not present.empty
        else 0.0
    )
    return count_value(total, label)


def plot_output_availability(
    axis: plt.Axes,
    risk_coverage: pd.DataFrame,
    tie_sensitivity: pd.DataFrame,
    convergence: pd.DataFrame,
    heterogeneity: pd.DataFrame,
    leave_one_out: pd.DataFrame,
) -> None:
    require_columns(
        risk_coverage,
        ["coverage", "mean_risk"],
        ARTIFACT_PATHS["risk_coverage"].name,
    )
    require_columns(
        tie_sensitivity,
        ["paired_cell_count"],
        ARTIFACT_PATHS["tie_sensitivity"].name,
    )
    require_columns(
        heterogeneity,
        ["source_count", "mean_effect"],
        ARTIFACT_PATHS["heterogeneity"].name,
    )
    require_columns(
        leave_one_out,
        [
            "full_estimate",
            "leave_one_source_out_estimate",
        ],
        ARTIFACT_PATHS["leave_one_out"].name,
    )

    risk_points = int(
        (
            numeric_column(
                risk_coverage,
                "coverage",
                ARTIFACT_PATHS["risk_coverage"].name,
            ).notna()
            & numeric_column(
                risk_coverage,
                "mean_risk",
                ARTIFACT_PATHS["risk_coverage"].name,
            ).notna()
        ).sum()
    )
    tie_cells = sum_nonnegative_counts(
        numeric_column(
            tie_sensitivity,
            "paired_cell_count",
            ARTIFACT_PATHS["tie_sensitivity"].name,
        ),
        "tie_bound_sensitivity.paired_cell_count",
    )
    convergence_cells = sum_nonnegative_counts(
        numeric_column(
            convergence,
            "cell_count",
            ARTIFACT_PATHS["convergence"].name,
        ),
        "convergence_stratified_results.cell_count",
    )
    heterogeneity_units = int(
        (
            numeric_column(
                heterogeneity,
                "source_count",
                ARTIFACT_PATHS["heterogeneity"].name,
            ).gt(0)
            & numeric_column(
                heterogeneity,
                "mean_effect",
                ARTIFACT_PATHS["heterogeneity"].name,
            ).notna()
        ).sum()
    )
    leave_one_out_units = int(
        (
            numeric_column(
                leave_one_out,
                "full_estimate",
                ARTIFACT_PATHS["leave_one_out"].name,
            ).notna()
            & numeric_column(
                leave_one_out,
                "leave_one_source_out_estimate",
                ARTIFACT_PATHS["leave_one_out"].name,
            ).notna()
        ).sum()
    )

    labels = [
        "Risk–coverage\n(points)",
        "Tie bounds\n(paired cells)",
        "Convergence\n(cells)",
        "Heterogeneity\n(estimable rows)",
        "Leave one out\n(cases)",
    ]
    table_rows = np.asarray(
        [
            len(risk_coverage),
            len(tie_sensitivity),
            len(convergence),
            len(heterogeneity),
            len(leave_one_out),
        ],
        dtype=float,
    )
    usable_units = np.asarray(
        [
            risk_points,
            tie_cells,
            convergence_cells,
            heterogeneity_units,
            leave_one_out_units,
        ],
        dtype=float,
    )

    positions = np.arange(len(labels))
    width = 0.36
    first = axis.bar(
        positions - width / 2,
        table_rows,
        width=width,
        color=BLUE,
        edgecolor="white",
        linewidth=0.8,
        label="Artifact rows",
        zorder=3,
    )
    second = axis.bar(
        positions + width / 2,
        usable_units,
        width=width,
        color=GREEN,
        edgecolor="white",
        linewidth=0.8,
        label="Evidentiary units",
        zorder=3,
    )

    upper = max(
        1.0,
        float(
            max(
                table_rows.max(),
                usable_units.max(),
            )
        )
        * 1.32,
    )
    for bar_set, values, color in (
        (first, table_rows, DARK_BLUE),
        (second, usable_units, DARK_GREEN),
    ):
        for bar, value in zip(bar_set, values):
            axis.text(
                bar.get_x() + bar.get_width() / 2,
                float(value) + upper * 0.025,
                f"{int(round(value)):,}",
                ha="center",
                va="bottom",
                fontsize=8.4,
                color=color,
                fontweight="semibold",
            )

    axis.set_xticks(positions)
    axis.set_xticklabels(labels)
    axis.set_ylabel("Count")
    axis.set_ylim(0, upper)
    axis.set_title(
        "(d) Derived-output availability",
        loc="left",
        pad=10,
    )
    axis.yaxis.set_major_locator(
        MaxNLocator(nbins=5, integer=True)
    )
    axis.legend(
        loc="upper right",
        ncol=2,
        columnspacing=1.0,
    )
    style_axis(axis, grid_axis="y")


def make_mechanism_figure(
    blockers: pd.DataFrame,
    manifest: dict[str, Any],
    risk_coverage: pd.DataFrame,
    tie_sensitivity: pd.DataFrame,
    convergence: pd.DataFrame,
    heterogeneity: pd.DataFrame,
    leave_one_out: pd.DataFrame,
) -> None:
    fig, axes = plt.subplots(
        2,
        2,
        figsize=(16.0, 12.2),
        constrained_layout=True,
        gridspec_kw={"height_ratios": [1.22, 1.0]},
    )

    plot_blocker_audit(axes[0, 0], blockers)
    plot_manifest_inputs(axes[0, 1], manifest)
    plot_convergence_matrix(
        axes[1, 0],
        convergence,
    )
    plot_output_availability(
        axes[1, 1],
        risk_coverage,
        tie_sensitivity,
        convergence,
        heterogeneity,
        leave_one_out,
    )

    fig.suptitle(
        "Provenance and analysis-readiness diagnostics",
        fontsize=15,
        fontweight="semibold",
        y=0.97,
    )
    fig.savefig(
        figures_dir / "mechanism_diagnostics.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.16,
        facecolor="white",
    )
    plt.close(fig)


def main() -> None:
    plt.rcParams.update(PUBLICATION_STYLE)
    figures_dir.mkdir(parents=True, exist_ok=True)

    results = load_json("results")
    manifest = load_json("analysis_manifest")
    claims_document = load_json("claims")
    blockers = load_csv("blockers")
    risk_coverage = load_csv("risk_coverage")
    tie_sensitivity = load_csv("tie_sensitivity")
    convergence = load_csv("convergence")
    heterogeneity = load_csv("heterogeneity")
    leave_one_out = load_csv("leave_one_out")

    make_quality_figure(
        results,
        claims_document,
    )
    make_mechanism_figure(
        blockers,
        manifest,
        risk_coverage,
        tie_sensitivity,
        convergence,
        heterogeneity,
        leave_one_out,
    )


if __name__ == "__main__":
    main()