import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List

import numpy as np
import torch
from datasets import load_dataset, Dataset
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    TrainingArguments,
    Trainer,
    DataCollatorWithPadding,
    set_seed,
)
from peft import LoraConfig, get_peft_model, TaskType
from sklearn.metrics import accuracy_score, f1_score

device = "cuda" if torch.cuda.is_available() else "cpu"
print(f"Using device: {device}")

DATASET_CONFIGS = {
    "sst2": {
        "name": "glue",
        "config": "sst2",
        "text_column": "sentence",
        "label_column": "label",
        "num_labels": 2,
    },
    "trec": {
        "name": "trec",
        "config": None,
        "text_column": "text",
        "label_column": "coarse_label",
        "num_labels": 6,
    },
}

RANKS = [2, 8, 16]
SAMPLE_SIZES = [25, 50]
SEEDS = [42, 123]
MAX_LENGTH = 128
BATCH_SIZE = 8
LEARNING_RATE = 3e-4
NUM_EPOCHS = 10
MAX_STEPS = 500


def load_and_sample_dataset(dataset_name: str, n_samples: int, seed: int):
    config = DATASET_CONFIGS[dataset_name]
    
    if config["config"]:
        dataset = load_dataset(config["name"], config["config"])
    else:
        dataset = load_dataset(config["name"])
    
    train_dataset = dataset["train"]
    
    if dataset_name == "sst2":
        test_dataset = dataset["validation"]
    elif dataset_name == "trec":
        test_dataset = dataset["test"]
    else:
        test_dataset = dataset["validation"] if "validation" in dataset else dataset["test"]
    
    np.random.seed(seed)
    indices = np.random.choice(len(train_dataset), size=min(n_samples, len(train_dataset)), replace=False)
    sampled_train = train_dataset.select(indices)
    
    return sampled_train, test_dataset, config


def preprocess_function(examples, tokenizer, text_column):
    return tokenizer(
        examples[text_column],
        truncation=True,
        padding=False,
        max_length=MAX_LENGTH,
    )


def compute_metrics(eval_pred):
    predictions, labels = eval_pred
    predictions = np.argmax(predictions, axis=1)
    
    accuracy = accuracy_score(labels, predictions)
    f1 = f1_score(labels, predictions, average="macro")
    
    return {
        "accuracy": accuracy,
        "f1": f1,
    }


def train_model(dataset_name: str, n_samples: int, rank: int, seed: int) -> Dict:
    print(f"\n{'='*80}")
    print(f"Training: dataset={dataset_name}, n={n_samples}, rank={rank}, seed={seed}")
    print(f"{'='*80}")
    
    set_seed(seed)
    
    train_dataset, test_dataset, config = load_and_sample_dataset(dataset_name, n_samples, seed)
    
    tokenizer = AutoTokenizer.from_pretrained("gpt2")
    tokenizer.pad_token = tokenizer.eos_token
    
    text_column = config["text_column"]
    label_column = config["label_column"]
    num_labels = config["num_labels"]
    
    train_dataset = train_dataset.map(
        lambda x: preprocess_function(x, tokenizer, text_column),
        batched=True,
        remove_columns=train_dataset.column_names,
    )
    train_dataset = train_dataset.rename_column(label_column if label_column in train_dataset.column_names else "label", "labels")
    
    test_dataset = test_dataset.map(
        lambda x: preprocess_function(x, tokenizer, text_column),
        batched=True,
        remove_columns=test_dataset.column_names,
    )
    test_dataset = test_dataset.rename_column(label_column if label_column in test_dataset.column_names else "label", "labels")
    
    model = AutoModelForSequenceClassification.from_pretrained(
        "gpt2",
        num_labels=num_labels,
        pad_token_id=tokenizer.eos_token_id,
    )
    model.config.pad_token_id = tokenizer.pad_token_id
    
    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=rank,
        lora_alpha=rank * 2,
        lora_dropout=0.1,
        target_modules=["c_attn"],
        inference_mode=False,
    )
    
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()
    
    data_collator = DataCollatorWithPadding(tokenizer=tokenizer)
    
    output_dir = f"./checkpoints/{dataset_name}_n{n_samples}_r{rank}_s{seed}"
    
    training_args = TrainingArguments(
        output_dir=output_dir,
        num_train_epochs=NUM_EPOCHS,
        max_steps=MAX_STEPS,
        per_device_train_batch_size=BATCH_SIZE,
        per_device_eval_batch_size=BATCH_SIZE * 2,
        learning_rate=LEARNING_RATE,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="no",
        logging_steps=10,
        load_best_model_at_end=False,
        report_to="none",
        seed=seed,
        remove_unused_columns=True,
    )
    
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=test_dataset,
        tokenizer=tokenizer,
        data_collator=data_collator,
        compute_metrics=compute_metrics,
    )
    
    start_time = time.time()
    train_result = trainer.train()
    training_time = time.time() - start_time
    
    eval_result = trainer.evaluate()
    
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total_params = sum(p.numel() for p in model.parameters())
    
    results = {
        "dataset": dataset_name,
        "n_samples": n_samples,
        "rank": rank,
        "seed": seed,
        "accuracy": eval_result["eval_accuracy"],
        "f1": eval_result["eval_f1"],
        "loss": eval_result["eval_loss"],
        "training_time": training_time,
        "trainable_params": trainable_params,
        "total_params": total_params,
        "train_loss": train_result.training_loss,
    }
    
    print(f"\nResults: accuracy={results['accuracy']:.4f}, f1={results['f1']:.4f}")
    
    del model
    del trainer
    torch.cuda.empty_cache()
    
    return results


