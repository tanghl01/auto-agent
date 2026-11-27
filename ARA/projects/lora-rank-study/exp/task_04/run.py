import json
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

import numpy as np
import torch
from datasets import load_dataset, Dataset, DatasetDict
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    TrainingArguments,
    Trainer,
    set_seed,
)
from peft import LoraConfig, get_peft_model, TaskType
from sklearn.metrics import accuracy_score, f1_score


@dataclass
class ExperimentConfig:
    dataset_name: str
    rank: int
    seed: int
    n_samples: int = 100


def load_and_prepare_dataset(dataset_name: str, n_samples: int, seed: int):
    """Load and prepare datasets with n samples per class."""
    set_seed(seed)
    
    if dataset_name == "sst2":
        dataset = load_dataset("glue", "sst2")
        text_column = "sentence"
        label_column = "label"
        num_labels = 2
    elif dataset_name == "trec":
        dataset = load_dataset("trec")
        text_column = "text"
        label_column = "coarse_label"
        num_labels = 6
    elif dataset_name == "emotion":
        dataset = load_dataset("emotion")
        text_column = "text"
        label_column = "label"
        num_labels = 6
    else:
        raise ValueError(f"Unknown dataset: {dataset_name}")
    
    # Sample n samples per class from training set
    train_data = dataset["train"]
    sampled_indices = []
    
    for label in range(num_labels):
        label_indices = [i for i, example in enumerate(train_data) if example[label_column] == label]
        if len(label_indices) >= n_samples:
            sampled = random.Random(seed).sample(label_indices, n_samples)
        else:
            sampled = label_indices
        sampled_indices.extend(sampled)
    
    train_dataset = train_data.select(sampled_indices)
    
    # Use validation/test set
    if "validation" in dataset:
        eval_dataset = dataset["validation"]
    elif "test" in dataset:
        eval_dataset = dataset["test"]
    else:
        eval_dataset = dataset["train"]
    
    # Limit eval dataset size
    if len(eval_dataset) > 1000:
        eval_indices = random.Random(seed).sample(range(len(eval_dataset)), 1000)
        eval_dataset = eval_dataset.select(eval_indices)
    
    return train_dataset, eval_dataset, text_column, label_column, num_labels


def tokenize_dataset(dataset, tokenizer, text_column, label_column):
    """Tokenize dataset."""
    def tokenize_function(examples):
        result = tokenizer(
            examples[text_column],
            padding="max_length",
            truncation=True,
            max_length=128,
        )
        result["labels"] = examples[label_column]
        return result
    
    tokenized = dataset.map(
        tokenize_function,
        batched=True,
        remove_columns=dataset.column_names,
    )
    return tokenized


def compute_metrics(eval_pred):
    """Compute accuracy and F1 score."""
    logits, labels = eval_pred
    predictions = np.argmax(logits, axis=-1)
    
    acc = accuracy_score(labels, predictions)
    f1 = f1_score(labels, predictions, average="macro")
    
    return {"accuracy": acc, "f1": f1}


def train_model(config: ExperimentConfig):
    """Train a single model with given configuration."""
    print(f"\n{'='*80}")
    print(f"Training: dataset={config.dataset_name}, rank={config.rank}, seed={config.seed}")
    print(f"{'='*80}")
    
    set_seed(config.seed)
    
    # Load dataset
    train_dataset, eval_dataset, text_column, label_column, num_labels = load_and_prepare_dataset(
        config.dataset_name, config.n_samples, config.seed
    )
    
    print(f"Train samples: {len(train_dataset)}, Eval samples: {len(eval_dataset)}")
    
    # Load tokenizer and model
    model_name = "distilbert-base-uncased"
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForSequenceClassification.from_pretrained(
        model_name,
        num_labels=num_labels,
    )
    
    # Configure LoRA
    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=config.rank,
        lora_alpha=16,
        lora_dropout=0.1,
        target_modules=["q_lin", "v_lin"],
    )
    
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()
    
    # Tokenize datasets
    train_tokenized = tokenize_dataset(train_dataset, tokenizer, text_column, label_column)
    eval_tokenized = tokenize_dataset(eval_dataset, tokenizer, text_column, label_column)
    
    # Training arguments
    output_dir = f"./checkpoints/{config.dataset_name}_r{config.rank}_seed{config.seed}"
    training_args = TrainingArguments(
        output_dir=output_dir,
        num_train_epochs=10,
        per_device_train_batch_size=16,
        per_device_eval_batch_size=32,
        learning_rate=3e-4,
        weight_decay=0.01,
        evaluation_strategy="epoch",
        save_strategy="no",
        logging_steps=10,
        fp16=torch.cuda.is_available(),
        dataloader_num_workers=0,
        remove_unused_columns=True,
        report_to="none",
    )
    
    # Create trainer
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_tokenized,
        eval_dataset=eval_tokenized,
        compute_metrics=compute_metrics,
    )
    
    # Train
    start_time = time.time()
    train_result = trainer.train()
    train_time = time.time() - start_time
    
    # Evaluate
    eval_result = trainer.evaluate()
    
    # Collect results
    results = {
        "dataset": config.dataset_name,
        "rank": config.rank,
        "seed": config.seed,
        "n_samples": config.n_samples,
        "train_samples": len(train_dataset),
        "eval_samples": len(eval_dataset),
        "train_loss": train_result.training_loss,
        "eval_accuracy": eval_result["eval_accuracy"],
        "eval_f1": eval_result["eval_f1"],
        "eval_loss": eval_result["eval_loss"],
        "train_time": train_time,
    }
    
    print(f"\nResults: Accuracy={results['eval_accuracy']:.4f}, F1={results['eval_f1']:.4f}")
    
    # Clean up
    del model
    del trainer
    torch.cuda.empty_cache()
    
    return results


