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


import importlib
import importlib.metadata as importlib_metadata
import inspect
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs)
        try:
            sys.stdout.flush()
        except BrokenPipeError:
            pass
    except BrokenPipeError:
        pass


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return str(value)
    return str(value)


def write_json(path: Path, payload: Any) -> None:
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=True, default=json_default)


def ensure_package(name: str):
    try:
        return importlib.import_module(name)
    except Exception as exc:
        raise RuntimeError(f"Required package '{name}' is not available: {exc}") from exc


def get_version(name: str) -> Optional[str]:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None


def infer_project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def inspect_runtime(np, pd, plt) -> Dict[str, Any]:
    return {
        "python_version": sys.version.split()[0],
        "package_versions": {
            "numpy": get_version("numpy"),
            "pandas": get_version("pandas"),
            "matplotlib": get_version("matplotlib"),
        },
        "api_signatures": {
            "pandas.read_csv": str(inspect.signature(pd.read_csv)),
            "matplotlib.pyplot.savefig": str(inspect.signature(plt.savefig)),
        },
    }


def discover_metric_families(columns: Sequence[str]) -> Dict[str, List[str]]:
    families: Dict[str, List[str]] = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        matches = sorted(column for column in columns if column.startswith(prefix))
        if matches:
            families[prefix] = matches
    return families


def load_csv(path: Path, pd):
    safe_print(f"[load] {path}")
    df = pd.read_csv(path)
    safe_print(f"[schema] {path.name}: {list(df.columns)}")
    return df


def load_json(path: Path) -> Any:
    safe_print(f"[load] {path}")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def convert_bool_series(series, pd):
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)
    lowered = series.fillna("").astype(str).str.strip().str.lower()
    return lowered.isin(["1", "true", "yes"])


def to_numeric_series(series, pd):
    return pd.to_numeric(series, errors="coerce")


def bootstrap_mean_ci(values, np, n_boot: int = 4000, alpha: float = 0.05, rng=None) -> Tuple[float, float]:
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return (float("nan"), float("nan"))
    if rng is None:
        rng = np.random.default_rng(0)
    if arr.size == 1:
        return (float(arr[0]), float(arr[0]))
    sample_idx = rng.integers(0, arr.size, size=(n_boot, arr.size))
    boot = arr[sample_idx].mean(axis=1)
    lo = float(np.quantile(boot, alpha / 2))
    hi = float(np.quantile(boot, 1 - alpha / 2))
    return lo, hi


def bootstrap_paired_diff_ci(a, b, np, n_boot: int = 4000, alpha: float = 0.05, rng=None) -> Tuple[float, float]:
    arr_a = np.asarray(a, dtype=float)
    arr_b = np.asarray(b, dtype=float)
    mask = np.isfinite(arr_a) & np.isfinite(arr_b)
    arr_a = arr_a[mask]
    arr_b = arr_b[mask]
    if arr_a.size == 0:
        return (float("nan"), float("nan"))
    diffs = arr_b - arr_a
    return bootstrap_mean_ci(diffs, np=np, n_boot=n_boot, alpha=alpha, rng=rng)


def paired_permutation_test(a, b, np, n_perm: int = 8000, rng=None) -> float:
    arr_a = np.asarray(a, dtype=float)
    arr_b = np.asarray(b, dtype=float)
    mask = np.isfinite(arr_a) & np.isfinite(arr_b)
    diffs = arr_b[mask] - arr_a[mask]
    if diffs.size == 0:
        return float("nan")
    diffs = diffs[diffs != 0]
    if diffs.size == 0:
        return 1.0
    observed = abs(float(diffs.mean()))
    if rng is None:
        rng = np.random.default_rng(0)
    signs = rng.choice(np.array([-1.0, 1.0]), size=(n_perm, diffs.size))
    permuted = np.abs((signs * diffs).mean(axis=1))
    p = (float((permuted >= observed).sum()) + 1.0) / (n_perm + 1.0)
    return p


def mcnemar_exact_from_binary(a, b) -> float:
    n01 = 0
    n10 = 0
    for left, right in zip(a, b):
        lv = bool(left)
        rv = bool(right)
        if (not lv) and rv:
            n01 += 1
        elif lv and (not rv):
            n10 += 1
    n = n01 + n10
    if n == 0:
        return 1.0
    smaller = min(n01, n10)
    prob = 0.0
    for k in range(smaller + 1):
        prob += math.comb(n, k)
    p = min(1.0, 2.0 * prob / (2 ** n))
    return float(p)