def main():
    os.makedirs("results", exist_ok=True)
    os.makedirs("checkpoints", exist_ok=True)
    
    all_results = []
    total_runs = len(DATASET_CONFIGS) * len(SAMPLE_SIZES) * len(RANKS) * len(SEEDS)
    current_run = 0
    
    for dataset_name in DATASET_CONFIGS.keys():
        for n_samples in SAMPLE_SIZES:
            for rank in RANKS:
                for seed in SEEDS:
                    current_run += 1
                    print(f"\n{'#'*80}")
                    print(f"Run {current_run}/{total_runs}")
                    print(f"{'#'*80}")
                    
                    try:
                        result = train_model(dataset_name, n_samples, rank, seed)
                        all_results.append(result)
                        
                        temp_output = {
                            "runs_completed": len(all_results),
                            "total_runs": total_runs,
                            "results": all_results,
                        }
                        with open("results/gpt2_validation.json", "w") as f:
                            json.dump(temp_output, f, indent=2)
                        
                    except Exception as e:
                        print(f"Error in run {current_run}: {e}")
                        import traceback
                        traceback.print_exc()
    
    summary = {
        "total_runs": total_runs,
        "completed_runs": len(all_results),
        "results": all_results,
    }
    
    with open("results/gpt2_validation.json", "w") as f:
        json.dump(summary, f, indent=2)
    
    with open("results.json", "w") as f:
        json.dump(summary, f, indent=2)
    
    print(f"\n{'='*80}")
    print(f"All experiments completed!")
    print(f"Completed {len(all_results)}/{total_runs} runs")
    print(f"Results saved to results/gpt2_validation.json and results.json")
    print(f"{'='*80}")
    
    print("\n=== Summary Statistics ===")
    for dataset_name in DATASET_CONFIGS.keys():
        for n_samples in SAMPLE_SIZES:
            print(f"\nDataset: {dataset_name}, n={n_samples}")
            for rank in RANKS:
                dataset_results = [
                    r for r in all_results
                    if r["dataset"] == dataset_name
                    and r["n_samples"] == n_samples
                    and r["rank"] == rank
                ]
                if dataset_results:
                    avg_acc = np.mean([r["accuracy"] for r in dataset_results])
                    std_acc = np.std([r["accuracy"] for r in dataset_results])
                    print(f"  Rank {rank}: accuracy={avg_acc:.4f} ± {std_acc:.4f}")


if __name__ == "__main__":
    main()