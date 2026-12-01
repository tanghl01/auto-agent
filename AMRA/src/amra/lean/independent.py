"""Rebuild a proof against a separately compiled, locked Lean proposition."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Sequence


PINNED_LEAN_VERSION = "4.26.0"
VERIFY = """import Candidate
import Lean.Util.CollectAxioms
open Lean Elab Command
run_cmd do
  let some target := (← getEnv).find? `amraProof
    | throwError "Missing amraProof declaration"
  let sameType ← liftTermElabM (Meta.isDefEq target.type (mkConst `AMRALock.statement))
  unless sameType do
    throwError "Target type differs from the locked proposition"
  let dependencies ← collectAxioms `amraProof
  let allowed := #[`propext, `Classical.choice, `Quot.sound]
  for dependency in dependencies do
    unless allowed.contains dependency do
      throwError "Unapproved proof dependency: {dependency}"
"""


def goal_source(statement: str, prelude: str = "") -> str:
    return f"import Lean\n{prelude}\nnamespace AMRALock\ndef statement : Prop :=\n  ({statement})\nend AMRALock\n"


def resolve_proof_image(image: str) -> str:
    try:
        output = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}}", image],
            check=True, capture_output=True, text=True, timeout=15,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"Build the AMRA proof image {image} and start Docker.") from exc
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", output):
        raise ValueError("Docker returned an invalid AMRA proof image ID.")
    return output


def _compile_host(root: Path, lean: Sequence[str], timeout: int, version: str) -> str:
    import os
    import time

    deadline = time.monotonic() + timeout
    env = {**os.environ, "LEAN_PATH": str(root)}
    output = []
    commands = (("--version",), ("-o", "Goal.olean", "Goal.lean"),
                ("-o", "Candidate.olean", "Candidate.lean"), ("Verify.lean",))
    for args in commands:
        result = subprocess.run(
            [*lean, *args], cwd=root, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=max(0.01, deadline - time.monotonic()),
        )
        message = (result.stdout + result.stderr)[-4000:]
        output.append(message)
        if result.returncode:
            raise ValueError(message)
        if args == ("--version",) and not re.search(rf"version {re.escape(version)}(?:\W|$)", message):
            raise ValueError(f"Expected Lean {version}. {message}")
    return "".join(output)[-4000:]


def verify_proof(
    statement: str, candidate: str, *, prelude: str = "", timeout: int = 90,
    image: str = "amra-proof:local", trusted_lean: Sequence[str] | None = None,
    version: str = PINNED_LEAN_VERSION,
) -> dict:
    """Candidate is a module importing Goal. Use host Lean only on trusted fixtures."""
    if any(re.search(r"\b(set_option|run_tac|unsafe|native_decide)\b", source) for source in (statement, candidate)):
        return {"status": "failed", "lean_version": version, "diagnostics": "Unsafe proof directive."}
    with tempfile.TemporaryDirectory(prefix="amra-lean-verify-") as folder:
        root = Path(folder) / "sources"
        root.mkdir(mode=0o755)
        goal = goal_source(statement, prelude)
        for name, source in (("Goal.lean", goal), ("Candidate.lean", candidate), ("Verify.lean", VERIFY)):
            (root / name).write_text(source, encoding="utf-8")
        container = f"amra-proof-{uuid.uuid4().hex}"
        try:
            if trusted_lean is not None:
                diagnostics = _compile_host(root, trusted_lean, timeout, version)
            else:
                command = [
                    "docker", "run", "--rm", "--pull=never", "--init", "--network=none", "--read-only",
                    "--name", container,
                    "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user", "65534:65534",
                    "--cpus", "2", "--memory", "3g", "--pids-limit", "64",
                    "--tmpfs", "/tmp:rw,nosuid,nodev,size=268435456,mode=1777",
                    "--mount", f"type=bind,source={root.resolve()},target=/inputs,readonly",
                    "--env", "HOME=/tmp", "--env", f"AMRA_LEAN_VERSION={version}", image,
                    "timeout", "--kill-after=2s", f"{timeout}s", "sh", "-ec",
                    'cd /tmp && cp /inputs/*.lean . && '
                    'export LEAN_PATH="/tmp$(if test -f /opt/amra-mathlib/lean-path; then '
                    'printf : && cat /opt/amra-mathlib/lean-path; fi)" && '
                    'case "$(lean --version)" in *"version ${AMRA_LEAN_VERSION},"*) ;; *) exit 78 ;; esac && '
                    'lean -o Goal.olean Goal.lean && lean -o Candidate.olean Candidate.lean && lean Verify.lean',
                ]
                run_id = os.environ.get("OPERATOR_RESEARCH_RUN_ID", "")
                if re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", run_id):
                    command[2:2] = ["--label", f"operator.research.run={run_id}"]
                result = subprocess.run(
                    command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout + 8,
                )
                diagnostics = (result.stdout + result.stderr)[-4000:]
                if result.returncode:
                    raise ValueError(diagnostics.strip() or f"Lean verification exited with code {result.returncode}.")
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            if trusted_lean is None:
                try:
                    subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=5, check=False)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            if isinstance(exc, KeyboardInterrupt):
                raise
            return {"status": "failed", "lean_version": version, "diagnostics": str(exc)[-4000:]}
        except (OSError, ValueError) as exc:
            return {"status": "failed", "lean_version": version, "diagnostics": str(exc)[-4000:]}
    return {"status": "verified", "lean_version": version, "diagnostics": diagnostics}