def significance_marker(pvalue: float) -> str:
    if not math.isfinite(pvalue):
        return ""
    if pvalue < 0.001:
        return "***"
    if pvalue < 0.01:
        return "**"
    if pvalue < 0.05:
        return "*"
    return ""


def format_ci(ci: Tuple[float, float]) -> str:
    lo, hi = ci
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return ""
    return f"[{lo:.3f}, {hi:.3f}]"


def detect_prompt_source(project_root: Path, task_dir: Path) -> Path:
    candidates = [
        task_dir / "prompt_templates_appendix.json",
        project_root / "exp" / "task_02" / "data" / "fewshot_examples.json",
        project_root / "exp" / "rev01_task_02" / "outputs" / "per_example_adherence.json",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("Could not find any prompt template source artifact.")


def build_prompt_appendix(
    task_dir: Path,
    task01_per_example,
    task02_per_example_df,
    source_path: Path,
    pd,
) -> Dict[str, Any]:
    if source_path.name == "prompt_templates_appendix.json":
        appendix = load_json(source_path)
    else:
        appendix = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "project_root": str(infer_project_root()),
            "template_specifications": {},
            "observed_prompt_examples": [],
            "sources": {"primary_source": str(source_path)},
        }
        if source_path.name == "fewshot_examples.json":
            appendix["fewshot_examples"] = load_json(source_path)
    observed: List[Dict[str, Any]] = []
    if isinstance(task01_per_example, list):
        seen = set()
        for item in task01_per_example:
            prompt = item.get("samples", [{}])[0].get("prompt") if item.get("samples") else None
            if not prompt:
                continue
            key = (item.get("model"), item.get("dataset"), item.get("format"), item.get("decoding_mode"))
            if key in seen:
                continue
            seen.add(key)
            observed.append(
                {
                    "source": "rev01_task_01",
                    "model": item.get("model"),
                    "dataset": item.get("dataset"),
                    "format": item.get("format"),
                    "decoding_mode": item.get("decoding_mode"),
                    "prompt": prompt,
                }
            )
    if not task02_per_example_df.empty and "prompt" in task02_per_example_df.columns:
        cols = [c for c in ["model", "dataset", "format", "model_role", "prompt"] if c in task02_per_example_df.columns]
        dedup = task02_per_example_df[cols].drop_duplicates(subset=[c for c in cols if c != "prompt"])
        for _, row in dedup.iterrows():
            observed.append(
                {
                    "source": "rev01_task_02",
                    "model": row.get("model"),
                    "dataset": row.get("dataset"),
                    "format": row.get("format"),
                    "model_role": row.get("model_role"),
                    "prompt": row.get("prompt"),
                }
            )
    appendix["observed_prompt_examples"] = observed
    appendix["sources"] = dict(appendix.get("sources", {}))
    appendix["sources"]["regenerated_in"] = str(task_dir / "run.py")
    return appendix


def text_table_from_df(df) -> str:
    if df.empty:
        return ""
    widths = {}
    columns = list(df.columns)
    for col in columns:
        widths[col] = max(len(str(col)), max(len(str(v)) for v in df[col].fillna("").astype(str)))
    header = " | ".join(str(col).ljust(widths[col]) for col in columns)
    sep = "-+-".join("-" * widths[col] for col in columns)
    lines = [header, sep]
    for _, row in df.iterrows():
        lines.append(" | ".join(str(row[col]).ljust(widths[col]) for col in columns))
    return "\n".join(lines)


