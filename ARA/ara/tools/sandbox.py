"""Bounded Docker execution for model-generated Python."""

import csv
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid


def docker_image_id(image: str) -> str:
    docker = shutil.which("docker")
    if not docker:
        raise ValueError("Docker CLI is unavailable.")
    try:
        result = subprocess.run(
            [docker, "image", "inspect", "--format", "{{.Id}}", image],
            capture_output=True, text=True, timeout=15, check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"Docker image {image} is unavailable. Check the engine and build the image.") from exc
    image_id = result.stdout.strip()
    if not image_id.startswith("sha256:") or len(image_id) != 71:
        raise ValueError(f"Docker returned an invalid image ID for {image}.")
    return image_id


def run_in_container(
    arguments: list[str], *, root: Path, cwd: Path, inputs: list[Path],
    destination: Path | None, outputs: set[str] | None, image: str,
    timeout: int, cpus: float, memory: str, variables: dict[str, str],
    private_label_file: Path | None = None,
) -> subprocess.CompletedProcess:
    docker = shutil.which("docker")
    if not docker:
        raise RuntimeError("Docker CLI is unavailable. Start Docker and build the ARA experiment image.")
    root = root.resolve()
    label_source = private_label_file.resolve() if private_label_file else None
    cwd_relative = cwd.resolve().relative_to(root)
    name = f"ara-experiment-{uuid.uuid4().hex}"
    uid, gid = (os.getuid(), os.getgid()) if os.name == "posix" else (1000, 1000)
    # The outside temporary directory stays private even when Docker uses a different UID.
    user = f"{uid or 65534}:{gid or 65534}"

    with tempfile.TemporaryDirectory(prefix="ara-sandbox-") as temporary:
        workspace = Path(temporary) / "workspace"
        workspace.mkdir()
        (workspace / cwd_relative).mkdir(parents=True, exist_ok=True)
        for source in inputs:
            if source.is_symlink():
                raise ValueError(f"Sandbox input must be a regular file: {source}")
            resolved = source.resolve()
            relative = resolved.relative_to(root)
            target = workspace / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if resolved == label_source:
                _copy_without_labels(resolved, target)
            else:
                shutil.copyfile(resolved, target)
        if uid == 0:
            for path in (workspace, *[item for item in workspace.rglob("*") if item.is_dir()]):
                path.chmod(0o777)

        command = [
            docker, "run", "--rm", "--pull=never", "--name", name, "--init",
            "--network=none", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges=true",
            "--user", user, "--cpus", str(cpus), "--memory", memory, "--pids-limit", "64",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=128m",
            "--mount", f"type=bind,source={workspace},target=/work",
            "--workdir", f"/work/{cwd_relative.as_posix()}",
            "--env", "HOME=/tmp", "--env", "MPLCONFIGDIR=/tmp/matplotlib",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
        ]
        run_id = os.environ.get("OPERATOR_RESEARCH_RUN_ID", "")
        if re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", run_id):
            command.extend(["--label", f"operator.research.run={run_id}"])
        for key, value in variables.items():
            command.extend(["--env", f"{key}={value}"])
        command.extend([image, "timeout", "--kill-after=2s", f"{timeout}s", "python", *arguments])
        try:
            result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                    errors="replace", timeout=timeout + 8)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                subprocess.run([docker, "rm", "-f", name], capture_output=True, timeout=5, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
            raise

        if destination is not None and result.returncode not in {124, 125, 126, 127, 137}:
            output_root = workspace / cwd_relative
            staged_inputs = {workspace / item.resolve().relative_to(root) for item in inputs}
            for path in sorted(output_root.rglob("*")):
                if path.is_symlink() or not path.is_file() or path in staged_inputs:
                    continue
                relative = path.relative_to(output_root)
                if outputs is not None and relative.as_posix() not in outputs:
                    continue
                if any(part.startswith(".") for part in relative.parts) or relative.name in {
                    "status.json", "run.py", "stdout.txt", "stderr.txt",
                }:
                    continue
                target = destination / relative
                if target.is_symlink() or not target.resolve().is_relative_to(destination.resolve()):
                    raise ValueError(f"Sandbox output path leaves the task directory: {relative}")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
        return result


def _copy_without_labels(source: Path, target: Path) -> None:
    with source.open(encoding="utf-8-sig", newline="") as original, target.open("w", encoding="utf-8", newline="") as copy:
        reader = csv.reader(original)
        header = next(reader, [])
        if header.count("actual") != 1:
            raise ValueError("The test dataset must contain exactly one actual column.")
        index = header.index("actual")
        writer = csv.writer(copy)
        writer.writerow(header[:index] + header[index + 1:])
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"Invalid test dataset row {reader.line_num}.")
            writer.writerow(row[:index] + row[index + 1:])
