import json
import os
import time
from dataclasses import dataclass
from typing import Dict, List, Tuple
import random

import numpy as np
import torch
from torch.utils.data import DataLoader
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    get_linear_schedule_with_warmup,
    set_seed,
)
from datasets import load_dataset
from peft import LoraConfig, get_peft_model, TaskType
from tqdm import tqdm


@dataclass
class ExperimentConfig:
    dataset_name: str
    n_samples: int
    rank: int
    dropout: float
    weight_decay: float
    seed: int
    condition_name: str


def load_and_prepare_dataset(dataset_name: str, n_samples: int, seed: int):
    """Load and prepare datasets with limited samples."""
    set_seed(seed)
    
    if dataset_name == "sst2":
        dataset = load_dataset("glue", "sst2")
        text_col = "sentence"
        label_col = "label"
        num_labels = 2
    elif dataset_name == "trec":
        dataset = load_dataset("trec")
        text_col = "text"
        label_col = "coarse_label"
        num_labels = 6
    elif dataset_name == "emotion":
        dataset = load_dataset("emotion")
        text_col = "text"
        label_col = "label"
        num_labels = 6
    else:
        raise ValueError(f"Unknown dataset: {dataset_name}")
    
    # Sample n examples from train
    train_dataset = dataset["train"].shuffle(seed=seed).select(range(min(n_samples, len(dataset["train"]))))
    
    # Use validation or test for evaluation
    if "validation" in dataset:
        eval_dataset = dataset["validation"]
    else:
        eval_dataset = dataset["test"]
    
    # Limit eval dataset to reasonable size
    if len(eval_dataset) > 1000:
        eval_dataset = eval_dataset.select(range(1000))
    
    return train_dataset, eval_dataset, text_col, label_col, num_labels


def tokenize_dataset(dataset, tokenizer, text_col, label_col):
    """Tokenize dataset."""
    def tokenize_function(examples):
        result = tokenizer(examples[text_col], padding="max_length", truncation=True, max_length=128)
        result["labels"] = examples[label_col]
        return result
    
    tokenized = dataset.map(tokenize_function, batched=True, remove_columns=dataset.column_names)
    tokenized.set_format("torch")
    return tokenized