def make_length_accuracy_table(legacy_df, task01_summary_df, task02_metrics_df, pd):
    rows: List[Dict[str, Any]] = []
    if not legacy_df.empty:
        rename = {
            "condition": "format",
            "avg_output_tokens": "avg_output_tokens_per_example",
        }
        legacy = legacy_df.rename(columns=rename).copy()
        legacy["source"] = legacy.get("source", "legacy")
        legacy["model_role"] = "paper_legacy"
        for _, row in legacy.iterrows():
            rows.append(
                {
                    "source": row.get("source", "legacy"),
                    "model": row.get("model"),
                    "dataset": row.get("dataset"),
                    "format": row.get("format"),
                    "variant": row.get("model_role", "paper_legacy"),
                    "accuracy": row.get("accuracy"),
                    "avg_output_tokens": row.get("avg_output_tokens_per_example"),
                    "num_examples": row.get("num_examples"),
                }
            )
    if not task01_summary_df.empty:
        for _, row in task01_summary_df.iterrows():
            rows.append(
                {
                    "source": "rev01_task_01",
                    "model": row.get("model"),
                    "dataset": row.get("dataset"),
                    "format": row.get("format"),
                    "variant": row.get("decoding_mode"),
                    "accuracy": row.get("accuracy"),
                    "avg_output_tokens": row.get("avg_output_tokens_per_example"),
                    "num_examples": row.get("num_examples"),
                }
            )
    if not task02_metrics_df.empty:
        for _, row in task02_metrics_df.iterrows():
            rows.append(
                {
                    "source": "rev01_task_02",
                    "model": row.get("model"),
                    "dataset": row.get("dataset"),
                    "format": row.get("format"),
                    "variant": row.get("model_role", "task02"),
                    "accuracy": row.get("accuracy"),
                    "avg_output_tokens": row.get("avg_output_tokens"),
                    "num_examples": row.get("num_examples"),
                }
            )
    table = pd.DataFrame(rows)
    if not table.empty:
        table["accuracy"] = pd.to_numeric(table["accuracy"], errors="coerce")
        table["avg_output_tokens"] = pd.to_numeric(table["avg_output_tokens"], errors="coerce")
        table["num_examples"] = pd.to_numeric(table["num_examples"], errors="coerce")
        table = table.sort_values(["dataset", "format", "model", "source", "variant"], na_position="last").reset_index(drop=True)
    return table


def save_figure(fig, base_path: Path, plt) -> List[str]:
    outputs = []
    for ext in (".png", ".pdf", ".svg"):
        target = base_path.with_suffix(ext)
        fig.savefig(target, bbox_inches="tight", dpi=200)
        outputs.append(str(target))
    plt.close(fig)
    return outputs


def plot_length_accuracy(length_df, figures_dir: Path, plt):
    outputs: List[str] = []
    if length_df.empty:
        return outputs
    datasets = [d for d in sorted(length_df["dataset"].dropna().astype(str).unique()) if d]
    if not datasets:
        return outputs
    fig, axes = plt.subplots(len(datasets), 1, figsize=(10, max(4, 4 * len(datasets))), squeeze=False)
    color_map = {
        "direct": "#1f77b4",
        "verbose_cot": "#d62728",
        "compressed_cot": "#2ca02c",
        "greedy": "#4c78a8",
        "self_consistency": "#f58518",
        "base": "#4c78a8",
        "instruction_tuned": "#54a24b",
        "paper_legacy": "#b279a2",
    }
    for ax, dataset in zip(axes[:, 0], datasets):
        subset = length_df[length_df["dataset"].astype(str) == dataset].copy()
        if subset.empty:
            ax.axis("off")
            continue
        for fmt in sorted(subset["format"].dropna().astype(str).unique()):
            group = subset[subset["format"].astype(str) == fmt].copy()
            group = group.sort_values("avg_output_tokens")
            ax.plot(
                group["avg_output_tokens"],
                group["accuracy"],
                color=color_map.get(fmt, "#333333"),
                alpha=0.35,
                linewidth=1.2,
            )
            ax.scatter(
                group["avg_output_tokens"],
                group["accuracy"],
                c=[color_map.get(fmt, "#333333")] * len(group),
                s=50,
                alpha=0.85,
                edgecolors="white",
                linewidths=0.5,
                label=fmt,
            )
            for _, row in group.iterrows():
                label = f"{row.get('model', '')} / {row.get('variant', '')}"
                ax.annotate(label, (row["avg_output_tokens"], row["accuracy"]), fontsize=7, alpha=0.8)
        ax.set_title(f"Length vs Accuracy: {dataset}")
        ax.set_xlabel("Average output tokens per example")
        ax.set_ylabel("Accuracy")
        ax.set_ylim(-0.02, 1.02)
        ax.grid(alpha=0.25)
        handles, labels = ax.get_legend_handles_labels()
        unique = dict(zip(labels, handles))
        ax.legend(unique.values(), unique.keys(), fontsize=8, frameon=False, loc="best")
    fig.suptitle("Revision evidence: output length against accuracy", fontsize=14)
    fig.tight_layout()
    outputs.extend(save_figure(fig, figures_dir / "length_accuracy_overview", plt))
    return outputs


