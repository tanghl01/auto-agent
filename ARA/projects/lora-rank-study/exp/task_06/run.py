import json
import os
import time
import random
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import Dict, List, Any
import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    TrainingArguments,
    Trainer,
    set_seed,
    DataCollatorWithPadding
)
from datasets import load_dataset
from peft import LoraConfig, get_peft_model, TaskType
from sklearn.metrics import accuracy_score, f1_score
import warnings
warnings.filterwarnings('ignore')

os.makedirs("results", exist_ok=True)

@dataclass
class ExperimentConfig:
    dataset_name: str
    n_samples: int
    rank: int
    seed: int
    model_name: str = "distilbert-base-uncased"
    max_length: int = 128
    batch_size: int = 16
    num_epochs: int = 3
    learning_rate: float = 3e-4

@dataclass
class ExperimentResult:
    dataset: str
    n_samples: int
    rank: int
    seed: int
    accuracy: float
    f1_macro: float
    f1_weighted: float
    training_time: float
    num_classes: int

def set_all_seeds(seed: int):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    set_seed(seed)

def load_and_prepare_dataset(dataset_name: str, n_samples: int, seed: int):
    """Load dataset and prepare train/test splits"""
    set_all_seeds(seed)
    
    if dataset_name == "ag_news":
        dataset = load_dataset("ag_news")
        train_data = dataset["train"]
        test_data = dataset["test"]
        text_column = "text"
        label_column = "label"
        num_classes = 4
        
    elif dataset_name == "banking77":
        dataset = load_dataset("PolyAI/banking77")
        train_data = dataset["train"]
        test_data = dataset["test"]
        text_column = "text"
        label_column = "label"
        num_classes = 77
        
    elif dataset_name == "financial_phrasebank":
        dataset = load_dataset("financial_phrasebank", "sentences_allagree")
        full_data = dataset["train"]
        split = full_data.train_test_split(test_size=0.2, seed=seed)
        train_data = split["train"]
        test_data = split["test"]
        text_column = "sentence"
        label_column = "label"
        num_classes = 3
    else:
        raise ValueError(f"Unknown dataset: {dataset_name}")
    
    # Sample n examples from training data
    indices = list(range(len(train_data)))
    random.seed(seed)
    random.shuffle(indices)
    selected_indices = indices[:min(n_samples, len(train_data))]
    train_subset = train_data.select(selected_indices)
    
    # Limit test set to 1000 for faster evaluation
    test_indices = list(range(min(1000, len(test_data))))
    test_subset = test_data.select(test_indices)
    
    return train_subset, test_subset, text_column, label_column, num_classes

def tokenize_dataset(dataset, tokenizer, text_column, label_column, max_length):
    """Tokenize dataset"""
    def tokenize_function(examples):
        return tokenizer(
            examples[text_column],
            padding="max_length",
            truncation=True,
            max_length=max_length
        )
    
    tokenized = dataset.map(tokenize_function, batched=True, remove_columns=dataset.column_names)
    tokenized = tokenized.rename_column(label_column if label_column in dataset.column_names else "label", "labels")
    tokenized.set_format("torch")
    
    return tokenized

def compute_metrics(eval_pred):
    """Compute accuracy and F1 scores"""
    predictions, labels = eval_pred
    predictions = np.argmax(predictions, axis=1)
    
    accuracy = accuracy_score(labels, predictions)
    f1_macro = f1_score(labels, predictions, average='macro', zero_division=0)
    f1_weighted = f1_score(labels, predictions, average='weighted', zero_division=0)
    
    return {
        'accuracy': accuracy,
        'f1_macro': f1_macro,
        'f1_weighted': f1_weighted
    }

def run_experiment(config: ExperimentConfig) -> ExperimentResult:
    """Run a single experiment"""
    print(f"\n{'='*80}")
    print(f"Starting experiment: {config.dataset_name}, n={config.n_samples}, r={config.rank}, seed={config.seed}")
    print(f"{'='*80}")
    
    set_all_seeds(config.seed)
    start_time = time.time()
    
    # Load dataset
    train_dataset, test_dataset, text_col, label_col, num_classes = load_and_prepare_dataset(
        config.dataset_name, config.n_samples, config.seed
    )
    
    print(f"Dataset loaded: {len(train_dataset)} train, {len(test_dataset)} test, {num_classes} classes")
    
    # Load tokenizer and model
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Using device: {device}")
    
    tokenizer = AutoTokenizer.from_pretrained(config.model_name)
    model = AutoModelForSequenceClassification.from_pretrained(
        config.model_name,
        num_labels=num_classes,
        ignore_mismatched_sizes=True
    )
    
    # Apply LoRA
    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=config.rank,
        lora_alpha=config.rank * 2,
        lora_dropout=0.1,
        target_modules=["q_lin", "v_lin"] if "distilbert" in config.model_name else ["query", "value"],
        inference_mode=False
    )
    
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()
    
    # Tokenize datasets
    train_tokenized = tokenize_dataset(train_dataset, tokenizer, text_col, label_col, config.max_length)
    test_tokenized = tokenize_dataset(test_dataset, tokenizer, text_col, label_col, config.max_length)
    
    # Training arguments
    output_dir = f"./temp_checkpoints/{config.dataset_name}_n{config.n_samples}_r{config.rank}_s{config.seed}"
    training_args = TrainingArguments(
        output_dir=output_dir,
        learning_rate=config.learning_rate,
        per_device_train_batch_size=config.batch_size,
        per_device_eval_batch_size=config.batch_size,
        num_train_epochs=config.num_epochs,
        weight_decay=0.01,
        evaluation_strategy="epoch",
        save_strategy="no",
        logging_steps=10,
        fp16=torch.cuda.is_available(),
        report_to="none",
        seed=config.seed,
        data_seed=config.seed,
    )
    
    # Data collator
    data_collator = DataCollatorWithPadding(tokenizer=tokenizer)
    
    # Trainer
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_tokenized,
        eval_dataset=test_tokenized,
        tokenizer=tokenizer,
        data_collator=data_collator,
        compute_metrics=compute_metrics,
    )
    
    # Train
    print("Starting training...")
    trainer.train()
    
    # Evaluate
    print("Evaluating...")
    eval_results = trainer.evaluate()
    
    training_time = time.time() - start_time
    
    result = ExperimentResult(
        dataset=config.dataset_name,
        n_samples=config.n_samples,
        rank=config.rank,
        seed=config.seed,
        accuracy=eval_results['eval_accuracy'],
        f1_macro=eval_results['eval_f1_macro'],
        f1_weighted=eval_results['eval_f1_weighted'],
        training_time=training_time,
        num_classes=num_classes
    )
    
    print(f"\nResults: Accuracy={result.accuracy:.4f}, F1-Macro={result.f1_macro:.4f}, Time={training_time:.1f}s")
    
    # Cleanup
    del model, trainer
    torch.cuda.empty_cache()
    
    # Remove temporary checkpoint directory
    if os.path.exists(output_dir):
        import shutil
        shutil.rmtree(output_dir, ignore_errors=True)
    
    return result

