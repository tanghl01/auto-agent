"""ARA runtime resource limits for generated experiment scripts.

This module is loaded automatically through PYTHONPATH by CodeExecutor. It keeps
generated scripts within the configured CPU thread and PyTorch GPU memory budget
without requiring every generated script to repeat the same boilerplate.
"""

from __future__ import annotations

import os
import warnings


def _env_int(name: str) -> int | None:
    raw = os.environ.get(name)
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def _env_float(name: str) -> float | None:
    raw = os.environ.get(name)
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    if value <= 0:
        return None
    return min(1.0, value)


def _debug_warning(message: str) -> None:
    if os.environ.get("ARA_RESOURCE_LIMITS_DEBUG"):
        warnings.warn(message, RuntimeWarning, stacklevel=2)


def _apply_torch_limits() -> None:
    cpu_threads = _env_int("ARA_CPU_THREADS")
    gpu_fraction = _env_float("ARA_GPU_MEMORY_FRACTION")
    if cpu_threads is None and gpu_fraction is None:
        return

    try:
        import torch
    except Exception as exc:
        _debug_warning(f"ARA resource limits could not import torch: {exc}")
        return

    if cpu_threads is not None:
        try:
            torch.set_num_threads(cpu_threads)
            if hasattr(torch, "set_num_interop_threads"):
                torch.set_num_interop_threads(max(1, min(cpu_threads, 2)))
        except Exception as exc:
            _debug_warning(f"ARA resource limits could not set torch CPU threads: {exc}")

    if gpu_fraction is not None:
        try:
            if torch.cuda.is_available():
                for device_index in range(torch.cuda.device_count()):
                    torch.cuda.set_per_process_memory_fraction(gpu_fraction, device=device_index)
        except Exception as exc:
            _debug_warning(f"ARA resource limits could not set torch GPU memory fraction: {exc}")


_apply_torch_limits()
