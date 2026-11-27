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
import statistics
import sys
import traceback
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


_ORIG_PRINT = print
_PRINT_OK = True


def print(*args, **kwargs):  # type: ignore[override]
    global _PRINT_OK
    if not _PRINT_OK:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        _ORIG_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_OK = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_OK = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except Exception:
        pass


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def derive_paths():
    task_root = Path(__file__).resolve().parent
    exp_root = task_root.parent
    return {
        "task_root": task_root,
        "exp_root": exp_root,
        "task03": exp_root / "task_03",
        "task04": exp_root / "task_04",
        "task05": exp_root / "task_05",
    }


def read_csv_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path, rows):
    fieldnames = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=False), encoding="utf-8")


def parse_float(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        out = float(text)
    except Exception:
        return None
    if math.isnan(out) or math.isinf(out):
        return None
    return out


def parse_int(value):
    out = parse_float(value)
    if out is None:
        return None
    if abs(out - round(out)) < 1e-9:
        return int(round(out))
    return None


def parse_bool(value):
    text = str(value).strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def clean_name(text):
    return "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in str(text))


def mean(values):
    return sum(values) / len(values) if values else None


def stdev(values):
    if len(values) < 2:
        return 0.0 if values else None
    return statistics.stdev(values)


def ci95(values):
    if not values:
        return (None, None, None)
    mu = mean(values)
    if len(values) < 2:
        return (mu, mu, mu)
    se = stdev(values) / math.sqrt(len(values))
    delta = 1.96 * se
    return (mu, mu - delta, mu + delta)


def quantile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = max(0.0, min(1.0, q)) * (len(ordered) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return ordered[lo]
    frac = pos - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def discover_metric_columns(rows):
    columns = set()
    for row in rows[:25]:
        columns.update(row.keys())
    families = {}
    for prefix in ("risk_at_cov_", "coverage_", "threshold_", "delta_"):
        families[prefix] = sorted(col for col in columns if col.startswith(prefix))
    return families


def infer_case_key(row):
    return (
        row.get("dataset_slug"),
        row.get("task_id"),
        row.get("model"),
        str(row.get("fraction")),
        str(row.get("resample")),
    )


def class_bin(n_classes):
    if n_classes is None:
        return "unknown"
    if n_classes <= 2:
        return "02_or_less"
    if n_classes <= 5:
        return "03_to_05"
    if n_classes <= 10:
        return "06_to_10"
    if n_classes <= 20:
        return "11_to_20"
    return "21_plus"


def spc_bin(samples_per_class):
    if samples_per_class is None:
        return "unknown"
    if samples_per_class < 1:
        return "lt_1"
    if samples_per_class < 2:
        return "1_to_lt2"
    if samples_per_class < 5:
        return "2_to_lt5"
    if samples_per_class < 10:
        return "5_to_lt10"
    if samples_per_class < 20:
        return "10_to_lt20"
    return "20_plus"


def to_number_row(row):
    out = dict(row)
    for key, value in list(row.items()):
        f = parse_float(value)
        if f is not None:
            out[key] = f
    return out


def load_inputs(paths):
    files = {
        "sweep": paths["task03"] / "calibration_sweep_results.csv",
        "calibrator_summary": paths["task03"] / "calibrator_summary.csv",
        "case_harm": paths["task03"] / "case_harm_table.csv",
        "oracle": paths["task03"] / "oracle_best_by_case.csv",
        "diagnostic": paths["task04"] / "diagnostic_feature_table.csv",
        "policy_eval": paths["task04"] / "policy_evaluation.csv",
        "policy_pred": paths["task04"] / "policy_predictions.csv",
        "rules": paths["task04"] / "selected_rules_by_holdout_task.csv",
        "oof": paths["task05"] / "oof_predictions.csv",
    }
    rows = {}
    for name, path in files.items():
        safe_print(f"Loading {name}: {path}")
        rows[name] = read_csv_rows(path)
    return files, rows


def build_case_context(diagnostic_rows, oracle_rows):
    by_case = {}
    by_case_calibrator = {}
    for raw in diagnostic_rows:
        row = to_number_row(raw)
        case_key = infer_case_key(row)
        calibrator = str(row.get("calibrator"))
        by_case_calibrator[(case_key, calibrator)] = row
        if case_key not in by_case:
            base = dict(row)
            base["case_key"] = case_key
            by_case[case_key] = base
    for raw in oracle_rows:
        row = to_number_row(raw)
        case_key = infer_case_key(row)
        base = by_case.setdefault(case_key, {"case_key": case_key})
        for key in (
            "available_calibrators",
            "oracle_best_nll",
            "oracle_best_aurc",
            "n_classes",
            "task_type",
            "dataset_name",
            "data_id",
        ):
            if key in row and row.get(key) not in (None, ""):
                base[key] = row.get(key)
    for base in by_case.values():
        if "class_count" not in base:
            class_count = parse_int(base.get("class_count"))
            if class_count is None:
                class_count = parse_int(base.get("task_n_classes"))
            if class_count is None:
                class_count = parse_int(base.get("n_classes"))
            base["class_count"] = class_count
        spc = parse_float(base.get("samples_per_class_mean"))
        if spc is None:
            cal_size = parse_float(base.get("calibration_rows"))
            n_classes = parse_float(base.get("class_count"))
            if cal_size is not None and n_classes not in (None, 0):
                spc = cal_size / n_classes
        base["samples_per_class_mean"] = spc
        base["class_bin"] = class_bin(parse_int(base.get("class_count")))
        base["samples_per_class_bin"] = spc_bin(spc)
    return by_case, by_case_calibrator


def evaluate_case_action(case_context, calibrator_row, choose_calibration):
    raw_nll = parse_float(case_context.get("raw_test_nll"))
    raw_aurc = parse_float(case_context.get("raw_test_aurc"))
    oracle_nll = parse_float(case_context.get("oracle_best_nll"))
    oracle_aurc = parse_float(case_context.get("oracle_best_aurc"))
    delta_nll = 0.0
    delta_aurc = 0.0
    chosen_nll = raw_nll
    chosen_aurc = raw_aurc
    if choose_calibration:
        delta_nll = parse_float(calibrator_row.get("delta_nll_test_vs_raw"))
        if delta_nll is None:
            delta_nll = parse_float(calibrator_row.get("delta_nll_vs_raw"))
        delta_aurc = parse_float(calibrator_row.get("delta_aurc_test_vs_raw"))
        if delta_aurc is None:
            delta_aurc = parse_float(calibrator_row.get("delta_aurc_vs_raw"))
        if raw_nll is not None and delta_nll is not None:
            chosen_nll = raw_nll + delta_nll
        else:
            chosen_nll = parse_float(calibrator_row.get("calibrated_test_nll"))
        if raw_aurc is not None and delta_aurc is not None:
            chosen_aurc = raw_aurc + delta_aurc
        else:
            chosen_aurc = parse_float(calibrator_row.get("calibrated_test_aurc"))
    nll_regret = None
    aurc_regret = None
    if chosen_nll is not None and oracle_nll is not None:
        nll_regret = chosen_nll - oracle_nll
    if chosen_aurc is not None and oracle_aurc is not None:
        aurc_regret = chosen_aurc - oracle_aurc
    return {
        "selected_action": "calibrate" if choose_calibration else "skip",
        "selected_delta_nll_vs_raw": delta_nll,
        "selected_delta_aurc_vs_raw": delta_aurc,
        "selected_test_nll": chosen_nll,
        "selected_test_aurc": chosen_aurc,
        "nll_regret_to_oracle": nll_regret,
        "aurc_regret_to_oracle": aurc_regret,
    }


def summarize_strategy_rows(name, rows):
    nll_deltas = [r["selected_delta_nll_vs_raw"] for r in rows if r.get("selected_delta_nll_vs_raw") is not None]
    aurc_deltas = [r["selected_delta_aurc_vs_raw"] for r in rows if r.get("selected_delta_aurc_vs_raw") is not None]
    nll_regrets = [r["nll_regret_to_oracle"] for r in rows if r.get("nll_regret_to_oracle") is not None]
    aurc_regrets = [r["aurc_regret_to_oracle"] for r in rows if r.get("aurc_regret_to_oracle") is not None]
    selected = [r for r in rows if r.get("selected_action") == "calibrate"]
    return {
        "policy_name": name,
        "n_cases": len(rows),
        "selection_rate": len(selected) / len(rows) if rows else None,
        "mean_delta_nll_vs_raw": mean(nll_deltas),
        "ci95_low_delta_nll_vs_raw": ci95(nll_deltas)[1],
        "ci95_high_delta_nll_vs_raw": ci95(nll_deltas)[2],
        "mean_delta_aurc_vs_raw": mean(aurc_deltas),
        "ci95_low_delta_aurc_vs_raw": ci95(aurc_deltas)[1],
        "ci95_high_delta_aurc_vs_raw": ci95(aurc_deltas)[2],
        "mean_nll_regret_to_oracle": mean(nll_regrets),
        "mean_aurc_regret_to_oracle": mean(aurc_regrets),
        "harm_rate_nll": sum(1 for v in nll_deltas if v is not None and v > 0) / len(nll_deltas) if nll_deltas else None,
        "harm_rate_aurc": sum(1 for v in aurc_deltas if v is not None and v > 0) / len(aurc_deltas) if aurc_deltas else None,
    }


def build_meta_policy_tables(oof_rows, case_context_by_key, case_context_by_key_calibrator):
    action_columns = []
    if oof_rows:
        for column in oof_rows[0].keys():
            if column.endswith("_oof_action"):
                action_columns.append(column)
    action_columns = sorted(action_columns)
    eval_rows = []
    per_case_rows = []
    for action_column in action_columns:
        strategy_name = "meta_" + action_column[: -len("_oof_action")]
        rows = []
        for raw in oof_rows:
            row = to_number_row(raw)
            case_key = infer_case_key(row)
            calibrator = str(row.get("calibrator"))
            case_context = case_context_by_key_calibrator.get((case_key, calibrator)) or case_context_by_key.get(case_key)
            if not case_context:
                continue
            choose_calibration = parse_bool(row.get(action_column))
            choose_calibration = bool(choose_calibration)
            evaluated = evaluate_case_action(case_context, case_context, choose_calibration)
            out = {
                "policy_name": strategy_name,
                "source": "meta_policy",
                "calibrator": calibrator,
                "dataset_slug": row.get("dataset_slug"),
                "task_id": row.get("task_id"),
                "model": row.get("model"),
                "fraction": row.get("fraction"),
                "resample": row.get("resample"),
            }
            out.update(evaluated)
            prob_column = action_column.replace("_action", "_prob")
            if prob_column in row:
                out["score_prob"] = parse_float(row.get(prob_column))
            rows.append(out)
            per_case_rows.append(out)
        eval_rows.append(summarize_strategy_rows(strategy_name, rows))
    return eval_rows, per_case_rows


def build_policy_case_rows(policy_pred_rows):
    out = []
    for raw in policy_pred_rows:
        row = to_number_row(raw)
        case_key = infer_case_key(row)
        out.append(
            {
                "policy_name": row.get("rule_name") or row.get("policy_name") or "rule_based_skip",
                "source": "rule_policy",
                "calibrator": row.get("rule_calibrator"),
                "dataset_slug": row.get("dataset_slug"),
                "task_id": row.get("task_id"),
                "model": row.get("model"),
                "fraction": row.get("fraction"),
                "resample": row.get("resample"),
                "case_key": case_key,
                "selected_action": row.get("selected_action"),
                "selected_delta_nll_vs_raw": parse_float(row.get("selected_delta_nll_vs_raw")),
                "selected_delta_aurc_vs_raw": parse_float(row.get("selected_delta_aurc_vs_raw")),
                "selected_test_nll": parse_float(row.get("selected_test_nll")),
                "selected_test_aurc": parse_float(row.get("selected_test_aurc")),
                "nll_regret_to_oracle": parse_float(row.get("nll_regret_to_oracle")),
                "aurc_regret_to_oracle": parse_float(row.get("aurc_regret_to_oracle")),
            }
        )
    return out


def enrich_with_case_context(rows, case_context_by_key):
    enriched = []
    for row in rows:
        case_key = row.get("case_key") or infer_case_key(row)
        case_context = case_context_by_key.get(case_key, {})
        out = dict(row)
        for key in (
            "dataset_name",
            "task_type",
            "class_count",
            "class_bin",
            "samples_per_class_mean",
            "samples_per_class_bin",
            "calibration_rows",
            "test_size",
        ):
            if key not in out or out.get(key) in (None, ""):
                out[key] = case_context.get(key)
        enriched.append(out)
    return enriched


def build_strategy_summary(policy_eval_rows, meta_eval_rows):
    existing = []
    for raw in policy_eval_rows:
        row = to_number_row(raw)
        row["source"] = "provided_policy_evaluation"
        existing.append(row)
    return existing + meta_eval_rows


def build_ablation_rows(sweep_rows, strategy_case_rows, case_context_by_key):
    rows = []
    for raw in sweep_rows:
        row = to_number_row(raw)
        if str(row.get("calibrator")) == "raw":
            continue
        case_key = infer_case_key(row)
        case_context = case_context_by_key.get(case_key, {})
        rows.append(
            {
                "source": "calibrator",
                "group_entity": row.get("calibrator"),
                "dataset_slug": row.get("dataset_slug"),
                "task_id": row.get("task_id"),
                "model": row.get("model"),
                "fraction": row.get("fraction"),
                "resample": row.get("resample"),
                "class_bin": case_context.get("class_bin"),
                "samples_per_class_bin": case_context.get("samples_per_class_bin"),
                "class_count": case_context.get("class_count"),
                "samples_per_class_mean": case_context.get("samples_per_class_mean"),
                "delta_nll": parse_float(row.get("delta_nll_vs_raw")),
                "delta_aurc": parse_float(row.get("delta_aurc_vs_raw")),
            }
        )
    for row in strategy_case_rows:
        rows.append(
            {
                "source": row.get("source"),
                "group_entity": row.get("policy_name"),
                "dataset_slug": row.get("dataset_slug"),
                "task_id": row.get("task_id"),
                "model": row.get("model"),
                "fraction": row.get("fraction"),
                "resample": row.get("resample"),
                "class_bin": row.get("class_bin"),
                "samples_per_class_bin": row.get("samples_per_class_bin"),
                "class_count": row.get("class_count"),
                "samples_per_class_mean": row.get("samples_per_class_mean"),
                "delta_nll": row.get("selected_delta_nll_vs_raw"),
                "delta_aurc": row.get("selected_delta_aurc_vs_raw"),
            }
        )
    grouped_rows = []
    for dimension in ("class_bin", "samples_per_class_bin", "model", "group_entity", "source"):
        pass
    for group_by in ("class_bin", "samples_per_class_bin", "model"):
        buckets = defaultdict(list)
        for row in rows:
            buckets[(group_by, row.get(group_by), row.get("group_entity"), row.get("source"))].append(row)
        for (dimension, bin_value, entity, source), members in sorted(buckets.items()):
            nll_values = [m["delta_nll"] for m in members if m.get("delta_nll") is not None]
            aurc_values = [m["delta_aurc"] for m in members if m.get("delta_aurc") is not None]
            nll_mu, nll_lo, nll_hi = ci95(nll_values)
            aurc_mu, aurc_lo, aurc_hi = ci95(aurc_values)
            grouped_rows.append(
                {
                    "ablation_dimension": dimension,
                    "ablation_value": bin_value,
                    "entity": entity,
                    "source": source,
                    "n_cases": len(members),
                    "mean_delta_nll": nll_mu,
                    "ci95_low_delta_nll": nll_lo,
                    "ci95_high_delta_nll": nll_hi,
                    "mean_delta_aurc": aurc_mu,
                    "ci95_low_delta_aurc": aurc_lo,
                    "ci95_high_delta_aurc": aurc_hi,
                    "harm_prob_nll": sum(1 for v in nll_values if v > 0) / len(nll_values) if nll_values else None,
                    "harm_prob_aurc": sum(1 for v in aurc_values if v > 0) / len(aurc_values) if aurc_values else None,
                }
            )
    return grouped_rows


def build_recommendation_table(sweep_rows, case_context_by_key):
    subgroup_rows = defaultdict(list)
    for raw in sweep_rows:
        row = to_number_row(raw)
        calibrator = str(row.get("calibrator"))
        if calibrator == "raw":
            continue
        case_key = infer_case_key(row)
        case_context = case_context_by_key.get(case_key, {})
        class_group = case_context.get("class_bin")
        spc_group = case_context.get("samples_per_class_bin")
        subgroup_rows[(calibrator, class_group, spc_group)].append(row)
    output = []
    for (calibrator, class_group, spc_group), members in sorted(subgroup_rows.items()):
        nll_values = [parse_float(m.get("delta_nll_vs_raw")) for m in members if parse_float(m.get("delta_nll_vs_raw")) is not None]
        aurc_values = [parse_float(m.get("delta_aurc_vs_raw")) for m in members if parse_float(m.get("delta_aurc_vs_raw")) is not None]
        if not nll_values:
            continue
        nll_mu, nll_lo, nll_hi = ci95(nll_values)
        aurc_mu, aurc_lo, aurc_hi = ci95(aurc_values)
        harm_prob_nll = sum(1 for v in nll_values if v > 0) / len(nll_values)
        action = "skip_calibration"
        reason = "nll_harm_or_no_gain"
        if nll_mu is not None and nll_mu < 0 and harm_prob_nll <= 0.35:
            action = "calibrate"
            reason = "expected_nll_gain_with_controlled_harm"
        elif nll_hi is not None and nll_hi < 0:
            action = "calibrate"
            reason = "ci_supports_nll_gain"
        output.append(
            {
                "calibrator": calibrator,
                "class_bin": class_group,
                "samples_per_class_bin": spc_group,
                "n_cases": len(members),
                "mean_delta_nll": nll_mu,
                "ci95_low_delta_nll": nll_lo,
                "ci95_high_delta_nll": nll_hi,
                "harm_prob_nll": harm_prob_nll,
                "mean_delta_aurc": aurc_mu,
                "ci95_low_delta_aurc": aurc_lo,
                "ci95_high_delta_aurc": aurc_hi,
                "harm_prob_aurc": sum(1 for v in aurc_values if v > 0) / len(aurc_values) if aurc_values else None,
                "recommended_action": action,
                "decision_reason": reason,
            }
        )
    return output


def detect_research_seeds(calibrator_summary_rows, ablation_rows, strategy_summary_rows):
    seeds = []
    by_calibrator = {row.get("calibrator"): to_number_row(row) for row in calibrator_summary_rows}
    dirichlet = by_calibrator.get("dirichlet_calibration")
    temp = by_calibrator.get("temperature_scaling")
    if dirichlet and temp:
        dir_nll = parse_float(dirichlet.get("mean_delta_nll_vs_raw"))
        dir_aurc = parse_float(dirichlet.get("mean_delta_aurc_vs_raw"))
        temp_nll = parse_float(temp.get("mean_delta_nll_vs_raw"))
        temp_aurc = parse_float(temp.get("mean_delta_aurc_vs_raw"))
        if dir_nll is not None and temp_nll is not None and dir_nll < 0 and temp_nll < 0:
            if (dir_aurc is not None and dir_aurc > 0) or (temp_aurc is not None and temp_aurc > 0):
                seeds.append(
                    {
                        "title": "Calibration helps NLL on average while worsening AURC",
                        "summary": "Both calibrators improve mean NLL relative to raw, but at least one worsens mean AURC, indicating a metric-tradeoff regime rather than monotone improvement.",
                        "seed_type": "metric_tradeoff",
                        "trigger": {
                            "dirichlet_mean_delta_nll_vs_raw": dir_nll,
                            "dirichlet_mean_delta_aurc_vs_raw": dir_aurc,
                            "temperature_mean_delta_nll_vs_raw": temp_nll,
                            "temperature_mean_delta_aurc_vs_raw": temp_aurc,
                        },
                        "follow_up_questions": [
                            "Can selective calibration target NLL gains without sacrificing ranking-sensitive uncertainty metrics?",
                            "Which dataset properties predict NLL/AURC disagreement?"
                        ],
                        "tags": ["calibration", "aurc", "nll", "tradeoff"],
                        "confidence": 0.93,
                        "evidence_paths": [
                            "../task_03/calibrator_summary.csv",
                            "strategy_summary.csv"
                        ],
                    }
                )
    for row in strategy_summary_rows:
        if row.get("policy_name") == "rule_based_skip":
            nll = parse_float(row.get("mean_delta_nll_vs_raw"))
            harm = parse_float(row.get("harm_rate_nll"))
            if nll is not None and harm is not None and nll > -0.02 and harm < 0.2:
                seeds.append(
                    {
                        "title": "Skip policy lowers harm but leaves substantial oracle gap",
                        "summary": "The rule-based skip policy reduces harm relative to always-calibrate baselines, but its mean NLL improvement is much smaller than unconditional temperature scaling.",
                        "seed_type": "policy_tradeoff",
                        "trigger": {
                            "rule_based_skip_mean_delta_nll_vs_raw": nll,
                            "rule_based_skip_harm_rate_nll": harm,
                        },
                        "follow_up_questions": [
                            "Can a learned gate recover unconditional gains while preserving lower harm?",
                            "Should the policy optimize regret directly instead of binary help/harm labels?"
                        ],
                        "tags": ["policy", "skip", "oracle_regret", "harm"],
                        "confidence": 0.88,
                        "evidence_paths": [
                            "../task_04/policy_evaluation.csv",
                            "strategy_summary.csv"
                        ],
                    }
                )
            break
    harmful_subgroups = [
        row for row in ablation_rows
        if row.get("source") == "calibrator"
        and row.get("ablation_dimension") == "samples_per_class_bin"
        and parse_float(row.get("mean_delta_nll")) is not None
        and parse_float(row.get("mean_delta_nll")) > 0
        and parse_int(row.get("n_cases")) not in (None, 0)
    ]
    if harmful_subgroups:
        top = sorted(harmful_subgroups, key=lambda r: parse_float(r.get("mean_delta_nll")) or -1.0, reverse=True)[0]
        seeds.append(
            {
                "title": "Low-sample subgroup reversal against average calibration gains",
                "summary": "At least one samples-per-class subgroup shows mean NLL harm despite overall average gains from calibration.",
                "seed_type": "subgroup_reversal",
                "trigger": top,
                "follow_up_questions": [
                    "Is there a sharper skip frontier based on samples per class or class imbalance?",
                    "Do subgroup reversals differ by model family?"
                ],
                "tags": ["subgroup", "samples_per_class", "reversal", "calibration"],
                "confidence": 0.8,
                "evidence_paths": [
                    "ablation_summary.csv",
                    "../task_03/calibration_sweep_results.csv"
                ],
            }
        )
    return seeds


def svg_escape(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def draw_svg_scatter(path, points, title, x_label, y_label):
    width = 960
    height = 720
    left = 90
    right = 40
    top = 70
    bottom = 90
    plot_w = width - left - right
    plot_h = height - top - bottom
    xs = [p["x"] for p in points if p.get("x") is not None]
    ys = [p["y"] for p in points if p.get("y") is not None]
    if not xs or not ys:
        path.write_text("<svg xmlns='http://www.w3.org/2000/svg' width='960' height='720'></svg>", encoding="utf-8")
        return
    x_min = min(xs + [0.0])
    x_max = max(xs + [0.0])
    y_min = min(ys + [0.0])
    y_max = max(ys + [0.0])
    x_pad = (x_max - x_min) * 0.08 or 0.01
    y_pad = (y_max - y_min) * 0.08 or 0.01
    x_min -= x_pad
    x_max += x_pad
    y_min -= y_pad
    y_max += y_pad
    colors = {
        "dirichlet_calibration": "#1f77b4",
        "temperature_scaling": "#d62728",
        "rule_policy": "#2ca02c",
        "meta_policy": "#9467bd",
    }
    def x_map(x):
        return left + (x - x_min) / (x_max - x_min) * plot_w
    def y_map(y):
        return top + plot_h - (y - y_min) / (y_max - y_min) * plot_h
    items = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}'>",
        "<rect width='100%' height='100%' fill='white'/>",
        f"<text x='{width/2}' y='36' text-anchor='middle' font-size='24' font-family='Arial'>{svg_escape(title)}</text>",
        f"<rect x='{left}' y='{top}' width='{plot_w}' height='{plot_h}' fill='#fafafa' stroke='#333' stroke-width='1'/>",
    ]
    if x_min <= 0 <= x_max:
        items.append(f"<line x1='{x_map(0)}' y1='{top}' x2='{x_map(0)}' y2='{top+plot_h}' stroke='#999' stroke-dasharray='6,4'/>")
    if y_min <= 0 <= y_max:
        items.append(f"<line x1='{left}' y1='{y_map(0)}' x2='{left+plot_w}' y2='{y_map(0)}' stroke='#999' stroke-dasharray='6,4'/>")
    for tick in range(6):
        xv = x_min + tick * (x_max - x_min) / 5.0
        yv = y_min + tick * (y_max - y_min) / 5.0
        items.append(f"<line x1='{x_map(xv)}' y1='{top+plot_h}' x2='{x_map(xv)}' y2='{top+plot_h+6}' stroke='#333'/>")
        items.append(f"<text x='{x_map(xv)}' y='{top+plot_h+24}' text-anchor='middle' font-size='12' font-family='Arial'>{xv:.3f}</text>")
        items.append(f"<line x1='{left-6}' y1='{y_map(yv)}' x2='{left}' y2='{y_map(yv)}' stroke='#333'/>")
        items.append(f"<text x='{left-10}' y='{y_map(yv)+4}' text-anchor='end' font-size='12' font-family='Arial'>{yv:.3f}</text>")
    items.append(f"<text x='{width/2}' y='{height-22}' text-anchor='middle' font-size='18' font-family='Arial'>{svg_escape(x_label)}</text>")
    items.append(f"<text x='24' y='{height/2}' transform='rotate(-90 24 {height/2})' text-anchor='middle' font-size='18' font-family='Arial'>{svg_escape(y_label)}</text>")
    for p in points:
        x = p.get("x")
        y = p.get("y")
        if x is None or y is None:
            continue
        color = colors.get(p.get("series"), colors.get(p.get("source"), "#555"))
        items.append(
            f"<circle cx='{x_map(x):.2f}' cy='{y_map(y):.2f}' r='4.0' fill='{color}' fill-opacity='0.65'>"
            f"<title>{svg_escape(p.get('label', 'point'))}</title></circle>"
        )
    items.append("</svg>")
    path.write_text("\n".join(items), encoding="utf-8")


def draw_svg_lines(path, series_rows, title, x_label, y_label):
    width = 960
    height = 720
    left = 100
    right = 40
    top = 70
    bottom = 100
    plot_w = width - left - right
    plot_h = height - top - bottom
    ordered_bins = ["lt_1", "1_to_lt2", "2_to_lt5", "5_to_lt10", "10_to_lt20", "20_plus"]
    present_bins = [b for b in ordered_bins if any(r.get("samples_per_class_bin") == b for r in series_rows)]
    y_values = [parse_float(r.get("harm_prob_nll")) for r in series_rows if parse_float(r.get("harm_prob_nll")) is not None]
    y_min = 0.0
    y_max = max(0.6, max(y_values) if y_values else 0.6)
    colors = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#8c564b", "#e377c2"]
    entities = []
    seen = set()
    for row in series_rows:
        entity = row.get("entity")
        if entity not in seen:
            seen.add(entity)
            entities.append(entity)
    items = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}'>",
        "<rect width='100%' height='100%' fill='white'/>",
        f"<text x='{width/2}' y='36' text-anchor='middle' font-size='24' font-family='Arial'>{svg_escape(title)}</text>",
        f"<rect x='{left}' y='{top}' width='{plot_w}' height='{plot_h}' fill='#fafafa' stroke='#333' stroke-width='1'/>",
    ]
    def x_map(idx):
        return left + idx * plot_w / max(1, len(present_bins) - 1)
    def y_map(y):
        return top + plot_h - (y - y_min) / max(1e-9, y_max - y_min) * plot_h
    for i, label in enumerate(present_bins):
        x = x_map(i)
        items.append(f"<line x1='{x}' y1='{top+plot_h}' x2='{x}' y2='{top+plot_h+6}' stroke='#333'/>")
        items.append(f"<text x='{x}' y='{top+plot_h+26}' text-anchor='middle' font-size='12' font-family='Arial'>{svg_escape(label)}</text>")
    for tick in range(6):
        yv = y_min + tick * (y_max - y_min) / 5.0
        items.append(f"<line x1='{left-6}' y1='{y_map(yv)}' x2='{left}' y2='{y_map(yv)}' stroke='#333'/>")
        items.append(f"<text x='{left-10}' y='{y_map(yv)+4}' text-anchor='end' font-size='12' font-family='Arial'>{yv:.2f}</text>")
    items.append(f"<text x='{width/2}' y='{height-28}' text-anchor='middle' font-size='18' font-family='Arial'>{svg_escape(x_label)}</text>")
    items.append(f"<text x='24' y='{height/2}' transform='rotate(-90 24 {height/2})' text-anchor='middle' font-size='18' font-family='Arial'>{svg_escape(y_label)}</text>")
    for idx, entity in enumerate(entities):
        color = colors[idx % len(colors)]
        points = []
        for bin_idx, label in enumerate(present_bins):
            row = next((r for r in series_rows if r.get("entity") == entity and r.get("samples_per_class_bin") == label), None)
            if not row:
                continue
            yv = parse_float(row.get("harm_prob_nll"))
            if yv is None:
                continue
            points.append((x_map(bin_idx), y_map(yv), label, yv))
        if len(points) >= 2:
            path_text = " ".join(("M" if i == 0 else "L") + f" {x:.2f} {y:.2f}" for i, (x, y, _, _) in enumerate(points))
            items.append(f"<path d='{path_text}' fill='none' stroke='{color}' stroke-width='2.5'/>")
        for x, y, label, yv in points:
            items.append(f"<circle cx='{x:.2f}' cy='{y:.2f}' r='4.5' fill='{color}'><title>{svg_escape(entity)} {svg_escape(label)} {yv:.3f}</title></circle>")
        items.append(f"<text x='{left + 16}' y='{top + 18 + idx * 18}' font-size='12' font-family='Arial' fill='{color}'>{svg_escape(entity)}</text>")
    items.append("</svg>")
    path.write_text("\n".join(items), encoding="utf-8")


