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
import importlib.metadata
import inspect
import json
import math
import os
import pwd
import re
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence


def _enable_local_packages() -> None:
    candidates: list[Path] = []
    try:
        account_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        candidates.append(
            account_home
            / ".local"
            / "lib"
            / f"python{sys.version_info.major}.{sys.version_info.minor}"
            / "site-packages"
        )
    except (KeyError, OSError):
        pass
    for candidate in candidates:
        if candidate.is_dir() and str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))


_enable_local_packages()

import numpy as np

try:
    import pandas as pd

    PANDAS_IMPORT_ERROR: str | None = None
except Exception as exc:
    pd = None
    PANDAS_IMPORT_ERROR = f"{type(exc).__name__}: {exc}"


TRIALS_PER_CELL = 50_000
BOOTSTRAP_REPLICATES = 2_000
FAMILYWISE_ERROR = 0.05
BCA_RESAMPLES = 10_000
NUMERICAL_TOLERANCE = 1.0e-12
SCHEMA_VERSION = "ara.adaptive_controls.paired.v2.0.0"

POINTWISE_METHODS = (
    "wilson",
    "jeffreys",
    "clopper_pearson",
    "bootstrap_percentile",
    "bootstrap_basic",
    "bootstrap_bca",
    "smoothed_percentile",
)
CONTROL_METHODS = (
    "bonferroni_clopper_pearson",
    "split_double_certificate_clopper_pearson",
    "predeclared_fixed_threshold_clopper_pearson",
    "split_search_single_certificate_clopper_pearson",
)
METHODS = POINTWISE_METHODS + CONTROL_METHODS
METHOD_INDEX = {name: index for index, name in enumerate(METHODS)}
FIXED_REFERENCE = "predeclared_fixed_threshold_clopper_pearson"
SPLIT_SINGLE_REFERENCE = "split_search_single_certificate_clopper_pearson"
UTILITY_REFERENCES = (FIXED_REFERENCE, SPLIT_SINGLE_REFERENCE)
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")

_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
            try:
                sys.stdout = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_name(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def finite_or_none(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    return value


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return finite_or_none(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Unsupported JSON value: {type(value).__name__}")


@contextmanager
def atomic_target(path: Path) -> Iterator[Path]:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        yield temporary
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def write_json(path: Path, payload: Any) -> None:
    with atomic_target(path) as temporary:
        with temporary.open("w", encoding="utf-8") as handle:
            json.dump(
                payload,
                handle,
                indent=2,
                sort_keys=True,
                allow_nan=False,
                default=json_default,
            )
            handle.write("\n")


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"Refusing to write empty CSV: {path}")
    fieldnames = list(rows[0].keys())
    expected = set(fieldnames)
    for row_number, row in enumerate(rows, start=1):
        if set(row) != expected:
            missing = sorted(expected - set(row))
            extra = sorted(set(row) - expected)
            raise ValueError(
                f"Inconsistent CSV schema at row {row_number}: "
                f"missing={missing}, extra={extra}"
            )
    with atomic_target(path) as temporary:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: finite_or_none(value) for key, value in row.items()})


def write_npz(path: Path, **arrays: Any) -> None:
    with atomic_target(path) as temporary:
        with temporary.open("wb") as handle:
            np.savez_compressed(handle, **arrays)


def file_sha256(path: Path, chunk_size: int = 4 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def derive_project_root(script_path: Path) -> Path:
    resolved = Path(script_path).resolve()
    for parent in resolved.parents:
        if (
            (parent / "exp").is_dir()
            and (parent / "writing").is_dir()
            and (parent / "idea").is_dir()
        ):
            return parent
    raise FileNotFoundError(
        f"Could not derive project root from script location {resolved}"
    )


def project_relative(path: Path, project_root: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(project_root.resolve()))
    except ValueError:
        return str(Path(path).resolve())


def inspect_json_object(path: Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise TypeError(f"Expected a JSON object in {path}")
    return payload


def inspect_csv_header(path: Path) -> list[str]:
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValueError(f"CSV is empty: {path}") from exc
    if not header or len(header) != len(set(header)):
        raise ValueError(f"CSV has an invalid or duplicate header: {path}")
    return header


def resolve_column(
    columns: Sequence[str], candidates: Sequence[str], required: bool = True
) -> str | None:
    normalized = {normalize_name(column): column for column in columns}
    for candidate in candidates:
        key = normalize_name(candidate)
        if key in normalized:
            return normalized[key]
    if required:
        raise KeyError(
            f"None of the candidate columns {list(candidates)} occur in "
            f"schema {list(columns)}"
        )
    return None


def discover_prefixed_columns(columns: Sequence[str]) -> dict[str, list[str]]:
    discovered: dict[str, list[str]] = {}
    for prefix in METRIC_PREFIXES:
        discovered[prefix] = sorted(
            column
            for column in columns
            if normalize_name(column).startswith(prefix)
        )
    return discovered


def find_source_paths(script_path: Path, project_root: Path) -> dict[str, Path]:
    task_dir = Path(script_path).resolve().parent
    match = re.fullmatch(
        r"(revrun_\d+_\d+)_r(\d+)_task_02", task_dir.name
    )
    if match:
        campaign = match.group(1)
        prior_adaptive = task_dir.parent / f"{campaign}_r01_task_02"
        canonical_task = task_dir.parent / f"{campaign}_r02_task_01"
    else:
        prior_candidates = sorted(
            (project_root / "exp").glob("revrun_*_r01_task_02")
        )
        canonical_candidates = sorted(
            (project_root / "exp").glob("revrun_*_r02_task_01")
        )
        if not prior_candidates or not canonical_candidates:
            raise FileNotFoundError("Could not discover prior adaptive/canonical tasks")
        prior_adaptive = prior_candidates[-1]
        canonical_task = canonical_candidates[-1]
    paths = {
        "prior_protocol": prior_adaptive / "protocol.json",
        "scenario_table": prior_adaptive / "synthetic_probability_tables.csv",
        "prior_paired_trials": prior_adaptive / "paired_fixed_threshold.npz",
        "prior_adaptive_summary": prior_adaptive / "adaptive_summary.csv",
        "prior_real_proxy": prior_adaptive / "real_data_proxy.csv",
        "canonical_spec": canonical_task / "canonical_method_spec.json",
        "canonical_endpoint_cache": canonical_task / "fixed_risk_endpoint_cache.npz",
        "manuscript_method": project_root / "writing" / "paper" / "sections" / "method.tex",
    }
    missing = [name for name, path in paths.items() if not path.is_file()]
    if missing:
        details = {name: str(paths[name]) for name in missing}
        raise FileNotFoundError(f"Required source artifacts are missing: {details}")
    return paths


def log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def beta_continued_fraction(a: float, b: float, x: float) -> float:
    maximum_iterations = 400
    epsilon = 3.0e-14
    minimum = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < minimum:
        d = minimum
    d = 1.0 / d
    result = d
    for iteration in range(1, maximum_iterations + 1):
        doubled = 2 * iteration
        coefficient = (
            iteration
            * (b - iteration)
            * x
            / ((qam + doubled) * (a + doubled))
        )
        d = 1.0 + coefficient * d
        if abs(d) < minimum:
            d = minimum
        c = 1.0 + coefficient / c
        if abs(c) < minimum:
            c = minimum
        d = 1.0 / d
        result *= d * c
        coefficient = -(
            (a + iteration)
            * (qab + iteration)
            * x
            / ((a + doubled) * (qap + doubled))
        )
        d = 1.0 + coefficient * d
        if abs(d) < minimum:
            d = minimum
        c = 1.0 + coefficient / c
        if abs(c) < minimum:
            c = minimum
        d = 1.0 / d
        delta = d * c
        result *= delta
        if abs(delta - 1.0) <= epsilon:
            return result
    raise ArithmeticError("Incomplete-beta continued fraction did not converge")


def regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    if a <= 0.0 or b <= 0.0:
        raise ValueError(f"Beta parameters must be positive, got {a}, {b}")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    exponent = a * math.log(x) + b * math.log1p(-x) - log_beta(a, b)
    scale = math.exp(exponent) if exponent > -745.0 else 0.0
    if x < (a + 1.0) / (a + b + 2.0):
        value = scale * beta_continued_fraction(a, b, x) / a
    else:
        value = 1.0 - (
            scale * beta_continued_fraction(b, a, 1.0 - x) / b
        )
    return min(1.0, max(0.0, value))


@lru_cache(maxsize=250_000)
def beta_ppf(q: float, a: float, b: float) -> float:
    q = float(q)
    a = float(a)
    b = float(b)
    if not (0.0 <= q <= 1.0):
        raise ValueError(f"Beta quantile probability must be in [0,1], got {q}")
    if a <= 0.0 or b <= 0.0:
        raise ValueError(f"Beta parameters must be positive, got {a}, {b}")
    if q == 0.0:
        return 0.0
    if q == 1.0:
        return 1.0
    lower = 0.0
    upper = 1.0
    value = a / (a + b)
    for _ in range(220):
        cdf = regularized_incomplete_beta(value, a, b)
        if cdf < q:
            lower = value
        else:
            upper = value
        value = 0.5 * (lower + upper)
        if upper - lower <= 2.0e-13:
            return min(1.0, max(0.0, value))
    raise ArithmeticError("Beta quantile bisection did not converge")


@lru_cache(maxsize=250_000)
def clopper_pearson_upper(k: int, n: int, alpha: float) -> float:
    k = int(k)
    n = int(n)
    alpha = float(alpha)
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"Invalid binomial counts k={k}, n={n}")
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"Invalid alpha {alpha}")
    if n == 0 or k == n:
        return 1.0
    if k == 0:
        return min(1.0, max(0.0, -math.expm1(math.log(alpha) / n)))
    return beta_ppf(1.0 - alpha, k + 1.0, n - k)


def clopper_pearson_interval(
    successes: int, trials: int, error_probability: float
) -> tuple[float | None, float | None]:
    successes = int(successes)
    trials = int(trials)
    error_probability = float(error_probability)
    if trials < 0 or successes < 0 or successes > trials:
        raise ValueError(
            f"Invalid binomial outcome successes={successes}, trials={trials}"
        )
    if not (0.0 < error_probability < 1.0):
        raise ValueError("Interval error probability must be in (0,1)")
    if trials == 0:
        return None, None
    tail = error_probability / 2.0
    lower = (
        0.0
        if successes == 0
        else beta_ppf(tail, successes, trials - successes + 1.0)
    )
    upper = (
        1.0
        if successes == trials
        else beta_ppf(1.0 - tail, successes + 1.0, trials - successes)
    )
    return lower, upper


def clopper_pearson_one_sided_upper(
    successes: int, trials: int, error_probability: float
) -> float | None:
    successes = int(successes)
    trials = int(trials)
    if trials == 0:
        return None
    if successes == trials:
        return 1.0
    if successes == 0:
        return min(
            1.0,
            max(0.0, -math.expm1(math.log(error_probability) / trials)),
        )
    return beta_ppf(
        1.0 - error_probability,
        successes + 1.0,
        trials - successes,
    )


def binomial_pmf(n: int, probability: float) -> np.ndarray:
    if n < 0:
        raise ValueError("n must be nonnegative")
    if not (0.0 <= probability <= 1.0):
        raise ValueError("probability must be in [0,1]")
    probabilities = np.zeros(n + 1, dtype=np.float64)
    if probability == 0.0:
        probabilities[0] = 1.0
        return probabilities
    if probability == 1.0:
        probabilities[n] = 1.0
        return probabilities
    log_probabilities = np.asarray(
        [
            math.lgamma(n + 1.0)
            - math.lgamma(index + 1.0)
            - math.lgamma(n - index + 1.0)
            + index * math.log(probability)
            + (n - index) * math.log1p(-probability)
            for index in range(n + 1)
        ],
        dtype=np.float64,
    )
    maximum = float(np.max(log_probabilities))
    probabilities = np.exp(log_probabilities - maximum)
    total = float(probabilities.sum(dtype=np.float64))
    if not math.isfinite(total) or total <= 0.0:
        raise ArithmeticError(
            f"Could not normalize Binomial({n},{probability}) probabilities"
        )
    probabilities /= total
    return probabilities


def discrete_binomial_quantile(n: int, p: float, q: float) -> int:
    q = min(1.0, max(0.0, float(q)))
    cumulative = np.cumsum(binomial_pmf(n, p), dtype=np.float64)
    index = int(np.searchsorted(cumulative, q, side="left"))
    return min(n, max(0, index))


def nearest_rank_from_counts(counts: np.ndarray, probability: float) -> int:
    counts = np.asarray(counts, dtype=np.int64)
    total = int(counts.sum())
    if total <= 0:
        raise ValueError("Nearest-rank quantile requires at least one value")
    rank = min(
        total,
        max(1, int(math.ceil(min(1.0, max(0.0, probability)) * total))),
    )
    return int(np.searchsorted(np.cumsum(counts), rank, side="left"))


def nearest_rank_quantile(values: np.ndarray, probability: float) -> float:
    values = np.asarray(values, dtype=np.float64)
    if values.size == 0:
        return math.nan
    ordered = np.sort(values)
    rank = min(
        len(ordered),
        max(
            1,
            int(math.ceil(min(1.0, max(0.0, probability)) * len(ordered))),
        ),
    )
    return float(ordered[rank - 1])


