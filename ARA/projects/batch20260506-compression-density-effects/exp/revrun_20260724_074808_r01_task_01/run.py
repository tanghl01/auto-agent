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

import argparse, ast, bisect, contextlib, csv, gzip, hashlib, inspect, json, os, sys
from collections import defaultdict
from pathlib import Path

HERE, OUT = Path(__file__).resolve().parent, Path(__file__).resolve().parent / "remediation"
TEMPLATE = ("Answer the question using only the provided context. Respond with a short answer.\n\n"
            "Question: {question}\n\nContext:\n{context_text}\n\nAnswer:")
ALIASES = {"id": ("example_id", "id", "uid"), "question": ("question", "query"),
           "context": ("compressed_context", "compressed_text", "context_text", "context"),
           "method": ("method", "control", "compression_method"),
           "budget": ("budget", "nominal_ratio", "requested_budget", "ratio"),
           "dataset": ("dataset", "dataset_name")}


def safe_print(*values):
    try:
        print(*values, flush=True)
    except (BrokenPipeError, OSError):
        with contextlib.suppress(Exception):
            sys.stdout = open(os.devnull, "w")


def pick(row, names, default=""):
    return next((row[n] for n in names if n in row and row[n] not in (None, "")), default)


def records(path):
    name, op = path.name.lower(), gzip.open if path.name.lower().endswith(".gz") else open
    if name.endswith(".parquet"):
        import pandas as pd
        yield from pd.read_parquet(path).to_dict("records")
        return
    with op(path, "rt", encoding="utf-8", newline="") as handle:
        if ".csv" in name:
            yield from csv.DictReader(handle)
        elif ".jsonl" in name:
            for line in handle:
                if line.strip() and isinstance((row := json.loads(line)), dict):
                    yield row
        else:
            obj = json.load(handle)
            seq = obj if isinstance(obj, list) else next((obj[k] for k in ("rows", "records", "data")
                                                          if isinstance(obj, dict) and isinstance(obj.get(k), list)), [obj])
            yield from (row for row in seq if isinstance(row, dict))


def find_meta(obj, keys):
    if isinstance(obj, dict):
        for key in keys:
            if isinstance(obj.get(key), (str, int, float)):
                return obj[key]
        for value in obj.values():
            if (answer := find_meta(value, keys)) is not None:
                return answer
    elif isinstance(obj, list):
        for value in obj[:100]:
            if (answer := find_meta(value, keys)) is not None:
                return answer


def render(question, context, template):
    ctag = "{context_text}" if "{context_text}" in template else "{context}"
    if template.count("{question}") != 1 or template.count(ctag) != 1:
        raise ValueError("template needs exactly one question and context placeholder")
    before, rest = template.split("{question}"); middle, after = rest.split(ctag)
    cpos = middle.rfind("Context:")
    parts = [("instruction", before),
             ("question", question + (middle[:cpos] if cpos >= 0 else middle)),
             ("context_label", middle[cpos:] if cpos >= 0 else ""), ("context", context), ("answer_cue", after)]
    text, spans = "", {}
    for name, value in parts:
        spans[name] = (len(text), len(text) + len(value)); text += value
    return text, spans


def attribute(offsets, spans):
    names, ends = list(spans), [end for _, end in spans.values()]
    counts = {**{name: 0 for name in names}, "special": 0, "other": 0}; labels, crossings = [], 0
    for start, end in offsets:
        if start == end:
            counts["special"] += 1; labels.append("special"); continue
        index = bisect.bisect_right(ends, start)
        if index >= len(names):
            label = "other"
        elif end <= ends[index]:
            label = names[index]
        else:
            overlap = [(min(end, spans[name][1]) - max(start, spans[name][0]), name)
                       for name in names[index:] if min(end, spans[name][1]) > max(start, spans[name][0])]
            crossings += len(overlap) > 1; label = max(overlap)[1] if overlap else "other"
        counts[label] += 1; labels.append(label)
    return counts, labels, crossings