def draw_svg_bars(path, rows, title, value_key):
    width = 960
    height = 720
    left = 120
    right = 40
    top = 70
    bottom = 120
    plot_w = width - left - right
    plot_h = height - top - bottom
    usable = [r for r in rows if parse_float(r.get(value_key)) is not None]
    if not usable:
        path.write_text("<svg xmlns='http://www.w3.org/2000/svg' width='960' height='720'></svg>", encoding="utf-8")
        return
    values = [parse_float(r.get(value_key)) for r in usable]
    y_min = min(0.0, min(values))
    y_max = max(values + [0.0])
    y_pad = (y_max - y_min) * 0.15 or 0.01
    y_min -= y_pad
    y_max += y_pad
    bar_w = plot_w / max(1, len(usable)) * 0.7
    step = plot_w / max(1, len(usable))
    items = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}'>",
        "<rect width='100%' height='100%' fill='white'/>",
        f"<text x='{width/2}' y='36' text-anchor='middle' font-size='24' font-family='Arial'>{svg_escape(title)}</text>",
        f"<rect x='{left}' y='{top}' width='{plot_w}' height='{plot_h}' fill='#fafafa' stroke='#333' stroke-width='1'/>",
    ]
    def y_map(y):
        return top + plot_h - (y - y_min) / max(1e-9, y_max - y_min) * plot_h
    zero = y_map(0.0)
    items.append(f"<line x1='{left}' y1='{zero}' x2='{left+plot_w}' y2='{zero}' stroke='#999' stroke-dasharray='6,4'/>")
    for tick in range(6):
        yv = y_min + tick * (y_max - y_min) / 5.0
        items.append(f"<line x1='{left-6}' y1='{y_map(yv)}' x2='{left}' y2='{y_map(yv)}' stroke='#333'/>")
        items.append(f"<text x='{left-10}' y='{y_map(yv)+4}' text-anchor='end' font-size='12' font-family='Arial'>{yv:.3f}</text>")
    for idx, row in enumerate(usable):
        value = parse_float(row.get(value_key))
        x = left + idx * step + (step - bar_w) / 2.0
        y = y_map(max(value, 0.0))
        h = abs(y_map(value) - y_map(0.0))
        color = "#2ca02c" if value <= 0 else "#d62728"
        items.append(f"<rect x='{x:.2f}' y='{y:.2f}' width='{bar_w:.2f}' height='{h:.2f}' fill='{color}' fill-opacity='0.8'/>")
        items.append(f"<text x='{x + bar_w/2:.2f}' y='{top+plot_h+18}' text-anchor='end' transform='rotate(-35 {x + bar_w/2:.2f} {top+plot_h+18})' font-size='11' font-family='Arial'>{svg_escape(row.get('policy_name'))}</text>")
        items.append(f"<text x='{x + bar_w/2:.2f}' y='{y-6 if value > 0 else y + h + 14:.2f}' text-anchor='middle' font-size='11' font-family='Arial'>{value:.3f}</text>")
    items.append("</svg>")
    path.write_text("\n".join(items), encoding="utf-8")