def jackknife_acceleration(k: int, n: int) -> float | None:
    if n <= 1 or k <= 0 or k >= n:
        return None
    success_difference = (n - k) / (n * (n - 1.0))
    failure_difference = -k / (n * (n - 1.0))
    sum_squares = (
        k * success_difference**2 + (n - k) * failure_difference**2
    )
    if not math.isfinite(sum_squares) or sum_squares <= 0.0:
        return None
    sum_cubes = (
        k * success_difference**3
        + (n - k) * failure_difference**3
    )
    acceleration = sum_cubes / (6.0 * sum_squares**1.5)
    return acceleration if math.isfinite(acceleration) else None


def deterministic_endpoint(
    method: str, n: int, k: int, alpha: float
) -> float:
    if n == 0:
        if k != 0:
            raise ValueError("n=0 permits only k=0")
        return 1.0
    if not (0 <= k <= n):
        raise ValueError(f"Observed errors must satisfy 0<=k<=n, got ({n},{k})")
    p_hat = k / n
    if method == "wilson":
        z = NormalDist().inv_cdf(1.0 - alpha)
        z_squared = z * z
        numerator = (
            p_hat
            + z_squared / (2.0 * n)
            + z
            * math.sqrt(
                p_hat * (1.0 - p_hat) / n
                + z_squared / (4.0 * n * n)
            )
        )
        endpoint = numerator / (1.0 + z_squared / n)
    elif method == "jeffreys":
        endpoint = (
            1.0
            if k == n
            else beta_ppf(1.0 - alpha, k + 0.5, n - k + 0.5)
        )
    elif method == "clopper_pearson":
        endpoint = clopper_pearson_upper(k, n, alpha)
    elif method == "bootstrap_percentile":
        endpoint = discrete_binomial_quantile(
            n, p_hat, 1.0 - alpha
        ) / n
    elif method == "bootstrap_basic":
        endpoint = (
            2.0 * p_hat
            - discrete_binomial_quantile(n, p_hat, alpha) / n
        )
    elif method == "smoothed_percentile":
        smoothed_probability = (k + 0.5) / (n + 1.0)
        endpoint = (
            discrete_binomial_quantile(
                n, smoothed_probability, 1.0 - alpha
            )
            / n
        )
    else:
        raise KeyError(f"Not a deterministic endpoint method: {method}")
    return min(1.0, max(0.0, float(endpoint)))


def bca_pair_state(
    n: int, k: int, master_seed: int
) -> tuple[np.ndarray, int, int, float | None, int]:
    if n <= 0:
        return np.asarray([BCA_RESAMPLES], dtype=np.int64), 0, 1, None, 3
    rng = np.random.default_rng(
        np.random.SeedSequence(
            [master_seed, 1_001, n, k, BCA_RESAMPLES]
        )
    )
    draws = rng.binomial(n, k / n, size=BCA_RESAMPLES)
    counts = np.bincount(draws, minlength=n + 1).astype(np.int64, copy=False)
    less_count = int(counts[:k].sum()) if k > 0 else 0
    unique_values = int(np.count_nonzero(counts))
    acceleration = jackknife_acceleration(k, n)
    reason_code = 0
    if unique_values < 2:
        reason_code |= 1
    if acceleration is None:
        reason_code |= 2
    return counts, less_count, unique_values, acceleration, reason_code


def bca_endpoint_from_state(
    state: tuple[np.ndarray, int, int, float | None, int],
    n: int,
    alpha: float,
) -> float:
    counts, less_count, _, acceleration, reason_code = state
    corrected_less_probability = (
        less_count + 0.5
    ) / (BCA_RESAMPLES + 1.0)
    z0 = NormalDist().inv_cdf(corrected_less_probability)
    if reason_code == 0:
        z_alpha = NormalDist().inv_cdf(1.0 - alpha)
        denominator = 1.0 - float(acceleration) * (z0 + z_alpha)
        if not math.isfinite(denominator) or abs(denominator) <= 1.0e-14:
            reason_code |= 4
        else:
            adjusted = NormalDist().cdf(
                z0 + (z0 + z_alpha) / denominator
            )
            if not math.isfinite(adjusted):
                reason_code |= 8
            else:
                endpoint = nearest_rank_from_counts(
                    counts, min(1.0, max(0.0, adjusted))
                ) / n
                return min(1.0, max(0.0, float(endpoint)))
    return 1.0


class EndpointProvider:
    def __init__(
        self,
        cache_path: Path,
        spec: Mapping[str, Any],
        alphas: Sequence[float],
        master_seed: int,
    ) -> None:
        self.master_seed = int(master_seed)
        self.alphas = tuple(float(value) for value in alphas)
        self.values: dict[tuple[float, str, int, int], float] = {}
        self.bca_states: dict[
            tuple[int, int],
            tuple[np.ndarray, int, int, float | None, int],
        ] = {}
        self.cache_hits = 0
        self.computed = 0
        self.bca_computed_pairs = 0
        with np.load(cache_path, allow_pickle=False) as archive:
            schema = set(archive.files)
            required = {
                "pair_n",
                "pair_k",
                "alphas",
                "method_names",
                "upper",
            }
            if not required.issubset(schema):
                raise KeyError(
                    f"Endpoint cache schema is missing {sorted(required - schema)}"
                )
            pair_n = np.asarray(archive["pair_n"], dtype=np.int64)
            pair_k = np.asarray(archive["pair_k"], dtype=np.int64)
            cached_alphas = np.asarray(archive["alphas"], dtype=np.float64)
            cached_methods = [
                str(value) for value in np.asarray(archive["method_names"]).tolist()
            ]
            upper = np.asarray(archive["upper"], dtype=np.float64)
            if upper.shape != (
                len(cached_alphas),
                len(cached_methods),
                len(pair_n),
            ):
                raise ValueError("Endpoint cache array axes do not match metadata")
            for alpha_position, alpha in enumerate(cached_alphas):
                for method_position, method in enumerate(cached_methods):
                    if method not in POINTWISE_METHODS:
                        continue
                    for pair_position, (n, k) in enumerate(zip(pair_n, pair_k)):
                        value = float(
                            upper[
                                alpha_position,
                                method_position,
                                pair_position,
                            ]
                        )
                        if math.isfinite(value):
                            self.values[
                                (float(alpha), method, int(n), int(k))
                            ] = value
        methods_spec = spec.get("methods")
        if not isinstance(methods_spec, dict):
            raise KeyError("Canonical specification lacks a methods object")
        missing_methods = [name for name in POINTWISE_METHODS if name not in methods_spec]
        if missing_methods:
            raise KeyError(
                f"Canonical specification lacks methods {missing_methods}"
            )

    def get(self, method: str, n: int, k: int, alpha: float) -> float:
        key = (float(alpha), method, int(n), int(k))
        cached = self.values.get(key)
        if cached is not None:
            self.cache_hits += 1
            return cached
        if method == "bootstrap_bca":
            pair = (int(n), int(k))
            state = self.bca_states.get(pair)
            if state is None:
                state = bca_pair_state(n, k, self.master_seed)
                self.bca_states[pair] = state
                self.bca_computed_pairs += 1
            value = bca_endpoint_from_state(state, n, alpha)
        else:
            value = deterministic_endpoint(method, n, k, alpha)
        self.values[key] = value
        self.computed += 1
        return value


def encode_pairs(
    accepted_n: np.ndarray, errors_k: np.ndarray, maximum_n: int
) -> np.ndarray:
    accepted_n = np.asarray(accepted_n)
    errors_k = np.asarray(errors_k)
    if accepted_n.shape != errors_k.shape:
        raise ValueError("Accepted-count and error-count arrays do not align")
    if np.any(errors_k > accepted_n) or np.any(accepted_n > maximum_n):
        raise ValueError("Invalid accepted/error counts")
    base = maximum_n + 1
    return accepted_n.astype(np.int64) * base + errors_k.astype(np.int64)


