from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
from scipy.stats import binom


SCRIPT_PATH = Path(__file__).resolve()
RUN_DIR = SCRIPT_PATH.parent
PROJECT_ROOT = SCRIPT_PATH.parents[2]
DENSE_SCRIPT_PATH = (
    PROJECT_ROOT / "exp" / "dense_fixed_risk_audit_20260725" / "run.py"
)
DENSE_RESULTS_PATH = DENSE_SCRIPT_PATH.with_name("dense_fixed_risk_results.csv")


def load_module(name: str, path: Path) -> Any:
    specification = importlib.util.spec_from_file_location(name, path)
    if specification is None or specification.loader is None:
        raise RuntimeError(f"Cannot import {path}")
    module = importlib.util.module_from_spec(specification)
    sys.modules[name] = module
    specification.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_target(path: Path) -> tuple[int, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    return tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )


def atomic_json(path: Path, payload: Any) -> None:
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    materialized = list(rows)
    if not materialized:
        raise ValueError("Refusing to write an empty certificate")
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(materialized[0]))
            writer.writeheader()
            writer.writerows(materialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_text(path: Path, value: str) -> None:
    descriptor, temporary_name = atomic_target(path)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def endpoint_value(values: np.ndarray, index: int) -> float | None:
    if index < 0 or index >= len(values):
        return None
    return float(values[index])


def monotone_witness(
    endpoints: np.ndarray, n: int, p: float, attainment: str
) -> dict[str, Any]:
    if attainment == "endpoint_right_limit":
        nearest = int(np.argmin(np.abs(endpoints - p)))
        if abs(float(endpoints[nearest]) - p) > 1e-10:
            raise RuntimeError("Archived endpoint witness does not reconcile")
        p = float(endpoints[nearest])
        last_uncovered = int(
            np.searchsorted(endpoints, p, side="right") - 1
        )
        side = "right_limit"
    else:
        last_uncovered = int(
            np.searchsorted(endpoints, p, side="left") - 1
        )
        side = "included_left_endpoint"
    probability = (
        0.0
        if last_uncovered < 0
        else float(binom.cdf(last_uncovered, n, p))
    )
    return {
        "noncoverage_event": (
            "empty" if last_uncovered < 0 else f"K<= {last_uncovered}"
        ),
        "first_uncovered_count": 0 if last_uncovered >= 0 else None,
        "last_uncovered_count": (
            last_uncovered if last_uncovered >= 0 else None
        ),
        "left_endpoint_value": endpoint_value(endpoints, last_uncovered),
        "right_endpoint_value": endpoint_value(
            endpoints, last_uncovered + 1
        ),
        "risk_side": side,
        "certificate_risk": p,
        "recomputed_noncoverage": probability,
        "interior_derivative_root": False,
        "derivative_root": None,
    }


def bca_witness(
    endpoints: np.ndarray, n: int, p: float, attainment: str
) -> dict[str, Any]:
    positive = endpoints[1:]
    probe = (
        np.nextafter(p, math.inf)
        if attainment != "risk_interval_left"
        else p
    )
    last_uncovered = int(
        np.searchsorted(positive, probe, side="left")
    )
    probability = (
        0.0
        if last_uncovered < 1
        else float(
            binom.cdf(last_uncovered, n, p) - binom.pmf(0, n, p)
        )
    )
    combination = (
        math.comb(n - 1, last_uncovered)
        if 1 <= last_uncovered <= n - 1
        else None
    )
    root = (
        1.0 / (1.0 + combination ** (1.0 / last_uncovered))
        if combination is not None
        else None
    )
    return {
        "noncoverage_event": (
            "empty"
            if last_uncovered < 1
            else f"1<=K<= {last_uncovered}"
        ),
        "first_uncovered_count": 1 if last_uncovered >= 1 else None,
        "last_uncovered_count": (
            last_uncovered if last_uncovered >= 1 else None
        ),
        "left_endpoint_value": endpoint_value(
            endpoints, last_uncovered
        ),
        "right_endpoint_value": endpoint_value(
            endpoints, last_uncovered + 1
        ),
        "risk_side": "closed_interval_maximizer",
        "certificate_risk": p,
        "recomputed_noncoverage": probability,
        "interior_derivative_root": bool(
            root is not None and math.isclose(root, p, abs_tol=1e-12)
        ),
        "derivative_root": root,
    }


def write_table(rows: list[dict[str, Any]], labels: dict[str, str]) -> None:
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\scriptsize",
        r"\caption{Machine-checkable global worst-case witnesses over "
        r"\(n=1,\ldots,250\) and \(p\in[10^{-4},0.20]\).  A superscript "
        r"\(+\) denotes the right-hand limit at an endpoint.  For monotone "
        r"methods the displayed event is the exact lower Binomial tail; for "
        r"exact-law BCa it is the exact middle mass after the \(K=0\) "
        r"fallback.}",
        r"\label{tab:worst-case-witnesses}",
        r"\begin{tabular}{lrrrrl}",
        r"\toprule",
        r"Method & \(\alpha\) & \(n\) & witness \(p\) & noncoverage & event \\",
        r"\midrule",
    ]
    for row in rows:
        marker = (
            r"^{+}"
            if row["attainment_type"] == "endpoint_right_limit"
            else ""
        )
        event = str(row["noncoverage_event"]).replace("<=", r"\leq ")
        lines.append(
            f"{labels[str(row['method'])]} & "
            f"{float(row['alpha']):.2f} & "
            f"{int(row['n'])} & "
            f"${float(row['attaining_risk_or_limit']):.6g}{marker}$ & "
            f"{float(row['noncoverage_supremum']):.6f} & "
            f"${event}$ \\\\"
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table*}",
            "",
        ]
    )
    atomic_text(RUN_DIR / "table_worst_case_witnesses.tex", "\n".join(lines))


