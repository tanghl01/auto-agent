from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import PercentFormatter


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"

CONTROLS_PATH = (
    project_root
    / "exp/revrun_20260724_161621_r02_task_03/table_adaptive_controls.csv"
)

BLUE = "#2B6F9F"
BLUE_LIGHT = "#79A9CF"
BLUE_DARK = "#1F4E79"
GREEN = "#3B8C6E"
GREEN_LIGHT = "#7DBF9E"
ORANGE = "#D77A24"
ORANGE_LIGHT = "#E9AA61"
PURPLE = "#7B4E87"
NEUTRAL = "#7A7A7A"
LIGHT_NEUTRAL = "#D8D8D8"
ROW_SHADE = "#F5F5F5"

TEXT_COLUMNS = [
    "method",
    "method_label",
    "method_family",
]

NUMERIC_COLUMNS = [
    "maximum_simultaneous_failure_ucl_minus_alpha",
    "maximum_risk_control_failure_probability",
    "deployment_probability_pooled_across_cells",
    "abstention_probability_pooled_across_cells",
    "risk_control_failure_conditional_on_deployment_pooled",
    "accepted_coverage_conditional_on_deployment_pooled",
    "accepted_coverage_unconditional_pooled",
    "prespecified_utility_pooled",
    "prespecified_utility_minimum_cell",
    "prespecified_utility_maximum_cell",
    "paired_vs_fixed_representative_difference",
    "paired_vs_fixed_representative_simultaneous95_lower",
    "paired_vs_fixed_representative_simultaneous95_upper",
    "paired_vs_split_single_representative_difference",
    "paired_vs_split_single_representative_simultaneous95_lower",
    "paired_vs_split_single_representative_simultaneous95_upper",
]

REQUIRED_COLUMNS = [
    *TEXT_COLUMNS,
    "adaptive_guarantee_asserted",
    *NUMERIC_COLUMNS,
]


def configure_matplotlib() -> None:
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
            "mathtext.fontset": "stix",
            "font.size": 10,
            "axes.titlesize": 11.5,
            "axes.labelsize": 10.5,
            "axes.linewidth": 0.8,
            "axes.titleweight": "semibold",
            "xtick.labelsize": 9,
            "ytick.labelsize": 8.5,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "xtick.major.size": 3.5,
            "ytick.major.size": 3.5,
            "legend.fontsize": 8,
            "legend.title_fontsize": 8,
            "lines.linewidth": 1.4,
            "lines.markersize": 6,
            "savefig.dpi": 300,
            "figure.dpi": 120,
            "savefig.facecolor": "white",
            "axes.facecolor": "white",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def require_columns(
    frame: pd.DataFrame,
    columns: list[str],
    artifact: Path,
) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError(
            f"{artifact} is missing required columns: {', '.join(missing)}"
        )


def readable_label(value: object) -> str:
    text = str(value).replace("\\_", "_").replace("_", " ").strip()
    return " ".join(text.split())


def wrapped_label(value: object, width: int = 28) -> str:
    return "\n".join(
        textwrap.wrap(
            readable_label(value),
            width=width,
            break_long_words=False,
            break_on_hyphens=False,
        )
    )


def compact_label(value: object) -> str:
    text = readable_label(value)
    replacements = (
        ("Exact-conditional ", ""),
        ("Seeded ", ""),
        ("Clopper–Pearson", "CP"),
        ("double-certificate", "double-certificate"),
        ("single-certificate", "single-certificate"),
    )
    for source, replacement in replacements:
        text = text.replace(source, replacement)
    return wrapped_label(text, width=23)


def parse_boolean(series: pd.Series, column: str) -> pd.Series:
    normalized = series.astype(str).str.strip().str.casefold()
    accepted = {"true", "false"}
    invalid = ~normalized.isin(accepted)
    if invalid.any():
        bad_rows = ", ".join(map(str, series.index[invalid].tolist()[:8]))
        raise ValueError(
            f"Column '{column}' contains non-Boolean values at rows {bad_rows}."
        )
    return normalized.eq("true")