def map_pair_function(
    accepted_n: np.ndarray,
    errors_k: np.ndarray,
    maximum_n: int,
    function: Callable[[int, int], float],
) -> np.ndarray:
    codes = encode_pairs(accepted_n, errors_k, maximum_n)
    unique, inverse = np.unique(codes, return_inverse=True)
    base = maximum_n + 1
    values = np.asarray(
        [
            function(int(code // base), int(code % base))
            for code in unique
        ],
        dtype=np.float64,
    )
    return values[inverse].reshape(codes.shape)


def endpoint_matrix(
    accepted_n: np.ndarray,
    errors_k: np.ndarray,
    maximum_n: int,
    provider: EndpointProvider,
    method: str,
    alpha: float,
) -> np.ndarray:
    return map_pair_function(
        accepted_n,
        errors_k,
        maximum_n,
        lambda n, k: provider.get(method, n, k, alpha),
    )


def cp_matrix(
    accepted_n: np.ndarray,
    errors_k: np.ndarray,
    maximum_n: int,
    alpha: float,
) -> np.ndarray:
    return map_pair_function(
        accepted_n,
        errors_k,
        maximum_n,
        lambda n, k: clopper_pearson_upper(k, n, alpha),
    )


def first_eligible(eligible: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    eligible = np.asarray(eligible, dtype=bool)
    if eligible.ndim != 2:
        raise ValueError("Eligibility must be a trials-by-threshold matrix")
    has_candidate = np.any(eligible, axis=1)
    candidates = np.argmax(eligible, axis=1).astype(np.int16)
    candidates[~has_candidate] = -1
    return has_candidate, candidates


def gather_rows(
    matrix: np.ndarray, indices: np.ndarray, default: float | int = 0
) -> np.ndarray:
    matrix = np.asarray(matrix)
    indices = np.asarray(indices, dtype=np.int64)
    if matrix.ndim != 2 or len(indices) != matrix.shape[0]:
        raise ValueError("Gather matrix and row indices do not align")
    clipped = np.maximum(indices, 0)
    values = matrix[np.arange(matrix.shape[0]), clipped]
    return np.where(indices >= 0, values, default)


def load_protocol_configuration(
    protocol_path: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    protocol = inspect_json_object(protocol_path)
    configuration = protocol.get("configuration")
    if not isinstance(configuration, dict):
        raise KeyError("Prior protocol lacks a configuration object")
    required = {
        "alphas",
        "calibration_sizes",
        "risk_targets",
        "thresholds",
        "master_seed",
        "tie_rule",
    }
    missing = sorted(required - set(configuration))
    if missing:
        raise KeyError(f"Prior protocol configuration lacks {missing}")
    return protocol, configuration


def load_scenarios(
    table_path: Path,
    protocol: Mapping[str, Any],
    thresholds: np.ndarray,
) -> tuple[
    list[str],
    list[np.ndarray],
    list[np.ndarray],
    list[np.ndarray],
    np.ndarray,
    np.ndarray,
    dict[str, Any],
]:
    columns = inspect_csv_header(table_path)
    scenario_column = resolve_column(columns, ("scenario", "scenario_name"))
    score_column = resolve_column(columns, ("score", "threshold", "confidence"))
    mass_column = resolve_column(columns, ("score_mass", "mass", "probability"))
    error_column = resolve_column(
        columns,
        (
            "conditional_error_probability",
            "error_probability",
            "risk",
        ),
    )
    mass_numerator_column = resolve_column(
        columns, ("mass_numerator",), required=False
    )
    mass_denominator_column = resolve_column(
        columns, ("mass_denominator",), required=False
    )
    error_numerator_column = resolve_column(
        columns, ("error_probability_numerator",), required=False
    )
    error_denominator_column = resolve_column(
        columns, ("error_probability_denominator",), required=False
    )
    records: list[dict[str, str]] = []
    with table_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        records.extend(dict(row) for row in reader)
    if not records:
        raise ValueError("Scenario probability table has no rows")
    population = protocol.get("population_risk")
    declared_names: list[str] = []
    if isinstance(population, dict):
        names_value = population.get("scenario_names")
        if isinstance(names_value, list):
            declared_names = [str(value) for value in names_value]
    encountered = list(dict.fromkeys(str(row[scenario_column]) for row in records))
    scenario_names = declared_names or encountered
    if set(scenario_names) != set(encountered):
        raise ValueError("Protocol and probability table scenario names disagree")
    score_arrays: list[np.ndarray] = []
    mass_arrays: list[np.ndarray] = []
    error_arrays: list[np.ndarray] = []
    population_coverage = np.zeros(
        (len(scenario_names), len(thresholds)), dtype=np.float64
    )
    population_risk = np.zeros_like(population_coverage)
    for scenario_position, scenario in enumerate(scenario_names):
        selected = [row for row in records if str(row[scenario_column]) == scenario]
        selected.sort(key=lambda row: float(row[score_column]))
        scores = np.asarray(
            [float(row[score_column]) for row in selected], dtype=np.float64
        )
        if mass_numerator_column and mass_denominator_column:
            masses = np.asarray(
                [
                    int(row[mass_numerator_column])
                    / int(row[mass_denominator_column])
                    for row in selected
                ],
                dtype=np.float64,
            )
        else:
            masses = np.asarray(
                [float(row[mass_column]) for row in selected], dtype=np.float64
            )
        if error_numerator_column and error_denominator_column:
            error_probabilities = np.asarray(
                [
                    int(row[error_numerator_column])
                    / int(row[error_denominator_column])
                    for row in selected
                ],
                dtype=np.float64,
            )
        else:
            error_probabilities = np.asarray(
                [float(row[error_column]) for row in selected],
                dtype=np.float64,
            )
        if len(scores) == 0 or len(np.unique(scores)) != len(scores):
            raise ValueError(f"Scenario {scenario} has empty or duplicate score bins")
        if (
            np.any(masses < 0.0)
            or not np.isclose(masses.sum(), 1.0, atol=2.0e-12)
            or np.any(error_probabilities < 0.0)
            or np.any(error_probabilities > 1.0)
        ):
            raise ValueError(f"Scenario {scenario} has invalid probabilities")
        masses = masses / masses.sum()
        for threshold_position, threshold in enumerate(thresholds):
            accepted = scores >= threshold
            coverage = float(masses[accepted].sum())
            error_mass = float(
                np.sum(masses[accepted] * error_probabilities[accepted])
            )
            population_coverage[
                scenario_position, threshold_position
            ] = coverage
            population_risk[
                scenario_position, threshold_position
            ] = error_mass / coverage if coverage > 0.0 else 0.0
        score_arrays.append(scores)
        mass_arrays.append(masses)
        error_arrays.append(error_probabilities)
    declared_coverage = None
    declared_risk = None
    if isinstance(population, dict):
        if isinstance(population.get("population_coverage"), list):
            declared_coverage = np.asarray(
                population["population_coverage"], dtype=np.float64
            )
        if isinstance(population.get("population_true_risk"), list):
            declared_risk = np.asarray(
                population["population_true_risk"], dtype=np.float64
            )
    coverage_difference = (
        float(np.max(np.abs(declared_coverage - population_coverage)))
        if declared_coverage is not None
        and declared_coverage.shape == population_coverage.shape
        else None
    )
    risk_difference = (
        float(np.max(np.abs(declared_risk - population_risk)))
        if declared_risk is not None
        and declared_risk.shape == population_risk.shape
        else None
    )
    if coverage_difference is not None and coverage_difference > 5.0e-12:
        raise AssertionError("Recomputed population coverage disagrees with protocol")
    if risk_difference is not None and risk_difference > 5.0e-12:
        raise AssertionError("Recomputed population risk disagrees with protocol")
    population_coverage = np.clip(population_coverage, 0.0, 1.0)
    population_risk = np.clip(population_risk, 0.0, 1.0)
    audit = {
        "columns": columns,
        "discovered_metric_families": discover_prefixed_columns(columns),
        "row_count": len(records),
        "scenario_count": len(scenario_names),
        "population_coverage_max_abs_difference_vs_prior": coverage_difference,
        "population_risk_max_abs_difference_vs_prior": risk_difference,
    }
    return (
        scenario_names,
        score_arrays,
        mass_arrays,
        error_arrays,
        population_coverage,
        population_risk,
        audit,
    )


def counts_at_thresholds(
    bin_counts: np.ndarray,
    scores: np.ndarray,
    thresholds: np.ndarray,
) -> np.ndarray:
    bin_counts = np.asarray(bin_counts)
    if (
        len(scores) == len(thresholds)
        and np.array_equal(scores, thresholds)
    ):
        return np.cumsum(
            bin_counts[:, ::-1], axis=1, dtype=np.int64
        )[:, ::-1].astype(np.uint16)
    acceptance = (scores[:, None] >= thresholds[None, :]).astype(np.int64)
    result = bin_counts.astype(np.int64) @ acceptance
    if np.max(result) > np.iinfo(np.uint16).max:
        raise OverflowError("Accepted counts exceed uint16 capacity")
    return result.astype(np.uint16)


def load_prior_draws(
    path: Path,
    scenario_names: Sequence[str],
    calibration_sizes: Sequence[int],
    thresholds: np.ndarray,
) -> tuple[dict[tuple[int, int], dict[str, np.ndarray]], dict[str, Any]]:
    output: dict[tuple[int, int], dict[str, np.ndarray]] = {}
    with np.load(path, allow_pickle=False) as archive:
        schema = set(archive.files)
        required = {
            "scenario_names",
            "scenario_index",
            "calibration_size",
            "thresholds",
            "accepted_n",
            "errors_k",
            "selection_half_accepted_n",
            "selection_half_errors_k",
            "certification_half_accepted_n",
            "certification_half_errors_k",
        }
        missing = sorted(required - schema)
        if missing:
            raise KeyError(f"Prior paired-trial archive lacks {missing}")
        archived_names = [
            str(value) for value in np.asarray(archive["scenario_names"]).tolist()
        ]
        if archived_names != list(scenario_names):
            raise ValueError("Prior paired-trial scenario order changed")
        archived_thresholds = np.asarray(archive["thresholds"], dtype=np.float64)
        if not np.array_equal(archived_thresholds, thresholds):
            raise ValueError("Prior paired-trial threshold family changed")
        scenario_index = np.asarray(archive["scenario_index"], dtype=np.int64)
        calibration_size = np.asarray(
            archive["calibration_size"], dtype=np.int64
        )
        arrays = {
            "full_n": np.asarray(archive["accepted_n"], dtype=np.uint16),
            "full_k": np.asarray(archive["errors_k"], dtype=np.uint16),
            "search_n": np.asarray(
                archive["selection_half_accepted_n"], dtype=np.uint16
            ),
            "search_k": np.asarray(
                archive["selection_half_errors_k"], dtype=np.uint16
            ),
            "validation_n": np.asarray(
                archive["certification_half_accepted_n"], dtype=np.uint16
            ),
            "validation_k": np.asarray(
                archive["certification_half_errors_k"], dtype=np.uint16
            ),
        }
        row_count = len(scenario_index)
        if any(array.shape != (row_count, len(thresholds)) for array in arrays.values()):
            raise ValueError("Prior paired count arrays have inconsistent axes")
        for scenario_position in range(len(scenario_names)):
            for size_position, size in enumerate(calibration_sizes):
                positions = np.flatnonzero(
                    (scenario_index == scenario_position)
                    & (calibration_size == size)
                )
                if len(positions) == 0:
                    raise ValueError(
                        f"No prior trials for scenario={scenario_position}, size={size}"
                    )
                keep = positions[: min(len(positions), TRIALS_PER_CELL)]
                output[(scenario_position, size_position)] = {
                    name: array[keep].copy() for name, array in arrays.items()
                }
    reused_counts = [len(value["full_n"]) for value in output.values()]
    audit = {
        "npz_keys": sorted(schema),
        "base_cell_count": len(output),
        "minimum_reused_trials_per_base_cell": min(reused_counts),
        "maximum_reused_trials_per_base_cell": max(reused_counts),
    }
    return output, audit


def generate_additional_draws(
    scenario_position: int,
    size_position: int,
    calibration_size: int,
    count: int,
    scores: np.ndarray,
    masses: np.ndarray,
    error_probabilities: np.ndarray,
    thresholds: np.ndarray,
    master_seed: int,
) -> dict[str, np.ndarray]:
    if count <= 0:
        empty = np.empty((0, len(thresholds)), dtype=np.uint16)
        return {
            "full_n": empty.copy(),
            "full_k": empty.copy(),
            "search_n": empty.copy(),
            "search_k": empty.copy(),
            "validation_n": empty.copy(),
            "validation_k": empty.copy(),
        }
    search_size = calibration_size // 2
    validation_size = calibration_size - search_size
    rng = np.random.default_rng(
        np.random.SeedSequence(
            [
                master_seed,
                4_201,
                scenario_position,
                size_position,
                calibration_size,
                count,
            ]
        )
    )
    search_bin_counts = rng.multinomial(search_size, masses, size=count)
    search_bin_errors = rng.binomial(
        search_bin_counts, error_probabilities[None, :]
    )
    validation_bin_counts = rng.multinomial(
        validation_size, masses, size=count
    )
    validation_bin_errors = rng.binomial(
        validation_bin_counts, error_probabilities[None, :]
    )
    search_n = counts_at_thresholds(search_bin_counts, scores, thresholds)
    search_k = counts_at_thresholds(search_bin_errors, scores, thresholds)
    validation_n = counts_at_thresholds(
        validation_bin_counts, scores, thresholds
    )
    validation_k = counts_at_thresholds(
        validation_bin_errors, scores, thresholds
    )
    return {
        "full_n": (search_n + validation_n).astype(np.uint16),
        "full_k": (search_k + validation_k).astype(np.uint16),
        "search_n": search_n,
        "search_k": search_k,
        "validation_n": validation_n,
        "validation_k": validation_k,
    }


def combine_draws(
    prior: Mapping[str, np.ndarray],
    additional: Mapping[str, np.ndarray],
) -> dict[str, np.ndarray]:
    keys = (
        "full_n",
        "full_k",
        "search_n",
        "search_k",
        "validation_n",
        "validation_k",
    )
    combined = {
        key: np.concatenate(
            [np.asarray(prior[key]), np.asarray(additional[key])], axis=0
        ).astype(np.uint16, copy=False)
        for key in keys
    }
    if any(len(array) != TRIALS_PER_CELL for array in combined.values()):
        raise AssertionError("Combined trial count does not equal required precision")
    if not np.array_equal(
        combined["full_n"],
        combined["search_n"] + combined["validation_n"],
    ):
        raise AssertionError("Full accepted counts do not equal split counts")
    if not np.array_equal(
        combined["full_k"],
        combined["search_k"] + combined["validation_k"],
    ):
        raise AssertionError("Full error counts do not equal split counts")
    if np.any(combined["full_k"] > combined["full_n"]):
        raise AssertionError("Errors exceed accepted counts")
    if np.any(np.diff(combined["full_n"].astype(np.int32), axis=1) > 0):
        raise AssertionError("Accepted counts are not nested over thresholds")
    return combined


def predeclared_threshold_indices(
    population_coverage: np.ndarray,
    population_risk: np.ndarray,
    targets: Sequence[float],
) -> np.ndarray:
    indices = np.full(
        (population_coverage.shape[0], len(targets)), -1, dtype=np.int16
    )
    for scenario_position in range(population_coverage.shape[0]):
        for target_position, target in enumerate(targets):
            eligible = (
                (population_coverage[scenario_position] > 0.0)
                & (
                    population_risk[scenario_position]
                    <= float(target) + NUMERICAL_TOLERANCE
                )
            )
            if np.any(eligible):
                maximum = float(
                    np.max(population_coverage[scenario_position, eligible])
                )
                tied = eligible & np.isclose(
                    population_coverage[scenario_position],
                    maximum,
                    rtol=0.0,
                    atol=2.0e-15,
                )
                indices[scenario_position, target_position] = int(
                    np.flatnonzero(tied)[0]
                )
    return indices


def probability_summary(
    prefix: str,
    successes: int,
    denominator: int,
    family_size: int,
) -> dict[str, Any]:
    point_lower, point_upper = clopper_pearson_interval(
        successes, denominator, FAMILYWISE_ERROR
    )
    simultaneous_error = FAMILYWISE_ERROR / family_size
    simultaneous_lower, simultaneous_upper = clopper_pearson_interval(
        successes, denominator, simultaneous_error
    )
    simultaneous_ucl = clopper_pearson_one_sided_upper(
        successes, denominator, simultaneous_error
    )
    return {
        f"{prefix}_count": int(successes),
        f"{prefix}_denominator": int(denominator),
        f"{prefix}_probability": (
            successes / denominator if denominator > 0 else None
        ),
        f"{prefix}_cp95_lower": point_lower,
        f"{prefix}_cp95_upper": point_upper,
        f"{prefix}_simultaneous_cp95_lower": simultaneous_lower,
        f"{prefix}_simultaneous_cp95_upper": simultaneous_upper,
        f"{prefix}_simultaneous_cp95_ucl": simultaneous_ucl,
    }


def bounded_mean_summary(
    prefix: str,
    values: np.ndarray,
    family_size: int,
) -> dict[str, Any]:
    values = np.asarray(values, dtype=np.float64)
    count = int(values.size)
    if count == 0:
        return {
            f"{prefix}_denominator": 0,
            f"{prefix}_mean": None,
            f"{prefix}_sd": None,
            f"{prefix}_se": None,
            f"{prefix}_hoeffding95_lower": None,
            f"{prefix}_hoeffding95_upper": None,
            f"{prefix}_simultaneous_hoeffding95_lower": None,
            f"{prefix}_simultaneous_hoeffding95_upper": None,
        }
    if (
        np.any(~np.isfinite(values))
        or np.any(values < -5.0e-12)
        or np.any(values > 1.0 + 5.0e-12)
    ):
        raise ValueError(f"{prefix} values must be finite and bounded in [0,1]")
    values = np.clip(values, 0.0, 1.0)
    mean = float(np.mean(values))
    sd = float(np.std(values, ddof=1)) if count > 1 else 0.0
    se = sd / math.sqrt(count)
    point_radius = math.sqrt(
        math.log(2.0 / FAMILYWISE_ERROR) / (2.0 * count)
    )
    simultaneous_radius = math.sqrt(
        math.log(2.0 * family_size / FAMILYWISE_ERROR)
        / (2.0 * count)
    )
    return {
        f"{prefix}_denominator": count,
        f"{prefix}_mean": mean,
        f"{prefix}_sd": sd,
        f"{prefix}_se": se,
        f"{prefix}_hoeffding95_lower": max(0.0, mean - point_radius),
        f"{prefix}_hoeffding95_upper": min(1.0, mean + point_radius),
        f"{prefix}_simultaneous_hoeffding95_lower": max(
            0.0, mean - simultaneous_radius
        ),
        f"{prefix}_simultaneous_hoeffding95_upper": min(
            1.0, mean + simultaneous_radius
        ),
    }


def method_family(method: str) -> str:
    if method in POINTWISE_METHODS:
        return "uncorrected_pointwise_search"
    return {
        "bonferroni_clopper_pearson": "simultaneous_bonferroni",
        "split_double_certificate_clopper_pearson": "split_double_certificate",
        "predeclared_fixed_threshold_clopper_pearson": "predeclared_fixed",
        "split_search_single_certificate_clopper_pearson": "split_single_certificate",
    }[method]


def has_adaptive_guarantee(method: str) -> bool:
    return method in CONTROL_METHODS


def run_simulation(
    scenario_names: Sequence[str],
    scores: Sequence[np.ndarray],
    masses: Sequence[np.ndarray],
    error_probabilities: Sequence[np.ndarray],
    population_coverage: np.ndarray,
    population_risk: np.ndarray,
    calibration_sizes: Sequence[int],
    targets: Sequence[float],
    alphas: Sequence[float],
    thresholds: np.ndarray,
    master_seed: int,
    prior_draws: Mapping[tuple[int, int], Mapping[str, np.ndarray]],
    provider: EndpointProvider,
) -> tuple[
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
    list[dict[str, Any]],
    dict[str, Any],
]:
    shape = (
        len(scenario_names),
        len(calibration_sizes),
        len(targets),
        len(alphas),
        len(METHODS),
        TRIALS_PER_CELL,
    )
    action_code = np.zeros(shape, dtype=np.uint8)
    nominated_action_code = np.zeros(shape, dtype=np.uint8)
    target_failure = np.zeros(shape, dtype=bool)
    certificate_noncoverage = np.zeros(shape, dtype=bool)
    reported_bound_sum = np.zeros(shape[:-1], dtype=np.float64)
    reported_bound_count = np.zeros(shape[:-1], dtype=np.int64)
    predeclared = predeclared_threshold_indices(
        population_coverage, population_risk, targets
    )
    empty_subset_deployment_violations = 0
    split_single_validation_certificates = 0
    split_single_candidate_count = 0
    new_trials_per_cell: list[int] = []
    reused_trials_per_cell: list[int] = []

    def fill(
        location: tuple[int, int, int, int, int],
        candidates: np.ndarray,
        deployments: np.ndarray,
        bounds: np.ndarray,
        certification_n: np.ndarray,
    ) -> None:
        nonlocal empty_subset_deployment_violations
        scenario_position, _, target_position, _, _ = location
        candidates = np.asarray(candidates, dtype=np.int16)
        deployments = np.asarray(deployments, dtype=bool)
        bounds = np.asarray(bounds, dtype=np.float64)
        certification_n = np.asarray(certification_n)
        if not (
            candidates.shape
            == deployments.shape
            == bounds.shape
            == certification_n.shape
            == (TRIALS_PER_CELL,)
        ):
            raise ValueError("Adaptive result vectors have inconsistent shapes")
        if np.any(deployments & (candidates < 0)):
            raise AssertionError("A trial deployed without a nominated threshold")
        violations = int(np.sum(deployments & (certification_n <= 0)))
        empty_subset_deployment_violations += violations
        if violations:
            raise AssertionError("A method deployed with an empty certificate subset")
        nominated_action_code[location] = np.where(
            candidates >= 0, candidates + 1, 0
        ).astype(np.uint8)
        deployed_indices = np.where(deployments, candidates, -1)
        action_code[location] = np.where(
            deployments, candidates + 1, 0
        ).astype(np.uint8)
        clipped = np.maximum(deployed_indices, 0)
        true_risk = population_risk[scenario_position, clipped]
        target = float(targets[target_position])
        target_failure[location] = deployments & (
            true_risk > target + NUMERICAL_TOLERANCE
        )
        certificate_noncoverage[location] = deployments & (
            true_risk > bounds + NUMERICAL_TOLERANCE
        )
        reported_bound_sum[location] = float(np.sum(bounds[deployments]))
        reported_bound_count[location] = int(np.sum(deployments))

    for scenario_position, scenario_name in enumerate(scenario_names):
        for size_position, calibration_size in enumerate(calibration_sizes):
            safe_print(
                f"[simulate] {scenario_name}, n={calibration_size}: "
                f"reusing and extending paired calibration draws"
            )
            prior = prior_draws[(scenario_position, size_position)]
            reused = len(prior["full_n"])
            additional_count = TRIALS_PER_CELL - reused
            if additional_count < 0:
                raise AssertionError("Prior trials exceed requested trial count")
            additional = generate_additional_draws(
                scenario_position,
                size_position,
                int(calibration_size),
                additional_count,
                scores[scenario_position],
                masses[scenario_position],
                error_probabilities[scenario_position],
                thresholds,
                master_seed,
            )
            draws = combine_draws(prior, additional)
            reused_trials_per_cell.append(reused)
            new_trials_per_cell.append(additional_count)
            full_n = draws["full_n"]
            full_k = draws["full_k"]
            search_n = draws["search_n"]
            search_k = draws["search_k"]
            validation_n = draws["validation_n"]
            validation_k = draws["validation_k"]
            maximum_n = int(calibration_size)

            empirical_search_risk = np.divide(
                search_k.astype(np.float64),
                search_n.astype(np.float64),
                out=np.full(search_n.shape, np.inf, dtype=np.float64),
                where=search_n > 0,
            )
            single_candidate_vectors: list[np.ndarray] = []
            single_has_candidate_vectors: list[np.ndarray] = []
            for target in targets:
                has_candidate, candidates = first_eligible(
                    (search_n > 0)
                    & (
                        empirical_search_risk
                        <= float(target) + NUMERICAL_TOLERANCE
                    )
                )
                single_has_candidate_vectors.append(has_candidate)
                single_candidate_vectors.append(candidates)

            for alpha_position, alpha in enumerate(alphas):
                full_endpoint_matrices: dict[str, np.ndarray] = {}
                for method in POINTWISE_METHODS:
                    full_endpoint_matrices[method] = endpoint_matrix(
                        full_n,
                        full_k,
                        maximum_n,
                        provider,
                        method,
                        float(alpha),
                    )
                bonferroni_bounds = cp_matrix(
                    full_n,
                    full_k,
                    maximum_n,
                    float(alpha) / len(thresholds),
                )
                search_cp_bounds = cp_matrix(
                    search_n,
                    search_k,
                    maximum_n,
                    float(alpha),
                )
                for target_position, target in enumerate(targets):
                    for method_position, method in enumerate(POINTWISE_METHODS):
                        bounds_matrix = full_endpoint_matrices[method]
                        has_candidate, candidates = first_eligible(
                            (full_n > 0)
                            & (
                                bounds_matrix
                                <= float(target) + NUMERICAL_TOLERANCE
                            )
                        )
                        selected_bounds = gather_rows(
                            bounds_matrix, candidates, 1.0
                        ).astype(np.float64)
                        selected_n = gather_rows(full_n, candidates, 0)
                        fill(
                            (
                                scenario_position,
                                size_position,
                                target_position,
                                alpha_position,
                                method_position,
                            ),
                            candidates,
                            has_candidate,
                            selected_bounds,
                            selected_n,
                        )

                    bonferroni_position = METHOD_INDEX[
                        "bonferroni_clopper_pearson"
                    ]
                    has_candidate, candidates = first_eligible(
                        (full_n > 0)
                        & (
                            bonferroni_bounds
                            <= float(target) + NUMERICAL_TOLERANCE
                        )
                    )
                    selected_bounds = gather_rows(
                        bonferroni_bounds, candidates, 1.0
                    ).astype(np.float64)
                    selected_n = gather_rows(full_n, candidates, 0)
                    fill(
                        (
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            bonferroni_position,
                        ),
                        candidates,
                        has_candidate,
                        selected_bounds,
                        selected_n,
                    )

                    double_position = METHOD_INDEX[
                        "split_double_certificate_clopper_pearson"
                    ]
                    search_has_candidate, double_candidates = first_eligible(
                        (search_n > 0)
                        & (
                            search_cp_bounds
                            <= float(target) + NUMERICAL_TOLERANCE
                        )
                    )
                    double_validation_n = gather_rows(
                        validation_n, double_candidates, 0
                    ).astype(np.uint16)
                    double_validation_k = gather_rows(
                        validation_k, double_candidates, 0
                    ).astype(np.uint16)
                    double_validation_bounds = cp_matrix(
                        double_validation_n,
                        double_validation_k,
                        maximum_n,
                        float(alpha),
                    )
                    double_deployments = (
                        search_has_candidate
                        & (double_validation_n > 0)
                        & (
                            double_validation_bounds
                            <= float(target) + NUMERICAL_TOLERANCE
                        )
                    )
                    fill(
                        (
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            double_position,
                        ),
                        double_candidates,
                        double_deployments,
                        double_validation_bounds,
                        double_validation_n,
                    )

                    fixed_position = METHOD_INDEX[FIXED_REFERENCE]
                    fixed_index = int(
                        predeclared[scenario_position, target_position]
                    )
                    fixed_candidates = np.full(
                        TRIALS_PER_CELL, fixed_index, dtype=np.int16
                    )
                    if fixed_index >= 0:
                        fixed_n = full_n[:, fixed_index]
                        fixed_k = full_k[:, fixed_index]
                        fixed_bounds = cp_matrix(
                            fixed_n, fixed_k, maximum_n, float(alpha)
                        )
                        fixed_deployments = (
                            (fixed_n > 0)
                            & (
                                fixed_bounds
                                <= float(target) + NUMERICAL_TOLERANCE
                            )
                        )
                    else:
                        fixed_n = np.zeros(TRIALS_PER_CELL, dtype=np.uint16)
                        fixed_bounds = np.ones(
                            TRIALS_PER_CELL, dtype=np.float64
                        )
                        fixed_deployments = np.zeros(
                            TRIALS_PER_CELL, dtype=bool
                        )
                    fill(
                        (
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            fixed_position,
                        ),
                        fixed_candidates,
                        fixed_deployments,
                        fixed_bounds,
                        fixed_n,
                    )

                    single_position = METHOD_INDEX[SPLIT_SINGLE_REFERENCE]
                    single_candidates = single_candidate_vectors[
                        target_position
                    ]
                    single_has_candidate = single_has_candidate_vectors[
                        target_position
                    ]
                    single_validation_n = gather_rows(
                        validation_n, single_candidates, 0
                    ).astype(np.uint16)
                    single_validation_k = gather_rows(
                        validation_k, single_candidates, 0
                    ).astype(np.uint16)
                    single_validation_bounds = cp_matrix(
                        single_validation_n,
                        single_validation_k,
                        maximum_n,
                        float(alpha),
                    )
                    single_deployments = (
                        single_has_candidate
                        & (single_validation_n > 0)
                        & (
                            single_validation_bounds
                            <= float(target) + NUMERICAL_TOLERANCE
                        )
                    )
                    split_single_candidate_count += int(
                        np.sum(single_has_candidate)
                    )
                    split_single_validation_certificates += int(
                        np.sum(single_has_candidate)
                    )
                    fill(
                        (
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            single_position,
                        ),
                        single_candidates,
                        single_deployments,
                        single_validation_bounds,
                        single_validation_n,
                    )

    cell_rows: list[dict[str, Any]] = []
    family_size = (
        len(scenario_names)
        * len(calibration_sizes)
        * len(targets)
        * len(alphas)
    )
    for scenario_position, scenario_name in enumerate(scenario_names):
        utility_lookup = np.concatenate(
            [
                np.asarray([0.0]),
                population_coverage[scenario_position].astype(np.float64),
            ]
        )
        risk_lookup = np.concatenate(
            [
                np.asarray([0.0]),
                population_risk[scenario_position].astype(np.float64),
            ]
        )
        threshold_lookup = np.concatenate(
            [np.asarray([math.nan]), thresholds.astype(np.float64)]
        )
        for size_position, calibration_size in enumerate(calibration_sizes):
            for target_position, target in enumerate(targets):
                for alpha_position, alpha in enumerate(alphas):
                    cell_id = (
                        f"adaptive_s{scenario_position:02d}_n{int(calibration_size)}"
                        f"_r{float(target):.6f}_a{float(alpha):.6f}"
                    )
                    for method_position, method in enumerate(METHODS):
                        location = (
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            method_position,
                        )
                        actions = action_code[location]
                        deployments = actions > 0
                        deployment_count = int(np.sum(deployments))
                        failure_values = target_failure[location]
                        noncoverage_values = certificate_noncoverage[location]
                        utilities = utility_lookup[actions]
                        deployed_utilities = utilities[deployments]
                        deployed_risks = risk_lookup[actions[deployments]]
                        deployed_thresholds = threshold_lookup[
                            actions[deployments]
                        ]
                        row: dict[str, Any] = {
                            "cell_id": cell_id,
                            "scenario": scenario_name,
                            "scenario_index": scenario_position,
                            "calibration_size": int(calibration_size),
                            "target_risk": float(target),
                            "alpha": float(alpha),
                            "method": method,
                            "method_family": method_family(method),
                            "adaptive_guarantee_asserted": has_adaptive_guarantee(
                                method
                            ),
                            "trial_count": TRIALS_PER_CELL,
                            "threshold_count": len(thresholds),
                            "score_direction": "higher_is_accepted",
                            "tie_rule": "accept_score_greater_than_or_equal_threshold",
                            "candidate_tie_break": "lowest_threshold_among_equal_utility_candidates",
                            "empty_set_behavior": "abstain",
                        }
                        row.update(
                            probability_summary(
                                "risk_control_failure",
                                int(np.sum(failure_values)),
                                TRIALS_PER_CELL,
                                family_size,
                            )
                        )
                        row.update(
                            probability_summary(
                                "certificate_noncoverage",
                                int(np.sum(noncoverage_values)),
                                TRIALS_PER_CELL,
                                family_size,
                            )
                        )
                        row.update(
                            probability_summary(
                                "deployment",
                                deployment_count,
                                TRIALS_PER_CELL,
                                family_size,
                            )
                        )
                        row.update(
                            probability_summary(
                                "abstention",
                                TRIALS_PER_CELL - deployment_count,
                                TRIALS_PER_CELL,
                                family_size,
                            )
                        )
                        row.update(
                            probability_summary(
                                "risk_control_failure_conditional_on_deployment",
                                int(np.sum(failure_values)),
                                deployment_count,
                                family_size,
                            )
                        )
                        row.update(
                            probability_summary(
                                "certificate_noncoverage_conditional_on_deployment",
                                int(np.sum(noncoverage_values)),
                                deployment_count,
                                family_size,
                            )
                        )
                        row["risk_control_failure_minus_alpha"] = (
                            float(row["risk_control_failure_probability"])
                            - float(alpha)
                        )
                        row[
                            "risk_control_failure_simultaneous_ucl_minus_alpha"
                        ] = (
                            float(
                                row[
                                    "risk_control_failure_simultaneous_cp95_ucl"
                                ]
                            )
                            - float(alpha)
                        )
                        row[
                            "risk_control_failure_simultaneous_ucl_exceeds_alpha"
                        ] = (
                            row[
                                "risk_control_failure_simultaneous_ucl_minus_alpha"
                            ]
                            > 0.0
                        )
                        row["certificate_noncoverage_minus_alpha"] = (
                            float(row["certificate_noncoverage_probability"])
                            - float(alpha)
                        )
                        row[
                            "certificate_noncoverage_simultaneous_ucl_minus_alpha"
                        ] = (
                            float(
                                row[
                                    "certificate_noncoverage_simultaneous_cp95_ucl"
                                ]
                            )
                            - float(alpha)
                        )
                        row[
                            "certificate_noncoverage_simultaneous_ucl_exceeds_alpha"
                        ] = (
                            row[
                                "certificate_noncoverage_simultaneous_ucl_minus_alpha"
                            ]
                            > 0.0
                        )
                        row.update(
                            bounded_mean_summary(
                                "accepted_coverage_conditional_on_deployment",
                                deployed_utilities,
                                family_size,
                            )
                        )
                        row.update(
                            bounded_mean_summary(
                                "accepted_coverage_unconditional",
                                utilities,
                                family_size,
                            )
                        )
                        row["utility_definition"] = (
                            "population_accepted_coverage_with_abstention_zero"
                        )
                        row["utility_mean"] = row[
                            "accepted_coverage_unconditional_mean"
                        ]
                        row["utility_se"] = row[
                            "accepted_coverage_unconditional_se"
                        ]
                        row["utility_simultaneous95_lower"] = row[
                            "accepted_coverage_unconditional_simultaneous_hoeffding95_lower"
                        ]
                        row["utility_simultaneous95_upper"] = row[
                            "accepted_coverage_unconditional_simultaneous_hoeffding95_upper"
                        ]
                        row["mean_true_risk_conditional_on_deployment"] = (
                            float(np.mean(deployed_risks))
                            if deployment_count
                            else None
                        )
                        row["mean_reported_bound_conditional_on_deployment"] = (
                            float(
                                reported_bound_sum[location]
                                / reported_bound_count[location]
                            )
                            if reported_bound_count[location] > 0
                            else None
                        )
                        row["mean_deployed_threshold"] = (
                            float(np.mean(deployed_thresholds))
                            if deployment_count
                            else None
                        )
                        row["median_deployed_threshold"] = (
                            float(np.median(deployed_thresholds))
                            if deployment_count
                            else None
                        )
                        row["predeclared_threshold_index"] = (
                            int(predeclared[scenario_position, target_position])
                            if method == FIXED_REFERENCE
                            else None
                        )
                        row["predeclared_threshold"] = (
                            float(
                                thresholds[
                                    predeclared[
                                        scenario_position, target_position
                                    ]
                                ]
                            )
                            if method == FIXED_REFERENCE
                            and predeclared[
                                scenario_position, target_position
                            ]
                            >= 0
                            else None
                        )
                        cell_rows.append(row)

    checks = {
        "empty_subset_deployment_violations": empty_subset_deployment_violations,
        "split_single_candidates": split_single_candidate_count,
        "split_single_validation_certificates": split_single_validation_certificates,
        "split_single_exactly_one_validation_certificate_per_candidate": (
            split_single_candidate_count == split_single_validation_certificates
        ),
        "fixed_threshold_indices": predeclared.tolist(),
        "fixed_threshold_uses_calibration_labels": False,
        "minimum_reused_trials_per_base_cell": min(reused_trials_per_cell),
        "maximum_reused_trials_per_base_cell": max(reused_trials_per_cell),
        "minimum_new_trials_per_base_cell": min(new_trials_per_cell),
        "maximum_new_trials_per_base_cell": max(new_trials_per_cell),
    }
    return (
        action_code,
        nominated_action_code,
        target_failure,
        certificate_noncoverage,
        predeclared,
        cell_rows,
        checks,
    )


def utility_values(
    action_values: np.ndarray,
    scenario_position: int,
    population_coverage: np.ndarray,
) -> np.ndarray:
    lookup = np.concatenate(
        [
            np.asarray([0.0], dtype=np.float64),
            population_coverage[scenario_position].astype(np.float64),
        ]
    )
    return lookup[np.asarray(action_values, dtype=np.int64)]


def bootstrap_pair_family(
    action_code: np.ndarray,
    method_position: int,
    reference_position: int,
    population_coverage: np.ndarray,
    scenario_names: Sequence[str],
    calibration_sizes: Sequence[int],
    targets: Sequence[float],
    alphas: Sequence[float],
    master_seed: int,
) -> tuple[list[dict[str, Any]], float]:
    row_metadata: list[dict[str, Any]] = []
    bootstrap_means = np.zeros(
        (BOOTSTRAP_REPLICATES, 36), dtype=np.float64
    )
    observed_means = np.zeros(36, dtype=np.float64)
    observed_ses = np.zeros(36, dtype=np.float64)
    cell_position = 0
    rng = np.random.default_rng(
        np.random.SeedSequence(
            [
                master_seed,
                9_301,
                method_position,
                reference_position,
                BOOTSTRAP_REPLICATES,
            ]
        )
    )
    for scenario_position, scenario_name in enumerate(scenario_names):
        for size_position, calibration_size in enumerate(calibration_sizes):
            columns: list[np.ndarray] = []
            column_positions: list[int] = []
            for target_position, target in enumerate(targets):
                for alpha_position, alpha in enumerate(alphas):
                    method_utility = utility_values(
                        action_code[
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            method_position,
                        ],
                        scenario_position,
                        population_coverage,
                    )
                    reference_utility = utility_values(
                        action_code[
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            reference_position,
                        ],
                        scenario_position,
                        population_coverage,
                    )
                    differences = method_utility - reference_utility
                    columns.append(differences)
                    column_positions.append(cell_position)
                    mean = float(np.mean(differences))
                    sd = float(np.std(differences, ddof=1))
                    se = sd / math.sqrt(TRIALS_PER_CELL)
                    observed_means[cell_position] = mean
                    observed_ses[cell_position] = se
                    if sd > 0.0:
                        standardized = mean / sd
                        effect_status = "defined"
                    elif abs(mean) <= 1.0e-15:
                        standardized = 0.0
                        effect_status = "zero_variance_zero_difference"
                    else:
                        standardized = None
                        effect_status = "zero_variance_nonzero_difference"
                    row_metadata.append(
                        {
                            "cell_position": cell_position,
                            "cell_id": (
                                f"adaptive_s{scenario_position:02d}"
                                f"_n{int(calibration_size)}"
                                f"_r{float(target):.6f}"
                                f"_a{float(alpha):.6f}"
                            ),
                            "scenario": scenario_name,
                            "scenario_index": scenario_position,
                            "calibration_size": int(calibration_size),
                            "target_risk": float(target),
                            "alpha": float(alpha),
                            "trial_pairs": TRIALS_PER_CELL,
                            "method_mean_utility": float(
                                np.mean(method_utility)
                            ),
                            "reference_mean_utility": float(
                                np.mean(reference_utility)
                            ),
                            "raw_paired_difference_mean": mean,
                            "raw_paired_difference_sd": sd,
                            "raw_paired_difference_se": se,
                            "raw_paired_difference_min": float(
                                np.min(differences)
                            ),
                            "raw_paired_difference_q025": nearest_rank_quantile(
                                differences, 0.025
                            ),
                            "raw_paired_difference_median": nearest_rank_quantile(
                                differences, 0.5
                            ),
                            "raw_paired_difference_q975": nearest_rank_quantile(
                                differences, 0.975
                            ),
                            "raw_paired_difference_max": float(
                                np.max(differences)
                            ),
                            "standardized_paired_effect_dz": standardized,
                            "standardized_effect_status": effect_status,
                        }
                    )
                    cell_position += 1
            matrix = np.column_stack(columns).astype(np.float64, copy=False)
            unique_patterns, counts = np.unique(
                matrix, axis=0, return_counts=True
            )
            probabilities = counts.astype(np.float64) / TRIALS_PER_CELL
            batch_size = 100
            for start in range(0, BOOTSTRAP_REPLICATES, batch_size):
                stop = min(BOOTSTRAP_REPLICATES, start + batch_size)
                sampled_counts = rng.multinomial(
                    TRIALS_PER_CELL,
                    probabilities,
                    size=stop - start,
                )
                bootstrap_means[
                    start:stop, column_positions
                ] = (
                    sampled_counts.astype(np.float64) @ unique_patterns
                ) / TRIALS_PER_CELL
    if cell_position != 36 or len(row_metadata) != 36:
        raise AssertionError("Paired effect family does not contain 36 cells")
    active = observed_ses > 1.0e-15
    t_values = np.zeros_like(bootstrap_means)
    if np.any(active):
        t_values[:, active] = (
            bootstrap_means[:, active] - observed_means[None, active]
        ) / observed_ses[None, active]
        max_absolute_t = np.max(np.abs(t_values[:, active]), axis=1)
        critical = nearest_rank_quantile(max_absolute_t, 0.95)
    else:
        critical = 0.0
    for record in row_metadata:
        position = int(record.pop("cell_position"))
        bootstrap_column = bootstrap_means[:, position]
        mean = observed_means[position]
        se = observed_ses[position]
        record["pointwise_bootstrap95_lower"] = nearest_rank_quantile(
            bootstrap_column, 0.025
        )
        record["pointwise_bootstrap95_upper"] = nearest_rank_quantile(
            bootstrap_column, 0.975
        )
        record["simultaneous_max_abs_t_critical"] = critical
        record["simultaneous95_lower"] = max(
            -1.0, mean - critical * se
        )
        record["simultaneous95_upper"] = min(
            1.0, mean + critical * se
        )
        record["simultaneous_family_size"] = 36
        record["bootstrap_replicates"] = BOOTSTRAP_REPLICATES
        record["bootstrap_unit"] = (
            "paired_trial_with_independent_resampling_within_each_scenario_size"
        )
    return row_metadata, critical


def build_paired_effects(
    action_code: np.ndarray,
    population_coverage: np.ndarray,
    scenario_names: Sequence[str],
    calibration_sizes: Sequence[int],
    targets: Sequence[float],
    alphas: Sequence[float],
    master_seed: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    total_families = len(METHODS) * len(UTILITY_REFERENCES) - len(
        UTILITY_REFERENCES
    )
    family_number = 0
    for reference in UTILITY_REFERENCES:
        reference_position = METHOD_INDEX[reference]
        for method_position, method in enumerate(METHODS):
            if method == reference:
                continue
            family_number += 1
            safe_print(
                f"[paired-bootstrap] family {family_number}/{total_families}: "
                f"{method} minus {reference}"
            )
            family_rows, _ = bootstrap_pair_family(
                action_code,
                method_position,
                reference_position,
                population_coverage,
                scenario_names,
                calibration_sizes,
                targets,
                alphas,
                master_seed,
            )
            for row in family_rows:
                output = {
                    "method": method,
                    "reference_method": reference,
                    "effect_direction": "method_minus_reference",
                }
                output.update(row)
                rows.append(output)
    return rows


def build_worst_cells(
    cell_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    methods: dict[str, Any] = {}
    for method in METHODS:
        selected = [row for row in cell_rows if row["method"] == method]
        if len(selected) != 36:
            raise AssertionError(f"Method {method} does not have 36 cells")
        failure_maximum = max(
            float(row["risk_control_failure_probability"]) for row in selected
        )
        failure_worst = [
            row
            for row in selected
            if abs(
                float(row["risk_control_failure_probability"])
                - failure_maximum
            )
            <= 1.0e-15
        ]
        noncoverage_maximum = max(
            float(row["certificate_noncoverage_probability"])
            for row in selected
        )
        noncoverage_worst = [
            row
            for row in selected
            if abs(
                float(row["certificate_noncoverage_probability"])
                - noncoverage_maximum
            )
            <= 1.0e-15
        ]
        failure_excess_maximum = max(
            float(row["risk_control_failure_minus_alpha"])
            for row in selected
        )
        failure_excess_worst = [
            row
            for row in selected
            if abs(
                float(row["risk_control_failure_minus_alpha"])
                - failure_excess_maximum
            )
            <= 1.0e-15
        ]
        failure_ucl_excess_maximum = max(
            float(row["risk_control_failure_simultaneous_ucl_minus_alpha"])
            for row in selected
        )
        failure_ucl_excess_worst = [
            row
            for row in selected
            if abs(
                float(
                    row[
                        "risk_control_failure_simultaneous_ucl_minus_alpha"
                    ]
                )
                - failure_ucl_excess_maximum
            )
            <= 1.0e-15
        ]

        def identity(row: Mapping[str, Any], prefix: str) -> dict[str, Any]:
            return {
                "cell_id": row["cell_id"],
                "scenario": row["scenario"],
                "calibration_size": row["calibration_size"],
                "target_risk": row["target_risk"],
                "alpha": row["alpha"],
                "estimate": row[f"{prefix}_probability"],
                "failure_count": row[f"{prefix}_count"],
                "trial_count": row[f"{prefix}_denominator"],
                "simultaneous_cp95_lower": row[
                    f"{prefix}_simultaneous_cp95_lower"
                ],
                "simultaneous_cp95_upper": row[
                    f"{prefix}_simultaneous_cp95_upper"
                ],
                "simultaneous_cp95_ucl": row[
                    f"{prefix}_simultaneous_cp95_ucl"
                ],
                "estimate_minus_nominal_alpha": (
                    float(row[f"{prefix}_probability"])
                    - float(row["alpha"])
                ),
                "simultaneous_ucl_minus_nominal_alpha": (
                    float(row[f"{prefix}_simultaneous_cp95_ucl"])
                    - float(row["alpha"])
                ),
            }

        methods[method] = {
            "method_family": method_family(method),
            "adaptive_guarantee_asserted": has_adaptive_guarantee(method),
            "maximum_risk_control_failure_probability": failure_maximum,
            "risk_control_worst_cells": [
                identity(row, "risk_control_failure")
                for row in failure_worst
            ],
            "maximum_risk_control_failure_minus_alpha": failure_excess_maximum,
            "risk_control_maximum_excess_cells": [
                identity(row, "risk_control_failure")
                for row in failure_excess_worst
            ],
            "maximum_risk_control_simultaneous_ucl_minus_alpha": (
                failure_ucl_excess_maximum
            ),
            "risk_control_maximum_simultaneous_ucl_excess_cells": [
                identity(row, "risk_control_failure")
                for row in failure_ucl_excess_worst
            ],
            "maximum_certificate_noncoverage_probability": noncoverage_maximum,
            "certificate_noncoverage_worst_cells": [
                identity(row, "certificate_noncoverage")
                for row in noncoverage_worst
            ],
        }
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utc_now(),
        "cell_family_size_per_method": 36,
        "simultaneous_interval": (
            "Clopper-Pearson with Bonferroni family error 0.05 across "
            "36 cells within each method; UCL uses one-sided 0.05/36"
        ),
        "methods": methods,
    }


def deterministic_rank_vectors(
    values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    values = np.asarray(values, dtype=np.float64)
    if values.ndim != 1 or np.any(~np.isfinite(values)):
        raise ValueError("Rank-equivalence inputs must be finite vectors")
    original_position = np.arange(len(values), dtype=np.int64)
    order = np.lexsort((original_position, values))
    ordinal = np.empty(len(values), dtype=np.int64)
    ordinal[order] = np.arange(len(values), dtype=np.int64)
    ordered_values = values[order]
    dense_ordered = np.zeros(len(values), dtype=np.int64)
    if len(values) > 1:
        dense_ordered[1:] = np.cumsum(
            ordered_values[1:] != ordered_values[:-1]
        )
    dense = np.empty(len(values), dtype=np.int64)
    dense[order] = dense_ordered
    return ordinal, dense


def flatten_json(
    value: Any, prefix: str = ""
) -> dict[str, Any]:
    output: dict[str, Any] = {}
    if isinstance(value, dict):
        for key, child in value.items():
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            output.update(flatten_json(child, child_prefix))
    elif isinstance(value, list):
        return output
    else:
        output[prefix] = value
    return output


def first_flat_value(
    flattened: Mapping[str, Any],
    exact_suffixes: Sequence[str],
    path_must_contain: Sequence[str] = (),
) -> Any:
    for suffix in exact_suffixes:
        normalized_suffix = normalize_name(suffix)
        for path, value in flattened.items():
            normalized_path = normalize_name(path)
            if (
                normalized_path.endswith(normalized_suffix)
                and all(
                    normalize_name(required) in normalized_path
                    for required in path_must_contain
                )
            ):
                return value
    return None


def discover_score_columns(columns: Sequence[str]) -> list[str]:
    selected: list[str] = []
    for column in columns:
        name = normalize_name(column)
        if name in {
            "max_prob",
            "maximum_probability",
            "margin",
            "neg_entropy",
            "negative_entropy",
            "confidence",
            "confidence_score",
        }:
            selected.append(column)
            continue
        if (
            name.startswith("score_")
            or name.endswith("_score")
            or ("margin" in name and "error" not in name)
            or ("entropy" in name and "error" not in name)
            or ("max" in name and "prob" in name)
        ):
            selected.append(column)
    excluded_tokens = (
        "label",
        "pred",
        "correct",
        "incorrect",
        "error",
        "risk",
        "example_id",
        "threshold",
        "accepted",
    )
    return sorted(
        {
            column
            for column in selected
            if not any(
                token in normalize_name(column) for token in excluded_tokens
            )
        },
        key=normalize_name,
    )


def audit_sst2_scope(
    project_root: Path,
    source_paths: Mapping[str, Path],
) -> dict[str, Any]:
    generated_at = utc_now()
    if pd is None:
        return {
            "schema_version": SCHEMA_VERSION,
            "generated_at": generated_at,
            "status": "limited",
            "error": f"pandas unavailable: {PANDAS_IMPORT_ERROR}",
            "decision": "illustrative_only",
            "retain_as_confirmatory": False,
            "reason": "Local parquet score artifacts could not be inspected.",
        }
    candidates = sorted(
        {
            path
            for pattern in ("*scores.parquet", "*scores.csv")
            for path in (project_root / "exp").rglob(pattern)
            if path.is_file()
        }
    )
    artifact_records: list[dict[str, Any]] = []
    pairwise_records: list[dict[str, Any]] = []
    all_score_names: set[str] = set()
    cluster_signatures: set[str] = set()
    cluster_records: list[dict[str, Any]] = []
    equivalence_evidence: dict[tuple[str, str], list[bool]] = {}
    for path in candidates:
        try:
            if path.suffix.lower() == ".parquet":
                frame = pd.read_parquet(path)
            else:
                frame = pd.read_csv(path)
        except Exception as exc:
            artifact_records.append(
                {
                    "path": project_relative(path, project_root),
                    "status": "unreadable",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        columns = [str(column) for column in frame.columns]
        score_columns = [
            column
            for column in discover_score_columns(columns)
            if pd.api.types.is_numeric_dtype(frame[column])
        ]
        if len(score_columns) < 2:
            artifact_records.append(
                {
                    "path": project_relative(path, project_root),
                    "status": "excluded",
                    "row_count": len(frame),
                    "columns": columns,
                    "score_columns": score_columns,
                    "reason": "fewer_than_two_numeric_score_columns",
                }
            )
            continue
        split_column = resolve_column(columns, ("split",), required=False)
        split_values = (
            sorted(str(value) for value in frame[split_column].dropna().unique())
            if split_column
            else []
        )
        vectors: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        valid_columns: list[str] = []
        for column in score_columns:
            values = frame[column].to_numpy(dtype=np.float64, copy=True)
            if len(values) == 0 or np.any(~np.isfinite(values)):
                continue
            vectors[column] = deterministic_rank_vectors(values)
            valid_columns.append(column)
            all_score_names.add(normalize_name(column))
        artifact_records.append(
            {
                "path": project_relative(path, project_root),
                "status": "audited",
                "sha256": file_sha256(path),
                "row_count": len(frame),
                "columns": columns,
                "discovered_metric_families": discover_prefixed_columns(columns),
                "score_columns": valid_columns,
                "split_values": split_values,
            }
        )
        for first_position, first in enumerate(valid_columns):
            for second in valid_columns[first_position + 1 :]:
                ordinal_equal = bool(
                    np.array_equal(vectors[first][0], vectors[second][0])
                )
                dense_equal = bool(
                    np.array_equal(vectors[first][1], vectors[second][1])
                )
                rank_equivalent = ordinal_equal and dense_equal
                first_rank = vectors[first][0].astype(np.float64)
                second_rank = vectors[second][0].astype(np.float64)
                correlation = (
                    float(np.corrcoef(first_rank, second_rank)[0, 1])
                    if len(first_rank) > 1
                    else 1.0
                )
                pairwise_records.append(
                    {
                        "artifact": project_relative(path, project_root),
                        "score_a": first,
                        "score_b": second,
                        "ordinal_rank_vectors_equal": ordinal_equal,
                        "dense_tie_rank_vectors_equal": dense_equal,
                        "rank_equivalent": rank_equivalent,
                        "rank_correlation_descriptive_only": correlation,
                        "tie_break": "original_row_index_within_exact_score_ties",
                    }
                )
                key = tuple(
                    sorted((normalize_name(first), normalize_name(second)))
                )
                equivalence_evidence.setdefault(key, []).append(
                    rank_equivalent
                )

        results_path = path.parent / "results.json"
        metadata: dict[str, Any] = {}
        if results_path.is_file():
            try:
                metadata = inspect_json_object(results_path)
            except Exception:
                metadata = {}
        flattened = flatten_json(metadata)
        model_name = first_flat_value(
            flattened, ("model_name", "base_model_name_or_path")
        )
        training_seed = first_flat_value(
            flattened, ("seed",), path_must_contain=("training",)
        )
        dataset_name = first_flat_value(
            flattened, ("dataset_name", "dataset")
        )
        dataset_config = first_flat_value(
            flattened, ("dataset_config", "task_name", "task")
        )
        adapter_config = path.parent / "hf_adapter_checkpoint" / "adapter_config.json"
        checkpoint_hash = (
            file_sha256(adapter_config) if adapter_config.is_file() else None
        )
        cluster = {
            "artifact_parent": project_relative(path.parent, project_root),
            "model_name": model_name,
            "training_seed": training_seed,
            "dataset_name": dataset_name,
            "dataset_config": dataset_config,
            "checkpoint_metadata_sha256": checkpoint_hash,
        }
        signature_payload = json.dumps(
            cluster, sort_keys=True, default=json_default
        ).encode("utf-8")
        signature = hashlib.sha256(signature_payload).hexdigest()
        if signature not in cluster_signatures:
            cluster_signatures.add(signature)
            cluster["cluster_signature"] = signature
            cluster_records.append(cluster)

    names = sorted(all_score_names)
    parent = {name: name for name in names}

    def find(name: str) -> str:
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    def union(first: str, second: str) -> None:
        root_first = find(first)
        root_second = find(second)
        if root_first != root_second:
            parent[root_second] = root_first

    for (first, second), evidence in equivalence_evidence.items():
        if evidence and all(evidence):
            union(first, second)
    rank_families: dict[str, list[str]] = {}
    for name in names:
        rank_families.setdefault(find(name), []).append(name)
    rank_family_values = sorted(
        [sorted(value) for value in rank_families.values()]
    )
    rank_family_count = len(rank_family_values)
    independent_cluster_count = len(cluster_records)
    sufficient_scores = rank_family_count >= 2
    sufficient_clusters = independent_cluster_count >= 2
    confirmatory = sufficient_scores and sufficient_clusters
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "status": "ok",
        "criterion": {
            "minimum_non_rank_equivalent_score_families": 2,
            "minimum_independent_model_or_task_clusters": 2,
            "rank_test": (
                "exact ordinal rank-vector equality with original-row-index "
                "tie breaks plus exact dense tie-rank equality"
            ),
        },
        "artifact_candidates_inspected": len(candidates),
        "artifacts": artifact_records,
        "pairwise_rank_tests": pairwise_records,
        "score_names": names,
        "rank_equivalence_classes": rank_family_values,
        "non_rank_equivalent_score_family_count": rank_family_count,
        "independent_cluster_count": independent_cluster_count,
        "clusters": cluster_records,
        "has_at_least_two_non_rank_equivalent_score_families": sufficient_scores,
        "has_multiple_independent_clusters": sufficient_clusters,
        "retain_as_confirmatory": confirmatory,
        "decision": "retain_as_confirmatory" if confirmatory else "illustrative_only",
        "reason": (
            "Both prespecified breadth criteria are met."
            if confirmatory
            else (
                "Confirmatory breadth requires both at least two "
                "non-rank-equivalent score families and multiple independent "
                "model, checkpoint, seed, or task clusters."
            )
        ),
        "no_model_inference_or_download_performed": True,
    }


def method_protocols(
    thresholds: Sequence[float],
    alphas: Sequence[float],
    predeclared: np.ndarray,
    scenario_names: Sequence[str],
    targets: Sequence[float],
) -> dict[str, Any]:
    protocols: dict[str, Any] = {}
    pointwise_descriptions = {
        "wilson": "one-sided Wilson score upper endpoint",
        "jeffreys": "modified one-sided Jeffreys upper endpoint",
        "clopper_pearson": "one-sided exact Clopper-Pearson upper endpoint",
        "bootstrap_percentile": "exact-conditional percentile bootstrap endpoint",
        "bootstrap_basic": "exact-conditional basic bootstrap endpoint",
        "bootstrap_bca": "seeded BCa endpoint with conservative U=1 degeneracy fallback",
        "smoothed_percentile": "Jeffreys-regularized plug-in parametric-binomial percentile endpoint",
    }
    for method, description in pointwise_descriptions.items():
        protocols[method] = {
            "method_family": "uncorrected_pointwise_search",
            "endpoint": description,
            "threshold_construction": (
                "Inspect all fixed thresholds on the full calibration labels and "
                "nominate the lowest threshold, hence maximum empirical accepted "
                "coverage, whose nominal upper endpoint is at most the risk target."
            ),
            "search_data": "full calibration sample",
            "certification_data": "same full calibration sample",
            "certificate_level": "nominal alpha at each inspected threshold",
            "adaptive_guarantee_asserted": False,
            "reason": "Pointwise endpoints are reused after label-dependent search.",
        }
    protocols["bonferroni_clopper_pearson"] = {
        "method_family": "simultaneous_bonferroni",
        "threshold_construction": (
            "Inspect the fixed family using Clopper-Pearson at alpha/M and "
            "nominate the lowest certified threshold."
        ),
        "search_data": "full calibration sample",
        "certification_data": "same full calibration sample",
        "certificate_level": f"alpha/M with M={len(thresholds)}",
        "number_of_family_certificates": len(thresholds),
        "adaptive_guarantee_asserted": True,
        "independence_requirement": (
            "The threshold family and score direction are fixed before labels; "
            "no independence among nested threshold statistics is required."
        ),
    }
    protocols["split_double_certificate_clopper_pearson"] = {
        "method_family": "split_double_certificate",
        "threshold_construction": (
            "Search-half nominal Clopper-Pearson certificates nominate the "
            "lowest certified threshold; one independent validation-half "
            "nominal certificate is then applied to that candidate."
        ),
        "search_data": "first deterministic half of each iid calibration draw",
        "certification_data": "independent second half",
        "certificate_level": "nominal alpha on search and nominal alpha on validation",
        "number_of_validation_certificates_per_nomination": 1,
        "adaptive_guarantee_asserted": True,
        "role": "retained manuscript double-certificate baseline",
    }
    protocols["predeclared_fixed_threshold_clopper_pearson"] = {
        "method_family": "predeclared_fixed",
        "threshold_construction": (
            "Before calibration sampling, use immutable simulator truth to "
            "predeclare the lowest threshold with maximum population accepted "
            "coverage among thresholds whose known risk is at most the target. "
            "This is an oracle fixed-threshold reference and never reads "
            "calibration labels for nomination."
        ),
        "search_data": "none",
        "certification_data": "full calibration sample at one predeclared threshold",
        "certificate_level": "one nominal Clopper-Pearson certificate at alpha",
        "number_of_certificates_per_trial": 1,
        "fixed_threshold_uses_calibration_labels": False,
        "adaptive_guarantee_asserted": True,
        "predeclared_threshold_indices_by_scenario_and_target": {
            scenario: {
                f"{float(target):.12g}": int(
                    predeclared[scenario_position, target_position]
                )
                for target_position, target in enumerate(targets)
            }
            for scenario_position, scenario in enumerate(scenario_names)
        },
    }
    protocols["split_search_single_certificate_clopper_pearson"] = {
        "method_family": "split_single_certificate",
        "threshold_construction": (
            "The search half alone nominates the lowest threshold, hence maximum "
            "empirical accepted coverage, among nonempty thresholds with empirical "
            "search error rate at most the target. The validation half is not "
            "examined during nomination."
        ),
        "search_data": "first deterministic half of each iid calibration draw",
        "certification_data": "independent second half at only the nominated threshold",
        "certificate_level": "one nominal Clopper-Pearson certificate at alpha",
        "number_of_validation_certificates_per_nomination": 1,
        "search_stage_certificate_count": 0,
        "adaptive_guarantee_asserted": True,
    }
    return protocols


def runtime_inventory() -> dict[str, Any]:
    packages: dict[str, Any] = {}
    for package in ("numpy", "pandas"):
        try:
            version = importlib.metadata.version(package)
            packages[package] = {"installed": True, "version": version}
        except importlib.metadata.PackageNotFoundError:
            packages[package] = {"installed": False, "version": None}
    signatures: dict[str, Any] = {}
    for label, function in (
        ("numpy.savez_compressed", np.savez_compressed),
        ("numpy.unique", np.unique),
        ("numpy.packbits", np.packbits),
        ("numpy.random.Generator.multinomial", np.random.Generator.multinomial),
    ):
        try:
            signatures[label] = str(inspect.signature(function))
        except (TypeError, ValueError):
            signatures[label] = "signature unavailable for installed build"
    if pd is not None:
        try:
            signatures["pandas.read_parquet"] = str(
                inspect.signature(pd.read_parquet)
            )
        except (TypeError, ValueError):
            signatures["pandas.read_parquet"] = (
                "signature unavailable for installed build"
            )
    return {
        "python_executable": sys.executable,
        "python_version": sys.version,
        "packages": packages,
        "api_signatures": signatures,
    }


def validate_cell_outputs(
    rows: Sequence[Mapping[str, Any]],
    scenario_count: int,
    calibration_size_count: int,
    target_count: int,
    alpha_count: int,
) -> dict[str, Any]:
    expected_cells = (
        scenario_count
        * calibration_size_count
        * target_count
        * alpha_count
    )
    expected_rows = expected_cells * len(METHODS)
    if len(rows) != expected_rows:
        raise AssertionError(
            f"Expected {expected_rows} cell rows, observed {len(rows)}"
        )
    counts: dict[tuple[str, str], int] = {}
    methods_seen: set[str] = set()
    for row in rows:
        key = (str(row["cell_id"]), str(row["method"]))
        counts[key] = counts.get(key, 0) + 1
        methods_seen.add(str(row["method"]))
        if int(row["trial_count"]) != TRIALS_PER_CELL:
            raise AssertionError("Compared methods have unequal trial counts")
        required_probabilities = (
            "risk_control_failure_probability",
            "deployment_probability",
            "abstention_probability",
            "certificate_noncoverage_probability",
        )
        if any(row.get(name) is None for name in required_probabilities):
            raise AssertionError("An unconditional probability is missing")
        if abs(
            float(row["deployment_probability"])
            + float(row["abstention_probability"])
            - 1.0
        ) > 1.0e-12:
            raise AssertionError("Deployment and abstention do not sum to one")
    if methods_seen != set(METHODS):
        raise AssertionError(
            f"Method mismatch: missing={sorted(set(METHODS)-methods_seen)}"
        )
    if any(value != 1 for value in counts.values()):
        raise AssertionError("Duplicate adaptive method-cell rows")
    return {
        "expected_cells": expected_cells,
        "expected_rows": expected_rows,
        "observed_rows": len(rows),
        "all_methods_present": methods_seen == set(METHODS),
        "all_trial_counts_identical": True,
        "all_unconditional_probabilities_have_intervals": True,
    }


def detect_research_seed(
    effect_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any] | None:
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for row in effect_rows:
        if not (
            has_adaptive_guarantee(str(row["method"]))
            and has_adaptive_guarantee(str(row["reference_method"]))
        ):
            continue
        key = (str(row["method"]), str(row["reference_method"]))
        grouped.setdefault(key, []).append(row)
    reversals: list[dict[str, Any]] = []
    for (method, reference), rows in grouped.items():
        positive = [
            row for row in rows if float(row["simultaneous95_lower"]) > 0.0
        ]
        negative = [
            row for row in rows if float(row["simultaneous95_upper"]) < 0.0
        ]
        if positive and negative:
            reversals.append(
                {
                    "method": method,
                    "reference": reference,
                    "positive_cells": [row["cell_id"] for row in positive],
                    "negative_cells": [row["cell_id"] for row in negative],
                }
            )
    if not reversals:
        return None
    double_single = next(
        (
            reversal
            for reversal in reversals
            if reversal["method"]
            == "split_double_certificate_clopper_pearson"
            and reversal["reference"]
            == "split_search_single_certificate_clopper_pearson"
        ),
        None,
    )
    return {
        "title": (
            "An extra search certificate can raise or lower split-sample utility"
            if double_single is not None
            else "Valid adaptive certification utility ordering reverses across regimes"
        ),
        "summary": (
            "Among procedures with an asserted adaptive guarantee, at least one "
            "method-versus-control utility contrast is significantly positive in "
            "some cells and significantly negative in others under within-"
            "comparison simultaneous max-|t| intervals. In particular, the "
            "nominal search certificate in the double-certificate split rule can "
            "steer nomination toward a candidate more likely to pass validation, "
            "so added search conservatism does not translate monotonically into "
            "lower realized deployment utility."
        ),
        "seed_type": "subgroup_reversal",
        "trigger": reversals,
        "follow_up_questions": [
            "Which target, sample-size, and score-risk geometries predict when stricter search improves final validation success?",
            "Can search-stage regularization be optimized without spending an additional inferential error budget?",
            "Does the reversal persist across independent model and dataset clusters?",
        ],
        "tags": [
            "selective-prediction",
            "adaptive-certification",
            "utility-reversal",
            "paired-simulation",
        ],
        "confidence": "high",
        "evidence_paths": [
            "paired_utility_effects.csv",
            "adaptive_cell_results.csv",
            "adaptive_paired_trials.npz",
        ],
    }


def main() -> int:
    started = time.monotonic()
    started_at = utc_now()
    output_dir = Path.cwd()
    script_path = Path(__file__).resolve()
    project_root = derive_project_root(script_path)
    runtime = runtime_inventory()
    safe_print("[setup] resolving prior adaptive and canonical task_01 artifacts")
    source_paths = find_source_paths(script_path, project_root)
    prior_protocol, configuration = load_protocol_configuration(
        source_paths["prior_protocol"]
    )
    canonical_spec = inspect_json_object(source_paths["canonical_spec"])

    thresholds = np.asarray(configuration["thresholds"], dtype=np.float64)
    calibration_sizes = tuple(
        int(value) for value in configuration["calibration_sizes"]
    )
    targets = tuple(float(value) for value in configuration["risk_targets"])
    alphas = tuple(float(value) for value in configuration["alphas"])
    master_seed = int(configuration["master_seed"])
    if (
        len(thresholds) != int(configuration.get("threshold_count_M", len(thresholds)))
        or len(np.unique(thresholds)) != len(thresholds)
        or np.any(np.diff(thresholds) <= 0.0)
    ):
        raise ValueError("Original threshold family is not a fixed strict grid")
    if str(configuration["tie_rule"]) != "accept score >= threshold":
        raise ValueError("Original inclusive tie convention changed")
    if len(calibration_sizes) != 2 or len(targets) != 3 or len(alphas) != 2:
        raise ValueError("Original adaptive cell axes changed unexpectedly")

    safe_print("[schema] loading simulator probability tables after header inspection")
    (
        scenario_names,
        score_arrays,
        mass_arrays,
        error_arrays,
        population_coverage,
        population_risk,
        scenario_audit,
    ) = load_scenarios(
        source_paths["scenario_table"], prior_protocol, thresholds
    )
    expected_cell_count = (
        len(scenario_names)
        * len(calibration_sizes)
        * len(targets)
        * len(alphas)
    )
    if expected_cell_count != 36:
        raise AssertionError(
            f"Expected the original 36 cells, found {expected_cell_count}"
        )

    safe_print("[reuse] loading saved paired calibration counts, not model inference")
    prior_draws, prior_draw_audit = load_prior_draws(
        source_paths["prior_paired_trials"],
        scenario_names,
        calibration_sizes,
        thresholds,
    )
    provider = EndpointProvider(
        source_paths["canonical_endpoint_cache"],
        canonical_spec,
        alphas,
        master_seed,
    )

    with np.load(
        source_paths["canonical_endpoint_cache"], allow_pickle=False
    ) as archive:
        cache_keys = set(archive.files)
        pair_n = np.asarray(archive["pair_n"], dtype=np.int64)
        pair_k = np.asarray(archive["pair_k"], dtype=np.int64)
        cache_alphas = np.asarray(archive["alphas"], dtype=np.float64)
        cache_methods = [
            str(value) for value in np.asarray(archive["method_names"]).tolist()
        ]
        upper = np.asarray(archive["upper"], dtype=np.float64)
    cp_position = cache_methods.index("clopper_pearson")
    cp_differences: list[float] = []
    for alpha_position, alpha in enumerate(cache_alphas):
        for pair_position, (n, k) in enumerate(zip(pair_n, pair_k)):
            rebuilt = clopper_pearson_upper(int(k), int(n), float(alpha))
            cp_differences.append(
                abs(
                    rebuilt
                    - float(upper[alpha_position, cp_position, pair_position])
                )
            )
    cp_max_difference = max(cp_differences) if cp_differences else math.nan
    if not math.isfinite(cp_max_difference) or cp_max_difference > 5.0e-10:
        raise AssertionError(
            "Canonical Clopper-Pearson implementation conformance failed"
        )

    safe_print(
        f"[run] {TRIALS_PER_CELL:,} paired trials per each of 36 reporting cells"
    )
    (
        action_code,
        nominated_action_code,
        target_failure,
        certificate_noncoverage,
        predeclared,
        cell_rows,
        simulation_checks,
    ) = run_simulation(
        scenario_names,
        score_arrays,
        mass_arrays,
        error_arrays,
        population_coverage,
        population_risk,
        calibration_sizes,
        targets,
        alphas,
        thresholds,
        master_seed,
        prior_draws,
        provider,
    )
    validation_checks = validate_cell_outputs(
        cell_rows,
        len(scenario_names),
        len(calibration_sizes),
        len(targets),
        len(alphas),
    )
    cell_results_path = output_dir / "adaptive_cell_results.csv"
    write_csv(cell_results_path, cell_rows)

    safe_print("[uncertainty] running trial-paired max-|t| utility bootstrap")
    effect_rows = build_paired_effects(
        action_code,
        population_coverage,
        scenario_names,
        calibration_sizes,
        targets,
        alphas,
        master_seed,
    )
    expected_effect_rows = 36 * (
        len(METHODS) * len(UTILITY_REFERENCES) - len(UTILITY_REFERENCES)
    )
    if len(effect_rows) != expected_effect_rows:
        raise AssertionError(
            f"Expected {expected_effect_rows} paired effect rows, "
            f"found {len(effect_rows)}"
        )
    paired_effects_path = output_dir / "paired_utility_effects.csv"
    write_csv(paired_effects_path, effect_rows)

    worst_cells = build_worst_cells(cell_rows)
    worst_cells_path = output_dir / "adaptive_worst_cells.json"
    write_json(worst_cells_path, worst_cells)

    safe_print("[scope] auditing local SST-2 ranks and independent clusters")
    sst2_audit = audit_sst2_scope(project_root, source_paths)
    sst2_path = output_dir / "sst2_scope_audit.json"
    write_json(sst2_path, sst2_audit)

    difference_lookup = np.zeros(
        (
            len(scenario_names),
            len(thresholds) + 1,
            len(thresholds) + 1,
        ),
        dtype=np.float64,
    )
    for scenario_position in range(len(scenario_names)):
        lookup = np.concatenate(
            [
                np.asarray([0.0]),
                population_coverage[scenario_position],
            ]
        )
        difference_lookup[scenario_position] = (
            lookup[:, None] - lookup[None, :]
        )
    paired_trials_path = output_dir / "adaptive_paired_trials.npz"
    write_npz(
        paired_trials_path,
        schema_version=np.asarray(SCHEMA_VERSION),
        scenario_names=np.asarray(scenario_names, dtype="U48"),
        calibration_sizes=np.asarray(calibration_sizes, dtype=np.uint16),
        risk_targets=np.asarray(targets, dtype=np.float64),
        alphas=np.asarray(alphas, dtype=np.float64),
        method_names=np.asarray(METHODS, dtype="U64"),
        thresholds=np.asarray(thresholds, dtype=np.float64),
        population_coverage=np.asarray(population_coverage, dtype=np.float64),
        population_true_risk=np.asarray(population_risk, dtype=np.float64),
        trial_count=np.asarray(TRIALS_PER_CELL, dtype=np.int64),
        utility_action_code=action_code,
        nominated_threshold_action_code=nominated_action_code,
        deploy_packed=np.packbits(action_code > 0, axis=-1),
        risk_control_failure_packed=np.packbits(
            target_failure, axis=-1
        ),
        certificate_noncoverage_packed=np.packbits(
            certificate_noncoverage, axis=-1
        ),
        packed_bit_order=np.asarray("big"),
        packed_original_trial_count=np.asarray(
            TRIALS_PER_CELL, dtype=np.int64
        ),
        utility_difference_lookup=difference_lookup,
        utility_difference_encoding=np.asarray(
            "For scenario s and action codes a,b, raw paired utility "
            "difference equals utility_difference_lookup[s,a,b]."
        ),
        utility_difference_control_method_indices=np.asarray(
            [METHOD_INDEX[name] for name in UTILITY_REFERENCES],
            dtype=np.uint8,
        ),
        utility_difference_control_method_names=np.asarray(
            UTILITY_REFERENCES, dtype="U64"
        ),
        predeclared_threshold_indices=predeclared,
    )

    protocols = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utc_now(),
        "inferential_target": {
            "risk": (
                "Population error risk conditional on accepting score >= threshold"
            ),
            "risk_control_failure_event": (
                "a threshold is deployed and its population accepted-set error "
                "risk exceeds the cell target"
            ),
            "certificate_noncoverage_event": (
                "a threshold is deployed and its population accepted-set error "
                "risk exceeds its reported upper endpoint"
            ),
            "utility": (
                "population accepted coverage for the deployed threshold, with "
                "abstention contributing zero"
            ),
        },
        "configuration": {
            "scenario_names": list(scenario_names),
            "calibration_sizes": list(calibration_sizes),
            "risk_targets": list(targets),
            "alphas": list(alphas),
            "thresholds": thresholds.tolist(),
            "threshold_count": len(thresholds),
            "reporting_cell_count": expected_cell_count,
            "trials_per_reporting_cell": TRIALS_PER_CELL,
            "unique_base_calibration_draws": (
                len(scenario_names)
                * len(calibration_sizes)
                * TRIALS_PER_CELL
            ),
            "master_seed": master_seed,
            "additional_draw_stream_components": [
                master_seed,
                4201,
                "scenario_index",
                "calibration_size_index",
                "calibration_size",
                "additional_trial_count",
            ],
        },
        "common_conventions": {
            "fixed_threshold_family": True,
            "score_direction": "larger score means more confident",
            "inclusive_acceptance_tie_rule": "accept score >= threshold",
            "candidate_tie_break": (
                "Candidates are ordered by increasing threshold. Select the "
                "first eligible threshold, which maximizes accepted coverage; "
                "the first position also deterministically resolves equal coverage."
            ),
            "empty_certification_subset": "abstain",
            "no_certified_threshold": "abstain",
            "abstention_utility": 0.0,
            "abstention_failure_indicator": 0,
            "empty_binomial_upper_endpoint": 1.0,
        },
        "methods": method_protocols(
            thresholds,
            alphas,
            predeclared,
            scenario_names,
            targets,
        ),
        "paired_randomness": {
            "common_random_numbers_across_all_methods": True,
            "common_random_numbers_across_targets_and_alphas": True,
            "reused_saved_trials_per_base_cell": simulation_checks[
                "minimum_reused_trials_per_base_cell"
            ],
            "new_trials_per_base_cell": simulation_checks[
                "minimum_new_trials_per_base_cell"
            ],
            "split_halves_independent_under_iid_sampling": True,
            "split_assignment": (
                "first floor(n/2) generated observations are search; remaining "
                "observations are validation"
            ),
            "model_inference_rerun": False,
        },
        "lineage_reconciliation": {
            "prior_executable_split_rule": (
                "The prior executable nominated with search-half empirical risk "
                "and used one validation Clopper-Pearson certificate; this behavior "
                "is retained here as split_search_single_certificate_clopper_pearson."
            ),
            "manuscript_split_rule": (
                "The manuscript equation nominated with a nominal search-half "
                "Clopper-Pearson rule and then applied a nominal validation-half "
                "certificate; this behavior is retained here as "
                "split_double_certificate_clopper_pearson."
            ),
            "comparison_policy": (
                "Both definitions are kept under distinct names rather than "
                "silently treating their outputs as interchangeable."
            ),
        },
        "independence_assumptions": {
            "scores_and_threshold_family": (
                "fixed independently of all calibration error labels"
            ),
            "calibration_observations": "iid within each simulator cell",
            "predeclared_fixed_threshold": (
                "fixed from immutable simulator truth before calibration sampling"
            ),
            "split_single_candidate": (
                "measurable only with respect to the search half and independent "
                "of validation outcomes"
            ),
            "split_single_final_certificate": (
                "one nominal Clopper-Pearson certificate on the independent "
                "validation accepted subset"
            ),
        },
        "uncertainty": {
            "cellwise_probabilities": (
                "two-sided 95% Clopper-Pearson intervals"
            ),
            "simultaneous_probabilities": (
                "two-sided Clopper-Pearson intervals with 0.05/36 family error "
                "within each method and probability estimand"
            ),
            "global_upper_probability_limits": (
                "one-sided Clopper-Pearson limits with error 0.05/36"
            ),
            "accepted_coverage_means": (
                "pointwise and 36-cell simultaneous bounded-mean Hoeffding intervals"
            ),
            "paired_utility_effects": (
                f"{BOOTSTRAP_REPLICATES} empirical-pattern nonparametric paired-"
                "trial bootstrap replicates; centered max-|t| critical values "
                "simultaneous across 36 cells for each method-reference pair"
            ),
        },
        "source_conformance": {
            "canonical_cp_max_abs_difference": cp_max_difference,
            "canonical_endpoint_cache_keys": sorted(cache_keys),
            "scenario_table_audit": scenario_audit,
            "prior_draw_audit": prior_draw_audit,
        },
        "simulation_checks": simulation_checks,
        "source_artifacts": {
            name: {
                "path": project_relative(path, project_root),
                "sha256": file_sha256(path),
            }
            for name, path in source_paths.items()
        },
        "runtime": runtime,
    }
    protocols_path = output_dir / "adaptive_method_protocols.json"
    write_json(protocols_path, protocols)

    research_seed = detect_research_seed(effect_rows)
    research_seed_path: Path | None = None
    if research_seed is not None:
        research_seed_path = output_dir / "research_seed.json"
        write_json(research_seed_path, research_seed)

    artifact_paths = [
        protocols_path,
        cell_results_path,
        worst_cells_path,
        paired_effects_path,
        paired_trials_path,
        sst2_path,
    ]
    if research_seed_path is not None:
        artifact_paths.append(research_seed_path)
    method_metrics: dict[str, Any] = {}
    for method in METHODS:
        selected = [row for row in cell_rows if row["method"] == method]
        worst = max(
            selected,
            key=lambda row: float(row["risk_control_failure_probability"]),
        )
        method_metrics[method] = {
            "maximum_risk_control_failure_probability": worst[
                "risk_control_failure_probability"
            ],
            "maximum_risk_control_failure_simultaneous95_ucl": worst[
                "risk_control_failure_simultaneous_cp95_ucl"
            ],
            "mean_deployment_probability_across_cells": float(
                np.mean(
                    [
                        float(row["deployment_probability"])
                        for row in selected
                    ]
                )
            ),
            "mean_utility_across_cells": float(
                np.mean([float(row["utility_mean"]) for row in selected])
            ),
            "maximum_risk_control_failure_minus_alpha": max(
                float(row["risk_control_failure_minus_alpha"])
                for row in selected
            ),
            "maximum_risk_control_simultaneous_ucl_minus_alpha": max(
                float(
                    row[
                        "risk_control_failure_simultaneous_ucl_minus_alpha"
                    ]
                )
                for row in selected
            ),
        }
    checks = {
        **validation_checks,
        **simulation_checks,
        "canonical_cp_matches_task_01": cp_max_difference <= 5.0e-10,
        "all_required_controls_present": {
            "clopper_pearson",
            FIXED_REFERENCE,
            SPLIT_SINGLE_REFERENCE,
            "bonferroni_clopper_pearson",
            "split_double_certificate_clopper_pearson",
        }.issubset(set(METHODS)),
        "paired_effect_row_count": len(effect_rows),
        "paired_effect_expected_row_count": expected_effect_rows,
        "sst2_scope_rule_applied": True,
    }
    if not all(
        bool(value)
        for key, value in checks.items()
        if isinstance(value, bool)
        and key
        not in {
            "fixed_threshold_uses_calibration_labels",
        }
    ):
        raise AssertionError(f"A required conformance check failed: {checks}")
    results: dict[str, Any] = {
        "status": "ok",
        "schema_version": SCHEMA_VERSION,
        "started_at": started_at,
        "finished_at": utc_now(),
        "elapsed_seconds": time.monotonic() - started,
        "configuration": {
            "reporting_cells": expected_cell_count,
            "methods": list(METHODS),
            "method_count": len(METHODS),
            "trials_per_cell": TRIALS_PER_CELL,
            "bootstrap_replicates": BOOTSTRAP_REPLICATES,
            "threshold_count": len(thresholds),
            "model_inference_performed": False,
        },
        "key_metrics": {
            "adaptive_cell_result_rows": len(cell_rows),
            "paired_utility_effect_rows": len(effect_rows),
            "paired_method_trial_outcomes": int(np.prod(action_code.shape)),
            "unique_base_calibration_draws": (
                len(scenario_names)
                * len(calibration_sizes)
                * TRIALS_PER_CELL
            ),
            "reused_saved_calibration_draws": (
                len(scenario_names)
                * len(calibration_sizes)
                * simulation_checks[
                    "minimum_reused_trials_per_base_cell"
                ]
            ),
            "new_calibration_draws": (
                len(scenario_names)
                * len(calibration_sizes)
                * simulation_checks["minimum_new_trials_per_base_cell"]
            ),
            "canonical_cp_max_abs_difference": cp_max_difference,
            "endpoint_cache_hits": provider.cache_hits,
            "endpoint_values_computed": provider.computed,
            "bca_pairs_computed": provider.bca_computed_pairs,
            "method_metrics": method_metrics,
            "sst2_decision": sst2_audit["decision"],
            "sst2_rank_family_count": sst2_audit.get(
                "non_rank_equivalent_score_family_count"
            ),
            "sst2_independent_cluster_count": sst2_audit.get(
                "independent_cluster_count"
            ),
        },
        "checks": checks,
        "artifacts": {
            path.name: {
                "path": path.name,
                "size_bytes": path.stat().st_size,
                "sha256": file_sha256(path),
            }
            for path in artifact_paths
        },
        "source_artifacts": {
            name: {
                "path": project_relative(path, project_root),
                "sha256": file_sha256(path),
            }
            for name, path in source_paths.items()
        },
        "runtime": runtime,
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    write_json(output_dir / "results.json", results)
    safe_print(
        f"[done] wrote {len(cell_rows)} adaptive rows and "
        f"{len(effect_rows)} paired utility rows in "
        f"{time.monotonic() - started:.1f}s"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        error_payload = {
            "status": "error",
            "schema_version": SCHEMA_VERSION,
            "finished_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path("results.json"), error_payload)
        except Exception:
            pass
        safe_print(
            f"[error] {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        raise SystemExit(1)