def main() -> int:
    dense = load_module("ara_dense_certificate_source", DENSE_SCRIPT_PATH)
    reference = dense.load_reference()
    archived = pd.read_csv(DENSE_RESULTS_PATH)
    worst_rows = (
        archived.sort_values(
            ["method", "alpha", "signed_excess_miscoverage"],
            ascending=[True, True, False],
            kind="mergesort",
        )
        .groupby(["method", "alpha"], sort=False, as_index=False)
        .head(1)
        .sort_values(
            ["method", "alpha"],
            key=lambda column: (
                column.map(
                    {
                        method: index
                        for index, method in enumerate(
                            dense.DETERMINISTIC_METHODS
                        )
                    }
                )
                if column.name == "method"
                else column
            ),
        )
    )
    rows: list[dict[str, Any]] = []
    maximum_reconciliation_error = 0.0
    for archived_row in worst_rows.to_dict("records"):
        method = str(archived_row["method"])
        n = int(archived_row["n"])
        alpha = float(archived_row["alpha"])
        p = float(archived_row["attaining_risk_or_limit"])
        endpoints = dense.endpoint_vector(reference, method, n, alpha)
        recomputed = dense.exact_worst_case(n, endpoints, alpha)
        if method == "bootstrap_bca_exact_law":
            witness = bca_witness(
                endpoints, n, p, str(archived_row["attainment_type"])
            )
        else:
            witness = monotone_witness(
                endpoints, n, p, str(archived_row["attainment_type"])
            )
        reconciliation_error = abs(
            float(witness["recomputed_noncoverage"])
            - float(archived_row["noncoverage_supremum"])
        )
        exact_reconciliation_error = abs(
            float(recomputed["noncoverage_supremum"])
            - float(archived_row["noncoverage_supremum"])
        )
        maximum_reconciliation_error = max(
            maximum_reconciliation_error,
            reconciliation_error,
            exact_reconciliation_error,
        )
        rows.append(
            {
                **archived_row,
                **witness,
                "attaining_risk_or_limit": witness["certificate_risk"],
                "endpoint_count": len(endpoints),
                "endpoint_vector_sha256": hashlib.sha256(
                    endpoints.tobytes()
                ).hexdigest(),
                "witness_reconciliation_absolute_error": (
                    reconciliation_error
                ),
                "exact_search_reconciliation_absolute_error": (
                    exact_reconciliation_error
                ),
            }
        )
    if len(rows) != 14:
        raise RuntimeError(f"Expected 14 method-alpha witnesses, got {len(rows)}")
    if maximum_reconciliation_error > 1e-10:
        raise RuntimeError(
            f"Witness reconciliation error {maximum_reconciliation_error}"
        )

    atomic_csv(RUN_DIR / "worst_case_witnesses.csv", rows)
    write_table(rows, dense.METHOD_LABELS)
    results = {
        "schema_version": "ara.fixed-risk-continuum-certificate.v1",
        "status": "completed",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "domain": {
            "n": [1, 250],
            "risk": [dense.RISK_MIN, dense.RISK_MAX],
            "alphas": list(dense.ALPHAS),
            "methods": list(dense.DETERMINISTIC_METHODS),
        },
        "certificate_logic": {
            "monotone_endpoints": (
                "On each endpoint interval, noncoverage is P_p(K<=j), "
                "which is decreasing in p; evaluate the left risk boundary "
                "and every endpoint right limit."
            ),
            "bca_boundary_fallback": (
                "With K=0 covered and positive-count endpoints monotone, "
                "noncoverage is P_p(1<=K<=j). Its sole interior stationary "
                "point is p=[1+binom(n-1,j)^(1/j)]^{-1}; evaluate that root "
                "when it lies in the endpoint interval and all boundaries."
            ),
            "finite_enumeration": (
                "All n=1,...,250, both alpha values, and all resulting finite "
                "candidate points are enumerated in IEEE float64 with exact "
                "SciPy Binomial CDF/PMF calls."
            ),
        },
        "witness_count": len(rows),
        "maximum_reconciliation_absolute_error": maximum_reconciliation_error,
        "all_witnesses_reconcile": maximum_reconciliation_error <= 1e-10,
        "provenance": {
            "dense_results_path": str(
                DENSE_RESULTS_PATH.relative_to(PROJECT_ROOT)
            ),
            "dense_results_sha256": sha256_file(DENSE_RESULTS_PATH),
            "dense_script_path": str(
                DENSE_SCRIPT_PATH.relative_to(PROJECT_ROOT)
            ),
            "dense_script_sha256": sha256_file(DENSE_SCRIPT_PATH),
            "script_sha256": sha256_file(SCRIPT_PATH),
            "command": (
                "python exp/worst_case_certificate_20260725/run.py"
            ),
        },
        "outputs": [
            "worst_case_witnesses.csv",
            "table_worst_case_witnesses.tex",
        ],
    }
    atomic_json(RUN_DIR / "results.json", results)
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