def plot_adherence(condition_metrics_df, figures_dir: Path, plt, pd):
    outputs: List[str] = []
    needed = [c for c in ["dataset", "format", "model", "model_role", "truncation_rate", "parseable_final_answer_rate", "schema_compliance_rate", "accuracy"] if c in condition_metrics_df.columns]
    if len(needed) < 6:
        return outputs
    plot_df = condition_metrics_df[needed].copy()
    for col in ["truncation_rate", "parseable_final_answer_rate", "schema_compliance_rate", "accuracy"]:
        plot_df[col] = pd.to_numeric(plot_df[col], errors="coerce")
    plot_df["label"] = plot_df["model_role"].astype(str) + " | " + plot_df["format"].astype(str) + " | " + plot_df["dataset"].astype(str)
    fig, axes = plt.subplots(1, 2, figsize=(16, max(4.5, 0.45 * max(6, len(plot_df)))))
    left = plot_df.sort_values(["dataset", "format", "model_role"]).reset_index(drop=True)
    y = range(len(left))
    axes[0].barh(list(y), left["truncation_rate"], color="#e45756", alpha=0.8, label="Truncation")
    axes[0].barh(list(y), left["parseable_final_answer_rate"], color="#4c78a8", alpha=0.55, label="Parseable")
    axes[0].set_yticks(list(y))
    axes[0].set_yticklabels(left["label"], fontsize=8)
    axes[0].set_xlim(0.0, 1.0)
    axes[0].set_xlabel("Rate")
    axes[0].set_title("Truncation and parseability")
    axes[0].legend(frameon=False)
    axes[0].grid(axis="x", alpha=0.25)
    axes[1].scatter(
        left["schema_compliance_rate"],
        left["accuracy"],
        s=80,
        c=left["truncation_rate"],
        cmap="viridis_r",
        edgecolors="black",
        linewidths=0.4,
    )
    for _, row in left.iterrows():
        axes[1].annotate(row["label"], (row["schema_compliance_rate"], row["accuracy"]), fontsize=7, alpha=0.85)
    axes[1].set_xlim(-0.02, 1.02)
    axes[1].set_ylim(-0.02, 1.02)
    axes[1].set_xlabel("Schema compliance rate")
    axes[1].set_ylabel("Accuracy")
    axes[1].set_title("Adherence vs accuracy (color = truncation)")
    axes[1].grid(alpha=0.25)
    fig.tight_layout()
    outputs.extend(save_figure(fig, figures_dir / "truncation_adherence_overview", plt))
    return outputs


