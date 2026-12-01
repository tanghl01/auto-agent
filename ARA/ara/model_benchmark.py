"""Run the same code-writing and result-analysis tasks across selected real models."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import time

from ara.agents.experiment import ExperimentAgent
from ara.api_providers import configure_api_model
from ara.config import load_config
from ara.llm import LLMClient
from ara.shared_fs import atomic_write_json
from ara.tools.code_executor import CodeExecutor
from ara.tools.sandbox import docker_image_id


SUITE = (
    {
        "id": "class_counts",
        "rows": [{"actual": "a", "predicted": "a"}, {"actual": "b", "predicted": "a"},
                 {"actual": "b", "predicted": "b"}, {"actual": "b", "predicted": "b"}],
        "question": "Report integer fields correct and total for the supplied classification records.",
        "expected": {"correct": 3, "total": 4},
    },
    {
        "id": "paired_outcomes",
        "rows": [{"baseline": 0, "candidate": 1}, {"baseline": 1, "candidate": 1},
                 {"baseline": 1, "candidate": 0}, {"baseline": 0, "candidate": 1}],
        "question": "Report integer fields improved, worsened, tied for the paired outcomes.",
        "expected": {"improved": 2, "worsened": 1, "tied": 1},
    },
)


def benchmark_models(config_path: str | None, models: list[str], attempts: int) -> dict:
    if not 1 <= attempts <= 3:
        raise ValueError("Attempts must be within 1–3.")
    if not models:
        raise ValueError("Select at least one model.")
    base = load_config(config_path)
    clients = []
    for selection in models:
        provider, separator, model = selection.partition(":")
        if not separator or not model.strip():
            raise ValueError("Each model must use PROVIDER:MODEL format.")
        cfg = deepcopy(base)
        configure_api_model(cfg, provider, model)
        clients.append((provider, model, LLMClient(cfg)))
    executor = CodeExecutor(base)
    if executor.backend != "docker":
        raise ValueError("Benchmark code execution requires the Docker backend.")
    executor.pinned_image_id = docker_image_id(executor.docker_image)
    results = []
    for provider, model, client in clients:
        for role in ("experiment_code", "result_analysis"):
            started = time.monotonic()
            usage_before = dict(client.usage)
            cases = [_run_case(client, executor, role, case, attempts) for case in SUITE]
            results.append({
                "provider": provider,
                "model": model,
                "role": role,
                "cases": cases,
                "first_pass_rate": sum(case["passed_on"] == 1 for case in cases) / len(cases),
                "final_pass_rate": sum(case["passed_on"] is not None for case in cases) / len(cases),
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "usage": {key: client.usage[key] - usage_before[key] for key in usage_before},
            })
    return {"suite": "ara.fixed_tabular_tasks.v1", "docker_image_id": executor.pinned_image_id, "results": results}


def _run_case(client: LLMClient, executor: CodeExecutor, role: str, case: dict, attempts: int) -> dict:
    errors = []
    for attempt in range(1, attempts + 1):
        try:
            if role == "experiment_code":
                with tempfile.TemporaryDirectory(prefix="ara-benchmark-") as folder:
                    root = Path(folder)
                    data = atomic_write_json(root / "input.json", case["rows"])
                    code = client.chat(
                        f"{case['question']} Write Python that reads input.json and writes results.json. "
                        "Use the standard library. Return only Python source. "
                        f"The input is an array of objects with keys {', '.join(case['rows'][0])}. "
                        f"Previous attempt: {errors[-1] if errors else 'none'}.",
                    )
                    script = root / "run.py"
                    script.write_text(ExperimentAgent._extract_python_code_payload(code), encoding="utf-8")
                    result = executor.run_script(
                        str(script), str(root), timeout=45, sandbox_root=root,
                        input_files=[data], output_files={"results.json"},
                    )
                    if not result.success:
                        raise ValueError(f"Experiment process exited with code {result.returncode}.")
                    actual = json.loads((root / "results.json").read_text(encoding="utf-8"))
            else:
                response = client.chat(
                    f"{case['question']} Return only a JSON object. "
                    f"Records: {json.dumps(case['rows'])}. Previous attempt: {errors[-1] if errors else 'none'}.",
                )
                actual = json.loads(response)
            if actual == case["expected"] and all(type(value) is int for value in actual.values()):
                return {"case": case["id"], "passed_on": attempt, "errors": errors}
            errors.append("Result did not satisfy the fixed evaluator.")
        except (RuntimeError, ValueError, OSError) as exc:
            errors.append(str(exc)[:250])
    return {"case": case["id"], "passed_on": None, "errors": errors}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    parser.add_argument("--model", action="append", required=True, metavar="PROVIDER:MODEL")
    parser.add_argument("--attempts", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = benchmark_models(args.config, args.model, args.attempts)
        atomic_write_json(args.out, report)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Benchmark failed: {exc}\n")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
