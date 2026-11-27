import json
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Tuple
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
import numpy as np

# Create results directory
os.makedirs("results", exist_ok=True)

# Few-shot examples for direct prompting (no CoT)
FEW_SHOT_EXAMPLES = {
    "gsm8k": [
        {
            "question": "Janet's ducks lay 16 eggs per day. She eats three for breakfast every morning and bakes muffins for her friends every day with four. She sells the remainder at the farmers' market daily for $2 per fresh duck egg. How much in dollars does she make every day at the farmers' market?",
            "answer": "9"
        },
        {
            "question": "A robe takes 2 bolts of blue fiber and half that much white fiber. How many bolts in total does it take?",
            "answer": "3"
        },
        {
            "question": "Josh decides to try flipping a house. He buys a house for $80,000 and then puts in $50,000 in repairs. This increased the value of the house by 150%. How much profit did he make?",
            "answer": "70000"
        }
    ],
    "aqua": [
        {
            "question": "A trader bought a car at 20% discount on its original price. He sold it at a 40% increase on the price he bought it. What percent of profit did he make on the original price?\nAnswer Choices: (A) 10% (B) 11% (C) 12% (D) 13% (E) 14%",
            "answer": "C"
        },
        {
            "question": "How many keystrokes are needed to type the numbers from 1 to 500?\nAnswer Choices: (A) 1156 (B) 1392 (C) 1480 (D) 1562 (E) 1788",
            "answer": "B"
        },
        {
            "question": "A alone can do a piece of work in 6 days and B alone in 8 days. A and B undertook to do it for Rs. 3200. With the help of C, they completed the work in 3 days. How much is to be paid to C?\nAnswer Choices: (A) Rs. 375 (B) Rs. 400 (C) Rs. 600 (D) Rs. 800 (E) Rs. 850",
            "answer": "B"
        }
    ],
    "csqa": [
        {
            "question": "What do people use to absorb extra ink from a fountain pen?\nAnswer Choices: (A) shirt pocket (B) calligrapher's hand (C) inkwell (D) desk drawer (E) blotter",
            "answer": "E"
        },
        {
            "question": "What home entertainment equipment requires cable?\nAnswer Choices: (A) radio shack (B) substation (C) television (D) cabinet",
            "answer": "C"
        },
        {
            "question": "The fox walked from the city into the forest, what was it looking for?\nAnswer Choices: (A) pretty flowers (B) hen house (C) natural habitat (D) storybook",
            "answer": "C"
        }
    ],
    "strategyqa": [
        {
            "question": "Do hamsters provide food for any animals?",
            "answer": "yes"
        },
        {
            "question": "Could Brooke Shields succeed at University of Pennsylvania?",
            "answer": "yes"
        },
        {
            "question": "Yes or no: Hydrogen's atomic number squared equals number of points of Star of David?",
            "answer": "no"
        }
    ]
}

def create_direct_prompt(dataset_name: str, question: str) -> str:
    """Create few-shot direct prompt without chain-of-thought."""
    examples = FEW_SHOT_EXAMPLES[dataset_name]
    
    prompt_parts = []
    for ex in examples:
        prompt_parts.append(f"Q: {ex['question']}\nA: {ex['answer']}")
    
    prompt_parts.append(f"Q: {question}\nA:")
    return "\n\n".join(prompt_parts)

def extract_answer(text: str, dataset_name: str) -> str:
    """Extract the final answer from generated text."""
    text = text.strip()
    
    # Take first line or first sentence
    lines = text.split('\n')
    answer = lines[0].strip()
    
    # For multiple choice, extract letter
    if dataset_name in ["aqua", "csqa"]:
        match = re.search(r'\b([A-E])\b', answer)
        if match:
            return match.group(1)
    
    # For yes/no questions
    if dataset_name == "strategyqa":
        answer_lower = answer.lower()
        if "yes" in answer_lower:
            return "yes"
        if "no" in answer_lower:
            return "no"
    
    # For numerical answers, extract first number
    if dataset_name == "gsm8k":
        match = re.search(r'-?\d+\.?\d*', answer)
        if match:
            return match.group(0)
    
    return answer

def normalize_answer(answer: str, dataset_name: str) -> str:
    """Normalize answer for comparison."""
    answer = answer.strip().lower()
    
    if dataset_name == "gsm8k":
        # Extract number and remove commas, dollar signs
        answer = answer.replace(',', '').replace('$', '')
        match = re.search(r'-?\d+\.?\d*', answer)
        if match:
            num = match.group(0)
            # Convert to int if whole number
            if '.' in num:
                return str(float(num))
            return str(int(float(num)))
    
    return answer

