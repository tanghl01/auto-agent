from __future__ import annotations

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
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from fractions import Fraction
from math import comb
from pathlib import Path
from time import perf_counter
from typing import Any


N_MIN = 0
N_MAX = 60
TARGET_M = 1
TARGET_EXPONENT = 2 * TARGET_M + 1
NEIGHBOR_LOWER_M = 0
NEIGHBOR_LOWER_EXPONENT = 2 * NEIGHBOR_LOWER_M + 1
NEIGHBOR_UPPER_M = 2
NEIGHBOR_UPPER_EXPONENT = 2 * NEIGHBOR_UPPER_M + 1

OEIS_SNAPSHOT_DATE = "2026-07-22"
OEIS_GIT_BLOB_SHA = "ec81fd66f2e09a99d04b74e46f859f6c61b371f4"
OEIS_SOURCE_URL = (
    "https://github.com/oeis/oeisdata/blob/main/seq/A357/A357513.seq"
)
PUBLISHED_A357513_VALUES = {
    0: 0,
    1: 4,
    2: 81,
    3: 14651,
    4: 956875,
    5: 1335793103,
    6: 697621869,
    7: 3929170277787,
    8: 573290332967211,
    9: 8235727724024089939,
    10: 172296487023049395523,
    11: 5032311952710217004416313,
    12: 114828404520381550476341513,
    13: 5947240175728534283432460589661,
    14: 144126887537331651710781931325261,
}


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    stream = kwargs.get("file") or sys.stdout
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        try:
            replacement = open(os.devnull, "w", encoding="utf-8")
            if stream is sys.stdout:
                sys.stdout = replacement
            elif stream is sys.stderr:
                sys.stderr = replacement
            else:
                replacement.close()
        except OSError:
            pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def fraction_text(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "sha256": sha256_bytes(data),
        "bytes": len(data),
    }


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
            temporary_name = handle.name
        os.replace(temporary_name, path)
    except Exception:
        if temporary_name is not None:
            try:
                Path(temporary_name).unlink(missing_ok=True)
            except OSError:
                pass
        raise


def write_json(path: Path, payload: Any) -> None:
    text = json.dumps(
        payload,
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
    )
    atomic_write_text(path, text + "\n")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="raise")
    writer.writeheader()
    writer.writerows(rows)
    atomic_write_text(path, buffer.getvalue())


def find_project_root(script_path: Path) -> Path:
    candidates = [script_path.parent, *script_path.parents]
    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if (
            (resolved / "writing" / "paper" / "main.tex").is_file()
            and (resolved / "result_bundle").is_dir()
            and (resolved / "exp").is_dir()
        ):
            return resolved
    raise FileNotFoundError(
        "Could not derive the project root from run.py: expected an ancestor "
        "containing writing/paper/main.tex, result_bundle, and exp."
    )


