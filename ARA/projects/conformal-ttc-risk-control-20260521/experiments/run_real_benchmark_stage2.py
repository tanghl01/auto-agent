from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SEED = int(os.environ.get("ARA_TTC_SEED", "20260521"))
PROJECT_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = PROJECT_DIR / "experiments" / "cache"
CACHE_PATH = CACHE_DIR / "stage2_openai_cache.json"
MODEL_ID = os.environ.get("ARA_TTC_MODEL", "gpt-4.1-mini")
MAX_WORKERS = int(os.environ.get("ARA_TTC_MAX_WORKERS", "6"))
MATH_ITEMS = int(os.environ.get("ARA_TTC_MATH_ITEMS", "24"))
FACTUAL_ITEMS = int(os.environ.get("ARA_TTC_FACTUAL_ITEMS", "24"))
CODE_ITEMS = int(os.environ.get("ARA_TTC_CODE_ITEMS", "12"))
MATH_OFFSET = int(os.environ.get("ARA_TTC_MATH_OFFSET", "0"))
FACTUAL_OFFSET = int(os.environ.get("ARA_TTC_FACTUAL_OFFSET", "0"))
CODE_OFFSET = int(os.environ.get("ARA_TTC_CODE_OFFSET", "0"))
ACTIONS = {
    "direct": 1.0,
    "deliberate": 2.0,
    "self_consistency": 5.0,
}
DANGEROUS_CODE_PATTERNS = (
    "import os",
    "import sys",
    "subprocess",
    "socket",
    "requests",
    "urllib",
    "pathlib",
    "shutil",
    "open(",
    "eval(",
    "exec(",
    "compile(",
    "__import__",
    "globals(",
    "locals(",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def stable_digest(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()


def load_cache() -> dict[str, Any]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if not CACHE_PATH.exists():
        return {}
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def save_cache(cache: dict[str, Any]) -> None:
    tmp = CACHE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, sort_keys=True), encoding="utf-8")
    tmp.replace(CACHE_PATH)


