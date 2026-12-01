import os

import pytest

from amra import locked_proof
from amra.lean.independent import PINNED_LEAN_VERSION, verify_proof


@pytest.mark.parametrize(("statement", "proof", "prelude", "expected"), [
    ("True", "theorem amraProof : AMRALock.statement := by trivial", "", "verified"),
    ("True", "theorem amraProof : 0 = 0 := by rfl", "", "Target type differs"),
    ("True", "theorem amraProof : AMRALock.statement := by sorry", "", "sorryAx"),
    ("False", "theorem amraProof : AMRALock.statement := hidden", "axiom hidden : False", "hidden"),
])
def test_independent_lean_rejects_wrong_goals_and_unapproved_dependencies(statement, proof, prelude, expected):
    native = os.getenv("AMRA_TEST_LEAN_BIN")
    image = os.getenv("AMRA_TEST_LEAN_IMAGE")
    if not native and not image:
        pytest.skip("Set AMRA_TEST_LEAN_BIN or AMRA_TEST_LEAN_IMAGE to exercise real Lean.")
    result = verify_proof(
        statement, f"import Goal\n{proof}\n", prelude=prelude,
        version=os.getenv("AMRA_TEST_LEAN_VERSION", PINNED_LEAN_VERSION),
        trusted_lean=[native] if native else None, image=image or "amra-proof:local",
    )
    if expected == "verified":
        assert result["status"] == "verified", result
    else:
        assert result["status"] == "failed" and expected in result["diagnostics"], result


def test_independent_lean_uses_pinned_mathlib():
    image = os.getenv("AMRA_TEST_LEAN_IMAGE")
    if not image or not os.getenv("AMRA_TEST_MATHLIB"):
        pytest.skip("Requires the AMRA mathlib container.")
    result = verify_proof(
        "∀ a b : Nat, a + b = b + a",
        "import Goal\ntheorem amraProof : AMRALock.statement := Nat.add_comm\n",
        prelude="import Mathlib.Data.Nat.Basic", image=image,
    )
    assert result["status"] == "verified", result


def test_locked_goals_resume_and_reverify_without_repeating_model_call(tmp_path, monkeypatch):
    goals = [
        {"id": "first", "statement": "True", "dependencies": []},
        {"id": "second", "statement": "True", "dependencies": ["first"]},
    ]
    monkeypatch.setattr(locked_proof, "resolve_proof_image", lambda _: "sha256:" + "a" * 64)
    calls = []

    def answer(prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return "trivial"

    monkeypatch.setattr(locked_proof, "request_proof", answer)
    monkeypatch.setattr(locked_proof, "verify_proof", lambda *args, **kwargs: {"status": "verified"})
    kwargs = {"provider": "ollama", "model": "local-test", "max_attempts": 2, "time_budget": 120, "image": "test"}
    with pytest.raises(KeyboardInterrupt):
        locked_proof.run_locked_proof(goals, tmp_path, **kwargs)
    state = locked_proof.run_locked_proof(goals, tmp_path, **kwargs)
    assert state["status"] == "verified"
    assert len(calls) == 3
    assert "amra_first" in (tmp_path / "verified/second/Candidate.lean").read_text()
    assert (tmp_path / "verified/second/Verify.lean").is_file()
    with pytest.raises(ValueError, match="locked statement"):
        locked_proof.run_locked_proof([dict(goals[0], statement="False"), goals[1]], tmp_path, **kwargs)


def test_duplicate_failed_tactics_are_not_sent_to_lean_again(tmp_path, monkeypatch):
    goals = [{"id": "target", "statement": "True", "dependencies": []}]
    monkeypatch.setattr(locked_proof, "resolve_proof_image", lambda _: "sha256:" + "a" * 64)
    monkeypatch.setattr(locked_proof, "request_proof", lambda *args, **kwargs: "rfl")
    invocations = []

    def failure(*args, **kwargs):
        invocations.append(args)
        return {"status": "failed", "diagnostics": "rfl does not close the goal"}

    monkeypatch.setattr(locked_proof, "verify_proof", failure)
    result = locked_proof.run_locked_proof(
        goals, tmp_path, provider="ollama", model="local-test", max_attempts=2, time_budget=20, image="test",
    )
    assert result["duplicate_attempts"] == 1
    assert result["status"] == "unresolved"
    assert len(invocations) == 1
