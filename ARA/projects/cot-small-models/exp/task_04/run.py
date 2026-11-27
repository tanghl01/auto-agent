import json
import os
import time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from datasets import load_dataset
import numpy as np
from typing import Dict, List, Tuple
import gc

# Verbose CoT few-shot examples
VERBOSE_COT_EXAMPLES = {
    "gsm8k": [
        {
            "question": "Janet's ducks lay 16 eggs per day. She eats three for breakfast every morning and bakes muffins for her friends every day with four. She sells the remainder at the farmers' market daily for $2 per fresh duck egg. How much in dollars does she make every day at the farmers' market?",
            "cot": "Let's think step by step:\n1. Janet's ducks lay 16 eggs per day\n2. She eats 3 eggs for breakfast\n3. She uses 4 eggs for baking muffins\n4. So she uses 3 + 4 = 7 eggs total\n5. The remainder is 16 - 7 = 9 eggs\n6. She sells each egg for $2\n7. So she makes 9 × 2 = 18 dollars",
            "answer": "18"
        },
        {
            "question": "A robe takes 2 bolts of blue fiber and half that much white fiber. How many bolts in total does it take?",
            "cot": "Let's think step by step:\n1. The robe takes 2 bolts of blue fiber\n2. It takes half that much white fiber\n3. Half of 2 is 2 / 2 = 1\n4. So it takes 1 bolt of white fiber\n5. Total bolts = blue + white = 2 + 1 = 3 bolts",
            "answer": "3"
        }
    ],
    "commonsense_qa": [
        {
            "question": "What do people use to absorb extra ink from a fountain pen?\nChoices: (A) shirt pocket (B) calligrapher's hand (C) inkwell (D) desk drawer (E) blotter",
            "cot": "Let's think step by step:\n1. We need something that absorbs ink\n2. A shirt pocket doesn't absorb ink, it just holds things\n3. A calligrapher's hand doesn't absorb ink well\n4. An inkwell holds ink, doesn't absorb it\n5. A desk drawer stores things, doesn't absorb\n6. A blotter is specifically designed to absorb excess ink\n7. Therefore, the answer is blotter",
            "answer": "E"
        }
    ],
    "strategyqa": [
        {
            "question": "Do hamsters provide food for any animals?",
            "cot": "Let's think step by step:\n1. Hamsters are small rodents\n2. In the wild, small animals are prey for predators\n3. Predators like snakes, birds of prey, and foxes eat small rodents\n4. Therefore, hamsters do provide food for other animals\n5. The answer is yes",
            "answer": "yes"
        }
    ]
}

def load_models_and_tokenizers():
    """Load all three models with memory optimization"""
    models_info = [
        ("gpt2", "gpt2"),
        ("EleutherAI/pythia-160m", "pythia-160m"),
        ("EleutherAI/pythia-410m", "pythia-410m")
    ]
    
    results = []
    for model_name, short_name in models_info:
        print(f"Loading {short_name}...")
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        tokenizer.pad_token = tokenizer.eos_token
        
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            device_map="auto" if torch.cuda.is_available() else None,
            low_cpu_mem_usage=True
        )
        model.eval()
        
        results.append((model, tokenizer, short_name))
    
    return results

def format_verbose_cot_prompt(dataset_name: str, question: str, choices: List[str] = None) -> str:
    """Format question with verbose CoT examples"""
    examples = VERBOSE_COT_EXAMPLES.get(dataset_name, VERBOSE_COT_EXAMPLES["gsm8k"][:1])
    
    prompt = ""
    for ex in examples:
        prompt += f"Q: {ex['question']}\n"
        prompt += f"A: {ex['cot']}\nThe answer is {ex['answer']}\n\n"
    
    prompt += f"Q: {question}\nA: Let's think step by step:\n"
    return prompt

def extract_answer(text: str, dataset_name: str) -> Tuple[str, int]:
    """Extract final answer and count reasoning steps"""
    lines = text.strip().split('\n')
    step_count = len([l for l in lines if l.strip() and any(c.isdigit() or c.isalpha() for c in l)])
    
    # Look for "The answer is" pattern
    answer_text = text.lower()
    if "the answer is" in answer_text:
        answer_part = answer_text.split("the answer is")[-1].strip()
        # Extract first word/number
        tokens = answer_part.split()
        if tokens:
            answer = tokens[0].strip('.,!?()[]{}"\' ')
            return answer, step_count
    
    # Fallback: last line
    if lines:
        last_line = lines[-1].strip()
        tokens = last_line.split()
        if tokens:
            answer = tokens[-1].strip('.,!?()[]{}"\' ')
            return answer, step_count
    
    return "", step_count

