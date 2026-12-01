"""Generated Python execution with Docker isolation or explicit trusted host execution."""

import importlib.util
import json
import logging
import os
import shutil
import sys
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement

from ara.tools.sandbox import run_in_container

logger = logging.getLogger(__name__)


@dataclass
class ExecutionResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def success(self) -> bool:
        return self.returncode == 0 and not self.timed_out


class CodeExecutor:
    """Execute Python code/scripts in a subprocess with timeout and isolation."""

    resource_limits_dir: Path | None = None

    def __init__(self, cfg: dict[str, Any]):
        exec_cfg = cfg.get("execution", {})
        self.timeout = exec_cfg.get("timeout", 600)
        self.max_retries = exec_cfg.get("max_retries", 3)
        self.python = exec_cfg.get("python_path") or ""
        self.backend = exec_cfg.get("backend", "trusted_host")
        if self.backend not in {"docker", "trusted_host"}:
            raise ValueError("execution.backend must be docker or trusted_host.")
        self.docker_image = exec_cfg.get("docker_image", "ara-experiment:local")
        self.pinned_image_id: str | None = None
        self.docker_memory = exec_cfg.get("docker_memory", "2g")
        self.package_constraints = {
            str(name).lower(): str(spec)
            for name, spec in (exec_cfg.get("package_constraints", {}) or {}).items()
        }
        self.compatibility_probe_packages = list(exec_cfg.get("compatibility_probe_packages", []) or [])
        self.compatibility_signature_targets = list(
            exec_cfg.get(
                "compatibility_signature_targets",
                ["transformers.TrainingArguments.__init__"],
            )
            or []
        )
        self.resource_cfg = cfg.get("resources", {}) or {}
        self._bootstrapped_envs: set[str] = set()

    def run_script(
        self,
        script_path: str,
        work_dir: str | None = None,
        timeout: int | None = None,
        env_extra: dict[str, str] | None = None,
        *,
        sandbox_root: Path | None = None,
        input_files: list[Path] | None = None,
        output_files: set[str] | None = None,
        private_label_file: Path | None = None,
    ) -> ExecutionResult:
        """Run a Python script file."""
        t = int(timeout or self.timeout)
        if self.backend == "docker":
            script = Path(script_path).absolute()
            cwd = Path(work_dir).resolve() if work_dir else script.parent.resolve()
            root = (sandbox_root or cwd).resolve()
            try:
                script_arg = f"/work/{script.resolve().relative_to(root).as_posix()}"
                result = self._docker(
                    [script_arg], root=root, cwd=cwd, inputs=[script, *(input_files or ())],
                    destination=cwd, outputs=output_files, timeout=t, private_label_file=private_label_file,
                )
            except subprocess.TimeoutExpired:
                return ExecutionResult(-1, "", "Docker execution timed out.", timed_out=True)
            except (OSError, RuntimeError, ValueError) as exc:
                return ExecutionResult(-1, "", str(exc))
            if result.returncode in {124, 137}:
                return ExecutionResult(result.returncode, result.stdout, result.stderr or "Sandbox limit reached.",
                                       timed_out=result.returncode == 124)
            return ExecutionResult(result.returncode, result.stdout, result.stderr)
        env = {key: os.environ[key] for key in (
            "PATH", "HOME", "USERPROFILE", "SystemRoot", "SYSTEMROOT", "COMSPEC",
            "TEMP", "TMP", "LANG", "LC_ALL", "CUDA_VISIBLE_DEVICES",
        ) if key in os.environ}
        self._apply_resource_environment(env)
        if env_extra:
            env.update(env_extra)

        python_bin = self._resolve_python(work_dir)
        logger.info("Executing script: %s (timeout=%ds, python=%s)", script_path, t, python_bin)
        try:
            result = subprocess.run(
                [python_bin, script_path],
                capture_output=True,
                text=True,
                timeout=t,
                cwd=work_dir,
                env=env,
            )
            return ExecutionResult(
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        except subprocess.TimeoutExpired:
            logger.error("Script timed out: %s", script_path)
            return ExecutionResult(
                returncode=-1, stdout="", stderr="Timed out", timed_out=True,
            )

    def _docker(self, arguments: list[str], **kwargs) -> subprocess.CompletedProcess:
        variables: dict[str, str] = {}
        self._apply_resource_environment(variables)
        variables.pop("PYTHONPATH", None)
        return run_in_container(
            arguments, image=self.pinned_image_id or self.docker_image, memory=str(self.docker_memory),
            cpus=float(self._configured_cpu_threads() or 1), variables=variables, **kwargs,
        )

    def run_code(
        self,
        code: str,
        work_dir: str | None = None,
        timeout: int | None = None,
    ) -> ExecutionResult:
        """Run inline Python code by writing to a temp file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, dir=work_dir) as f:
            f.write(code)
            tmp_path = f.name

        try:
            return self.run_script(tmp_path, work_dir=work_dir, timeout=timeout)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def pip_install(self, packages: list[str], work_dir: str | None = None) -> ExecutionResult:
        """Install missing or version-mismatched Python packages via pip."""
        requested = self.normalize_package_specs(packages)
        runtime_info = self.describe_runtime_environment(requested, work_dir=work_dir)
        missing = []
        for pkg in requested:
            if pkg.lower().startswith("python"):
                continue
            entry = runtime_info.get("packages", {}).get(pkg, {})
            if not entry.get("satisfied", False):
                missing.append(pkg)
        if not missing:
            logger.info("All requested packages already available; skipping pip install")
            return ExecutionResult(returncode=0, stdout="already satisfied", stderr="")

        if self.backend == "docker":
            message = f"Add packages to the prebuilt {self.docker_image} image: {', '.join(missing)}"
            return ExecutionResult(1, "", message)
        python_bin = self._resolve_python(work_dir)
        cmd = [python_bin, "-m", "pip", "install", "--quiet"] + missing
        logger.info("pip install via %s: %s", python_bin, " ".join(missing))
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300,
                cwd=work_dir,
            )
            if result.returncode == 0:
                return ExecutionResult(
                    returncode=result.returncode,
                    stdout=result.stdout,
                    stderr=result.stderr,
                )

            stderr = result.stderr or ""
            if "externally-managed-environment" in stderr:
                venv_python = self._bootstrap_local_venv(work_dir)
                if venv_python and venv_python != python_bin:
                    retry_cmd = [venv_python, "-m", "pip", "install", "--quiet"] + missing
                    retry = subprocess.run(
                        retry_cmd,
                        capture_output=True,
                        text=True,
                        timeout=300,
                        cwd=work_dir,
                    )
                    return ExecutionResult(
                        returncode=retry.returncode,
                        stdout=retry.stdout,
                        stderr=retry.stderr,
                    )

            return ExecutionResult(
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        except subprocess.TimeoutExpired:
            return ExecutionResult(
                returncode=-1,
                stdout="",
                stderr="pip install timed out",
                timed_out=True,
            )

    def normalize_package_specs(self, packages: list[str]) -> list[str]:
        """Apply configured version pins to otherwise-unpinned package names."""
        resolved: list[str] = []
        seen: set[str] = set()
        for raw in packages:
            normalized = str(raw).strip()
            if not normalized:
                continue
            name = self._requirement_name(normalized)
            if name and not self._has_version_specifier(normalized):
                normalized = self.package_constraints.get(name.lower(), normalized)
            if normalized not in seen:
                resolved.append(normalized)
                seen.add(normalized)
        return resolved

    def describe_runtime_environment(
        self,
        packages: list[str] | None = None,
        work_dir: str | None = None,
        signature_targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Probe the exact Python runtime used for script execution."""
        requested = self.normalize_package_specs(packages or [])
        targets = list(signature_targets if signature_targets is not None else self.compatibility_signature_targets)
        python_bin = self._resolve_python(work_dir)
        probe_code = f"""
import importlib
import importlib.metadata as md
import inspect
import json
import platform
import sys
from packaging.requirements import Requirement

packages = {json.dumps(requested)}
signature_targets = {json.dumps(targets)}

def resolve_dotted(target: str):
    parts = target.split('.')
    obj = None
    remaining = []
    for i in range(len(parts), 0, -1):
        module_name = '.'.join(parts[:i])
        try:
            obj = importlib.import_module(module_name)
            remaining = parts[i:]
            break
        except Exception:
            continue
    if obj is None:
        raise ImportError(f'Unable to resolve module for {{target}}')
    for part in remaining:
        obj = getattr(obj, part)
    return obj

payload = {{
    'python_bin': sys.executable,
    'python_version': platform.python_version(),
    'packages': {{}},
    'signatures': {{}},
}}

for raw in packages:
    entry = {{
        'requirement': raw,
        'name': None,
        'installed': False,
        'version': None,
        'satisfied': False,
    }}
    try:
        req = Requirement(raw)
        entry['name'] = req.name
        try:
            version = md.version(req.name)
            entry['installed'] = True
            entry['version'] = version
            entry['satisfied'] = (not str(req.specifier)) or req.specifier.contains(version, prereleases=True)
        except md.PackageNotFoundError:
            entry['installed'] = False
            entry['version'] = None
            entry['satisfied'] = False
    except Exception as exc:
        entry['error'] = str(exc)
    payload['packages'][raw] = entry

for target in signature_targets:
    try:
        obj = resolve_dotted(target)
        payload['signatures'][target] = str(inspect.signature(obj))
    except Exception as exc:
        payload['signatures'][target] = f'<unavailable: {{exc}}>'

print(json.dumps(payload))
"""
        try:
            if self.backend == "docker":
                with tempfile.TemporaryDirectory(prefix="ara-runtime-probe-") as directory:
                    root = Path(directory)
                    result = self._docker(
                        ["-c", probe_code], root=root, cwd=root, inputs=[],
                        destination=None, outputs=None, timeout=30,
                    )
            else:
                result = subprocess.run(
                    [python_bin, "-c", probe_code], capture_output=True, text=True,
                    timeout=60, cwd=work_dir,
                )
            if result.returncode == 0 and result.stdout.strip():
                data = json.loads(result.stdout)
                if isinstance(data, dict):
                    return data
        except Exception as exc:
            logger.warning("Runtime environment probe failed for %s: %s", python_bin, exc)

        return {
            "python_bin": python_bin,
            "python_version": "unknown",
            "packages": {},
            "signatures": {},
        }

    @staticmethod
    def _requirement_name(package: str) -> str | None:
        try:
            return Requirement(package).name
        except Exception:
            return None

    @staticmethod
    def _has_version_specifier(package: str) -> bool:
        try:
            return bool(str(Requirement(package).specifier))
        except Exception:
            return False

    def _resolve_python(self, work_dir: str | None = None) -> str:
        if self.python and (configured := shutil.which(self.python)):
            return configured
        for root in self._candidate_roots(work_dir):
            for env_name in (".venv", "venv", ".ara_venv"):
                candidate = root / env_name / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
                if candidate.is_file():
                    return str(candidate)
        return sys.executable

    def _bootstrap_local_venv(self, work_dir: str | None = None) -> str | None:
        base_python = self._resolve_python(work_dir)
        for root in self._candidate_roots(work_dir):
            venv_dir = root / ".ara_venv"
            python_bin = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            key = str(venv_dir)
            if python_bin.exists():
                return str(python_bin)
            if key in self._bootstrapped_envs:
                continue
            try:
                logger.info("Creating local virtualenv for experiments at %s", venv_dir)
                subprocess.run([base_python, "-m", "venv", str(venv_dir)], check=True, cwd=root)
                self._bootstrapped_envs.add(key)
                return str(python_bin)
            except Exception as exc:
                logger.warning("Failed to create local virtualenv at %s: %s", venv_dir, exc)
        return None

    def _candidate_roots(self, work_dir: str | None = None) -> list[Path]:
        roots: list[Path] = []
        if work_dir:
            wd = Path(work_dir).resolve()
            roots.append(wd)
            roots.extend(wd.parents)
        cwd = Path.cwd().resolve()
        if cwd not in roots:
            roots.append(cwd)
            roots.extend(parent for parent in cwd.parents if parent not in roots)
        deduped = []
        seen = set()
        for root in roots:
            key = str(root)
            if key not in seen:
                deduped.append(root)
                seen.add(key)
        return deduped

    def _apply_resource_environment(self, env: dict[str, str]) -> None:
        """Apply soft resource limits to generated experiment subprocesses."""

        cpu_threads = self._configured_cpu_threads()
        if cpu_threads:
            env["ARA_CPU_THREADS"] = str(cpu_threads)
            for key in (
                "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS",
                "VECLIB_MAXIMUM_THREADS",
                "NUMEXPR_NUM_THREADS",
                "BLIS_NUM_THREADS",
                "PYTORCH_NUM_THREADS",
            ):
                env[key] = self._capped_thread_value(env.get(key), cpu_threads)
            env.setdefault("TOKENIZERS_PARALLELISM", "false")

        gpu_fraction = self._configured_gpu_memory_fraction()
        if gpu_fraction is not None:
            env["ARA_GPU_MEMORY_FRACTION"] = f"{gpu_fraction:.4f}"
            env.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")
            env.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
            env.setdefault("TF_FORCE_GPU_ALLOW_GROWTH", "true")

        gpu_util = self.resource_cfg.get("gpu", {}).get("max_utilization_percent")
        if gpu_util is not None:
            env["ARA_GPU_MAX_UTILIZATION_PERCENT"] = str(gpu_util)

        sitecustomize_dir = self.resource_limits_dir or Path(__file__).resolve().parents[1] / "runtime" / "resource_limits"
        if sitecustomize_dir.exists():
            existing = env.get("PYTHONPATH")
            prefix = str(sitecustomize_dir)
            env["PYTHONPATH"] = prefix if not existing else f"{prefix}{os.pathsep}{existing}"

    def _configured_cpu_threads(self) -> int | None:
        try:
            value = int(self.resource_cfg.get("max_cpu_cores", 0) or 0)
        except (TypeError, ValueError):
            return None
        return value if value > 0 else None

    @staticmethod
    def _capped_thread_value(raw: str | None, cap: int) -> str:
        if not raw:
            return str(cap)
        try:
            parsed = int(raw)
        except ValueError:
            return str(cap)
        if parsed <= 0:
            return str(cap)
        return str(min(parsed, cap))

    def _configured_gpu_memory_fraction(self) -> float | None:
        gpu_cfg = self.resource_cfg.get("gpu", {}) or {}
        raw_fraction = gpu_cfg.get("max_memory_fraction", self.resource_cfg.get("max_gpu_memory_fraction"))
        fraction: float | None = None
        if raw_fraction is not None:
            try:
                fraction = float(raw_fraction)
            except (TypeError, ValueError):
                fraction = None

        if fraction is None:
            try:
                max_gb = float(self.resource_cfg.get("max_gpu_memory_gb", 0) or 0)
                total_gb = float(gpu_cfg.get("memory_gb", 0) or 0)
            except (TypeError, ValueError):
                max_gb = 0.0
                total_gb = 0.0
            if max_gb > 0 and total_gb > 0:
                fraction = max_gb / total_gb

        if fraction is None:
            return None
        return max(0.05, min(1.0, fraction))

    def _is_package_available(self, package: str, work_dir: str | None = None) -> bool:
        probe = package.split("[", 1)[0].split("==", 1)[0].split(">=", 1)[0].split("<=", 1)[0]
        module_name = {
            "scikit-learn": "sklearn",
            "pyarrow": "pyarrow",
            "sentence-transformers": "sentence_transformers",
            "bitsandbytes": "bitsandbytes",
        }.get(probe, probe.replace("-", "_"))

        python_bin = self._resolve_python(work_dir)
        try:
            result = subprocess.run(
                [python_bin, "-c", f"import importlib.util; raise SystemExit(0 if importlib.util.find_spec('{module_name}') else 1)"],
                capture_output=True,
                text=True,
            )
            return result.returncode == 0
        except Exception:
            return importlib.util.find_spec(module_name) is not None
