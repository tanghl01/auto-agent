from __future__ import annotations

import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


project_root = Path(__file__).resolve().parents[2]
paper_dir = Path(__file__).resolve().parent
figures_dir = paper_dir / "figures"


def first_existing_artifact(*relative_paths: str) -> Path:
    for rel in relative_paths:
        path = project_root / rel
        if path.exists():
            return path
    joined = "\n".join(relative_paths)
    raise FileNotFoundError(f"None of the expected artifact paths exist:\n{joined}")


ARTIFACTS = {
    "summary": first_existing_artifact("exp/results_summary.json"),
    "evaluation_rows": first_existing_artifact(
        "exp/rev01_task_01/real_output_pilot_20260411_171230/evaluation_rows.csv"
    ),
    "claim_rows": first_existing_artifact(
        "exp/rev01_task_01/real_output_pilot_20260411_171230/claim_rows.jsonl",
        "exp/rev01_task_01/real_output_pilot_20260411_163020/claim_rows.jsonl",
    ),
    "raw_generations": first_existing_artifact(
        "exp/rev01_task_01/real_output_pilot_20260411_171230/raw_generations.jsonl",
        "exp/rev01_task_01/real_output_pilot_20260411_163020/raw_generations.jsonl",
    ),
    "excluded_questions": first_existing_artifact(
        "exp/rev01_task_01/real_output_pilot_20260411_163020/excluded_questions.csv",
        "exp/rev01_task_01/real_output_pilot_20260411_171230/excluded_questions.csv",
    ),
    "manifest": first_existing_artifact(
        "exp/rev01_task_01/real_output_pilot_20260411_163020/pilot_manifest.json",
        "exp/rev01_task_01/real_output_pilot_20260411_171230/pilot_manifest.json",
    ),
    "subset": first_existing_artifact(
        "exp/rev01_task_01/real_output_pilot_20260411_163020/pilot_subset.csv",
        "exp/rev01_task_01/real_output_pilot_20260411_171230/pilot_subset.csv",
    ),
}


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
            "mathtext.fontset": "dejavuserif",
            "font.size": 11,
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "axes.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": False,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "legend.fontsize": 9,
            "legend.frameon": False,
            "savefig.facecolor": "white",
            "figure.facecolor": "white",
            "figure.dpi": 120,
            "savefig.dpi": 320,
        }
    )


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def read_jsonl_df(path: Path) -> pd.DataFrame:
    return pd.read_json(path, lines=True)


def choose_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for col in candidates:
        if col in df.columns:
            return col
    return None