def evidence(value):
    if isinstance(value, str):
        if value[:1] in "[{":
            with contextlib.suppress(Exception):
                return evidence(ast.literal_eval(value))
        return [value] if value.strip() else []
    if isinstance(value, dict):
        direct = pick(value, ("text", "sentence", "evidence", "supporting_text"))
        return evidence(direct) if direct else sum(map(evidence, value.values()), [])
    return sum(map(evidence, value), []) if isinstance(value, (list, tuple)) else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roots", nargs="+"); ap.add_argument("--tokenizer"); ap.add_argument("--revision")
    ap.add_argument("--template"); ap.add_argument("--caps", default=os.getenv("ARA_READER_CAPS", "")); ap.add_argument("--limit", type=int)
    args, config = ap.parse_args(), {}
    for path in (OUT / "provenance.json", HERE / "exact_visibility_config.json"):
        with contextlib.suppress(Exception):
            config.update(json.loads(path.read_text()))
    env_roots = [x for x in os.getenv("ARA_ARTIFACT_ROOTS", "").split(os.pathsep) if x]
    if args.roots or env_roots or config.get("artifact_roots"):
        roots = [Path(x).resolve() for x in (args.roots or env_roots or config["artifact_roots"])]
    else:
        exp = next((p for p in HERE.parents if p.name == "exp"), HERE.parent)
        roots = [p for p in (exp / "task_01" / "benchmark_cache", exp / "task_02", exp / "task_04") if p.exists()]
    endings = (".csv", ".csv.gz", ".json", ".jsonl", ".jsonl.gz", ".parquet")
    paths = sorted({p.resolve() for root in roots for p in ([root] if root.is_file() else root.rglob("*") if root.is_dir() else [])
                    if p.is_file() and p.name.lower().endswith(endings) and OUT not in p.resolve().parents})
    schemas, docs, warnings = [], [config], []
    for path in paths:
        try:
            schemas.append((path, set(next(records(path)))))
            if path.name.endswith(".json") and path.stat().st_size < 5_000_000:
                docs.append(json.loads(path.read_text()))
        except Exception as exc:
            warnings.append(f"{path}: {type(exc).__name__}")
    meta = lambda keys: next((v for doc in docs if (v := find_meta(doc, keys)) is not None), None)
    name = args.tokenizer or meta(("tokenizer_name", "reader_tokenizer", "tokenizer", "model_name")) or "google/flan-t5-base"
    revision = args.revision or meta(("tokenizer_revision", "reader_tokenizer_revision"))
    caps = [int(x) for x in str(args.caps or meta(("reader_context_cap", "reader_cap", "tokenizer_model_max_length",
                                                  "max_input_tokens")) or 512).replace(",", " ").split()]
    template = args.template or meta(("prompt_template", "reader_prompt_template")) or TEMPLATE
    try:
        from transformers import AutoTokenizer
    except ImportError:
        site = next((p / ".local" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
                     for p in HERE.parents if (p / ".local" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" /
                                               "site-packages").exists()), None)
        if site:
            sys.path.insert(0, str(site))
        from transformers import AutoTokenizer
    kwargs = {"use_fast": True, "local_files_only": True}
    cache = next((p / ".cache" / "huggingface" / "hub" for p in HERE.parents
                  if (p / ".cache" / "huggingface" / "hub").exists()), None)
    if cache: kwargs["cache_dir"] = str(cache)
    if revision: kwargs["revision"] = str(revision)
    inspect.signature(AutoTokenizer.from_pretrained)
    tokenizer = AutoTokenizer.from_pretrained(str(name), **kwargs)
    if not tokenizer.is_fast:
        raise RuntimeError("a cached fast tokenizer is required")
    snapshots = cache / ("models--" + str(name).replace("/", "--")) / "snapshots" if cache else None
    resolved_revision = (tokenizer.init_kwargs.get("_commit_hash") or getattr(tokenizer, "_commit_hash", None) or
                         next((p.name for p in snapshots.iterdir() if p.is_dir()), "") if snapshots and snapshots.exists() else "")
    tokenizer.model_max_length = max(int(tokenizer.model_max_length), 10 ** 9)
    backend = tokenizer.backend_tokenizer
    def encoded(text, cap=None):
        raw = backend.encode(text, add_special_tokens=False)
        full = backend.post_process(raw, add_special_tokens=True)
        if cap is None:
            return full
        if len(full.ids) <= cap:
            return full, full
        room = cap - (len(full.ids) - len(raw.ids))
        if room < 0:
            raise ValueError(f"cap {cap} cannot hold tokenizer special tokens")
        raw.truncate(room, direction=tokenizer.truncation_side)
        return full, backend.post_process(raw, add_special_tokens=True)
    has = lambda schema, key: any(name in schema for name in ALIASES[key])
    candidates = [(p, s) for p, s in schemas if all(has(s, k) for k in ("id", "context", "method", "budget"))]
    candidates = [(p, s) for p, s in candidates if not any(p.parent == q.parent and s < other
                                                            for q, other in candidates)]
    candidates.sort(key=lambda item: -len(item[1]))
    base = {}
    for path, schema in schemas:
        if has(schema, "id") and has(schema, "question") and path.stat().st_size < 50_000_000:
            for row in records(path): base[str(pick(row, ALIASES["id"]))] = row
    fields = ("analysis_status analysis_error source_artifact dataset example_id method budget requested_context_tokens cap tokenizer_name "
              "tokenizer_revision_recorded tokenizer_revision_resolved exact_untruncated_input_tokens exact_final_input_tokens "
              "exact_visible_instruction_tokens exact_visible_question_tokens exact_visible_context_label_tokens exact_visible_context_tokens "
              "exact_visible_answer_cue_tokens exact_special_tokens exact_unattributed_tokens was_truncated cap_saturated instruction_present "
              "question_present context_label_present answer_cue_present instruction_survives_complete question_survives_complete "
              "context_label_survives_complete context_survives_complete answer_cue_survives_complete all_fixed_fields_survive "
              "offset_attribution_ok boundary_crossing_token_count evidence_annotations mapped_evidence_annotations "
              "final_visible_evidence_recall corrected_final_input_tokens corrected_visible_context_tokens corrected_all_fixed_fields_survive "
              "corrected_prompt_sha256 existing_metrics_json").split()
    OUT.mkdir(exist_ok=True); seen, groups, failed, written = set(), defaultdict(lambda: defaultdict(float)), 0, 0
    prompt_file = open(OUT / "context_reserved_prompts.jsonl", "w", encoding="utf-8")
    with gzip.open(OUT / "exact_visibility.csv.gz", "wt", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields); writer.writeheader()
        stop = False
        for path, schema in candidates:
            metrics = sorted(k for k in schema if k.startswith(("risk_at_cov_", "coverage_", "threshold_", "delta_"))
                             or k in ("em", "f1", "qa_score", "score", "prediction", "valid_output"))
            for row in records(path):
                eid = str(pick(row, ALIASES["id"])); ref = base.get(eid, {})
                question = str(pick(row, ALIASES["question"], pick(ref, ALIASES["question"])))
                context = pick(row, ALIASES["context"]); context = "\n".join(map(str, context)) if isinstance(context, list) else str(context)
                dataset = str(pick(row, ALIASES["dataset"], pick(ref, ALIASES["dataset"], "unknown")))
                method, raw_budget = str(pick(row, ALIASES["method"])), pick(row, ALIASES["budget"])
                try: budget = f"{float(raw_budget):g}"
                except (ValueError, TypeError): budget = str(raw_budget)
                for cap in caps:
                    key = dataset, eid, method, budget, cap
                    if key in seen: continue
                    seen.add(key)
                    out = {"source_artifact": str(path), "dataset": dataset, "example_id": eid, "method": method, "budget": budget,
                           "cap": cap, "tokenizer_name": name, "tokenizer_revision_recorded": revision or "",
                           "tokenizer_revision_resolved": resolved_revision,
                           "requested_context_tokens": pick(row, ("target_budget_tokens", "requested_context_tokens", "budget_tokens")),
                           "existing_metrics_json": json.dumps({k: row.get(k) for k in metrics}, default=str, separators=(",", ":"))}
                    try:
                        prompt, spans = render(question, context, template)
                        full, final = encoded(prompt, cap)
                        fc, flabels, _ = attribute(full.offsets, spans)
                        vc, vlabels, crossing = attribute(final.offsets, spans)
                        out.update(analysis_status="ok", analysis_error="", exact_untruncated_input_tokens=len(full.ids),
                                   exact_final_input_tokens=len(final.ids), was_truncated=len(full.ids) > cap,
                                   cap_saturated=len(final.ids) == cap, exact_special_tokens=vc["special"],
                                   exact_unattributed_tokens=vc["other"], offset_attribution_ok=vc["other"] == 0,
                                   boundary_crossing_token_count=crossing)
                        for part in ("instruction", "question", "context_label", "context", "answer_cue"):
                            out[f"exact_visible_{part}_tokens"] = vc[part]
                            out[f"{part}_survives_complete"] = vc[part] == fc[part]
                            if part != "context": out[f"{part}_present"] = spans[part][1] > spans[part][0]
                        fixed = ("instruction", "question", "context_label", "answer_cue")
                        out["all_fixed_fields_survive"] = all(out[f"{x}_survives_complete"] for x in fixed)
                        coff = [(a, b) for (a, b), label in zip(full.offsets, flabels) if label == "context"]
                        keep = max(0, len(coff) - max(0, len(full.ids) - cap))
                        while True:
                            cut = coff[keep - 1][1] - spans["context"][0] if keep else 0
                            fixed_prompt, fixed_spans = render(question, context[:max(0, cut)], template)
                            checked = encoded(fixed_prompt)
                            if len(checked.ids) <= cap or not keep: break
                            keep = max(0, keep - max(1, len(checked.ids) - cap))
                        if len(checked.ids) > cap:
                            raise ValueError(f"fixed prompt fields exceed cap {cap}")
                        cc, _, _ = attribute(checked.offsets, fixed_spans)
                        out.update(corrected_final_input_tokens=len(checked.ids), corrected_visible_context_tokens=cc["context"],
                                   corrected_all_fixed_fields_survive=len(checked.ids) <= cap,
                                   corrected_prompt_sha256=hashlib.sha256(fixed_prompt.encode()).hexdigest())
                        prompt_file.write(json.dumps({"dataset": dataset, "example_id": eid, "method": method, "budget": budget,
                                                     "cap": cap, "prompt": fixed_prompt}, ensure_ascii=False) + "\n")
                        ev = evidence(pick(row, ("gold_evidence", "supporting_evidence", "supporting_sentences", "evidence"),
                                           pick(ref, ("gold_evidence", "supporting_evidence", "supporting_sentences", "evidence"))))
                        visible_offsets = [(a - spans["context"][0], b - spans["context"][0])
                                           for (a, b), label in zip(final.offsets, vlabels) if label == "context"]
                        visible_start = min((a for a, _ in visible_offsets), default=0)
                        visible_end = max((b for _, b in visible_offsets), default=0)
                        found = [(pos := context.lower().find(x.lower()), x) for x in ev]
                        mapped = sum(pos >= 0 for pos, _ in found)
                        visible = sum(pos >= visible_start and pos + len(x) <= visible_end for pos, x in found)
                        recall = visible / len(ev) if ev else None
                        out.update(evidence_annotations=len(ev), mapped_evidence_annotations=mapped, final_visible_evidence_recall=recall)
                        group = groups[key[0], key[2], key[3], key[4]]; group["n"] += 1
                        for col in ("instruction_survives_complete", "question_survives_complete", "context_label_survives_complete",
                                    "answer_cue_survives_complete", "all_fixed_fields_survive", "was_truncated",
                                    "exact_final_input_tokens", "exact_visible_context_tokens", "corrected_all_fixed_fields_survive"):
                            group[col] += float(out[col])
                        if recall is not None: group["evidence_n"] += 1; group["evidence_sum"] += recall
                    except Exception as exc:
                        failed += 1; out.update(analysis_status="error", analysis_error=f"{type(exc).__name__}: {exc}")
                    writer.writerow({k: out.get(k, "") for k in fields}); written += 1
                    if written % 1000 == 0: safe_print(f"audited {written} conditions")
                    if args.limit and written >= args.limit: stop = True; break
                if stop: break
            if stop: break
    prompt_file.close(); audit_groups = []
    rates = ("instruction_survives_complete", "question_survives_complete", "context_label_survives_complete",
             "answer_cue_survives_complete", "all_fixed_fields_survive", "was_truncated", "corrected_all_fixed_fields_survive")
    for key, sums in sorted(groups.items()):
        n = sums["n"]; item = dict(zip(("dataset", "method", "budget", "cap"), key)); item["n"] = int(n)
        item.update({col + "_rate": sums[col] / n for col in rates})
        item.update(exact_final_input_tokens_mean=sums["exact_final_input_tokens"] / n,
                    exact_visible_context_tokens_mean=sums["exact_visible_context_tokens"] / n,
                    final_visible_evidence_recall_mean=sums["evidence_sum"] / sums["evidence_n"] if sums["evidence_n"] else None,
                    final_visible_evidence_recall_n=int(sums["evidence_n"]))
        audit_groups.append(item)
    audit = {"template": template, "tokenizer_name": name, "tokenizer_revision_recorded": revision,
             "tokenizer_revision_resolved": resolved_revision, "reader_caps": caps, "groups": audit_groups}
    (OUT / "template_survival_audit.json").write_text(json.dumps(audit, indent=2))
    total = sum(x["n"] for x in audit_groups)
    avg = lambda col: sum(x["n"] * x[col] for x in audit_groups) / total if total else None
    metrics = {"rows": written, "analyzed_rows": total, "failed_rows": failed,
               "all_fixed_fields_survival_rate": avg("all_fixed_fields_survive_rate"),
               "answer_cue_survival_rate": avg("answer_cue_survives_complete_rate"), "truncation_rate": avg("was_truncated_rate"),
               "corrected_fixed_fields_survival_rate": avg("corrected_all_fixed_fields_survive_rate")}
    result = {"status": "completed" if total and not failed else "partial", "success": bool(total and not failed),
              "key_metrics": metrics, "artifact_roots": list(map(str, roots)), "warnings": warnings,
              "artifacts": {"exact_visibility": "remediation/exact_visibility.csv.gz",
                            "template_survival_audit": "remediation/template_survival_audit.json",
                            "corrected_prompts": "remediation/context_reserved_prompts.jsonl"}}
    if total >= 20 and metrics["truncation_rate"] > .1 and metrics["answer_cue_survival_rate"] < .9:
        seed = {"title": "Joint reader truncation removes the Answer cue",
                "summary": f"Only {metrics['answer_cue_survival_rate']:.1%} of {total} prompts retained the complete Answer cue.",
                "seed_type": "broken_assumption", "trigger": "Answer-cue survival below 90% under joint truncation",
                "follow_up_questions": ["Does context reservation change QA scores or method rankings?"],
                "tags": ["prompt-truncation", "template-survival"], "confidence": .9,
                "evidence_paths": ["remediation/exact_visibility.csv.gz", "remediation/template_survival_audit.json"]}
        (HERE / "research_seed.json").write_text(json.dumps(seed, indent=2)); result["research_seed"] = seed
    (HERE / "results.json").write_text(json.dumps(result, indent=2)); safe_print(f"completed: {total} analyzed, {failed} failed")
    return not result["success"]


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        failure = {"status": "failed", "success": False, "error": f"{type(exc).__name__}: {exc}"}
        (HERE / "results.json").write_text(json.dumps(failure, indent=2)); safe_print(failure["error"]); raise SystemExit(1)