def load_dataset_samples(dataset_name: str, num_samples: int = 100) -> List[Dict]:
    """Load dataset samples from prepared datasets directory."""
    # Look for prepared datasets
    dataset_paths = {
        "gsm8k": ["../01_download_models_datasets/datasets/gsm8k_test.json", 
                  "datasets/gsm8k_test.json"],
        "aqua": ["../01_download_models_datasets/datasets/aqua_test.json",
                 "datasets/aqua_test.json"],
        "csqa": ["../01_download_models_datasets/datasets/csqa_test.json",
                 "datasets/csqa_test.json"],
        "strategyqa": ["../01_download_models_datasets/datasets/strategyqa_test.json",
                       "datasets/strategyqa_test.json"]
    }
    
    for path in dataset_paths.get(dataset_name, []):
        if os.path.exists(path):
            with open(path, 'r') as f:
                data = json.load(f)
                return data[:num_samples]
    
    print(f"Warning: Could not find dataset {dataset_name}, using dummy data")
    return []

def evaluate_model(model_name: str, model_path: str, datasets: List[str], 
                   num_samples: int = 100) -> Dict:
    """Evaluate a model on all datasets with direct prompting."""
    print(f"\n{'='*60}")
    print(f"Evaluating {model_name}")
    print(f"{'='*60}")
    
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Using device: {device}")
    
    # Load model and tokenizer
    print(f"Loading model from {model_path}...")
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    
    # Set pad token if not set
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        torch_dtype=torch.float16 if device == "cuda" else torch.float32,
        device_map="auto" if device == "cuda" else None,
        low_cpu_mem_usage=True
    )
    
    if device == "cpu":
        model = model.to(device)
    
    model.eval()
    
    results = {
        "model_name": model_name,
        "model_path": model_path,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "datasets": {},
        "overall_accuracy": 0.0,
        "total_samples": 0,
        "total_correct": 0,
        "avg_input_tokens": 0.0,
        "avg_output_tokens": 0.0
    }
    
    total_input_tokens = 0
    total_output_tokens = 0
    total_predictions = 0
    
    for dataset_name in datasets:
        print(f"\n--- Evaluating on {dataset_name} ---")
        
        samples = load_dataset_samples(dataset_name, num_samples)
        if not samples:
            print(f"Skipping {dataset_name} - no data found")
            continue
        
        dataset_results = {
            "total": len(samples),
            "correct": 0,
            "accuracy": 0.0,
            "predictions": [],
            "avg_input_tokens": 0.0,
            "avg_output_tokens": 0.0
        }
        
        dataset_input_tokens = 0
        dataset_output_tokens = 0
        
        for i, sample in enumerate(samples):
            if i % 10 == 0:
                print(f"Progress: {i}/{len(samples)}")
            
            question = sample.get("question", sample.get("input", ""))
            true_answer = sample.get("answer", "")
            
            # Create prompt
            prompt = create_direct_prompt(dataset_name, question)
            
            # Tokenize
            inputs = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=1024)
            input_ids = inputs.input_ids.to(device)
            input_length = input_ids.shape[1]
            
            # Generate
            with torch.no_grad():
                outputs = model.generate(
                    input_ids,
                    max_new_tokens=150,
                    temperature=0.0,
                    do_sample=False,
                    pad_token_id=tokenizer.pad_token_id,
                    eos_token_id=tokenizer.eos_token_id
                )
            
            # Decode
            generated_text = tokenizer.decode(outputs[0][input_length:], skip_special_tokens=True)
            output_length = outputs.shape[1] - input_length
            
            # Extract answer
            predicted_answer = extract_answer(generated_text, dataset_name)
            
            # Normalize answers
            pred_norm = normalize_answer(predicted_answer, dataset_name)
            true_norm = normalize_answer(str(true_answer), dataset_name)
            
            is_correct = pred_norm == true_norm
            
            dataset_results["predictions"].append({
                "question": question,
                "true_answer": true_answer,
                "predicted_answer": predicted_answer,
                "generated_text": generated_text[:200],
                "correct": is_correct,
                "input_tokens": input_length,
                "output_tokens": output_length
            })
            
            if is_correct:
                dataset_results["correct"] += 1
            
            dataset_input_tokens += input_length
            dataset_output_tokens += output_length
            total_input_tokens += input_length
            total_output_tokens += output_length
            total_predictions += 1
        
        # Calculate dataset metrics
        dataset_results["accuracy"] = dataset_results["correct"] / dataset_results["total"] if dataset_results["total"] > 0 else 0.0
        dataset_results["avg_input_tokens"] = dataset_input_tokens / dataset_results["total"] if dataset_results["total"] > 0 else 0.0
        dataset_results["avg_output_tokens"] = dataset_output_tokens / dataset_results["total"] if dataset_results["total"] > 0 else 0.0
        
        results["datasets"][dataset_name] = dataset_results
        results["total_samples"] += dataset_results["total"]
        results["total_correct"] += dataset_results["correct"]
        
        print(f"{dataset_name} Accuracy: {dataset_results['accuracy']:.2%} ({dataset_results['correct']}/{dataset_results['total']})")
        print(f"Avg tokens - Input: {dataset_results['avg_input_tokens']:.1f}, Output: {dataset_results['avg_output_tokens']:.1f}")
    
    # Calculate overall metrics
    results["overall_accuracy"] = results["total_correct"] / results["total_samples"] if results["total_samples"] > 0 else 0.0
    results["avg_input_tokens"] = total_input_tokens / total_predictions if total_predictions > 0 else 0.0
    results["avg_output_tokens"] = total_output_tokens / total_predictions if total_predictions > 0 else 0.0
    
    print(f"\n{'='*60}")
    print(f"Overall Accuracy: {results['overall_accuracy']:.2%} ({results['total_correct']}/{results['total_samples']})")
    print(f"Avg tokens - Input: {results['avg_input_tokens']:.1f}, Output: {results['avg_output_tokens']:.1f}")
    print(f"{'='*60}")
    
    # Clean up
    del model
    torch.cuda.empty_cache() if torch.cuda.is_available() else None
    
    return results