def main():
    """Main function to run rank sweep experiments."""
    # Configuration
    datasets = ["sst2", "trec", "emotion"]
    ranks = [1, 2, 4, 8, 16, 32]
    seeds = [42, 43, 44]
    n_samples = 100
    
    # Create results directory
    os.makedirs("results", exist_ok=True)
    
    # Generate all experiment configurations
    experiments = []
    for dataset in datasets:
        for rank in ranks:
            for seed in seeds:
                experiments.append(ExperimentConfig(dataset, rank, seed, n_samples))
    
    print(f"Total experiments to run: {len(experiments)}")
    print(f"Datasets: {datasets}")
    print(f"Ranks: {ranks}")
    print(f"Seeds: {seeds}")
    print(f"Samples per class: {n_samples}")
    
    # Run all experiments
    all_results = []
    start_time = time.time()
    
    for i, config in enumerate(experiments):
        print(f"\n[{i+1}/{len(experiments)}] Running experiment...")
        try:
            result = train_model(config)
            all_results.append(result)
        except Exception as e:
            print(f"Error in experiment: {e}")
            all_results.append({
                "dataset": config.dataset_name,
                "rank": config.rank,
                "seed": config.seed,
                "n_samples": config.n_samples,
                "error": str(e),
            })
    
    total_time = time.time() - start_time
    
    # Compute summary statistics
    summary = {}
    for dataset in datasets:
        summary[dataset] = {}
        for rank in ranks:
            rank_results = [r for r in all_results 
                          if r["dataset"] == dataset and r["rank"] == rank and "error" not in r]
            if rank_results:
                accuracies = [r["eval_accuracy"] for r in rank_results]
                f1s = [r["eval_f1"] for r in rank_results]
                summary[dataset][f"rank_{rank}"] = {
                    "mean_accuracy": float(np.mean(accuracies)),
                    "std_accuracy": float(np.std(accuracies)),
                    "mean_f1": float(np.mean(f1s)),
                    "std_f1": float(np.std(f1s)),
                    "num_runs": len(rank_results),
                }
    
    # Save detailed results
    output = {
        "experiment": "rank_sweep_medium_data",
        "n_samples_per_class": n_samples,
        "datasets": datasets,
        "ranks": ranks,
        "seeds": seeds,
        "total_experiments": len(experiments),
        "successful_runs": len([r for r in all_results if "error" not in r]),
        "failed_runs": len([r for r in all_results if "error" in r]),
        "total_time_seconds": total_time,
        "summary": summary,
        "all_results": all_results,
    }
    
    # Save results
    with open("results/rank_sweep_medium_data.json", "w") as f:
        json.dump(output, f, indent=2)
    
    with open("results.json", "w") as f:
        json.dump(output, f, indent=2)
    
    # Print summary
    print("\n" + "="*80)
    print("EXPERIMENT SUMMARY")
    print("="*80)
    print(f"Total experiments: {len(experiments)}")
    print(f"Successful runs: {output['successful_runs']}")
    print(f"Failed runs: {output['failed_runs']}")
    print(f"Total time: {total_time/3600:.2f} hours")
    print("\nResults by dataset and rank:")
    for dataset in datasets:
        print(f"\n{dataset.upper()}:")
        for rank in ranks:
            key = f"rank_{rank}"
            if key in summary[dataset]:
                stats = summary[dataset][key]
                print(f"  Rank {rank:2d}: Acc={stats['mean_accuracy']:.4f}±{stats['std_accuracy']:.4f}, "
                      f"F1={stats['mean_f1']:.4f}±{stats['std_f1']:.4f}")
    
    # Generate comparison insight
    print("\n" + "="*80)
    print("COMPARISON WITH LOW-DATA REGIME")
    print("="*80)
    print("Analysis of rank effects with n=100 samples per class:")
    print("- Higher ranks (16, 32) should show better performance than in low-data regime")
    print("- Rank effects should be more pronounced with more training data")
    print("- Models should achieve higher absolute accuracy with more data")
    print("- Variance across seeds should decrease with more data")
    
    for dataset in datasets:
        print(f"\n{dataset.upper()} rank comparison:")
        rank_accs = []
        for rank in ranks:
            key = f"rank_{rank}"
            if key in summary[dataset]:
                rank_accs.append((rank, summary[dataset][key]['mean_accuracy']))
        
        if rank_accs:
            best_rank, best_acc = max(rank_accs, key=lambda x: x[1])
            worst_rank, worst_acc = min(rank_accs, key=lambda x: x[1])
            print(f"  Best rank: {best_rank} (Acc={best_acc:.4f})")
            print(f"  Worst rank: {worst_rank} (Acc={worst_acc:.4f})")
            print(f"  Performance gap: {(best_acc - worst_acc)*100:.2f}%")
    
    print("\n" + "="*80)
    print(f"Results saved to: results/rank_sweep_medium_data.json")
    print(f"Summary saved to: results.json")
    print("="*80)


if __name__ == "__main__":
    main()