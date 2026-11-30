import os
from pathlib import Path
import json
from types import SimpleNamespace

from ara.tools.code_executor import CodeExecutor


def test_normalize_package_specs_applies_execution_constraints_to_unpinned_packages():
    executor = CodeExecutor(
        {
            "execution": {
                "package_constraints": {
                    "transformers": "transformers==5.3.0",
                    "datasets": "datasets==4.6.1",
                }
            }
        }
    )

    resolved = executor.normalize_package_specs([
        "transformers",
        "datasets",
        "numpy>=2.0",
    ])

    assert resolved == [
        "transformers==5.3.0",
        "datasets==4.6.1",
        "numpy>=2.0",
    ]


def test_pip_install_reinstalls_when_pinned_version_is_not_satisfied(monkeypatch, tmp_path):
    executor = CodeExecutor(
        {
            "execution": {
                "package_constraints": {
                    "transformers": "transformers==5.3.0",
                }
            }
        }
    )

    monkeypatch.setattr(executor, "_resolve_python", lambda work_dir=None: "/usr/bin/python3")
    monkeypatch.setattr(
        executor,
        "describe_runtime_environment",
        lambda packages, work_dir=None: {
            "python_bin": "/usr/bin/python3",
            "python_version": "3.12.3",
            "packages": {
                "transformers==5.3.0": {
                    "requirement": "transformers==5.3.0",
                    "name": "transformers",
                    "installed": True,
                    "version": "5.2.0",
                    "satisfied": False,
                }
            },
            "signatures": {},
        },
    )

    pip_calls = []

    def fake_run(cmd, capture_output=True, text=True, timeout=300, cwd=None):
        pip_calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr("subprocess.run", fake_run)

    result = executor.pip_install(["transformers"], work_dir=str(tmp_path))

    assert result.success is True
    assert pip_calls, "expected pip install to run when pinned version is unsatisfied"
    assert pip_calls[0][-1] == "transformers==5.3.0"


def test_bootstrap_local_venv_uses_resolved_python(monkeypatch, tmp_path):
    executor = CodeExecutor({"execution": {"python_path": "/usr/bin/python3"}})
    monkeypatch.setattr(executor, "_candidate_roots", lambda work_dir=None: [tmp_path])
    monkeypatch.setattr(executor, "_resolve_python", lambda work_dir=None: "/usr/bin/python3")

    calls = []

    def fake_run(cmd, check=True, cwd=None):
        calls.append((cmd, cwd))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("subprocess.run", fake_run)

    python_bin = executor._bootstrap_local_venv(work_dir=str(tmp_path))

    assert python_bin == str(tmp_path / ".ara_venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    assert calls == [([
        "/usr/bin/python3",
        "-m",
        "venv",
        str(tmp_path / ".ara_venv"),
    ], tmp_path)]


def test_run_script_applies_resource_environment(tmp_path):
    executor = CodeExecutor(
        {
            "execution": {"python_path": "/usr/bin/python3"},
            "resources": {
                "max_cpu_cores": 2,
                "max_gpu_memory_gb": 4,
                "gpu": {
                    "available": True,
                    "memory_gb": 10,
                    "max_memory_fraction": 0.8,
                    "max_utilization_percent": 80,
                },
            },
        }
    )
    script = tmp_path / "env_probe.py"
    script.write_text(
        "import json, os\n"
        "print(json.dumps({\n"
        "  'ara_cpu_threads': os.environ.get('ARA_CPU_THREADS'),\n"
        "  'omp': os.environ.get('OMP_NUM_THREADS'),\n"
        "  'openblas': os.environ.get('OPENBLAS_NUM_THREADS'),\n"
        "  'tokenizers': os.environ.get('TOKENIZERS_PARALLELISM'),\n"
        "  'gpu_fraction': os.environ.get('ARA_GPU_MEMORY_FRACTION'),\n"
        "  'gpu_util': os.environ.get('ARA_GPU_MAX_UTILIZATION_PERCENT'),\n"
        "  'pythonpath_first': os.environ.get('PYTHONPATH', '').split(os.pathsep)[0],\n"
        "}))\n",
        encoding="utf-8",
    )

    result = executor.run_script(str(script), work_dir=str(tmp_path))

    assert result.success, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ara_cpu_threads"] == "2"
    assert payload["omp"] == "2"
    assert payload["openblas"] == "2"
    assert payload["tokenizers"] == "false"
    assert payload["gpu_fraction"] == "0.8000"
    assert payload["gpu_util"] == "80"
    assert Path(payload["pythonpath_first"]).as_posix().endswith("ara/runtime/resource_limits")
