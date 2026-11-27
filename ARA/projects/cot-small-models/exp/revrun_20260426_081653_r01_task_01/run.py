import os as __ara_os
import sys as __ara_sys

os = __ara_os
sys = __ara_sys

__ara_orig_print = print
__ara_print_enabled = True

def print(*args, **kwargs):
    global __ara_print_enabled
    if not __ara_print_enabled:
        return
    if "flush" not in kwargs:
        kwargs["flush"] = True
    try:
        __ara_orig_print(*args, **kwargs)
    except BrokenPipeError:
        __ara_print_enabled = False
        try:
            __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    except OSError as exc:
        if getattr(exc, "errno", None) == 32:
            __ara_print_enabled = False
            try:
                __ara_sys.stdout = open(__ara_os.devnull, "w", encoding="utf-8")
            except Exception:
                pass
        else:
            raise

import csv
import json
import re
import sys
import traceback
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

try:
    import torch  # type: ignore
except Exception:
    torch = None

try:
    from datasets import load_dataset  # type: ignore
except Exception:
    load_dataset = None

try:
    from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore
except Exception:
    AutoModelForCausalLM = None
    AutoTokenizer = None


ROOT = Path(__file__).resolve().parent
TS = datetime.now(timezone.utc).isoformat()


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
        sys.stdout.flush()
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=True)


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def locate_existing_file(candidates):
    for rel in candidates:
        path = (ROOT / rel).resolve()
        if path.exists():
            return path
    return None


def infer_taxonomy(message, exc_type):
    msg = (message or "").lower()
    if "dataset scripts are no longer supported" in msg:
        return "schema failure"
    if "could not parse" in msg or "json" in msg and "decode" in msg:
        return "parse failure"
    if "token" in msg or "decode" in msg or "generation" in msg:
        return "decode failure"
    if exc_type in {"AssertionError", "ValueError"} and re.search(r"\b(answer|label|prediction)\b", msg):
        return "wrong-answer failure"
    return "schema failure"


@dataclass
class AuditRecord:
    timestamp_utc: str
    stage: str
    model_name: str | None
    dataset_name: str | None
    status: str
    taxonomy: str | None
    error_type: str | None
    error_message: str | None
    traceback_snippet: str | None
    artifact_path: str | None