def analyze_decoding(task01_per_example, np, pd) -> Tuple[Any, Any]:
    rows: List[Dict[str, Any]] = []
    summary_rows: List[Dict[str, Any]] = []
    if not isinstance(task01_per_example, list) or not task01_per_example:
        return pd.DataFrame(rows), pd.DataFrame(summary_rows)
    df = pd.DataFrame(task01_per_example)
    if df.empty:
        return pd.DataFrame(rows), pd.DataFrame(summary_rows)
    for col in ["correct", "answerable"]:
        if col in df.columns:
            df[col] = convert_bool_series(df[col], pd)
    key_cols = [c for c in ["model", "dataset", "format", "example_index"] if c in df.columns]
    mode_col = "decoding_mode" if "decoding_mode" in df.columns else None
    if mode_col is None:
        return pd.DataFrame(rows), pd.DataFrame(summary_rows)
    for group_key, group_df in df.groupby([c for c in ["model", "dataset", "format"] if c in df.columns], dropna=False):
        modes = set(group_df[mode_col].astype(str))
        if not {"greedy", "self_consistency"}.issubset(modes):
            continue
        greedy = group_df[group_df[mode_col].astype(str) == "greedy"].copy()
        sc = group_df[group_df[mode_col].astype(str) == "self_consistency"].copy()
        merged = greedy.merge(sc, on=key_cols, suffixes=("_greedy", "_self_consistency"))
        if merged.empty:
            continue
        rng = np.random.default_rng(1234)
        for metric in ["correct", "answerable"]:
            left_col = f"{metric}_greedy"
            right_col = f"{metric}_self_consistency"
            if left_col not in merged.columns or right_col not in merged.columns:
                continue
            a = merged[left_col].astype(float).to_numpy()
            b = merged[right_col].astype(float).to_numpy()
            p_perm = paired_permutation_test(a, b, np=np, rng=rng)
            p_mcnemar = mcnemar_exact_from_binary(a, b)
            ci_a = bootstrap_mean_ci(a, np=np, rng=rng)
            ci_b = bootstrap_mean_ci(b, np=np, rng=rng)
            ci_diff = bootstrap_paired_diff_ci(a, b, np=np, rng=rng)
            row = {
                "comparison": "greedy_vs_self_consistency",
                "metric": "accuracy" if metric == "correct" else "answer_rate",
                "model": group_key[0] if isinstance(group_key, tuple) else group_key,
                "dataset": group_key[1] if isinstance(group_key, tuple) and len(group_key) > 1 else None,
                "format": group_key[2] if isinstance(group_key, tuple) and len(group_key) > 2 else None,
                "n_paired": int(len(merged)),
                "greedy_rate": float(a.mean()),
                "greedy_ci_low": ci_a[0],
                "greedy_ci_high": ci_a[1],
                "self_consistency_rate": float(b.mean()),
                "self_consistency_ci_low": ci_b[0],
                "self_consistency_ci_high": ci_b[1],
                "delta_self_consistency_minus_greedy": float(b.mean() - a.mean()),
                "delta_ci_low": ci_diff[0],
                "delta_ci_high": ci_diff[1],
                "permutation_pvalue": p_perm,
                "mcnemar_pvalue": p_mcnemar,
                "significance": significance_marker(min(p_perm, p_mcnemar)),
            }
            rows.append(row)
            summary_rows.append(
                {
                    "comparison": row["comparison"],
                    "dataset": row["dataset"],
                    "format": row["format"],
                    "metric": row["metric"],
                    "left_label": "greedy",
                    "right_label": "self_consistency",
                    "left_rate": round(row["greedy_rate"], 6),
                    "left_ci": format_ci((row["greedy_ci_low"], row["greedy_ci_high"])),
                    "right_rate": round(row["self_consistency_rate"], 6),
                    "right_ci": format_ci((row["self_consistency_ci_low"], row["self_consistency_ci_high"])),
                    "delta": round(row["delta_self_consistency_minus_greedy"], 6),
                    "pvalue": round(min(p_perm, p_mcnemar), 8),
                    "significance": row["significance"],
                    "context": row["model"],
                }
            )
    return pd.DataFrame(rows), pd.DataFrame(summary_rows)


