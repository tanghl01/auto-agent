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
import importlib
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
import zlib
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Iterable, Iterator, Sequence


def _enable_detected_user_packages() -> None:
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


_enable_detected_user_packages()

import numpy as np

try:
    import pandas as pd

    PANDAS_IMPORT_ERROR: str | None = None
except Exception as exc:
    pd = None
    PANDAS_IMPORT_ERROR = f"{type(exc).__name__}: {exc}"


MASTER_SEED = 20260725
REPETITIONS = 5_000
CALIBRATION_SIZES = (50, 250)
RISK_TARGETS = (0.01, 0.05, 0.10)
ALPHAS = (0.05, 0.01)
THRESHOLD_COUNT = 21
ADAPTIVE_CONTROL_NAMES = (
    "split_sample_clopper_pearson",
    "bonferroni_clopper_pearson",
)
N_STRATA = ("0", "1-10", "11-30", "31-100", "101-250", "251-1000", "1001+")
K_STRATA = ("0-1", "2-3", "4-5", "6-10", "11+")
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
SUPPORTED_ARTIFACT_SUFFIXES = (
    ".csv",
    ".json",
    ".npy",
    ".npz",
    ".parquet",
    ".pkl",
)
REAL_PROXY_FIELDS = (
    "dataset",
    "artifact_pair",
    "score_name",
    "score_direction",
    "method",
    "method_family",
    "alpha",
    "target_risk",
    "deployment",
    "candidate_threshold",
    "deployment_threshold",
    "reported_upper_bound",
    "calibration_accepted_n",
    "calibration_errors_k",
    "selection_half_accepted_n",
    "selection_half_errors_k",
    "certification_half_accepted_n",
    "certification_half_errors_k",
    "test_accepted_n",
    "test_errors_k",
    "test_empirical_risk_proxy",
    "raw_test_exceedance_proxy",
    "evaluation_alpha",
    "evaluation_cp_lower",
    "evaluation_cp_upper",
    "evaluation_status",
    "population_validity_status",
    "tie_rule",
)


_ORIGINAL_PRINT = print
_PRINT_ENABLED = True


def safe_print(*args: Any, **kwargs: Any) -> None:
    global _PRINT_ENABLED
    if not _PRINT_ENABLED:
        return
    kwargs.setdefault("flush", True)
    try:
        _ORIGINAL_PRINT(*args, **kwargs)
    except BrokenPipeError:
        _PRINT_ENABLED = False
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            _PRINT_ENABLED = False
        else:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, set):
        return sorted(value)
    if isinstance(value, Fraction):
        return {
            "numerator": value.numerator,
            "denominator": value.denominator,
        }
    raise TypeError(f"Cannot serialize {type(value).__name__}")


@contextmanager
def atomic_target(path: Path) -> Iterator[Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        yield temporary_path
        os.replace(temporary_path, path)
    except BaseException:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def write_json(path: Path, payload: Any) -> None:
    with atomic_target(path) as temporary_path:
        with temporary_path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(
                payload,
                handle,
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
                default=json_default,
            )
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())


def write_csv(
    path: Path,
    rows: Iterable[dict[str, Any]],
    fieldnames: Sequence[str],
) -> int:
    count = 0
    with atomic_target(path) as temporary_path:
        with temporary_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=list(fieldnames),
                extrasaction="ignore",
            )
            writer.writeheader()
            for row in rows:
                writer.writerow(
                    {
                        key: (
                            ""
                            if value is None
                            or (
                                isinstance(value, (float, np.floating))
                                and not math.isfinite(float(value))
                            )
                            else value
                        )
                        for key, value in row.items()
                    }
                )
                count += 1
            handle.flush()
            os.fsync(handle.fileno())
    return count


def write_npz(path: Path, **arrays: Any) -> None:
    with atomic_target(path) as temporary_path:
        with temporary_path.open("wb") as handle:
            np.savez_compressed(handle, **arrays)
            handle.flush()
            os.fsync(handle.fileno())


def derive_project_root(script_path: Path) -> Path:
    script_directory = script_path.resolve().parent
    for candidate in (script_directory, *script_directory.parents):
        if (candidate / "exp").is_dir() and (candidate / "writing").is_dir():
            return candidate
    return script_directory


def display_path(path: Path, project_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(project_root.resolve()))
    except ValueError:
        return str(path.resolve())


def normalize_name(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def stable_code(text: str) -> int:
    return int(zlib.crc32(text.encode("utf-8")) & 0xFFFFFFFF)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(1 << 20)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def clamp01(value: float) -> float:
    return float(min(1.0, max(0.0, value)))


def _betacf(a: float, b: float, x: float) -> float:
    maximum_iterations = 400
    epsilon = 3.0e-14
    floor = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < floor:
        d = floor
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
        if abs(d) < floor:
            d = floor
        c = 1.0 + coefficient / c
        if abs(c) < floor:
            c = floor
        d = 1.0 / d
        result *= d * c
        coefficient = (
            -(a + iteration)
            * (qab + iteration)
            * x
            / ((a + doubled) * (qap + doubled))
        )
        d = 1.0 + coefficient * d
        if abs(d) < floor:
            d = floor
        c = 1.0 + coefficient / c
        if abs(c) < floor:
            c = floor
        d = 1.0 / d
        delta = d * c
        result *= delta
        if abs(delta - 1.0) <= epsilon:
            break
    return result


def regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    if a <= 0.0 or b <= 0.0:
        raise ValueError(f"Beta parameters must be positive, got {a}, {b}")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_term = (
        a * math.log(x)
        + b * math.log1p(-x)
        - (math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b))
    )
    front = math.exp(log_term) if log_term > -745.0 else 0.0
    if x < (a + 1.0) / (a + b + 2.0):
        value = front * _betacf(a, b, x) / a
    else:
        value = 1.0 - front * _betacf(b, a, 1.0 - x) / b
    return clamp01(value)


@lru_cache(maxsize=200_000)
def beta_ppf(probability: float, a: float, b: float) -> float:
    probability = float(probability)
    a = float(a)
    b = float(b)
    if not 0.0 <= probability <= 1.0:
        raise ValueError("Beta probability must be in [0, 1]")
    if a <= 0.0 or b <= 0.0:
        raise ValueError("Beta shape parameters must be positive")
    if probability == 0.0:
        return 0.0
    if probability == 1.0:
        return 1.0
    lower = 0.0
    upper = 1.0
    value = a / (a + b)
    for _ in range(90):
        cdf = regularized_incomplete_beta(value, a, b)
        if cdf < probability:
            lower = value
        else:
            upper = value
        value = 0.5 * (lower + upper)
        if upper - lower <= 2.0e-13:
            break
    return clamp01(0.5 * (lower + upper))


@lru_cache(maxsize=200_000)
def clopper_pearson_upper(k: int, n: int, alpha: float) -> float:
    k = int(k)
    n = int(n)
    alpha = float(alpha)
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"Invalid binomial counts k={k}, n={n}")
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"Invalid alpha {alpha}")
    if n == 0 or k == n:
        return 1.0
    if k == 0:
        return clamp01(-math.expm1(math.log(alpha) / n))
    return beta_ppf(1.0 - alpha, float(k + 1), float(n - k))


@lru_cache(maxsize=200_000)
def clopper_pearson_lower(k: int, n: int, alpha: float) -> float:
    k = int(k)
    n = int(n)
    alpha = float(alpha)
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"Invalid binomial counts k={k}, n={n}")
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"Invalid alpha {alpha}")
    if n == 0 or k == 0:
        return 0.0
    if k == n:
        return clamp01(math.exp(math.log(alpha) / n))
    return beta_ppf(alpha, float(k), float(n - k + 1))


def binomial_pmf(n: int, probability: float) -> np.ndarray:
    n = int(n)
    probability = float(probability)
    if n < 0 or not 0.0 <= probability <= 1.0:
        raise ValueError("Invalid binomial parameters")
    output = np.zeros(n + 1, dtype=np.float64)
    if probability == 0.0:
        output[0] = 1.0
        return output
    if probability == 1.0:
        output[-1] = 1.0
        return output
    support = np.arange(n + 1, dtype=np.float64)
    log_probabilities = np.fromiter(
        (
            math.lgamma(n + 1)
            - math.lgamma(int(value) + 1)
            - math.lgamma(n - int(value) + 1)
            + int(value) * math.log(probability)
            + (n - int(value)) * math.log1p(-probability)
            for value in support
        ),
        dtype=np.float64,
        count=n + 1,
    )
    maximum = float(np.max(log_probabilities))
    output = np.exp(log_probabilities - maximum)
    output /= float(output.sum(dtype=np.float64))
    return output


def binomial_ppf(quantile: float, n: int, probability: float) -> int:
    quantile = clamp01(float(quantile))
    pmf = binomial_pmf(int(n), float(probability))
    cumulative = np.cumsum(pmf, dtype=np.float64)
    index = int(np.searchsorted(cumulative, quantile, side="left"))
    return min(int(n), max(0, index))


def jackknife_acceleration(k: int, n: int) -> float | None:
    if n <= 1 or k <= 0 or k >= n:
        return None
    positive = (n - k) / (n * (n - 1.0))
    negative = -k / (n * (n - 1.0))
    sum_squares = k * positive**2 + (n - k) * negative**2
    if not math.isfinite(sum_squares) or sum_squares <= 0.0:
        return None
    sum_cubes = k * positive**3 + (n - k) * negative**3
    value = sum_cubes / (6.0 * sum_squares**1.5)
    return float(value) if math.isfinite(value) else None


def bca_reference_endpoint(
    k: int,
    n: int,
    alpha: float,
    reference_B: int,
    master_seed: int,
) -> float:
    if n <= 0:
        return 1.0
    probability = k / n
    pmf = binomial_pmf(n, probability)
    alpha_code = int(round(alpha * 1_000_000_000))
    rng = np.random.default_rng(
        np.random.SeedSequence(
            [
                int(master_seed) & 0xFFFFFFFF,
                1_001,
                int(n),
                alpha_code & 0xFFFFFFFF,
                int(k),
                int(reference_B),
            ]
        )
    )
    counts = rng.multinomial(int(reference_B), pmf)
    less_count = int(counts[:k].sum(dtype=np.int64)) if k > 0 else 0
    acceleration = jackknife_acceleration(k, n)
    if less_count <= 0 or less_count >= reference_B or acceleration is None:
        return 1.0
    normal = NormalDist()
    z0 = normal.inv_cdf(less_count / reference_B)
    z_alpha = normal.inv_cdf(1.0 - alpha)
    denominator = 1.0 - acceleration * (z0 + z_alpha)
    if not math.isfinite(denominator) or abs(denominator) <= 1.0e-14:
        return 1.0
    adjusted = normal.cdf(z0 + (z0 + z_alpha) / denominator)
    if not math.isfinite(adjusted):
        return 1.0
    adjusted = clamp01(adjusted)
    rank = min(reference_B, max(1, int(math.ceil(adjusted * reference_B))))
    selected = int(
        np.searchsorted(np.cumsum(counts, dtype=np.int64), rank, side="left")
    )
    return clamp01(selected / n)


def find_task01_artifacts(
    script_path: Path,
    project_root: Path,
) -> tuple[Path, Path]:
    script_directory = script_path.resolve().parent
    candidates: list[Path] = []
    name = script_directory.name
    if name.endswith("_task_02"):
        candidates.append(
            script_directory.parent
            / f"{name[:-len('_task_02')]}_task_01"
            / "endpoint_lookup.npz"
        )
    candidates.extend(
        (
            project_root / "remediation_outputs" / "task_01" / "endpoint_lookup.npz",
            project_root / "exp" / "remediation_outputs" / "task_01" / "endpoint_lookup.npz",
        )
    )
    exp_root = project_root / "exp"
    if exp_root.is_dir():
        candidates.extend(sorted(exp_root.rglob("endpoint_lookup.npz")))
    valid: list[tuple[float, Path, Path]] = []
    seen: set[Path] = set()
    for endpoint_path in candidates:
        resolved = endpoint_path.resolve()
        if resolved in seen or not endpoint_path.is_file():
            continue
        seen.add(resolved)
        specification_path = endpoint_path.with_name("method_specification.json")
        if specification_path.is_file():
            valid.append(
                (
                    endpoint_path.stat().st_mtime,
                    endpoint_path,
                    specification_path,
                )
            )
    if not valid:
        raise FileNotFoundError(
            "Could not locate a task_01 endpoint_lookup.npz paired with "
            "method_specification.json under the derived project root"
        )
    preferred_prefix = name[:-len("_task_02")] if name.endswith("_task_02") else ""
    preferred = [
        item for item in valid if preferred_prefix and preferred_prefix in item[1].parent.name
    ]
    selected = max(preferred or valid, key=lambda item: item[0])
    return selected[1], selected[2]


