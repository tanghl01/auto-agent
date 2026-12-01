"""Run bounded proof search for locked Lean propositions and independently verify the result."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from amra.agents.model_api import PROVIDERS, model_api_settings, request_proof
from amra.lean.independent import PINNED_LEAN_VERSION, VERIFY, goal_source, resolve_proof_image, verify_proof


BENCHMARK_GOALS = [
    {"id": "right_identity", "statement": "∀ n : Nat, n + 0 = n", "dependencies": []},
    {"id": "left_identity", "statement": "∀ n : Nat, 0 + n = n", "dependencies": []},
    {"id": "nested_identity", "statement": "∀ n : Nat, 0 + (0 + n) + 0 = n",
     "dependencies": ["right_identity", "left_identity"]},
]


@contextmanager
def _exclusive_run(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".proof-run.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("This proof run is already active.") from exc
        yield


def _atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _load_goals(path: Path, is_plan: bool) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig")
    goals = json.loads(raw) if is_plan else [{"id": "target", "statement": raw.strip(), "dependencies": []}]
    if not isinstance(goals, list) or not 1 <= len(goals) <= 32:
        raise ValueError("A proof plan must contain 1–32 ordered goals.")
    parsed = []
    seen = set()
    for item in goals:
        if not isinstance(item, dict) or not isinstance(item.get("statement"), str):
            raise ValueError("Every goal needs a Lean statement.")
        goal_id = item.get("id")
        statement = item.get("statement", "").strip()
        dependencies = item.get("dependencies", [])
        if not isinstance(goal_id, str) or not re.fullmatch("[a-z][a-z0-9_]{0,39}", goal_id) or goal_id in seen:
            raise ValueError("Proof goal IDs must be unique lowercase Lean identifiers.")
        if not statement or len(statement) > 8000 or re.search(
            r"(?m)^\s*(?:(?:import|theorem|lemma|axiom|def|namespace|end)\b|#)|\b(set_option|run_tac|unsafe)\b",
            statement,
        ):
            raise ValueError("Supply a Lean proposition without outer declarations or executable commands.")
        if not isinstance(dependencies, list) or any(not isinstance(dep, str) or dep not in seen for dep in dependencies):
            raise ValueError(f"Goal {goal_id} must depend only on earlier goals.")
        parsed.append({"id": goal_id, "statement": statement, "dependencies": dependencies})
        seen.add(goal_id)
    return parsed


def _proof_body(text: str) -> str:
    body = text.strip()
    fenced = re.fullmatch(r"```(?:lean4?|lean)?\s*\n(.*?)\n```", body, re.S)
    if fenced:
        body = fenced.group(1).strip()
    if body.startswith("by\n") or body.startswith("by "):
        body = body[2:].lstrip()
    if not body or len(body) > 10000 or re.search(
        r"(?im)\b(sorry|admit|set_option|run_tac|unsafe|axiom|def|theorem|lemma|namespace|import|macro|elab|native_decide)\b|^\s*#",
        body,
    ):
        raise ValueError("Model must return only Lean tactics without placeholders or top-level commands.")
    return "\n".join("  " + line for line in body.splitlines())


def _candidate(body: str, lemmas: list[str]) -> str:
    return "import Goal\n" + "\n".join(lemmas) + "\ntheorem amraProof : AMRALock.statement := by\n" + body + "\n"


def _publish_verified(out: Path, goal_id: str, statement: str, prelude: str, candidate: str) -> None:
    target = out / "verified" / goal_id
    target.mkdir(parents=True, exist_ok=True)
    for name, content in (("Goal.lean", goal_source(statement, prelude)), ("Candidate.lean", candidate),
                          ("Verify.lean", VERIFY)):
        (target / name).write_text(content, encoding="utf-8")


def run_locked_proof(
    goals: list[dict], out: Path, *, provider: str, model: str, max_attempts: int,
    time_budget: int, image: str, natural_statement: str = "", prelude: str = "",
) -> dict:
    with _exclusive_run(out):
        return _run_locked_proof(
            goals, out, provider=provider, model=model, max_attempts=max_attempts,
            time_budget=time_budget, image=image, natural_statement=natural_statement, prelude=prelude,
        )


def _run_locked_proof(
    goals: list[dict], out: Path, *, provider: str, model: str, max_attempts: int,
    time_budget: int, image: str, natural_statement: str, prelude: str,
) -> dict:
    if not (1 <= max_attempts <= 20 and 5 <= time_budget <= 18000):
        raise ValueError("Use a bounded run of 1–20 attempts per goal and 5–18000 seconds.")
    endpoint, _ = model_api_settings(provider)
    image_id = resolve_proof_image(image)
    lock = {
        "goals": goals, "natural_statement": natural_statement, "prelude": prelude,
        "provider": provider, "model": model, "endpoint": endpoint, "image": image, "image_id": image_id,
        "lean_version": PINNED_LEAN_VERSION, "max_attempts": max_attempts, "time_budget": time_budget,
    }
    lock_path = out / "statement_lock.json"
    if lock_path.exists():
        if json.loads(lock_path.read_text(encoding="utf-8")) != lock:
            raise ValueError("The locked statement or run configuration changed. Use a new output directory.")
    else:
        _atomic_json(lock_path, lock)
    state_path = out / "proof_run.json"
    state = (
        json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists()
        else {"started_at": time.time(), "goals": {}, "model_calls": 0, "duplicate_attempts": 0}
    )
    prior_elapsed = state.get("elapsed_seconds", 0)
    started = time.monotonic()

    def time_remaining():
        return time_budget - prior_elapsed - (time.monotonic() - started)

    def save_state():
        state["elapsed_seconds"] = round(prior_elapsed + time.monotonic() - started, 3)
        _atomic_json(state_path, state)

    verified_lemmas = {}
    transitive_dependencies = {}
    for goal in goals:
        goal_id, statement = goal["id"], goal["statement"]
        result = state["goals"].setdefault(goal_id, {"attempts": [], "status": "pending"})
        if any(dep not in verified_lemmas for dep in goal["dependencies"]):
            result["status"] = "dependency_blocked"
            continue
        closure = set(goal["dependencies"])
        for dep in goal["dependencies"]:
            closure.update(transitive_dependencies[dep])
        transitive_dependencies[goal_id] = closure
        dependencies = [source for name, source in verified_lemmas.items() if name in closure]
        body = result.get("body")
        if body:
            remaining = time_remaining()
            if remaining < 1:
                result["status"] = "budget_exhausted"
                continue
            candidate = _candidate(body, dependencies)
            verification = verify_proof(
                statement, candidate, prelude=prelude, image=image_id, timeout=min(90, int(remaining)),
            )
            if verification["status"] == "verified":
                _publish_verified(out, goal_id, statement, prelude, candidate)
                verified_lemmas[goal_id] = f"theorem amra_{goal_id} : ({statement}) := by\n{body}\n"
                result["status"] = "verified"
                continue
            result.update(status="verification_failed", verification=verification)
            result.pop("body")
        for previous in result["attempts"]:
            if previous["status"] == "started":
                previous.update(status="interrupted", diagnostics="The previous run stopped during this attempt.")
        for index in range(len(result["attempts"]), max_attempts):
            remaining = time_remaining()
            if remaining < 2:
                result["status"] = "budget_exhausted"
                break
            attempt = {"index": index + 1, "status": "started"}
            result["attempts"].append(attempt)
            state["model_calls"] += 1
            save_state()
            diagnostics = result["attempts"][-2].get("diagnostics", "") if index else ""
            prompt = (
                "Return only Lean 4 tactics for the locked proposition below. "
                "Do not rewrite the statement. Use validated lemmas by name.\n"
                f"Proposition: {statement}\n"
                f"Validated lemmas: {', '.join('amra_' + name for name in goal['dependencies'])}\n"
                f"Previous verifier response: {diagnostics[:2500]}"
            )
            try:
                body = _proof_body(request_proof(prompt, provider=provider, model=model, timeout=remaining))
                digest = hashlib.sha256(body.encode()).hexdigest()
                if any(previous.get("sha256") == digest for previous in result["attempts"][:-1]):
                    state["duplicate_attempts"] += 1
                    attempt.update(status="duplicate", diagnostics="This proof was already checked.")
                    save_state()
                    continue
                attempt["sha256"] = digest
                remaining = time_remaining()
                if remaining < 1:
                    raise ValueError("Proof time budget exhausted before Lean verification.")
                candidate = _candidate(body, dependencies)
                verification = verify_proof(
                    statement, candidate, prelude=prelude, image=image_id, timeout=min(90, int(remaining)),
                )
                attempt.update(verification)
            except KeyboardInterrupt:
                attempt.update(status="interrupted", diagnostics="The run was interrupted during this attempt.")
                save_state()
                raise
            except (OSError, ValueError) as exc:
                attempt.update(status="failed", diagnostics=str(exc)[-4000:])
            if attempt["status"] == "verified":
                verified_lemmas[goal_id] = f"theorem amra_{goal_id} : ({statement}) := by\n{body}\n"
                result.update(status="verified", body=body, verification=attempt)
                _publish_verified(out, goal_id, statement, prelude, candidate)
            else:
                result["status"] = "unresolved"
            save_state()
            if result["status"] == "verified":
                break
    state["status"] = "verified" if len(verified_lemmas) == len(goals) else "unresolved"
    state["verified_count"] = len(verified_lemmas)
    state["total_goals"] = len(goals)
    state["first_attempt_verified"] = sum(
        goal.get("status") == "verified" and len(goal["attempts"]) == 1 for goal in state["goals"].values()
    )
    save_state()
    return state


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--statement", type=Path)
    sources.add_argument("--goals", type=Path)
    sources.add_argument("--benchmark", action="store_true")
    parser.add_argument("--natural-statement", default="")
    parser.add_argument("--prelude", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--provider", choices=PROVIDERS, default="ollama")
    parser.add_argument("--model", default="qwen3:8b")
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--time-budget", type=int, default=600)
    parser.add_argument("--image", default=os.environ.get("AMRA_PROOF_IMAGE", "amra-proof:local"))
    args = parser.parse_args()
    try:
        goals = BENCHMARK_GOALS if args.benchmark else _load_goals(
            args.statement or args.goals, is_plan=args.goals is not None,
        )
        prelude = args.prelude.read_text(encoding="utf-8") if args.prelude else ""
        report = run_locked_proof(
            goals, args.out, provider=args.provider, model=args.model, max_attempts=args.attempts,
            time_budget=args.time_budget, image=args.image, prelude=prelude,
            natural_statement=args.natural_statement,
        )
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps({
        key: report[key] for key in ("status", "verified_count", "model_calls", "duplicate_attempts",
                                     "total_goals", "first_attempt_verified", "elapsed_seconds")
    }))
    return 0 if report["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