def analyze_adherence(task02_per_example_df, np, pd) -> Tuple[Any, Any]:
    rows: List[Dict[str, Any]] = []
    summary_rows: List[Dict[str, Any]] = []
    if task02_per_example_df.empty:
        return pd.DataFrame(rows), pd.DataFrame(summary_rows)
    df = task02_per_example_df.copy()
    bool_cols = [
        "correct",
        "parseable_output",
        "valid_answer_marker",
        "schema_compliant",
        "truncation_flag",
        "well_formed_but_incorrect",
        "adherence_failure_but_correct",
    ]
    for col in bool_cols:
        if col in df.columns:
            df[col] = convert_bool_series(df[col], pd)
    df["role"] = df["model_role"].astype(str)
    key_cols = [c for c in ["dataset", "format", "example_index"] if c in df.columns]
    if not {"base", "instruction_tuned"}.issubset(set(df["role"])):
        return pd.DataFrame(rows), pd.DataFrame(summary_rows)
    compare_metrics = [
        ("correct", "accuracy"),
        ("parseable_output", "parseable_final_answer_rate"),
        ("valid_answer_marker", "valid_answer_marker_rate"),
        ("schema_compliant", "schema_compliance_rate"),
        ("truncation_flag", "truncation_rate"),
    ]
    for (dataset, fmt), group_df in df.groupby(["dataset", "format"], dropna=False):
        base = group_df[group_df["role"] == "base"].copy()
        inst = group_df[group_df["role"] == "instruction_tuned"].copy()
        if base.empty or inst.empty:
            continue
        keep_cols = key_cols + ["model"] + [c for c, _ in compare_metrics if c in group_df.columns]
        base = base[keep_cols].rename(columns={"model": "base_model"})
        inst = inst[keep_cols].rename(columns={"model": "instruction_model"})
        merged = base.merge(inst, on=key_cols, suffixes=("_base", "_instruction"))
        if merged.empty:
            continue
        rng = np.random.default_rng(4321)
        for raw_metric, metric_name in compare_metrics:
            left_col = f"{raw_metric}_base"
            right_col = f"{raw_metric}_instruction"
            if left_col not in merged.columns or right_col not in merged.columns:
                continue
            a = merged[left_col].astype(float).to_numpy()
            b = merged[right_col].astype(float).to_numpy()
            p_perm = paired_permutation_test(a, b, np=np, rng=rng)
            p_mcnemar = mcnemar_exact_from_binary(a, b)
            ci_a = bootstrap_mean_ci(a, np=np, rng=rng)
            ci_b = bootstrap_mean_ci(b, np=np, rng=rng)
            ci_diff = bootstrap_paired_diff_ci(a, b, np=np, rng=rng)
            row = {
                "comparison": "base_vs_instruction_tuned",
                "metric": metric_name,
                "dataset": dataset,
                "format": fmt,
                "left_label": "base",
                "right_label": "instruction_tuned",
                "n_paired": int(len(merged)),
                "base_rate": float(a.mean()),
                "base_ci_low": ci_a[0],
                "base_ci_high": ci_a[1],
                "instruction_rate": float(b.mean()),
                "instruction_ci_low": ci_b[0],
                "instruction_ci_high": ci_b[1],
                "delta_instruction_minus_base": float(b.mean() - a.mean()),
                "delta_ci_low": ci_diff[0],
                "delta_ci_high": ci_diff[1],
                "permutation_pvalue": p_perm,
                "mcnemar_pvalue": p_mcnemar,
                "significance": significance_marker(min(p_perm, p_mcnemar)),
                "base_model": merged["base_model"].iloc[0] if "base_model" in merged.columns else "",
                "instruction_model": merged["instruction_model"].iloc[0] if "instruction_model" in merged.columns else "",
            }
            rows.append(row)
            summary_rows.append(
                {
                    "comparison": row["comparison"],
                    "dataset": row["dataset"],
                    "format": row["format"],
                    "metric": row["metric"],
                    "left_label": "base",
                    "right_label": "instruction_tuned",
                    "left_rate": round(row["base_rate"], 6),
                    "left_ci": format_ci((row["base_ci_low"], row["base_ci_high"])),
                    "right_rate": round(row["instruction_rate"], 6),
                    "right_ci": format_ci((row["instruction_ci_low"], row["instruction_ci_high"])),
                    "delta": round(row["delta_instruction_minus_base"], 6),
                    "pvalue": round(min(p_perm, p_mcnemar), 8),
                    "significance": row["significance"],
                    "context": f"{row['base_model']} -> {row['instruction_model']}",
                }
            )
    return pd.DataFrame(rows), pd.DataFrame(summary_rows)