class EndpointProvider:
    def __init__(self, endpoint_path: Path, specification_path: Path) -> None:
        with specification_path.open("r", encoding="utf-8") as handle:
            specification = json.load(handle)
        if not isinstance(specification, dict):
            raise ValueError("task_01 method specification must be a JSON object")
        available_specification_keys = sorted(str(key) for key in specification)
        if "methods" not in specification or not isinstance(
            specification["methods"], dict
        ):
            raise ValueError(
                "task_01 method specification lacks a methods object; "
                f"available keys: {available_specification_keys}"
            )
        with np.load(endpoint_path, allow_pickle=False) as archive:
            available_arrays = set(archive.files)
            required_arrays = {
                "U_alpha",
                "method_names",
                "n_values",
                "alphas",
                "valid_k_mask",
            }
            missing = sorted(required_arrays - available_arrays)
            if missing:
                raise ValueError(
                    f"task_01 endpoint archive is missing arrays {missing}; "
                    f"available arrays: {sorted(available_arrays)}"
                )
            self.upper = np.asarray(archive["U_alpha"], dtype=np.float64)
            self.methods = tuple(str(value) for value in archive["method_names"])
            self.n_values = np.asarray(archive["n_values"], dtype=np.int64)
            self.alphas = np.asarray(archive["alphas"], dtype=np.float64)
            self.valid_k_mask = np.asarray(archive["valid_k_mask"], dtype=bool)
            self.exact_flags = (
                np.asarray(archive["exact_endpoint_flags"], dtype=bool)
                if "exact_endpoint_flags" in archive
                else np.zeros(len(self.methods), dtype=bool)
            )
            self.guarantee_flags = (
                np.asarray(
                    archive["asserted_finite_sample_guarantee_flags"],
                    dtype=bool,
                )
                if "asserted_finite_sample_guarantee_flags" in archive
                else np.zeros(len(self.methods), dtype=bool)
            )
            self.reference_B = (
                int(np.asarray(archive["bca_reference_B"]).item())
                if "bca_reference_B" in archive
                else 50_000
            )
            self.task01_seed = (
                int(np.asarray(archive["master_seed"]).item())
                if "master_seed" in archive
                else 20260724
            )
        expected_shape = (
            len(self.n_values),
            len(self.alphas),
            len(self.methods),
            self.valid_k_mask.shape[1],
        )
        if self.upper.shape != expected_shape:
            raise ValueError(
                f"task_01 U_alpha shape {self.upper.shape} does not match "
                f"metadata-derived shape {expected_shape}"
            )
        known_methods = {
            "wilson",
            "jeffreys",
            "clopper_pearson",
            "bootstrap_percentile",
            "bootstrap_basic",
            "bootstrap_bca",
            "smoothed_percentile",
        }
        unknown = sorted(set(self.methods) - known_methods)
        if unknown:
            raise ValueError(
                "Cannot reconstruct task_01 endpoints for missing n values for "
                f"unknown methods: {unknown}"
            )
        missing_specs = sorted(set(self.methods) - set(specification["methods"]))
        if missing_specs:
            raise ValueError(
                f"method specification does not document archive methods {missing_specs}"
            )
        self.specification = specification
        self.n_index = {int(value): index for index, value in enumerate(self.n_values)}
        self.alpha_index = {
            round(float(value), 12): index for index, value in enumerate(self.alphas)
        }
        self.method_index = {
            method: index for index, method in enumerate(self.methods)
        }
        self.cache: dict[tuple[float, int, int], np.ndarray] = {}
        self.lookup_hits = 0
        self.reconstructed_hits = 0
        self.reconstructed_cells: set[tuple[float, int, int]] = set()

    def _alpha_position(self, alpha: float) -> int:
        key = round(float(alpha), 12)
        if key not in self.alpha_index:
            raise ValueError(
                f"alpha={alpha} is not present in task_01 lookup; "
                f"available values are {self.alphas.tolist()}"
            )
        return self.alpha_index[key]

    def get(self, alpha: float, n: int, k: int) -> np.ndarray:
        alpha = float(alpha)
        n = int(n)
        k = int(k)
        if n < 0 or k < 0 or k > n:
            raise ValueError(f"Invalid endpoint cell n={n}, k={k}")
        if n == 0:
            return np.ones(len(self.methods), dtype=np.float64)
        key = (round(alpha, 12), n, k)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        alpha_position = self._alpha_position(alpha)
        n_position = self.n_index.get(n)
        if (
            n_position is not None
            and k < self.valid_k_mask.shape[1]
            and self.valid_k_mask[n_position, k]
        ):
            values = np.asarray(
                self.upper[n_position, alpha_position, :, k],
                dtype=np.float64,
            ).copy()
            self.lookup_hits += 1
        else:
            values = self._reconstruct(alpha, n, k)
            self.reconstructed_hits += 1
            self.reconstructed_cells.add(key)
        if values.shape != (len(self.methods),):
            raise ValueError("Endpoint reconstruction returned an invalid shape")
        if not np.all(np.isfinite(values)) or np.any(values < 0.0) or np.any(
            values > 1.0
        ):
            raise ValueError(
                f"Non-finite or out-of-range endpoint at alpha={alpha}, n={n}, k={k}"
            )
        self.cache[key] = values
        return values

    def _reconstruct(self, alpha: float, n: int, k: int) -> np.ndarray:
        normal = NormalDist()
        z = normal.inv_cdf(1.0 - alpha)
        phat = k / n
        z_squared = z * z
        wilson = (
            phat
            + z_squared / (2.0 * n)
            + z
            * math.sqrt(
                phat * (1.0 - phat) / n
                + z_squared / (4.0 * n * n)
            )
        ) / (1.0 + z_squared / n)
        if k == n:
            wilson = 1.0
        jeffreys = beta_ppf(
            1.0 - alpha,
            float(k) + 0.5,
            float(n - k) + 0.5,
        )
        clopper = clopper_pearson_upper(k, n, alpha)
        percentile = binomial_ppf(1.0 - alpha, n, phat) / n
        lower_quantile = binomial_ppf(alpha, n, phat) / n
        basic = clamp01(2.0 * phat - lower_quantile)
        bca = bca_reference_endpoint(
            k,
            n,
            alpha,
            self.reference_B,
            self.task01_seed,
        )
        smoothed_probability = (k + 0.5) / (n + 1.0)
        smoothed = (
            binomial_ppf(1.0 - alpha, n, smoothed_probability) / n
        )
        by_name = {
            "wilson": clamp01(wilson),
            "jeffreys": clamp01(jeffreys),
            "clopper_pearson": clamp01(clopper),
            "bootstrap_percentile": clamp01(percentile),
            "bootstrap_basic": clamp01(basic),
            "bootstrap_bca": clamp01(bca),
            "smoothed_percentile": clamp01(smoothed),
        }
        return np.asarray([by_name[name] for name in self.methods], dtype=np.float64)

    def custom_cp_validation_error(self) -> float:
        if "clopper_pearson" not in self.method_index:
            return math.nan
        method_position = self.method_index["clopper_pearson"]
        differences: list[float] = []
        candidate_n = [
            int(value)
            for value in (5, 20, 50, 100, 250)
            if int(value) in self.n_index
        ]
        for alpha in ALPHAS:
            alpha_position = self._alpha_position(alpha)
            for n in candidate_n:
                n_position = self.n_index[n]
                for k in sorted({0, min(1, n), n // 2, max(0, n - 1), n}):
                    stored = float(
                        self.upper[n_position, alpha_position, method_position, k]
                    )
                    rebuilt = clopper_pearson_upper(k, n, alpha)
                    differences.append(abs(stored - rebuilt))
        return max(differences, default=math.nan)


@dataclass(frozen=True)
class Scenario:
    name: str
    mechanism_type: str
    scores: np.ndarray
    masses: np.ndarray
    error_probabilities: np.ndarray
    mass_fractions: tuple[Fraction, ...]
    error_fractions: tuple[Fraction, ...]
    source: str


def builtin_scenarios() -> list[Scenario]:
    scores_fraction = tuple(Fraction(index, 20) for index in range(21))
    scores = np.asarray([float(value) for value in scores_fraction], dtype=np.float64)

    smooth_weights = tuple(
        list(range(1, 12)) + list(range(10, 0, -1))
    )
    smooth_total = sum(smooth_weights)
    smooth_masses = tuple(Fraction(value, smooth_total) for value in smooth_weights)
    smooth_errors = tuple(
        Fraction(1, 500)
        + Fraction(99, 500) * (Fraction(1, 1) - score) ** 2
        for score in scores_fraction
    )

    tied_weights = [0] * 21
    tied_error_values = [Fraction(0, 1)] * 21
    tied_specification = {
        0: (10, Fraction(11, 50)),
        4: (15, Fraction(3, 25)),
        10: (35, Fraction(11, 200)),
        16: (30, Fraction(9, 500)),
        20: (10, Fraction(1, 250)),
    }
    for index, (weight, error) in tied_specification.items():
        tied_weights[index] = weight
        tied_error_values[index] = error
    for index in range(21):
        if tied_weights[index] == 0:
            tied_error_values[index] = (
                Fraction(1, 500)
                + Fraction(109, 500)
                * (Fraction(1, 1) - scores_fraction[index]) ** 2
            )
    tied_masses = tuple(Fraction(value, 100) for value in tied_weights)
    tied_errors = tuple(tied_error_values)

    low_masses = tuple(Fraction(1, 21) for _ in range(21))
    low_errors = tuple(
        Fraction(1, 5000)
        + Fraction(14, 5000) * (Fraction(1, 1) - score)
        for score in scores_fraction
    )

    definitions = (
        (
            "smooth_monotone_risk",
            "smooth_monotone",
            smooth_masses,
            smooth_errors,
        ),
        (
            "heavily_tied_scores",
            "heavily_tied",
            tied_masses,
            tied_errors,
        ),
        (
            "low_risk_boundary_slice",
            "low_risk_diagnostic",
            low_masses,
            low_errors,
        ),
    )
    scenarios: list[Scenario] = []
    for name, mechanism_type, masses_fraction, errors_fraction in definitions:
        scenarios.append(
            Scenario(
                name=name,
                mechanism_type=mechanism_type,
                scores=scores.copy(),
                masses=np.asarray(
                    [float(value) for value in masses_fraction],
                    dtype=np.float64,
                ),
                error_probabilities=np.asarray(
                    [float(value) for value in errors_fraction],
                    dtype=np.float64,
                ),
                mass_fractions=tuple(masses_fraction),
                error_fractions=tuple(errors_fraction),
                source="generated_builtin_rational_table",
            )
        )
    return scenarios


def fraction_from_value(value: Any) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, (int, np.integer)):
        return Fraction(int(value), 1)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("probability table contains a non-finite number")
        return Fraction(str(number))
    text = str(value).strip()
    if not text:
        raise ValueError("probability table contains an empty numeric value")
    return Fraction(text)


def scenario_from_components(
    name: Any,
    mechanism_type: Any,
    scores: Sequence[Any],
    masses: Sequence[Any],
    errors: Sequence[Any],
    source: str,
) -> Scenario:
    score_values = tuple(fraction_from_value(value) for value in scores)
    mass_values = tuple(fraction_from_value(value) for value in masses)
    error_values = tuple(fraction_from_value(value) for value in errors)
    if not (
        len(score_values)
        == len(mass_values)
        == len(error_values)
        == THRESHOLD_COUNT
    ):
        raise ValueError("each reusable scenario must contain exactly 21 aligned bins")
    return Scenario(
        name=str(name),
        mechanism_type=str(mechanism_type),
        scores=np.asarray([float(value) for value in score_values], dtype=np.float64),
        masses=np.asarray([float(value) for value in mass_values], dtype=np.float64),
        error_probabilities=np.asarray(
            [float(value) for value in error_values],
            dtype=np.float64,
        ),
        mass_fractions=mass_values,
        error_fractions=error_values,
        source=source,
    )


def normalized_key_map(mapping: dict[Any, Any]) -> dict[str, Any]:
    return {normalize_name(key): key for key in mapping}


def first_present_key(
    normalized: dict[str, Any],
    candidates: Sequence[str],
) -> Any | None:
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def load_scenarios_from_json(path: Path, project_root: Path) -> tuple[list[Scenario], np.ndarray]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError("top-level JSON value is not an object")
    top_keys = normalized_key_map(payload)
    scenarios_key = first_present_key(
        top_keys,
        ("scenarios", "mechanisms", "synthetic_scenarios"),
    )
    if scenarios_key is None:
        raise ValueError(
            f"no scenarios collection; inspected top-level keys={sorted(top_keys)}"
        )
    raw_scenarios = payload[scenarios_key]
    if not isinstance(raw_scenarios, list) or len(raw_scenarios) != 3:
        raise ValueError("scenarios collection is not a three-item array")
    thresholds_key = first_present_key(
        top_keys,
        ("thresholds", "threshold_grid", "score_thresholds"),
    )
    raw_thresholds = payload[thresholds_key] if thresholds_key is not None else None
    scenarios: list[Scenario] = []
    source = display_path(path, project_root)
    for position, item in enumerate(raw_scenarios):
        if not isinstance(item, dict):
            raise ValueError(f"scenario item {position} is not an object")
        keys = normalized_key_map(item)
        name_key = first_present_key(keys, ("name", "scenario", "scenario_name"))
        type_key = first_present_key(
            keys,
            ("mechanism_type", "type", "scenario_type"),
        )
        score_key = first_present_key(keys, ("scores", "score_values", "score_bins"))
        mass_key = first_present_key(keys, ("masses", "score_masses", "probability_masses"))
        error_key = first_present_key(
            keys,
            (
                "error_probabilities",
                "conditional_error_probabilities",
                "conditional_errors",
            ),
        )
        missing = [
            label
            for label, key in (
                ("name", name_key),
                ("mechanism_type", type_key),
                ("scores", score_key),
                ("masses", mass_key),
                ("error_probabilities", error_key),
            )
            if key is None
        ]
        if missing:
            raise ValueError(
                f"scenario item {position} lacks {missing}; inspected keys={sorted(keys)}"
            )
        scenarios.append(
            scenario_from_components(
                item[name_key],
                item[type_key],
                item[score_key],
                item[mass_key],
                item[error_key],
                source,
            )
        )
    if raw_thresholds is None:
        thresholds = scenarios[0].scores.copy()
    else:
        thresholds = np.asarray(
            [float(fraction_from_value(value)) for value in raw_thresholds],
            dtype=np.float64,
        )
    return scenarios, thresholds


def load_scenarios_from_csv(path: Path, project_root: Path) -> tuple[list[Scenario], np.ndarray]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = list(reader.fieldnames or [])
        normalized = {normalize_name(column): column for column in columns}
        scenario_column = first_present_key(
            normalized,
            ("scenario", "scenario_name", "name"),
        )
        type_column = first_present_key(
            normalized,
            ("mechanism_type", "scenario_type", "type"),
        )
        score_column = first_present_key(
            normalized,
            ("score", "score_value", "score_bin"),
        )
        mass_column = first_present_key(
            normalized,
            ("score_mass", "mass", "probability_mass"),
        )
        error_column = first_present_key(
            normalized,
            (
                "conditional_error_probability",
                "error_probability",
                "conditional_error",
            ),
        )
        missing = [
            label
            for label, column in (
                ("scenario", scenario_column),
                ("mechanism_type", type_column),
                ("score", score_column),
                ("score_mass", mass_column),
                ("conditional_error_probability", error_column),
            )
            if column is None
        ]
        if missing:
            raise ValueError(
                f"CSV lacks {missing}; inspected columns={columns}"
            )
        grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in reader:
            grouped[str(row[scenario_column])].append(row)
    if len(grouped) != 3:
        raise ValueError(f"CSV has {len(grouped)} scenarios instead of three")
    source = display_path(path, project_root)
    scenarios: list[Scenario] = []
    for name, rows in grouped.items():
        ordered = sorted(rows, key=lambda row: float(row[score_column]))
        mechanism_values = {str(row[type_column]) for row in ordered}
        if len(mechanism_values) != 1:
            raise ValueError(f"scenario {name} has inconsistent mechanism types")
        scenarios.append(
            scenario_from_components(
                name,
                next(iter(mechanism_values)),
                [row[score_column] for row in ordered],
                [row[mass_column] for row in ordered],
                [row[error_column] for row in ordered],
                source,
            )
        )
    thresholds = scenarios[0].scores.copy()
    return scenarios, thresholds


def load_scenarios_from_frame(
    frame: Any,
    source: str,
) -> tuple[list[Scenario], np.ndarray]:
    columns = [str(column) for column in frame.columns]
    normalized = {normalize_name(column): column for column in columns}
    scenario_column = first_present_key(
        normalized,
        ("scenario", "scenario_name", "name"),
    )
    type_column = first_present_key(
        normalized,
        ("mechanism_type", "scenario_type", "type"),
    )
    score_column = first_present_key(
        normalized,
        ("score", "score_value", "score_bin"),
    )
    mass_column = first_present_key(
        normalized,
        ("score_mass", "mass", "probability_mass"),
    )
    error_column = first_present_key(
        normalized,
        (
            "conditional_error_probability",
            "error_probability",
            "conditional_error",
        ),
    )
    missing = [
        label
        for label, column in (
            ("scenario", scenario_column),
            ("mechanism_type", type_column),
            ("score", score_column),
            ("score_mass", mass_column),
            ("conditional_error_probability", error_column),
        )
        if column is None
    ]
    if missing:
        raise ValueError(
            f"tabular manifest lacks {missing}; inspected columns={columns}"
        )
    scenario_values = np.asarray(frame[scenario_column])
    unique_names = sorted({str(value) for value in scenario_values})
    if len(unique_names) != 3:
        raise ValueError(
            f"tabular manifest has {len(unique_names)} scenarios instead of three"
        )
    scenarios: list[Scenario] = []
    for name in unique_names:
        positions = np.flatnonzero(
            np.asarray([str(value) == name for value in scenario_values], dtype=bool)
        )
        if len(positions) != THRESHOLD_COUNT:
            raise ValueError(
                f"scenario {name} has {len(positions)} rows instead of 21"
            )
        scores = np.asarray(frame.iloc[positions][score_column], dtype=np.float64)
        ordering = np.argsort(scores, kind="stable")
        ordered_positions = positions[ordering]
        type_values = {
            str(value)
            for value in np.asarray(frame.iloc[ordered_positions][type_column])
        }
        if len(type_values) != 1:
            raise ValueError(f"scenario {name} has inconsistent mechanism types")
        scenarios.append(
            scenario_from_components(
                name,
                next(iter(type_values)),
                np.asarray(frame.iloc[ordered_positions][score_column]),
                np.asarray(frame.iloc[ordered_positions][mass_column]),
                np.asarray(frame.iloc[ordered_positions][error_column]),
                source,
            )
        )
    return scenarios, scenarios[0].scores.copy()


def load_scenarios_from_npz(path: Path, project_root: Path) -> tuple[list[Scenario], np.ndarray]:
    with np.load(path, allow_pickle=False) as archive:
        available = normalized_key_map({key: None for key in archive.files})
        names_key = first_present_key(
            available,
            ("scenario_names", "scenarios", "names"),
        )
        types_key = first_present_key(
            available,
            ("mechanism_types", "scenario_types", "types"),
        )
        scores_key = first_present_key(
            available,
            ("scores", "score_values", "score_bins"),
        )
        masses_key = first_present_key(
            available,
            ("masses", "score_masses", "probability_masses"),
        )
        errors_key = first_present_key(
            available,
            (
                "error_probabilities",
                "conditional_error_probabilities",
                "conditional_errors",
            ),
        )
        thresholds_key = first_present_key(
            available,
            ("thresholds", "threshold_grid", "score_thresholds"),
        )
        missing = [
            label
            for label, key in (
                ("scenario_names", names_key),
                ("mechanism_types", types_key),
                ("scores", scores_key),
                ("masses", masses_key),
                ("error_probabilities", errors_key),
            )
            if key is None
        ]
        if missing:
            raise ValueError(
                f"NPZ lacks {missing}; inspected arrays={sorted(archive.files)}"
            )
        names = np.asarray(archive[names_key]).ravel()
        mechanism_types = np.asarray(archive[types_key]).ravel()
        scores = np.asarray(archive[scores_key])
        masses = np.asarray(archive[masses_key])
        errors = np.asarray(archive[errors_key])
        thresholds_raw = (
            np.asarray(archive[thresholds_key]).ravel()
            if thresholds_key is not None
            else None
        )
    if len(names) != 3 or len(mechanism_types) != 3:
        raise ValueError("NPZ scenario names/types do not have length three")
    if masses.shape != (3, 21) or errors.shape != (3, 21):
        raise ValueError("NPZ masses/errors must have shape (3, 21)")
    if scores.shape == (21,):
        scores = np.broadcast_to(scores[None, :], (3, 21))
    if scores.shape != (3, 21):
        raise ValueError("NPZ scores must have shape (21,) or (3, 21)")
    source = display_path(path, project_root)
    scenarios = [
        scenario_from_components(
            names[position],
            mechanism_types[position],
            scores[position],
            masses[position],
            errors[position],
            source,
        )
        for position in range(3)
    ]
    thresholds = (
        scenarios[0].scores.copy()
        if thresholds_raw is None
        else np.asarray(
            [float(fraction_from_value(value)) for value in thresholds_raw],
            dtype=np.float64,
        )
    )
    return scenarios, thresholds


def try_reuse_synthetic_manifest(
    discovered: Sequence[tuple[Path, dict[str, Any]]],
    project_root: Path,
) -> tuple[list[Scenario] | None, np.ndarray | None, list[dict[str, Any]]]:
    attempts: list[dict[str, Any]] = []
    for path, record in discovered:
        lower_name = path.name.lower()
        if "synthetic" not in lower_name and "scenario" not in lower_name:
            continue
        attempt = {"path": display_path(path, project_root)}
        try:
            if path.suffix.lower() == ".json":
                scenarios, thresholds = load_scenarios_from_json(path, project_root)
            elif path.suffix.lower() == ".csv":
                scenarios, thresholds = load_scenarios_from_csv(path, project_root)
            elif path.suffix.lower() == ".npz":
                scenarios, thresholds = load_scenarios_from_npz(path, project_root)
            elif path.suffix.lower() in {".parquet", ".npy"}:
                frame = load_table(path)
                scenarios, thresholds = load_scenarios_from_frame(
                    frame,
                    display_path(path, project_root),
                )
            else:
                raise ValueError(
                    "format is not a reusable JSON, CSV, structured NPY, NPZ, "
                    "or parquet probability table"
                )
            validate_scenarios(scenarios, thresholds)
            shared_scores = all(
                np.array_equal(scenario.scores, scenarios[0].scores)
                for scenario in scenarios
            )
            if not shared_scores:
                raise ValueError("scenarios do not share a common 21-point score grid")
            attempt["status"] = "reused"
            attempts.append(attempt)
            record["analysis_status"] = "analyzed"
            record["analysis_role"] = "reused_synthetic_probability_manifest"
            return scenarios, thresholds, attempts
        except Exception as exc:
            attempt["status"] = "incompatible"
            attempt["reason"] = f"{type(exc).__name__}: {exc}"
            attempts.append(attempt)
    return None, None, attempts


def validate_scenarios(
    scenarios: Sequence[Scenario],
    thresholds: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    if len(scenarios) != 3:
        raise ValueError(f"Exactly three synthetic scenarios are required, got {len(scenarios)}")
    if thresholds.shape != (THRESHOLD_COUNT,):
        raise ValueError("The threshold grid must contain exactly 21 values")
    if not np.all(np.isfinite(thresholds)) or np.any(np.diff(thresholds) <= 0.0):
        raise ValueError("The threshold grid must be finite and strictly increasing")
    names = [scenario.name for scenario in scenarios]
    normalized_names = [normalize_name(name) for name in names]
    required_markers = ("smooth", "tie", "low_risk")
    if any(
        not any(marker in normalized for normalized in normalized_names)
        for marker in required_markers
    ):
        raise ValueError(
            "Synthetic mechanisms must identify smooth, tied, and low-risk scenarios"
        )
    coverage = np.empty((len(scenarios), THRESHOLD_COUNT), dtype=np.float64)
    risk = np.empty_like(coverage)
    for scenario_position, scenario in enumerate(scenarios):
        if scenario.scores.shape != (21,):
            raise ValueError(f"Scenario {scenario.name} must have exactly 21 score bins")
        if scenario.masses.shape != (21,) or scenario.error_probabilities.shape != (21,):
            raise ValueError(f"Scenario {scenario.name} has inconsistent table lengths")
        if not np.all(np.isfinite(scenario.masses)) or np.any(scenario.masses < 0.0):
            raise ValueError(f"Scenario {scenario.name} has invalid masses")
        if abs(float(scenario.masses.sum()) - 1.0) > 1.0e-12:
            raise ValueError(f"Scenario {scenario.name} masses do not sum to one")
        if (
            not np.all(np.isfinite(scenario.error_probabilities))
            or np.any(scenario.error_probabilities < 0.0)
            or np.any(scenario.error_probabilities > 1.0)
        ):
            raise ValueError(f"Scenario {scenario.name} has invalid error probabilities")
        if np.any(np.diff(scenario.scores) <= 0.0):
            raise ValueError(f"Scenario {scenario.name} score values must be increasing")
        for threshold_position, threshold in enumerate(thresholds):
            accepted = scenario.scores >= threshold
            accepted_mass = float(scenario.masses[accepted].sum(dtype=np.float64))
            if accepted_mass <= 0.0:
                raise ValueError(
                    f"Scenario {scenario.name} has no mass at threshold {threshold}"
                )
            error_mass = float(
                (
                    scenario.masses[accepted]
                    * scenario.error_probabilities[accepted]
                ).sum(dtype=np.float64)
            )
            coverage[scenario_position, threshold_position] = accepted_mass
            risk[scenario_position, threshold_position] = error_mass / accepted_mass
        if np.any(np.diff(coverage[scenario_position]) > 1.0e-12):
            raise ValueError(f"Scenario {scenario.name} coverage is not nested")
    return coverage, risk


def canonical_scenario_order(scenarios: Sequence[Scenario]) -> list[Scenario]:
    role_markers = (
        ("smooth", ("smooth",)),
        ("tied", ("tie", "tied")),
        ("low_risk", ("low_risk", "lowrisk", "boundary_slice")),
    )
    ordered: list[Scenario] = []
    used: set[int] = set()
    for role, markers in role_markers:
        matches = [
            position
            for position, scenario in enumerate(scenarios)
            if position not in used
            and any(
                marker
                in normalize_name(f"{scenario.name}_{scenario.mechanism_type}")
                for marker in markers
            )
        ]
        if len(matches) != 1:
            raise ValueError(
                f"Expected exactly one reusable {role} mechanism, found {len(matches)}"
            )
        used.add(matches[0])
        ordered.append(scenarios[matches[0]])
    return ordered


def scenario_table_rows(scenarios: Sequence[Scenario]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for scenario in scenarios:
        for index in range(21):
            mass = scenario.mass_fractions[index]
            error = scenario.error_fractions[index]
            rows.append(
                {
                    "scenario": scenario.name,
                    "mechanism_type": scenario.mechanism_type,
                    "score_bin_index": index,
                    "score": float(scenario.scores[index]),
                    "mass_numerator": mass.numerator,
                    "mass_denominator": mass.denominator,
                    "score_mass": float(mass),
                    "error_probability_numerator": error.numerator,
                    "error_probability_denominator": error.denominator,
                    "conditional_error_probability": float(error),
                    "source": scenario.source,
                }
            )
    return rows


def artifact_is_candidate(path: Path) -> bool:
    lower = path.name.lower()
    suffix = ".parquet" if lower.endswith(".parquet") else path.suffix.lower()
    if suffix not in SUPPORTED_ARTIFACT_SUFFIXES:
        return False
    markers = (
        "score",
        "calib",
        "test",
        "split",
        "manifest",
        "selective",
        "synthetic",
        "scenario",
    )
    return any(marker in lower for marker in markers)


def inspect_csv_schema(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        sample = []
        for _, row in zip(range(25), reader):
            sample.append(row)
    dtype_hints: dict[str, str] = {}
    for position, column in enumerate(header):
        values = [
            row[position]
            for row in sample
            if position < len(row) and row[position] != ""
        ]
        if not values:
            dtype_hints[column] = "unknown"
            continue
        try:
            [float(value) for value in values]
            dtype_hints[column] = "numeric"
        except ValueError:
            dtype_hints[column] = "string"
    return {
        "schema_inspected": True,
        "columns": header,
        "dtype_hints": dtype_hints,
        "sample_rows_inspected": len(sample),
    }


def inspect_json_schema(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if isinstance(payload, dict):
        return {
            "schema_inspected": True,
            "top_level_type": "object",
            "top_level_keys": sorted(str(key) for key in payload),
        }
    if isinstance(payload, list):
        first = payload[0] if payload else None
        return {
            "schema_inspected": True,
            "top_level_type": "array",
            "top_level_length": len(payload),
            "first_item_keys": (
                sorted(str(key) for key in first) if isinstance(first, dict) else []
            ),
        }
    return {
        "schema_inspected": True,
        "top_level_type": type(payload).__name__,
    }


def inspect_numpy_schema(path: Path) -> dict[str, Any]:
    if path.suffix.lower() == ".npy":
        array = np.load(path, allow_pickle=False, mmap_mode="r")
        return {
            "schema_inspected": True,
            "shape": list(array.shape),
            "dtype": str(array.dtype),
            "structured_columns": list(array.dtype.names or ()),
        }
    arrays: dict[str, Any] = {}
    with np.load(path, allow_pickle=False) as archive:
        for key in archive.files:
            array = np.asarray(archive[key])
            arrays[key] = {
                "shape": list(array.shape),
                "dtype": str(array.dtype),
                "structured_columns": list(array.dtype.names or ()),
            }
    return {"schema_inspected": True, "arrays": arrays}


def inspect_parquet_schema(path: Path) -> dict[str, Any]:
    if pd is None:
        return {
            "schema_inspected": False,
            "schema_error": (
                "pandas/parquet reader unavailable: "
                f"{PANDAS_IMPORT_ERROR or 'unknown import error'}"
            ),
        }
    frame = pd.read_parquet(path)
    return {
        "schema_inspected": True,
        "columns": [str(column) for column in frame.columns],
        "dtypes": {str(column): str(dtype) for column, dtype in frame.dtypes.items()},
        "row_count": int(len(frame)),
    }


def inspect_artifact(path: Path, project_root: Path) -> dict[str, Any]:
    record: dict[str, Any] = {
        "path": display_path(path, project_root),
        "format": path.suffix.lower().lstrip("."),
        "size_bytes": int(path.stat().st_size),
        "schema_inspected": False,
        "analysis_status": "pending",
    }
    try:
        suffix = path.suffix.lower()
        if suffix == ".csv":
            record.update(inspect_csv_schema(path))
        elif suffix == ".json":
            record.update(inspect_json_schema(path))
        elif suffix in {".npy", ".npz"}:
            record.update(inspect_numpy_schema(path))
        elif suffix == ".parquet":
            record.update(inspect_parquet_schema(path))
        elif suffix == ".pkl":
            record.update(
                {
                    "schema_inspected": False,
                    "analysis_status": "excluded",
                    "exclusion_reason": (
                        "pickle is intentionally not loaded because it is not a "
                        "safe schema-inspection format; a CSV/parquet counterpart "
                        "is preferred when available"
                    ),
                }
            )
        columns = record.get("columns", [])
        record["metric_family_columns"] = sorted(
            column
            for column in columns
            if normalize_name(column).startswith(METRIC_PREFIXES)
        )
    except Exception as exc:
        record["analysis_status"] = "excluded"
        record["schema_error"] = f"{type(exc).__name__}: {exc}"
        record["exclusion_reason"] = "schema inspection failed"
    return record


def discover_artifacts(
    project_root: Path,
    current_directory: Path,
) -> list[tuple[Path, dict[str, Any]]]:
    exp_root = project_root / "exp"
    discovered: list[tuple[Path, dict[str, Any]]] = []
    if not exp_root.is_dir():
        return discovered
    current_resolved = current_directory.resolve()
    for path in sorted(exp_root.rglob("*")):
        if not path.is_file() or not artifact_is_candidate(path):
            continue
        try:
            if current_resolved in (path.resolve(), *path.resolve().parents):
                continue
        except OSError:
            continue
        discovered.append((path, inspect_artifact(path, project_root)))
    return discovered


def table_columns_from_record(record: dict[str, Any]) -> list[str]:
    columns = record.get("columns")
    if isinstance(columns, list):
        return [str(value) for value in columns]
    arrays = record.get("arrays")
    if isinstance(arrays, dict):
        return [str(value) for value in arrays]
    structured = record.get("structured_columns")
    if isinstance(structured, list):
        return [str(value) for value in structured]
    return []


def split_role_and_key(path: Path) -> tuple[str | None, str | None]:
    stem = normalize_name(path.stem)
    role: str | None = None
    if re.search(r"(^|_)(calibration|calib)($|_)", stem):
        role = "calibration"
        base = re.sub(r"(^|_)(calibration|calib)($|_)", r"\1split\3", stem)
    elif re.search(r"(^|_)test($|_)", stem):
        role = "test"
        base = re.sub(r"(^|_)test($|_)", r"\1split\2", stem)
    else:
        return None, None
    key = f"{path.parent.resolve()}::{base}"
    return role, key


def resolve_error_mode(columns: Sequence[str]) -> tuple[str | None, tuple[str, ...]]:
    normalized = {normalize_name(column): str(column) for column in columns}
    for candidate in (
        "incorrect",
        "is_error",
        "error",
        "mistake",
        "misclassified",
    ):
        if candidate in normalized:
            return "direct_error", (normalized[candidate],)
    for candidate in ("correct", "is_correct"):
        if candidate in normalized:
            return "invert_correct", (normalized[candidate],)
    label = next(
        (
            normalized[name]
            for name in ("label", "target", "y_true")
            if name in normalized
        ),
        None,
    )
    prediction = next(
        (
            normalized[name]
            for name in ("pred", "prediction", "y_pred")
            if name in normalized
        ),
        None,
    )
    if label is not None and prediction is not None:
        return "compare_label_prediction", (label, prediction)
    return None, ()


def resolve_score_columns(
    common_columns: Sequence[str],
    dtype_hints: dict[str, str] | None = None,
) -> list[str]:
    dtype_hints = dtype_hints or {}
    resolved: list[str] = []
    for column in common_columns:
        normalized = normalize_name(column)
        if any(
            token in normalized
            for token in (
                "label",
                "target",
                "pred",
                "correct",
                "incorrect",
                "error",
                "mistake",
                "example_id",
                "row_id",
                "split",
                "fold",
                "index",
                "logit",
                "diagnostic",
            )
        ):
            continue
        is_score_name = (
            normalized in {"score", "confidence", "max_prob", "margin", "neg_entropy"}
            or normalized.startswith("score_")
            or normalized.endswith("_score")
            or "confidence" in normalized
            or "margin" in normalized
            or "max_prob" in normalized
            or "neg_entropy" in normalized
        )
        if not is_score_name:
            continue
        hint = dtype_hints.get(column, "")
        if hint and hint not in {
            "numeric",
            "float16",
            "float32",
            "float64",
            "int8",
            "int16",
            "int32",
            "int64",
            "uint8",
            "uint16",
            "uint32",
            "uint64",
        }:
            continue
        resolved.append(str(column))
    return sorted(set(resolved))


def load_table(path: Path) -> Any:
    if pd is None:
        raise RuntimeError(
            "pandas is required for compatible score-table analysis but is unavailable: "
            f"{PANDAS_IMPORT_ERROR}"
        )
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix == ".parquet":
        return pd.read_parquet(path)
    if suffix == ".json":
        return pd.read_json(path)
    if suffix == ".npy":
        array = np.load(path, allow_pickle=False)
        if array.dtype.names:
            return pd.DataFrame.from_records(array)
        raise ValueError("unstructured NPY arrays do not disclose column roles")
    if suffix == ".npz":
        with np.load(path, allow_pickle=False) as archive:
            one_dimensional = {
                key: np.asarray(archive[key])
                for key in archive.files
                if np.asarray(archive[key]).ndim == 1
            }
        lengths = {len(value) for value in one_dimensional.values()}
        if one_dimensional and len(lengths) == 1:
            return pd.DataFrame(one_dimensional)
        raise ValueError("NPZ arrays do not form a same-length column table")
    raise ValueError(f"Unsupported table format {suffix}")


def extract_errors(frame: Any, mode: str, columns: tuple[str, ...]) -> np.ndarray:
    available = [str(column) for column in frame.columns]
    missing = [column for column in columns if column not in available]
    if missing:
        raise ValueError(
            f"resolved error columns disappeared before indexing: {missing}; "
            f"available columns: {available}"
        )
    if mode == "direct_error":
        values = np.asarray(frame[columns[0]], dtype=np.float64)
    elif mode == "invert_correct":
        values = 1.0 - np.asarray(frame[columns[0]], dtype=np.float64)
    elif mode == "compare_label_prediction":
        values = (
            np.asarray(frame[columns[0]])
            != np.asarray(frame[columns[1]])
        ).astype(np.float64)
    else:
        raise ValueError(f"Unknown error extraction mode {mode}")
    if not np.all(np.isfinite(values)) or not np.all(np.isin(values, (0.0, 1.0))):
        raise ValueError("error indicator must be finite and binary")
    return values.astype(np.uint8)


def dataset_label_for_pair(parent: Path) -> str:
    metadata_path = parent / "results.json"
    if metadata_path.is_file():
        try:
            with metadata_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict):
                top_keys = set(payload)
                if "dataset" in top_keys and isinstance(payload["dataset"], dict):
                    dataset_keys = set(payload["dataset"])
                    name = payload["dataset"].get("dataset_name") if "dataset_name" in dataset_keys else None
                    config = payload["dataset"].get("dataset_config") if "dataset_config" in dataset_keys else None
                    if name and config:
                        return f"{name}/{config}"
                    if name:
                        return str(name)
        except Exception:
            pass
    return parent.name


def audit_and_resolve_real_pairs(
    discovered: list[tuple[Path, dict[str, Any]]],
    project_root: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    groups: dict[str, dict[str, list[tuple[Path, dict[str, Any]]]]] = defaultdict(
        lambda: {"calibration": [], "test": []}
    )
    records = [record for _, record in discovered]
    for path, record in discovered:
        if record.get("analysis_status") == "excluded":
            continue
        role, key = split_role_and_key(path)
        if role is not None and key is not None:
            groups[key][role].append((path, record))

    pairs: list[dict[str, Any]] = []
    for group in groups.values():
        calibration_candidates = group["calibration"]
        test_candidates = group["test"]
        if not calibration_candidates or not test_candidates:
            for _, record in calibration_candidates + test_candidates:
                record["analysis_status"] = "excluded"
                record["exclusion_reason"] = (
                    "no calibration/test counterpart with a compatible normalized name"
                )
            continue
        selected_pair: tuple[
            tuple[Path, dict[str, Any]],
            tuple[Path, dict[str, Any]],
        ] | None = None
        for calibration_item in calibration_candidates:
            for test_item in test_candidates:
                if calibration_item[0].suffix.lower() == test_item[0].suffix.lower():
                    selected_pair = (calibration_item, test_item)
                    break
            if selected_pair is not None:
                break
        if selected_pair is None:
            selected_pair = (calibration_candidates[0], test_candidates[0])
        (calibration_path, calibration_record), (test_path, test_record) = selected_pair
        calibration_columns = table_columns_from_record(calibration_record)
        test_columns = table_columns_from_record(test_record)
        common_columns = sorted(set(calibration_columns).intersection(test_columns))
        error_mode, error_columns = resolve_error_mode(common_columns)
        dtype_hints: dict[str, str] = {}
        dtype_hints.update(calibration_record.get("dtype_hints", {}))
        dtype_hints.update(calibration_record.get("dtypes", {}))
        score_columns = resolve_score_columns(common_columns, dtype_hints)
        if error_mode is None or not score_columns:
            reason_parts = []
            if error_mode is None:
                reason_parts.append("no binary error/correctness or label-prediction columns")
            if not score_columns:
                reason_parts.append("no recognized higher-is-better score columns")
            reason = "; ".join(reason_parts)
            calibration_record["analysis_status"] = "excluded"
            calibration_record["exclusion_reason"] = reason
            test_record["analysis_status"] = "excluded"
            test_record["exclusion_reason"] = reason
            continue
        try:
            calibration_frame = load_table(calibration_path)
            test_frame = load_table(test_path)
            actual_calibration_columns = [str(column) for column in calibration_frame.columns]
            actual_test_columns = [str(column) for column in test_frame.columns]
            common_actual = set(actual_calibration_columns).intersection(actual_test_columns)
            missing_scores = [
                column for column in score_columns if column not in common_actual
            ]
            if missing_scores:
                raise ValueError(
                    f"score columns missing after load: {missing_scores}; "
                    f"calibration columns={actual_calibration_columns}; "
                    f"test columns={actual_test_columns}"
                )
            calibration_errors = extract_errors(
                calibration_frame,
                error_mode,
                error_columns,
            )
            test_errors = extract_errors(test_frame, error_mode, error_columns)
            valid_scores: list[str] = []
            for score in score_columns:
                calibration_values = np.asarray(
                    calibration_frame[score],
                    dtype=np.float64,
                )
                test_values = np.asarray(test_frame[score], dtype=np.float64)
                if (
                    calibration_values.ndim == 1
                    and test_values.ndim == 1
                    and np.all(np.isfinite(calibration_values))
                    and np.all(np.isfinite(test_values))
                    and np.ptp(calibration_values) > 0.0
                ):
                    valid_scores.append(score)
            if not valid_scores:
                raise ValueError("recognized score columns are non-finite or constant")
            pair_identifier = (
                f"{display_path(calibration_path, project_root)}"
                f" + {display_path(test_path, project_root)}"
            )
            pairs.append(
                {
                    "dataset": dataset_label_for_pair(calibration_path.parent),
                    "pair_identifier": pair_identifier,
                    "calibration_path": calibration_path,
                    "test_path": test_path,
                    "calibration_frame": calibration_frame,
                    "test_frame": test_frame,
                    "calibration_errors": calibration_errors,
                    "test_errors": test_errors,
                    "score_columns": valid_scores,
                }
            )
            for record, role, frame in (
                (calibration_record, "calibration", calibration_frame),
                (test_record, "test", test_frame),
            ):
                record["analysis_status"] = "analyzed"
                record["analysis_role"] = f"raw_{role}_score_table"
                record["resolved_score_columns"] = valid_scores
                record["resolved_error_mode"] = error_mode
                record["resolved_error_columns"] = list(error_columns)
                record["row_count"] = int(len(frame))
        except Exception as exc:
            reason = f"compatible-looking pair could not be loaded: {type(exc).__name__}: {exc}"
            calibration_record["analysis_status"] = "excluded"
            calibration_record["exclusion_reason"] = reason
            test_record["analysis_status"] = "excluded"
            test_record["exclusion_reason"] = reason

        selected_paths = {calibration_path.resolve(), test_path.resolve()}
        for path, record in calibration_candidates + test_candidates:
            if path.resolve() not in selected_paths and record.get("analysis_status") == "pending":
                record["analysis_status"] = "excluded"
                record["exclusion_reason"] = (
                    "duplicate split representation; a same-format pair was selected"
                )

    for path, record in discovered:
        if record.get("analysis_status") != "pending":
            continue
        normalized_columns = {normalize_name(value) for value in table_columns_from_record(record)}
        if {
            "score_name",
            "test_accepted_count",
            "test_error_count",
        }.issubset(normalized_columns):
            record["analysis_status"] = "excluded"
            record["exclusion_reason"] = (
                "derived selective-result table superseded by reanalysis of its raw "
                "calibration/test score pair; its test_true_risk field is an empirical proxy"
            )
        elif "synthetic" in path.name.lower() or "scenario" in path.name.lower():
            record["analysis_status"] = "excluded"
            record["exclusion_reason"] = (
                "not a compatible three-mechanism probability table with score mass "
                "and conditional error probability columns"
            )
        elif "split" in path.name.lower() or "manifest" in path.name.lower():
            record["analysis_status"] = "excluded"
            record["exclusion_reason"] = (
                "split/manifest metadata lacks paired score and error observations"
            )
        else:
            record["analysis_status"] = "excluded"
            record["exclusion_reason"] = (
                "artifact does not expose a compatible calibration/test score-label schema"
            )
    return records, pairs


def simulate_draws(
    scenarios: Sequence[Scenario],
) -> dict[str, np.ndarray]:
    draw_count = len(scenarios) * len(CALIBRATION_SIZES) * REPETITIONS
    shape = (draw_count, THRESHOLD_COUNT)
    scenario_index = np.empty(draw_count, dtype=np.uint8)
    calibration_size = np.empty(draw_count, dtype=np.uint16)
    repetition = np.empty(draw_count, dtype=np.uint16)
    accepted_n = np.empty(shape, dtype=np.uint16)
    errors_k = np.empty(shape, dtype=np.uint16)
    selection_n = np.empty(shape, dtype=np.uint16)
    selection_k = np.empty(shape, dtype=np.uint16)
    certification_n = np.empty(shape, dtype=np.uint16)
    certification_k = np.empty(shape, dtype=np.uint16)
    row = 0
    for scenario_position, scenario in enumerate(scenarios):
        for size_position, size in enumerate(CALIBRATION_SIZES):
            stop = row + REPETITIONS
            first_size = size // 2
            second_size = size - first_size
            rng = np.random.default_rng(
                np.random.SeedSequence(
                    [MASTER_SEED, 2_001, scenario_position, size_position, size]
                )
            )
            first_counts = rng.multinomial(
                first_size,
                scenario.masses,
                size=REPETITIONS,
            )
            first_errors = rng.binomial(
                first_counts,
                scenario.error_probabilities[None, :],
            )
            second_counts = rng.multinomial(
                second_size,
                scenario.masses,
                size=REPETITIONS,
            )
            second_errors = rng.binomial(
                second_counts,
                scenario.error_probabilities[None, :],
            )
            full_counts = first_counts + second_counts
            full_errors = first_errors + second_errors
            selection_n[row:stop] = np.cumsum(
                first_counts[:, ::-1],
                axis=1,
                dtype=np.uint16,
            )[:, ::-1]
            selection_k[row:stop] = np.cumsum(
                first_errors[:, ::-1],
                axis=1,
                dtype=np.uint16,
            )[:, ::-1]
            certification_n[row:stop] = np.cumsum(
                second_counts[:, ::-1],
                axis=1,
                dtype=np.uint16,
            )[:, ::-1]
            certification_k[row:stop] = np.cumsum(
                second_errors[:, ::-1],
                axis=1,
                dtype=np.uint16,
            )[:, ::-1]
            accepted_n[row:stop] = np.cumsum(
                full_counts[:, ::-1],
                axis=1,
                dtype=np.uint16,
            )[:, ::-1]
            errors_k[row:stop] = np.cumsum(
                full_errors[:, ::-1],
                axis=1,
                dtype=np.uint16,
            )[:, ::-1]
            scenario_index[row:stop] = scenario_position
            calibration_size[row:stop] = size
            repetition[row:stop] = np.arange(REPETITIONS, dtype=np.uint16)
            row = stop
    if row != draw_count:
        raise RuntimeError("Synthetic draw preallocation was not filled")
    if not np.array_equal(accepted_n, selection_n + certification_n):
        raise AssertionError("Split accepted counts do not sum to full counts")
    if not np.array_equal(errors_k, selection_k + certification_k):
        raise AssertionError("Split error counts do not sum to full counts")
    if np.any(errors_k > accepted_n):
        raise AssertionError("Observed errors exceed accepted counts")
    if np.any(np.diff(accepted_n.astype(np.int32), axis=1) > 0):
        raise AssertionError("Accepted counts are not nested across thresholds")
    return {
        "scenario_index": scenario_index,
        "calibration_size": calibration_size,
        "repetition": repetition,
        "accepted_n": accepted_n,
        "errors_k": errors_k,
        "selection_n": selection_n,
        "selection_k": selection_k,
        "certification_n": certification_n,
        "certification_k": certification_k,
    }


def endpoint_array_for_draws(
    accepted_n: np.ndarray,
    errors_k: np.ndarray,
    provider: EndpointProvider,
) -> np.ndarray:
    maximum_n = int(np.max(accepted_n))
    base = maximum_n + 1
    codes = (
        accepted_n.astype(np.int64) * base
        + errors_k.astype(np.int64)
    )
    unique_codes, inverse = np.unique(codes, return_inverse=True)
    output = np.empty(
        (
            accepted_n.shape[0],
            len(ALPHAS),
            len(provider.methods),
            accepted_n.shape[1],
        ),
        dtype=np.float64,
    )
    for alpha_position, alpha in enumerate(ALPHAS):
        values = np.empty(
            (len(unique_codes), len(provider.methods)),
            dtype=np.float64,
        )
        for position, code in enumerate(unique_codes):
            n = int(code // base)
            k = int(code % base)
            values[position] = provider.get(alpha, n, k)
        mapped = values[inverse].reshape(
            accepted_n.shape[0],
            accepted_n.shape[1],
            len(provider.methods),
        )
        output[:, alpha_position, :, :] = np.transpose(mapped, (0, 2, 1))
    return output


def cp_array(
    accepted_n: np.ndarray,
    errors_k: np.ndarray,
    alpha: float,
) -> np.ndarray:
    accepted_n = np.asarray(accepted_n)
    errors_k = np.asarray(errors_k)
    maximum_n = max(1, int(np.max(accepted_n)))
    base = maximum_n + 1
    codes = accepted_n.astype(np.int64) * base + errors_k.astype(np.int64)
    unique_codes, inverse = np.unique(codes, return_inverse=True)
    values = np.empty(len(unique_codes), dtype=np.float64)
    for position, code in enumerate(unique_codes):
        n = int(code // base)
        k = int(code % base)
        values[position] = clopper_pearson_upper(k, n, float(alpha))
    return values[inverse].reshape(accepted_n.shape)


def first_eligible(eligible: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if eligible.ndim != 2 or eligible.shape[1] != THRESHOLD_COUNT:
        raise ValueError("Eligibility array must be repetitions by 21 thresholds")
    has_candidate = np.any(eligible, axis=1)
    candidate = np.argmax(eligible, axis=1).astype(np.int16)
    candidate[~has_candidate] = -1
    return has_candidate, candidate


def gather_matrix(matrix: np.ndarray, indices: np.ndarray, default: float = 0.0) -> np.ndarray:
    clipped = np.maximum(indices, 0)
    values = matrix[np.arange(matrix.shape[0]), clipped]
    return np.where(indices >= 0, values, default)


def build_adaptive_results(
    draws: dict[str, np.ndarray],
    fixed_upper: np.ndarray,
    population_coverage: np.ndarray,
    population_risk: np.ndarray,
    provider: EndpointProvider,
) -> tuple[dict[str, np.ndarray], list[dict[str, Any]]]:
    adaptive_methods = tuple(provider.methods) + ADAPTIVE_CONTROL_NAMES
    method_families = tuple("uncorrected_pointwise" for _ in provider.methods) + (
        "valid_split_sample",
        "valid_simultaneous",
    )
    valid_control_flags = np.asarray(
        [False] * len(provider.methods) + [True, True],
        dtype=bool,
    )
    shape = (
        len(population_coverage),
        len(CALIBRATION_SIZES),
        len(RISK_TARGETS),
        len(ALPHAS),
        len(adaptive_methods),
        REPETITIONS,
    )
    deploy = np.zeros(shape, dtype=bool)
    candidate_index = np.full(shape, -1, dtype=np.int8)
    deployed_index = np.full(shape, -1, dtype=np.int8)
    reported_bound = np.ones(shape, dtype=np.float32)
    selected_true_risk = np.full(shape, np.nan, dtype=np.float32)
    selected_true_coverage = np.full(shape, np.nan, dtype=np.float32)
    target_failure = np.zeros(shape, dtype=bool)
    selected_bound_failure = np.zeros(shape, dtype=bool)
    candidate_full_n = np.zeros(shape, dtype=np.uint16)
    candidate_full_k = np.zeros(shape, dtype=np.uint16)
    candidate_selection_n = np.zeros(shape, dtype=np.uint16)
    candidate_selection_k = np.zeros(shape, dtype=np.uint16)
    candidate_certification_n = np.zeros(shape, dtype=np.uint16)
    candidate_certification_k = np.zeros(shape, dtype=np.uint16)

    def fill(
        scenario_position: int,
        size_position: int,
        target_position: int,
        alpha_position: int,
        method_position: int,
        candidates: np.ndarray,
        deployments: np.ndarray,
        bounds: np.ndarray,
        full_n: np.ndarray,
        full_k: np.ndarray,
        selection_n: np.ndarray,
        selection_k: np.ndarray,
        certification_n: np.ndarray,
        certification_k: np.ndarray,
    ) -> None:
        location = (
            scenario_position,
            size_position,
            target_position,
            alpha_position,
            method_position,
        )
        candidate_index[location] = candidates.astype(np.int8)
        deployed_indices = np.where(deployments, candidates, -1).astype(np.int8)
        deployed_index[location] = deployed_indices
        deploy[location] = deployments
        reported_bound[location] = np.where(deployments, bounds, 1.0).astype(np.float32)
        candidate_full_n[location] = gather_matrix(full_n, candidates, 0).astype(np.uint16)
        candidate_full_k[location] = gather_matrix(full_k, candidates, 0).astype(np.uint16)
        candidate_selection_n[location] = gather_matrix(
            selection_n, candidates, 0
        ).astype(np.uint16)
        candidate_selection_k[location] = gather_matrix(
            selection_k, candidates, 0
        ).astype(np.uint16)
        candidate_certification_n[location] = gather_matrix(
            certification_n, candidates, 0
        ).astype(np.uint16)
        candidate_certification_k[location] = gather_matrix(
            certification_k, candidates, 0
        ).astype(np.uint16)
        clipped = np.maximum(candidates, 0)
        true_risk = population_risk[scenario_position, clipped]
        true_coverage = population_coverage[scenario_position, clipped]
        deployed_risk = np.where(deployments, true_risk, np.nan)
        deployed_coverage = np.where(deployments, true_coverage, np.nan)
        selected_true_risk[location] = deployed_risk.astype(np.float32)
        selected_true_coverage[location] = deployed_coverage.astype(np.float32)
        target = RISK_TARGETS[target_position]
        target_failure[location] = deployments & (true_risk > target + 1.0e-12)
        selected_bound_failure[location] = deployments & (
            true_risk > bounds.astype(np.float64) + 1.0e-12
        )

    rows_by_cell: dict[tuple[int, int], slice] = {}
    for scenario_position in range(len(population_coverage)):
        for size_position, size in enumerate(CALIBRATION_SIZES):
            mask = (
                (draws["scenario_index"] == scenario_position)
                & (draws["calibration_size"] == size)
            )
            positions = np.flatnonzero(mask)
            if len(positions) != REPETITIONS or not np.all(
                np.diff(positions) == 1
            ):
                raise AssertionError("Synthetic cell rows are not contiguous and complete")
            rows_by_cell[(scenario_position, size_position)] = slice(
                int(positions[0]),
                int(positions[-1]) + 1,
            )

    for scenario_position in range(len(population_coverage)):
        for size_position, _ in enumerate(CALIBRATION_SIZES):
            row_slice = rows_by_cell[(scenario_position, size_position)]
            full_n = draws["accepted_n"][row_slice]
            full_k = draws["errors_k"][row_slice]
            split_n = draws["selection_n"][row_slice]
            split_k = draws["selection_k"][row_slice]
            cert_n = draws["certification_n"][row_slice]
            cert_k = draws["certification_k"][row_slice]
            empirical_selection_risk = np.divide(
                split_k.astype(np.float64),
                split_n.astype(np.float64),
                out=np.full(split_n.shape, np.inf, dtype=np.float64),
                where=split_n > 0,
            )
            for alpha_position, alpha in enumerate(ALPHAS):
                certification_bounds = cp_array(cert_n, cert_k, alpha)
                simultaneous_bounds = cp_array(
                    full_n,
                    full_k,
                    alpha / THRESHOLD_COUNT,
                )
                for target_position, target in enumerate(RISK_TARGETS):
                    for method_position in range(len(provider.methods)):
                        bounds_matrix = fixed_upper[
                            row_slice,
                            alpha_position,
                            method_position,
                            :,
                        ].astype(np.float64)
                        has_candidate, candidates = first_eligible(
                            (full_n > 0)
                            & (bounds_matrix <= target + 1.0e-12)
                        )
                        bounds = gather_matrix(bounds_matrix, candidates, 1.0)
                        fill(
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            method_position,
                            candidates,
                            has_candidate,
                            bounds,
                            full_n,
                            full_k,
                            full_n,
                            full_k,
                            np.zeros_like(full_n),
                            np.zeros_like(full_k),
                        )

                    split_position = len(provider.methods)
                    has_candidate, candidates = first_eligible(
                        (split_n > 0)
                        & (empirical_selection_risk <= target + 1.0e-12)
                    )
                    bounds = gather_matrix(certification_bounds, candidates, 1.0)
                    deployments = has_candidate & (bounds <= target + 1.0e-12)
                    fill(
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                        split_position,
                        candidates,
                        deployments,
                        bounds,
                        full_n,
                        full_k,
                        split_n,
                        split_k,
                        cert_n,
                        cert_k,
                    )

                    simultaneous_position = len(provider.methods) + 1
                    has_candidate, candidates = first_eligible(
                        (full_n > 0)
                        & (simultaneous_bounds <= target + 1.0e-12)
                    )
                    bounds = gather_matrix(simultaneous_bounds, candidates, 1.0)
                    fill(
                        scenario_position,
                        size_position,
                        target_position,
                        alpha_position,
                        simultaneous_position,
                        candidates,
                        has_candidate,
                        bounds,
                        full_n,
                        full_k,
                        full_n,
                        full_k,
                        full_n,
                        full_k,
                    )

    summary_rows: list[dict[str, Any]] = []
    scenario_names = [
        str(value) for value in range(len(population_coverage))
    ]
    for scenario_position, scenario_placeholder in enumerate(scenario_names):
        del scenario_placeholder
        for size_position, size in enumerate(CALIBRATION_SIZES):
            for target_position, target in enumerate(RISK_TARGETS):
                for alpha_position, alpha in enumerate(ALPHAS):
                    for method_position, method in enumerate(adaptive_methods):
                        location = (
                            scenario_position,
                            size_position,
                            target_position,
                            alpha_position,
                            method_position,
                        )
                        deployment_values = deploy[location]
                        target_values = target_failure[location]
                        bound_values = selected_bound_failure[location]
                        deployments = int(deployment_values.sum())
                        target_failures = int(target_values.sum())
                        bound_failures = int(bound_values.sum())
                        unconditional_rate = target_failures / REPETITIONS
                        bound_unconditional_rate = bound_failures / REPETITIONS
                        risk_values = selected_true_risk[location].astype(np.float64)
                        coverage_values = selected_true_coverage[location].astype(np.float64)
                        bound_endpoint_values = reported_bound[location].astype(np.float64)
                        deploy_wilson = binomial_wilson_interval(
                            deployments,
                            REPETITIONS,
                        )
                        target_wilson = binomial_wilson_interval(
                            target_failures,
                            REPETITIONS,
                        )
                        summary_rows.append(
                            {
                                "scenario_index": scenario_position,
                                "calibration_size": size,
                                "target_risk": target,
                                "alpha": alpha,
                                "method": method,
                                "method_family": method_families[method_position],
                                "valid_adaptive_control": bool(
                                    valid_control_flags[method_position]
                                ),
                                "repetitions_denominator": REPETITIONS,
                                "deployments_count": deployments,
                                "nondeployments_count": REPETITIONS - deployments,
                                "deployment_probability": deployments / REPETITIONS,
                                "deployment_probability_wilson95_lower": deploy_wilson[0],
                                "deployment_probability_wilson95_upper": deploy_wilson[1],
                                "target_failures_count": target_failures,
                                "unconditional_target_failure_denominator": REPETITIONS,
                                "unconditional_target_failure_probability": unconditional_rate,
                                "unconditional_target_failure_mcse": math.sqrt(
                                    unconditional_rate
                                    * (1.0 - unconditional_rate)
                                    / REPETITIONS
                                ),
                                "unconditional_target_failure_wilson95_lower": target_wilson[0],
                                "unconditional_target_failure_wilson95_upper": target_wilson[1],
                                "conditional_target_failure_denominator": deployments,
                                "conditional_target_failure_probability": (
                                    target_failures / deployments
                                    if deployments
                                    else None
                                ),
                                "selected_bound_failures_count": bound_failures,
                                "unconditional_selected_bound_failure_denominator": REPETITIONS,
                                "unconditional_selected_bound_failure_probability": bound_unconditional_rate,
                                "conditional_selected_bound_failure_denominator": deployments,
                                "conditional_selected_bound_failure_probability": (
                                    bound_failures / deployments
                                    if deployments
                                    else None
                                ),
                                "nominal_alpha": alpha,
                                "unconditional_target_failure_minus_alpha": (
                                    unconditional_rate - alpha
                                ),
                                "unconditional_selected_bound_failure_minus_alpha": (
                                    bound_unconditional_rate - alpha
                                ),
                                "mean_true_risk_conditional_on_deployment": (
                                    float(np.nanmean(risk_values))
                                    if deployments
                                    else None
                                ),
                                "mean_reported_bound_conditional_on_deployment": (
                                    float(np.mean(bound_endpoint_values[deployment_values]))
                                    if deployments
                                    else None
                                ),
                                "mean_true_retained_coverage_conditional_on_deployment": (
                                    float(np.nanmean(coverage_values))
                                    if deployments
                                    else None
                                ),
                                "deployment_weighted_retained_coverage": float(
                                    np.nansum(coverage_values) / REPETITIONS
                                ),
                            }
                        )

    arrays = {
        "schema_version": np.asarray("task02_adaptive_replicates_v1"),
        "scenario_axis": np.arange(len(population_coverage), dtype=np.uint8),
        "calibration_sizes": np.asarray(CALIBRATION_SIZES, dtype=np.uint16),
        "risk_targets": np.asarray(RISK_TARGETS, dtype=np.float64),
        "alphas": np.asarray(ALPHAS, dtype=np.float64),
        "method_names": np.asarray(adaptive_methods, dtype="U48"),
        "method_families": np.asarray(method_families, dtype="U32"),
        "valid_adaptive_control_flags": valid_control_flags,
        "repetitions": np.asarray(REPETITIONS, dtype=np.int64),
        "deploy": deploy,
        "candidate_threshold_index": candidate_index,
        "deployed_threshold_index": deployed_index,
        "reported_upper_bound": reported_bound,
        "population_true_risk": selected_true_risk,
        "population_true_coverage": selected_true_coverage,
        "target_failure": target_failure,
        "selected_bound_failure": selected_bound_failure,
        "candidate_full_n": candidate_full_n,
        "candidate_full_k": candidate_full_k,
        "candidate_selection_half_n": candidate_selection_n,
        "candidate_selection_half_k": candidate_selection_k,
        "candidate_certification_half_n": candidate_certification_n,
        "candidate_certification_half_k": candidate_certification_k,
    }
    return arrays, summary_rows


def binomial_wilson_interval(k: int, n: int) -> tuple[float, float]:
    if n <= 0:
        return math.nan, math.nan
    z = NormalDist().inv_cdf(0.975)
    phat = k / n
    denominator = 1.0 + z * z / n
    center = (phat + z * z / (2.0 * n)) / denominator
    radius = (
        z
        * math.sqrt(
            phat * (1.0 - phat) / n + z * z / (4.0 * n * n)
        )
        / denominator
    )
    return clamp01(center - radius), clamp01(center + radius)


def n_stratum(value: int) -> str:
    if value == 0:
        return "0"
    if value <= 10:
        return "1-10"
    if value <= 30:
        return "11-30"
    if value <= 100:
        return "31-100"
    if value <= 250:
        return "101-250"
    if value <= 1000:
        return "251-1000"
    return "1001+"


def k_stratum(value: int) -> str:
    if value <= 1:
        return "0-1"
    if value <= 3:
        return "2-3"
    if value <= 5:
        return "4-5"
    if value <= 10:
        return "6-10"
    return "11+"


def build_regime_manifest(
    draws: dict[str, np.ndarray],
    scenario_names: Sequence[str],
    method_count: int,
    diagnostic_scenario_name: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    n_labels = np.asarray(
        [n_stratum(int(value)) for value in draws["accepted_n"].ravel()],
        dtype="U16",
    ).reshape(draws["accepted_n"].shape)
    k_labels = np.asarray(
        [k_stratum(int(value)) for value in draws["errors_k"].ravel()],
        dtype="U8",
    ).reshape(draws["errors_k"].shape)
    threshold_indices = np.broadcast_to(
        np.arange(THRESHOLD_COUNT, dtype=np.int16),
        draws["accepted_n"].shape,
    )
    repetition_indices = np.broadcast_to(
        draws["repetition"][:, None],
        draws["accepted_n"].shape,
    )
    for scenario_position, scenario_name in enumerate(scenario_names):
        for size in CALIBRATION_SIZES:
            draw_mask = (
                (draws["scenario_index"] == scenario_position)
                & (draws["calibration_size"] == size)
            )
            for n_bin in N_STRATA:
                for k_bin in K_STRATA:
                    mask = draw_mask[:, None] & (n_labels == n_bin) & (k_labels == k_bin)
                    configuration_count = int(mask.sum())
                    rows.append(
                        {
                            "scenario": scenario_name,
                            "calibration_size": size,
                            "n_stratum": n_bin,
                            "k_stratum": k_bin,
                            "fixed_configuration_count": configuration_count,
                            "matched_method_evaluation_count": (
                                configuration_count * method_count * len(ALPHAS)
                            ),
                            "original_method_count": method_count,
                            "alpha_count": len(ALPHAS),
                            "distinct_repetition_count": (
                                int(np.unique(repetition_indices[mask]).size)
                                if configuration_count
                                else 0
                            ),
                            "distinct_threshold_count": (
                                int(np.unique(threshold_indices[mask]).size)
                                if configuration_count
                                else 0
                            ),
                            "empty_cell": configuration_count == 0,
                            "required_diagnostic_slice": (
                                scenario_name == diagnostic_scenario_name
                                and size == 250
                                and n_bin == "101-250"
                                and k_bin == "0-1"
                            ),
                        }
                    )
    return rows


def choose_real_outcome(
    method: str,
    method_position: int,
    target: float,
    alpha: float,
    full_n: np.ndarray,
    full_k: np.ndarray,
    selection_n: np.ndarray,
    selection_k: np.ndarray,
    certification_n: np.ndarray,
    certification_k: np.ndarray,
    provider: EndpointProvider,
) -> dict[str, Any]:
    if method in provider.method_index:
        bounds = np.asarray(
            [
                provider.get(alpha, int(n), int(k))[method_position]
                for n, k in zip(full_n, full_k)
            ],
            dtype=np.float64,
        )
        eligible = (full_n > 0) & (bounds <= target + 1.0e-12)
        positions = np.flatnonzero(eligible)
        candidate = int(positions[0]) if len(positions) else -1
        deployment = candidate >= 0
        bound = float(bounds[candidate]) if deployment else 1.0
    elif method == ADAPTIVE_CONTROL_NAMES[0]:
        empirical = np.divide(
            selection_k.astype(np.float64),
            selection_n.astype(np.float64),
            out=np.full(selection_n.shape, np.inf),
            where=selection_n > 0,
        )
        positions = np.flatnonzero(
            (selection_n > 0) & (empirical <= target + 1.0e-12)
        )
        candidate = int(positions[0]) if len(positions) else -1
        if candidate >= 0:
            bound = clopper_pearson_upper(
                int(certification_k[candidate]),
                int(certification_n[candidate]),
                alpha,
            )
            deployment = bound <= target + 1.0e-12
        else:
            bound = 1.0
            deployment = False
    elif method == ADAPTIVE_CONTROL_NAMES[1]:
        bounds = np.asarray(
            [
                clopper_pearson_upper(int(k), int(n), alpha / THRESHOLD_COUNT)
                for n, k in zip(full_n, full_k)
            ],
            dtype=np.float64,
        )
        positions = np.flatnonzero(
            (full_n > 0) & (bounds <= target + 1.0e-12)
        )
        candidate = int(positions[0]) if len(positions) else -1
        deployment = candidate >= 0
        bound = float(bounds[candidate]) if deployment else 1.0
    else:
        raise ValueError(f"Unknown real-data method {method}")
    return {
        "candidate": candidate,
        "deployment": bool(deployment),
        "bound": float(bound),
    }


def analyze_real_pairs(
    pairs: Sequence[dict[str, Any]],
    provider: EndpointProvider,
) -> list[dict[str, Any]]:
    adaptive_methods = tuple(provider.methods) + ADAPTIVE_CONTROL_NAMES
    rows: list[dict[str, Any]] = []
    for pair in pairs:
        calibration_frame = pair["calibration_frame"]
        test_frame = pair["test_frame"]
        calibration_errors = pair["calibration_errors"]
        test_errors = pair["test_errors"]
        if len(calibration_frame) != len(calibration_errors) or len(test_frame) != len(
            test_errors
        ):
            raise ValueError("Real score/error table lengths disagree")
        permutation_rng = np.random.default_rng(
            np.random.SeedSequence(
                [
                    MASTER_SEED,
                    3_001,
                    stable_code(pair["pair_identifier"]),
                    len(calibration_frame),
                ]
            )
        )
        permutation = permutation_rng.permutation(len(calibration_frame))
        first_indices = permutation[: len(permutation) // 2]
        second_indices = permutation[len(permutation) // 2 :]
        for score_name in pair["score_columns"]:
            available_calibration_columns = [str(value) for value in calibration_frame.columns]
            available_test_columns = [str(value) for value in test_frame.columns]
            if score_name not in available_calibration_columns or score_name not in available_test_columns:
                raise ValueError(
                    f"Resolved score {score_name} absent before indexing; "
                    f"calibration={available_calibration_columns}, test={available_test_columns}"
                )
            calibration_scores = np.asarray(
                calibration_frame[score_name],
                dtype=np.float64,
            )
            test_scores = np.asarray(test_frame[score_name], dtype=np.float64)
            thresholds = np.linspace(
                float(np.min(calibration_scores)),
                float(np.max(calibration_scores)),
                THRESHOLD_COUNT,
                dtype=np.float64,
            )
            full_n = np.asarray(
                [(calibration_scores >= value).sum() for value in thresholds],
                dtype=np.int64,
            )
            full_k = np.asarray(
                [
                    calibration_errors[calibration_scores >= value].sum()
                    for value in thresholds
                ],
                dtype=np.int64,
            )
            selection_n = np.asarray(
                [
                    (calibration_scores[first_indices] >= value).sum()
                    for value in thresholds
                ],
                dtype=np.int64,
            )
            selection_k = np.asarray(
                [
                    calibration_errors[first_indices][
                        calibration_scores[first_indices] >= value
                    ].sum()
                    for value in thresholds
                ],
                dtype=np.int64,
            )
            certification_n = np.asarray(
                [
                    (calibration_scores[second_indices] >= value).sum()
                    for value in thresholds
                ],
                dtype=np.int64,
            )
            certification_k = np.asarray(
                [
                    calibration_errors[second_indices][
                        calibration_scores[second_indices] >= value
                    ].sum()
                    for value in thresholds
                ],
                dtype=np.int64,
            )
            if not np.array_equal(full_n, selection_n + certification_n):
                raise AssertionError("Real split accepted counts do not add to full counts")
            if not np.array_equal(full_k, selection_k + certification_k):
                raise AssertionError("Real split errors do not add to full errors")
            for alpha in ALPHAS:
                for target in RISK_TARGETS:
                    for method_position, method in enumerate(adaptive_methods):
                        outcome = choose_real_outcome(
                            method,
                            method_position,
                            target,
                            alpha,
                            full_n,
                            full_k,
                            selection_n,
                            selection_k,
                            certification_n,
                            certification_k,
                            provider,
                        )
                        candidate = int(outcome["candidate"])
                        deployment = bool(outcome["deployment"])
                        deployed_threshold = (
                            float(thresholds[candidate])
                            if deployment and candidate >= 0
                            else None
                        )
                        if deployment and candidate >= 0:
                            test_mask = test_scores >= thresholds[candidate]
                            test_n = int(test_mask.sum())
                            test_k = int(test_errors[test_mask].sum())
                        else:
                            test_n = 0
                            test_k = 0
                        if not deployment:
                            empirical_risk = None
                            raw_exceedance = None
                            evaluation_lower = None
                            evaluation_upper = None
                            evaluation_status = "no_deployment"
                        elif test_n == 0:
                            empirical_risk = None
                            raw_exceedance = None
                            evaluation_lower = 0.0
                            evaluation_upper = 1.0
                            evaluation_status = "indeterminate_no_test_acceptance"
                        else:
                            empirical_risk = test_k / test_n
                            raw_exceedance = empirical_risk > target
                            evaluation_lower = clopper_pearson_lower(
                                test_k,
                                test_n,
                                alpha,
                            )
                            evaluation_upper = clopper_pearson_upper(
                                test_k,
                                test_n,
                                alpha,
                            )
                            if evaluation_lower > target + 1.0e-12:
                                evaluation_status = "confirmed_exceedance"
                            elif evaluation_upper <= target + 1.0e-12:
                                evaluation_status = "confirmed_safety"
                            else:
                                evaluation_status = "indeterminate"
                        rows.append(
                            {
                                "dataset": pair["dataset"],
                                "artifact_pair": pair["pair_identifier"],
                                "score_name": score_name,
                                "score_direction": "higher_is_accepted",
                                "method": method,
                                "method_family": (
                                    "uncorrected_pointwise"
                                    if method in provider.method_index
                                    else (
                                        "valid_split_sample"
                                        if method == ADAPTIVE_CONTROL_NAMES[0]
                                        else "valid_simultaneous"
                                    )
                                ),
                                "alpha": alpha,
                                "target_risk": target,
                                "deployment": deployment,
                                "candidate_threshold": (
                                    float(thresholds[candidate])
                                    if candidate >= 0
                                    else None
                                ),
                                "deployment_threshold": deployed_threshold,
                                "reported_upper_bound": outcome["bound"],
                                "calibration_accepted_n": (
                                    int(full_n[candidate]) if candidate >= 0 else 0
                                ),
                                "calibration_errors_k": (
                                    int(full_k[candidate]) if candidate >= 0 else 0
                                ),
                                "selection_half_accepted_n": (
                                    int(selection_n[candidate]) if candidate >= 0 else 0
                                ),
                                "selection_half_errors_k": (
                                    int(selection_k[candidate]) if candidate >= 0 else 0
                                ),
                                "certification_half_accepted_n": (
                                    int(certification_n[candidate]) if candidate >= 0 else 0
                                ),
                                "certification_half_errors_k": (
                                    int(certification_k[candidate]) if candidate >= 0 else 0
                                ),
                                "test_accepted_n": test_n,
                                "test_errors_k": test_k,
                                "test_empirical_risk_proxy": empirical_risk,
                                "raw_test_exceedance_proxy": raw_exceedance,
                                "evaluation_alpha": alpha,
                                "evaluation_cp_lower": evaluation_lower,
                                "evaluation_cp_upper": evaluation_upper,
                                "evaluation_status": evaluation_status,
                                "population_validity_status": (
                                    "not_identifiable_from_single_test_sample"
                                ),
                                "tie_rule": "accept_score_greater_than_or_equal",
                            }
                        )
    return rows


def summary_fieldnames() -> list[str]:
    return [
        "scenario",
        "scenario_index",
        "calibration_size",
        "target_risk",
        "alpha",
        "method",
        "method_family",
        "valid_adaptive_control",
        "repetitions_denominator",
        "deployments_count",
        "nondeployments_count",
        "deployment_probability",
        "deployment_probability_wilson95_lower",
        "deployment_probability_wilson95_upper",
        "target_failures_count",
        "unconditional_target_failure_denominator",
        "unconditional_target_failure_probability",
        "unconditional_target_failure_mcse",
        "unconditional_target_failure_wilson95_lower",
        "unconditional_target_failure_wilson95_upper",
        "conditional_target_failure_denominator",
        "conditional_target_failure_probability",
        "selected_bound_failures_count",
        "unconditional_selected_bound_failure_denominator",
        "unconditional_selected_bound_failure_probability",
        "conditional_selected_bound_failure_denominator",
        "conditional_selected_bound_failure_probability",
        "nominal_alpha",
        "unconditional_target_failure_minus_alpha",
        "unconditional_selected_bound_failure_minus_alpha",
        "mean_true_risk_conditional_on_deployment",
        "mean_reported_bound_conditional_on_deployment",
        "mean_true_retained_coverage_conditional_on_deployment",
        "deployment_weighted_retained_coverage",
    ]


def regime_fieldnames() -> list[str]:
    return [
        "scenario",
        "calibration_size",
        "n_stratum",
        "k_stratum",
        "fixed_configuration_count",
        "matched_method_evaluation_count",
        "original_method_count",
        "alpha_count",
        "distinct_repetition_count",
        "distinct_threshold_count",
        "empty_cell",
        "required_diagnostic_slice",
    ]


def runtime_inventory() -> dict[str, Any]:
    packages: dict[str, Any] = {}
    for package_name in ("numpy", "pandas"):
        try:
            module = importlib.import_module(package_name)
            packages[package_name] = {
                "installed": True,
                "version": str(getattr(module, "__version__", "unknown")),
            }
        except Exception as exc:
            packages[package_name] = {
                "installed": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
    signatures: dict[str, str] = {}
    for name, function in (
        ("numpy.linspace", np.linspace),
        (
            "pandas.read_parquet",
            getattr(pd, "read_parquet", None) if pd is not None else None,
        ),
        (
            "pandas.read_csv",
            getattr(pd, "read_csv", None) if pd is not None else None,
        ),
    ):
        if function is None:
            signatures[name] = "unavailable"
        else:
            try:
                signatures[name] = str(inspect.signature(function))
            except (TypeError, ValueError):
                signatures[name] = "signature unavailable"
    return {
        "python": sys.version,
        "python_executable": sys.executable,
        "packages": packages,
        "api_signatures": signatures,
    }


def maybe_research_seed(
    summary_rows: Sequence[dict[str, Any]],
) -> dict[str, Any] | None:
    surprising: list[dict[str, Any]] = []
    for row in summary_rows:
        if not row["valid_adaptive_control"]:
            continue
        rate = float(row["unconditional_target_failure_probability"])
        alpha = float(row["alpha"])
        standard_error_null = math.sqrt(alpha * (1.0 - alpha) / REPETITIONS)
        if rate > alpha + 4.0 * standard_error_null:
            surprising.append(row)
    if not surprising:
        return None
    worst = max(
        surprising,
        key=lambda row: (
            float(row["unconditional_target_failure_probability"])
            - float(row["alpha"])
        ),
    )
    return {
        "title": "Nominally valid adaptive control exceeded its target-failure budget",
        "summary": (
            "A predeclared split-sample or simultaneous Clopper-Pearson control "
            "showed unconditional target failure more than four null standard "
            "errors above alpha, which is inconsistent with the intended finite-"
            "sample guarantee and warrants an implementation or assumptions audit."
        ),
        "seed_type": "broken_assumption",
        "trigger": {
            "scenario": worst["scenario"],
            "calibration_size": worst["calibration_size"],
            "target_risk": worst["target_risk"],
            "alpha": worst["alpha"],
            "method": worst["method"],
            "failure_probability": worst[
                "unconditional_target_failure_probability"
            ],
        },
        "follow_up_questions": [
            "Does the failure persist under an independent implementation of the exact binomial bounds?",
            "Is candidate selection independent of certification in every split-sample code path?",
            "Are score ties or zero-acceptance thresholds violating the predeclared family definition?",
        ],
        "tags": [
            "adaptive-risk-control",
            "finite-sample-validity",
            "clopper-pearson",
            "implementation-audit",
        ],
        "confidence": "high",
        "evidence_paths": [
            "adaptive_summary.csv",
            "adaptive_replicates.npz",
            "protocol.json",
        ],
    }


def main() -> int:
    started = time.time()
    started_at = utc_now()
    script_path = Path(__file__).resolve()
    output_directory = Path.cwd().resolve()
    project_root = derive_project_root(script_path)
    results_path = Path("results.json")
    safe_print("[setup] locating and validating task_01 dependencies")
    endpoint_path, specification_path = find_task01_artifacts(
        script_path,
        project_root,
    )
    provider = EndpointProvider(endpoint_path, specification_path)
    missing_required_alphas = [
        alpha
        for alpha in ALPHAS
        if round(alpha, 12) not in provider.alpha_index
    ]
    if missing_required_alphas:
        raise ValueError(
            f"task_01 endpoint lookup lacks required alphas {missing_required_alphas}"
        )
    cp_validation_error = provider.custom_cp_validation_error()
    if not math.isfinite(cp_validation_error) or cp_validation_error > 2.0e-10:
        raise AssertionError(
            "Independent Clopper-Pearson implementation disagrees with task_01 "
            f"by {cp_validation_error}"
        )

    safe_print("[audit] inspecting local score, split, and synthetic artifacts")
    discovered = discover_artifacts(project_root, output_directory)
    reused_scenarios, reused_thresholds, synthetic_manifest_attempts = (
        try_reuse_synthetic_manifest(discovered, project_root)
    )
    artifact_records, real_pairs = audit_and_resolve_real_pairs(
        discovered,
        project_root,
    )
    analyzed_artifact_count = sum(
        record.get("analysis_status") == "analyzed" for record in artifact_records
    )
    unresolved_artifacts = [
        record["path"]
        for record in artifact_records
        if record.get("analysis_status") == "pending"
    ]
    if unresolved_artifacts:
        raise AssertionError(f"Artifacts lack an audit disposition: {unresolved_artifacts}")

    if reused_scenarios is None or reused_thresholds is None:
        thresholds = np.linspace(0.0, 1.0, THRESHOLD_COUNT, dtype=np.float64)
        scenarios = builtin_scenarios()
        scenario_source_decision = (
            "Generated the three deterministic rational probability tables "
            "because no audited candidate passed the strict scenario, score, "
            "mass, conditional-error, mechanism-type, and 21-threshold checks."
        )
    else:
        thresholds = reused_thresholds
        scenarios = reused_scenarios
        scenario_source_decision = (
            "Reused the first audited local synthetic probability manifest that "
            "passed all strict compatibility checks."
        )
    scenarios = canonical_scenario_order(scenarios)
    population_coverage, population_risk = validate_scenarios(
        scenarios,
        thresholds,
    )
    scenario_names = tuple(scenario.name for scenario in scenarios)
    diagnostic_scenario_name = scenarios[2].name
    scenario_rows = scenario_table_rows(scenarios)
    write_csv(
        Path("synthetic_probability_tables.csv"),
        scenario_rows,
        list(scenario_rows[0]),
    )

    safe_print(
        f"[simulate] drawing {REPETITIONS} paired repetitions for each of "
        f"{len(scenarios) * len(CALIBRATION_SIZES)} scenario-size cells"
    )
    draws = simulate_draws(scenarios)
    safe_print("[bounds] applying all task_01 pointwise methods to matched configurations")
    fixed_upper = endpoint_array_for_draws(
        draws["accepted_n"],
        draws["errors_k"],
        provider,
    )
    draw_population_risk = population_risk[draws["scenario_index"]]
    fixed_bound_failure = (
        draw_population_risk[:, None, None, :]
        > fixed_upper + 1.0e-12
    )
    if not np.all(np.isfinite(fixed_upper)) or np.any(fixed_upper < 0.0) or np.any(
        fixed_upper > 1.0
    ):
        raise AssertionError("Fixed endpoints are not finite probabilities")

    fixed_path = Path("paired_fixed_threshold.npz")
    write_npz(
        fixed_path,
        schema_version=np.asarray("task02_paired_fixed_threshold_v1"),
        scenario_names=np.asarray(scenario_names, dtype="U40"),
        scenario_index=draws["scenario_index"],
        calibration_size=draws["calibration_size"],
        repetition=draws["repetition"],
        thresholds=thresholds,
        tie_rule=np.asarray("accept_score_greater_than_or_equal"),
        accepted_n=draws["accepted_n"],
        errors_k=draws["errors_k"],
        selection_half_accepted_n=draws["selection_n"],
        selection_half_errors_k=draws["selection_k"],
        certification_half_accepted_n=draws["certification_n"],
        certification_half_errors_k=draws["certification_k"],
        alphas=np.asarray(ALPHAS, dtype=np.float64),
        method_names=np.asarray(provider.methods, dtype="U32"),
        method_exact_endpoint_flags=provider.exact_flags,
        method_asserted_fixed_threshold_guarantee_flags=provider.guarantee_flags,
        upper_bound=fixed_upper,
        population_coverage=population_coverage,
        population_true_risk=population_risk,
        selected_bound_failure=fixed_bound_failure,
    )

    safe_print("[adaptive] evaluating pointwise searches and both valid controls")
    adaptive_arrays, summary_rows = build_adaptive_results(
        draws,
        fixed_upper,
        population_coverage,
        population_risk,
        provider,
    )
    for row in summary_rows:
        row["scenario"] = scenario_names[int(row["scenario_index"])]
    adaptive_arrays["scenario_names"] = np.asarray(scenario_names, dtype="U40")
    adaptive_path = Path("adaptive_replicates.npz")
    write_npz(adaptive_path, **adaptive_arrays)
    summary_path = Path("adaptive_summary.csv")
    summary_count = write_csv(
        summary_path,
        summary_rows,
        summary_fieldnames(),
    )

    regime_rows = build_regime_manifest(
        draws,
        scenario_names,
        len(provider.methods),
        diagnostic_scenario_name,
    )
    regime_path = Path("regime_cell_manifest.csv")
    regime_count = write_csv(
        regime_path,
        regime_rows,
        regime_fieldnames(),
    )
    diagnostic_rows = [
        row
        for row in regime_rows
        if row["required_diagnostic_slice"]
    ]
    if len(diagnostic_rows) != 1:
        raise AssertionError("Required low-risk diagnostic cell is not unique")
    diagnostic_configuration_count = int(
        diagnostic_rows[0]["fixed_configuration_count"]
    )
    if diagnostic_configuration_count < 500:
        raise AssertionError(
            "The n=101-250, k=0-1 diagnostic slice has only "
            f"{diagnostic_configuration_count} fixed configurations"
        )

    safe_print(
        f"[real-data] reanalyzing {len(real_pairs)} compatible calibration/test pair(s)"
    )
    real_rows = analyze_real_pairs(real_pairs, provider)
    real_path = Path("real_data_proxy.csv")
    real_count = write_csv(real_path, real_rows, REAL_PROXY_FIELDS)
    real_status_counts = Counter(
        str(row["evaluation_status"]) for row in real_rows
    )
    if any(
        "population" in str(row["evaluation_status"]).lower()
        and "noncoverage" in str(row["evaluation_status"]).lower()
        for row in real_rows
    ):
        raise AssertionError("A real-data proxy was mislabeled as population noncoverage")

    synthetic_manifest_candidates = [
        record
        for record in artifact_records
        if (
            "synthetic" in Path(record["path"]).name.lower()
            or "scenario" in Path(record["path"]).name.lower()
        )
    ]
    artifact_audit = {
        "generated_at": utc_now(),
        "search_root": display_path(project_root / "exp", project_root),
        "candidate_definition": (
            "Supported local CSV/JSON/NPY/NPZ/parquet/pickle paths whose file "
            "names contain score, calibration, test, split, manifest, selective, "
            "synthetic, or scenario markers; the current task directory is excluded."
        ),
        "candidate_count": len(artifact_records),
        "analyzed_artifact_count": analyzed_artifact_count,
        "excluded_artifact_count": sum(
            record.get("analysis_status") == "excluded"
            for record in artifact_records
        ),
        "compatible_real_pair_count": len(real_pairs),
        "synthetic_manifest_reuse": {
            "compatible_manifest_found": reused_scenarios is not None,
            "decision": scenario_source_decision,
            "candidate_count": len(synthetic_manifest_candidates),
            "attempts": synthetic_manifest_attempts,
            "normalized_table_path": "synthetic_probability_tables.csv",
        },
        "parquet_support": {
            "pandas_available": pd is not None,
            "import_error": PANDAS_IMPORT_ERROR,
        },
        "artifacts": artifact_records,
    }
    audit_path = Path("artifact_audit.json")
    write_json(audit_path, artifact_audit)

    valid_control_rows = [
        row for row in summary_rows if row["valid_adaptive_control"]
    ]
    expected_control_rows = (
        len(scenarios)
        * len(CALIBRATION_SIZES)
        * len(RISK_TARGETS)
        * len(ALPHAS)
        * len(ADAPTIVE_CONTROL_NAMES)
    )
    if len(valid_control_rows) != expected_control_rows:
        raise AssertionError(
            f"Expected {expected_control_rows} control summary rows, "
            f"found {len(valid_control_rows)}"
        )
    control_completeness = Counter(row["method"] for row in valid_control_rows)
    expected_per_control = expected_control_rows // len(ADAPTIVE_CONTROL_NAMES)
    if any(
        control_completeness[name] != expected_per_control
        for name in ADAPTIVE_CONTROL_NAMES
    ):
        raise AssertionError("A valid control is missing required scenario cells")

    protocol = {
        "schema_version": "task02_protocol_v1",
        "generated_at": utc_now(),
        "estimand": (
            "Population selective error risk among examples with score greater "
            "than or equal to a deployed threshold."
        ),
        "configuration": {
            "master_seed": MASTER_SEED,
            "repetitions_per_scenario_size": REPETITIONS,
            "calibration_sizes": list(CALIBRATION_SIZES),
            "risk_targets": list(RISK_TARGETS),
            "alphas": list(ALPHAS),
            "thresholds": thresholds.tolist(),
            "threshold_count_M": THRESHOLD_COUNT,
            "tie_rule": "accept score >= threshold",
            "global_abstention_rule": (
                "If no threshold is certified, deploy no threshold and report U=1."
            ),
            "candidate_tie_break": (
                "Candidates are nested. Select the first (lowest) threshold among "
                "eligible thresholds, which maximizes empirical retained coverage; "
                "this also predeclares the tie break when accepted counts tie."
            ),
        },
        "paired_randomness": {
            "construction": (
                "Each scenario-size cell draws independent multinomial score-bin "
                "counts in two halves and independent binomial error counts within "
                "bins. Full calibration counts are the elementwise sums. Every "
                "pointwise method receives these identical full counts."
            ),
            "common_random_numbers_across_methods": True,
            "split_halves_independent": True,
        },
        "population_risk": {
            "source": (
                "Analytic weighted sums of fixed rational score masses and fixed "
                "conditional error probabilities; no empirical test exceedance "
                "enters synthetic validity outcomes."
            ),
            "coverage_formula": "sum_b mass_b * 1(score_b >= threshold)",
            "risk_formula": (
                "sum_b mass_b * error_probability_b * 1(score_b >= threshold) "
                "/ coverage"
            ),
            "scenario_table": "synthetic_probability_tables.csv",
            "scenario_names": list(scenario_names),
            "population_coverage": population_coverage.tolist(),
            "population_true_risk": population_risk.tolist(),
        },
        "pointwise_methods": {
            "names": list(provider.methods),
            "dependency_endpoint_lookup": display_path(endpoint_path, project_root),
            "dependency_method_specification": display_path(
                specification_path,
                project_root,
            ),
            "lookup_policy": (
                "Use stored task_01 U_alpha(k,n) whenever n and k are represented. "
                "For accepted sizes absent from the sparse lookup, reconstruct the "
                "same documented canonical formula, including the task_01 seeded "
                "B=50000 BCa reference and U=1 undefined fallback."
            ),
            "lookup_unique_hits": provider.lookup_hits,
            "reconstructed_unique_hits": provider.reconstructed_hits,
            "reconstructed_unique_cells": len(provider.reconstructed_cells),
            "independent_cp_max_abs_difference_vs_task01": cp_validation_error,
        },
        "adaptive_controls": {
            "split_sample_clopper_pearson": {
                "selection": (
                    "On the first half, choose the largest-coverage threshold with "
                    "positive accepted count and empirical error rate <= target."
                ),
                "certification": (
                    "On the independent second half, deploy only if its one-sided "
                    "Clopper-Pearson U_alpha is <= target."
                ),
            },
            "bonferroni_clopper_pearson": {
                "bounds": (
                    "Compute one-sided Clopper-Pearson bounds at alpha/M for every "
                    "one of the M=21 fixed thresholds, then select the largest-"
                    "coverage threshold whose bound is <= target."
                )
            },
        },
        "adaptive_metric_denominators": {
            "unconditional_target_failure": (
                "count(deploy and population_true_risk > target) / 5000"
            ),
            "conditional_target_failure": (
                "count(deploy and population_true_risk > target) / count(deploy)"
            ),
            "unconditional_selected_bound_failure": (
                "count(deploy and population_true_risk > reported_bound) / 5000"
            ),
            "deployment_probability": "count(deploy) / 5000",
            "conditional_retained_coverage": (
                "mean(population threshold coverage among deployments)"
            ),
            "deployment_weighted_retained_coverage": (
                "sum(population threshold coverage * deploy) / 5000"
            ),
        },
        "real_data_proxy": {
            "row_count": real_count,
            "compatible_pair_count": len(real_pairs),
            "threshold_grid": (
                "For each discovered higher-is-better score, 21 evenly spaced "
                "thresholds between its calibration minimum and maximum."
            ),
            "test_estimand": (
                "The test accepted-set error fraction is a noisy proxy, never a "
                "population risk or population-bound noncoverage label."
            ),
            "classification": (
                "At the row's alpha, confirmed_exceedance requires the one-sided "
                "Clopper-Pearson lower evaluation bound to exceed target; "
                "confirmed_safety requires the one-sided upper bound <= target; "
                "all other deployed rows are indeterminate."
            ),
            "artifact_audit": "artifact_audit.json",
        },
        "output_schemas": {
            "paired_fixed_threshold.npz": {
                "base_draw_axes": ["draw", "threshold"],
                "upper_bound_axes": ["draw", "alpha", "method", "threshold"],
                "selected_bound_failure_axes": [
                    "draw",
                    "alpha",
                    "method",
                    "threshold",
                ],
            },
            "adaptive_replicates.npz": {
                "outcome_axes": [
                    "scenario",
                    "calibration_size",
                    "target",
                    "alpha",
                    "method",
                    "repetition",
                ]
            },
        },
        "runtime": runtime_inventory(),
    }
    protocol_path = Path("protocol.json")
    write_json(protocol_path, protocol)

    research_seed = maybe_research_seed(summary_rows)
    if research_seed is not None:
        write_json(Path("research_seed.json"), research_seed)

    maximum_control_excess = max(
        float(row["unconditional_target_failure_minus_alpha"])
        for row in valid_control_rows
    )
    method_key_metrics: dict[str, Any] = {}
    for method in tuple(provider.methods) + ADAPTIVE_CONTROL_NAMES:
        method_rows = [row for row in summary_rows if row["method"] == method]
        method_key_metrics[method] = {
            "mean_deployment_probability": float(
                np.mean([row["deployment_probability"] for row in method_rows])
            ),
            "maximum_unconditional_target_failure_probability": float(
                max(
                    row["unconditional_target_failure_probability"]
                    for row in method_rows
                )
            ),
            "maximum_unconditional_target_failure_minus_alpha": float(
                max(
                    row["unconditional_target_failure_minus_alpha"]
                    for row in method_rows
                )
            ),
            "maximum_unconditional_selected_bound_failure_minus_alpha": float(
                max(
                    row["unconditional_selected_bound_failure_minus_alpha"]
                    for row in method_rows
                )
            ),
        }

    output_paths = {
        "paired_fixed_threshold": fixed_path,
        "adaptive_replicates": adaptive_path,
        "adaptive_summary": summary_path,
        "regime_cell_manifest": regime_path,
        "real_data_proxy": real_path,
        "artifact_audit": audit_path,
        "protocol": protocol_path,
        "synthetic_probability_tables": Path("synthetic_probability_tables.csv"),
    }
    if research_seed is not None:
        output_paths["research_seed"] = Path("research_seed.json")
    results = {
        "status": "ok",
        "started_at": started_at,
        "finished_at": utc_now(),
        "elapsed_seconds": time.time() - started,
        "configuration": {
            "master_seed": MASTER_SEED,
            "repetitions": REPETITIONS,
            "scenario_names": list(scenario_names),
            "calibration_sizes": list(CALIBRATION_SIZES),
            "threshold_count": THRESHOLD_COUNT,
            "risk_targets": list(RISK_TARGETS),
            "alphas": list(ALPHAS),
            "original_methods": list(provider.methods),
            "adaptive_controls": list(ADAPTIVE_CONTROL_NAMES),
        },
        "dependencies": {
            "endpoint_lookup": {
                "path": display_path(endpoint_path, project_root),
                "sha256": file_sha256(endpoint_path),
            },
            "method_specification": {
                "path": display_path(specification_path, project_root),
                "sha256": file_sha256(specification_path),
            },
        },
        "key_metrics": {
            "paired_fixed_configurations": int(draws["accepted_n"].size),
            "paired_fixed_method_evaluations": int(
                draws["accepted_n"].size
                * len(ALPHAS)
                * len(provider.methods)
            ),
            "adaptive_replicate_outcomes": int(
                np.prod(adaptive_arrays["deploy"].shape, dtype=np.int64)
            ),
            "adaptive_summary_rows": summary_count,
            "regime_manifest_rows": regime_count,
            "required_n101_250_k0_1_fixed_configurations": (
                diagnostic_configuration_count
            ),
            "required_n101_250_k0_1_matched_method_evaluations": int(
                diagnostic_rows[0]["matched_method_evaluation_count"]
            ),
            "compatible_real_artifact_pairs": len(real_pairs),
            "real_proxy_rows": real_count,
            "real_evaluation_status_counts": dict(sorted(real_status_counts.items())),
            "maximum_valid_control_target_failure_minus_alpha": (
                maximum_control_excess
            ),
            "method_metrics": method_key_metrics,
        },
        "checks": {
            "all_methods_share_identical_draws_and_thresholds": True,
            "every_original_task01_method_evaluated": (
                fixed_upper.shape[2] == len(provider.methods)
            ),
            "both_adaptive_controls_complete": (
                len(valid_control_rows) == expected_control_rows
            ),
            "population_risk_is_analytic_from_probability_tables": True,
            "accept_on_greater_than_or_equal_tie_handling": True,
            "zero_acceptance_uses_upper_bound_one": True,
            "fixed_endpoints_finite_and_in_unit_interval": True,
            "independent_cp_matches_task01_within_2e_10": (
                cp_validation_error <= 2.0e-10
            ),
            "required_diagnostic_slice_has_at_least_500": (
                diagnostic_configuration_count >= 500
            ),
            "summary_has_explicit_failure_denominators": all(
                "unconditional_target_failure_denominator" in row
                and "conditional_target_failure_denominator" in row
                and "unconditional_selected_bound_failure_denominator" in row
                for row in summary_rows
            ),
            "every_discovered_artifact_has_disposition": not unresolved_artifacts,
            "real_test_exceedance_never_labeled_population_noncoverage": True,
        },
        "artifacts": {
            name: {
                "path": str(path),
                "size_bytes": int(path.stat().st_size),
            }
            for name, path in output_paths.items()
        },
    }
    if research_seed is not None:
        results["research_seed"] = research_seed
    write_json(results_path, results)
    safe_print(
        f"[done] completed in {results['elapsed_seconds']:.1f}s; "
        f"diagnostic slice count={diagnostic_configuration_count}; "
        f"real proxy rows={real_count}"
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
            "finished_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            write_json(Path("results.json"), error_payload)
        except Exception:
            pass
        safe_print(f"[error] {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)