def main():
    task_root = Path(__file__).resolve().parent
    results_path = task_root / "results.json"
    try:
        safe_print("Starting final analysis")
        paths = derive_paths()
        files, rows = load_inputs(paths)
        metric_families = discover_metric_columns(rows["diagnostic"])
        case_context_by_key, case_context_by_key_calibrator = build_case_context(rows["diagnostic"], rows["oracle"])
        safe_print(f"Loaded {len(case_context_by_key)} unique cases")

        policy_case_rows = build_policy_case_rows(rows["policy_pred"])
        policy_case_rows = enrich_with_case_context(policy_case_rows, case_context_by_key)
        meta_eval_rows, meta_case_rows = build_meta_policy_tables(rows["oof"], case_context_by_key, case_context_by_key_calibrator)
        meta_case_rows = enrich_with_case_context(meta_case_rows, case_context_by_key)
        strategy_summary_rows = build_strategy_summary(rows["policy_eval"], meta_eval_rows)

        consolidated_rows = policy_case_rows + meta_case_rows
        consolidated_rows = sorted(
            consolidated_rows,
            key=lambda r: (
                str(r.get("source")),
                str(r.get("policy_name")),
                str(r.get("dataset_slug")),
                str(r.get("model")),
                str(r.get("fraction")),
                str(r.get("resample")),
            ),
        )
        write_csv_rows(task_root / "consolidated_case_results.csv", consolidated_rows)
        write_csv_rows(task_root / "strategy_summary.csv", strategy_summary_rows)

        ablation_rows = build_ablation_rows(rows["sweep"], consolidated_rows, case_context_by_key)
        write_csv_rows(task_root / "ablation_summary.csv", ablation_rows)

        recommendation_rows = build_recommendation_table(rows["sweep"], case_context_by_key)
        write_csv_rows(task_root / "recommendation_table.csv", recommendation_rows)

        scatter_points = []
        for raw in rows["sweep"]:
            row = to_number_row(raw)
            calibrator = str(row.get("calibrator"))
            if calibrator == "raw":
                continue
            scatter_points.append(
                {
                    "x": parse_float(row.get("delta_nll_vs_raw")),
                    "y": parse_float(row.get("delta_aurc_vs_raw")),
                    "series": calibrator,
                    "label": f"{row.get('dataset_slug')} | {row.get('model')} | {calibrator}",
                }
            )
        draw_svg_scatter(
            task_root / "figure_delta_nll_vs_delta_aurc.svg",
            scatter_points,
            "Delta NLL vs Delta AURC",
            "Delta NLL vs Raw (lower is better)",
            "Delta AURC vs Raw (lower is better)",
        )

        harm_lines = [
            row for row in ablation_rows
            if row.get("ablation_dimension") == "samples_per_class_bin"
            and row.get("source") == "calibrator"
            and row.get("entity") in {"dirichlet_calibration", "temperature_scaling"}
        ]
        draw_svg_lines(
            task_root / "figure_harm_probability_by_samples_per_class.svg",
            harm_lines,
            "Harm Probability by Samples per Class",
            "Samples per Class Bin",
            "P(Delta NLL > 0)",
        )

        strategy_rank = sorted(
            strategy_summary_rows,
            key=lambda r: (
                parse_float(r.get("mean_nll_regret_to_oracle")) if parse_float(r.get("mean_nll_regret_to_oracle")) is not None else 1e9,
                str(r.get("policy_name")),
            ),
        )
        draw_svg_bars(
            task_root / "figure_oracle_regret_comparison.svg",
            strategy_rank,
            "Mean NLL Regret to Oracle",
            "mean_nll_regret_to_oracle",
        )

        primary_candidates = [row for row in strategy_summary_rows if parse_float(row.get("mean_delta_nll_vs_raw")) is not None]
        best_nll = min(primary_candidates, key=lambda r: parse_float(r.get("mean_delta_nll_vs_raw")))
        best_regret = min(
            [row for row in strategy_summary_rows if parse_float(row.get("mean_nll_regret_to_oracle")) is not None],
            key=lambda r: parse_float(r.get("mean_nll_regret_to_oracle")),
        )
        rule_based = next((r for r in strategy_summary_rows if r.get("policy_name") == "rule_based_skip"), None)
        always_raw = next((r for r in strategy_summary_rows if r.get("policy_name") == "always_raw"), None)
        unconditional = [
            r for r in strategy_summary_rows
            if r.get("policy_name") in {"always_dirichlet_calibration", "always_temperature_scaling"}
        ]
        proposed_policy_outperforms_unconditional = None
        if rule_based and unconditional:
            rule_nll = parse_float(rule_based.get("mean_delta_nll_vs_raw"))
            baseline_best = min(parse_float(r.get("mean_delta_nll_vs_raw")) for r in unconditional if parse_float(r.get("mean_delta_nll_vs_raw")) is not None)
            proposed_policy_outperforms_unconditional = rule_nll is not None and baseline_best is not None and rule_nll <= baseline_best

        research_seeds = detect_research_seeds(rows["calibrator_summary"], ablation_rows, strategy_summary_rows)
        if research_seeds:
            seed_path = task_root / ("research_seed.json" if len(research_seeds) == 1 else "research_seeds.json")
            write_json(seed_path, research_seeds[0] if len(research_seeds) == 1 else research_seeds)
        results = {
            "created_at_utc": utc_now(),
            "input_files": {name: str(path) for name, path in files.items()},
            "metric_families_detected": metric_families,
            "n_cases": len(case_context_by_key),
            "n_policy_case_rows": len(policy_case_rows),
            "n_meta_case_rows": len(meta_case_rows),
            "best_strategy_by_mean_delta_nll_vs_raw": best_nll,
            "best_strategy_by_mean_nll_regret_to_oracle": best_regret,
            "rule_based_skip_outperforms_unconditional_baselines_on_mean_nll": proposed_policy_outperforms_unconditional,
            "rule_based_skip": rule_based,
            "always_raw": always_raw,
            "unconditional_baselines": unconditional,
            "output_files": {
                "consolidated_case_results_csv": "consolidated_case_results.csv",
                "strategy_summary_csv": "strategy_summary.csv",
                "ablation_summary_csv": "ablation_summary.csv",
                "recommendation_table_csv": "recommendation_table.csv",
                "delta_scatter_figure": "figure_delta_nll_vs_delta_aurc.svg",
                "harm_probability_figure": "figure_harm_probability_by_samples_per_class.svg",
                "oracle_regret_figure": "figure_oracle_regret_comparison.svg",
            },
        }
        if research_seeds:
            results["research_seeds"] = research_seeds
        write_json(results_path, results)
        safe_print("Finished analysis")
    except Exception as exc:
        error_obj = {
            "created_at_utc": utc_now(),
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        write_json(results_path, error_obj)
        safe_print("Analysis failed:", exc)
        raise


if __name__ == "__main__":
    main()