def summarize_blockers(decoding_sig_df, adherence_sig_df, condition_metrics_df, comparison_df, pd) -> Dict[str, Any]:
    blockers: Dict[str, Any] = {}
    greedy_rows = decoding_sig_df[decoding_sig_df["metric"] == "accuracy"] if not decoding_sig_df.empty and "metric" in decoding_sig_df.columns else pd.DataFrame()
    blockers["greedy_decoding_addressed"] = bool(not greedy_rows.empty)
    blockers["greedy_decoding_significant_cases"] = int((greedy_rows["significance"] != "").sum()) if not greedy_rows.empty else 0
    blockers["greedy_decoding_summary"] = greedy_rows[
        [c for c in ["model", "dataset", "format", "delta_self_consistency_minus_greedy", "permutation_pvalue", "mcnemar_pvalue", "significance"] if c in greedy_rows.columns]
    ].to_dict(orient="records") if not greedy_rows.empty else []
    adherence_metrics = condition_metrics_df[
        [c for c in condition_metrics_df.columns if c in {"model", "dataset", "format", "model_role", "parseable_final_answer_rate", "schema_compliance_rate", "truncation_rate", "accuracy"}]
    ].to_dict(orient="records") if not condition_metrics_df.empty else []
    blockers["adherence_and_truncation_quantified"] = bool(adherence_metrics)
    blockers["adherence_metrics_records"] = adherence_metrics
    blockers["instruction_tuned_control_addressed"] = bool(not comparison_df.empty)
    blockers["paired_inferential_support"] = bool((not decoding_sig_df.empty) or (not adherence_sig_df.empty))
    blockers["prompt_templates_dumped"] = True
    blockers["review_blockers_directly_addressed"] = bool(
        blockers["greedy_decoding_addressed"]
        and blockers["adherence_and_truncation_quantified"]
        and blockers["paired_inferential_support"]
        and blockers["prompt_templates_dumped"]
    )
    return blockers


