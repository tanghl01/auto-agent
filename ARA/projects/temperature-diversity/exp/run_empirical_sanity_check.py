#!/usr/bin/env python3
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed

BASE = Path('/home/biostar/work/projects/auto-research-agent/projects/temperature-diversity/exp')
OUT = BASE / 'empirical_sanity'
OUT.mkdir(exist_ok=True)

MODELS = [
    'Qwen/Qwen2.5-0.5B-Instruct',
    'TinyLlama/TinyLlama-1.1B-Chat-v1.0',
]
TEMPERATURES = [0.0, 0.4, 0.8]
SAMPLES_PER_PROMPT = 4
MAX_NEW_TOKENS = 96

PROMPTS = [
    {'task_type': 'math', 'complexity': 'low', 'prompt_id': 'math_low_1', 'text': 'What is 17 + 26? Answer with only the final number.', 'answer': '43'},
    {'task_type': 'math', 'complexity': 'high', 'prompt_id': 'math_high_1', 'text': 'Solve: 7x + 5 = 54. Answer with only the value of x.', 'answer': '7'},
    {'task_type': 'creative', 'complexity': 'low', 'prompt_id': 'creative_low_1', 'text': 'Write one vivid sentence about a cat exploring a library.'},
    {'task_type': 'creative', 'complexity': 'high', 'prompt_id': 'creative_high_1', 'text': 'Write a short paragraph about a musician who can control weather with songs. Keep it coherent and imaginative.'},
    {'task_type': 'json', 'complexity': 'low', 'prompt_id': 'json_low_1', 'text': 'Return valid JSON with keys "name" and "age" only.' , 'required_fields': ['name', 'age']},
    {'task_type': 'json', 'complexity': 'high', 'prompt_id': 'json_high_1', 'text': 'Return valid JSON with keys "user" and "orders" where "orders" is a list. Output JSON only.' , 'required_fields': ['user', 'orders']},
]


def build_prompt(tokenizer, model_name, prompt_text):
    messages = [{'role': 'user', 'content': prompt_text}]
    if hasattr(tokenizer, 'apply_chat_template'):
        try:
            return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        except Exception:
            pass
    return prompt_text


def extract_answer(text):
    m = re.findall(r'-?\d+(?:\.\d+)?', text)
    return m[-1] if m else None


def creative_quality(text):
    toks = re.findall(r"[A-Za-z']+", text.lower())
    if not toks:
        return 0.0
    uniq = len(set(toks)) / max(1, len(toks))
    repeat_penalty = max((count - 2) for count in Counter(toks).values()) if toks else 0
    repeat_penalty = min(repeat_penalty / 6.0, 1.0)
    length_ok = min(len(toks) / 24.0, 1.0)
    punct_ok = 1.0 if any(ch in text for ch in '.!?') else 0.5
    return max(0.0, 0.5 * uniq + 0.3 * length_ok + 0.2 * punct_ok - 0.3 * repeat_penalty)


def json_quality(text, required_fields):
    try:
        start = text.find('{')
        end = text.rfind('}')
        if start == -1 or end == -1 or end <= start:
            return 0.0, 0.0
        obj = json.loads(text[start:end+1])
    except Exception:
        return 0.0, 0.0
    valid = 1.0
    schema = 1.0 if all(field in obj for field in required_fields) else 0.0
    if 'orders' in required_fields and not isinstance(obj.get('orders'), list):
        schema = 0.0
    return valid, schema


def distinct2(texts):
    bigrams = []
    for t in texts:
        toks = re.findall(r"[A-Za-z0-9_']+", t.lower())
        bigrams.extend(list(zip(toks, toks[1:])))
    if not bigrams:
        return 0.0
    return len(set(bigrams)) / len(bigrams)


def run_model(model_name):
    print(f'loading {model_name}')
    tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        torch_dtype=dtype,
        device_map='auto',
        trust_remote_code=True,
    )
    model.eval()

    generations = []
    for prompt in PROMPTS:
        rendered = build_prompt(tokenizer, model_name, prompt['text'])
        inputs = tokenizer(rendered, return_tensors='pt').to(model.device)
        for temp in TEMPERATURES:
            do_sample = temp > 0.0
            for sample_idx in range(SAMPLES_PER_PROMPT):
                set_seed(1234 + sample_idx)
                with torch.no_grad():
                    output = model.generate(
                        **inputs,
                        max_new_tokens=MAX_NEW_TOKENS,
                        do_sample=do_sample,
                        temperature=max(temp, 1e-5),
                        top_p=0.95 if do_sample else None,
                        pad_token_id=tokenizer.eos_token_id,
                    )
                gen = tokenizer.decode(output[0][inputs['input_ids'].shape[1]:], skip_special_tokens=True).strip()
                generations.append({
                    'model_name': model_name,
                    'task_type': prompt['task_type'],
                    'complexity': prompt['complexity'],
                    'prompt_id': prompt['prompt_id'],
                    'temperature': temp,
                    'sample_idx': sample_idx,
                    'prompt_text': prompt['text'],
                    'output_text': gen,
                })
    del model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return generations


def score_generations(gens):
    scored = []
    for row in gens:
        prompt = next(p for p in PROMPTS if p['prompt_id'] == row['prompt_id'])
        task = row['task_type']
        quality = 0.0
        validity = None
        schema = None
        if task == 'math':
            pred = extract_answer(row['output_text'])
            quality = 1.0 if pred == prompt['answer'] else 0.0
        elif task == 'creative':
            quality = creative_quality(row['output_text'])
        else:
            validity, schema = json_quality(row['output_text'], prompt['required_fields'])
            quality = validity * schema
        scored.append({**row, 'quality_score': quality, 'json_validity': validity, 'json_schema': schema})
    return scored


def summarize(scored):
    grouped = defaultdict(list)
    for row in scored:
        grouped[(row['model_name'], row['task_type'], row['temperature'])].append(row)
    summary = []
    for (model_name, task_type, temp), rows in sorted(grouped.items()):
        quality = sum(r['quality_score'] for r in rows) / len(rows)
        diversity = distinct2([r['output_text'] for r in rows])
        if task_type == 'json':
            valids = [r['json_validity'] for r in rows]
            schemas = [r['json_schema'] for r in rows]
            summary.append({
                'model_name': model_name,
                'task_type': task_type,
                'temperature': temp,
                'n_outputs': len(rows),
                'mean_quality': round(quality, 4),
                'distinct2': round(diversity, 4),
                'json_validity': round(sum(valids) / len(valids), 4),
                'json_schema': round(sum(schemas) / len(schemas), 4),
            })
        else:
            summary.append({
                'model_name': model_name,
                'task_type': task_type,
                'temperature': temp,
                'n_outputs': len(rows),
                'mean_quality': round(quality, 4),
                'distinct2': round(diversity, 4),
            })
    return summary


def main():
    all_generations = []
    for model in MODELS:
        all_generations.extend(run_model(model))
    scored = score_generations(all_generations)
    summary = summarize(scored)
    (OUT / 'empirical_generations.json').write_text(json.dumps(all_generations, indent=2))
    (OUT / 'empirical_scored_outputs.json').write_text(json.dumps(scored, indent=2))
    (OUT / 'empirical_summary.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))

if __name__ == '__main__':
    main()