def main():
    print("="*80)
    print("Extended Dataset Validation")
    print("="*80)
    
    # Configuration
    datasets = ["ag_news", "banking77", "financial_phrasebank"]
    n_values = [10, 50, 100]
    ranks = [2, 8, 16]
    seeds = [42, 43, 44]
    
    all_results = []
    total_experiments = len(datasets) * len(n_values) * len(ranks) * len(seeds)
    
    print(f"\nTotal experiments to run: {total_experiments}")
    print(f"Datasets: {datasets}")
    print(f"n values: {n_values}")
    print(f"Ranks: {ranks}")
    print(f"Seeds: {seeds}")
    
    experiment_count = 0
    start_time = time.time()
    
    # Run all experiments
    for dataset_name in datasets:
        for n_samples in n_values:
            for rank in ranks:
                for seed in seeds:
                    experiment_count += 1
                    print(f"\n{'#'*80}")
                    print(f"Experiment {experiment_count}/{total_experiments}")
                    print(f"{'#'*80}")
                    
                    config = ExperimentConfig(
                        dataset_name=dataset_name,
                        n_samples=n_samples,
                        rank=rank,
                        seed=seed
                    )
                    
                    try:
                        result = run_experiment(config)
                        all_results.append(asdict(result))
                        
                        # Save intermediate results
                        with open("results/validation_datasets.json", "w") as f:
                            json.dump(all_results, f, indent=2)
                        
                    except Exception as e:
                        print(f"ERROR in experiment: {e}")
                        import traceback
                        traceback.print_exc()
                        continue
    
    total_time = time.time() - start_time
    
    # Aggregate results
    print(f"\n{'='*80}")
    print("FINAL RESULTS")
    print(f"{'='*80}")
    print(f"Total experiments completed: {len(all_results)}/{total_experiments}")
    print(f"Total time: {total_time/60:.1f} minutes")
    
    # Compute summary statistics
    summary = {}
    for dataset in datasets:
        summary[dataset] = {}
        for n in n_values:
            summary[dataset][f"n={n}"] = {}
            for r in ranks:
                filtered = [res for res in all_results 
                           if res['dataset'] == dataset 
                           and res['n_samples'] == n 
                           and res['rank'] == r]
                
                if filtered:
                    avg_acc = np.mean([res['accuracy'] for res in filtered])
                    std_acc = np.std([res['accuracy'] for res in filtered])
                    avg_f1 = np.mean([res['f1_macro'] for res in filtered])
                    
                    summary[dataset][f"n={n}"][f"r={r}"] = {
                        'accuracy_mean': float(avg_acc),
                        'accuracy_std': float(std_acc),
                        'f1_macro_mean': float(avg_f1),
                        'num_runs': len(filtered)
                    }
    
    print("\nSummary by dataset and configuration:")
    print(json.dumps(summary, indent=2))
    
    # Find best rank for each dataset and n
    print("\nBest rank for each configuration:")
    for dataset in datasets:
        for n in n_values:
            best_r = None
            best_acc = -1
            for r in ranks:
                key = f"r={r}"
                if key in summary[dataset][f"n={n}"]:
                    acc = summary[dataset][f"n={n}"][key]['accuracy_mean']
                    if acc > best_acc:
                        best_acc = acc
                        best_r = r
            print(f"{dataset}, n={n}: best r={best_r} (acc={best_acc:.4f})")
    
    # Save final results
    final_output = {
        "experiment_info": {
            "total_experiments": total_experiments,
            "completed_experiments": len(all_results),
            "total_time_minutes": total_time / 60,
            "datasets": datasets,
            "n_values": n_values,
            "ranks": ranks,
            "seeds": seeds,
            "timestamp": datetime.now().isoformat()
        },
        "all_results": all_results,
        "summary": summary
    }
    
    with open("results/validation_datasets.json", "w") as f:
        json.dump(final_output, f, indent=2)
    
    with open("results.json", "w") as f:
        json.dump(final_output, f, indent=2)
    
    print(f"\n✓ Results saved to results/validation_datasets.json and results.json")
    print(f"✓ Completed {len(all_results)}/{total_experiments} experiments successfully")

if __name__ == "__main__":
    main()