def main() -> int:
    try:
        np = ensure_package("numpy")
        pd = ensure_package("pandas")
        mpl = ensure_package("matplotlib")
        mpl.use("Agg")
        plt = importlib.import_module("matplotlib.pyplot")

        project_root = infer_project_root()
        task_dir = Path(__file__).resolve().parent
        figures_dir = task_dir / "figures"
        figures_dir.mkdir(parents=True, exist_ok=True)

        safe_print("[start] revision analysis package")
        safe_print(f"[project_root] {project_root}")

        runtime_info = inspect_runtime(np, pd, plt)

        paths = {
            "legacy": task_dir / "retained_legacy_paper_artifacts.csv",
            "task01_summary": project_root / "exp" / "rev01_task_01" / "outputs" / "condition_summaries.csv",
            "task01_compact": project_root / "exp" / "rev01_task_01" / "outputs" / "compact_summary_table.csv",
            "task01_per_example": project_root / "exp" / "rev01_task_01" / "outputs" / "per_example_records.json",
            "task02_comparison": project_root / "exp" / "rev01_task_02" / "outputs" / "comparison_table.csv",
            "task02_metrics": project_root / "exp" / "rev01_task_02" / "outputs" / "condition_metrics.csv",
            "task02_per_example": project_root / "exp" / "rev01_task_02" / "outputs" / "per_example_adherence.csv",
        }

        legacy_df = load_csv(paths["legacy"], pd) if paths["legacy"].exists() else pd.DataFrame()
        task01_summary_df = load_csv(paths["task01_summary"], pd) if paths["task01_summary"].exists() else pd.DataFrame()
        task01_compact_df = load_csv(paths["task01_compact"], pd) if paths["task01_compact"].exists() else pd.DataFrame()
        task02_comparison_df = load_csv(paths["task02_comparison"], pd) if paths["task02_comparison"].exists() else pd.DataFrame()
        task02_metrics_df = load_csv(paths["task02_metrics"], pd) if paths["task02_metrics"].exists() else pd.DataFrame()
        task02_per_example_df = load_csv(paths["task02_per_example"], pd) if paths["task02_per_example"].exists() else pd.DataFrame()
        task01_per_example = load_json(paths["task01_per_example"]) if paths["task01_per_example"].exists() else []

        schema_report = {
            "legacy": {"columns": list(legacy_df.columns), "families": discover_metric_families(list(legacy_df.columns))},
            "task01_summary": {"columns": list(task01_summary_df.columns), "families": discover_metric_families(list(task01_summary_df.columns))},
            "task01_compact": {"columns": list(task01_compact_df.columns), "families": discover_metric_families(list(task01_compact_df.columns))},
            "task02_comparison": {"columns": list(task02_comparison_df.columns), "families": discover_metric_families(list(task02_comparison_df.columns))},
            "task02_metrics": {"columns": list(task02_metrics_df.columns), "families": discover_metric_families(list(task02_metrics_df.columns))},
            "task02_per_example": {"columns": list(task02_per_example_df.columns), "families": discover_metric_families(list(task02_per_example_df.columns))},
            "task01_per_example": {
                "columns": sorted({key for row in task01_per_example for key in row.keys()}) if isinstance(task01_per_example, list) else [],
                "families": discover_metric_families(sorted({key for row in task01_per_example for key in row.keys()})) if isinstance(task01_per_example, list) else {},
            },
        }

        safe_print("[analysis] paired decoding significance")
        decoding_sig_df, decoding_summary_df = analyze_decoding(task01_per_example, np=np, pd=pd)

        safe_print("[analysis] paired adherence significance")
        adherence_sig_df, adherence_summary_df = analyze_adherence(task02_per_example_df, np=np, pd=pd)

        final_summary_df = pd.concat([decoding_summary_df, adherence_summary_df], ignore_index=True) if (not decoding_summary_df.empty or not adherence_summary_df.empty) else pd.DataFrame()
        if not final_summary_df.empty:
            final_summary_df = final_summary_df.sort_values(["comparison", "dataset", "format", "metric", "context"], na_position="last").reset_index(drop=True)

        safe_print("[analysis] length and adherence tables")
        length_accuracy_df = make_length_accuracy_table(legacy_df, task01_summary_df, task02_metrics_df, pd)

        figure_outputs = []
        figure_outputs.extend(plot_length_accuracy(length_accuracy_df, figures_dir, plt))
        figure_outputs.extend(plot_adherence(task02_metrics_df, figures_dir, plt, pd))

        safe_print("[analysis] prompt appendix")
        prompt_source = detect_prompt_source(project_root, task_dir)
        prompt_appendix = build_prompt_appendix(task_dir, task01_per_example, task02_per_example_df, prompt_source, pd)
        prompt_json_path = task_dir / "prompt_templates_appendix.json"
        prompt_txt_path = task_dir / "prompt_templates_appendix.txt"
        write_json(prompt_json_path, prompt_appendix)
        prompt_txt_path.write_text(json.dumps(prompt_appendix, indent=2, ensure_ascii=True), encoding="utf-8")

        safe_print("[write] tables")
        decoding_path = task_dir / "decoding_significance_table.csv"
        adherence_path = task_dir / "adherence_significance_table.csv"
        summary_csv_path = task_dir / "final_remediation_summary_table.csv"
        summary_txt_path = task_dir / "final_remediation_summary_table.txt"
        length_path = task_dir / "length_accuracy_table.csv"
        blockers_path = task_dir / "review_blockers_summary.json"

        decoding_sig_df.to_csv(decoding_path, index=False)
        adherence_sig_df.to_csv(adherence_path, index=False)
        final_summary_df.to_csv(summary_csv_path, index=False)
        summary_txt_path.write_text(text_table_from_df(final_summary_df), encoding="utf-8")
        length_accuracy_df.to_csv(length_path, index=False)

        blockers = summarize_blockers(decoding_sig_df, adherence_sig_df, task02_metrics_df, task02_comparison_df, pd)
        write_json(blockers_path, blockers)

        results = {
            "status": "ok",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "project_root": str(project_root),
            "task_dir": str(task_dir),
            "runtime": runtime_info,
            "input_artifacts": {name: str(path) for name, path in paths.items()},
            "schema_report": schema_report,
            "outputs": {
                "final_summary_csv": str(summary_csv_path),
                "final_summary_txt": str(summary_txt_path),
                "decoding_significance_csv": str(decoding_path),
                "adherence_significance_csv": str(adherence_path),
                "length_accuracy_csv": str(length_path),
                "prompt_appendix_json": str(prompt_json_path),
                "prompt_appendix_txt": str(prompt_txt_path),
                "review_blockers_summary_json": str(blockers_path),
                "figures": figure_outputs,
            },
            "counts": {
                "decoding_significance_rows": int(len(decoding_sig_df)),
                "adherence_significance_rows": int(len(adherence_sig_df)),
                "final_summary_rows": int(len(final_summary_df)),
                "length_accuracy_rows": int(len(length_accuracy_df)),
                "observed_prompt_examples": int(len(prompt_appendix.get("observed_prompt_examples", []))),
            },
            "review_blockers": blockers,
        }
        write_json(task_dir / "results.json", results)
        safe_print("[done] wrote results.json and publication artifacts")
        return 0
    except Exception as exc:
        error_payload = {
            "status": "error",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        try:
            write_json(Path(__file__).resolve().parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