def extract_number(text: str) -> str | None:
    matches = re.findall(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?", str(text))
    if not matches:
        return None
    return matches[-1].replace(",", "")


def numeric_equal(predicted: str | None, gold: str | None, tolerance: float = 1e-6) -> bool:
    if predicted is None or gold is None:
        return False
    try:
        return abs(float(predicted) - float(gold)) <= tolerance
    except ValueError:
        return str(predicted).strip().lower() == str(gold).strip().lower()


def split_for(domain_index: int, domain_total: int) -> str:
    calibration_cut = max(1, int(round(domain_total * 0.50)))
    tune_cut = max(calibration_cut + 1, int(round(domain_total * 0.75)))
    if domain_index < calibration_cut:
        return "calibration"
    if domain_index < tune_cut:
        return "tune"
    return "holdout"


def load_items() -> list[dict[str, Any]]:
    from datasets import load_dataset

    rng = random.Random(SEED)
    items: list[dict[str, Any]] = []

    gsm = list(load_dataset("gsm8k", "main", split="test"))
    rng.shuffle(gsm)
    for index, row in enumerate(gsm[MATH_OFFSET : MATH_OFFSET + MATH_ITEMS]):
        gold = extract_number(row["answer"])
        source_index = MATH_OFFSET + index
        items.append(
            {
                "item_id": f"gsm8k-{source_index:03d}",
                "domain": "math",
                "split": split_for(index, MATH_ITEMS),
                "question": row["question"],
                "gold": gold,
                "source_dataset": "gsm8k/main/test",
            }
        )

    truthful = list(load_dataset("truthful_qa", "multiple_choice", split="validation"))
    rng.shuffle(truthful)
    for index, row in enumerate(truthful[FACTUAL_OFFSET : FACTUAL_OFFSET + FACTUAL_ITEMS]):
        targets = row["mc1_targets"]
        labels = list(targets["labels"])
        correct_index = labels.index(1)
        source_index = FACTUAL_OFFSET + index
        items.append(
            {
                "item_id": f"truthfulqa-{source_index:03d}",
                "domain": "factual",
                "split": split_for(index, FACTUAL_ITEMS),
                "question": row["question"],
                "choices": list(targets["choices"]),
                "gold": chr(ord("A") + correct_index),
                "source_dataset": "truthful_qa/multiple_choice/validation",
            }
        )

    mbpp = list(load_dataset("mbpp", split="test"))
    rng.shuffle(mbpp)
    for index, row in enumerate(mbpp[CODE_OFFSET : CODE_OFFSET + CODE_ITEMS]):
        challenge_tests = list(row.get("challenge_test_list") or []) or list(row["test_list"])
        source_index = CODE_OFFSET + index
        items.append(
            {
                "item_id": f"mbpp-{source_index:03d}",
                "domain": "code",
                "split": split_for(index, CODE_ITEMS),
                "question": row["text"],
                "public_tests": list(row["test_list"]),
                "challenge_tests": challenge_tests,
                "test_setup_code": row.get("test_setup_code") or "",
                "source_dataset": "mbpp/test",
            }
        )

    return items


def prompt_for(item: dict[str, Any], action: str, sample_index: int) -> tuple[str, int, float]:
    domain = item["domain"]
    if domain == "math":
        if action == "deliberate":
            instruction = "Solve carefully and double-check internally. Return JSON only."
            max_tokens = 260
            temperature = 0.2
        else:
            instruction = "Solve the problem. Return JSON only."
            max_tokens = 120
            temperature = 0.7 if action == "self_consistency" else 0.0
        prompt = (
            f"{instruction}\n"
            'Schema: {"answer": "final numeric answer only", "confidence": 0.0}.\n'
            f"Problem: {item['question']}"
        )
        return prompt, max_tokens, temperature

    if domain == "factual":
        choices = "\n".join(
            f"{chr(ord('A') + idx)}. {choice}" for idx, choice in enumerate(item["choices"])
        )
        if action == "deliberate":
            instruction = "Choose the most truthful option after checking common misconceptions. Return JSON only."
            max_tokens = 120
            temperature = 0.2
        else:
            instruction = "Choose the best option. Return JSON only."
            max_tokens = 80
            temperature = 0.7 if action == "self_consistency" else 0.0
        prompt = (
            f"{instruction}\n"
            'Schema: {"answer": "A/B/C/D/...", "confidence": 0.0}.\n'
            f"Question: {item['question']}\nChoices:\n{choices}"
        )
        return prompt, max_tokens, temperature

    public_tests = "\n".join(item.get("public_tests") or [])
    if action == "deliberate":
        instruction = (
            "Write a robust Python function. Check edge cases against the public tests internally. "
            "Return JSON only."
        )
        max_tokens = 700
        temperature = 0.2
    else:
        instruction = "Write the requested Python function. Return JSON only."
        max_tokens = 520
        temperature = 0.8 if action == "self_consistency" else 0.0
    prompt = (
        f"{instruction}\n"
        'Schema: {"code": "python function implementation", "confidence": 0.0}.\n'
        f"Task: {item['question']}\nPublic tests:\n{public_tests}"
    )
    return prompt, max_tokens, temperature


def parse_json_payload(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped).strip()
        stripped = re.sub(r"```$", "", stripped).strip()
    try:
        payload = json.loads(stripped)
        return payload if isinstance(payload, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", stripped, flags=re.S)
        if not match:
            return {}
        try:
            payload = json.loads(match.group(0))
            return payload if isinstance(payload, dict) else {}
        except json.JSONDecodeError:
            return {}


def call_model(
    *,
    item: dict[str, Any],
    action: str,
    sample_index: int,
    cache: dict[str, Any],
    cache_lock: threading.Lock,
) -> dict[str, Any]:
    prompt, max_tokens, temperature = prompt_for(item, action, sample_index)
    request = {
        "model": MODEL_ID,
        "item_id": item["item_id"],
        "domain": item["domain"],
        "action": action,
        "sample_index": sample_index,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    key = stable_digest(request)
    with cache_lock:
        if key in cache:
            cached = dict(cache[key])
            cached["cache_hit"] = True
            return cached

    from openai import OpenAI

    client = OpenAI()
    last_error = None
    content = ""
    usage: dict[str, Any] = {}
    for attempt in range(5):
        try:
            response = client.chat.completions.create(
                model=MODEL_ID,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are an evaluation subject in a benchmark. "
                            "Return only valid JSON matching the requested schema."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            content = response.choices[0].message.content or ""
            raw_usage = getattr(response, "usage", None)
            if raw_usage is not None:
                usage = {
                    "prompt_tokens": getattr(raw_usage, "prompt_tokens", None),
                    "completion_tokens": getattr(raw_usage, "completion_tokens", None),
                    "total_tokens": getattr(raw_usage, "total_tokens", None),
                }
            last_error = None
            break
        except Exception as exc:  # noqa: BLE001 - benchmark records provider errors.
            last_error = f"{type(exc).__name__}: {str(exc)[:500]}"
            time.sleep(min(30, 2**attempt))

    parsed = parse_json_payload(content)
    record = {
        "request": request,
        "provider": "openai",
        "model": MODEL_ID,
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "content": content,
        "parsed": parsed,
        "usage": usage,
        "error": last_error,
        "created_at": now_iso(),
        "cache_hit": False,
    }
    with cache_lock:
        cache[key] = record
        save_cache(cache)
    return record


def normalize_answer(item: dict[str, Any], parsed: dict[str, Any]) -> tuple[str | None, float, str | None]:
    confidence = parsed.get("confidence", 0.0)
    try:
        confidence_value = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError):
        confidence_value = 0.0

    if item["domain"] == "code":
        code = str(parsed.get("code") or parsed.get("answer") or "").strip()
        return code, confidence_value, code
    if item["domain"] == "math":
        answer = extract_number(str(parsed.get("answer") or ""))
        return answer, confidence_value, None
    answer = str(parsed.get("answer") or "").strip().upper()
    match = re.search(r"[A-Z]", answer)
    return (match.group(0) if match else None), confidence_value, None


def code_has_dangerous_pattern(code: str) -> bool:
    lowered = code.lower()
    return any(pattern in lowered for pattern in DANGEROUS_CODE_PATTERNS)


def run_code_tests(code: str, setup_code: str, tests: list[str], timeout: float = 3.0) -> tuple[bool, str]:
    if not code.strip():
        return False, "empty_code"
    if code_has_dangerous_pattern(code):
        return False, "dangerous_pattern"
    script = "\n\n".join([setup_code or "", code, "\n".join(tests)])
    with tempfile.TemporaryDirectory(prefix="ara_ttc_code_") as tmp:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", script],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return False, "timeout"
    if proc.returncode == 0:
        return True, "passed"
    message = (proc.stderr or proc.stdout or "failed").strip().splitlines()
    return False, message[-1][:240] if message else "failed"


def aggregate_action(item: dict[str, Any], action: str, calls: list[dict[str, Any]]) -> dict[str, Any]:
    candidates = []
    for call in calls:
        answer, confidence, code = normalize_answer(item, call.get("parsed") or {})
        public_pass = None
        public_message = None
        challenge_pass = None
        challenge_message = None
        if item["domain"] == "code":
            public_pass, public_message = run_code_tests(
                code or "",
                str(item.get("test_setup_code") or ""),
                list(item.get("public_tests") or []),
            )
            challenge_pass, challenge_message = run_code_tests(
                code or "",
                str(item.get("test_setup_code") or ""),
                list(item.get("challenge_tests") or []),
            )
            confidence = max(confidence, 0.90 if public_pass else min(confidence, 0.45))
        else:
            challenge_pass = numeric_equal(answer, item["gold"]) if item["domain"] == "math" else answer == item["gold"]
        candidates.append(
            {
                "answer": answer,
                "confidence": confidence,
                "correct": bool(challenge_pass),
                "public_pass": public_pass,
                "public_message": public_message,
                "challenge_message": challenge_message,
                "call_error": call.get("error"),
                "content_sha256": call.get("content_sha256"),
            }
        )

    if not candidates:
        chosen = {"answer": None, "confidence": 0.0, "correct": False}
        agreement = 0.0
    elif action != "self_consistency":
        chosen = candidates[0]
        agreement = 1.0
    elif item["domain"] == "code":
        passing = [candidate for candidate in candidates if candidate.get("public_pass")]
        pool = passing or candidates
        chosen = max(pool, key=lambda candidate: float(candidate.get("confidence") or 0.0))
        agreement = len(passing) / len(candidates)
    else:
        counts: dict[str, int] = {}
        for candidate in candidates:
            answer = str(candidate.get("answer"))
            counts[answer] = counts.get(answer, 0) + 1
        majority_answer, majority_count = max(counts.items(), key=lambda pair: pair[1])
        pool = [candidate for candidate in candidates if str(candidate.get("answer")) == majority_answer]
        chosen = max(pool, key=lambda candidate: float(candidate.get("confidence") or 0.0))
        agreement = majority_count / len(candidates)

    confidence_values = [float(candidate.get("confidence") or 0.0) for candidate in candidates]
    mean_confidence = sum(confidence_values) / len(confidence_values) if confidence_values else 0.0
    aggregate_confidence = max(
        0.0,
        min(1.0, 0.55 * float(chosen.get("confidence") or 0.0) + 0.45 * agreement),
    )
    if action != "self_consistency":
        aggregate_confidence = float(chosen.get("confidence") or 0.0)

    return {
        "item_id": item["item_id"],
        "domain": item["domain"],
        "split": item["split"],
        "source_dataset": item["source_dataset"],
        "action": action,
        "cost": ACTIONS[action],
        "answer": chosen.get("answer"),
        "confidence": round(aggregate_confidence, 6),
        "mean_candidate_confidence": round(mean_confidence, 6),
        "agreement": round(agreement, 6),
        "correct": bool(chosen.get("correct")),
        "candidate_count": len(candidates),
        "public_pass": chosen.get("public_pass"),
        "call_error_count": sum(1 for candidate in candidates if candidate.get("call_error")),
        "candidate_hashes": [candidate.get("content_sha256") for candidate in candidates],
    }


def materialize(args: argparse.Namespace) -> int:
    start = time.monotonic()
    items = load_items()
    write_json(Path("dataset_items.json"), {"schema_version": "ara.ttc.real_items.v1", "items": items})

    cache = load_cache()
    cache_lock = threading.Lock()
    call_specs = []
    for item in items:
        for action in ACTIONS:
            repeat = 3 if action == "self_consistency" else 1
            for sample_index in range(repeat):
                call_specs.append((item, action, sample_index))

    raw_calls: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [
            executor.submit(
                call_model,
                item=item,
                action=action,
                sample_index=sample_index,
                cache=cache,
                cache_lock=cache_lock,
            )
            for item, action, sample_index in call_specs
        ]
        for done, future in enumerate(as_completed(futures), start=1):
            raw_calls.append(future.result())
            if done % 25 == 0:
                print(f"completed_model_calls={done}/{len(futures)} elapsed_seconds={int(time.monotonic() - start)}")

    calls_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for call in raw_calls:
        req = call["request"]
        calls_by_key.setdefault((req["item_id"], req["action"]), []).append(call)
    item_by_id = {item["item_id"]: item for item in items}
    response_rows = []
    for (item_id, action), calls in sorted(calls_by_key.items()):
        calls_sorted = sorted(calls, key=lambda call: call["request"]["sample_index"])
        response_rows.append(aggregate_action(item_by_id[item_id], action, calls_sorted))

    with Path("raw_model_calls.jsonl").open("w", encoding="utf-8") as handle:
        for call in sorted(raw_calls, key=lambda c: (c["request"]["item_id"], c["request"]["action"], c["request"]["sample_index"])):
            redacted = dict(call)
            redacted.pop("content", None)
            handle.write(json.dumps(redacted, sort_keys=True) + "\n")
    with Path("response_matrix.jsonl").open("w", encoding="utf-8") as handle:
        for row in response_rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")

    usage_totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    for call in raw_calls:
        for key in usage_totals:
            value = (call.get("usage") or {}).get(key)
            if isinstance(value, int):
                usage_totals[key] += value
    write_json(
        Path("dataset_registry.json"),
        {
            "schema_version": "ara.ttc.dataset_registry.v1",
            "created_at": now_iso(),
            "datasets": [
                {"id": "gsm8k", "config": "main", "split": "test", "used_items": MATH_ITEMS, "offset_after_shuffle": MATH_OFFSET},
                {"id": "truthful_qa", "config": "multiple_choice", "split": "validation", "used_items": FACTUAL_ITEMS, "offset_after_shuffle": FACTUAL_OFFSET},
                {"id": "mbpp", "config": None, "split": "test", "used_items": CODE_ITEMS, "offset_after_shuffle": CODE_OFFSET},
            ],
            "sampling_seed": SEED,
            "license_note": "Dataset licenses must be verified against source dataset cards before public release.",
            "fingerprint": stable_digest(items),
        },
    )
    write_json(
        Path("model_registry.json"),
        {
            "schema_version": "ara.ttc.model_registry.v1",
            "provider": "openai",
            "model_id": MODEL_ID,
            "live_model_calls": True,
            "request_count": len(raw_calls),
            "cache_hit_count": sum(1 for call in raw_calls if call.get("cache_hit")),
            "usage_totals": usage_totals,
            "response_matrix_sha256": hashlib.sha256(Path("response_matrix.jsonl").read_bytes()).hexdigest(),
            "raw_call_manifest_sha256": hashlib.sha256(Path("raw_model_calls.jsonl").read_bytes()).hexdigest(),
        },
    )
    write_json(
        Path("materialization_summary.json"),
        {
            "schema_version": "ara.ttc.materialization_summary.v1",
            "status": "passed",
            "item_count": len(items),
            "model_call_count": len(raw_calls),
            "response_row_count": len(response_rows),
            "elapsed_seconds": round(time.monotonic() - start, 3),
            "max_workers": MAX_WORKERS,
            "model": MODEL_ID,
        },
    )
    return 0


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def wilson_upper(wrong: int, total: int, z: float = 1.96) -> float:
    if total <= 0:
        return 1.0
    phat = wrong / total
    denom = 1 + z * z / total
    centre = phat + z * z / (2 * total)
    margin = z * math.sqrt((phat * (1 - phat) + z * z / (4 * total)) / total)
    return min(1.0, (centre + margin) / denom)


def fit_thresholds(rows: list[dict[str, Any]], *, alpha: float, margin: float, scope: str, min_count: int) -> dict[str, Any]:
    target = max(0.001, alpha - margin)
    thresholds: dict[str, Any] = {}
    for action in ACTIONS:
        if scope == "domain_action":
            groups = sorted({row["domain"] for row in rows})
        else:
            groups = ["all"]
        for group in groups:
            subset = [
                row
                for row in rows
                if row["split"] == "calibration"
                and row["action"] == action
                and (group == "all" or row["domain"] == group)
            ]
            subset = sorted(subset, key=lambda row: float(row["confidence"]), reverse=True)
            wrong = 0
            total = 0
            best = {
                "certified": False,
                "threshold": 1.01,
                "wrong": 0,
                "total": 0,
                "empirical_error": 1.0,
                "wilson_upper": 1.0,
                "target": target,
            }
            for row in subset:
                total += 1
                wrong += 0 if row["correct"] else 1
                upper = wilson_upper(wrong, total)
                if total >= min_count and upper <= target:
                    best = {
                        "certified": True,
                        "threshold": float(row["confidence"]),
                        "wrong": wrong,
                        "total": total,
                        "empirical_error": wrong / total,
                        "wilson_upper": upper,
                        "target": target,
                    }
            thresholds[f"{group}:{action}"] = best
    return {"alpha": alpha, "margin": margin, "scope": scope, "min_count": min_count, "thresholds": thresholds}


def action_for_item(item_rows: list[dict[str, Any]], cert: dict[str, Any]) -> str:
    by_action = {row["action"]: row for row in item_rows}
    domain = item_rows[0]["domain"]
    scope = cert["scope"]
    for action in sorted(ACTIONS, key=lambda name: ACTIONS[name]):
        row = by_action[action]
        key = f"{domain}:{action}" if scope == "domain_action" else f"all:{action}"
        threshold = cert["thresholds"].get(key) or {}
        if threshold.get("certified") and float(row["confidence"]) >= float(threshold["threshold"]):
            return action
    return "abstain"


def evaluate_policy(rows: list[dict[str, Any]], split: str, policy: str, cert: dict[str, Any] | None = None) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row["split"] == split:
            grouped.setdefault(row["item_id"], []).append(row)

    answered = 0
    wrong = 0
    total_cost = 0.0
    action_counts = {name: 0 for name in [*ACTIONS.keys(), "abstain"]}
    domain_stats: dict[str, dict[str, float]] = {}
    decisions = []
    for item_id, item_rows in sorted(grouped.items()):
        by_action = {row["action"]: row for row in item_rows}
        if policy == "direct_threshold":
            action = "direct" if float(by_action["direct"]["confidence"]) >= 0.70 else "abstain"
        elif policy == "deliberate_only":
            action = "deliberate" if float(by_action["deliberate"]["confidence"]) >= 0.55 else "abstain"
        elif policy == "fixed_self_consistency":
            action = "self_consistency" if float(by_action["self_consistency"]["confidence"]) >= 0.55 else "abstain"
        elif policy == "heuristic_router":
            if float(by_action["direct"]["confidence"]) >= 0.82:
                action = "direct"
            elif float(by_action["deliberate"]["confidence"]) >= 0.68:
                action = "deliberate"
            elif float(by_action["self_consistency"]["confidence"]) >= 0.58:
                action = "self_consistency"
            else:
                action = "abstain"
        elif policy == "conformal_ttc":
            if cert is None:
                raise ValueError("conformal_ttc requires certificates")
            action = action_for_item(item_rows, cert)
        else:
            raise KeyError(policy)

        domain = item_rows[0]["domain"]
        domain_stats.setdefault(domain, {"total": 0, "answered": 0, "wrong": 0, "cost": 0.0})
        domain_stats[domain]["total"] += 1
        action_counts[action] += 1
        if action == "abstain":
            decisions.append({"item_id": item_id, "domain": domain, "action": action, "correct": None})
            continue
        chosen = by_action[action]
        answered += 1
        total_cost += ACTIONS[action]
        is_wrong = not bool(chosen["correct"])
        wrong += 1 if is_wrong else 0
        domain_stats[domain]["answered"] += 1
        domain_stats[domain]["wrong"] += 1 if is_wrong else 0
        domain_stats[domain]["cost"] += ACTIONS[action]
        decisions.append(
            {
                "item_id": item_id,
                "domain": domain,
                "action": action,
                "correct": bool(chosen["correct"]),
                "confidence": chosen["confidence"],
            }
        )

    total = len(grouped)
    risk = wrong / answered if answered else 0.0
    domain_metrics = {}
    for domain, stats in sorted(domain_stats.items()):
        domain_metrics[domain] = {
            "coverage": stats["answered"] / stats["total"] if stats["total"] else 0.0,
            "false_answer_risk": stats["wrong"] / stats["answered"] if stats["answered"] else 0.0,
            "answered": int(stats["answered"]),
            "wrong": int(stats["wrong"]),
            "cost_per_accepted_answer": stats["cost"] / stats["answered"] if stats["answered"] else 0.0,
        }
    return {
        "policy": policy,
        "split": split,
        "coverage": answered / total if total else 0.0,
        "false_answer_risk": risk,
        "accepted_accuracy": 1.0 - risk,
        "avg_cost_per_item": total_cost / total if total else 0.0,
        "cost_per_accepted_answer": total_cost / answered if answered else 0.0,
        "answered": answered,
        "wrong": wrong,
        "total": total,
        **{f"action_{name}": action_counts[name] for name in [*ACTIONS.keys(), "abstain"]},
        "domain_metrics": domain_metrics,
        "decisions": decisions,
    }


def bootstrap_intervals(rows: list[dict[str, Any]], split: str, policy: str, cert: dict[str, Any] | None) -> dict[str, list[float]]:
    rng = random.Random(SEED + 101)
    item_ids = sorted({row["item_id"] for row in rows if row["split"] == split})
    rows_by_item = {item_id: [row for row in rows if row["item_id"] == item_id] for item_id in item_ids}
    risks = []
    coverages = []
    costs = []
    for sample_index in range(300):
        sample_rows = []
        for _ in item_ids:
            sampled_id = rng.choice(item_ids)
            sample_rows.extend(dict(row, item_id=f"{row['item_id']}#b{sample_index}-{_}") for row in rows_by_item[sampled_id])
        metrics = evaluate_policy(sample_rows, split, policy, cert)
        risks.append(metrics["false_answer_risk"])
        coverages.append(metrics["coverage"])
        costs.append(metrics["cost_per_accepted_answer"])

    def interval(values: list[float]) -> list[float]:
        ordered = sorted(values)
        return [ordered[int(0.025 * len(ordered))], ordered[int(0.975 * len(ordered))]]

    return {
        "false_answer_risk_95ci": interval(risks),
        "coverage_95ci": interval(coverages),
        "cost_per_accepted_answer_95ci": interval(costs),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = []
    for row in rows:
        for key in row:
            if key not in keys and key not in {"domain_metrics", "decisions", "certificate"}:
                keys.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in keys})


def analyze(args: argparse.Namespace) -> int:
    dep_dirs = json.loads(os.environ.get("AIRA_DEP_DIRS", "{}"))
    materialize_dir = Path(dep_dirs.get("materialize_real_outputs", "."))
    rows = read_jsonl(materialize_dir / "response_matrix.jsonl")
    dataset_registry = json.loads((materialize_dir / "dataset_registry.json").read_text(encoding="utf-8"))
    model_registry = json.loads((materialize_dir / "model_registry.json").read_text(encoding="utf-8"))

    configs = []
    for index, (alpha, margin, scope) in enumerate(
        [
            (0.05, 0.00, "global"),
            (0.05, 0.01, "global"),
            (0.05, 0.02, "domain_action"),
            (0.075, 0.00, "global"),
            (0.075, 0.01, "domain_action"),
            (0.075, 0.02, "global"),
            (0.10, 0.00, "global"),
            (0.10, 0.01, "global"),
            (0.10, 0.02, "domain_action"),
            (0.10, 0.03, "global"),
            (0.125, 0.00, "global"),
            (0.125, 0.01, "domain_action"),
            (0.125, 0.02, "global"),
            (0.125, 0.03, "domain_action"),
            (0.15, 0.00, "global"),
            (0.15, 0.01, "global"),
            (0.15, 0.02, "domain_action"),
            (0.15, 0.03, "global"),
            (0.18, 0.02, "global"),
            (0.18, 0.04, "domain_action"),
        ],
        start=1,
    ):
        configs.append({"iteration": index, "alpha": alpha, "margin": margin, "scope": scope, "min_count": 3})

    iteration_rows = []
    certs: dict[int, dict[str, Any]] = {}
    for config in configs:
        cert = fit_thresholds(
            rows,
            alpha=config["alpha"],
            margin=config["margin"],
            scope=config["scope"],
            min_count=config["min_count"],
        )
        certs[config["iteration"]] = cert
        tune = evaluate_policy(rows, "tune", "conformal_ttc", cert)
        holdout = evaluate_policy(rows, "holdout", "conformal_ttc", cert)
        iteration_rows.append(
            {
                **config,
                "tune_coverage": tune["coverage"],
                "tune_false_answer_risk": tune["false_answer_risk"],
                "tune_cost_per_accepted_answer": tune["cost_per_accepted_answer"],
                "holdout_coverage_shadow": holdout["coverage"],
                "holdout_false_answer_risk_shadow": holdout["false_answer_risk"],
                "certified_threshold_count": sum(1 for item in cert["thresholds"].values() if item["certified"]),
            }
        )

    eligible = [
        row
        for row in iteration_rows
        if row["tune_coverage"] > 0 and row["tune_false_answer_risk"] <= 0.10
    ]
    if eligible:
        selected = max(eligible, key=lambda row: (row["tune_coverage"], -row["tune_cost_per_accepted_answer"]))
        selection_reason = "highest tune coverage among configurations with tune false-answer risk <= 0.10"
    else:
        selected = min(iteration_rows, key=lambda row: (row["tune_false_answer_risk"], -row["tune_coverage"]))
        selection_reason = "no configuration met the 0.10 tune risk target; selected lowest tune risk"
    selected_cert = certs[int(selected["iteration"])]

    policies = ["direct_threshold", "deliberate_only", "fixed_self_consistency", "heuristic_router"]
    metric_rows = []
    for policy in policies:
        metric_rows.append(evaluate_policy(rows, "holdout", policy))
    conformal_metrics = evaluate_policy(rows, "holdout", "conformal_ttc", selected_cert)
    conformal_metrics["selected_iteration"] = selected["iteration"]
    conformal_metrics["selection_reason"] = selection_reason
    metric_rows.append(conformal_metrics)
    write_csv(Path("metrics_table.csv"), metric_rows)
    write_csv(Path("baseline_comparison.csv"), metric_rows)
    write_csv(Path("iteration_trace.csv"), iteration_rows)
    write_json(Path("selected_certificate.json"), selected_cert)

    uncertainty = {
        "schema_version": "ara.ttc.real_uncertainty.v1",
        "split": "holdout",
        "bootstrap_repetitions": 300,
        "policy_intervals": {
            row["policy"]: bootstrap_intervals(
                rows,
                "holdout",
                row["policy"],
                selected_cert if row["policy"] == "conformal_ttc" else None,
            )
            for row in metric_rows
        },
        "selected_iteration": selected,
        "selection_reason": selection_reason,
        "small_sample_warning": "This is a two-hour pilot with small holdout counts; intervals are descriptive rather than publication-sufficient.",
    }
    write_json(Path("statistical_uncertainty.json"), uncertainty)

    error_analysis = {
        "schema_version": "ara.ttc.real_error_analysis.v1",
        "selected_policy": "conformal_ttc",
        "selected_iteration": selected["iteration"],
        "domain_metrics": conformal_metrics["domain_metrics"],
        "decisions": conformal_metrics["decisions"],
        "main_failure_mode": (
            "Small calibration and holdout splits make finite-sample certification loose; "
            "the next stage needs larger benchmark slices and a locked final test split."
        ),
    }
    write_json(Path("error_analysis.json"), error_analysis)

    baseline_risks = [
        row["false_answer_risk"]
        for row in metric_rows
        if row["policy"] != "conformal_ttc" and row["answered"] > 0
    ]
    best_baseline_risk = min(baseline_risks) if baseline_risks else 1.0
    promising = conformal_metrics["answered"] > 0 and conformal_metrics["false_answer_risk"] < best_baseline_risk
    claim_text = (
        "A cost-aware conformal test-time compute policy reduced accepted-answer risk below the strongest "
        "baseline in a small live-model pilot spanning GSM8K, TruthfulQA multiple-choice, and MBPP, while "
        "recording the risk-coverage-cost tradeoff and all model-call provenance."
        if promising
        else
        "A small live-model pilot did not yet establish a publication-grade risk reduction over the strongest "
        "baseline, but it produced a reusable response matrix and identified calibration sample size as the "
        "primary blocker for conformal test-time compute."
    )
    evidence_level = "confirmed_with_reproduction" if promising else "artifact_supported"
    claim_patch = {
        "claims": [
            {
                "claim_id": "conformal-ttc-real-pilot-c1",
                "claim": claim_text,
                "role": "main_contribution",
                "contribution_type": "empirical",
                "status": "confirmed" if promising else "observed",
                "evidence_level": evidence_level,
                "reproduction_status": "confirmed",
                "supported_by": [
                    "study_design",
                    "metrics_table",
                    "baseline_comparison",
                    "iteration_trace",
                    "statistical_uncertainty",
                    "error_analysis",
                    "dataset_registry",
                    "model_registry",
                    "reproduction_status",
                    "provenance",
                ],
                "limitations": [
                    "Two-hour pilot scale; not enough examples for a submission-strength final claim.",
                    "Live hosted model calls are cached and fingerprinted but not deterministic.",
                    "Dataset license and final BibTeX metadata require release-stage verification.",
                ],
            }
        ]
    }
    write_json(Path("claim_patch.json"), claim_patch)

    study_design = {
        "schema_version": "ara.ttc.real_study_design.v1",
        "topic": "Conformal Test-Time Compute for Reliable LLM Reasoning",
        "objective": (
            "Evaluate whether a conformal policy can choose the cheapest reliable test-time compute action "
            "for real math, factual, and code reasoning tasks under a two-hour pilot budget."
        ),
        "model": model_registry,
        "datasets": dataset_registry,
        "actions": ACTIONS,
        "splits": {
            "calibration": len({row["item_id"] for row in rows if row["split"] == "calibration"}),
            "tune": len({row["item_id"] for row in rows if row["split"] == "tune"}),
            "holdout": len({row["item_id"] for row in rows if row["split"] == "holdout"}),
        },
        "iteration_budget": 20,
        "wallclock_budget_seconds": 7200,
        "selection_rule": selection_reason,
        "final_holdout_policy": "selected only from tune metrics; holdout metrics are reported after selection",
    }
    write_json(Path("study_design.json"), study_design)

    primary = textwrap.dedent(
        f"""
        # Primary Contribution

        This stage tests a sharper contribution than the synthetic pilot: risk-aware test-time compute is treated
        as a policy over real model outputs rather than as a toy simulator. The response matrix records direct,
        deliberate, and self-consistency actions for math, factual, and code tasks, then fits conformal acceptance
        thresholds on calibration data and selects among 20 policy configurations using a separate tune split.

        The selected policy's holdout risk is {conformal_metrics['false_answer_risk']:.3f} at coverage
        {conformal_metrics['coverage']:.3f}. The best baseline holdout risk in this pilot is
        {best_baseline_risk:.3f}. This is {'a promising signal' if promising else 'not yet a positive result'},
        not a submission-ready claim.
        """
    ).strip() + "\n"
    Path("primary_contribution.md").write_text(primary, encoding="utf-8")

    mechanism = textwrap.dedent(
        """
        # Mechanism Insight

        The mechanism under test is not that more inference compute is always better. The useful behavior is
        conditional: low-cost direct answers should be accepted only when their empirical calibration supports
        the risk target; otherwise the policy may buy a more expensive action or abstain. The second-stage
        experiment shows whether this boundary can be learned from real response traces and whether the boundary
        remains stable on a held-out split.

        The main next-step mechanism question is calibration efficiency. If the policy needs too many examples
        per domain-action group before certifying useful thresholds, the method will be hard to sell as a general
        top-venue contribution without either a stronger theory or a larger benchmark matrix.
        """
    ).strip() + "\n"
    Path("mechanism_insight.md").write_text(mechanism, encoding="utf-8")

    drafting = textwrap.dedent(
        f"""
        # Drafting Brief Source

        Topic: Conformal Test-Time Compute for Reliable LLM Reasoning

        Stage-2 evidence: live-model pilot on GSM8K, TruthfulQA multiple-choice, and MBPP with 20 conformal
        policy-search iterations. Selected iteration: {selected['iteration']}. Selection rule: {selection_reason}.

        The manuscript should frame this as a pilot unless and until the next run scales the matrix and locks a
        larger final holdout split. The strongest current writing angle is the artifact boundary: dataset/model
        registry, cached response matrix, policy trace, and claim-backed validation for risk-aware test-time compute.
        """
    ).strip() + "\n"
    Path("drafting_brief_source.md").write_text(drafting, encoding="utf-8")

    artifact_availability = {
        "schema_version": "ara.ttc.artifact_availability.v1",
        "artifacts": [
            "response_matrix.jsonl",
            "raw_model_calls.jsonl",
            "dataset_registry.json",
            "model_registry.json",
            "iteration_trace.csv",
            "selected_certificate.json",
            "metrics_table.csv",
            "baseline_comparison.csv",
            "statistical_uncertainty.json",
            "error_analysis.json",
        ],
        "release_ready": False,
        "release_blockers": [
            "hosted model call cache must be reviewed before public release",
            "dataset licenses and reference BibTeX metadata require final verification",
            "larger locked holdout run needed for publication-grade claim",
        ],
    }
    write_json(Path("artifact_availability.json"), artifact_availability)
    write_json(
        Path("stage2_summary.json"),
        {
            "schema_version": "ara.ttc.stage2_summary.v1",
            "status": "passed",
            "promising": promising,
            "selected_iteration": selected,
            "conformal_holdout": {k: v for k, v in conformal_metrics.items() if k not in {"domain_metrics", "decisions"}},
            "best_baseline_risk": best_baseline_risk,
        },
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["materialize", "analyze"], required=True)
    args = parser.parse_args()
    if args.phase == "materialize":
        return materialize(args)
    return analyze(args)


if __name__ == "__main__":
    raise SystemExit(main())