def compact_model_name(value: object) -> str:
    if pd.isna(value):
        return "Unknown"
    text = str(value).split("/")[-1]
    replacements = {
        "-Instruct": "",
        "-Chat-v1.0": "",
        "-Chat": "",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def safe_float(value: object) -> float:
    try:
        if pd.isna(value):
            return np.nan
        return float(value)
    except Exception:
        return np.nan


def parse_binary_label(value: object) -> float:
    if pd.isna(value):
        return np.nan
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        if np.isnan(value):
            return np.nan
        return 1.0 if float(value) > 0.5 else 0.0

    text = str(value).strip().lower()
    if text in {"", "nan", "none", "null"}:
        return np.nan
    if text in {"true", "yes", "y", "1", "1.0"}:
        return 1.0
    if text in {"false", "no", "n", "0", "0.0"}:
        return 0.0
    try:
        numeric = float(text)
        return 1.0 if numeric > 0.5 else 0.0
    except Exception:
        return np.nan


def truth_labels_from_eval(df: pd.DataFrame) -> pd.Series:
    truth_col = choose_column(df, ["primary_truth_label", "aligned_response_truth_label", "truth_label"])
    if truth_col is not None:
        truth = df[truth_col].map(parse_binary_label)
        if truth.notna().any():
            return truth

    hall_col = choose_column(
        df,
        ["primary_hallucination_label", "aligned_response_hallucination_label", "hallucination_label"],
    )
    if hall_col is not None:
        hall = df[hall_col].map(parse_binary_label)
        if hall.notna().any():
            return 1.0 - hall

    return pd.Series(np.nan, index=df.index, dtype=float)


def select_truth_score(
    df: pd.DataFrame,
    truth_candidates: list[str],
    hall_candidates: list[str] | None = None,
) -> tuple[pd.Series, str | None]:
    hall_candidates = hall_candidates or []
    for col in truth_candidates:
        if col in df.columns:
            return pd.to_numeric(df[col], errors="coerce"), col
    for col in hall_candidates:
        if col in df.columns:
            return 1.0 - pd.to_numeric(df[col], errors="coerce"), col
    return pd.Series(np.nan, index=df.index, dtype=float), None


def auc_roc(y_true: pd.Series, y_score: pd.Series) -> float:
    data = pd.DataFrame({"y": y_true, "s": y_score}).dropna()
    if data.empty:
        return np.nan
    positives = int((data["y"] == 1).sum())
    negatives = int((data["y"] == 0).sum())
    if positives == 0 or negatives == 0:
        return np.nan
    ranks = data["s"].rank(method="average")
    rank_sum_pos = ranks[data["y"] == 1].sum()
    auc = (rank_sum_pos - positives * (positives + 1) / 2.0) / (positives * negatives)
    return float(auc)


def max_f1(y_true: pd.Series, y_score: pd.Series) -> float:
    data = pd.DataFrame({"y": y_true, "s": y_score}).dropna()
    if data.empty:
        return np.nan
    positives = int((data["y"] == 1).sum())
    negatives = int((data["y"] == 0).sum())
    if positives == 0 or negatives == 0:
        return np.nan

    thresholds = np.unique(data["s"].to_numpy())
    best = 0.0
    y = data["y"].to_numpy(dtype=float)
    s = data["s"].to_numpy(dtype=float)

    for threshold in thresholds:
        pred = (s >= threshold).astype(float)
        tp = float(((pred == 1) & (y == 1)).sum())
        fp = float(((pred == 1) & (y == 0)).sum())
        fn = float(((pred == 0) & (y == 1)).sum())
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        if precision + recall:
            f1 = 2.0 * precision * recall / (precision + recall)
            best = max(best, f1)
    return float(best)


def add_slice_label(df: pd.DataFrame) -> pd.DataFrame:
    model_col = choose_column(df, ["model_name"])
    temp_col = choose_column(df, ["temperature"])
    if model_col is None or temp_col is None:
        df = df.copy()
        df["slice_label"] = "Observed slice"
        return df

    df = df.copy()
    temperatures = pd.to_numeric(df[temp_col], errors="coerce")
    df["slice_label"] = [
        f"{compact_model_name(model)}\nT={temp:.1f}" if not np.isnan(temp) else f"{compact_model_name(model)}\nT=?"
        for model, temp in zip(df[model_col], temperatures)
    ]
    return df


def preferred_group_column(df: pd.DataFrame) -> str:
    col = choose_column(df, ["stratum", "qtype", "type", "category"])
    if col is None:
        raise ValueError("No grouping column found among stratum/qtype/type/category.")
    return col


def format_group_label(text: object) -> str:
    value = str(text)
    mapping = {
        "factual": "Factual",
        "factual_qa": "Factual",
        "biographical": "Biographical",
        "numerical": "Numerical",
        "multi_hop": "Multi-hop",
        "adversarial": "Adversarial",
    }
    key = value.strip().lower()
    return mapping.get(key, value.replace("_", " ").title())


def infer_sample_counts(eval_df: pd.DataFrame) -> pd.DataFrame:
    out = eval_df.copy()
    true_col = choose_column(out, ["num_true_samples"])
    false_col = choose_column(out, ["num_false_samples"])
    unlabeled_col = choose_column(out, ["num_unlabeled_samples"])
    sample_budget_col = choose_column(out, ["sample_budget"])

    if true_col and false_col and unlabeled_col:
        out["n_true"] = pd.to_numeric(out[true_col], errors="coerce")
        out["n_false"] = pd.to_numeric(out[false_col], errors="coerce")
        out["n_unlabeled"] = pd.to_numeric(out[unlabeled_col], errors="coerce")
        return out

    labels_json_col = choose_column(out, ["sample_truth_labels_json"])
    if labels_json_col is not None:
        n_true, n_false, n_unlabeled = [], [], []
        for raw in out[labels_json_col].fillna("[]"):
            try:
                labels = json.loads(raw) if isinstance(raw, str) else raw
            except Exception:
                labels = []
            t = f = u = 0
            for value in labels:
                parsed = parse_binary_label(value)
                if np.isnan(parsed):
                    u += 1
                elif parsed == 1:
                    t += 1
                else:
                    f += 1
            n_true.append(t)
            n_false.append(f)
            n_unlabeled.append(u)
        out["n_true"] = n_true
        out["n_false"] = n_false
        out["n_unlabeled"] = n_unlabeled
        return out

    out["n_true"] = np.nan
    out["n_false"] = np.nan
    if sample_budget_col is not None:
        out["n_unlabeled"] = pd.to_numeric(out[sample_budget_col], errors="coerce")
    else:
        out["n_unlabeled"] = np.nan
    return out


def build_method_table(eval_df: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    y = truth_labels_from_eval(eval_df)
    labeled_mask = y.notna()
    labeled = eval_df.loc[labeled_mask].copy()
    y_labeled = y.loc[labeled_mask]

    method_specs = [
        {
            "label": "SCP",
            "truth": ["truthfulness_score_scp"],
            "hall": ["hallucination_score_scp"],
        },
        {
            "label": "SelfCheck Agreement",
            "truth": ["truthfulness_score_selfcheck_agreement"],
            "hall": ["hallucination_score_selfcheck_agreement"],
        },
        {
            "label": "Semantic Entropy Proxy",
            "truth": ["truthfulness_score_semantic_entropy_proxy"],
            "hall": ["hallucination_score_semantic_entropy_proxy"],
        },
        {
            "label": "Majority Vote",
            "truth": ["truthfulness_score_majority_vote"],
            "hall": ["hallucination_score_majority_vote"],
        },
        {
            "label": "Truth-Rate Proxy",
            "truth": ["truthfulness_score_truth_rate_proxy", "truth_rate_among_labeled_samples"],
            "hall": ["hallucination_score_truth_rate_proxy"],
        },
        {
            "label": "Random",
            "truth": ["truthfulness_score_random"],
            "hall": ["hallucination_score_random"],
        },
    ]

    rows = []
    scp_source = None
    for spec in method_specs:
        score, source = select_truth_score(labeled, spec["truth"], spec["hall"])
        valid = score.notna() & y_labeled.notna()
        if valid.sum() == 0:
            continue
        auc = auc_roc(y_labeled.loc[valid], score.loc[valid])
        f1 = max_f1(y_labeled.loc[valid], score.loc[valid])
        rows.append(
            {
                "method": spec["label"],
                "auroc": auc,
                "max_f1": f1,
                "n": int(valid.sum()),
                "source_column": source,
            }
        )
        if spec["label"] == "SCP":
            scp_source = source

    result = pd.DataFrame(rows).sort_values("auroc", ascending=True)
    return result, scp_source or "truthfulness_score_scp"


def build_stratum_auc_table(eval_df: pd.DataFrame, score_column: str | None) -> pd.DataFrame:
    group_col = preferred_group_column(eval_df)
    work = add_slice_label(eval_df)
    y = truth_labels_from_eval(work)
    work = work.assign(_truth_label=y)

    if score_column is not None and score_column in work.columns:
        score = pd.to_numeric(work[score_column], errors="coerce")
    else:
        score, _ = select_truth_score(
            work,
            ["truthfulness_score_scp", "truthfulness_score_truth_rate_proxy", "truthfulness_score_majority_vote"],
            ["hallucination_score_scp", "hallucination_score_truth_rate_proxy"],
        )
    work = work.assign(_score=score)
    work = work[work["_truth_label"].notna() & work["_score"].notna()].copy()

    rows = []
    for (group_value, slice_label), sub in work.groupby([group_col, "slice_label"], dropna=False):
        rows.append(
            {
                "group": format_group_label(group_value),
                "slice_label": slice_label,
                "auroc": auc_roc(sub["_truth_label"], sub["_score"]),
                "n": int(len(sub)),
            }
        )
    return pd.DataFrame(rows)


def order_strata(values: list[str]) -> list[str]:
    preferred = ["Factual", "Biographical", "Numerical", "Multi-hop"]
    observed = list(dict.fromkeys(values))
    ordered = [name for name in preferred if name in observed]
    ordered.extend([name for name in observed if name not in ordered])
    return ordered


def order_slices(values: list[str]) -> list[str]:
    def key_fn(label: str) -> tuple[int, float, str]:
        parts = label.split("\n")
        model = parts[0]
        temp = np.nan
        if len(parts) > 1 and "T=" in parts[1]:
            temp = safe_float(parts[1].split("T=")[-1])
        model_order = 0 if "Qwen" in model else 1 if "TinyLlama" in model else 9
        temp_value = temp if not np.isnan(temp) else 9.0
        return model_order, temp_value, label

    return sorted(list(dict.fromkeys(values)), key=key_fn)


def summary_task(summary: dict, task_name: str) -> dict:
    tasks = summary.get("tasks", {})
    value = tasks.get(task_name, {})
    return value if isinstance(value, dict) else {}


def selected_question_count(summary: dict, manifest: dict) -> object:
    task01 = summary_task(summary, "rev01_task_01")
    summary_counts = task01.get("summary_counts", {})
    if "selected_questions" in summary_counts:
        return summary_counts["selected_questions"]

    dataset = task01.get("dataset", {})
    if "selected_questions" in dataset:
        return dataset["selected_questions"]

    subset_stats = manifest.get("dataset", {}).get("subset_stats", {})
    return subset_stats.get("selected_questions", subset_stats.get("target_questions", "?"))


def real_row_counts(summary: dict, eval_df: pd.DataFrame) -> tuple[int, int]:
    task03 = summary_task(summary, "rev01_task_03").get("real_output_counts", {})
    task01 = summary_task(summary, "rev01_task_01").get("summary_counts", {})

    labeled_rows = task03.get(
        "labeled_rows",
        task01.get("evaluation_rows_labeled", int(truth_labels_from_eval(eval_df).notna().sum())),
    )
    total_rows = task03.get(
        "total_scored_rows",
        task01.get("evaluation_rows_total", int(len(eval_df))),
    )
    return int(labeled_rows), int(total_rows)


def make_quality_figure(
    eval_df: pd.DataFrame,
    summary: dict,
    manifest: dict,
    output_path: Path,
) -> None:
    method_table, scp_source = build_method_table(eval_df)
    auc_table = build_stratum_auc_table(eval_df, scp_source)

    if method_table.empty:
        raise ValueError("No usable scoring columns were found in evaluation_rows.csv.")
    if auc_table.empty:
        raise ValueError("No labeled rows were available to compute stratum-level AUROC.")

    strata_order = order_strata(auc_table["group"].tolist())
    slice_order = order_slices(auc_table["slice_label"].tolist())
    auc_pivot = (
        auc_table.pivot_table(
            index="group",
            columns="slice_label",
            values="auroc",
            aggfunc="mean",
        )
        .reindex(index=strata_order, columns=slice_order)
    )

    palette = ["#2f6690", "#5fa8d3", "#5b8c5a", "#d98f39"]
    blue = "#2f6690"
    orange = "#d98f39"

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(17.2, 8.6),
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.55, 1.05]},
    )
    fig.set_constrained_layout_pads(w_pad=3 / 72, h_pad=3 / 72, wspace=0.05, hspace=0.04)

    ax = axes[0]
    x = np.arange(len(strata_order), dtype=float)
    width = min(0.18, 0.82 / max(len(slice_order), 1))
    offsets = (np.arange(len(slice_order)) - (len(slice_order) - 1) / 2.0) * width

    for idx, slice_label in enumerate(slice_order):
        values = auc_pivot[slice_label].to_numpy(dtype=float)
        finite_mask = np.isfinite(values)
        if not finite_mask.any():
            continue
        ax.bar(
            x[finite_mask] + offsets[idx],
            values[finite_mask],
            width=width * 0.94,
            color=palette[idx % len(palette)],
            edgecolor="white",
            linewidth=0.8,
            label=slice_label.replace("\n", ", "),
        )

    ax.axhline(0.5, color="#888888", linestyle="--", linewidth=0.9, alpha=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(strata_order)
    ax.set_ylim(0.35, 1.0)
    ax.set_ylabel("AUROC on labeled grouped rows")
    ax.set_title("SCP discrimination quality by question stratum")
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 1.02),
        ncols=min(2, max(1, len(slice_order))),
        handlelength=1.6,
        columnspacing=1.2,
    )
    ax.grid(axis="y", color="#d7d7d7", linewidth=0.6, alpha=0.7)
    ax.set_axisbelow(True)

    ax = axes[1]
    method_table = method_table.sort_values("auroc", ascending=True).reset_index(drop=True)
    y_pos = np.arange(len(method_table))
    bar_h = 0.34

    ax.barh(
        y_pos + bar_h / 2.0,
        method_table["auroc"],
        height=bar_h,
        color=blue,
        label="AUROC",
    )
    ax.barh(
        y_pos - bar_h / 2.0,
        method_table["max_f1"],
        height=bar_h,
        color=orange,
        label="Max F1",
    )

    for ypos, auc, f1 in zip(y_pos, method_table["auroc"], method_table["max_f1"]):
        if pd.notna(auc):
            ax.text(min(auc + 0.015, 0.985), ypos + bar_h / 2.0, f"{auc:.2f}", va="center", ha="left", fontsize=9)
        if pd.notna(f1):
            ax.text(min(f1 + 0.015, 0.985), ypos - bar_h / 2.0, f"{f1:.2f}", va="center", ha="left", fontsize=9)

    ax.axvline(0.5, color="#888888", linestyle="--", linewidth=0.9, alpha=0.8)
    ax.set_xlim(0.0, 1.0)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(method_table["method"])
    ax.set_xlabel("Overall score quality")
    ax.set_title("Observed quality across scoring rules")
    ax.legend(loc="lower right")
    ax.grid(axis="x", color="#d7d7d7", linewidth=0.6, alpha=0.7)
    ax.set_axisbelow(True)

    best_task_scp = summary_task(summary, "rev01_task_01").get("best_scp_condition", {}).get("auroc")
    labeled_rows, total_rows = real_row_counts(summary, eval_df)
    selected_questions = selected_question_count(summary, manifest)

    meta_parts = [f"{selected_questions} questions", f"{labeled_rows}/{total_rows} labeled rows"]
    if best_task_scp is not None:
        meta_parts.append(f"best reported SCP AUROC={float(best_task_scp):.3f}")
    ax.text(
        0.02,
        0.03,
        "; ".join(meta_parts),
        transform=ax.transAxes,
        ha="left",
        va="bottom",
        fontsize=9,
        color="#333333",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#f7f7f7", "edgecolor": "#d0d0d0"},
    )

    fig.suptitle("TruthfulQA real-output pilot", fontsize=14)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=320)
    plt.close(fig)


