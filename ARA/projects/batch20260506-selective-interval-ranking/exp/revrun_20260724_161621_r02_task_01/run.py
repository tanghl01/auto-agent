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
import gzip
import hashlib
import importlib.metadata
import inspect
import json
import math
import os
import re
import sys
import tempfile
import time
import traceback
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Any, Iterable, Iterator, Sequence

import numpy as np


METHODS = (
    "wilson",
    "jeffreys",
    "clopper_pearson",
    "bootstrap_percentile",
    "bootstrap_basic",
    "bootstrap_bca",
    "smoothed_percentile",
)
METHOD_ALIASES = {
    "wilson": "wilson",
    "jeffreys": "jeffreys",
    "clopper_pearson": "clopper_pearson",
    "clopperpearson": "clopper_pearson",
    "bootstrap_percentile": "bootstrap_percentile",
    "percentile_bootstrap": "bootstrap_percentile",
    "bootstrap_basic": "bootstrap_basic",
    "basic_bootstrap": "bootstrap_basic",
    "bootstrap_bca": "bootstrap_bca",
    "bca": "bootstrap_bca",
    "bootstrap_smoothed": "smoothed_percentile",
    "smoothed_percentile": "smoothed_percentile",
    "bootstrap_smoothed_percentile": "smoothed_percentile",
}
METHOD_INDEX = {method: index for index, method in enumerate(METHODS)}
METRIC_PREFIXES = ("risk_at_cov_", "coverage_", "threshold_", "delta_")
SPEC_VERSION = "ara.fixed_risk.reference.v2.0.0"
BCA_RESAMPLES = 10_000
MIN_OUTER_REPLICATIONS = 200_000
FAMILYWISE_ERROR = 0.05
NUMERICAL_TOLERANCE = 5e-11
OUTPUT_NAMES = (
    "canonical_method_spec.json",
    "implementation_conformance.csv",
    "artifact_invalidation_manifest.json",
    "fixed_risk_cell_results.csv",
    "fixed_risk_strata.csv",
    "fixed_risk_worst_cells.json",
    "fixed_risk_recomputed.npz",
    "fixed_risk_endpoint_cache.npz",
)


def safe_print(*args: Any, **kwargs: Any) -> None:
    kwargs.setdefault("flush", True)
    try:
        print(*args, **kwargs)
    except BrokenPipeError:
        return
    except OSError as exc:
        if getattr(exc, "errno", None) != 32:
            raise


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_name(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        number = float(value)
        if not math.isfinite(number):
            return None
        return number
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Unsupported JSON value: {type(value).__name__}")


@contextmanager
def atomic_target(path: Path) -> Iterator[Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    os.close(descriptor)
    temporary = Path(name)
    try:
        yield temporary
        os.replace(temporary, path)
    except BaseException:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, payload: Any) -> None:
    with atomic_target(path) as temporary:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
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


def atomic_write_csv(
    path: Path,
    fieldnames: Sequence[str],
    rows: Iterable[dict[str, Any]],
) -> int:
    count = 0
    with atomic_target(path) as temporary:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle, fieldnames=fieldnames, extrasaction="ignore"
            )
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
                count += 1
            handle.flush()
            os.fsync(handle.fileno())
    return count


def atomic_write_npz(path: Path, **arrays: Any) -> None:
    with atomic_target(path) as temporary:
        with temporary.open("wb") as handle:
            np.savez_compressed(handle, **arrays)
            handle.flush()
            os.fsync(handle.fileno())


def derive_project_root(script_path: Path) -> Path:
    script_directory = script_path.resolve().parent
    for candidate in (script_directory, *script_directory.parents):
        if (candidate / "exp").is_dir() and (candidate / "writing").is_dir():
            return candidate
    raise FileNotFoundError(
        "Could not derive a project root containing both exp/ and writing/ "
        f"from {script_directory}"
    )


def relative_path(path: Path, project_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(project_root.resolve()))
    except ValueError:
        return str(path.resolve())