def normalize_answer(answer: str, dataset_name: str) -> str:
    """Normalize answer for comparison"""
    answer = answer.strip().lower()
    
    # Remove common prefixes
    for prefix in ["answer:", "the answer is", "answer is", "ans:"]:
        if answer.startswith(prefix):
            answer = answer[len(prefix):].strip()
    
    # Extract number for math problems
    if dataset_name == "gsm8k":
        import re
        numbers = re.findall(r'-?\d+\.?\d*', answer)
        if numbers:
            return numbers[0]
    
    # Extract letter for multiple choice
    if dataset_name == "commonsense_qa":
        if len(answer) > 0 and answer[0] in 'abcde':
            return answer[0]
    
    # Yes/no normalization
    if dataset_name == "strategyqa":
        if "yes" in answer:
            return "yes"
        if "no" in answer:
            return "no"
    
    return answer

def evaluate_model_on_dataset(model, tokenizer, model_name: str, dataset_name: str, 
                              dataset, num_samples: int = 50) -> Dict:
    """Evaluate single model on dataset with timeout protection"""
    print(f"\nEvaluating {model_name} on {dataset_name}...")
    
    results = {
        "model": model_name,
        "dataset": dataset_name,
        "correct": 0,
        "total": 0,
        "accuracy": 0.0,
        "avg_steps": 0.0,
        "avg_tokens": 0.0,
        "predictions": []
    }
    
    total_steps = 0
    total_tokens = 0
    start_time = time.time()
    timeout_seconds = 300  # 5 minutes per model-dataset combo
    
    for idx, example in enumerate(dataset):
        # Timeout check
        if time.time() - start_time > timeout_seconds:
            print(f"  Timeout reached after {idx} examples")
            break
        
        if idx >= num_samples:
            break
        
        # Format question
        if dataset_name == "gsm8k":
            question = example["question"]
            gold_answer = str(example["answer"]).split("####")[-1].strip()
        elif dataset_name == "commonsense_qa":
            question = example["question"]
            choices = example["choices"]["text"]
            question += f"\nChoices: {', '.join([f'({chr(65+i)}) {c}' for i, c in enumerate(choices)])}"
            gold_answer = example["answerKey"].lower()
        elif dataset_name == "strategyqa":
            question = example["question"]
            gold_answer = "yes" if example["answer"] else "no"
        else:
            continue
        
        prompt = format_verbose_cot_prompt(dataset_name, question)
        
        # Generate with timeout
        try:
            inputs = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=512)
            if torch.cuda.is_available():
                inputs = {k: v.cuda() for k, v in inputs.items()}
            
            with torch.no_grad():
                outputs = model.generate(
                    **inputs,
                    max_new_tokens=150,  # Reduced from 300 to save time
                    do_sample=False,
                    pad_token_id=tokenizer.eos_token_id,
                    eos_token_id=tokenizer.eos_token_id
                )
            
            generated_text = tokenizer.decode(outputs[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
            pred_answer, step_count = extract_answer(generated_text, dataset_name)
            pred_answer = normalize_answer(pred_answer, dataset_name)
            gold_answer = normalize_answer(gold_answer, dataset_name)
            
            is_correct = pred_answer == gold_answer
            
            results["predictions"].append({
                "question": question[:100],
                "gold": gold_answer,
                "pred": pred_answer,
                "correct": is_correct,
                "steps": step_count
            })
            
            if is_correct:
                results["correct"] += 1
            results["total"] += 1
            
            total_steps += step_count
            total_tokens += outputs.shape[1] - inputs["input_ids"].shape[1]
            
            if (idx + 1) % 10 == 0:
                acc = results["correct"] / results["total"]
                print(f"  Progress: {idx + 1}/{num_samples}, Accuracy: {acc:.3f}")
        
        except Exception as e:
            print(f"  Error on example {idx}: {str(e)[:100]}")
            continue
    
    if results["total"] > 0:
        results["accuracy"] = results["correct"] / results["total"]
        results["avg_steps"] = total_steps / results["total"]
        results["avg_tokens"] = total_tokens / results["total"]
        results["token_efficiency"] = results["correct"] / max(total_tokens, 1)
    
    print(f"  Final: {results['correct']}/{results['total']} = {results['accuracy']:.3f}")
    
    return results

def main():
    print("Starting Verbose CoT Evaluation...")
    print(f"GPU Available: {torch.cuda.is_available()}")
    
    # Create results directory
    Path("results").mkdir(exist_ok=True)
    
    # Load datasets (reduced sample sizes)
    print("\nLoading datasets...")
    datasets_config = [
        ("gsm8k", "main", "train", 30),  # Reduced from 50
        ("commonsense_qa", None, "validation", 30),
        ("tau/strategyqa", None, "train", 30)
    ]
    
    datasets_loaded = []
    for name, config, split, num_samples in datasets_config:
        try:
            if config:
                ds = load_dataset(name, config, split=split, trust_remote_code=True)
            else:
                ds = load_dataset(name, split=split, trust_remote_code=True)
            ds = ds.shuffle(seed=42).select(range(min(num_samples, len(ds))))
            short_name = name.split('/')[-1]
            datasets_loaded.append((short_name, ds))
            print(f"  Loaded {short_name}: {len(ds)} examples")
        except Exception as e:
            print(f"  Failed to load {name}: {e}")
    
    # Load models one at a time to save memory
    models_info = [
        ("gpt2", "gpt2-124m"),
        ("EleutherAI/pythia-160m", "pythia-160m"),
        ("EleutherAI/pythia-410m", "pythia-410m")
    ]
    
    all_results = []
    
    for model_name, short_name in models_info:
        print(f"\n{'='*60}")
        print(f"Processing {short_name}")
        print(f"{'='*60}")
        
        # Load model
        print(f"Loading {short_name}...")
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        tokenizer.pad_token = tokenizer.eos_token
        
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            device_map="auto" if torch.cuda.is_available() else None,
            low_cpu_mem_usage=True
        )
        model.eval()
        
        # Evaluate on all datasets
        for dataset_name, dataset in datasets_loaded:
            result = evaluate_model_on_dataset(
                model, tokenizer, short_name, dataset_name, dataset, num_samples=30
            )
            all_results.append(result)
            
            # Save intermediate result
            output_file = f"results/baseline_verbose_cot_{short_name.replace('-', '_')}_{dataset_name}.json"
            with open(output_file, 'w') as f:
                json.dump(result, f, indent=2)
        
        # Clean up model
        del model
        del tokenizer
        torch.cuda.empty_cache()
        gc.collect()
    
    # Aggregate results by model
    model_results = {}
    for result in all_results:
        model = result["model"]
        if model not in model_results:
            model_results[model] = {
                "model": model,
                "datasets": {},
                "overall_accuracy": 0.0,
                "avg_steps": 0.0,
                "avg_tokens": 0.0
            }
        
        model_results[model]["datasets"][result["dataset"]] = {
            "accuracy": result["accuracy"],
            "correct": result["correct"],
            "total": result["total"],
            "avg_steps": result["avg_steps"],
            "avg_tokens": result["avg_tokens"]
        }
    
    # Calculate overall metrics
    for model in model_results:
        datasets = model_results[model]["datasets"]
        if datasets:
            model_results[model]["overall_accuracy"] = np.mean([d["accuracy"] for d in datasets.values()])
            model_results[model]["avg_steps"] = np.mean([d["avg_steps"] for d in datasets.values()])
            model_results[model]["avg_tokens"] = np.mean([d["avg_tokens"] for d in datasets.values()])
    
    # Save summary
    summary = {
        "method": "baseline_verbose_cot",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "models": model_results,
        "all_results": all_results
    }
    
    with open("results.json", 'w') as f:
        json.dump(summary, f, indent=2)
    
    # Print summary
    print(f"\n{'='*60}")
    print("VERBOSE COT EVALUATION SUMMARY")
    print(f"{'='*60}")
    for model, data in model_results.items():
        print(f"\n{model}:")
        print(f"  Overall Accuracy: {data['overall_accuracy']:.3f}")
        print(f"  Avg Steps: {data['avg_steps']:.1f}")
        print(f"  Avg Tokens: {data['avg_tokens']:.1f}")
        for dataset, metrics in data["datasets"].items():
            print(f"    {dataset}: {metrics['accuracy']:.3f} ({metrics['correct']}/{metrics['total']})")
    
    print(f"\nResults saved to results.json")
    print("Individual model results saved to results/ directory")

if __name__ == "__main__":
    main()