def train_and_evaluate(config: ExperimentConfig) -> Dict:
    """Train model with given configuration and return metrics."""
    set_seed(config.seed)
    
    print(f"\n{'='*80}")
    print(f"Training: {config.condition_name}")
    print(f"Dataset: {config.dataset_name}, n={config.n_samples}, seed={config.seed}")
    print(f"Rank: {config.rank}, Dropout: {config.dropout}, Weight Decay: {config.weight_decay}")
    print(f"{'='*80}\n")
    
    # Load dataset
    train_dataset, eval_dataset, text_col, label_col, num_labels = load_and_prepare_dataset(
        config.dataset_name, config.n_samples, config.seed
    )
    
    # Load model and tokenizer
    model_name = "distilbert-base-uncased"
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    
    model = AutoModelForSequenceClassification.from_pretrained(
        model_name,
        num_labels=num_labels,
        attention_dropout=config.dropout,
        hidden_dropout=config.dropout,
    )
    
    # Apply LoRA
    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=config.rank,
        lora_alpha=config.rank * 2,
        lora_dropout=0.0,
        target_modules=["q_lin", "v_lin"],
    )
    model = get_peft_model(model, lora_config)
    model.to(device)
    
    # Tokenize datasets
    train_tokenized = tokenize_dataset(train_dataset, tokenizer, text_col, label_col)
    eval_tokenized = tokenize_dataset(eval_dataset, tokenizer, text_col, label_col)
    
    # Create dataloaders
    train_loader = DataLoader(train_tokenized, batch_size=8, shuffle=True)
    eval_loader = DataLoader(eval_tokenized, batch_size=16, shuffle=False)
    
    # Optimizer and scheduler
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=config.weight_decay)
    
    # Calculate epochs - train for at least 100 steps or 10 epochs
    min_steps = 100
    epochs = max(10, (min_steps // len(train_loader)) + 1)
    total_steps = len(train_loader) * epochs
    
    scheduler = get_linear_schedule_with_warmup(
        optimizer, num_warmup_steps=total_steps // 10, num_training_steps=total_steps
    )
    
    # Training loop
    model.train()
    start_time = time.time()
    train_losses = []
    
    for epoch in range(epochs):
        epoch_loss = 0
        for batch in tqdm(train_loader, desc=f"Epoch {epoch+1}/{epochs}", leave=False):
            batch = {k: v.to(device) for k, v in batch.items()}
            
            outputs = model(**batch)
            loss = outputs.loss
            
            loss.backward()
            optimizer.step()
            scheduler.step()
            optimizer.zero_grad()
            
            epoch_loss += loss.item()
            train_losses.append(loss.item())
            
            # Time limit check (20 minutes per run to be safe)
            if time.time() - start_time > 1200:
                print(f"Time limit reached at epoch {epoch+1}")
                break
        
        avg_epoch_loss = epoch_loss / len(train_loader)
        print(f"Epoch {epoch+1}/{epochs} - Train Loss: {avg_epoch_loss:.4f}")
        
        if time.time() - start_time > 1200:
            break
    
    # Evaluate on train set
    model.eval()
    train_correct = 0
    train_total = 0
    train_eval_losses = []
    
    with torch.no_grad():
        for batch in train_loader:
            batch = {k: v.to(device) for k, v in batch.items()}
            outputs = model(**batch)
            predictions = torch.argmax(outputs.logits, dim=-1)
            train_correct += (predictions == batch["labels"]).sum().item()
            train_total += len(batch["labels"])
            train_eval_losses.append(outputs.loss.item())
    
    train_accuracy = train_correct / train_total
    train_loss = np.mean(train_eval_losses)
    
    # Evaluate on eval set
    eval_correct = 0
    eval_total = 0
    eval_losses = []
    
    with torch.no_grad():
        for batch in eval_loader:
            batch = {k: v.to(device) for k, v in batch.items()}
            outputs = model(**batch)
            predictions = torch.argmax(outputs.logits, dim=-1)
            eval_correct += (predictions == batch["labels"]).sum().item()
            eval_total += len(batch["labels"])
            eval_losses.append(outputs.loss.item())
    
    eval_accuracy = eval_correct / eval_total
    eval_loss = np.mean(eval_losses)
    
    generalization_gap = train_accuracy - eval_accuracy
    
    metrics = {
        "dataset": config.dataset_name,
        "n_samples": config.n_samples,
        "seed": config.seed,
        "condition": config.condition_name,
        "rank": config.rank,
        "dropout": config.dropout,
        "weight_decay": config.weight_decay,
        "train_accuracy": float(train_accuracy),
        "eval_accuracy": float(eval_accuracy),
        "train_loss": float(train_loss),
        "eval_loss": float(eval_loss),
        "generalization_gap": float(generalization_gap),
        "training_time": time.time() - start_time,
    }
    
    print(f"\nResults for {config.condition_name}:")
    print(f"  Train Accuracy: {train_accuracy:.4f}")
    print(f"  Eval Accuracy: {eval_accuracy:.4f}")
    print(f"  Generalization Gap: {generalization_gap:.4f}")
    
    # Clean up
    del model
    del optimizer
    del scheduler
    torch.cuda.empty_cache()
    
    return metrics


def main():
    """Run regularization comparison experiment."""
    os.makedirs("results", exist_ok=True)
    
    datasets = ["sst2", "trec", "emotion"]
    n_samples_list = [25, 50]
    seeds = [42, 123, 456]
    
    # Define 5 conditions
    conditions = [
        ("r=2", 2, 0.0, 0.0),
        ("r=8", 8, 0.0, 0.0),
        ("r=8+dropout", 8, 0.1, 0.0),
        ("r=8+wd", 8, 0.0, 0.01),
        ("r=8+both", 8, 0.1, 0.01),
    ]
    
    all_results = []
    total_runs = len(datasets) * len(n_samples_list) * len(conditions) * len(seeds)
    completed_runs = 0
    
    print(f"Starting experiment with {total_runs} total runs")
    print(f"Datasets: {datasets}")
    print(f"N samples: {n_samples_list}")
    print(f"Seeds: {seeds}")
    print(f"Conditions: {[c[0] for c in conditions]}")
    
    for dataset_name in datasets:
        for n_samples in n_samples_list:
            for seed in seeds:
                for condition_name, rank, dropout, weight_decay in conditions:
                    config = ExperimentConfig(
                        dataset_name=dataset_name,
                        n_samples=n_samples,
                        rank=rank,
                        dropout=dropout,
                        weight_decay=weight_decay,
                        seed=seed,
                        condition_name=condition_name,
                    )
                    
                    try:
                        metrics = train_and_evaluate(config)
                        all_results.append(metrics)
                        completed_runs += 1
                        
                        print(f"\nProgress: {completed_runs}/{total_runs} runs completed")
                        
                        # Save intermediate results
                        with open("results/regularization_comparison.json", "w") as f:
                            json.dump(all_results, f, indent=2)
                        
                    except Exception as e:
                        print(f"Error in run: {e}")
                        import traceback
                        traceback.print_exc()
                        continue
    
    # Save final results
    with open("results/regularization_comparison.json", "w") as f:
        json.dump(all_results, f, indent=2)
    
    # Also save to results.json
    with open("results.json", "w") as f:
        json.dump(all_results, f, indent=2)
    
    # Print summary statistics
    print(f"\n{'='*80}")
    print("EXPERIMENT SUMMARY")
    print(f"{'='*80}")
    print(f"Total runs completed: {completed_runs}/{total_runs}")
    print(f"Results saved to: results/regularization_comparison.json and results.json")
    
    # Aggregate by condition
    from collections import defaultdict
    condition_stats = defaultdict(lambda: {"eval_acc": [], "gen_gap": []})
    
    for result in all_results:
        condition_stats[result["condition"]]["eval_acc"].append(result["eval_accuracy"])
        condition_stats[result["condition"]]["gen_gap"].append(result["generalization_gap"])
    
    print(f"\n{'='*80}")
    print("CONDITION COMPARISON")
    print(f"{'='*80}")
    for condition in ["r=2", "r=8", "r=8+dropout", "r=8+wd", "r=8+both"]:
        if condition in condition_stats:
            stats = condition_stats[condition]
            avg_acc = np.mean(stats["eval_acc"])
            std_acc = np.std(stats["eval_acc"])
            avg_gap = np.mean(stats["gen_gap"])
            std_gap = np.std(stats["gen_gap"])
            print(f"\n{condition}:")
            print(f"  Eval Accuracy: {avg_acc:.4f} ± {std_acc:.4f}")
            print(f"  Gen Gap: {avg_gap:.4f} ± {std_gap:.4f}")
    
    print(f"\n{'='*80}")
    print("Experiment completed successfully!")
    print(f"{'='*80}\n")


if __name__ == "__main__":
    main()