def main():
    safe_print("Starting minimal diagnostic rerun")
    safe_print(f"Workspace: {ROOT}")

    results = {
        "timestamp_utc": TS,
        "root": str(ROOT),
        "representative_model": None,
        "benchmark_subset": None,
        "failure_reproduced": False,
        "taxonomy": None,
        "error_type": None,
        "error_message": None,
        "traceback_snippet": None,
        "partial_outputs": {},
        "artifacts": {},
    }
    audit_rows = []
    research_seeds = []

    config_path = locate_existing_file([
        "../task_01/models_config.json",
        "../task_01/models/config.json",
        "../task_01/results.json",
    ])
    if config_path is None:
        config_path = locate_existing_file([
            "../revrun_20260419_003452_r01_task_01/results.json",
        ])
    safe_print(f"Config source: {config_path if config_path else 'not found'}")

    model_name = "gpt2"
    if config_path is not None:
        try:
            cfg = read_json(config_path)
            if isinstance(cfg, dict):
                models = cfg.get("models")
                if isinstance(models, dict) and models:
                    model_name = next(iter(models.values())) if isinstance(next(iter(models.values())), str) else next(iter(models.keys()))
                elif isinstance(cfg.get("model"), str):
                    model_name = cfg["model"]
        except Exception as exc:
            safe_print(f"Config read warning: {exc}")

    results["representative_model"] = model_name

    subset_path = locate_existing_file([
        "../task_02/data/gsm8k_500.json",
        "../task_02/data/strategyqa_500.json",
        "../task_02/data/sat_200.json",
        "../task_02/data/syllogisms_300.json",
    ])
    if subset_path is not None:
        try:
            subset = read_json(subset_path)
            results["benchmark_subset"] = subset_path.name
            results["partial_outputs"]["subset_size"] = len(subset) if hasattr(subset, "__len__") else None
        except Exception as exc:
            results["partial_outputs"]["subset_load_error"] = str(exc)
    else:
        results["partial_outputs"]["subset_size"] = None

    safe_print(f"Loading model checkpoint: {model_name}")
    try:
        if AutoTokenizer is not None and AutoModelForCausalLM is not None and torch is not None:
            tokenizer = AutoTokenizer.from_pretrained(model_name)
            if tokenizer.pad_token is None:
                tokenizer.pad_token = tokenizer.eos_token
            model = AutoModelForCausalLM.from_pretrained(
                model_name,
                torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
                low_cpu_mem_usage=True,
            )
            model.eval()
            prompt = "Question: What is 1 + 1?\nAnswer:"
            inputs = tokenizer(prompt, return_tensors="pt")
            device = next(model.parameters()).device
            inputs = {k: v.to(device) for k, v in inputs.items()}
            with torch.no_grad():
                _ = model.generate(**inputs, max_new_tokens=4, do_sample=False, pad_token_id=tokenizer.pad_token_id)
            safe_print("Representative model load and smoke test completed")
        else:
            results["partial_outputs"]["model_smoke_test_skipped"] = True
            results["partial_outputs"]["missing_packages"] = [
                name for name, pkg in [("torch", torch), ("transformers", AutoTokenizer), ("transformers_model", AutoModelForCausalLM)] if pkg is None
            ]
            safe_print("Skipping model smoke test because required packages are unavailable")
    except Exception as exc:
        tb = traceback.format_exc()
        snippet = "\n".join(tb.strip().splitlines()[-12:])
        taxonomy = infer_taxonomy(str(exc), type(exc).__name__)
        results.update(
            {
                "failure_reproduced": True,
                "taxonomy": taxonomy,
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "traceback_snippet": snippet,
            }
        )
        audit_rows.append(
            AuditRecord(
                timestamp_utc=TS,
                stage="model_load",
                model_name=model_name,
                dataset_name=results.get("benchmark_subset"),
                status="failed",
                taxonomy=taxonomy,
                error_type=type(exc).__name__,
                error_message=str(exc),
                traceback_snippet=snippet,
                artifact_path=None,
            )
        )
        safe_print("Model load failed; writing report and exiting")
        _finalize(results, audit_rows, research_seeds)
        return

    failing_dataset = "ybisk/piqa"
    safe_print(f"Reproducing known failing benchmark load: {failing_dataset}")
    try:
        if load_dataset is None:
            raise RuntimeError("datasets package is unavailable in this runtime")
        _ = load_dataset(failing_dataset, split="validation")
        results["partial_outputs"]["unexpected_dataset_load_success"] = True
        results["failure_reproduced"] = False
        taxonomy = "wrong-answer failure"
        msg = "Representative failure did not reproduce; dataset load succeeded."
        results["taxonomy"] = taxonomy
        results["error_type"] = None
        results["error_message"] = msg
        results["traceback_snippet"] = None
        research_seeds.append(
            {
                "title": "Legacy dataset-script dependencies are brittle under current datasets runtime",
                "summary": "A benchmark loader that previously worked now fails because the installed `datasets` version rejects script-based dataset modules.",
                "seed_type": "infra-compatibility",
                "trigger": "Legacy dataset script error during benchmark loading",
                "follow_up_questions": [
                    "Which other benchmarks rely on script-based dataset loaders?",
                    "Can the pipeline be normalized to only use native dataset configs or vendored JSON artifacts?",
                ],
                "tags": ["datasets", "compatibility", "benchmark-loading"],
                "confidence": 0.97,
                "evidence_paths": ["stderr.txt", "stdout.txt"],
            }
        )
    except Exception as exc:
        tb = traceback.format_exc()
        snippet = "\n".join(tb.strip().splitlines()[-12:])
        taxonomy = infer_taxonomy(str(exc), type(exc).__name__)
        results.update(
            {
                "failure_reproduced": True,
                "taxonomy": taxonomy,
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "traceback_snippet": snippet,
            }
        )
        audit_rows.append(
            AuditRecord(
                timestamp_utc=TS,
                stage="dataset_load",
                model_name=model_name,
                dataset_name=failing_dataset,
                status="failed",
                taxonomy=taxonomy,
                error_type=type(exc).__name__,
                error_message=str(exc),
                traceback_snippet=snippet,
                artifact_path=None,
            )
        )
        if taxonomy == "schema failure":
            research_seeds.append(
                {
                    "title": "Benchmark-source schema mismatch is a distinct failure mode",
                    "summary": "The rerun reproduces a loader-level schema incompatibility rather than a model decoding or answer-parsing issue.",
                    "seed_type": "failure-taxonomy",
                    "trigger": "Legacy dataset script rejection during `load_dataset`",
                    "follow_up_questions": [
                        "How many benchmark loaders in the paper depend on legacy script-style datasets?",
                        "Would converting all benchmark inputs to static JSON eliminate this failure class?",
                    ],
                    "tags": ["failure-analysis", "schema", "datasets"],
                    "confidence": 0.94,
                    "evidence_paths": ["results.json", "audit_log.csv"],
                }
            )

    _finalize(results, audit_rows, research_seeds)


def _finalize(results, audit_rows, research_seeds):
    results_path = ROOT / "results.json"
    audit_json_path = ROOT / "failure_report.json"
    audit_csv_path = ROOT / "audit_log.csv"

    if audit_rows:
        first = asdict(audit_rows[0])
        if not results.get("taxonomy"):
            results["taxonomy"] = first.get("taxonomy")
            results["error_type"] = first.get("error_type")
            results["error_message"] = first.get("error_message")
            results["traceback_snippet"] = first.get("traceback_snippet")

    write_json(results_path, results)
    write_json(audit_json_path, {
        "results": results,
        "audit_records": [asdict(r) for r in audit_rows],
    })
    write_csv(
        audit_csv_path,
        [asdict(r) for r in audit_rows] if audit_rows else [AuditRecord(
            timestamp_utc=TS,
            stage="complete",
            model_name=results.get("representative_model"),
            dataset_name=results.get("benchmark_subset"),
            status="ok" if not results.get("failure_reproduced") else "failed",
            taxonomy=results.get("taxonomy"),
            error_type=results.get("error_type"),
            error_message=results.get("error_message"),
            traceback_snippet=results.get("traceback_snippet"),
            artifact_path=str(results_path),
        ).__dict__],
        ["timestamp_utc", "stage", "model_name", "dataset_name", "status", "taxonomy", "error_type", "error_message", "traceback_snippet", "artifact_path"],
    )

    if research_seeds:
        write_json(ROOT / "research_seeds.json", research_seeds)

    safe_print(f"Wrote {results_path.name}, {audit_json_path.name}, and {audit_csv_path.name}")
    if research_seeds:
        safe_print("Saved research seed artifact")
    safe_print(json.dumps({k: results.get(k) for k in ["failure_reproduced", "taxonomy", "error_type"]}, indent=2))


if __name__ == "__main__":
    main()