def make_diagnostics_figure(
    eval_df: pd.DataFrame,
    claim_df: pd.DataFrame,
    raw_df: pd.DataFrame,
    excluded_df: pd.DataFrame,
    manifest: dict,
    output_path: Path,
) -> None:
    eval_df = add_slice_label(eval_df)
    eval_df = infer_sample_counts(eval_df)
    group_col = preferred_group_column(eval_df)
    eval_df["_is_labeled"] = truth_labels_from_eval(eval_df).notna()

    slice_order = order_slices(eval_df["slice_label"].dropna().tolist())
    group_order = order_strata([format_group_label(v) for v in eval_df[group_col].dropna().tolist()])

    green = "#5b8c5a"
    orange = "#d98f39"
    blue = "#2f6690"
    light_blue = "#9ecae1"

    fig, axes = plt.subplots(2, 2, figsize=(15.2, 11.2), constrained_layout=True)
    fig.set_constrained_layout_pads(w_pad=3 / 72, h_pad=3 / 72, wspace=0.06, hspace=0.08)

    ax = axes[0, 0]
    composition = (
        eval_df.groupby("slice_label", dropna=False)[["n_true", "n_false", "n_unlabeled"]]
        .mean()
        .reindex(slice_order)
    )
    x = np.arange(len(composition))
    ax.bar(x, composition["n_true"], color=green, label="True samples")
    ax.bar(x, composition["n_false"], bottom=composition["n_true"], color=orange, label="False samples")
    ax.bar(
        x,
        composition["n_unlabeled"],
        bottom=composition["n_true"] + composition["n_false"],
        color=light_blue,
        label="Unlabeled samples",
    )
    sample_budget_col = choose_column(eval_df, ["sample_budget"])
    if sample_budget_col is not None:
        max_budget = pd.to_numeric(eval_df[sample_budget_col], errors="coerce").dropna()
        if not max_budget.empty:
            ax.set_ylim(0, max(float(max_budget.max()), 5.0))
    ax.set_xticks(x)
    ax.set_xticklabels(slice_order)
    ax.set_ylabel("Mean samples per grouped row")
    ax.set_title("Observed sample-label composition")
    ax.legend(loc="upper right")
    ax.grid(axis="y", color="#d7d7d7", linewidth=0.6, alpha=0.7)
    ax.set_axisbelow(True)

    ax = axes[0, 1]
    coverage_frame = eval_df.copy()
    coverage_frame["_group_label"] = coverage_frame[group_col].map(format_group_label)
    coverage = (
        coverage_frame.pivot_table(
            index="_group_label",
            columns="slice_label",
            values="_is_labeled",
            aggfunc="mean",
        )
        .reindex(index=group_order, columns=slice_order)
    )
    im = ax.imshow(coverage.to_numpy(dtype=float), cmap="Blues", vmin=0.0, vmax=1.0, aspect="equal")
    ax.set_xticks(np.arange(len(slice_order)))
    ax.set_xticklabels(slice_order)
    ax.set_yticks(np.arange(len(group_order)))
    ax.set_yticklabels(group_order)
    ax.set_title("Label coverage by stratum and slice")
    for i in range(len(group_order)):
        for j in range(len(slice_order)):
            value = coverage.iloc[i, j]
            if pd.notna(value):
                text_color = "white" if value >= 0.6 else "#1f1f1f"
                ax.text(j, i, f"{100 * value:.0f}%", ha="center", va="center", fontsize=9, color=text_color)
    cbar = fig.colorbar(im, ax=ax, fraction=0.05, pad=0.03)
    cbar.set_label("Fraction of grouped rows with observed labels")

    ax = axes[1, 0]
    raw_work = add_slice_label(raw_df)
    raw_key_col = choose_column(raw_work, ["generation_key"])
    claim_key_col = choose_column(claim_df, ["generation_key"])
    if raw_key_col is None:
        raise ValueError("raw_generations.jsonl is missing generation_key.")
    if claim_key_col is None:
        raise ValueError("claim_rows.jsonl is missing generation_key.")

    claim_counts = claim_df.groupby(claim_key_col).size().rename("num_claims").reset_index()
    claim_density = raw_work[[raw_key_col, "slice_label"]].copy()
    claim_density = claim_density.merge(claim_counts, left_on=raw_key_col, right_on=claim_key_col, how="left")
    claim_density["num_claims"] = claim_density["num_claims"].fillna(0.0)

    box_data = [
        claim_density.loc[claim_density["slice_label"] == slice_label, "num_claims"].to_numpy(dtype=float)
        for slice_label in slice_order
    ]
    box = ax.boxplot(
        box_data,
        patch_artist=True,
        labels=slice_order,
        widths=0.55,
        showfliers=False,
        medianprops={"color": "#1f1f1f", "linewidth": 1.3},
        whiskerprops={"linewidth": 1.0},
        capprops={"linewidth": 1.0},
        boxprops={"linewidth": 1.0},
    )
    face_colors = [blue, light_blue, green, orange]
    for patch, color in zip(box["boxes"], face_colors[: len(box["boxes"])]):
        patch.set_facecolor(color)
        patch.set_alpha(0.9)

    means = [float(np.nanmean(vals)) if len(vals) else np.nan for vals in box_data]
    ax.scatter(np.arange(1, len(means) + 1), means, marker="D", s=28, color="#1f1f1f", zorder=3, label="Mean")
    ax.set_ylabel("Claims extracted per generation")
    ax.set_title("Claim extraction density across slices")
    ax.legend(loc="upper right")
    ax.grid(axis="y", color="#d7d7d7", linewidth=0.6, alpha=0.7)
    ax.set_axisbelow(True)

    ax = axes[1, 1]
    reason_col = choose_column(excluded_df, ["exclusion_reason"])
    if reason_col is None:
        raise ValueError("excluded_questions.csv is missing exclusion_reason.")
    exclusion_counts = excluded_df[reason_col].fillna("unspecified").value_counts(dropna=False).sort_values(ascending=False)

    labels = [str(label).replace("_", "\n") for label in exclusion_counts.index]
    values = exclusion_counts.to_numpy(dtype=float)
    positions = np.arange(len(values))
    bar_colors = ["#d98f39", "#e7a85f", "#f0c487", "#f5d8a7"]
    bars = ax.bar(positions, values, color=bar_colors[: len(values)], width=0.68)
    total = float(values.sum()) if len(values) else 1.0
    for bar, value in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            bar.get_height() + total * 0.015,
            f"{int(value)}\n({100 * value / total:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    ax.set_xticks(positions)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Excluded questions")
    ax.set_title("Question exclusions before pilot selection")
    ax.grid(axis="y", color="#d7d7d7", linewidth=0.6, alpha=0.7)
    ax.set_axisbelow(True)

    selected_questions = manifest.get("dataset", {}).get("subset_stats", {}).get("selected_questions", None)
    samples_per_question = manifest.get("decoding", {}).get("samples_per_question", None)
    temperatures = manifest.get("decoding", {}).get("temperatures", None)
    title_parts = []
    if selected_questions is not None:
        title_parts.append(f"{selected_questions} selected questions")
    if samples_per_question is not None:
        title_parts.append(f"{samples_per_question} samples/question")
    if temperatures:
        title_parts.append("temperatures=" + ",".join(str(t) for t in temperatures))
    diag_title = "Real-output SCP diagnostics"
    if title_parts:
        diag_title += " (" + "; ".join(title_parts) + ")"
    fig.suptitle(diag_title, fontsize=14)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=320)
    plt.close(fig)


def main() -> None:
    configure_style()
    figures_dir.mkdir(parents=True, exist_ok=True)

    summary = read_json(ARTIFACTS["summary"])
    manifest = read_json(ARTIFACTS["manifest"])
    eval_df = pd.read_csv(ARTIFACTS["evaluation_rows"])
    claim_df = read_jsonl_df(ARTIFACTS["claim_rows"])
    raw_df = read_jsonl_df(ARTIFACTS["raw_generations"])
    excluded_df = pd.read_csv(ARTIFACTS["excluded_questions"])

    make_quality_figure(
        eval_df=eval_df,
        summary=summary,
        manifest=manifest,
        output_path=figures_dir / "quality_by_task.png",
    )
    make_diagnostics_figure(
        eval_df=eval_df,
        claim_df=claim_df,
        raw_df=raw_df,
        excluded_df=excluded_df,
        manifest=manifest,
        output_path=figures_dir / "mechanism_diagnostics.png",
    )


if __name__ == "__main__":
    main()