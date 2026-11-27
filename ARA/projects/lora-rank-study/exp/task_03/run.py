import json
import os
import random
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from datasets import load_dataset
from peft import LoraConfig, get_peft_model, TaskType
from torch.utils.data import DataLoader, Subset
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    TrainingArguments,
    Trainer,
    DataCollatorWithPadding,
    set_seed
)

# Configuration
DATASETS_CONFIG = {
    "sst2": {"name": "sst2", "text_col": "sentence", "label_col": "label", "num_labels": 2},
    "trec": {"name": "trec", "text_col": "text", "label_col": "coarse_label", "num_labels": 6},
    "emotion": {"name": "emotion", "text_col": "text", "label_col": "label", "num_labels": 6}
}

RANKS = [1, 2, 4, 8, 16]
N_SAMPLES = [10, 25, 50]
SEEDS = [42, 43, 44]
MODEL_NAME = "distilbert-base-uncased"

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"Using device: {device}")


def set_all_seeds(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    set_seed(seed)


def create_few_shot_dataset(dataset, n_per_class, num_labels, seed):
    set_all_seeds(seed)
    
    label_to_indices = defaultdict(list)
    for idx, example in enumerate(dataset):
        label = example["label"]
        label_to_indices[label].append(idx)
    
    selected_indices = []
    for label in range(num_labels):
        indices = label_to_indices[label]
        if len(indices) < n_per_class:
            selected_indices.extend(indices)
        else:
            selected_indices.extend(random.sample(indices, n_per_class))
    
    return Subset(dataset, selected_indices)


def tokenize_function(examples, tokenizer, text_col):
    return tokenizer(examples[text_col], truncation=True, padding=False, max_length=128)


def compute_metrics_simple(pred):
    predictions = np.argmax(pred.predictions, axis=1)
    labels = pred.label_ids
    accuracy = (predictions == labels).mean()
    return {"accuracy": accuracy}


def train_lora_model(dataset_name, n_samples, rank, seed, tokenizer):
    set_all_seeds(seed)
    
    dataset_config = DATASETS_CONFIG[dataset_name]
    num_labels = dataset_config["num_labels"]
    text_col = dataset_config["text_col"]
    label_col = dataset_config["label_col"]
    
    # Load dataset
    if dataset_name == "sst2":
        dataset = load_dataset("glue", "sst2")
        train_dataset = dataset["train"]
        test_dataset = dataset["validation"]
    elif dataset_name == "trec":
        dataset = load_dataset("trec")
        train_dataset = dataset["train"]
        test_dataset = dataset["test"]
    elif dataset_name == "emotion":
        dataset = load_dataset("emotion")
        train_dataset = dataset["train"]
        test_dataset = dataset["test"]
    
    # Create few-shot train dataset
    few_shot_train = create_few_shot_dataset(train_dataset, n_samples, num_labels, seed)
    
    # Tokenize
    def tokenize_wrapper(examples):
        tokenized = tokenizer(examples[text_col], truncation=True, padding=False, max_length=128)
        tokenized["label"] = examples[label_col]
        return tokenized
    
    # Prepare datasets
    train_data = []
    for idx in few_shot_train.indices:
        example = train_dataset[int(idx)]
        tokenized = tokenizer(example[text_col], truncation=True, padding=False, max_length=128)
        tokenized["label"] = example[label_col]
        train_data.append(tokenized)
    
    test_data = []
    for example in test_dataset:
        tokenized = tokenizer(example[text_col], truncation=True, padding=False, max_length=128)
        tokenized["label"] = example[label_col]
        test_data.append(tokenized)
    
    # Load base model
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_NAME,
        num_labels=num_labels
    )
    
    # Configure LoRA
    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=rank,
        lora_alpha=rank,
        lora_dropout=0.1,
        target_modules=["q_lin", "v_lin"],
        bias="none"
    )
    
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()
    
    # Training arguments
    output_dir = f"./temp_checkpoints/{dataset_name}_n{n_samples}_r{rank}_s{seed}"
    training_args = TrainingArguments(
        output_dir=output_dir,
        num_train_epochs=20,
        per_device_train_batch_size=8,
        per_device_eval_batch_size=32,
        learning_rate=3e-4,
        weight_decay=0.01,
        evaluation_strategy="epoch",
        save_strategy="no",
        logging_steps=10,
        seed=seed,
        report_to="none",
        remove_unused_columns=False,
    )
    
    data_collator = DataCollatorWithPadding(tokenizer=tokenizer)
    
    # Custom trainer to track metrics per epoch
    class CustomTrainer(Trainer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.epoch_metrics = []
        
        def evaluate(self, eval_dataset=None, ignore_keys=None, metric_key_prefix="eval"):
            metrics = super().evaluate(eval_dataset, ignore_keys, metric_key_prefix)
            return metrics
    
    trainer = CustomTrainer(
        model=model,
        args=training_args,
        train_dataset=train_data,
        eval_dataset=test_data,
        tokenizer=tokenizer,
        data_collator=data_collator,
        compute_metrics=compute_metrics_simple,
    )
    
    # Train
    train_result = trainer.train()
    
    # Evaluate on train and test
    train_metrics = trainer.evaluate(train_data, metric_key_prefix="train")
    test_metrics = trainer.evaluate(test_data, metric_key_prefix="test")
    
    # Clean up
    del model
    torch.cuda.empty_cache()
    
    results = {
        "train_accuracy": train_metrics["train_accuracy"],
        "test_accuracy": test_metrics["test_accuracy"],
        "generalization_gap": train_metrics["train_accuracy"] - test_metrics["test_accuracy"],
    }
    
    return results


def main():
    print("=" * 80)
    print("LoRA Rank Sweep - Low Data Regime")
    print("=" * 80)
    
    # Create results directory
    os.makedirs("results", exist_ok=True)
    
    # Load tokenizer once
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    
    all_results = []
    total_runs = len(DATASETS_CONFIG) * len(N_SAMPLES) * len(RANKS) * len(SEEDS)
    current_run = 0
    
    start_time = time.time()
    
    for dataset_name in DATASETS_CONFIG.keys():
        print(f"\n{'=' * 80}")
        print(f"Dataset: {dataset_name.upper()}")
        print(f"{'=' * 80}")
        
        for n_samples in N_SAMPLES:
            print(f"\n--- n_samples per class: {n_samples} ---")
            
            for rank in RANKS:
                print(f"\n  Rank: {rank}")
                
                for seed in SEEDS:
                    current_run += 1
                    print(f"    Seed {seed} (Run {current_run}/{total_runs})...", end=" ", flush=True)
                    
                    try:
                        run_start = time.time()
                        
                        results = train_lora_model(
                            dataset_name=dataset_name,
                            n_samples=n_samples,
                            rank=rank,
                            seed=seed,
                            tokenizer=tokenizer
                        )
                        
                        run_time = time.time() - run_start
                        
                        result_entry = {
                            "dataset": dataset_name,
                            "n_samples": n_samples,
                            "rank": rank,
                            "seed": seed,
                            "train_accuracy": results["train_accuracy"],
                            "test_accuracy": results["test_accuracy"],
                            "generalization_gap": results["generalization_gap"],
                            "run_time_seconds": run_time
                        }
                        
                        all_results.append(result_entry)
                        
                        print(f"Done! Train: {results['train_accuracy']:.4f}, Test: {results['test_accuracy']:.4f}, Gap: {results['generalization_gap']:.4f}, Time: {run_time:.1f}s")
                        
                    except Exception as e:
                        print(f"FAILED: {str(e)}")
                        result_entry = {
                            "dataset": dataset_name,
                            "n_samples": n_samples,
                            "rank": rank,
                            "seed": seed,
                            "error": str(e)
                        }
                        all_results.append(result_entry)
    
    total_time = time.time() - start_time
    
    # Save results
    results_output = {
        "metadata": {
            "total_runs": total_runs,
            "completed_runs": sum(1 for r in all_results if "error" not in r),
            "failed_runs": sum(1 for r in all_results if "error" in r),
            "total_time_seconds": total_time,
            "model": MODEL_NAME,
            "ranks": RANKS,
            "n_samples": N_SAMPLES,
            "seeds": SEEDS,
            "datasets": list(DATASETS_CONFIG.keys())
        },
        "results": all_results
    }
    
    # Save to results.json
    with open("results.json", "w") as f:
        json.dump(results_output, f, indent=2)
    
    # Also save to results/rank_sweep_low_data.json
    with open("results/rank_sweep_low_data.json", "w") as f:
        json.dump(results_output, f, indent=2)
    
    print(f"\n{'=' * 80}")
    print("SUMMARY")
    print(f"{'=' * 80}")
    print(f"Total runs: {total_runs}")
    print(f"Completed: {results_output['metadata']['completed_runs']}")
    print(f"Failed: {results_output['metadata']['failed_runs']}")
    print(f"Total time: {total_time / 60:.1f} minutes")
    print(f"\nResults saved to:")
    print(f"  - results.json")
    print(f"  - results/rank_sweep_low_data.json")
    
    # Print summary statistics
    if results_output['metadata']['completed_runs'] > 0:
        print(f"\n{'=' * 80}")
        print("SUMMARY STATISTICS (Averaged across seeds)")
        print(f"{'=' * 80}")
        
        for dataset_name in DATASETS_CONFIG.keys():
            print(f"\n{dataset_name.upper()}:")
            for n_samples in N_SAMPLES:
                print(f"  n={n_samples}:")
                for rank in RANKS:
                    relevant_results = [
                        r for r in all_results
                        if r["dataset"] == dataset_name
                        and r["n_samples"] == n_samples
                        and r["rank"] == rank
                        and "error" not in r
                    ]
                    if relevant_results:
                        avg_train = np.mean([r["train_accuracy"] for r in relevant_results])
                        avg_test = np.mean([r["test_accuracy"] for r in relevant_results])
                        avg_gap = np.mean([r["generalization_gap"] for r in relevant_results])
                        print(f"    r={rank:2d}: Train={avg_train:.4f}, Test={avg_test:.4f}, Gap={avg_gap:.4f}")


if __name__ == "__main__":
    main()