def sha256_file(path: Path, chunk_size: int = 4 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def stable_json_hash(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
        default=json_default,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def array_hash(array: np.ndarray, extra: str = "") -> str:
    contiguous = np.ascontiguousarray(array)
    digest = hashlib.sha256()
    digest.update(extra.encode("utf-8"))
    digest.update(str(contiguous.shape).encode("ascii"))
    digest.update(contiguous.dtype.str.encode("ascii"))
    digest.update(contiguous.view(np.uint8))
    return digest.hexdigest()


def runtime_inventory() -> dict[str, Any]:
    packages: dict[str, Any] = {}
    for package in ("numpy",):
        try:
            packages[package] = {
                "installed": True,
                "version": importlib.metadata.version(package),
            }
        except importlib.metadata.PackageNotFoundError:
            packages[package] = {"installed": False, "version": None}
    signatures: dict[str, str] = {}
    for name, function in (
        ("numpy.load", np.load),
        ("numpy.savez_compressed", np.savez_compressed),
        ("numpy.packbits", np.packbits),
        ("numpy.unpackbits", np.unpackbits),
    ):
        try:
            signatures[name] = str(inspect.signature(function))
        except (TypeError, ValueError):
            signatures[name] = "signature unavailable for installed build"
    return {
        "python_version": sys.version,
        "python_executable": sys.executable,
        "packages": packages,
        "api_signatures": signatures,
    }


def read_json_object(path: Path, required_keys: Sequence[str] = ()) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    missing = [key for key in required_keys if key not in payload]
    if missing:
        raise KeyError(f"{path} is missing required keys: {missing}")
    return payload


def inspect_artifact(path: Path, project_root: Path, role: str) -> dict[str, Any]:
    stat = path.stat()
    suffixes = "".join(path.suffixes).lower()
    record: dict[str, Any] = {
        "path": relative_path(path, project_root),
        "role": role,
        "size_bytes": int(stat.st_size),
        "sha256": sha256_file(path),
        "format": suffixes.lstrip(".") or "untyped",
        "schema_inspected": False,
    }
    if suffixes.endswith(".csv") or suffixes.endswith(".csv.gz"):
        opener = gzip.open if suffixes.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            columns = next(reader, [])
        record["columns"] = columns
        record["metric_family_columns"] = sorted(
            column
            for column in columns
            if any(normalize_name(column).startswith(prefix) for prefix in METRIC_PREFIXES)
        )
        record["schema_inspected"] = True
    elif suffixes.endswith(".json"):
        try:
            payload = read_json_object(path)
            record["top_level_type"] = "object"
            record["top_level_keys"] = sorted(str(key) for key in payload)
        except ValueError:
            with path.open("r", encoding="utf-8") as handle:
                payload_any = json.load(handle)
            record["top_level_type"] = type(payload_any).__name__
            if isinstance(payload_any, list):
                record["top_level_length"] = len(payload_any)
                if payload_any and isinstance(payload_any[0], dict):
                    record["first_item_keys"] = sorted(
                        str(key) for key in payload_any[0]
                    )
        record["schema_inspected"] = True
    elif suffixes.endswith(".npz"):
        with np.load(path, allow_pickle=False) as archive:
            record["keys"] = list(archive.files)
            record["metric_family_columns"] = sorted(
                key
                for key in archive.files
                if any(normalize_name(key).startswith(prefix) for prefix in METRIC_PREFIXES)
            )
            descriptions: dict[str, Any] = {}
            for key in archive.files:
                value = archive[key]
                descriptions[key] = {
                    "shape": list(value.shape),
                    "dtype": str(value.dtype),
                }
            record["arrays"] = descriptions
        record["schema_inspected"] = True
    elif suffixes.endswith(".npy"):
        value = np.load(path, mmap_mode="r", allow_pickle=False)
        record["shape"] = list(value.shape)
        record["dtype"] = str(value.dtype)
        record["schema_inspected"] = True
    elif suffixes.endswith((".py", ".tex", ".md", ".txt")):
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            record["line_count"] = sum(1 for _ in handle)
        record["schema_inspected"] = True
    else:
        record["schema_inspected"] = True
        record["schema_note"] = "binary artifact; only size and digest were inspected"
    return record


def discover_lineage(
    script_path: Path, project_root: Path
) -> dict[str, Path]:
    task_directory = script_path.resolve().parent
    match = re.fullmatch(
        r"(revrun_\d{8}_\d{6})_r(\d+)_task_(\d+)", task_directory.name
    )
    if match is None:
        raise ValueError(
            "Task directory name does not identify an isolated revision run: "
            f"{task_directory.name}"
        )
    run_prefix = match.group(1)
    current_round = int(match.group(2))
    if current_round <= 1:
        raise ValueError("This audit requires a prior revision round")
    exp_directory = project_root / "exp"
    prior_round = current_round - 1
    prior_task_1 = exp_directory / f"{run_prefix}_r{prior_round:02d}_task_01"
    prior_task_2 = exp_directory / f"{run_prefix}_r{prior_round:02d}_task_02"
    prior_task_3 = exp_directory / f"{run_prefix}_r{prior_round:02d}_task_03"
    round_plan = exp_directory / f"{run_prefix}_round_{current_round}_task_plan.json"
    required = {
        "task_directory": task_directory,
        "exp_directory": exp_directory,
        "reference_implementation": script_path.resolve(),
        "round_plan": round_plan,
        "prior_task_1": prior_task_1,
        "prior_task_2": prior_task_2,
        "prior_task_3": prior_task_3,
        "protocol": prior_task_2 / "protocol.json",
        "paired_fixed": prior_task_2 / "paired_fixed_threshold.npz",
        "prior_endpoint_lookup": prior_task_1 / "endpoint_lookup.npz",
        "manuscript_method": project_root / "writing/paper/sections/method.tex",
        "manuscript_experiments": project_root
        / "writing/paper/sections/experiments.tex",
        "legacy_method_source": exp_directory / "task_02/run.py",
        "legacy_interval_csv": exp_directory / "task_02/interval_validation.csv",
    }
    missing = [
        f"{name}={path}"
        for name, path in required.items()
        if name not in {"prior_task_3"} and not path.exists()
    ]
    if missing:
        raise FileNotFoundError(
            "Required isolated-run inputs are missing: " + "; ".join(missing)
        )
    return required


def finite_probability(value: Any, label: str, allow_zero: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric, got {value!r}") from exc
    lower_ok = number >= 0.0 if allow_zero else number > 0.0
    if not math.isfinite(number) or not lower_ok or number >= 1.0:
        operator = "[0,1)" if allow_zero else "(0,1)"
        raise ValueError(f"{label} must be in {operator}, got {number}")
    return number


def load_fixed_risk_cells(
    protocol_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    protocol = read_json_object(
        protocol_path, required_keys=("configuration", "population_risk")
    )
    configuration = protocol["configuration"]
    population_risk = protocol["population_risk"]
    if not isinstance(configuration, dict) or not isinstance(population_risk, dict):
        raise ValueError("protocol configuration and population_risk must be objects")
    required_configuration = (
        "alphas",
        "calibration_sizes",
        "master_seed",
        "risk_targets",
        "tie_rule",
    )
    missing = [key for key in required_configuration if key not in configuration]
    if missing:
        raise KeyError(f"Protocol configuration is missing keys: {missing}")
    if "scenario_names" not in population_risk:
        raise KeyError("Protocol population_risk is missing scenario_names")
    scenarios = [str(value) for value in population_risk["scenario_names"]]
    calibration_sizes = sorted({int(value) for value in configuration["calibration_sizes"]})
    targets = sorted(
        {
            finite_probability(value, "risk target", allow_zero=False)
            for value in configuration["risk_targets"]
        }
    )
    alphas = sorted(
        {
            finite_probability(value, "alpha", allow_zero=False)
            for value in configuration["alphas"]
        }
    )
    master_seed = int(configuration["master_seed"])
    if master_seed < 0:
        raise ValueError("master_seed must be nonnegative")
    if any(size < 1 or size > 10_000 for size in calibration_sizes):
        raise ValueError(f"Unsafe or invalid calibration sizes: {calibration_sizes}")
    cells: list[dict[str, Any]] = []
    for scenario_index, scenario in enumerate(scenarios):
        for n in calibration_sizes:
            for target in targets:
                for alpha in alphas:
                    target_code = int(round(target * 1_000_000_000))
                    alpha_code = int(round(alpha * 1_000_000_000))
                    seed_sequence = np.random.SeedSequence(
                        [
                            master_seed,
                            2_001,
                            scenario_index,
                            n,
                            target_code,
                            alpha_code,
                        ]
                    )
                    stream_id = int(seed_sequence.generate_state(1, dtype=np.uint64)[0])
                    config_id = (
                        f"fixed_{scenario_index + 1:02d}_n{n}_"
                        f"p{target:.6f}_a{alpha:.6f}"
                    )
                    cells.append(
                        {
                            "configuration_id": config_id,
                            "scenario": scenario,
                            "scenario_index": scenario_index,
                            "calibration_size": n,
                            "true_risk": target,
                            "risk_target": target,
                            "alpha": alpha,
                            "master_seed": master_seed,
                            "stream_id": stream_id,
                            "seed_components": [
                                master_seed,
                                2_001,
                                scenario_index,
                                n,
                                target_code,
                                alpha_code,
                            ],
                        }
                    )
    if len(METHODS) != 7:
        raise AssertionError("The canonical registry must contain exactly seven methods")
    if len(cells) != 36:
        raise ValueError(
            "The isolated protocol must define exactly 36 configurations; "
            f"found {len(cells)} from {len(scenarios)} scenarios, "
            f"{len(calibration_sizes)} sizes, {len(targets)} targets, "
            f"and {len(alphas)} alphas"
        )
    if len({cell["configuration_id"] for cell in cells}) != 36:
        raise AssertionError("Configuration identifiers are not unique")
    manifest = {
        "source_schema_version": protocol.get("schema_version"),
        "scenarios": scenarios,
        "calibration_sizes": calibration_sizes,
        "risk_targets": targets,
        "alphas": alphas,
        "master_seed": master_seed,
        "threshold_tie_rule": str(configuration["tie_rule"]),
        "candidate_tie_break": str(configuration.get("candidate_tie_break", "")),
        "cell_count": len(cells),
        "cell_interpretation": (
            "For the fixed-risk audit, each preserved manifest cell is evaluated "
            "as K~Binomial(calibration_size,risk_target). Scenario labels preserve "
            "the original 36-cell identity but do not alter this conditional law."
        ),
    }
    return cells, manifest


def log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def beta_continued_fraction(a: float, b: float, x: float) -> float:
    maximum_iterations = 300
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
    scale = math.exp(exponent)
    if x < (a + 1.0) / (a + b + 2.0):
        value = scale * beta_continued_fraction(a, b, x) / a
    else:
        value = 1.0 - scale * beta_continued_fraction(b, a, 1.0 - x) / b
    return min(1.0, max(0.0, value))


def beta_ppf(q: float, a: float, b: float) -> float:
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
        next_value = 0.5 * (lower + upper)
        if upper - lower <= 2e-13:
            return min(1.0, max(0.0, next_value))
        value = next_value
    raise ArithmeticError("Beta quantile bisection did not converge")


def binomial_pmf(n: int, p: float) -> np.ndarray:
    if n < 0:
        raise ValueError("n must be nonnegative")
    if not (0.0 <= p <= 1.0):
        raise ValueError("p must be in [0,1]")
    probabilities = np.zeros(n + 1, dtype=np.float64)
    if p == 0.0:
        probabilities[0] = 1.0
        return probabilities
    if p == 1.0:
        probabilities[n] = 1.0
        return probabilities
    k = np.arange(n + 1, dtype=np.float64)
    log_probabilities = np.asarray(
        [
            math.lgamma(n + 1.0)
            - math.lgamma(index + 1.0)
            - math.lgamma(n - index + 1.0)
            + index * math.log(p)
            + (n - index) * math.log1p(-p)
            for index in range(n + 1)
        ],
        dtype=np.float64,
    )
    maximum = float(np.max(log_probabilities))
    probabilities = np.exp(log_probabilities - maximum)
    total = float(probabilities.sum(dtype=np.float64))
    if not math.isfinite(total) or total <= 0.0:
        raise ArithmeticError(f"Could not normalize Binomial({n},{p}) probabilities")
    probabilities /= total
    if abs(float(probabilities.sum()) - 1.0) > 5e-14:
        raise ArithmeticError("Binomial probabilities do not sum to one")
    return probabilities


def discrete_binomial_quantile(n: int, p: float, q: float) -> int:
    q = min(1.0, max(0.0, float(q)))
    probabilities = binomial_pmf(n, p)
    cumulative = np.cumsum(probabilities, dtype=np.float64)
    index = int(np.searchsorted(cumulative, q, side="left"))
    return min(n, max(0, index))


def nearest_rank_from_counts(counts: np.ndarray, probability: float) -> int:
    total = int(np.asarray(counts, dtype=np.int64).sum())
    if total <= 0:
        raise ValueError("Nearest-rank quantile requires at least one resample")
    probability = min(1.0, max(0.0, float(probability)))
    rank = min(total, max(1, int(math.ceil(probability * total))))
    cumulative = np.cumsum(counts, dtype=np.int64)
    return int(np.searchsorted(cumulative, rank, side="left"))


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
    sum_cubes = k * success_difference**3 + (n - k) * failure_difference**3
    acceleration = sum_cubes / (6.0 * sum_squares**1.5)
    return acceleration if math.isfinite(acceleration) else None


def deterministic_endpoint(method: str, n: int, k: int, alpha: float) -> float:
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
        endpoint = (
            1.0
            if k == n
            else beta_ppf(1.0 - alpha, k + 1.0, n - k)
        )
    elif method == "bootstrap_percentile":
        endpoint = discrete_binomial_quantile(
            n, p_hat, 1.0 - alpha
        ) / n
    elif method == "bootstrap_basic":
        lower_quantile = discrete_binomial_quantile(n, p_hat, alpha) / n
        endpoint = 2.0 * p_hat - lower_quantile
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


def bca_resample_counts(
    n: int, k: int, master_seed: int
) -> tuple[np.ndarray, int, int, float | None, int]:
    if n <= 0:
        return np.asarray([BCA_RESAMPLES], dtype=np.int64), 0, 1, None, 3
    seed = np.random.SeedSequence(
        [master_seed, 1_001, n, k, BCA_RESAMPLES]
    )
    rng = np.random.default_rng(seed)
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


def bca_endpoint_from_counts(
    counts: np.ndarray,
    less_count: int,
    unique_values: int,
    acceleration: float | None,
    initial_reason_code: int,
    n: int,
    alpha: float,
) -> dict[str, Any]:
    reason_code = int(initial_reason_code)
    corrected_less_probability = (
        (less_count + 0.5) / (BCA_RESAMPLES + 1.0)
    )
    z0 = NormalDist().inv_cdf(corrected_less_probability)
    adjusted_probability = math.nan
    raw_endpoint = math.nan
    if reason_code == 0:
        z_alpha = NormalDist().inv_cdf(1.0 - alpha)
        denominator = 1.0 - float(acceleration) * (z0 + z_alpha)
        if not math.isfinite(denominator) or abs(denominator) <= 1e-14:
            reason_code |= 4
        else:
            adjusted_probability = NormalDist().cdf(
                z0 + (z0 + z_alpha) / denominator
            )
            if not math.isfinite(adjusted_probability):
                reason_code |= 8
            else:
                adjusted_probability = min(
                    1.0, max(0.0, adjusted_probability)
                )
                raw_endpoint = (
                    nearest_rank_from_counts(counts, adjusted_probability) / n
                )
    degenerate = reason_code != 0
    endpoint = 1.0 if degenerate else min(1.0, max(0.0, raw_endpoint))
    return {
        "upper": endpoint,
        "raw_upper": raw_endpoint,
        "degenerate": degenerate,
        "reason_code": reason_code,
        "z0": z0,
        "acceleration": (
            math.nan if acceleration is None else float(acceleration)
        ),
        "adjusted_probability": adjusted_probability,
        "less_count": less_count,
        "unique_values": unique_values,
    }


def bca_reason_text(code: int) -> str:
    reasons: list[str] = []
    if code & 1:
        reasons.append("degenerate_bootstrap_distribution")
    if code & 2:
        reasons.append("degenerate_jackknife_acceleration")
    if code & 4:
        reasons.append("singular_bca_transformation")
    if code & 8:
        reasons.append("nonfinite_bca_transformation")
    return "|".join(reasons) if reasons else "ok"


def canonical_core(master_seed: int, manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "specification_version": SPEC_VERSION,
        "canonical_target": "upper confidence bound on population error risk",
        "methods": list(METHODS),
        "alphas": manifest["alphas"],
        "calibration_sizes": manifest["calibration_sizes"],
        "risk_targets": manifest["risk_targets"],
        "master_seed": master_seed,
        "bca_resamples": BCA_RESAMPLES,
        "bca_seed_components": [
            "master_seed",
            1001,
            "n",
            "k",
            BCA_RESAMPLES,
        ],
        "bca_bias_correction": "(count(theta_star < theta_hat)+0.5)/(B+1)",
        "bca_tie_rule": "strict less than",
        "finite_quantile_rule": "nearest rank ceil(q*B), clamped to [1,B]",
        "discrete_quantile_rule": "infimum x with CDF(x)>=q",
        "smoothed_probability": "(k+0.5)/(n+1)",
        "boundary_rule": (
            "n=0 finite-threshold endpoint is 1; k=n endpoint is 1; "
            "degenerate BCa raw endpoint is undefined and its explicitly "
            "declared conservative operational endpoint is 1"
        ),
    }


def load_endpoint_cache(
    path: Path,
    pair_n: np.ndarray,
    pair_k: np.ndarray,
    alphas: np.ndarray,
    fingerprint: str,
) -> dict[str, np.ndarray] | None:
    if not path.exists():
        return None
    try:
        with np.load(path, allow_pickle=False) as archive:
            required = {
                "schema_version",
                "spec_fingerprint",
                "pair_n",
                "pair_k",
                "alphas",
                "method_names",
                "upper",
                "raw_upper",
                "bca_degenerate",
                "bca_reason_code",
                "bca_z0",
                "bca_acceleration",
                "bca_adjusted_probability",
                "bca_less_count",
                "bca_unique_values",
            }
            if not required.issubset(set(archive.files)):
                return None
            if str(archive["spec_fingerprint"].item()) != fingerprint:
                return None
            if not np.array_equal(archive["pair_n"], pair_n):
                return None
            if not np.array_equal(archive["pair_k"], pair_k):
                return None
            if not np.array_equal(archive["alphas"], alphas):
                return None
            if tuple(str(value) for value in archive["method_names"]) != METHODS:
                return None
            return {
                key: np.asarray(archive[key]).copy()
                for key in (
                    "upper",
                    "raw_upper",
                    "bca_degenerate",
                    "bca_reason_code",
                    "bca_z0",
                    "bca_acceleration",
                    "bca_adjusted_probability",
                    "bca_less_count",
                    "bca_unique_values",
                )
            }
    except (OSError, ValueError, KeyError):
        return None


def compute_reference_endpoints(
    pair_n: np.ndarray,
    pair_k: np.ndarray,
    alphas: np.ndarray,
    master_seed: int,
) -> dict[str, np.ndarray]:
    pair_count = len(pair_n)
    alpha_count = len(alphas)
    method_count = len(METHODS)
    upper = np.full(
        (alpha_count, method_count, pair_count), np.nan, dtype=np.float64
    )
    raw_upper = np.full_like(upper, np.nan)
    bca_degenerate = np.zeros((alpha_count, pair_count), dtype=bool)
    bca_reason_code = np.zeros((alpha_count, pair_count), dtype=np.uint8)
    bca_z0 = np.full((alpha_count, pair_count), np.nan, dtype=np.float64)
    bca_acceleration = np.full_like(bca_z0, np.nan)
    bca_adjusted_probability = np.full_like(bca_z0, np.nan)
    bca_less_count = np.zeros((alpha_count, pair_count), dtype=np.int32)
    bca_unique_values = np.zeros((alpha_count, pair_count), dtype=np.int32)
    deterministic_methods = tuple(
        method for method in METHODS if method != "bootstrap_bca"
    )
    for pair_index, (n_value, k_value) in enumerate(zip(pair_n, pair_k)):
        n = int(n_value)
        k = int(k_value)
        for alpha_index, alpha_value in enumerate(alphas):
            alpha = float(alpha_value)
            for method in deterministic_methods:
                method_index = METHOD_INDEX[method]
                endpoint = deterministic_endpoint(method, n, k, alpha)
                upper[alpha_index, method_index, pair_index] = endpoint
                raw_upper[alpha_index, method_index, pair_index] = endpoint
        counts, less_count, unique_values, acceleration, initial_reason = (
            bca_resample_counts(n, k, master_seed)
        )
        for alpha_index, alpha_value in enumerate(alphas):
            if n == 0:
                outcome = {
                    "upper": 1.0,
                    "raw_upper": math.nan,
                    "degenerate": True,
                    "reason_code": 3,
                    "z0": NormalDist().inv_cdf(
                        (less_count + 0.5) / (BCA_RESAMPLES + 1.0)
                    ),
                    "acceleration": math.nan,
                    "adjusted_probability": math.nan,
                    "less_count": less_count,
                    "unique_values": unique_values,
                }
            else:
                outcome = bca_endpoint_from_counts(
                    counts,
                    less_count,
                    unique_values,
                    acceleration,
                    initial_reason,
                    n,
                    float(alpha_value),
                )
            method_index = METHOD_INDEX["bootstrap_bca"]
            upper[alpha_index, method_index, pair_index] = outcome["upper"]
            raw_upper[alpha_index, method_index, pair_index] = outcome[
                "raw_upper"
            ]
            bca_degenerate[alpha_index, pair_index] = outcome["degenerate"]
            bca_reason_code[alpha_index, pair_index] = outcome["reason_code"]
            bca_z0[alpha_index, pair_index] = outcome["z0"]
            bca_acceleration[alpha_index, pair_index] = outcome["acceleration"]
            bca_adjusted_probability[alpha_index, pair_index] = outcome[
                "adjusted_probability"
            ]
            bca_less_count[alpha_index, pair_index] = outcome["less_count"]
            bca_unique_values[alpha_index, pair_index] = outcome[
                "unique_values"
            ]
        if (
            pair_index == 0
            or pair_index + 1 == pair_count
            or (pair_index + 1) % 500 == 0
        ):
            safe_print(
                f"[endpoints] computed {pair_index + 1}/{pair_count} observed/support pairs"
            )
    if not np.all(np.isfinite(upper)):
        raise AssertionError("Reference operational endpoints contain non-finite values")
    if np.any((upper < 0.0) | (upper > 1.0)):
        raise AssertionError("Reference endpoints leave [0,1]")
    return {
        "upper": upper,
        "raw_upper": raw_upper,
        "bca_degenerate": bca_degenerate,
        "bca_reason_code": bca_reason_code,
        "bca_z0": bca_z0,
        "bca_acceleration": bca_acceleration,
        "bca_adjusted_probability": bca_adjusted_probability,
        "bca_less_count": bca_less_count,
        "bca_unique_values": bca_unique_values,
    }


def save_endpoint_cache(
    path: Path,
    reference: dict[str, np.ndarray],
    pair_n: np.ndarray,
    pair_k: np.ndarray,
    alphas: np.ndarray,
    fingerprint: str,
) -> None:
    atomic_write_npz(
        path,
        schema_version=np.asarray("fixed_risk_endpoint_cache_v2", dtype="U40"),
        spec_fingerprint=np.asarray(fingerprint, dtype="U64"),
        pair_n=pair_n,
        pair_k=pair_k,
        alphas=alphas,
        method_names=np.asarray(METHODS, dtype="U32"),
        **reference,
    )


def required_npz_keys(path: Path, required: set[str]) -> None:
    with np.load(path, allow_pickle=False) as archive:
        available = set(archive.files)
    missing = sorted(required - available)
    if missing:
        raise KeyError(f"{path} is missing required arrays: {missing}")


def extract_observed_pairs(
    paired_path: Path,
    fixed_sizes: Sequence[int],
) -> tuple[np.ndarray, np.ndarray, set[tuple[int, int]], set[tuple[int, int]]]:
    required_npz_keys(
        paired_path,
        {
            "accepted_n",
            "errors_k",
            "alphas",
            "method_names",
            "upper_bound",
        },
    )
    observed: set[tuple[int, int]] = set()
    with np.load(paired_path, allow_pickle=False) as archive:
        keys = set(archive.files)
        count_pairs = [
            ("accepted_n", "errors_k"),
            ("selection_half_accepted_n", "selection_half_errors_k"),
            ("certification_half_accepted_n", "certification_half_errors_k"),
        ]
        for n_key, k_key in count_pairs:
            if n_key not in keys or k_key not in keys:
                continue
            n_values = np.asarray(archive[n_key]).ravel()
            k_values = np.asarray(archive[k_key]).ravel()
            if n_values.shape != k_values.shape:
                raise ValueError(f"Count arrays {n_key} and {k_key} have different shapes")
            pairs = np.unique(np.stack((n_values, k_values), axis=1), axis=0)
            for n_value, k_value in pairs:
                n = int(n_value)
                k = int(k_value)
                if n < 0 or k < 0 or k > n:
                    raise ValueError(f"Invalid observed pair ({n},{k}) in {paired_path}")
                observed.add((n, k))
    support = {
        (int(n), int(k))
        for n in fixed_sizes
        for k in range(int(n) + 1)
    }
    all_pairs = sorted(observed | support)
    pair_n = np.asarray([pair[0] for pair in all_pairs], dtype=np.int32)
    pair_k = np.asarray([pair[1] for pair in all_pairs], dtype=np.int32)
    return pair_n, pair_k, observed, support


def load_paired_repository_values(
    paired_path: Path,
) -> dict[str, Any]:
    with np.load(paired_path, allow_pickle=False) as archive:
        keys = set(archive.files)
        required = {"accepted_n", "errors_k", "alphas", "method_names", "upper_bound"}
        if not required.issubset(keys):
            raise KeyError(
                f"{paired_path} lacks arrays {sorted(required - keys)}"
            )
        n_array = np.asarray(archive["accepted_n"])
        k_array = np.asarray(archive["errors_k"])
        alphas = np.asarray(archive["alphas"], dtype=np.float64)
        method_names = tuple(str(value) for value in archive["method_names"])
        upper = np.asarray(archive["upper_bound"], dtype=np.float64)
    if n_array.shape != k_array.shape:
        raise ValueError("paired accepted_n and errors_k shapes differ")
    if upper.ndim != 4:
        raise ValueError(f"paired upper_bound must be 4-D, got {upper.shape}")
    if upper.shape[0] != n_array.shape[0] or upper.shape[3] != n_array.shape[1]:
        raise ValueError("paired upper_bound axes do not align with count arrays")
    if upper.shape[1] != len(alphas) or upper.shape[2] != len(method_names):
        raise ValueError("paired upper_bound alpha/method axes are inconsistent")
    maximum_n = int(np.max(n_array))
    code_base = maximum_n + 1
    codes = (
        n_array.astype(np.int64).ravel() * code_base
        + k_array.astype(np.int64).ravel()
    )
    order = np.argsort(codes, kind="stable")
    sorted_codes = codes[order]
    starts = np.r_[0, np.flatnonzero(np.diff(sorted_codes)) + 1]
    unique_codes = sorted_codes[starts]
    values: dict[tuple[float, str, int], tuple[float, float]] = {}
    for alpha_index, alpha_value in enumerate(alphas):
        normalized_alpha = round(float(alpha_value), 12)
        for method_index, raw_method in enumerate(method_names):
            method = METHOD_ALIASES.get(normalize_name(raw_method))
            if method is None:
                continue
            flattened = upper[:, alpha_index, method_index, :].ravel()
            sorted_values = flattened[order]
            minima = np.minimum.reduceat(sorted_values, starts)
            maxima = np.maximum.reduceat(sorted_values, starts)
            representatives = sorted_values[starts]
            for code, representative, minimum, maximum in zip(
                unique_codes, representatives, minima, maxima
            ):
                values[(normalized_alpha, method, int(code))] = (
                    float(representative),
                    float(maximum - minimum),
                )
    return {
        "values": values,
        "code_base": code_base,
        "alphas": [round(float(value), 12) for value in alphas],
        "methods": list(method_names),
        "unique_pair_count": len(unique_codes),
    }


def load_prior_endpoint_lookup(path: Path) -> dict[str, Any]:
    with np.load(path, allow_pickle=False) as archive:
        keys = set(archive.files)
        required = {"U_alpha", "method_names", "n_values", "alphas"}
        if not required.issubset(keys):
            raise KeyError(f"{path} lacks arrays {sorted(required - keys)}")
        upper = np.asarray(archive["U_alpha"], dtype=np.float64)
        methods = tuple(str(value) for value in archive["method_names"])
        n_values = np.asarray(archive["n_values"], dtype=np.int64)
        alphas = np.asarray(archive["alphas"], dtype=np.float64)
        lower = (
            np.asarray(archive["lower_accuracy_bound"], dtype=np.float64)
            if "lower_accuracy_bound" in keys
            else None
        )
        bca_reference_b = (
            int(np.asarray(archive["bca_reference_B"]).item())
            if "bca_reference_B" in keys
            else None
        )
        master_seed = (
            int(np.asarray(archive["master_seed"]).item())
            if "master_seed" in keys
            else None
        )
    if upper.ndim != 4:
        raise ValueError(f"Prior U_alpha must be 4-D, got {upper.shape}")
    if upper.shape[:3] != (len(n_values), len(alphas), len(methods)):
        raise ValueError("Prior endpoint lookup axes are inconsistent")
    complement_error = None
    if lower is not None:
        valid = np.isfinite(upper) & np.isfinite(lower)
        complement_error = float(
            np.max(np.abs(lower[valid] - (1.0 - upper[valid])))
        )
    return {
        "upper": upper,
        "methods": methods,
        "method_index": {
            METHOD_ALIASES.get(normalize_name(method), normalize_name(method)): index
            for index, method in enumerate(methods)
        },
        "n_index": {int(value): index for index, value in enumerate(n_values)},
        "alpha_index": {
            round(float(value), 12): index for index, value in enumerate(alphas)
        },
        "complement_error": complement_error,
        "bca_reference_B": bca_reference_b,
        "master_seed": master_seed,
    }


def resolve_column(columns: Sequence[str], candidates: Sequence[str]) -> str | None:
    normalized = {normalize_name(column): column for column in columns}
    for candidate in candidates:
        if normalize_name(candidate) in normalized:
            return normalized[normalize_name(candidate)]
    return None


def load_legacy_interval_values(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = list(reader.fieldnames or [])
        method_column = resolve_column(
            columns, ("method", "interval_method", "bound_method")
        )
        n_column = resolve_column(
            columns, ("n", "accepted_set_size_n", "accepted_n")
        )
        k_column = resolve_column(
            columns, ("k", "observed_errors_k", "errors_k")
        )
        alpha_column = resolve_column(columns, ("alpha", "miscoverage"))
        confidence_column = resolve_column(
            columns, ("confidence", "confidence_level")
        )
        upper_column = resolve_column(
            columns, ("upper_bound", "upper", "risk_upper")
        )
        status_column = resolve_column(columns, ("status", "diagnostic_status"))
        required = {
            "method": method_column,
            "n": n_column,
            "k": k_column,
            "upper": upper_column,
        }
        missing = [name for name, column in required.items() if column is None]
        if missing or (alpha_column is None and confidence_column is None):
            raise KeyError(
                f"{path} schema cannot resolve required fields; columns={columns}"
            )
        values: dict[tuple[float, str, int, int], tuple[float, str]] = {}
        duplicate_spread: dict[tuple[float, str, int, int], float] = {}
        for row in reader:
            method = METHOD_ALIASES.get(normalize_name(row[method_column]))
            if method is None:
                continue
            n = int(float(row[n_column]))
            k = int(float(row[k_column]))
            if alpha_column is not None and row.get(alpha_column, "") != "":
                alpha = round(float(row[alpha_column]), 12)
            else:
                alpha = round(1.0 - float(row[confidence_column]), 12)
            endpoint = float(row[upper_column])
            status = (
                str(row.get(status_column, ""))
                if status_column is not None
                else ""
            )
            key = (alpha, method, n, k)
            if key in values:
                duplicate_spread[key] = max(
                    duplicate_spread.get(key, 0.0),
                    abs(values[key][0] - endpoint),
                )
            else:
                values[key] = (endpoint, status)
    return {
        "values": values,
        "duplicate_spread": duplicate_spread,
        "columns": columns,
        "metric_family_columns": sorted(
            column
            for column in columns
            if any(normalize_name(column).startswith(prefix) for prefix in METRIC_PREFIXES)
        ),
    }


def comparable(
    reference: float, prior: float | None, tolerance: float = NUMERICAL_TOLERANCE
) -> tuple[str, str, str]:
    if prior is None or not math.isfinite(prior):
        return "", "", ""
    delta = prior - reference
    conforms = abs(delta) <= tolerance
    return (
        f"{prior:.17g}",
        f"{delta:.17g}",
        str(conforms),
    )


def write_conformance(
    path: Path,
    pair_n: np.ndarray,
    pair_k: np.ndarray,
    observed_pairs: set[tuple[int, int]],
    support_pairs: set[tuple[int, int]],
    alphas: np.ndarray,
    reference: dict[str, np.ndarray],
    paired_repository: dict[str, Any],
    prior_lookup: dict[str, Any],
    legacy: dict[str, Any],
    project_root: Path,
    paths: dict[str, Path],
) -> tuple[int, dict[str, Any]]:
    fieldnames = [
        "alpha",
        "method",
        "n",
        "k",
        "observed_in_paired_artifact",
        "required_for_exact_cell_support",
        "reference_upper_risk_bound",
        "reference_lower_accuracy_bound",
        "reference_raw_upper_risk_bound",
        "reference_endpoint_status",
        "bca_degenerate",
        "bca_degeneracy_reason",
        "bca_z0_continuity_corrected",
        "bca_acceleration",
        "bca_adjusted_probability",
        "paired_repository_endpoint",
        "paired_repository_delta",
        "paired_repository_conforms",
        "paired_repository_within_pair_spread",
        "prior_lookup_endpoint",
        "prior_lookup_delta",
        "prior_lookup_conforms",
        "legacy_interval_endpoint",
        "legacy_interval_delta",
        "legacy_interval_conforms",
        "legacy_interval_status",
        "has_discrepancy",
        "authoritative_resolution",
        "invalid_prior_artifacts",
    ]
    discrepancy_counts: Counter[str] = Counter()
    source_discrepancies: Counter[str] = Counter()
    unresolved = 0
    row_count = 0
    paired_values = paired_repository["values"]
    paired_base = int(paired_repository["code_base"])
    prior_upper = prior_lookup["upper"]
    legacy_values = legacy["values"]
    paired_rel = relative_path(paths["paired_fixed"], project_root)
    lookup_rel = relative_path(paths["prior_endpoint_lookup"], project_root)
    legacy_rel = relative_path(paths["legacy_interval_csv"], project_root)
    with atomic_target(path) as temporary:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for alpha_index, alpha_value in enumerate(alphas):
                alpha = round(float(alpha_value), 12)
                for pair_index, (n_value, k_value) in enumerate(zip(pair_n, pair_k)):
                    n = int(n_value)
                    k = int(k_value)
                    pair = (n, k)
                    for method_index, method in enumerate(METHODS):
                        reference_value = float(
                            reference["upper"][alpha_index, method_index, pair_index]
                        )
                        raw_reference = float(
                            reference["raw_upper"][
                                alpha_index, method_index, pair_index
                            ]
                        )
                        degenerate = bool(
                            method == "bootstrap_bca"
                            and reference["bca_degenerate"][alpha_index, pair_index]
                        )
                        reason_code = (
                            int(
                                reference["bca_reason_code"][
                                    alpha_index, pair_index
                                ]
                            )
                            if method == "bootstrap_bca"
                            else 0
                        )
                        paired_key = (
                            alpha,
                            method,
                            n * paired_base + k,
                        )
                        paired_item = paired_values.get(paired_key)
                        paired_value = paired_item[0] if paired_item is not None else None
                        paired_spread = paired_item[1] if paired_item is not None else None
                        paired_text, paired_delta, paired_conforms = comparable(
                            reference_value, paired_value
                        )
                        prior_value: float | None = None
                        if (
                            n in prior_lookup["n_index"]
                            and alpha in prior_lookup["alpha_index"]
                            and method in prior_lookup["method_index"]
                            and k < prior_upper.shape[3]
                        ):
                            candidate = float(
                                prior_upper[
                                    prior_lookup["n_index"][n],
                                    prior_lookup["alpha_index"][alpha],
                                    prior_lookup["method_index"][method],
                                    k,
                                ]
                            )
                            if math.isfinite(candidate):
                                prior_value = candidate
                        prior_text, prior_delta, prior_conforms = comparable(
                            reference_value, prior_value
                        )
                        legacy_item = legacy_values.get((alpha, method, n, k))
                        legacy_value = (
                            legacy_item[0] if legacy_item is not None else None
                        )
                        legacy_status = (
                            legacy_item[1] if legacy_item is not None else ""
                        )
                        legacy_text, legacy_delta, legacy_conforms = comparable(
                            reference_value, legacy_value
                        )
                        mismatched_paths: list[str] = []
                        for conforms, source_name, source_path in (
                            (paired_conforms, "paired_repository", paired_rel),
                            (prior_conforms, "prior_lookup", lookup_rel),
                            (legacy_conforms, "legacy_interval", legacy_rel),
                        ):
                            if conforms == "False":
                                mismatched_paths.append(source_path)
                                source_discrepancies[source_name] += 1
                        discrepancy = bool(mismatched_paths)
                        if discrepancy:
                            discrepancy_counts[method] += 1
                            resolution = (
                                "reference_manuscript_equation_authoritative;"
                                "listed_prior_artifacts_invalid_for_this_endpoint"
                            )
                        elif paired_item is None and prior_value is None and legacy_item is None:
                            resolution = "reference_emitted;no_prior_endpoint_available"
                        else:
                            resolution = "conforms_to_reference"
                        if (
                            discrepancy
                            and method in {"bootstrap_bca", "smoothed_percentile"}
                            and not mismatched_paths
                        ):
                            unresolved += 1
                        row = {
                            "alpha": f"{alpha:.12g}",
                            "method": method,
                            "n": n,
                            "k": k,
                            "observed_in_paired_artifact": pair in observed_pairs,
                            "required_for_exact_cell_support": pair in support_pairs,
                            "reference_upper_risk_bound": f"{reference_value:.17g}",
                            "reference_lower_accuracy_bound": f"{1.0-reference_value:.17g}",
                            "reference_raw_upper_risk_bound": (
                                f"{raw_reference:.17g}"
                                if math.isfinite(raw_reference)
                                else ""
                            ),
                            "reference_endpoint_status": (
                                "degenerate_exposed_conservative_endpoint"
                                if degenerate
                                else "defined"
                            ),
                            "bca_degenerate": degenerate,
                            "bca_degeneracy_reason": bca_reason_text(reason_code),
                            "bca_z0_continuity_corrected": (
                                f"{reference['bca_z0'][alpha_index,pair_index]:.17g}"
                                if method == "bootstrap_bca"
                                else ""
                            ),
                            "bca_acceleration": (
                                f"{reference['bca_acceleration'][alpha_index,pair_index]:.17g}"
                                if method == "bootstrap_bca"
                                and math.isfinite(
                                    float(
                                        reference["bca_acceleration"][
                                            alpha_index, pair_index
                                        ]
                                    )
                                )
                                else ""
                            ),
                            "bca_adjusted_probability": (
                                f"{reference['bca_adjusted_probability'][alpha_index,pair_index]:.17g}"
                                if method == "bootstrap_bca"
                                and math.isfinite(
                                    float(
                                        reference["bca_adjusted_probability"][
                                            alpha_index, pair_index
                                        ]
                                    )
                                )
                                else ""
                            ),
                            "paired_repository_endpoint": paired_text,
                            "paired_repository_delta": paired_delta,
                            "paired_repository_conforms": paired_conforms,
                            "paired_repository_within_pair_spread": (
                                f"{paired_spread:.17g}"
                                if paired_spread is not None
                                else ""
                            ),
                            "prior_lookup_endpoint": prior_text,
                            "prior_lookup_delta": prior_delta,
                            "prior_lookup_conforms": prior_conforms,
                            "legacy_interval_endpoint": legacy_text,
                            "legacy_interval_delta": legacy_delta,
                            "legacy_interval_conforms": legacy_conforms,
                            "legacy_interval_status": legacy_status,
                            "has_discrepancy": discrepancy,
                            "authoritative_resolution": resolution,
                            "invalid_prior_artifacts": ";".join(
                                sorted(set(mismatched_paths))
                            ),
                        }
                        writer.writerow(row)
                        row_count += 1
            handle.flush()
            os.fsync(handle.fileno())
    expected = len(alphas) * len(pair_n) * len(METHODS)
    if row_count != expected:
        raise AssertionError(
            f"Conformance output has {row_count} rows, expected {expected}"
        )
    if unresolved:
        raise AssertionError(
            f"{unresolved} BCa/smoothed discrepancies lack an explicit resolution"
        )
    return row_count, {
        "discrepancies_by_method": dict(sorted(discrepancy_counts.items())),
        "discrepancies_by_source": dict(sorted(source_discrepancies.items())),
        "unresolved_bca_or_smoothed_discrepancies": unresolved,
    }


def clopper_pearson_mc_interval(
    successes: int,
    trials: int,
    family_size: int,
    familywise_error: float = FAMILYWISE_ERROR,
) -> tuple[float, float]:
    if trials < 0 or successes < 0 or successes > trials:
        raise ValueError(
            f"Invalid binomial count successes={successes}, trials={trials}"
        )
    if family_size < 1:
        raise ValueError("family_size must be positive")
    if trials == 0:
        return 0.0, 1.0
    local_two_sided_error = familywise_error / family_size
    tail = local_two_sided_error / 2.0
    lower = (
        0.0
        if successes == 0
        else beta_ppf(tail, successes, trials - successes + 1)
    )
    upper = (
        1.0
        if successes == trials
        else beta_ppf(
            1.0 - tail, successes + 1, trials - successes
        )
    )
    return lower, upper


def pair_index_lookup(
    pair_n: np.ndarray, pair_k: np.ndarray
) -> tuple[np.ndarray, int]:
    maximum_n = int(np.max(pair_n))
    base = maximum_n + 1
    lookup = np.full((maximum_n + 1) * base, -1, dtype=np.int32)
    codes = pair_n.astype(np.int64) * base + pair_k.astype(np.int64)
    lookup[codes] = np.arange(len(pair_n), dtype=np.int32)
    return lookup, base


def outer_draw_fingerprint(
    cells: list[dict[str, Any]], repetitions: int
) -> str:
    return stable_json_hash(
        {
            "schema": "fixed_risk_outer_draws_v2",
            "repetitions": repetitions,
            "cells": [
                {
                    "configuration_id": cell["configuration_id"],
                    "n": cell["calibration_size"],
                    "p": cell["true_risk"],
                    "seed_components": cell["seed_components"],
                }
                for cell in cells
            ],
        }
    )


def load_prior_recomputed(
    path: Path,
    cells: list[dict[str, Any]],
    repetitions: int,
    draw_fingerprint: str,
) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        with np.load(path, allow_pickle=False) as archive:
            required = {
                "draw_fingerprint",
                "configuration_ids",
                "method_names",
                "outer_repetitions",
                "k_draws",
                "coverage_indicators_packed",
                "method_endpoint_hashes",
            }
            if not required.issubset(set(archive.files)):
                return None
            if str(archive["draw_fingerprint"].item()) != draw_fingerprint:
                return None
            if int(archive["outer_repetitions"].item()) != repetitions:
                return None
            identifiers = tuple(str(value) for value in archive["configuration_ids"])
            if identifiers != tuple(cell["configuration_id"] for cell in cells):
                return None
            if tuple(str(value) for value in archive["method_names"]) != METHODS:
                return None
            draws = np.asarray(archive["k_draws"]).copy()
            packed = np.asarray(archive["coverage_indicators_packed"]).copy()
            hashes = tuple(str(value) for value in archive["method_endpoint_hashes"])
        if draws.shape != (len(cells), repetitions):
            return None
        expected_bytes = (repetitions + 7) // 8
        if packed.shape != (len(cells), len(METHODS), expected_bytes):
            return None
        return {
            "k_draws": draws,
            "coverage_indicators_packed": packed,
            "method_endpoint_hashes": hashes,
        }
    except (OSError, ValueError, KeyError):
        return None


def generate_or_reuse_simulation(
    output_path: Path,
    cells: list[dict[str, Any]],
    repetitions: int,
    reference: dict[str, np.ndarray],
    pair_n: np.ndarray,
    pair_k: np.ndarray,
    alphas: np.ndarray,
    spec_fingerprint: str,
) -> dict[str, Any]:
    draw_fingerprint = outer_draw_fingerprint(cells, repetitions)
    prior = load_prior_recomputed(
        output_path, cells, repetitions, draw_fingerprint
    )
    if prior is None:
        k_draws = np.empty((len(cells), repetitions), dtype=np.uint16)
        for cell_index, cell in enumerate(cells):
            rng = np.random.default_rng(
                np.random.SeedSequence(cell["seed_components"])
            )
            k_draws[cell_index] = rng.binomial(
                int(cell["calibration_size"]),
                float(cell["true_risk"]),
                size=repetitions,
            )
        prior_packed = None
        prior_hashes: tuple[str, ...] = ()
        draw_action = "generated"
    else:
        k_draws = prior["k_draws"]
        prior_packed = prior["coverage_indicators_packed"]
        prior_hashes = prior["method_endpoint_hashes"]
        draw_action = "reused"
    method_hashes = tuple(
        array_hash(
            reference["upper"][:, method_index, :],
            extra=f"{SPEC_VERSION}|{method}",
        )
        for method_index, method in enumerate(METHODS)
    )
    pair_lookup, code_base = pair_index_lookup(pair_n, pair_k)
    alpha_lookup = {
        round(float(value), 12): index for index, value in enumerate(alphas)
    }
    packed_length = (repetitions + 7) // 8
    packed = np.empty(
        (len(cells), len(METHODS), packed_length), dtype=np.uint8
    )
    method_actions: dict[str, str] = {}
    for method_index, method in enumerate(METHODS):
        can_reuse = (
            prior_packed is not None
            and len(prior_hashes) == len(METHODS)
            and prior_hashes[method_index] == method_hashes[method_index]
        )
        if can_reuse:
            packed[:, method_index, :] = prior_packed[:, method_index, :]
            method_actions[method] = "reused"
            continue
        for cell_index, cell in enumerate(cells):
            n = int(cell["calibration_size"])
            alpha_index = alpha_lookup[round(float(cell["alpha"]), 12)]
            codes = (
                n * code_base
                + k_draws[cell_index].astype(np.int64, copy=False)
            )
            indices = pair_lookup[codes]
            if np.any(indices < 0):
                raise AssertionError("A simulated (n,k) pair has no reference endpoint")
            endpoints = reference["upper"][
                alpha_index, method_index, indices
            ]
            indicators = endpoints >= float(cell["true_risk"])
            packed[cell_index, method_index] = np.packbits(indicators)
        method_actions[method] = "recomputed"
    boundary_packed = np.empty((len(cells), packed_length), dtype=np.uint8)
    bca_degenerate_packed = np.empty_like(boundary_packed)
    for cell_index, cell in enumerate(cells):
        n = int(cell["calibration_size"])
        alpha_index = alpha_lookup[round(float(cell["alpha"]), 12)]
        draws = k_draws[cell_index]
        boundary_packed[cell_index] = np.packbits(
            (draws == 0) | (draws == n)
        )
        indices = pair_lookup[
            n * code_base + draws.astype(np.int64, copy=False)
        ]
        bca_degenerate_packed[cell_index] = np.packbits(
            reference["bca_degenerate"][alpha_index, indices]
        )
    return {
        "k_draws": k_draws,
        "coverage_indicators_packed": packed,
        "boundary_indicators_packed": boundary_packed,
        "bca_degenerate_indicators_packed": bca_degenerate_packed,
        "method_endpoint_hashes": method_hashes,
        "draw_fingerprint": draw_fingerprint,
        "spec_fingerprint": spec_fingerprint,
        "draw_action": draw_action,
        "method_actions": method_actions,
    }


def unpack_packed(values: np.ndarray, count: int) -> np.ndarray:
    return np.unpackbits(np.asarray(values, dtype=np.uint8), count=count).astype(
        bool, copy=False
    )


def compute_cell_outputs(
    cells: list[dict[str, Any]],
    repetitions: int,
    simulation: dict[str, Any],
    reference: dict[str, np.ndarray],
    pair_n: np.ndarray,
    pair_k: np.ndarray,
    alphas: np.ndarray,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, np.ndarray]]:
    pair_lookup, code_base = pair_index_lookup(pair_n, pair_k)
    alpha_lookup = {
        round(float(value), 12): index for index, value in enumerate(alphas)
    }
    cell_rows: list[dict[str, Any]] = []
    strata_rows: list[dict[str, Any]] = []
    exact_coverage = np.zeros((len(cells), len(METHODS)), dtype=np.float64)
    coverage_count = np.zeros((len(cells), len(METHODS)), dtype=np.int64)
    interval_lower = np.zeros_like(exact_coverage)
    interval_upper = np.zeros_like(exact_coverage)
    exact_boundary_probability = np.zeros(len(cells), dtype=np.float64)
    exact_bca_degenerate_probability = np.zeros(len(cells), dtype=np.float64)
    for cell_index, cell in enumerate(cells):
        n = int(cell["calibration_size"])
        p = float(cell["true_risk"])
        alpha = round(float(cell["alpha"]), 12)
        alpha_index = alpha_lookup[alpha]
        support_k = np.arange(n + 1, dtype=np.int64)
        support_indices = pair_lookup[n * code_base + support_k]
        if np.any(support_indices < 0):
            raise AssertionError(f"Missing exact support endpoints for n={n}")
        probabilities = binomial_pmf(n, p)
        boundary_mask = (support_k == 0) | (support_k == n)
        boundary_probability = float(probabilities[boundary_mask].sum())
        exact_boundary_probability[cell_index] = boundary_probability
        bca_degenerate_mask = reference["bca_degenerate"][
            alpha_index, support_indices
        ]
        exact_bca_degenerate_probability[cell_index] = float(
            probabilities[bca_degenerate_mask].sum()
        )
        draw_boundary = unpack_packed(
            simulation["boundary_indicators_packed"][cell_index], repetitions
        )
        draw_bca_degenerate = unpack_packed(
            simulation["bca_degenerate_indicators_packed"][cell_index],
            repetitions,
        )
        for method_index, method in enumerate(METHODS):
            support_endpoints = reference["upper"][
                alpha_index, method_index, support_indices
            ]
            support_covered = support_endpoints >= p
            exact_value = float(probabilities[support_covered].sum())
            indicators = unpack_packed(
                simulation["coverage_indicators_packed"][
                    cell_index, method_index
                ],
                repetitions,
            )
            successes = int(indicators.sum())
            estimate = successes / repetitions
            ci_lower, ci_upper = clopper_pearson_mc_interval(
                successes, repetitions, family_size=len(cells)
            )
            exact_coverage[cell_index, method_index] = exact_value
            coverage_count[cell_index, method_index] = successes
            interval_lower[cell_index, method_index] = ci_lower
            interval_upper[cell_index, method_index] = ci_upper
            miscoverage = 1.0 - estimate
            exact_miscoverage = 1.0 - exact_value
            miscoverage_lower = 1.0 - ci_upper
            miscoverage_upper = 1.0 - ci_lower
            endpoint_degenerate_probability = (
                exact_bca_degenerate_probability[cell_index]
                if method == "bootstrap_bca"
                else 0.0
            )
            endpoint_degenerate_count = (
                int(draw_bca_degenerate.sum())
                if method == "bootstrap_bca"
                else 0
            )
            cell_rows.append(
                {
                    "configuration_id": cell["configuration_id"],
                    "scenario": cell["scenario"],
                    "calibration_size_n": n,
                    "true_error_risk_p": p,
                    "risk_target": cell["risk_target"],
                    "alpha": alpha,
                    "nominal_coverage": 1.0 - alpha,
                    "method": method,
                    "outer_replications": repetitions,
                    "stream_id": cell["stream_id"],
                    "coverage_estimate": estimate,
                    "coverage_simultaneous_95_ci_lower": ci_lower,
                    "coverage_simultaneous_95_ci_upper": ci_upper,
                    "coverage_interval_method": (
                        "two_sided_clopper_pearson_bonferroni_"
                        "over_36_cells_within_method"
                    ),
                    "exact_binomial_coverage": exact_value,
                    "coverage_mc_minus_exact": estimate - exact_value,
                    "miscoverage_estimate": miscoverage,
                    "miscoverage_simultaneous_95_ci_lower": miscoverage_lower,
                    "miscoverage_simultaneous_95_ci_upper": miscoverage_upper,
                    "exact_binomial_miscoverage": exact_miscoverage,
                    "excess_miscoverage_estimate": max(
                        0.0, miscoverage - alpha
                    ),
                    "excess_miscoverage_simultaneous_95_ci_lower": max(
                        0.0, miscoverage_lower - alpha
                    ),
                    "excess_miscoverage_simultaneous_95_ci_upper": max(
                        0.0, miscoverage_upper - alpha
                    ),
                    "exact_excess_miscoverage": max(
                        0.0, exact_miscoverage - alpha
                    ),
                    "boundary_probability_exact": boundary_probability,
                    "boundary_draw_count": int(draw_boundary.sum()),
                    "degenerate_endpoint_probability_exact": endpoint_degenerate_probability,
                    "degenerate_endpoint_draw_count": endpoint_degenerate_count,
                    "reference_endpoint_source": SPEC_VERSION,
                }
            )
            for stratum, stratum_support, stratum_draws in (
                ("boundary_k_eq_0_or_n", boundary_mask, draw_boundary),
                ("interior_0_lt_k_lt_n", ~boundary_mask, ~draw_boundary),
            ):
                stratum_probability = float(
                    probabilities[stratum_support].sum()
                )
                joint_coverage = float(
                    probabilities[stratum_support & support_covered].sum()
                )
                exact_conditional = (
                    joint_coverage / stratum_probability
                    if stratum_probability > 0.0
                    else 1.0
                )
                stratum_trials = int(stratum_draws.sum())
                stratum_successes = int((indicators & stratum_draws).sum())
                if stratum_trials:
                    stratum_estimate = stratum_successes / stratum_trials
                    estimate_status = "monte_carlo"
                else:
                    stratum_estimate = exact_conditional
                    estimate_status = (
                        "no_monte_carlo_stratum_draws_exact_estimate_"
                        "with_uninformative_mc_interval"
                    )
                stratum_lower, stratum_upper = clopper_pearson_mc_interval(
                    stratum_successes,
                    stratum_trials,
                    family_size=len(cells) * 2,
                )
                strata_rows.append(
                    {
                        "configuration_id": cell["configuration_id"],
                        "scenario": cell["scenario"],
                        "calibration_size_n": n,
                        "true_error_risk_p": p,
                        "alpha": alpha,
                        "method": method,
                        "stratum": stratum,
                        "stratum_probability_exact": stratum_probability,
                        "exact_joint_coverage_probability": joint_coverage,
                        "exact_conditional_coverage": exact_conditional,
                        "exact_joint_miscoverage_probability": (
                            stratum_probability - joint_coverage
                        ),
                        "outer_stratum_draw_count": stratum_trials,
                        "outer_stratum_covered_count": stratum_successes,
                        "conditional_coverage_estimate": stratum_estimate,
                        "conditional_coverage_simultaneous_95_ci_lower": stratum_lower,
                        "conditional_coverage_simultaneous_95_ci_upper": stratum_upper,
                        "estimate_status": estimate_status,
                    }
                )
        safe_print(
            f"[coverage] completed cell {cell_index + 1}/{len(cells)} "
            f"{cell['configuration_id']}"
        )
    if len(cell_rows) != 7 * 36:
        raise AssertionError(
            f"Expected 252 cell rows, produced {len(cell_rows)}"
        )
    if len(strata_rows) != 7 * 36 * 2:
        raise AssertionError(
            f"Expected 504 stratum rows, produced {len(strata_rows)}"
        )
    return cell_rows, strata_rows, {
        "exact_coverage": exact_coverage,
        "coverage_count": coverage_count,
        "interval_lower": interval_lower,
        "interval_upper": interval_upper,
        "exact_boundary_probability": exact_boundary_probability,
        "exact_bca_degenerate_probability": exact_bca_degenerate_probability,
    }


def make_worst_cells(
    cell_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    methods: dict[str, Any] = {}
    for method in METHODS:
        rows = [row for row in cell_rows if row["method"] == method]
        if len(rows) != 36:
            raise AssertionError(f"{method} has {len(rows)} cells instead of 36")
        maximum = max(float(row["exact_excess_miscoverage"]) for row in rows)
        tolerance = max(1e-14, abs(maximum) * 1e-12)
        attaining = [
            {
                "configuration_id": row["configuration_id"],
                "scenario": row["scenario"],
                "calibration_size_n": row["calibration_size_n"],
                "true_error_risk_p": row["true_error_risk_p"],
                "alpha": row["alpha"],
                "exact_binomial_coverage": row["exact_binomial_coverage"],
                "exact_excess_miscoverage": row["exact_excess_miscoverage"],
                "coverage_estimate": row["coverage_estimate"],
                "coverage_simultaneous_95_ci_lower": row[
                    "coverage_simultaneous_95_ci_lower"
                ],
                "coverage_simultaneous_95_ci_upper": row[
                    "coverage_simultaneous_95_ci_upper"
                ],
            }
            for row in rows
            if abs(float(row["exact_excess_miscoverage"]) - maximum)
            <= tolerance
        ]
        methods[method] = {
            "maximum_exact_excess_miscoverage": maximum,
            "attaining_configuration_count": len(attaining),
            "attaining_configurations": attaining,
        }
    return {
        "schema_version": "fixed_risk_worst_cells_v2",
        "generated_at": utc_now(),
        "criterion": (
            "Maximum exact Binomial excess miscoverage over the 36 preserved "
            "manifest cells; all ties within max(1e-14,|maximum|*1e-12) retained."
        ),
        "methods": methods,
    }


def complement_tests(reference: dict[str, np.ndarray]) -> dict[str, Any]:
    upper = reference["upper"]
    lower_accuracy = 1.0 - upper
    reconstructed = 1.0 - lower_accuracy
    maximum_error = float(np.max(np.abs(reconstructed - upper)))
    probabilities = np.asarray(
        [0.0, 1e-8, 0.01, 0.05, 0.1, 0.5, 1.0], dtype=np.float64
    )
    endpoint_sample = upper.ravel()[:: max(1, upper.size // 1000)]
    event_checks = 0
    for endpoint in endpoint_sample:
        for risk in probabilities:
            comparison_tolerance = 16.0 * np.finfo(np.float64).eps
            risk_event = (risk - endpoint) <= comparison_tolerance
            accuracy_event = (
                (1.0 - endpoint) - (1.0 - risk)
            ) <= comparison_tolerance
            if bool(risk_event) != bool(accuracy_event):
                raise AssertionError("Risk/accuracy complement event mismatch")
            event_checks += 1
    passed = maximum_error <= 2e-15
    if not passed:
        raise AssertionError(
            f"Endpoint complementation failed with error {maximum_error}"
        )
    return {
        "passed": passed,
        "maximum_round_trip_absolute_error": maximum_error,
        "coverage_event_equivalence_checks": event_checks,
        "risk_coverage_event": "p <= U_alpha(k,n)",
        "accuracy_coverage_event": "1-p >= 1-U_alpha(k,n)",
    }


def build_canonical_spec(
    manifest: dict[str, Any],
    spec_fingerprint: str,
    complement: dict[str, Any],
    source_records: list[dict[str, Any]],
    runtime: dict[str, Any],
) -> dict[str, Any]:
    source_hashes = {
        record["path"]: record["sha256"]
        for record in source_records
        if record["role"] in {
            "authoritative_manuscript",
            "configuration_manifest",
            "repository_implementation",
        }
    }
    return {
        "schema_version": SPEC_VERSION,
        "specification_fingerprint": spec_fingerprint,
        "generated_at": utc_now(),
        "authority_policy": (
            "The equations in manuscript Method equations "
            "eq:classical-bounds, eq:conditional-bootstrap, "
            "eq:ordinary-bootstrap-bounds, eq:bca-bound, and "
            "eq:smoothed-percentile are authoritative over cached outputs."
        ),
        "source_hashes": source_hashes,
        "inferential_target": {
            "parameter": (
                "Population accepted-set error risk p for a threshold fixed "
                "independently of the calibration errors."
            ),
            "canonical_endpoint": "one-sided upper error-risk bound U_alpha(k,n)",
            "coverage_event": "p <= U_alpha(K,n), K~Binomial(n,p)",
            "nominal_coverage": "1-alpha",
            "lower_accuracy_bound": (
                "L_accuracy(k,n)=1-U_alpha(k,n), derived only by complementation"
            ),
            "endpoint_direction": "larger U is more conservative for error risk",
        },
        "registry": {
            "method_count": len(METHODS),
            "method_order": list(METHODS),
        },
        "common_conventions": {
            "score_direction": "larger score means more confident",
            "acceptance_tie_rule": manifest["threshold_tie_rule"],
            "candidate_tie_rule": manifest["candidate_tie_break"],
            "coverage_endpoint_tie_rule": "inclusive: p <= U",
            "discrete_quantile": (
                "Q_q(Z)=inf{x:Pr(Z<=x)>=q}; no interpolation"
            ),
            "finite_resample_quantile": (
                "nearest-rank order statistic ceil(qB), ranks clamped to 1..B"
            ),
            "bca_bias_tie_rule": (
                "strict: bootstrap estimates equal to p_hat are not counted below"
            ),
            "clipping": "All operational risk endpoints are clipped to [0,1].",
            "transformation": (
                "Accuracy bounds are never independently estimated; use 1-U."
            ),
            "finite_threshold_empty_sample": (
                "For n=0,k=0, U=1 because an empty finite-threshold calibration "
                "subset contains no risk information."
            ),
            "abstain_all_sentinel": (
                "The designated abstain-all action is distinct from n=0 and has "
                "risk and bound zero; it is not a fixed-risk audit cell."
            ),
        },
        "methods": {
            "wilson": {
                "equation": (
                    "(p_hat+z^2/(2n)+z*sqrt(p_hat(1-p_hat)/n+"
                    "z^2/(4n^2)))/(1+z^2/n), z=Phi^-1(1-alpha)"
                ),
                "endpoint": "upper error-risk endpoint",
                "boundary": "formula retained; k=n evaluates to 1",
                "finite_sample_guarantee_asserted": False,
            },
            "jeffreys": {
                "equation": (
                    "BetaPPF(1-alpha;k+1/2,n-k+1/2) for k<n; 1 for k=n"
                ),
                "endpoint": "modified one-sided Jeffreys posterior endpoint",
                "boundary": "manuscript endpoint adjustment U(n,n)=1",
                "finite_sample_guarantee_asserted": False,
            },
            "clopper_pearson": {
                "equation": (
                    "BetaPPF(1-alpha;k+1,n-k) for k<n; 1 for k=n"
                ),
                "endpoint": "exact one-sided frequentist upper bound",
                "boundary": "U(n,n)=1",
                "finite_sample_guarantee_asserted": True,
            },
            "bootstrap_percentile": {
                "equation": (
                    "K_star~Binomial(n,k/n); U=Q_(1-alpha)(K_star/n)"
                ),
                "quantile": "exact conditional discrete quantile",
                "boundary": "k=0 gives U=0; k=n gives U=1",
                "finite_sample_guarantee_asserted": False,
            },
            "bootstrap_basic": {
                "equation": (
                    "K_star~Binomial(n,k/n); "
                    "U=clip(2k/n-Q_alpha(K_star/n),0,1)"
                ),
                "quantile": "exact conditional discrete quantile",
                "boundary": "k=0 gives U=0; k=n gives U=1",
                "finite_sample_guarantee_asserted": False,
            },
            "bootstrap_bca": {
                "equations": {
                    "resampling": (
                        "B=10000 draws K_star~Binomial(n,k/n), "
                        "theta_star=K_star/n"
                    ),
                    "bias_correction": (
                        "z0=Phi^-1((#{theta_star<k/n}+1/2)/(B+1))"
                    ),
                    "acceleration": (
                        "a=sum_i(theta_dot-theta_(i))^3/"
                        "[6{sum_i(theta_dot-theta_(i))^2}^{3/2}]"
                    ),
                    "adjusted_probability": (
                        "gamma=Phi[z0+(z0+z_(1-alpha))/"
                        "{1-a(z0+z_(1-alpha))}]"
                    ),
                    "endpoint": "U=nearest_rank_Q_gamma(theta_star)",
                },
                "master_seed": manifest["master_seed"],
                "stream_components": [
                    manifest["master_seed"],
                    1001,
                    "n",
                    "k",
                    BCA_RESAMPLES,
                ],
                "stream_reuse": (
                    "The same (n,k)-indexed bootstrap draws are used for every "
                    "alpha and population-risk value."
                ),
                "continuity_correction": (
                    "Add 1/2 to the strict-less count and divide by B+1."
                ),
                "degeneracy_policy": (
                    "A one-point bootstrap law, a zero jackknife denominator, "
                    "a singular transformation, or a nonfinite transformation "
                    "sets raw_U to missing, records a reason flag, and uses the "
                    "manuscript-declared conservative operational endpoint U=1. "
                    "No other interval is substituted."
                ),
                "finite_sample_guarantee_asserted": False,
                "stochastic_endpoint": True,
            },
            "smoothed_percentile": {
                "equations": {
                    "smoothing": "p_tilde=(k+1/2)/(n+1)",
                    "resampling": "K_sm_star~Binomial(n,p_tilde)",
                    "endpoint": "U=Q_(1-alpha)(K_sm_star/n)",
                },
                "smoothing_parameters": {
                    "success_pseudocount": 0.5,
                    "failure_pseudocount": 0.5,
                },
                "quantile": "exact conditional discrete quantile",
                "not_equivalent_to": [
                    "Beta posterior quantile",
                    "beta-binomial posterior-predictive quantile",
                ],
                "finite_sample_guarantee_asserted": False,
            },
        },
        "fixed_risk_manifest": manifest,
        "outer_monte_carlo": {
            "replications_per_cell": MIN_OUTER_REPLICATIONS,
            "common_random_numbers_across_methods": True,
            "interval": (
                "Two-sided Clopper-Pearson with Bonferroni local error "
                "0.05/36 within each method; exact Binomial coverage is also reported."
            ),
        },
        "complement_tests": complement,
        "runtime": runtime,
    }


def collect_artifact_records(
    paths: dict[str, Path],
    project_root: Path,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    authoritative = {
        paths["manuscript_method"],
        paths["manuscript_experiments"],
        paths["round_plan"],
    }
    configuration = {
        paths["protocol"],
        paths["paired_fixed"],
    }
    implementations = {
        paths["reference_implementation"],
        paths["prior_task_1"] / "run.py",
        paths["prior_task_2"] / "run.py",
        paths["legacy_method_source"],
    }
    candidates: set[Path] = set(authoritative | configuration | implementations)
    prior_output_directories = [
        paths["prior_task_1"],
        paths["prior_task_2"],
        paths["prior_task_3"],
        paths["exp_directory"] / "task_02",
        paths["exp_directory"] / "task_03",
        paths["exp_directory"] / "task_06",
    ]
    accepted_suffixes = {
        ".py",
        ".json",
        ".csv",
        ".gz",
        ".npz",
        ".npy",
        ".parquet",
        ".pkl",
        ".png",
        ".pdf",
        ".tex",
        ".md",
    }
    for directory in prior_output_directories:
        if not directory.is_dir():
            continue
        for candidate in directory.iterdir():
            if (
                candidate.is_file()
                and candidate.suffix.lower() in accepted_suffixes
                and candidate.name
                not in {
                    "status.json",
                    ".ara_codex_status.json",
                    "stdout.txt",
                    "stderr.txt",
                }
            ):
                candidates.add(candidate)
    paper_pdf = project_root / "writing/paper/main.pdf"
    if paper_pdf.exists():
        candidates.add(paper_pdf)
    records: list[dict[str, Any]] = []
    by_path: dict[str, dict[str, Any]] = {}
    for index, path in enumerate(sorted(candidates, key=lambda item: str(item))):
        if path in authoritative:
            role = "authoritative_manuscript"
        elif path in configuration:
            role = "configuration_manifest"
        elif path in implementations:
            role = "repository_implementation"
        else:
            role = "prior_output"
        record = inspect_artifact(path, project_root, role)
        records.append(record)
        by_path[record["path"]] = record
        if index == 0 or index + 1 == len(candidates) or (index + 1) % 10 == 0:
            safe_print(
                f"[artifacts] hashed/inspected {index + 1}/{len(candidates)}"
            )
    return records, by_path


def invalidated_output_reason(path: Path, paths: dict[str, Path]) -> tuple[bool, list[str], str]:
    name = path.name
    parent = path.parent
    if parent == paths["prior_task_1"] and name != "run.py":
        return (
            True,
            ["jeffreys", "bootstrap_bca"],
            "prior fixed-risk artifact used a conflicting Jeffreys k=n convention "
            "and/or BCa B/seed/bias-correction specification",
        )
    if parent == paths["prior_task_2"] and name not in {
        "run.py",
        "synthetic_probability_tables.csv",
    }:
        return (
            True,
            ["jeffreys", "bootstrap_bca"],
            "downstream artifact consumed the invalid prior endpoint lookup",
        )
    if parent == paths["prior_task_3"] and name != "run.py":
        return (
            True,
            ["jeffreys", "bootstrap_bca"],
            "derived table, figure, or claim consumed invalid fixed-risk evidence",
        )
    legacy_task_2 = paths["exp_directory"] / "task_02"
    if parent == legacy_task_2 and name != "run.py":
        return (
            True,
            ["bootstrap_bca", "smoothed_percentile"],
            "legacy BCa hid boundary degeneracy and legacy smoothed label denoted "
            "a Beta posterior rather than the manuscript plug-in Binomial law",
        )
    if parent in {
        paths["exp_directory"] / "task_03",
        paths["exp_directory"] / "task_06",
    } and name != "run.py":
        return (
            True,
            ["bootstrap_bca", "smoothed_percentile"],
            "legacy downstream result used conflicting bootstrap implementations",
        )
    if path == paths["manuscript_method"].parents[1] / "main.pdf":
        return (
            True,
            ["jeffreys", "bootstrap_bca", "smoothed_percentile"],
            "compiled manuscript predates the repaired complete seven-method audit",
        )
    return False, [], ""


def build_invalidation_manifest(
    records: list[dict[str, Any]],
    paths: dict[str, Path],
    project_root: Path,
    conformance_summary: dict[str, Any],
    replacement_paths: Sequence[Path],
) -> dict[str, Any]:
    invalidated: list[dict[str, Any]] = []
    retained_sources: list[dict[str, Any]] = []
    record_lookup = {record["path"]: record for record in records}
    for record in records:
        absolute = project_root / record["path"]
        invalid, methods, reason = invalidated_output_reason(absolute, paths)
        if invalid:
            invalidated.append(
                {
                    "path": record["path"],
                    "sha256": record["sha256"],
                    "size_bytes": record["size_bytes"],
                    "status": "invalid",
                    "affected_methods": methods,
                    "reason": reason,
                    "action": "replace; file retained read-only for provenance",
                }
            )
        elif record["role"] != "prior_output":
            retained_sources.append(
                {
                    "path": record["path"],
                    "sha256": record["sha256"],
                    "role": record["role"],
                }
            )
    replacements: list[dict[str, Any]] = []
    for path in replacement_paths:
        if path.exists():
            replacements.append(
                {
                    "path": path.name,
                    "sha256": sha256_file(path),
                    "size_bytes": path.stat().st_size,
                }
            )
    return {
        "schema_version": "artifact_invalidation_manifest_v2",
        "generated_at": utc_now(),
        "policy": (
            "No prior file is deleted or overwritten. Outputs whose endpoint "
            "definitions conflict with the authoritative manuscript equations, "
            "or that depend on such outputs, are explicitly invalidated."
        ),
        "run_manifest_isolation": {
            "configuration_source": relative_path(paths["protocol"], project_root),
            "selected_prior_run": paths["prior_task_1"].name.rsplit("_task_", 1)[0],
            "other_revision_run_manifests_mixed": False,
        },
        "inspected_artifact_count": len(records),
        "inspected_artifacts": records,
        "retained_authoritative_sources": retained_sources,
        "invalidated_output_count": len(invalidated),
        "outputs_to_replace": invalidated,
        "conformance_discrepancies": conformance_summary,
        "replacement_outputs": replacements,
        "record_hash_coverage_complete": all(
            record["path"] in record_lookup and len(record["sha256"]) == 64
            for record in records
        ),
    }


def validate_outputs(
    cell_rows: list[dict[str, Any]],
    strata_rows: list[dict[str, Any]],
    conformance_rows: int,
    pair_count: int,
    alpha_count: int,
    complement: dict[str, Any],
    conformance_summary: dict[str, Any],
) -> dict[str, bool]:
    methods = {row["method"] for row in cell_rows}
    configurations = {row["configuration_id"] for row in cell_rows}
    by_method = Counter(row["method"] for row in cell_rows)
    finite_cell_values = all(
        math.isfinite(float(row[column]))
        for row in cell_rows
        for column in (
            "coverage_estimate",
            "coverage_simultaneous_95_ci_lower",
            "coverage_simultaneous_95_ci_upper",
            "exact_binomial_coverage",
            "miscoverage_estimate",
            "excess_miscoverage_estimate",
        )
    )
    finite_strata_values = all(
        math.isfinite(float(row[column]))
        for row in strata_rows
        for column in (
            "exact_conditional_coverage",
            "conditional_coverage_estimate",
            "conditional_coverage_simultaneous_95_ci_lower",
            "conditional_coverage_simultaneous_95_ci_upper",
        )
    )
    checks = {
        "seven_registered_methods_present": methods == set(METHODS),
        "exactly_36_configurations_present": len(configurations) == 36,
        "exactly_252_cell_rows": len(cell_rows) == 252,
        "36_rows_per_method": all(by_method[method] == 36 for method in METHODS),
        "exactly_504_strata_rows": len(strata_rows) == 504,
        "cell_estimates_and_intervals_finite": finite_cell_values,
        "strata_estimates_and_intervals_finite": finite_strata_values,
        "complement_tests_pass": bool(complement["passed"]),
        "conformance_complete": (
            conformance_rows == pair_count * alpha_count * len(METHODS)
        ),
        "bca_smoothed_discrepancies_resolved": (
            conformance_summary["unresolved_bca_or_smoothed_discrepancies"] == 0
        ),
        "outer_replication_requirement_met": all(
            int(row["outer_replications"]) >= MIN_OUTER_REPLICATIONS
            for row in cell_rows
        ),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise AssertionError("Success-criteria checks failed: " + ", ".join(failed))
    return checks


def run_audit() -> dict[str, Any]:
    started = time.monotonic()
    script_path = Path(__file__).resolve()
    task_directory = script_path.parent
    project_root = derive_project_root(script_path)
    paths = discover_lineage(script_path, project_root)
    safe_print(f"[audit] task_directory={task_directory}")
    safe_print(f"[audit] project_root={project_root}")
    safe_print(
        f"[audit] isolated configuration source={relative_path(paths['protocol'], project_root)}"
    )
    cells, manifest = load_fixed_risk_cells(paths["protocol"])
    alphas = np.asarray(manifest["alphas"], dtype=np.float64)
    pair_n, pair_k, observed_pairs, support_pairs = extract_observed_pairs(
        paths["paired_fixed"], manifest["calibration_sizes"]
    )
    safe_print(
        f"[audit] configurations={len(cells)} methods={len(METHODS)} "
        f"relevant_pairs={len(pair_n)} observed_pairs={len(observed_pairs)}"
    )
    records, _ = collect_artifact_records(paths, project_root)
    runtime = runtime_inventory()
    core = canonical_core(manifest["master_seed"], manifest)
    spec_fingerprint = stable_json_hash(core)
    cache_path = task_directory / "fixed_risk_endpoint_cache.npz"
    reference = load_endpoint_cache(
        cache_path, pair_n, pair_k, alphas, spec_fingerprint
    )
    if reference is None:
        safe_print(
            f"[endpoints] rebuilding authoritative reference with B={BCA_RESAMPLES}"
        )
        reference = compute_reference_endpoints(
            pair_n, pair_k, alphas, manifest["master_seed"]
        )
        save_endpoint_cache(
            cache_path,
            reference,
            pair_n,
            pair_k,
            alphas,
            spec_fingerprint,
        )
        endpoint_cache_action = "rebuilt"
    else:
        safe_print("[endpoints] reused version-matched endpoint cache")
        endpoint_cache_action = "reused"
    complement = complement_tests(reference)
    canonical_spec = build_canonical_spec(
        manifest,
        spec_fingerprint,
        complement,
        records,
        runtime,
    )
    spec_path = task_directory / "canonical_method_spec.json"
    atomic_write_json(spec_path, canonical_spec)
    safe_print("[conformance] loading repository and legacy implementations")
    paired_repository = load_paired_repository_values(paths["paired_fixed"])
    prior_lookup = load_prior_endpoint_lookup(paths["prior_endpoint_lookup"])
    legacy = load_legacy_interval_values(paths["legacy_interval_csv"])
    conformance_path = task_directory / "implementation_conformance.csv"
    conformance_rows, conformance_summary = write_conformance(
        conformance_path,
        pair_n,
        pair_k,
        observed_pairs,
        support_pairs,
        alphas,
        reference,
        paired_repository,
        prior_lookup,
        legacy,
        project_root,
        paths,
    )
    safe_print(
        f"[conformance] rows={conformance_rows} "
        f"discrepancies={sum(conformance_summary['discrepancies_by_method'].values())}"
    )
    repetitions = MIN_OUTER_REPLICATIONS
    recomputed_path = task_directory / "fixed_risk_recomputed.npz"
    simulation = generate_or_reuse_simulation(
        recomputed_path,
        cells,
        repetitions,
        reference,
        pair_n,
        pair_k,
        alphas,
        spec_fingerprint,
    )
    safe_print(
        f"[simulation] draws={simulation['draw_action']} "
        f"method_actions={simulation['method_actions']}"
    )
    cell_rows, strata_rows, numeric = compute_cell_outputs(
        cells,
        repetitions,
        simulation,
        reference,
        pair_n,
        pair_k,
        alphas,
    )
    cell_fields = list(cell_rows[0])
    strata_fields = list(strata_rows[0])
    cell_path = task_directory / "fixed_risk_cell_results.csv"
    strata_path = task_directory / "fixed_risk_strata.csv"
    cell_count = atomic_write_csv(cell_path, cell_fields, cell_rows)
    strata_count = atomic_write_csv(strata_path, strata_fields, strata_rows)
    worst = make_worst_cells(cell_rows)
    worst_path = task_directory / "fixed_risk_worst_cells.json"
    atomic_write_json(worst_path, worst)
    atomic_write_npz(
        recomputed_path,
        schema_version=np.asarray("fixed_risk_recomputed_v2", dtype="U40"),
        specification_version=np.asarray(SPEC_VERSION, dtype="U40"),
        spec_fingerprint=np.asarray(spec_fingerprint, dtype="U64"),
        draw_fingerprint=np.asarray(simulation["draw_fingerprint"], dtype="U64"),
        configuration_ids=np.asarray(
            [cell["configuration_id"] for cell in cells], dtype="U96"
        ),
        scenario_names=np.asarray([cell["scenario"] for cell in cells], dtype="U48"),
        calibration_size=np.asarray(
            [cell["calibration_size"] for cell in cells], dtype=np.uint16
        ),
        true_error_risk=np.asarray(
            [cell["true_risk"] for cell in cells], dtype=np.float64
        ),
        alpha=np.asarray([cell["alpha"] for cell in cells], dtype=np.float64),
        stream_id=np.asarray([cell["stream_id"] for cell in cells], dtype=np.uint64),
        outer_repetitions=np.asarray(repetitions, dtype=np.int64),
        method_names=np.asarray(METHODS, dtype="U32"),
        method_endpoint_hashes=np.asarray(
            simulation["method_endpoint_hashes"], dtype="U64"
        ),
        k_draws=simulation["k_draws"],
        coverage_indicators_packed=simulation["coverage_indicators_packed"],
        boundary_indicators_packed=simulation["boundary_indicators_packed"],
        bca_degenerate_indicators_packed=simulation[
            "bca_degenerate_indicators_packed"
        ],
        exact_binomial_coverage=numeric["exact_coverage"],
        monte_carlo_coverage_count=numeric["coverage_count"],
        simultaneous_coverage_ci_lower=numeric["interval_lower"],
        simultaneous_coverage_ci_upper=numeric["interval_upper"],
        exact_boundary_probability=numeric["exact_boundary_probability"],
        exact_bca_degenerate_probability=numeric[
            "exact_bca_degenerate_probability"
        ],
        endpoint_pair_n=pair_n,
        endpoint_pair_k=pair_k,
        endpoint_alphas=alphas,
        reference_upper_endpoints=reference["upper"],
        reference_raw_upper_endpoints=reference["raw_upper"],
        bca_degenerate_flags=reference["bca_degenerate"],
        bca_reason_code=reference["bca_reason_code"],
    )
    checks = validate_outputs(
        cell_rows,
        strata_rows,
        conformance_rows,
        len(pair_n),
        len(alphas),
        complement,
        conformance_summary,
    )
    replacement_paths = [
        spec_path,
        conformance_path,
        cell_path,
        strata_path,
        worst_path,
        recomputed_path,
        cache_path,
    ]
    invalidation = build_invalidation_manifest(
        records,
        paths,
        project_root,
        conformance_summary,
        replacement_paths,
    )
    invalidation_path = task_directory / "artifact_invalidation_manifest.json"
    atomic_write_json(invalidation_path, invalidation)
    elapsed = time.monotonic() - started
    output_paths = [
        spec_path,
        conformance_path,
        invalidation_path,
        cell_path,
        strata_path,
        worst_path,
        recomputed_path,
        cache_path,
    ]
    output_records = {
        path.name: {
            "path": path.name,
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
        }
        for path in output_paths
    }
    worst_metrics = {
        method: {
            "maximum_exact_excess_miscoverage": worst["methods"][method][
                "maximum_exact_excess_miscoverage"
            ],
            "attaining_configuration_count": worst["methods"][method][
                "attaining_configuration_count"
            ],
        }
        for method in METHODS
    }
    result = {
        "status": "success",
        "task": "Audit bounds and rebuild fixed-risk evidence",
        "generated_at": utc_now(),
        "elapsed_seconds": elapsed,
        "specification_version": SPEC_VERSION,
        "specification_fingerprint": spec_fingerprint,
        "configuration": {
            "method_count": len(METHODS),
            "methods": list(METHODS),
            "configuration_count": len(cells),
            "outer_replications_per_cell": repetitions,
            "total_outer_binomial_draws": repetitions * len(cells),
            "bca_resamples_per_observed_pair": BCA_RESAMPLES,
            "relevant_pair_count": len(pair_n),
            "observed_pair_count": len(observed_pairs),
            "alphas": manifest["alphas"],
            "calibration_sizes": manifest["calibration_sizes"],
            "risk_targets": manifest["risk_targets"],
            "scenarios": manifest["scenarios"],
            "master_seed": manifest["master_seed"],
        },
        "cache": {
            "endpoint_cache_action": endpoint_cache_action,
            "outer_draw_action": simulation["draw_action"],
            "method_result_actions": simulation["method_actions"],
        },
        "key_metrics": {
            "fixed_risk_cell_result_rows": cell_count,
            "fixed_risk_strata_rows": strata_count,
            "implementation_conformance_rows": conformance_rows,
            "inspected_artifact_count": len(records),
            "invalidated_output_count": invalidation["invalidated_output_count"],
            "conformance_discrepancies_by_method": conformance_summary[
                "discrepancies_by_method"
            ],
            "conformance_discrepancies_by_source": conformance_summary[
                "discrepancies_by_source"
            ],
            "prior_lookup_complement_max_error": prior_lookup[
                "complement_error"
            ],
            "prior_bca_reference_B": prior_lookup["bca_reference_B"],
            "canonical_bca_reference_B": BCA_RESAMPLES,
            "worst_cells": worst_metrics,
        },
        "validations": checks,
        "outputs": output_records,
        "research_seed_created": False,
        "research_seed_reason": (
            "The implementation contradictions were the prespecified audit target; "
            "no additional genuinely surprising result was observed."
        ),
        "runtime": runtime,
    }
    return result


def main() -> int:
    task_directory = Path(__file__).resolve().parent
    results_path = task_directory / "results.json"
    try:
        result = run_audit()
        atomic_write_json(results_path, result)
        safe_print(
            "[done] success: wrote canonical specification, conformance audit, "
            "invalidation manifest, and 252 fixed-risk cell rows"
        )
        return 0
    except Exception as exc:
        failure = {
            "status": "failed",
            "generated_at": utc_now(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        try:
            atomic_write_json(results_path, failure)
        except Exception as write_exc:
            safe_print(
                f"[error] could not write failure results.json: {write_exc}",
                file=sys.stderr,
            )
        safe_print(f"[error] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())