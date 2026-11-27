import json
import os
import time
from pathlib import Path
from typing import Dict, List, Any
import numpy as np
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from datasets import load_dataset
from tqdm import tqdm

# Configuration
MODELS = [
    "Qwen/Qwen2.5-0.5B-Instruct",
    "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
    "facebook/opt-1.3b"
]

BENCHMARKS = ["gsm8k", "commonsense_qa", "piqa"]
MAX_SAMPLES_PER_BENCHMARK = 100

COMPRESSED_FORMATS = {
    "C-CoT": {
        "name": "Compressed CoT",
        "max_new_tokens": 250,
        "system_prompt": "Answer concisely using compressed reasoning. Use abbreviations and short phrases.",
        "example": "Q: 5+3*2=? A: Order:*first→3*2=6, +next→5+6=11 [11]"
    },
    "S-CoT": {
        "name": "Symbolic CoT",
        "max_new_tokens": 200,
        "system_prompt": "Use symbolic notation: → (implies), ∴ (therefore), = (equals), ∧ (and).",
        "example": "Q: 5+3*2=? A: 3*2→6, 5+6→11 ∴ [11]"
    },
    "H-CoT": {
        "name": "Hybrid CoT",
        "max_new_tokens": 200,
        "system_prompt": "Mix symbols and brief text. Use →, ∴, compact words.",
        "example": "Q: 5+3*2=? A: mult→3*2=6, add→5+6=11 ∴ [11]"
    },
    "U-CoT": {
        "name": "Ultra-Compressed",
        "max_new_tokens": 150,
        "system_prompt": "Extreme brevity. Single char vars, min words.",
        "example": "Q: 5+3*2=? A: 3*2=6→5+6=11→[11]"
    }
}

def setup_directories():
    """Create necessary directories."""
    Path("results").mkdir(exist_ok=True)
    print("✓ Directories created")

def load_benchmark_data(benchmark: str, max_samples: int) -> List[Dict[str, Any]]:
    """Load and format benchmark data."""
    print(f"Loading {benchmark}...")
    
    if benchmark == "gsm8k":
        dataset = load_dataset("gsm8k", "main", split="test")
        data = []
        for i, item in enumerate(dataset):
            if i >= max_samples:
                break
            answer = item['answer'].split("####")[-1].strip()
            data.append({
                "question": item['question'],
                "answer": answer,
                "type": "math"
            })
    
    elif benchmark == "commonsense_qa":
        dataset = load_dataset("tau/commonsense_qa", split="validation")
        data = []
        for i, item in enumerate(dataset):
            if i >= max_samples:
                break
            # Handle the choices structure correctly
            choices = item['choices']
            labels = choices['label']
            texts = choices['text']
            
            choices_text = " ".join([f"({labels[j]}) {texts[j]}" for j in range(len(labels))])
            question = f"{item['question']} Choices: {choices_text}"
            
            data.append({
                "question": question,
                "answer": item['answerKey'],
                "type": "mcq"
            })
    
    elif benchmark == "piqa":
        dataset = load_dataset("ybisk/piqa", split="validation")
        data = []
        for i, item in enumerate(dataset):
            if i >= max_samples:
                break
            question = f"{item['goal']} (A) {item['sol1']} (B) {item['sol2']}"
            answer = "A" if item['label'] == 0 else "B"
            data.append({
                "question": question,
                "answer": answer,
                "type": "binary"
            })
    
    print(f"✓ Loaded {len(data)} samples from {benchmark}")
    return data

def create_prompt(question: str, format_config: Dict[str, Any]) -> str:
    """Create a prompt with format-specific instructions."""
    system = format_config["system_prompt"]
    example = format_config["example"]
    
    prompt = f"{system}\nExample: {example}\n\nNow answer this:\nQ: {question}\nA:"
    return prompt

def extract_answer(response: str, question_type: str) -> str:
    """Extract answer from model response."""
    response = response.strip()
    
    # Look for answer in brackets [answer]
    if "[" in response and "]" in response:
        start = response.rfind("[")
        end = response.rfind("]")
        if start < end:
            answer = response[start+1:end].strip()
            return answer
    
    # Fallback: take last line or last token
    lines = response.split("\n")
    for line in reversed(lines):
        line = line.strip()
        if line:
            # For MCQ, look for single letter
            if question_type in ["mcq", "binary"]:
                for char in line[::-1]:
                    if char.upper() in "ABCDE":
                        return char.upper()
            # For math, look for number
            elif question_type == "math":
                import re
                numbers = re.findall(r'-?\d+\.?\d*', line)
                if numbers:
                    return numbers[-1]
            return line
    
    return response[:50].strip()

