import json
import os
import platform
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


SEED = 42
DIRECTORIES = ["configs", "data", "runs", "reports"]
CONFIG_PATH = Path("configs") / "experiment_config.json"
RESULTS_PATH = Path("results.json")
ENV_SUMMARY_PATH = Path("reports") / "environment_summary.json"


def log(message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


def set_deterministic_seed(seed: int) -> None:
    random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)


def ensure_directories(base_dir: Path) -> None:
    for directory in DIRECTORIES:
        path = base_dir / directory
        path.mkdir(parents=True, exist_ok=True)
        log(f"Ensured directory exists: {path.as_posix()}")


def build_config() -> dict:
    return {
        "experiment_name": "lightweight_reproducible_run",
        "version": "1.0",
        "seed": SEED,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "paths": {
            "configs": "configs",
            "data": "data",
            "runs": "runs",
            "reports": "reports",
            "results": "results.json",
            "environment_summary": "reports/environment_summary.json",
        },
        "runtime": {
            "mode": "lightweight_setup",
            "max_runtime_seconds": 10,
            "deterministic": True,
        },
    }


def write_json(path: Path, payload: dict) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
        f.write("\n")
    log(f"Wrote JSON file: {path.as_posix()}")


def build_environment_summary(base_dir: Path) -> dict:
    return {
        "task_directory": str(base_dir.resolve()),
        "python": {
            "version": sys.version,
            "version_info": {
                "major": sys.version_info.major,
                "minor": sys.version_info.minor,
                "micro": sys.version_info.micro,
            },
            "executable": sys.executable,
        },
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "python_implementation": platform.python_implementation(),
        },
        "environment": {
            "cwd": str(Path.cwd().resolve()),
            "seed": SEED,
            "pythonhashseed": os.environ.get("PYTHONHASHSEED"),
        },
        "artifacts": {
            "config_file": CONFIG_PATH.as_posix(),
            "results_file": RESULTS_PATH.as_posix(),
            "environment_summary_file": ENV_SUMMARY_PATH.as_posix(),
            "directories": DIRECTORIES,
        },
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def build_results(success: bool, started_at: float, env_summary: dict, error: str = "") -> dict:
    elapsed = round(time.time() - started_at, 6)
    return {
        "success": success,
        "seed": SEED,
        "elapsed_seconds": elapsed,
        "created_files": [
            CONFIG_PATH.as_posix(),
            ENV_SUMMARY_PATH.as_posix(),
            RESULTS_PATH.as_posix(),
        ],
        "created_directories": DIRECTORIES,
        "environment_summary_path": ENV_SUMMARY_PATH.as_posix(),
        "environment_summary": env_summary,
        "error": error,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def main() -> int:
    started_at = time.time()
    base_dir = Path(".")
    env_summary = {}

    try:
        log("Starting lightweight environment setup")
        set_deterministic_seed(SEED)
        log(f"Deterministic seed set to {SEED}")

        ensure_directories(base_dir)

        config = build_config()
        write_json(CONFIG_PATH, config)

        env_summary = build_environment_summary(base_dir)
        write_json(ENV_SUMMARY_PATH, env_summary)

        results = build_results(success=True, started_at=started_at, env_summary=env_summary)
        write_json(RESULTS_PATH, results)

        log("Setup completed successfully")
        return 0

    except Exception as exc:
        error_message = f"{type(exc).__name__}: {exc}"
        log(f"ERROR: {error_message}")

        try:
            if not env_summary:
                env_summary = build_environment_summary(base_dir)
            for directory in DIRECTORIES:
                (base_dir / directory).mkdir(parents=True, exist_ok=True)
            write_json(ENV_SUMMARY_PATH, env_summary)
            error_results = build_results(
                success=False,
                started_at=started_at,
                env_summary=env_summary,
                error=error_message,
            )
            write_json(RESULTS_PATH, error_results)
        except Exception as nested_exc:
            log(f"Failed to write error artifacts: {type(nested_exc).__name__}: {nested_exc}")

        return 1


if __name__ == "__main__":
    raise SystemExit(main())