def style_axis(ax: plt.Axes, grid_axis: str = "both") -> None:
    ax.set_axisbelow(True)
    ax.grid(
        True,
        axis=grid_axis,
        color="#E2E2E2",
        linewidth=0.65,
        alpha=0.9,
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def shade_rows(ax: plt.Axes, positions: np.ndarray) -> None:
    for position in positions[::2]:
        ax.axhspan(
            position - 0.5,
            position + 0.5,
            color=ROW_SHADE,
            zorder=0,
        )


def symlog_threshold(values: pd.Series) -> float:
    array = np.abs(
        pd.to_numeric(values, errors="raise").to_numpy(dtype=float)
    )
    positive = array[np.isfinite(array) & (array > 0)]
    if positive.size == 0:
        return 1e-4
    return max(min(float(np.percentile(positive, 25)), 0.01), 1e-6)


def marker_sizes(
    values: pd.Series,
    minimum: float = 55,
    maximum: float = 220,
) -> np.ndarray:
    array = pd.to_numeric(values, errors="raise").to_numpy(dtype=float)
    low = float(np.min(array))
    high = float(np.max(array))
    if np.isclose(low, high):
        return np.full(array.shape, (minimum + maximum) / 2)
    scaled = (array - low) / (high - low)
    return minimum + scaled * (maximum - minimum)


def prepare_data(controls: pd.DataFrame, artifact: Path) -> pd.DataFrame:
    require_columns(controls, REQUIRED_COLUMNS, artifact)

    if controls.empty:
        raise ValueError(f"{artifact} contains no rows.")

    data = controls.copy()
    if data["method"].duplicated().any():
        duplicated = sorted(
            data.loc[data["method"].duplicated(keep=False), "method"]
            .astype(str)
            .unique()
        )
        raise ValueError(
            "Expected one aggregate row per method, but duplicate rows were "
            f"reported for: {', '.join(duplicated)}"
        )

    for column in TEXT_COLUMNS:
        missing_text = (
            data[column].isna()
            | data[column].astype(str).str.strip().eq("")
        )
        if missing_text.any():
            rows = ", ".join(map(str, data.index[missing_text].tolist()[:8]))
            raise ValueError(
                f"Column '{column}' is empty at rows {rows} in {artifact}."
            )

    numeric: dict[str, pd.Series] = {}
    for column in NUMERIC_COLUMNS:
        values = pd.to_numeric(data[column], errors="coerce")
        invalid = ~np.isfinite(values.to_numpy(dtype=float))
        if invalid.any():
            rows = ", ".join(map(str, data.index[invalid].tolist()[:8]))
            raise ValueError(
                f"Column '{column}' is not finite at rows {rows} in {artifact}."
            )
        numeric[column] = values.astype(float)

    guarantee = parse_boolean(
        data["adaptive_guarantee_asserted"],
        "adaptive_guarantee_asserted",
    )

    plot_data = pd.DataFrame(
        {
            "method": data["method"].astype(str),
            "label": data["method_label"].map(readable_label),
            "display_label": data["method_label"].map(wrapped_label),
            "compact_label": data["method_label"].map(compact_label),
            "family": data["method_family"].map(readable_label),
            "guarantee_asserted": guarantee,
            "safety_margin": numeric[
                "maximum_simultaneous_failure_ucl_minus_alpha"
            ],
            "maximum_failure": numeric[
                "maximum_risk_control_failure_probability"
            ],
            "deployment": numeric[
                "deployment_probability_pooled_across_cells"
            ],
            "abstention": numeric[
                "abstention_probability_pooled_across_cells"
            ],
            "conditional_failure": numeric[
                "risk_control_failure_conditional_on_deployment_pooled"
            ],
            "conditional_coverage": numeric[
                "accepted_coverage_conditional_on_deployment_pooled"
            ],
            "unconditional_coverage": numeric[
                "accepted_coverage_unconditional_pooled"
            ],
            "utility": numeric["prespecified_utility_pooled"],
            "utility_low": numeric["prespecified_utility_minimum_cell"],
            "utility_high": numeric["prespecified_utility_maximum_cell"],
            "fixed_effect": numeric[
                "paired_vs_fixed_representative_difference"
            ],
            "fixed_effect_low": numeric[
                "paired_vs_fixed_representative_simultaneous95_lower"
            ],
            "fixed_effect_high": numeric[
                "paired_vs_fixed_representative_simultaneous95_upper"
            ],
            "split_effect": numeric[
                "paired_vs_split_single_representative_difference"
            ],
            "split_effect_low": numeric[
                "paired_vs_split_single_representative_simultaneous95_lower"
            ],
            "split_effect_high": numeric[
                "paired_vs_split_single_representative_simultaneous95_upper"
            ],
        }
    )

    probability_columns = [
        "maximum_failure",
        "deployment",
        "abstention",
        "conditional_failure",
        "conditional_coverage",
        "unconditional_coverage",
        "utility",
        "utility_low",
        "utility_high",
    ]
    for column in probability_columns:
        invalid = ~plot_data[column].between(0.0, 1.0, inclusive="both")
        if invalid.any():
            methods = ", ".join(plot_data.loc[invalid, "method"].tolist())
            raise ValueError(
                f"Column '{column}' lies outside [0, 1] for: {methods}"
            )

    total_selection_probability = (
        plot_data["deployment"] + plot_data["abstention"]
    )
    if not np.allclose(
        total_selection_probability.to_numpy(dtype=float),
        1.0,
        atol=5e-8,
        rtol=0.0,
    ):
        raise ValueError(
            "Reported deployment and abstention probabilities do not sum to one."
        )

    if (
        plot_data["unconditional_coverage"]
        > plot_data["deployment"] + 5e-8
    ).any():
        raise ValueError(
            "Unconditional accepted coverage exceeds deployment probability."
        )

    if (
        (plot_data["utility_low"] > plot_data["utility"])
        | (plot_data["utility"] > plot_data["utility_high"])
    ).any():
        raise ValueError(
            "Pooled utility is not contained in the reported cellwise range."
        )

    for stem in ("fixed_effect", "split_effect"):
        estimate = plot_data[stem]
        lower = plot_data[f"{stem}_low"]
        upper = plot_data[f"{stem}_high"]
        if ((lower > estimate) | (estimate > upper)).any():
            raise ValueError(
                f"Reported simultaneous interval does not contain '{stem}'."
            )

    return plot_data.sort_values(
        ["safety_margin", "utility", "label"],
        ascending=[True, False, True],
        kind="mergesort",
    ).reset_index(drop=True)


def save_figure(fig: plt.Figure, output_path: Path) -> None:
    fig.savefig(
        output_path,
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.28,
        facecolor="white",
    )
    plt.close(fig)


def create_quality_figure(
    data: pd.DataFrame,
    output_path: Path,
) -> None:
    fig, (ax_safety, ax_utility) = plt.subplots(
        1,
        2,
        figsize=(15.6, 9.2),
        sharey=True,
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.18, 1.0]},
    )

    positions = np.arange(len(data))
    shade_rows(ax_safety, positions)
    shade_rows(ax_utility, positions)

    safety_colors = np.where(
        data["safety_margin"].to_numpy(dtype=float) <= 0,
        GREEN,
        ORANGE,
    )
    ax_safety.barh(
        positions,
        data["safety_margin"],
        height=0.58,
        color=safety_colors,
        edgecolor="white",
        linewidth=0.55,
        zorder=3,
    )
    ax_safety.axvline(
        0,
        color="#303030",
        linewidth=0.9,
        zorder=4,
    )
    ax_safety.set_xscale(
        "symlog",
        linthresh=symlog_threshold(data["safety_margin"]),
        linscale=1.0,
    )
    ax_safety.margins(x=0.08)
    ax_safety.xaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=2)
    )
    ax_safety.set_yticks(positions)
    ax_safety.set_yticklabels(data["display_label"])
    ax_safety.set_ylim(len(data) - 0.5, -0.5)
    ax_safety.set_xlabel(
        r"Maximum simultaneous-failure UCL $-\ \alpha$"
    )
    ax_safety.set_title(
        "A  Simultaneous risk-control margin",
        loc="left",
        pad=10,
    )
    ax_safety.legend(
        handles=[
            Patch(facecolor=GREEN, label=r"UCL $\leq \alpha$"),
            Patch(facecolor=ORANGE, label=r"UCL $> \alpha$"),
        ],
        loc="lower right",
        frameon=True,
        framealpha=0.92,
        edgecolor="none",
    )
    style_axis(ax_safety, grid_axis="x")

    for position, (_, row) in zip(positions, data.iterrows()):
        ax_utility.plot(
            [row["utility"], row["deployment"]],
            [position, position],
            color=LIGHT_NEUTRAL,
            linewidth=2.2,
            solid_capstyle="round",
            zorder=2,
        )

    ax_utility.scatter(
        data["deployment"],
        positions,
        s=62,
        marker="s",
        color=BLUE_LIGHT,
        edgecolor="white",
        linewidth=0.65,
        zorder=3,
        label="Deployment probability",
    )
    ax_utility.scatter(
        data["utility"],
        positions,
        s=68,
        marker="o",
        color=BLUE_DARK,
        edgecolor="white",
        linewidth=0.65,
        zorder=4,
        label="Prespecified utility",
    )
    ax_utility.set_xlim(0.0, 1.02)
    ax_utility.xaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=0)
    )
    ax_utility.tick_params(axis="y", left=False, labelleft=False)
    ax_utility.set_xlabel("Pooled probability or utility")
    ax_utility.set_title(
        "B  Deployment and accepted utility",
        loc="left",
        pad=10,
    )
    ax_utility.legend(
        loc="lower right",
        frameon=True,
        framealpha=0.92,
        edgecolor="none",
    )
    style_axis(ax_utility, grid_axis="x")

    save_figure(fig, output_path)


