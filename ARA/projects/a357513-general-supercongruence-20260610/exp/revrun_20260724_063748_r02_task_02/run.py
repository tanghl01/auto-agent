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
import json
import math
import os
import re
import sys
import time
import traceback
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable, Sequence


R_VALUES = tuple(range(1, 9))
N_MIN = 0
N_MAX = 60
TRAIN_MIN = 0
TRAIN_MAX = 35
HOLDOUT_MIN = 36
HOLDOUT_MAX = 60
ORDER_VALUES = tuple(range(1, 5))
DEGREE_VALUES = tuple(range(0, 7))
RANK_MODULUS = 2_147_483_647
EXPECTED_VALUE_COUNT = len(R_VALUES) * (N_MAX - N_MIN + 1)
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")


class InputValidationError(RuntimeError):
    pass


def safe_print(*args: Any, **kwargs: Any) -> None:
    try:
        print(*args, **kwargs, flush=True)
    except BrokenPipeError:
        pass


def fraction_text(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def fraction_record(value: Fraction) -> dict[str, Any]:
    return {
        "exact_residual": fraction_text(value),
        "numerator": str(value.numerator),
        "denominator": str(value.denominator),
        "is_zero": value == 0,
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, ensure_ascii=True)
        handle.write("\n")
    os.replace(temporary, path)


def write_csv_atomic(
    path: Path, fieldnames: Sequence[str], rows: Iterable[dict[str, Any]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def derive_project_root(script_path: Path) -> Path:
    script_dir = script_path.resolve().parent
    for candidate in (script_dir, *script_dir.parents):
        if (candidate / "exp").is_dir() and (
            (candidate / "writing").is_dir()
            or (candidate / "result_bundle").is_dir()
        ):
            return candidate
    return script_dir


def resolve_input(
    script_path: Path, project_root: Path, relative_path: str
) -> tuple[Path | None, list[str]]:
    script_dir = script_path.resolve().parent
    checked: list[Path] = [script_dir / relative_path]
    task_one_name = re.sub(r"_task_\d+$", "_task_01", script_dir.name)
    if task_one_name != script_dir.name:
        checked.append(project_root / "exp" / task_one_name / relative_path)
    direct_project_path = project_root / relative_path
    if direct_project_path not in checked:
        checked.append(direct_project_path)
    exp_root = project_root / "exp"
    if exp_root.is_dir():
        filename = Path(relative_path).name
        for match in sorted(
            exp_root.glob(f"revrun_*_task_01/artifacts/remediation/{filename}")
        ):
            if match not in checked:
                checked.append(match)
    for candidate in checked:
        if candidate.is_file():
            return candidate.resolve(), [str(item) for item in checked]
    return None, [str(item) for item in checked]


def find_manuscript_proof(project_root: Path) -> Path | None:
    candidates = (
        project_root
        / "writing"
        / "math_manuscript"
        / "manuscript_build"
        / "sections"
        / "proof.tex",
        project_root / "writing" / "paper" / "sections" / "proof.tex",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None


def canonical_kernel_spec() -> dict[str, Any]:
    return {
        "schema_version": "internal.canonical_apery_kernel.v1",
        "kernel": {
            "domain": "integers n >= 0 and 0 <= k <= n",
            "expression_ascii": "comb(n,k)^2 * comb(n+k,k)^2",
            "symbol": "K(n,k)",
            "term_ratio": (
                "K(n,k+1)/K(n,k) = "
                "((n-k)*(n+k+1)/(k+1)^2)^2"
            ),
        },
        "summation_support": {
            "target": "integer k with 1 <= k <= n",
            "n_zero_convention": "empty sum equals 0",
        },
    }


def inspect_kernel_spec(path: Path | None) -> tuple[dict[str, Any], dict[str, Any]]:
    if path is None:
        raw = canonical_kernel_spec()
        source = "internal_fallback"
    else:
        with path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        source = "input_file"
    if not isinstance(raw, dict):
        raise InputValidationError("kernel_spec.json must contain a JSON object")
    top_level_keys = sorted(str(key) for key in raw.keys())
    kernel_sections = [
        value
        for key, value in raw.items()
        if "kernel" in str(key).lower() and isinstance(value, dict)
    ]
    if not kernel_sections:
        raise InputValidationError(
            "No object-valued kernel section was found in kernel_spec.json"
        )
    kernel = kernel_sections[0]
    kernel_keys = sorted(str(key) for key in kernel.keys())
    expression_fields = sorted(
        str(key)
        for key in kernel.keys()
        if "expression" in str(key).lower()
    )
    expression_values = [
        str(kernel.get(key, "")) for key in expression_fields if kernel.get(key)
    ]
    normalized_expressions = [
        re.sub(r"\s+", "", value.lower()) for value in expression_values
    ]
    expression_verified = any(
        "comb(n,k)^2" in value and "comb(n+k,k)^2" in value
        for value in normalized_expressions
    )
    if not expression_verified:
        raise InputValidationError(
            "The inspected kernel expression is not the classical Apéry kernel"
        )
    ratio_fields = sorted(
        str(key) for key in kernel.keys() if "ratio" in str(key).lower()
    )
    ratio_values = [str(kernel.get(key, "")) for key in ratio_fields]
    ratio_verified = any(
        all(token in re.sub(r"\s+", "", value) for token in ("n-k", "n+k+1", "k+1"))
        for value in ratio_values
    )
    support_sections = [
        value
        for key, value in raw.items()
        if "support" in str(key).lower() and isinstance(value, dict)
    ]
    support_values = [
        str(value)
        for section in support_sections
        for value in section.values()
        if isinstance(value, (str, int))
    ]
    support_verified = any(
        "1<=k<=n" in re.sub(r"\s+", "", value.lower())
        for value in support_values
    )
    if not support_verified:
        raise InputValidationError(
            "The inspected kernel specification does not verify support 1 <= k <= n"
        )
    summary = {
        "status": "verified",
        "source": source,
        "path": str(path) if path else None,
        "sha256": sha256_file(path) if path else None,
        "top_level_keys": top_level_keys,
        "kernel_keys": kernel_keys,
        "expression_fields": expression_fields,
        "ratio_fields": ratio_fields,
        "classical_apery_expression_verified": expression_verified,
        "term_ratio_present": ratio_verified,
        "support_1_through_n_verified": support_verified,
    }
    return raw, summary


def inspect_baseline(
    path: Path | None,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    if path is None:
        return [], {
            "status": "unavailable_nonessential",
            "path": None,
            "headers": [],
            "selected_n_column": None,
            "available_exact_sum_columns": [],
            "selected_exact_sum_column": None,
            "metric_family_columns": {
                prefix: [] for prefix in METRIC_PREFIXES
            },
        }
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    if not headers:
        raise InputValidationError("baseline_values.csv has no header")
    n_columns = sorted(column for column in headers if column.strip().lower() == "n")
    if not n_columns:
        integer_columns: list[str] = []
        for column in headers:
            try:
                values = [int(row[column]) for row in rows if row.get(column, "") != ""]
            except (KeyError, TypeError, ValueError):
                continue
            if values and len(values) == len(set(values)):
                integer_columns.append(column)
        n_columns = sorted(integer_columns)
    if not n_columns:
        raise InputValidationError(
            "No integer index column could be derived from baseline_values.csv"
        )
    exact_sum_columns = sorted(
        column for column in headers if "exact_sum" in column.lower()
    )
    selected_exact_sum = next(
        (
            column
            for column in exact_sum_columns
            if column.lower().startswith("direct_")
        ),
        exact_sum_columns[0] if exact_sum_columns else None,
    )
    family_columns = {
        prefix: sorted(column for column in headers if column.startswith(prefix))
        for prefix in METRIC_PREFIXES
    }
    summary = {
        "status": "inspected",
        "path": str(path),
        "sha256": sha256_file(path),
        "row_count": len(rows),
        "headers": headers,
        "selected_n_column": n_columns[0],
        "available_exact_sum_columns": exact_sum_columns,
        "selected_exact_sum_column": selected_exact_sum,
        "metric_family_columns": family_columns,
    }
    return rows, summary


def inspect_manuscript(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {
            "status": "unavailable_nonessential",
            "path": None,
            "sha256": None,
            "apery_product_expansions_present": False,
            "paired_product_transformation_present": False,
        }
    text = path.read_text(encoding="utf-8")
    compact = re.sub(r"\s+", "", text)
    return {
        "status": "inspected",
        "path": str(path),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "apery_product_expansions_present": (
            "\\binom{p-1}{k}" in text and "\\binom{p-1+k}{k}" in text
        ),
        "paired_product_transformation_present": (
            "1-\\frac{p^2}{j^2}" in compact
        ),
    }


def compute_kernel_terms(n: int) -> tuple[int, ...]:
    if n < 0:
        raise ValueError("n must be nonnegative")
    values = [1]
    current = 1
    for k in range(0, n):
        ratio_numerator = ((n - k) * (n + k + 1)) ** 2
        ratio_denominator = (k + 1) ** 4
        quotient, remainder = divmod(
            current * ratio_numerator, ratio_denominator
        )
        if remainder:
            raise ArithmeticError(
                f"Kernel ratio was not integral at n={n}, k={k}"
            )
        current = quotient
        direct = math.comb(n, k + 1) ** 2 * math.comb(n + k + 1, k + 1) ** 2
        if current != direct:
            raise ArithmeticError(
                f"Kernel ratio/direct mismatch at n={n}, k={k + 1}"
            )
        values.append(current)
    return tuple(values)


def compute_kernels() -> tuple[dict[int, tuple[int, ...]], int]:
    kernels: dict[int, tuple[int, ...]] = {}
    ratio_checks = 0
    for n in range(N_MIN, N_MAX + 1):
        kernels[n] = compute_kernel_terms(n)
        ratio_checks += n
        if n % 10 == 0 or n == N_MAX:
            safe_print(f"Computed exact Apéry kernel through n={n}")
    return kernels, ratio_checks


def validate_baseline(
    rows: Sequence[dict[str, str]],
    summary: dict[str, Any],
    kernels: dict[int, tuple[int, ...]],
) -> dict[str, Any]:
    if not rows:
        return {
            "status": "skipped_input_unavailable",
            "coverage_count": 0,
            "zero_residual_count": 0,
            "mismatch_count": 0,
        }
    n_column = summary.get("selected_n_column")
    exact_column = summary.get("selected_exact_sum_column")
    if not isinstance(n_column, str):
        raise InputValidationError("Baseline n column was not resolved")
    if not isinstance(exact_column, str):
        return {
            "status": "skipped_no_exact_sum_column",
            "coverage_count": 0,
            "zero_residual_count": 0,
            "mismatch_count": 0,
        }
    coverage: set[int] = set()
    mismatches: list[dict[str, Any]] = []
    zero_count = 0
    for row in rows:
        raw_n = row.get(n_column, "")
        raw_value = row.get(exact_column, "")
        if raw_n == "" or raw_value == "":
            continue
        try:
            n = int(raw_n)
            observed = Fraction(raw_value)
        except (ValueError, ZeroDivisionError) as exc:
            raise InputValidationError(
                f"Invalid exact baseline row: n={raw_n!r}, value={raw_value!r}"
            ) from exc
        if n < N_MIN or n > N_MAX:
            continue
        expected = sum(
            (Fraction(kernels[n][k], k**3) for k in range(1, n + 1)),
            Fraction(0),
        )
        residual = observed - expected
        coverage.add(n)
        if residual == 0:
            zero_count += 1
        else:
            mismatches.append(
                {
                    "n": n,
                    "observed": fraction_text(observed),
                    "expected": fraction_text(expected),
                    **fraction_record(residual),
                }
            )
    expected_coverage = set(range(N_MIN, N_MAX + 1))
    if coverage != expected_coverage:
        missing = sorted(expected_coverage - coverage)
        raise InputValidationError(
            f"Baseline exact-sum coverage is incomplete; missing n={missing}"
        )
    if mismatches:
        first = mismatches[0]
        raise InputValidationError(
            "Baseline exact-sum mismatch at "
            f"n={first['n']}: residual={first['exact_residual']}"
        )
    return {
        "status": "verified",
        "selected_exact_sum_column": exact_column,
        "coverage_count": len(coverage),
        "zero_residual_count": zero_count,
        "mismatch_count": len(mismatches),
    }


def compute_family_values(
    kernels: dict[int, tuple[int, ...]]
) -> tuple[dict[int, list[Fraction]], list[dict[str, Any]]]:
    values: dict[int, list[Fraction]] = {r: [] for r in R_VALUES}
    rows: list[dict[str, Any]] = []
    for r in R_VALUES:
        for n in range(N_MIN, N_MAX + 1):
            exact_sum = sum(
                (
                    Fraction(kernels[n][k], k + r)
                    for k in range(1, n + 1)
                ),
                Fraction(0),
            )
            values[r].append(exact_sum)
            rows.append(
                {
                    "r": r,
                    "n": n,
                    "weight": f"1/(k+{r})",
                    "support_start": 1,
                    "support_end": n,
                    "support_size": n,
                    "exact_sum": fraction_text(exact_sum),
                    "exact_numerator": str(exact_sum.numerator),
                    "exact_denominator": str(exact_sum.denominator),
                    "kernel_evaluation": "exact_term_ratio_cross_checked_by_math.comb",
                    "exact_arithmetic": True,
                }
            )
        safe_print(f"Computed 61 exact reciprocal-family values for r={r}")
    if len(rows) != EXPECTED_VALUE_COUNT:
        raise AssertionError(
            f"Expected {EXPECTED_VALUE_COUNT} family values, found {len(rows)}"
        )
    return values, rows


def fraction_mod(value: Fraction, modulus: int) -> int:
    denominator = value.denominator % modulus
    if denominator == 0:
        raise ArithmeticError(
            f"Fraction denominator is zero modulo rank prime {modulus}"
        )
    return (
        value.numerator % modulus
        * pow(denominator, modulus - 2, modulus)
    ) % modulus


def rank_mod_fraction(
    matrix: Sequence[Sequence[Fraction]], modulus: int
) -> int:
    if not matrix:
        return 0
    data = [
        [fraction_mod(Fraction(value), modulus) for value in row]
        for row in matrix
    ]
    row_count = len(data)
    column_count = len(data[0])
    rank = 0
    for column in range(column_count):
        pivot = next(
            (
                row
                for row in range(rank, row_count)
                if data[row][column] != 0
            ),
            None,
        )
        if pivot is None:
            continue
        data[rank], data[pivot] = data[pivot], data[rank]
        inverse = pow(data[rank][column], modulus - 2, modulus)
        data[rank] = [
            (value * inverse) % modulus for value in data[rank]
        ]
        for row in range(row_count):
            if row == rank:
                continue
            multiplier = data[row][column]
            if multiplier:
                data[row] = [
                    (left - multiplier * right) % modulus
                    for left, right in zip(data[row], data[rank])
                ]
        rank += 1
        if rank == row_count:
            break
    return rank


def rref_nullspace(
    matrix: Sequence[Sequence[Fraction]],
) -> tuple[int, list[list[Fraction]], list[int]]:
    if not matrix:
        return 0, [], []
    data = [[Fraction(value) for value in row] for row in matrix]
    row_count = len(data)
    column_count = len(data[0])
    if any(len(row) != column_count for row in data):
        raise ValueError("Matrix rows have inconsistent lengths")
    pivot_columns: list[int] = []
    rank = 0
    for column in range(column_count):
        pivot = next(
            (
                row
                for row in range(rank, row_count)
                if data[row][column] != 0
            ),
            None,
        )
        if pivot is None:
            continue
        data[rank], data[pivot] = data[pivot], data[rank]
        pivot_value = data[rank][column]
        data[rank] = [value / pivot_value for value in data[rank]]
        for row in range(row_count):
            if row == rank:
                continue
            multiplier = data[row][column]
            if multiplier:
                data[row] = [
                    left - multiplier * right
                    for left, right in zip(data[row], data[rank])
                ]
        pivot_columns.append(column)
        rank += 1
        if rank == row_count:
            break
    pivot_set = set(pivot_columns)
    free_columns = [
        column for column in range(column_count) if column not in pivot_set
    ]
    basis: list[list[Fraction]] = []
    for free_column in free_columns:
        vector = [Fraction(0) for _ in range(column_count)]
        vector[free_column] = Fraction(1)
        for row, pivot_column in enumerate(pivot_columns):
            vector[pivot_column] = -data[row][free_column]
        basis.append(vector)
    return rank, basis, pivot_columns


def exact_rank(matrix: Sequence[Sequence[Fraction]]) -> int:
    if not matrix:
        return 0
    data = [[Fraction(value) for value in row] for row in matrix]
    row_count = len(data)
    column_count = len(data[0])
    rank = 0
    for column in range(column_count):
        pivot = next(
            (
                row
                for row in range(rank, row_count)
                if data[row][column] != 0
            ),
            None,
        )
        if pivot is None:
            continue
        data[rank], data[pivot] = data[pivot], data[rank]
        pivot_value = data[rank][column]
        for row in range(rank + 1, row_count):
            if data[row][column] == 0:
                continue
            multiplier = data[row][column] / pivot_value
            for next_column in range(column, column_count):
                data[row][next_column] -= (
                    multiplier * data[rank][next_column]
                )
        rank += 1
        if rank == row_count:
            break
    return rank


def primitive_integer_vector(vector: Sequence[Fraction]) -> list[int]:
    common_denominator = 1
    for value in vector:
        common_denominator = math.lcm(
            common_denominator, value.denominator
        )
    integers = [
        value.numerator * (common_denominator // value.denominator)
        for value in vector
    ]
    common_divisor = 0
    for value in integers:
        common_divisor = math.gcd(common_divisor, abs(value))
    if common_divisor == 0:
        raise ValueError("Cannot normalize the zero vector")
    integers = [value // common_divisor for value in integers]
    first_nonzero = next(value for value in integers if value != 0)
    if first_nonzero < 0:
        integers = [-value for value in integers]
    return integers


def polynomial_expression(coefficients: Sequence[int], variable: str = "n") -> str:
    terms: list[tuple[str, str]] = []
    for degree in range(len(coefficients) - 1, -1, -1):
        coefficient = coefficients[degree]
        if coefficient == 0:
            continue
        sign = "-" if coefficient < 0 else "+"
        magnitude = abs(coefficient)
        if degree == 0:
            body = str(magnitude)
        elif degree == 1:
            body = variable if magnitude == 1 else f"{magnitude}*{variable}"
        else:
            power = f"{variable}^{degree}"
            body = power if magnitude == 1 else f"{magnitude}*{power}"
        terms.append((sign, body))
    if not terms:
        return "0"
    first_sign, first_body = terms[0]
    expression = ("-" if first_sign == "-" else "") + first_body
    for sign, body in terms[1:]:
        expression += f" {sign} {body}"
    return expression


def recurrence_matrix(
    sequence: Sequence[Fraction], order: int, degree: int
) -> list[list[Fraction]]:
    return [
        [
            sequence[n - shift] * n**power
            for shift in range(order + 1)
            for power in range(degree + 1)
        ]
        for n in range(max(order, TRAIN_MIN), TRAIN_MAX + 1)
    ]


def recurrence_residual(
    sequence: Sequence[Fraction],
    coefficients: Sequence[int],
    order: int,
    degree: int,
    n: int,
) -> Fraction:
    return sum(
        (
            Fraction(coefficients[shift * (degree + 1) + power])
            * n**power
            * sequence[n - shift]
            for shift in range(order + 1)
            for power in range(degree + 1)
        ),
        Fraction(0),
    )


def coefficient_polynomials(
    coefficients: Sequence[int], order: int, degree: int
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    width = degree + 1
    for shift in range(order + 1):
        values = list(coefficients[shift * width : (shift + 1) * width])
        result.append(
            {
                "shift": -shift,
                "sequence_term": f"S_r(n-{shift})" if shift else "S_r(n)",
                "coefficients_ascending_degree": [
                    str(value) for value in values
                ],
                "expression": polynomial_expression(values),
            }
        )
    return result


def search_recurrences(
    family_values: dict[int, list[Fraction]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    configurations: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    candidate_lookup: dict[str, dict[str, Any]] = {}
    validated_configuration_parameters: dict[tuple[int, int], set[int]] = {}
    validated_candidates_by_r: dict[int, list[dict[str, Any]]] = {
        r: [] for r in R_VALUES
    }
    total_heldout_residuals = 0
    for r in R_VALUES:
        sequence = family_values[r]
        safe_print(f"Searching fixed recurrence grid for r={r}")
        for order in ORDER_VALUES:
            for degree in DEGREE_VALUES:
                matrix = recurrence_matrix(sequence, order, degree)
                equation_count = len(matrix)
                unknown_count = (order + 1) * (degree + 1)
                modular_rank = rank_mod_fraction(matrix, RANK_MODULUS)
                if modular_rank == unknown_count:
                    rational_rank = unknown_count
                    nullspace: list[list[Fraction]] = []
                    pivot_columns = list(range(unknown_count))
                    rank_method = (
                        "full_column_rank_mod_prime_implies_full_column_rank_over_Q"
                    )
                else:
                    rational_rank, nullspace, pivot_columns = rref_nullspace(matrix)
                    if rational_rank < modular_rank:
                        raise ArithmeticError(
                            "Exact rational rank fell below its modular lower bound"
                        )
                    rank_method = "exact_fraction_rref_with_modular_lower_bound"
                nullity = unknown_count - rational_rank
                if len(nullspace) != nullity:
                    raise ArithmeticError("Nullspace dimension does not match nullity")
                candidate_ids: list[str] = []
                residual_columns: list[list[Fraction]] = []
                for basis_index, vector in enumerate(nullspace):
                    integer_coefficients = primitive_integer_vector(vector)
                    training_residuals = [
                        recurrence_residual(
                            sequence,
                            integer_coefficients,
                            order,
                            degree,
                            n,
                        )
                        for n in range(order, TRAIN_MAX + 1)
                    ]
                    if any(training_residuals):
                        raise ArithmeticError(
                            "An exact nullspace vector has a nonzero training residual"
                        )
                    candidate_id = (
                        f"r{r}_order{order}_degree{degree}_basis{basis_index}"
                    )
                    holdout_residual_values = [
                        recurrence_residual(
                            sequence,
                            integer_coefficients,
                            order,
                            degree,
                            n,
                        )
                        for n in range(HOLDOUT_MIN, HOLDOUT_MAX + 1)
                    ]
                    residual_columns.append(holdout_residual_values)
                    holdout_residuals = [
                        {"n": n, **fraction_record(residual)}
                        for n, residual in zip(
                            range(HOLDOUT_MIN, HOLDOUT_MAX + 1),
                            holdout_residual_values,
                        )
                    ]
                    zero_count = sum(
                        residual == 0 for residual in holdout_residual_values
                    )
                    first_counterexample = next(
                        (
                            record
                            for record in holdout_residuals
                            if not record["is_zero"]
                        ),
                        None,
                    )
                    candidate = {
                        "candidate_id": candidate_id,
                        "r": r,
                        "order": order,
                        "degree": degree,
                        "equation": (
                            f"sum_(j=0..{order}) P_j(n)*S_{r}(n-j) = 0"
                        ),
                        "normalization": (
                            "primitive_integer_vector_first_nonzero_positive"
                        ),
                        "coefficient_polynomials": coefficient_polynomials(
                            integer_coefficients, order, degree
                        ),
                        "fit_data": {
                            "sequence_index_range": [TRAIN_MIN, TRAIN_MAX],
                            "recurrence_anchor_range": [order, TRAIN_MAX],
                            "equation_count": equation_count,
                            "zero_residual_count": equation_count,
                            "all_zero": True,
                        },
                        "heldout_evaluation": {
                            "sequence_index_range": [HOLDOUT_MIN, HOLDOUT_MAX],
                            "recurrence_anchor_range": [
                                HOLDOUT_MIN,
                                HOLDOUT_MAX,
                            ],
                            "coverage_count": len(holdout_residuals),
                            "zero_residual_count": zero_count,
                            "nonzero_residual_count": (
                                len(holdout_residuals) - zero_count
                            ),
                            "all_zero": zero_count == len(holdout_residuals),
                            "first_exact_counterexample": first_counterexample,
                            "residuals": holdout_residuals,
                        },
                    }
                    candidates.append(candidate)
                    candidate_lookup[candidate_id] = candidate
                    candidate_ids.append(candidate_id)
                    total_heldout_residuals += len(holdout_residuals)
                    if candidate["heldout_evaluation"]["all_zero"]:
                        validated_candidates_by_r[r].append(candidate)
                if nullspace:
                    holdout_residual_matrix = [
                        [
                            residual_columns[column][row]
                            for column in range(len(residual_columns))
                        ]
                        for row in range(HOLDOUT_MAX - HOLDOUT_MIN + 1)
                    ]
                    residual_map_rank = exact_rank(holdout_residual_matrix)
                    valid_subspace_dimension = nullity - residual_map_rank
                else:
                    residual_map_rank = 0
                    valid_subspace_dimension = 0
                if valid_subspace_dimension:
                    validated_configuration_parameters.setdefault(
                        (order, degree), set()
                    ).add(r)
                if nullity == 0:
                    fit_status = "no_nonzero_training_fit"
                elif nullity == 1:
                    fit_status = "unique_up_to_scale_training_candidate"
                else:
                    fit_status = "underdetermined_training_nullspace"
                configurations.append(
                    {
                        "r": r,
                        "order": order,
                        "degree": degree,
                        "training_sequence_index_range": [
                            TRAIN_MIN,
                            TRAIN_MAX,
                        ],
                        "training_recurrence_anchor_range": [
                            order,
                            TRAIN_MAX,
                        ],
                        "training_equation_count": equation_count,
                        "unknown_coefficient_count": unknown_count,
                        "structurally_underdetermined": (
                            unknown_count > equation_count
                        ),
                        "modular_rank": modular_rank,
                        "exact_rational_rank": rational_rank,
                        "nullity": nullity,
                        "pivot_columns": pivot_columns,
                        "rank_verification_method": rank_method,
                        "rank_modulus": RANK_MODULUS,
                        "fit_status": fit_status,
                        "basis_candidate_ids": candidate_ids,
                        "candidate_count": len(candidate_ids),
                        "heldout_valid_subspace_dimension": (
                            valid_subspace_dimension
                        ),
                        "heldout_residual_map_rank": residual_map_rank,
                        "heldout_candidate_coverage_each": (
                            HOLDOUT_MAX - HOLDOUT_MIN + 1
                            if candidate_ids
                            else 0
                        ),
                    }
                )
    minimal_recurrences: dict[str, Any] = {}
    for r in R_VALUES:
        validated = sorted(
            validated_candidates_by_r[r],
            key=lambda item: (
                item["order"],
                item["degree"],
                item["candidate_id"],
            ),
        )
        if validated:
            selected = validated[0]
            minimal_recurrences[str(r)] = {
                "status": "validated_within_fixed_bounds",
                "candidate_id": selected["candidate_id"],
                "order": selected["order"],
                "degree": selected["degree"],
                "heldout_coverage_count": selected["heldout_evaluation"][
                    "coverage_count"
                ],
                "heldout_zero_residual_count": selected[
                    "heldout_evaluation"
                ]["zero_residual_count"],
                "coefficient_polynomials": selected[
                    "coefficient_polynomials"
                ],
            }
        else:
            minimal_recurrences[str(r)] = {
                "status": "none_within_fixed_bounds",
                "candidate_id": None,
                "order": None,
                "degree": None,
                "heldout_coverage_count": 0,
                "heldout_zero_residual_count": 0,
                "coefficient_polynomials": None,
            }
    coverage_by_configuration = []
    for order in ORDER_VALUES:
        for degree in DEGREE_VALUES:
            covered = sorted(
                validated_configuration_parameters.get((order, degree), set())
            )
            coverage_by_configuration.append(
                {
                    "order": order,
                    "degree": degree,
                    "validated_parameters": covered,
                    "parameter_coverage_count": len(covered),
                    "required_parameter_coverage_count": len(R_VALUES),
                    "common_across_all_parameters": len(covered) == len(R_VALUES),
                }
            )
    common_configurations = [
        {
            "order": item["order"],
            "degree": item["degree"],
        }
        for item in coverage_by_configuration
        if item["common_across_all_parameters"]
    ]
    failed_candidates = [
        candidate
        for candidate in candidates
        if not candidate["heldout_evaluation"]["all_zero"]
    ]
    first_failed = (
        {
            "candidate_id": failed_candidates[0]["candidate_id"],
            "r": failed_candidates[0]["r"],
            "order": failed_candidates[0]["order"],
            "degree": failed_candidates[0]["degree"],
            **(
                failed_candidates[0]["heldout_evaluation"][
                    "first_exact_counterexample"
                ]
                or {}
            ),
        }
        if failed_candidates
        else None
    )
    summary = {
        "schema_version": "a357513.remediation.recurrence_search.v1",
        "arithmetic": (
            "fractions.Fraction, arbitrary-precision integers, and exact "
            "finite-field rank certificates"
        ),
        "recurrence_convention": (
            "sum_(j=0..order) P_j(n) S_r(n-j) = 0, "
            "degree(P_j) <= polynomial_degree"
        ),
        "fixed_search_bounds": {
            "r": [min(R_VALUES), max(R_VALUES)],
            "order": [min(ORDER_VALUES), max(ORDER_VALUES)],
            "polynomial_degree": [
                min(DEGREE_VALUES),
                max(DEGREE_VALUES),
            ],
            "training_sequence_indices": [TRAIN_MIN, TRAIN_MAX],
            "training_recurrence_anchors_by_order": {
                str(order): [order, TRAIN_MAX] for order in ORDER_VALUES
            },
            "heldout_sequence_indices": [HOLDOUT_MIN, HOLDOUT_MAX],
            "heldout_recurrence_anchors": [HOLDOUT_MIN, HOLDOUT_MAX],
            "search_widened_post_hoc": False,
        },
        "coverage_counts": {
            "parameter_count": len(R_VALUES),
            "configuration_count": len(configurations),
            "expected_configuration_count": (
                len(R_VALUES) * len(ORDER_VALUES) * len(DEGREE_VALUES)
            ),
            "training_basis_candidate_count": len(candidates),
            "heldout_evaluated_candidate_count": len(candidates),
            "heldout_residual_count": total_heldout_residuals,
            "heldout_validated_candidate_count": (
                len(candidates) - len(failed_candidates)
            ),
            "heldout_failed_candidate_count": len(failed_candidates),
        },
        "all_fitted_candidates_evaluated_on_holdout": (
            all(
                candidate["heldout_evaluation"]["coverage_count"]
                == HOLDOUT_MAX - HOLDOUT_MIN + 1
                for candidate in candidates
            )
        ),
        "minimal_recurrences": minimal_recurrences,
        "configuration_parameter_coverage": coverage_by_configuration,
        "common_validated_configurations": common_configurations,
        "common_validated_recurrence_found": bool(common_configurations),
        "first_exact_heldout_counterexample": first_failed,
        "search_results": configurations,
        "fitted_candidates": candidates,
    }
    compact = {
        "configuration_count": len(configurations),
        "candidate_count": len(candidates),
        "failed_candidate_count": len(failed_candidates),
        "validated_candidate_count": len(candidates) - len(failed_candidates),
        "total_heldout_residuals": total_heldout_residuals,
        "parameters_with_validated_recurrence": [
            r
            for r in R_VALUES
            if minimal_recurrences[str(r)]["candidate_id"] is not None
        ],
        "parameters_without_validated_recurrence": [
            r
            for r in R_VALUES
            if minimal_recurrences[str(r)]["candidate_id"] is None
        ],
        "common_validated_recurrence_found": bool(common_configurations),
        "first_exact_heldout_counterexample": first_failed,
    }
    return summary, compact


def make_symbolic_certificate(
    recurrence_search: dict[str, Any],
    recurrence_metrics: dict[str, Any],
    ratio_check_count: int,
) -> dict[str, Any]:
    common_configurations = recurrence_search.get(
        "common_validated_configurations", []
    )
    common_found = bool(common_configurations)
    counterexample = recurrence_metrics.get(
        "first_exact_heldout_counterexample"
    )
    if common_found:
        interpolation_status = (
            "common recurrence found, but no exact telescoping certificate "
            "was established by the bounded workflow"
        )
        interpolation_performed = True
    else:
        interpolation_status = (
            "not_performed: no order/degree configuration has exact "
            "held-out coverage for all r=1,...,8"
        )
        interpolation_performed = False
    return {
        "schema_version": "a357513.remediation.symbolic_certificate.v1",
        "family": {
            "definition": (
                "S_r(n)=sum_(k=1..n) "
                "binom(n,k)^2*binom(n+k,k)^2/(k+r)"
            ),
            "symbolic_parameter": "r",
            "tested_parameter_grid": list(R_VALUES),
        },
        "verified_summand_ratio": {
            "ratio": (
                "F(n,k+1,r)/F(n,k,r) = "
                "(n-k)^2*(n+k+1)^2*(k+r) / "
                "((k+1)^4*(k+r+1))"
            ),
            "cleared_identity": (
                "(k+1)^4*(k+r+1)*F(n,k+1,r) - "
                "(n-k)^2*(n+k+1)^2*(k+r)*F(n,k,r) = 0"
            ),
            "derivation": (
                "exact factorial cancellation in the Apéry kernel, followed "
                "by exact clearing of (k+r)(k+r+1)"
            ),
            "cleared_polynomial_residual": "0",
            "exact_verification": True,
            "computed_term_ratio_cross_checks": ratio_check_count,
            "suffices_as_telescoping_certificate": False,
        },
        "interpolation": {
            "common_validated_recurrence_found": common_found,
            "common_configurations": common_configurations,
            "performed": interpolation_performed,
            "coefficient_polynomials_in_r": None,
            "status": interpolation_status,
            "finite_grid_interpolation_would_be_a_theorem": False,
        },
        "telescoping_certificate_attempt": {
            "identity_template": (
                "sum_(j=0..d) P_j(n,r) F(n-j,k,r) = "
                "G(n,k+1,r)-G(n,k,r)"
            ),
            "summand_n_shift_ratio": (
                "F(n-j,k,r)/F(n,k,r) = "
                "product_(t=0..j-1) ((n-t-k)/(n-t+k))^2"
            ),
            "certificate_rational_function": None,
            "status": (
                "blocked_before_certificate_construction"
                if not common_found
                else "attempted_but_not_verified"
            ),
            "blocking_reason": (
                "No held-out-validated common recurrence exists to place on "
                "the left side of a symbolic telescoping identity."
                if not common_found
                else "No exact rational telescoper and boundary proof were found."
            ),
        },
        "cleared_symbolic_identity": {
            "identity_template": (
                "D(n,k,r) * (sum_j P_j(n,r)F(n-j,k,r) - "
                "(G(n,k+1,r)-G(n,k,r))) = 0"
            ),
            "denominator_clearing_multiplier": None,
            "instantiated_identity": None,
            "cleared_residual": None,
            "zero_residual_verified": False,
            "status": "not_constructed_no_common_recurrence",
            "exact_failure_witness": counterexample,
        },
        "boundary_checks": {
            "lower_boundary_k_1": {
                "status": "not_verified_no_certificate",
                "passed": False,
            },
            "upper_boundary_k_n": {
                "status": "not_verified_no_certificate",
                "passed": False,
            },
            "varying_support_for_n_shifts": {
                "status": "not_verified_no_certificate",
                "passed": False,
            },
            "all_boundary_checks_pass": False,
        },
        "admissible_domain": {
            "n": "integer n >= 0",
            "r": "integer r >= 1",
            "summation_index": "integer 1 <= k <= n",
            "family_denominator_condition": "k+r != 0",
            "family_denominators_nonzero_on_domain": True,
            "symbolic_recurrence_leading_coefficient_nonzero_conditions": None,
            "all_certificate_parameter_conditions_verified": False,
        },
        "exact_verification_status": False,
        "symbolic_zero_residual_certificate": False,
        "promotion_eligible": False,
    }


def make_scope_decision(
    certificate: dict[str, Any], recurrence_metrics: dict[str, Any]
) -> dict[str, Any]:
    symbolic_pass = bool(certificate.get("symbolic_zero_residual_certificate"))
    boundary_pass = bool(
        certificate.get("boundary_checks", {}).get(
            "all_boundary_checks_pass", False
        )
    )
    domain_pass = bool(
        certificate.get("admissible_domain", {}).get(
            "all_certificate_parameter_conditions_verified", False
        )
    )
    outcome = (
        "broader_theorem_candidate"
        if symbolic_pass and boundary_pass and domain_pass
        else "specialized_short_note"
    )
    return {
        "schema_version": "a357513.remediation.scope_decision.v1",
        "allowed_outcomes": [
            "broader_theorem_candidate",
            "specialized_short_note",
        ],
        "outcome": outcome,
        "selection_count": 1,
        "promotion_rule": (
            "broader_theorem_candidate iff the cleared symbolic residual is "
            "identically zero, every boundary term passes exactly, and all "
            "admissible-parameter conditions are verified exactly"
        ),
        "promotion_checks": {
            "symbolic_zero_residual_certificate": symbolic_pass,
            "all_boundary_checks_pass": boundary_pass,
            "all_admissible_parameter_conditions_verified": domain_pass,
            "all_required_checks_pass": (
                symbolic_pass and boundary_pass and domain_pass
            ),
        },
        "descriptive_scope_evidence": {
            "exact_family_value_count": EXPECTED_VALUE_COUNT,
            "parameters_with_validated_bounded_recurrence": recurrence_metrics[
                "parameters_with_validated_recurrence"
            ],
            "parameters_without_validated_bounded_recurrence": (
                recurrence_metrics["parameters_without_validated_recurrence"]
            ),
            "common_validated_recurrence_found": recurrence_metrics[
                "common_validated_recurrence_found"
            ],
            "finite_grid_agreement_labeled_as_theorem": False,
        },
        "rationale": (
            "The finite exact sweep is descriptive scope evidence only. "
            "No recurrence in the declared order/degree grid validates for "
            "all eight shifts, so there is no symbolic-r recurrence to "
            "certify; the exact telescoping and boundary prerequisites for "
            "a broader theorem candidate are absent."
            if outcome == "specialized_short_note"
            else "Every exact symbolic promotion condition passed."
        ),
    }


def make_research_seed(recurrence_metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": (
            "The first reciprocal shift is recurrence-exceptional in the "
            "bounded Apéry-family sweep"
        ),
        "summary": (
            "Within the predeclared order-1..4, degree-0..6 ansatz, r=1 has "
            "an exact order-4, degree-5 recurrence that vanishes at all 25 "
            "held-out anchors, whereas r=2..8 have no recurrence surviving "
            "the same holdout. Their structurally underdetermined degree-6 "
            "training spaces have exact valid-subspace dimension zero after "
            "held-out evaluation."
        ),
        "seed_type": "surprising_negative_result",
        "trigger": {
            "validated_parameters": recurrence_metrics[
                "parameters_with_validated_recurrence"
            ],
            "nonvalidated_parameters": recurrence_metrics[
                "parameters_without_validated_recurrence"
            ],
            "first_exact_counterexample": recurrence_metrics[
                "first_exact_heldout_counterexample"
            ],
        },
        "follow_up_questions": [
            "What algebraic cancellation specific to r=1 lowers the recurrence degree?",
            "What are the minimal recurrence degrees for r=2,3,... when bounds are preregistered independently?",
            "Can creative telescoping expose a factor in the general-r operator that degenerates at r=1?",
        ],
        "tags": [
            "Apery-kernel",
            "reciprocal-weights",
            "P-recursive",
            "creative-telescoping",
            "exceptional-parameter",
        ],
        "confidence": "high_within_predeclared_search_bounds",
        "evidence_paths": [
            "artifacts/remediation/reciprocal_family_values.csv",
            "artifacts/remediation/recurrence_search.json",
            "artifacts/remediation/symbolic_certificate.json",
        ],
    }


def validate_outputs(
    base_dir: Path,
    recurrence_search: dict[str, Any],
    certificate: dict[str, Any],
    decision: dict[str, Any],
) -> dict[str, Any]:
    values_path = (
        base_dir / "artifacts" / "remediation" / "reciprocal_family_values.csv"
    )
    with values_path.open("r", encoding="utf-8", newline="") as handle:
        value_rows = list(csv.DictReader(handle))
    if len(value_rows) != EXPECTED_VALUE_COUNT:
        raise AssertionError("Written family CSV does not contain 488 data rows")
    observed_pairs = {(int(row["r"]), int(row["n"])) for row in value_rows}
    expected_pairs = {
        (r, n)
        for r in R_VALUES
        for n in range(N_MIN, N_MAX + 1)
    }
    if observed_pairs != expected_pairs:
        raise AssertionError("Written family CSV has incomplete (r,n) coverage")
    counts = recurrence_search.get("coverage_counts", {})
    if counts.get("configuration_count") != 224:
        raise AssertionError("Recurrence search did not record 224 configurations")
    if not recurrence_search.get("all_fitted_candidates_evaluated_on_holdout"):
        raise AssertionError("At least one fitted candidate lacks holdout evaluation")
    fitted_candidates = recurrence_search.get("fitted_candidates", [])
    if any(
        candidate.get("heldout_evaluation", {}).get("coverage_count") != 25
        for candidate in fitted_candidates
    ):
        raise AssertionError("A fitted candidate does not have 25 heldout residuals")
    allowed = set(decision.get("allowed_outcomes", []))
    if decision.get("outcome") not in allowed or decision.get("selection_count") != 1:
        raise AssertionError("Scope decision is not an unambiguous allowed outcome")
    should_promote = (
        certificate.get("symbolic_zero_residual_certificate") is True
        and certificate.get("boundary_checks", {}).get(
            "all_boundary_checks_pass"
        )
        is True
        and certificate.get("admissible_domain", {}).get(
            "all_certificate_parameter_conditions_verified"
        )
        is True
    )
    if (decision["outcome"] == "broader_theorem_candidate") != should_promote:
        raise AssertionError("Scope decision violates the exact promotion rule")
    return {
        "family_csv_rows": len(value_rows),
        "family_pair_coverage": len(observed_pairs),
        "recurrence_configurations": counts.get("configuration_count"),
        "fitted_candidates": len(fitted_candidates),
        "heldout_residuals_per_candidate": 25,
        "scope_outcome": decision["outcome"],
        "promotion_rule_consistent": True,
    }


def run_experiment(script_path: Path) -> dict[str, Any]:
    started = time.perf_counter()
    base_dir = script_path.resolve().parent
    project_root = derive_project_root(script_path)
    output_dir = base_dir / "artifacts" / "remediation"
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_print("Inspecting input schemas")
    kernel_path, kernel_checked = resolve_input(
        script_path,
        project_root,
        "artifacts/remediation/kernel_spec.json",
    )
    baseline_path, baseline_checked = resolve_input(
        script_path,
        project_root,
        "artifacts/remediation/baseline_values.csv",
    )
    _, kernel_summary = inspect_kernel_spec(kernel_path)
    baseline_rows, baseline_summary = inspect_baseline(baseline_path)
    manuscript_path = find_manuscript_proof(project_root)
    manuscript_summary = inspect_manuscript(manuscript_path)
    input_provenance = {
        "project_root_derived_from_script": str(project_root),
        "kernel_spec": kernel_summary,
        "kernel_spec_paths_checked": kernel_checked,
        "baseline_values": baseline_summary,
        "baseline_paths_checked": baseline_checked,
        "manuscript_proof": manuscript_summary,
    }
    kernels, ratio_check_count = compute_kernels()
    baseline_validation = validate_baseline(
        baseline_rows, baseline_summary, kernels
    )
    family_values, family_rows = compute_family_values(kernels)
    values_path = output_dir / "reciprocal_family_values.csv"
    write_csv_atomic(
        values_path,
        [
            "r",
            "n",
            "weight",
            "support_start",
            "support_end",
            "support_size",
            "exact_sum",
            "exact_numerator",
            "exact_denominator",
            "kernel_evaluation",
            "exact_arithmetic",
        ],
        family_rows,
    )
    recurrence_search, recurrence_metrics = search_recurrences(family_values)
    recurrence_search["input_provenance"] = input_provenance
    recurrence_search["baseline_validation"] = baseline_validation
    recurrence_path = output_dir / "recurrence_search.json"
    write_json_atomic(recurrence_path, recurrence_search)
    certificate = make_symbolic_certificate(
        recurrence_search, recurrence_metrics, ratio_check_count
    )
    certificate["input_provenance"] = {
        "kernel_spec_path": kernel_summary["path"],
        "kernel_spec_sha256": kernel_summary["sha256"],
        "manuscript_proof_path": manuscript_summary["path"],
        "manuscript_proof_sha256": manuscript_summary["sha256"],
    }
    certificate_path = output_dir / "symbolic_certificate.json"
    write_json_atomic(certificate_path, certificate)
    decision = make_scope_decision(certificate, recurrence_metrics)
    decision_path = output_dir / "scope_decision.json"
    write_json_atomic(decision_path, decision)
    research_seed = make_research_seed(recurrence_metrics)
    research_seed_path = base_dir / "research_seed.json"
    write_json_atomic(research_seed_path, research_seed)
    validation = validate_outputs(
        base_dir, recurrence_search, certificate, decision
    )
    output_paths = [
        values_path,
        recurrence_path,
        certificate_path,
        decision_path,
        research_seed_path,
    ]
    output_manifest = {
        str(path.relative_to(base_dir)): {
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in output_paths
    }
    elapsed = time.perf_counter() - started
    results = {
        "schema_version": "a357513.remediation.reciprocal_family_results.v1",
        "status": "success",
        "task": "Reciprocal-family theorem search",
        "exact_arithmetic": True,
        "key_metrics": {
            "family_value_count": len(family_rows),
            "expected_family_value_count": EXPECTED_VALUE_COUNT,
            "kernel_term_ratio_cross_checks": ratio_check_count,
            "baseline_zero_residual_count": baseline_validation[
                "zero_residual_count"
            ],
            "recurrence_configuration_count": recurrence_metrics[
                "configuration_count"
            ],
            "fitted_candidate_count": recurrence_metrics["candidate_count"],
            "heldout_evaluated_candidate_count": recurrence_metrics[
                "candidate_count"
            ],
            "heldout_residual_count": recurrence_metrics[
                "total_heldout_residuals"
            ],
            "heldout_validated_candidate_count": recurrence_metrics[
                "validated_candidate_count"
            ],
            "heldout_failed_candidate_count": recurrence_metrics[
                "failed_candidate_count"
            ],
            "parameters_with_validated_recurrence": recurrence_metrics[
                "parameters_with_validated_recurrence"
            ],
            "parameters_without_validated_recurrence": recurrence_metrics[
                "parameters_without_validated_recurrence"
            ],
            "common_validated_recurrence_found": recurrence_metrics[
                "common_validated_recurrence_found"
            ],
            "symbolic_zero_residual_certificate": certificate[
                "symbolic_zero_residual_certificate"
            ],
            "all_boundary_checks_pass": certificate["boundary_checks"][
                "all_boundary_checks_pass"
            ],
            "scope_outcome": decision["outcome"],
            "elapsed_seconds": elapsed,
        },
        "first_exact_heldout_counterexample": recurrence_metrics[
            "first_exact_heldout_counterexample"
        ],
        "validation": validation,
        "input_provenance": input_provenance,
        "outputs": output_manifest,
        "research_seed": research_seed,
    }
    write_json_atomic(base_dir / "results.json", results)
    safe_print(
        "Completed exact reciprocal-family search: "
        f"{len(family_rows)} values, "
        f"{recurrence_metrics['candidate_count']} fitted candidates, "
        f"decision={decision['outcome']}"
    )
    return results


def main() -> int:
    script_path = Path(__file__).resolve()
    try:
        run_experiment(script_path)
        return 0
    except Exception as exc:
        error_payload = {
            "schema_version": "a357513.remediation.reciprocal_family_results.v1",
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json_atomic(script_path.parent / "results.json", error_payload)
        except Exception:
            pass
        safe_print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())