def main():
    print("Baseline Direct Prompting Evaluation")
    print("="*60)
    
    # Define models to evaluate
    models = [
        ("gpt2_124m", "../01_download_models_datasets/models/gpt2"),
        ("pythia_160m", "../01_download_models_datasets/models/pythia-160m"),
        ("pythia_410m", "../01_download_models_datasets/models/pythia-410m")
    ]
    
    # Fallback paths
    fallback_models = [
        ("gpt2_124m", "gpt2"),
        ("pythia_160m", "EleutherAI/pythia-160m"),
        ("pythia_410m", "EleutherAI/pythia-410m")
    ]
    
    datasets = ["gsm8k", "aqua", "csqa", "strategyqa"]
    num_samples = 100  # Evaluate on 100 samples per dataset
    
    all_results = {}
    summary_results = {
        "task": "baseline_direct_prompting",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "models": {}
    }
    
    for i, (model_name, model_path) in enumerate(models):
        # Check if local path exists, otherwise use fallback
        if not os.path.exists(model_path):
            print(f"Local path {model_path} not found, using HuggingFace: {fallback_models[i][1]}")
            model_path = fallback_models[i][1]
        
        try:
            results = evaluate_model(model_name, model_path, datasets, num_samples)
            all_results[model_name] = results
            
            # Save individual model results
            output_file = f"results/baseline_direct_{model_name}.json"
            with open(output_file, 'w') as f:
                json.dump(results, f, indent=2)
            print(f"\nResults saved to {output_file}")
            
            # Add to summary
            summary_results["models"][model_name] = {
                "overall_accuracy": results["overall_accuracy"],
                "total_samples": results["total_samples"],
                "total_correct": results["total_correct"],
                "avg_input_tokens": results["avg_input_tokens"],
                "avg_output_tokens": results["avg_output_tokens"],
                "per_dataset_accuracy": {
                    ds_name: ds_data["accuracy"] 
                    for ds_name, ds_data in results["datasets"].items()
                }
            }
            
        except Exception as e:
            print(f"Error evaluating {model_name}: {e}")
            import traceback
            traceback.print_exc()
    
    # Save summary results
    with open("results.json", 'w') as f:
        json.dump(summary_results, f, indent=2)
    print(f"\nSummary results saved to results.json")
    
    # Print final summary
    print("\n" + "="*60)
    print("FINAL SUMMARY")
    print("="*60)
    for model_name, model_data in summary_results["models"].items():
        print(f"\n{model_name}:")
        print(f"  Overall Accuracy: {model_data['overall_accuracy']:.2%}")
        print(f"  Avg Input Tokens: {model_data['avg_input_tokens']:.1f}")
        print(f"  Avg Output Tokens: {model_data['avg_output_tokens']:.1f}")
        print(f"  Per-dataset accuracy:")
        for ds_name, acc in model_data["per_dataset_accuracy"].items():
            print(f"    {ds_name}: {acc:.2%}")

if __name__ == "__main__":
    main()