def create_diagnostics_figure(
    data: pd.DataFrame,
    output_path: Path,
) -> None:
    fig, axes = plt.subplots(
        2,
        2,
        figsize=(15.8, 11.8),
        constrained_layout=True,
    )
    ax_selection, ax_failure, ax_frontier, ax_effects = axes.flat
    positions = np.arange(len(data))

    for ax in (ax_selection, ax_failure, ax_effects):
        shade_rows(ax, positions)

    ax_selection.barh(
        positions,
        data["deployment"],
        height=0.58,
        color=BLUE_LIGHT,
        edgecolor="white",
        linewidth=0.45,
        zorder=2,
        label="Deployment",
    )
    ax_selection.barh(
        positions,
        data["abstention"],
        left=data["deployment"],
        height=0.58,
        color=LIGHT_NEUTRAL,
        edgecolor="white",
        linewidth=0.45,
        zorder=2,
        label="Abstention",
    )
    ax_selection.scatter(
        data["unconditional_coverage"],
        positions,
        s=48,
        color=BLUE_DARK,
        edgecolor="white",
        linewidth=0.6,
        zorder=4,
        label="Unconditional accepted coverage",
    )
    ax_selection.scatter(
        data["conditional_coverage"],
        positions,
        s=52,
        marker="D",
        color=GREEN,
        edgecolor="white",
        linewidth=0.6,
        zorder=4,
        label="Accepted coverage | deployment",
    )
    ax_selection.set_xlim(0.0, 1.02)
    ax_selection.set_ylim(len(data) - 0.5, -0.5)
    ax_selection.set_yticks(positions)
    ax_selection.set_yticklabels(data["compact_label"])
    ax_selection.xaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=0)
    )
    ax_selection.set_xlabel("Pooled probability or coverage")
    ax_selection.set_title(
        "A  Selection and accepted coverage",
        loc="left",
        pad=9,
    )
    ax_selection.legend(
        loc="lower right",
        ncol=2,
        frameon=True,
        framealpha=0.92,
        edgecolor="none",
        fontsize=7.3,
    )
    style_axis(ax_selection, grid_axis="x")

    for position, (_, row) in zip(positions, data.iterrows()):
        ax_failure.plot(
            [row["conditional_failure"], row["maximum_failure"]],
            [position, position],
            color=LIGHT_NEUTRAL,
            linewidth=2.0,
            solid_capstyle="round",
            zorder=2,
        )

    ax_failure.scatter(
        data["maximum_failure"],
        positions,
        s=60,
        marker="s",
        color=ORANGE,
        edgecolor="white",
        linewidth=0.6,
        zorder=4,
        label="Maximum cell failure",
    )
    ax_failure.scatter(
        data["conditional_failure"],
        positions,
        s=54,
        marker="o",
        color=BLUE_DARK,
        edgecolor="white",
        linewidth=0.6,
        zorder=4,
        label="Failure | deployment",
    )
    combined_failure = pd.concat(
        [data["maximum_failure"], data["conditional_failure"]],
        ignore_index=True,
    )
    ax_failure.set_xscale(
        "symlog",
        linthresh=symlog_threshold(combined_failure),
        linscale=1.0,
    )
    ax_failure.axvline(
        0,
        color="#303030",
        linewidth=0.8,
        zorder=3,
    )
    ax_failure.margins(x=0.08)
    ax_failure.set_ylim(len(data) - 0.5, -0.5)
    ax_failure.set_yticks(positions)
    ax_failure.set_yticklabels([])
    ax_failure.xaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=2)
    )
    ax_failure.set_xlabel("Risk-control failure probability")
    ax_failure.set_title(
        "B  Marginal and deployment-conditional failure",
        loc="left",
        pad=9,
    )
    ax_failure.legend(
        loc="lower right",
        frameon=True,
        framealpha=0.92,
        edgecolor="none",
    )
    style_axis(ax_failure, grid_axis="x")

    sizes = marker_sizes(data["deployment"])
    asserted = data["guarantee_asserted"].to_numpy(dtype=bool)
    ax_frontier.scatter(
        data.loc[asserted, "utility"],
        data.loc[asserted, "maximum_failure"],
        s=sizes[asserted],
        marker="s",
        color=GREEN,
        edgecolor="white",
        linewidth=0.8,
        alpha=0.95,
        zorder=4,
    )
    ax_frontier.scatter(
        data.loc[~asserted, "utility"],
        data.loc[~asserted, "maximum_failure"],
        s=sizes[~asserted],
        marker="o",
        color=ORANGE,
        edgecolor="white",
        linewidth=0.8,
        alpha=0.95,
        zorder=4,
    )
    ax_frontier.set_yscale(
        "symlog",
        linthresh=symlog_threshold(data["maximum_failure"]),
        linscale=1.0,
    )
    utility_upper = min(
        1.0,
        max(0.1, float(data["utility"].max()) * 1.10),
    )
    failure_upper = min(
        1.0,
        max(0.01, float(data["maximum_failure"].max()) * 1.10),
    )
    ax_frontier.set_xlim(0.0, utility_upper)
    ax_frontier.set_ylim(0.0, failure_upper)
    ax_frontier.xaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=0)
    )
    ax_frontier.yaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=2)
    )
    ax_frontier.set_xlabel("Pooled prespecified utility")
    ax_frontier.set_ylabel("Maximum risk-control failure probability")
    ax_frontier.set_title(
        "C  Risk–utility frontier (marker area = deployment)",
        loc="left",
        pad=9,
    )
    ax_frontier.legend(
        handles=[
            Line2D(
                [],
                [],
                linestyle="none",
                marker="s",
                markersize=7,
                markerfacecolor=GREEN,
                markeredgecolor="white",
                label="Adaptive guarantee asserted",
            ),
            Line2D(
                [],
                [],
                linestyle="none",
                marker="o",
                markersize=7,
                markerfacecolor=ORANGE,
                markeredgecolor="white",
                label="No adaptive guarantee asserted",
            ),
        ],
        loc="upper left",
        frameon=True,
        framealpha=0.92,
        edgecolor="none",
    )
    style_axis(ax_frontier, grid_axis="both")

    effect_specs = (
        (
            "fixed_effect",
            "fixed_effect_low",
            "fixed_effect_high",
            -0.14,
            BLUE_DARK,
            "o",
            "vs fixed CP",
        ),
        (
            "split_effect",
            "split_effect_low",
            "split_effect_high",
            0.14,
            GREEN,
            "^",
            "vs split single CP",
        ),
    )
    for estimate_column, low_column, high_column, offset, color, marker, label in effect_specs:
        estimate = data[estimate_column].to_numpy(dtype=float)
        lower = data[low_column].to_numpy(dtype=float)
        upper = data[high_column].to_numpy(dtype=float)
        errors = np.vstack((estimate - lower, upper - estimate))
        ax_effects.errorbar(
            estimate,
            positions + offset,
            xerr=errors,
            fmt=marker,
            markersize=5.5,
            color=color,
            ecolor=color,
            elinewidth=1.1,
            capsize=2.4,
            capthick=1.0,
            linestyle="none",
            zorder=4,
            label=label,
        )

    ax_effects.axvline(
        0,
        color="#303030",
        linestyle="--",
        linewidth=0.9,
        zorder=2,
    )
    ax_effects.margins(x=0.08)
    ax_effects.set_ylim(len(data) - 0.5, -0.5)
    ax_effects.set_yticks(positions)
    ax_effects.set_yticklabels(data["compact_label"])
    ax_effects.xaxis.set_major_formatter(
        PercentFormatter(1.0, decimals=0)
    )
    ax_effects.set_xlabel(
        "Paired utility difference with simultaneous 95% interval"
    )
    ax_effects.set_title(
        "D  Paired utility at the prespecified cell",
        loc="left",
        pad=9,
    )
    ax_effects.legend(
        loc="lower right",
        frameon=True,
        framealpha=0.92,
        edgecolor="none",
    )
    style_axis(ax_effects, grid_axis="x")

    fig.align_ylabels([ax_selection, ax_frontier])
    save_figure(fig, output_path)


def main() -> None:
    configure_matplotlib()

    if not CONTROLS_PATH.is_file():
        raise FileNotFoundError(
            f"Required experiment artifact does not exist: {CONTROLS_PATH}"
        )

    controls = pd.read_csv(CONTROLS_PATH)
    data = prepare_data(controls, CONTROLS_PATH)

    figures_dir.mkdir(parents=True, exist_ok=True)
    create_quality_figure(
        data,
        figures_dir / "quality_by_task.png",
    )
    create_diagnostics_figure(
        data,
        figures_dir / "mechanism_diagnostics.png",
    )


if __name__ == "__main__":
    main()