def normalize_answer(answer: str) -> str:
    """Normalize answer for comparison."""
    answer = answer.strip().upper()
    # Remove common suffixes
    answer = answer.replace(".", "").replace(",", "")
    return answer

def evaluate_model_format(model_name: str, format_key: str, format_config: Dict[str, Any], 
                         benchmarks_data: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Evaluate a single model with a specific format."""
    print(f"\n{'='*60}")
    print(f"Evaluating: {model_name} with {format_config['name']}")
    print(f"{'='*60}")
    
    device = "cuda" if torch.cuda.is_available() else "cpu"
    
    # Load model and tokenizer
    print(f"Loading model on {device}...")
    tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=False)
    
    # Add padding token if missing
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    
    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        torch_dtype=torch.float16 if device == "cuda" else torch.float32,
        device_map="auto" if device == "cuda" else None,
        trust_remote_code=False
    )
    model.eval()
    
    results = {
        "model": model_name,
        "format": format_key,
        "format_name": format_config["name"],
        "benchmarks": {},
        "overall": {}
    }
    
    all_correct = 0
    all_total = 0
    all_tokens = []
    
    for benchmark, data in benchmarks_data.items():
        print(f"\nTesting on {benchmark}...")
        correct = 0
        total = len(data)
        token_counts = []
        
        for item in tqdm(data, desc=f"{benchmark}"):
            question = item["question"]
            true_answer = normalize_answer(item["answer"])
            
            # Create prompt
            prompt = create_prompt(question, format_config)
            
            # Generate response
            try:
                inputs = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=512)
                if device == "cuda":
                    inputs = {k: v.to(device) for k, v in inputs.items()}
                
                with torch.no_grad():
                    outputs = model.generate(
                        **inputs,
                        max_new_tokens=format_config["max_new_tokens"],
                        do_sample=False,
                        pad_token_id=tokenizer.pad_token_id,
                        eos_token_id=tokenizer.eos_token_id
                    )
                
                # Decode only the new tokens
                input_length = inputs["input_ids"].shape[1]
                generated_tokens = outputs[0][input_length:]
                response = tokenizer.decode(generated_tokens, skip_special_tokens=True)
                
                # Extract and evaluate answer
                pred_answer = normalize_answer(extract_answer(response, item["type"]))
                
                if pred_answer == true_answer or pred_answer in true_answer or true_answer in pred_answer:
                    correct += 1
                
                token_counts.append(len(generated_tokens))
                
            except Exception as e:
                print(f"Error processing question: {e}")
                token_counts.append(0)
        
        accuracy = correct / total if total > 0 else 0
        avg_tokens = np.mean(token_counts) if token_counts else 0
        
        results["benchmarks"][benchmark] = {
            "correct": correct,
            "total": total,
            "accuracy": accuracy,
            "avg_tokens": float(avg_tokens)
        }
        
        all_correct += correct
        all_total += total
        all_tokens.extend(token_counts)
        
        print(f"✓ {benchmark}: {correct}/{total} = {accuracy:.2%}, avg_tokens: {avg_tokens:.1f}")
    
    # Overall metrics
    overall_accuracy = all_correct / all_total if all_total > 0 else 0
    avg_response_length = np.mean(all_tokens) if all_tokens else 0
    token_efficiency = overall_accuracy / avg_response_length if avg_response_length > 0 else 0
    
    results["overall"] = {
        "accuracy": overall_accuracy,
        "correct": all_correct,
        "total": all_total,
        "avg_response_length": float(avg_response_length),
        "token_efficiency": float(token_efficiency)
    }
    
    print(f"\n{'='*60}")
    print(f"Overall: {all_correct}/{all_total} = {overall_accuracy:.2%}")
    print(f"Avg response length: {avg_response_length:.1f} tokens")
    print(f"Token efficiency: {token_efficiency:.4f}")
    print(f"{'='*60}")
    
    # Clean up
    del model
    del tokenizer
    torch.cuda.empty_cache()
    
    return results

def create_summary(all_results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Create summary comparison across all formats and models."""
    summary = {
        "comparison_table": [],
        "best_overall": {},
        "best_per_metric": {}
    }
    
    # Create comparison table
    for result in all_results:
        entry = {
            "model": result["model"].split("/")[-1],
            "format": result["format"],
            "accuracy": result["overall"]["accuracy"],
            "avg_tokens": result["overall"]["avg_response_length"],
            "efficiency": result["overall"]["token_efficiency"]
        }
        
        # Add per-benchmark accuracy
        for benchmark in result["benchmarks"]:
            entry[f"{benchmark}_acc"] = result["benchmarks"][benchmark]["accuracy"]
        
        summary["comparison_table"].append(entry)
    
    # Find best performers
    if all_results:
        best_acc = max(all_results, key=lambda x: x["overall"]["accuracy"])
        best_eff = max(all_results, key=lambda x: x["overall"]["token_efficiency"])
        shortest = min(all_results, key=lambda x: x["overall"]["avg_response_length"])
        
        summary["best_per_metric"] = {
            "highest_accuracy": {
                "model": best_acc["model"],
                "format": best_acc["format"],
                "value": best_acc["overall"]["accuracy"]
            },
            "highest_efficiency": {
                "model": best_eff["model"],
                "format": best_eff["format"],
                "value": best_eff["overall"]["token_efficiency"]
            },
            "shortest_responses": {
                "model": shortest["model"],
                "format": shortest["format"],
                "value": shortest["overall"]["avg_response_length"]
            }
        }
    
    return summary

def evaluate_all():
    """Main evaluation loop."""
    print("Starting Compressed CoT Format Evaluation")
    print("=" * 60)
    
    setup_directories()
    
    # Load all benchmark data once
    print("\nLoading all benchmarks...")
    benchmarks_data = {}
    for benchmark in BENCHMARKS:
        benchmarks_data[benchmark] = load_benchmark_data(benchmark, MAX_SAMPLES_PER_BENCHMARK)
    
    all_results = []
    
    # Nested loop: models × formats
    for model_name in MODELS:
        model_short = model_name.split("/")[-1]
        
        for format_key, format_config in COMPRESSED_FORMATS.items():
            try:
                # Evaluate this combination
                result = evaluate_model_format(
                    model_name, 
                    format_key, 
                    format_config, 
                    benchmarks_data
                )
                
                # Save individual result
                output_file = f"results/compressed_cot_{format_key}_{model_short}.json"
                with open(output_file, "w") as f:
                    json.dump(result, f, indent=2)
                print(f"✓ Saved: {output_file}")
                
                all_results.append(result)
                
            except Exception as e:
                print(f"✗ Error evaluating {model_name} with {format_key}: {e}")
                import traceback
                traceback.print_exc()
    
    # Create and save summary
    print("\n" + "=" * 60)
    print("Creating summary comparison...")
    summary = create_summary(all_results)
    
    with open("results/format_comparison_summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    print("✓ Saved: results/format_comparison_summary.json")
    
    # Save main results.json
    results_output = {
        "task": "compressed_cot_evaluation",
        "models_evaluated": len(MODELS),
        "formats_evaluated": len(COMPRESSED_FORMATS),
        "total_combinations": len(all_results),
        "benchmarks": BENCHMARKS,
        "summary": summary
    }
    
    with open("results.json", "w") as f:
        json.dump(results_output, f, indent=2)
    print("✓ Saved: results.json")
    
    # Print summary table
    print("\n" + "=" * 60)
    print("SUMMARY TABLE")
    print("=" * 60)
    print(f"{'Model':<20} {'Format':<8} {'Accuracy':<10} {'Avg Tokens':<12} {'Efficiency':<12}")
    print("-" * 60)
    for entry in summary["comparison_table"]:
        print(f"{entry['model']:<20} {entry['format']:<8} {entry['accuracy']:<10.2%} "
              f"{entry['avg_tokens']:<12.1f} {entry['efficiency']:<12.4f}")
    
    print("\n" + "=" * 60)
    print("BEST PERFORMERS")
    print("=" * 60)
    for metric, info in summary["best_per_metric"].items():
        print(f"{metric}: {info['model']} with {info['format']} ({info['value']:.4f})")
    
    print("\n✓ Evaluation complete!")
    print(f"✓ Total combinations evaluated: {len(all_results)}")
    print(f"✓ Results saved to results/ directory")

if __name__ == "__main__":
    evaluate_all()