def load_json_object(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise TypeError(f"Expected a JSON object in {path}, got {type(value).__name__}.")
    schema = {
        "top_level_type": "object",
        "top_level_keys": sorted(str(key) for key in value),
    }
    return value, schema


def find_task_plan(project_root: Path, script_dir: Path) -> Path:
    plan_paths = sorted((project_root / "exp").glob("*task_plan.json"))
    if not plan_paths:
        raise FileNotFoundError("No experiment task plan was found under project_root/exp.")

    run_match = re.match(r"(revrun_\d{8}_\d{6})_", script_dir.name)
    if run_match:
        matching = [
            path for path in plan_paths if path.name.startswith(run_match.group(1) + "_")
        ]
        if len(matching) == 1:
            return matching[0]
        if len(matching) > 1:
            plan_paths = matching

    compatible: list[Path] = []
    for path in plan_paths:
        try:
            payload, _ = load_json_object(path)
        except (OSError, TypeError, ValueError):
            continue
        tasks = payload.get("tasks")
        if not isinstance(tasks, list):
            continue
        if any(
            isinstance(task, dict)
            and task.get("id") == "task_01"
            and task.get("name") == "Exact reproduction and controls"
            for task in tasks
        ):
            compatible.append(path)
    if len(compatible) == 1:
        return compatible[0]
    if not compatible:
        raise FileNotFoundError(
            "No task plan with task_01 named 'Exact reproduction and controls' "
            "was found."
        )
    raise RuntimeError(
        "Multiple compatible task plans were found and the current run name did "
        "not identify one uniquely: " + ", ".join(str(path) for path in compatible)
    )


def inspect_task_plan(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    payload, schema = load_json_object(path)
    tasks_value = payload.get("tasks")
    if not isinstance(tasks_value, list):
        raise TypeError(f"{path} has no list-valued 'tasks' field.")

    task_objects = [task for task in tasks_value if isinstance(task, dict)]
    selected = next(
        (
            task
            for task in task_objects
            if task.get("id") == "task_01"
            and task.get("name") == "Exact reproduction and controls"
        ),
        None,
    )
    if selected is None:
        raise ValueError(f"{path} does not contain the required task_01 definition.")

    schema.update(
        {
            "tasks_field_type": "array",
            "task_count": len(tasks_value),
            "object_task_count": len(task_objects),
            "selected_task_keys": sorted(str(key) for key in selected),
        }
    )
    return selected, schema


def parse_lean_published_tests(text: str) -> dict[int, int]:
    pattern = re.compile(
        r"\btheorem\s+[A-Za-z0-9_']+\s*:\s*a\s+(\d+)\s*=\s*(\d+)\s*:="
    )
    values: dict[int, int] = {}
    for n_text, value_text in pattern.findall(text):
        n = int(n_text)
        value = int(value_text)
        previous = values.get(n)
        if previous is not None and previous != value:
            raise ValueError(
                f"Conflicting local Lean baseline values for n={n}: "
                f"{previous} and {value}."
            )
        values[n] = value
    if not values:
        raise ValueError("No concrete A357513 test values were found in the Lean source.")
    return values


def inspect_sources(
    project_root: Path,
    task_plan_path: Path,
    script_path: Path,
) -> dict[str, Any]:
    source_paths = {
        "manuscript_main": project_root / "writing" / "paper" / "main.tex",
        "manuscript_introduction": (
            project_root / "writing" / "paper" / "sections" / "introduction.tex"
        ),
        "manuscript_statement": (
            project_root / "writing" / "paper" / "sections" / "statement.tex"
        ),
        "manuscript_formal_verification": (
            project_root
            / "writing"
            / "paper"
            / "sections"
            / "formal_verification.tex"
        ),
        "formal_conjectures_source": (
            project_root
            / "result_bundle"
            / "artifacts"
            / "FormalConjectures_OEIS_357513.lean"
        ),
        "experiment_task_plan": task_plan_path,
        "implementation": script_path,
    }
    missing = [str(path) for path in source_paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError("Missing required input files: " + ", ".join(missing))

    introduction = source_paths["manuscript_introduction"].read_text(encoding="utf-8")
    statement = source_paths["manuscript_statement"].read_text(encoding="utf-8")
    formal_section = source_paths["manuscript_formal_verification"].read_text(
        encoding="utf-8"
    )
    lean_text = source_paths["formal_conjectures_source"].read_text(encoding="utf-8")
    compact_manuscript = re.sub(
        r"\s+", "", introduction + "\n" + statement + "\n" + formal_section
    )
    compact_lean = re.sub(r"\s+", "", lean_text)

    required_manuscript_tokens = {
        "support_1_to_n": r"\sum_{k=1}^{n}",
        "classical_apery_kernel": r"\binom{n}{k}^2\binom{n+k}{k}^2",
        "oeis_weight_k_cubed": r"k^3",
        "general_weight_mapping": r"k^{2m+1}",
        "empty_sequence_value": r"a(0)=0",
    }
    manuscript_checks = {
        name: token in compact_manuscript
        for name, token in required_manuscript_tokens.items()
    }
    failed_manuscript_checks = [
        name for name, passed in manuscript_checks.items() if not passed
    ]
    if failed_manuscript_checks:
        raise ValueError(
            "The manuscript no longer matches the expected A357513 convention; "
            "failed checks: " + ", ".join(failed_manuscript_checks)
        )

    lean_checks = {
        "support_finset_Icc_1_n": "Finset.Icc1n" in compact_lean,
        "oeis_weight_exponent_3": "/k^3" in compact_lean,
        "general_weight_exponent_2m_plus_1": "/k^(2*m+1)" in compact_lean,
        "absolute_reduced_numerator": ".num.natAbs" in compact_lean,
    }
    failed_lean_checks = [name for name, passed in lean_checks.items() if not passed]
    if failed_lean_checks:
        raise ValueError(
            "The local FormalConjectures source no longer matches the expected "
            "A357513 convention; failed checks: " + ", ".join(failed_lean_checks)
        )

    local_lean_values = parse_lean_published_tests(lean_text)
    local_conflicts = {
        str(n): {
            "local_value": value,
            "embedded_published_value": PUBLISHED_A357513_VALUES.get(n),
        }
        for n, value in local_lean_values.items()
        if PUBLISHED_A357513_VALUES.get(n) != value
    }
    if local_conflicts:
        raise ValueError(
            "Local FormalConjectures values conflict with the embedded published "
            f"snapshot: {json.dumps(local_conflicts, sort_keys=True)}"
        )

    selected_task, task_plan_schema = inspect_task_plan(task_plan_path)
    input_files: dict[str, Any] = {}
    for role, path in source_paths.items():
        try:
            display_path = path.relative_to(project_root).as_posix()
        except ValueError:
            display_path = str(path)
        input_files[role] = {
            "path": display_path,
            **hash_file(path),
        }

    manuscript_tex = "\n".join(
        path.read_text(encoding="utf-8")
        for role, path in source_paths.items()
        if role.startswith("manuscript_")
    )
    closed_form_present = bool(
        re.search(r"\bclosed[\s-]*form\b", manuscript_tex, flags=re.IGNORECASE)
    )

    embedded_payload = {
        "sequence": "A357513",
        "snapshot_date": OEIS_SNAPSHOT_DATE,
        "git_blob_sha": OEIS_GIT_BLOB_SHA,
        "values": PUBLISHED_A357513_VALUES,
    }
    embedded_bytes = json.dumps(
        embedded_payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")

    return {
        "input_files": input_files,
        "manuscript_checks": manuscript_checks,
        "lean_checks": lean_checks,
        "local_lean_values": local_lean_values,
        "task_plan_schema": task_plan_schema,
        "selected_task": {
            "id": selected_task.get("id"),
            "name": selected_task.get("name"),
            "type": selected_task.get("type"),
            "input_count": (
                len(selected_task.get("inputs"))
                if isinstance(selected_task.get("inputs"), list)
                else None
            ),
            "output_count": (
                len(selected_task.get("outputs"))
                if isinstance(selected_task.get("outputs"), list)
                else None
            ),
        },
        "separate_closed_form_present": closed_form_present,
        "embedded_published_values": {
            "source": OEIS_SOURCE_URL,
            "snapshot_date": OEIS_SNAPSHOT_DATE,
            "git_blob_sha": OEIS_GIT_BLOB_SHA,
            "value_count": len(PUBLISHED_A357513_VALUES),
            "n_min": min(PUBLISHED_A357513_VALUES),
            "n_max": max(PUBLISHED_A357513_VALUES),
            "canonical_sha256": sha256_bytes(embedded_bytes),
            "canonical_bytes": len(embedded_bytes),
        },
    }


def apery_kernel(n: int, k: int) -> int:
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"Kernel domain requires n >= 0 and 0 <= k <= n; got {n=}, {k=}.")
    return comb(n, k) ** 2 * comb(n + k, k) ** 2


def direct_weighted_sum(n: int, exponent: int) -> Fraction:
    if n < 0:
        raise ValueError(f"n must be nonnegative, got {n}.")
    if exponent < 0:
        raise ValueError(f"weight exponent must be nonnegative, got {exponent}.")
    return sum(
        (
            Fraction(apery_kernel(n, k), k**exponent)
            for k in range(1, n + 1)
        ),
        Fraction(0, 1),
    )


def kernel_terms_by_ratio(n: int) -> list[tuple[int, int]]:
    if n < 0:
        raise ValueError(f"n must be nonnegative, got {n}.")
    if n == 0:
        return []

    k = 1
    kernel = n**2 * (n + 1) ** 2
    terms = [(k, kernel)]
    while k < n:
        numerator = kernel * (n - k) ** 2 * (n + k + 1) ** 2
        denominator = (k + 1) ** 4
        next_kernel, remainder = divmod(numerator, denominator)
        if remainder != 0:
            raise ArithmeticError(
                f"Nonintegral kernel recurrence at n={n}, k={k}: "
                f"remainder {remainder}."
            )
        k += 1
        kernel = next_kernel
        terms.append((k, kernel))
    return terms


def ratio_weighted_sum(terms: list[tuple[int, int]], exponent: int) -> Fraction:
    if exponent < 0:
        raise ValueError(f"weight exponent must be nonnegative, got {exponent}.")
    return sum(
        (Fraction(kernel, k**exponent) for k, kernel in terms),
        Fraction(0, 1),
    )


def evaluate_rows() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    direct_seconds = 0.0
    formula_and_control_seconds = 0.0
    kernel_term_checks = 0
    kernel_term_mismatches: list[dict[str, Any]] = []

    formula_mismatches: list[dict[str, Any]] = []
    published_mismatches: list[dict[str, Any]] = []
    local_lean_mismatches: list[dict[str, Any]] = []
    formula_zero_residual_count = 0
    value_zero_residual_count = 0
    published_reproduction_count = 0
    local_lean_reproduction_count = 0
    control_difference_counts = {
        "unweighted_same_support": 0,
        "classical_apery_including_k0": 0,
        "neighbor_m0_k_inverse_1": 0,
        "neighbor_m2_k_inverse_5": 0,
    }
    rows_with_any_control_difference = 0

    for n in range(N_MIN, N_MAX + 1):
        direct_start = perf_counter()
        direct_sum = direct_weighted_sum(n, TARGET_EXPONENT)
        direct_seconds += perf_counter() - direct_start

        formula_start = perf_counter()
        terms = kernel_terms_by_ratio(n)
        for k, ratio_kernel in terms:
            kernel_term_checks += 1
            binomial_kernel = apery_kernel(n, k)
            if ratio_kernel != binomial_kernel:
                kernel_term_mismatches.append(
                    {
                        "n": n,
                        "k": k,
                        "ratio_kernel": str(ratio_kernel),
                        "binomial_kernel": str(binomial_kernel),
                    }
                )

        claimed_formula_sum = ratio_weighted_sum(terms, TARGET_EXPONENT)
        unweighted_same_support = sum(
            (kernel for _, kernel in terms),
            start=0,
        )
        classical_apery = unweighted_same_support + 1
        neighbor_lower = ratio_weighted_sum(terms, NEIGHBOR_LOWER_EXPONENT)
        neighbor_upper = ratio_weighted_sum(terms, NEIGHBOR_UPPER_EXPONENT)
        formula_and_control_seconds += perf_counter() - formula_start

        exact_residual = direct_sum - claimed_formula_sum
        direct_value = abs(direct_sum.numerator)
        claimed_value = abs(claimed_formula_sum.numerator)
        value_residual = Fraction(direct_value - claimed_value, 1)
        if exact_residual == 0:
            formula_zero_residual_count += 1
        else:
            formula_mismatches.append(
                {
                    "n": n,
                    "direct_exact_sum": fraction_text(direct_sum),
                    "claimed_formula_exact_sum": fraction_text(claimed_formula_sum),
                    "exact_residual": fraction_text(exact_residual),
                }
            )
        if value_residual == 0:
            value_zero_residual_count += 1

        published_value = PUBLISHED_A357513_VALUES.get(n)
        published_sources: list[str] = []
        if published_value is not None:
            published_sources.append(f"OEIS_A357513_snapshot_{OEIS_SNAPSHOT_DATE}")
            published_residual = Fraction(direct_value - published_value, 1)
            published_match: bool | str = published_residual == 0
            if published_match:
                published_reproduction_count += 1
            else:
                published_mismatches.append(
                    {
                        "n": n,
                        "computed_value": str(direct_value),
                        "published_value": str(published_value),
                        "residual": fraction_text(published_residual),
                    }
                )
        else:
            published_residual = None
            published_match = ""

        lower_difference = direct_sum - neighbor_lower
        upper_difference = direct_sum - neighbor_upper
        same_support_difference = direct_sum - Fraction(unweighted_same_support, 1)
        classical_difference = direct_sum - Fraction(classical_apery, 1)
        control_differences = {
            "unweighted_same_support": same_support_difference,
            "classical_apery_including_k0": classical_difference,
            "neighbor_m0_k_inverse_1": lower_difference,
            "neighbor_m2_k_inverse_5": upper_difference,
        }
        for name, difference in control_differences.items():
            if difference != 0:
                control_difference_counts[name] += 1
        any_control_differs = any(
            difference != 0 for difference in control_differences.values()
        )
        if any_control_differs:
            rows_with_any_control_difference += 1

        rows.append(
            {
                "n": n,
                "support_start": 1,
                "support_end": n,
                "support_size": n,
                "target_m": TARGET_M,
                "target_weight_exponent": TARGET_EXPONENT,
                "direct_exact_sum": fraction_text(direct_sum),
                "direct_numerator": str(direct_sum.numerator),
                "direct_denominator": str(direct_sum.denominator),
                "direct_sequence_value": str(direct_value),
                "claimed_formula_exact_sum": fraction_text(claimed_formula_sum),
                "claimed_value": str(claimed_value),
                "claimed_denominator": str(claimed_formula_sum.denominator),
                "exact_residual": fraction_text(exact_residual),
                "exact_residual_numerator": str(exact_residual.numerator),
                "exact_residual_denominator": str(exact_residual.denominator),
                "value_residual": fraction_text(value_residual),
                "published_value": (
                    str(published_value) if published_value is not None else ""
                ),
                "published_sources": ";".join(published_sources),
                "published_exact_residual": (
                    fraction_text(published_residual)
                    if published_residual is not None
                    else ""
                ),
                "published_match": published_match,
                "control_unweighted_same_support": str(unweighted_same_support),
                "control_classical_apery_including_k0": str(classical_apery),
                "control_neighbor_m0_exact_sum": fraction_text(neighbor_lower),
                "control_neighbor_m0_numerator": str(neighbor_lower.numerator),
                "control_neighbor_m0_denominator": str(neighbor_lower.denominator),
                "control_neighbor_m2_exact_sum": fraction_text(neighbor_upper),
                "control_neighbor_m2_numerator": str(neighbor_upper.numerator),
                "control_neighbor_m2_denominator": str(neighbor_upper.denominator),
                "target_minus_unweighted_same_support": fraction_text(
                    same_support_difference
                ),
                "target_minus_classical_apery": fraction_text(classical_difference),
                "target_minus_neighbor_m0": fraction_text(lower_difference),
                "target_minus_neighbor_m2": fraction_text(upper_difference),
                "any_control_differs": any_control_differs,
            }
        )

    return rows, {
        "direct_sum_seconds": direct_seconds,
        "formula_and_controls_seconds": formula_and_control_seconds,
        "kernel_term_checks": kernel_term_checks,
        "kernel_term_mismatches": kernel_term_mismatches,
        "formula_mismatches": formula_mismatches,
        "published_mismatches": published_mismatches,
        "local_lean_mismatches": local_lean_mismatches,
        "formula_zero_residual_count": formula_zero_residual_count,
        "value_zero_residual_count": value_zero_residual_count,
        "published_reproduction_count": published_reproduction_count,
        "local_lean_reproduction_count": local_lean_reproduction_count,
        "control_difference_counts": control_difference_counts,
        "rows_with_any_control_difference": rows_with_any_control_difference,
    }


def attach_local_lean_results(
    rows: list[dict[str, Any]],
    evaluation: dict[str, Any],
    local_lean_values: dict[int, int],
) -> None:
    by_n = {int(row["n"]): row for row in rows}
    mismatches: list[dict[str, Any]] = []
    reproduced = 0
    for n, expected in sorted(local_lean_values.items()):
        row = by_n.get(n)
        if row is None:
            mismatches.append(
                {"n": n, "expected": str(expected), "reason": "n_not_evaluated"}
            )
            continue
        computed = int(str(row["direct_sequence_value"]))
        if computed == expected:
            reproduced += 1
            existing_sources = str(row["published_sources"])
            source = "local_FormalConjectures_test"
            row["published_sources"] = (
                f"{existing_sources};{source}" if existing_sources else source
            )
        else:
            mismatches.append(
                {
                    "n": n,
                    "computed": str(computed),
                    "expected": str(expected),
                    "residual": str(computed - expected),
                }
            )
    evaluation["local_lean_mismatches"] = mismatches
    evaluation["local_lean_reproduction_count"] = reproduced


def build_kernel_spec(source_inspection: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": "a357513.remediation.kernel_spec.v1",
        "sequence": {
            "id": "OEIS A357513",
            "value_definition": (
                "absolute reduced numerator of the target rational sum; "
                "the empty sum at n=0 has value 0"
            ),
        },
        "exact_arithmetic": {
            "implementation": "fractions.Fraction and Python arbitrary-precision integers",
            "floating_point_used_for_values_or_residuals": False,
        },
        "kernel": {
            "symbol": "K(n,k)",
            "expression_ascii": "comb(n,k)^2 * comb(n+k,k)^2",
            "expression_latex": "\\binom{n}{k}^2\\binom{n+k}{k}^2",
            "domain": "integers n >= 0 and 0 <= k <= n",
            "term_ratio": (
                "K(n,k+1)/K(n,k) = "
                "((n-k)*(n+k+1)/(k+1)^2)^2"
            ),
            "ratio_initial_value": "K(n,1)=n^2*(n+1)^2 for n>=1",
        },
        "summation_support": {
            "target": "integer k with 1 <= k <= n",
            "python_range": "range(1, n + 1)",
            "n_zero_convention": "empty sum equals 0",
            "reason_k_zero_excluded": "the reciprocal power weight is undefined at k=0",
            "source_convention": (
                "The manuscript and FormalConjectures use k=1..n; they identify "
                "the OEIS generalized comment's k=0 start as a typo."
            ),
        },
        "weight_family": {
            "manuscript_parameter": "m",
            "admissible_parameters": "integers m >= 0",
            "weight": "w_m(k)=1/k^(2*m+1)",
            "exponent_mapping": "e=2*m+1",
            "original_oeis_specialization": {
                "m": TARGET_M,
                "e": TARGET_EXPONENT,
                "weight": "1/k^3",
            },
        },
        "target_formula": {
            "rational_sum": "sum_{k=1}^n K(n,k)/k^3",
            "reported_value": "abs(numerator(target rational sum in lowest terms))",
            "separate_closed_form_found_in_manuscript": source_inspection[
                "separate_closed_form_present"
            ],
            "verification_interpretation": (
                "The manuscript's displayed defining finite sum is evaluated "
                "independently by direct binomial coefficients and by the exact "
                "kernel term-ratio formula. No separate closed-form expression "
                "was found in the inspected manuscript sources."
            ),
        },
        "controls": {
            "unweighted_same_support": {
                "formula": "sum_{k=1}^n K(n,k)",
                "support": "1 <= k <= n",
            },
            "classical_apery": {
                "formula": "sum_{k=0}^n K(n,k)",
                "support": "0 <= k <= n",
                "relation": "unweighted_same_support + K(n,0) = unweighted_same_support + 1",
            },
            "neighboring_reciprocal_lower": {
                "m": NEIGHBOR_LOWER_M,
                "e": NEIGHBOR_LOWER_EXPONENT,
                "formula": "sum_{k=1}^n K(n,k)/k",
            },
            "neighboring_reciprocal_upper": {
                "m": NEIGHBOR_UPPER_M,
                "e": NEIGHBOR_UPPER_EXPONENT,
                "formula": "sum_{k=1}^n K(n,k)/k^5",
            },
        },
        "downstream_parameter_mapping": {
            "manuscript_power_family": "w_m(k)=1/k^(2*m+1)",
            "planned_shift_family": "v_r(k)=1/(k+r)",
            "mapping": None,
            "target_is_member_of_planned_shift_family": False,
            "note": (
                "The shifted family is a separate exploratory control family. "
                "No fixed r makes 1/(k+r) equal to 1/k^3 for all admissible k."
            ),
        },
        "source_validation": {
            "manuscript_checks": source_inspection["manuscript_checks"],
            "formal_conjectures_checks": source_inspection["lean_checks"],
            "input_files": source_inspection["input_files"],
        },
    }


def main() -> int:
    run_started = perf_counter()
    started_at = utc_now()
    output_root = Path.cwd().resolve()
    script_path = Path(__file__).resolve()
    script_dir = script_path.parent
    artifact_dir = output_root / "artifacts" / "remediation"
    csv_path = artifact_dir / "baseline_values.csv"
    summary_path = artifact_dir / "baseline_summary.json"
    spec_path = artifact_dir / "kernel_spec.json"
    results_path = output_root / "results.json"

    safe_print("Starting exact A357513 baseline reproduction (n=0..60).")
    try:
        project_root = find_project_root(script_path)
        task_plan_path = find_task_plan(project_root, script_dir)
        source_started = perf_counter()
        source_inspection = inspect_sources(
            project_root=project_root,
            task_plan_path=task_plan_path,
            script_path=script_path,
        )
        source_seconds = perf_counter() - source_started
        safe_print(
            "Validated manuscript, FormalConjectures source, task-plan schema, "
            "and input hashes."
        )

        compute_started = perf_counter()
        rows, evaluation = evaluate_rows()
        attach_local_lean_results(
            rows,
            evaluation,
            source_inspection["local_lean_values"],
        )
        compute_seconds = perf_counter() - compute_started
        safe_print(
            f"Computed {len(rows)} exact target rows and controls with "
            "fractions.Fraction."
        )

        expected_row_count = N_MAX - N_MIN + 1
        criteria = {
            "all_61_extended_checks_recorded": len(rows) == expected_row_count,
            "all_direct_formula_residuals_zero": (
                evaluation["formula_zero_residual_count"] == expected_row_count
                and not evaluation["formula_mismatches"]
            ),
            "all_direct_and_claimed_values_equal": (
                evaluation["value_zero_residual_count"] == expected_row_count
            ),
            "all_kernel_ratio_terms_match_binomial_kernel": (
                not evaluation["kernel_term_mismatches"]
            ),
            "all_published_values_reproduced": (
                evaluation["published_reproduction_count"]
                == len(PUBLISHED_A357513_VALUES)
                and not evaluation["published_mismatches"]
            ),
            "all_local_lean_test_values_reproduced": (
                evaluation["local_lean_reproduction_count"]
                == len(source_inspection["local_lean_values"])
                and not evaluation["local_lean_mismatches"]
            ),
            "at_least_one_control_differs_from_target": (
                evaluation["rows_with_any_control_difference"] > 0
            ),
            "no_floating_point_value_comparisons": True,
        }
        success = all(criteria.values())

        kernel_spec = build_kernel_spec(source_inspection)
        fieldnames = [
            "n",
            "support_start",
            "support_end",
            "support_size",
            "target_m",
            "target_weight_exponent",
            "direct_exact_sum",
            "direct_numerator",
            "direct_denominator",
            "direct_sequence_value",
            "claimed_formula_exact_sum",
            "claimed_value",
            "claimed_denominator",
            "exact_residual",
            "exact_residual_numerator",
            "exact_residual_denominator",
            "value_residual",
            "published_value",
            "published_sources",
            "published_exact_residual",
            "published_match",
            "control_unweighted_same_support",
            "control_classical_apery_including_k0",
            "control_neighbor_m0_exact_sum",
            "control_neighbor_m0_numerator",
            "control_neighbor_m0_denominator",
            "control_neighbor_m2_exact_sum",
            "control_neighbor_m2_numerator",
            "control_neighbor_m2_denominator",
            "target_minus_unweighted_same_support",
            "target_minus_classical_apery",
            "target_minus_neighbor_m0",
            "target_minus_neighbor_m2",
            "any_control_differs",
        ]

        write_started = perf_counter()
        write_csv(csv_path, rows, fieldnames)
        write_json(spec_path, kernel_spec)
        csv_hash = hash_file(csv_path)
        spec_hash = hash_file(spec_path)

        warnings: list[str] = []
        if not source_inspection["separate_closed_form_present"]:
            warnings.append(
                "No separate algebraic closed form was found in the inspected "
                "manuscript. The claimed_formula columns independently evaluate "
                "the manuscript's displayed defining sum via the exact kernel ratio."
            )
        warnings.append(
            "The task plan's shifted weights 1/(k+r) form a separate exploratory "
            "family and do not contain the manuscript target weight 1/k^3."
        )

        summary = {
            "schema_version": "a357513.remediation.baseline_summary.v1",
            "status": "success" if success else "mismatch",
            "started_at_utc": started_at,
            "completed_at_utc": utc_now(),
            "n_range": {"min": N_MIN, "max": N_MAX, "count": len(rows)},
            "exact_arithmetic": {
                "value_type": "fractions.Fraction",
                "integer_type": "Python arbitrary-precision int",
                "floating_point_used_for_values_or_residuals": False,
            },
            "target": {
                "sequence": "OEIS A357513",
                "m": TARGET_M,
                "weight_exponent": TARGET_EXPONENT,
                "weight": "1/k^3",
                "support": "1 <= k <= n",
                "value_operation": "absolute reduced numerator",
            },
            "reproduction_counts": {
                "extended_rows_expected": expected_row_count,
                "extended_rows_recorded": len(rows),
                "published_values_expected": len(PUBLISHED_A357513_VALUES),
                "published_values_reproduced": evaluation[
                    "published_reproduction_count"
                ],
                "local_lean_values_expected": len(
                    source_inspection["local_lean_values"]
                ),
                "local_lean_values_reproduced": evaluation[
                    "local_lean_reproduction_count"
                ],
                "kernel_terms_checked": evaluation["kernel_term_checks"],
            },
            "zero_residual_counts": {
                "direct_sum_minus_manuscript_formula": evaluation[
                    "formula_zero_residual_count"
                ],
                "direct_value_minus_claimed_value": evaluation[
                    "value_zero_residual_count"
                ],
                "published_value_residuals": evaluation[
                    "published_reproduction_count"
                ],
            },
            "control_differences": {
                "counts_by_control": evaluation["control_difference_counts"],
                "rows_with_any_control_difference": evaluation[
                    "rows_with_any_control_difference"
                ],
                "at_least_one_control_differs": criteria[
                    "at_least_one_control_differs_from_target"
                ],
            },
            "mismatches": {
                "formula": evaluation["formula_mismatches"],
                "kernel_terms": evaluation["kernel_term_mismatches"],
                "published_values": evaluation["published_mismatches"],
                "local_lean_values": evaluation["local_lean_mismatches"],
            },
            "success_criteria": criteria,
            "source_schema_inspection": {
                "task_plan": source_inspection["task_plan_schema"],
                "selected_task": source_inspection["selected_task"],
            },
            "input_hashes": source_inspection["input_files"],
            "embedded_published_values": source_inspection[
                "embedded_published_values"
            ],
            "output_hashes": {
                "artifacts/remediation/baseline_values.csv": csv_hash,
                "artifacts/remediation/kernel_spec.json": spec_hash,
            },
            "timings_seconds": {
                "source_validation": round(source_seconds, 9),
                "direct_sums": round(evaluation["direct_sum_seconds"], 9),
                "formula_and_controls": round(
                    evaluation["formula_and_controls_seconds"], 9
                ),
                "all_computation": round(compute_seconds, 9),
                "before_summary_write": round(perf_counter() - run_started, 9),
            },
            "warnings": warnings,
        }
        write_json(summary_path, summary)
        summary_hash = hash_file(summary_path)
        write_seconds = perf_counter() - write_started

        results = {
            "schema_version": "ara.task.results.v1",
            "status": "success" if success else "failed",
            "task": "Exact reproduction and controls",
            "sequence": "OEIS A357513",
            "checks_recorded": len(rows),
            "published_values_reproduced": evaluation[
                "published_reproduction_count"
            ],
            "published_values_expected": len(PUBLISHED_A357513_VALUES),
            "formula_zero_residual_count": evaluation[
                "formula_zero_residual_count"
            ],
            "formula_checks_expected": expected_row_count,
            "rows_with_any_control_difference": evaluation[
                "rows_with_any_control_difference"
            ],
            "exact_arithmetic": True,
            "success_criteria": criteria,
            "artifacts": {
                "baseline_values_csv": "artifacts/remediation/baseline_values.csv",
                "baseline_summary_json": "artifacts/remediation/baseline_summary.json",
                "kernel_spec_json": "artifacts/remediation/kernel_spec.json",
            },
            "artifact_hashes": {
                "baseline_values_csv": csv_hash["sha256"],
                "baseline_summary_json": summary_hash["sha256"],
                "kernel_spec_json": spec_hash["sha256"],
            },
            "timings_seconds": {
                "source_validation": round(source_seconds, 9),
                "computation": round(compute_seconds, 9),
                "artifact_writes_before_results": round(write_seconds, 9),
                "total_before_results_write": round(perf_counter() - run_started, 9),
            },
            "warnings": warnings,
            "research_seed_created": False,
        }
        write_json(results_path, results)

        if success:
            safe_print(
                "Success: reproduced all "
                f"{len(PUBLISHED_A357513_VALUES)} published values and obtained "
                f"{expected_row_count}/{expected_row_count} zero exact residuals."
            )
            safe_print(
                "Wrote artifacts/remediation/baseline_values.csv, "
                "baseline_summary.json, kernel_spec.json, and results.json."
            )
            return 0

        safe_print(
            "Baseline validation failed; outputs were written with exact mismatch "
            "details.",
            file=sys.stderr,
        )
        return 2
    except Exception as exc:
        error_payload = {
            "schema_version": "ara.task.results.v1",
            "status": "error",
            "task": "Exact reproduction and controls",
            "started_at_utc": started_at,
            "failed_at_utc": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "research_seed_created": False,
        }
        try:
            write_json(results_path, error_payload)
        except Exception as write_exc:
            safe_print(
                f"Could not write failure results.json: {write_exc}",
                file=sys.stderr,
            )
        safe_print(f"Error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())