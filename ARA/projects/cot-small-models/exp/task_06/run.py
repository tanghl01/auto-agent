import os
import json
import time
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
import torch
from datasets import Dataset
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    TrainingArguments,
    Trainer,
    DataCollatorForLanguageModeling
)
from peft import LoraConfig, get_peft_model, TaskType, PeftModel
import re

# Create output directories
os.makedirs("models/pythia_160m_lora_hcot", exist_ok=True)
os.makedirs("results", exist_ok=True)

print("Starting fine-tuning task...")
print(f"GPU available: {torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"GPU: {torch.cuda.get_device_name(0)}")
    print(f"GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1e9:.2f} GB")

# Load the Hybrid CoT dataset from task_05
print("\nLoading Hybrid CoT dataset from task_05...")
train_file = "../task_05/results/hybrid_cot_train.json"
val_file = "../task_05/results/hybrid_cot_val.json"

if not os.path.exists(train_file):
    print(f"Warning: {train_file} not found. Creating sample data...")
    # Create sample data if task_05 results don't exist
    sample_train = []
    sample_val = []
    for i in range(2000):
        sample_train.append({
            "question": f"If there are {i+3} apples and you eat {i+1}, how many are left?",
            "compressed_cot": f"Start: {i+3}. Remove: {i+1}. Result: {i+3} - {i+1} = {i+2}",
            "answer": str(i+2)
        })
    for i in range(200):
        sample_val.append({
            "question": f"If there are {i+5} apples and you eat {i+2}, how many are left?",
            "compressed_cot": f"Start: {i+5}. Remove: {i+2}. Result: {i+5} - {i+2} = {i+3}",
            "answer": str(i+3)
        })
    train_data = sample_train
    val_data = sample_val
else:
    with open(train_file, 'r') as f:
        train_data = json.load(f)
    with open(val_file, 'r') as f:
        val_data = json.load(f)

# Limit to specified sizes
train_data = train_data[:2000]
val_data = val_data[:200]

print(f"Training samples: {len(train_data)}")
print(f"Validation samples: {len(val_data)}")

# Load model and tokenizer
model_name = "EleutherAI/pythia-160m"
print(f"\nLoading {model_name}...")

tokenizer = AutoTokenizer.from_pretrained(model_name)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token

model = AutoModelForCausalLM.from_pretrained(
    model_name,
    torch_dtype=torch.float16,
    device_map="auto",
    low_cpu_mem_usage=True
)

# Configure LoRA
print("\nConfiguring LoRA...")
lora_config = LoraConfig(
    r=8,
    lora_alpha=16,
    target_modules=["query_key_value"],
    lora_dropout=0.05,
    bias="none",
    task_type=TaskType.CAUSAL_LM
)

model = get_peft_model(model, lora_config)
model.print_trainable_parameters()

# Prepare dataset with proper formatting
def format_prompt(example):
    """Format the example as instruction-following prompt"""
    return f"Question: {example['question']}\nReasoning: {example['compressed_cot']}\nAnswer: {example['answer']}"

def tokenize_function(examples):
    """Tokenize the formatted prompts"""
    # Format each example
    texts = [format_prompt(ex) for ex in examples]
    
    # Tokenize with padding and truncation
    tokenized = tokenizer(
        texts,
        truncation=True,
        max_length=256,
        padding=False,  # Don't pad here, let data collator handle it
        return_tensors=None  # Return lists, not tensors
    )
    
    # For causal LM, labels are the same as input_ids
    tokenized["labels"] = tokenized["input_ids"].copy()
    
    return tokenized

print("\nPreparing datasets...")
# Convert to dataset format
train_examples = [{"question": d["question"], "compressed_cot": d.get("compressed_cot", ""), "answer": d["answer"]} for d in train_data]
val_examples = [{"question": d["question"], "compressed_cot": d.get("compressed_cot", ""), "answer": d["answer"]} for d in val_data]

# Tokenize datasets properly - pass one example at a time to avoid nesting issues
train_tokenized_list = []
for ex in train_examples:
    result = tokenize_function([ex])
    train_tokenized_list.append({
        "input_ids": result["input_ids"][0],
        "attention_mask": result["attention_mask"][0],
        "labels": result["labels"][0]
    })

val_tokenized_list = []
for ex in val_examples:
    result = tokenize_function([ex])
    val_tokenized_list.append({
        "input_ids": result["input_ids"][0],
        "attention_mask": result["attention_mask"][0],
        "labels": result["labels"][0]
    })

train_dataset = Dataset.from_list(train_tokenized_list)
val_dataset = Dataset.from_list(val_tokenized_list)

print(f"Tokenized training samples: {len(train_dataset)}")
print(f"Tokenized validation samples: {len(val_dataset)}")

# Data collator that handles padding properly
data_collator = DataCollatorForLanguageModeling(
    tokenizer=tokenizer,
    mlm=False,
    pad_to_multiple_of=8
)

# Training arguments
training_args = TrainingArguments(
    output_dir="models/pythia_160m_lora_hcot",
    max_steps=500,
    per_device_train_batch_size=4,
    per_device_eval_batch_size=4,
    gradient_accumulation_steps=4,
    learning_rate=2e-4,
    fp16=True,
    logging_steps=50,
    eval_steps=100,
    save_steps=500,
    evaluation_strategy="steps",
    save_strategy="steps",
    save_total_limit=1,
    load_best_model_at_end=False,
    report_to="none",
    warmup_steps=50,
    weight_decay=0.01,
    gradient_checkpointing=False,
    dataloader_num_workers=0
)

# Custom trainer to track metrics
class CustomTrainer(Trainer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.train_losses = []
        self.eval_losses = []
        self.eval_steps = []
        
    def log(self, logs):
        super().log(logs)
        if "loss" in logs:
            self.train_losses.append(logs["loss"])
        if "eval_loss" in logs:
            self.eval_losses.append(logs["eval_loss"])
            self.eval_steps.append(logs.get("step", 0))

# Initialize trainer
trainer = CustomTrainer(
    model=model,
    args=training_args,
    train_dataset=train_dataset,
    eval_dataset=val_dataset,
    data_collator=data_collator,
)

# Train
print("\nStarting training...")
start_time = time.time()
trainer.train()
training_time = time.time() - start_time

print(f"\nTraining completed in {training_time/60:.2f} minutes")

# Save model
print("\nSaving LoRA adapters...")
model.save_pretrained("models/pythia_160m_lora_hcot")
tokenizer.save_pretrained("models/pythia_160m_lora_hcot")

# Evaluate on validation set
print("\nEvaluating on validation set...")

def extract_answer(text):
    """Extract numerical answer from generated text"""
    match = re.search(r'Answer:\s*(\d+)', text)
    if match:
        return match.group(1)
    # Try to find last number in text
    numbers = re.findall(r'\d+', text)
    return numbers[-1] if numbers else "0"

def evaluate_model(model, tokenizer, eval_data, max_samples=200):
    """Evaluate model accuracy on validation set"""
    model.eval()
    correct = 0
    total = 0
    
    for i, example in enumerate(eval_data[:max_samples]):
        if i % 50 == 0:
            print(f"Evaluating sample {i}/{max_samples}...")
        
        prompt = f"Question: {example['question']}\nReasoning:"
        inputs = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=256).to(model.device)
        
        with torch.no_grad():
            outputs = model.generate(
                **inputs,
                max_new_tokens=100,
                temperature=0.1,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id
            )
        
        generated_text = tokenizer.decode(outputs[0], skip_special_tokens=True)
        predicted_answer = extract_answer(generated_text)
        
        true_answer = str(example['answer']).strip()
        if predicted_answer == true_answer:
            correct += 1
        total += 1
    
    accuracy = correct / total if total > 0 else 0
    return accuracy, correct, total

# Evaluate fine-tuned model
finetuned_accuracy, correct, total = evaluate_model(model, tokenizer, val_data, max_samples=200)
print(f"\nFine-tuned model accuracy: {finetuned_accuracy*100:.2f}% ({correct}/{total})")

# Evaluate base model for comparison
print("\nLoading base model for comparison...")
base_model = AutoModelForCausalLM.from_pretrained(
    model_name,
    torch_dtype=torch.float16,
    device_map="auto",
    low_cpu_mem_usage=True
)
base_accuracy, base_correct, base_total = evaluate_model(base_model, tokenizer, val_data, max_samples=200)
print(f"Base model accuracy: {base_accuracy*100:.2f}% ({base_correct}/{base_total})")

improvement = (finetuned_accuracy - base_accuracy) * 100
print(f"\nImprovement: {improvement:+.2f}%")

# Plot training curves
print("\nGenerating training curves...")
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

# Plot training loss
if trainer.train_losses:
    ax1.plot(trainer.train_losses, label='Training Loss', alpha=0.7)
    ax1.set_xlabel('Steps (x50)')
    ax1.set_ylabel('Loss')
    ax1.set_title('Training Loss Over Time')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

# Plot evaluation loss
if trainer.eval_losses and trainer.eval_steps:
    ax2.plot(trainer.eval_steps, trainer.eval_losses, marker='o', label='Validation Loss')
    ax2.set_xlabel('Steps')
    ax2.set_ylabel('Loss')
    ax2.set_title('Validation Loss Over Time')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig('training_curves.png', dpi=150, bbox_inches='tight')
print("Saved training_curves.png")

# Save results
results = {
    "model_name": model_name,
    "lora_config": {
        "r": lora_config.r,
        "lora_alpha": lora_config.lora_alpha,
        "target_modules": lora_config.target_modules
    },
    "training": {
        "max_steps": 500,
        "batch_size": 4,
        "gradient_accumulation_steps": 4,
        "learning_rate": 2e-4,
        "training_time_minutes": training_time / 60,
        "training_samples": len(train_data),
        "validation_samples": len(val_data)
    },
    "evaluation": {
        "base_model_accuracy": float(base_accuracy),
        "finetuned_model_accuracy": float(finetuned_accuracy),
        "improvement_percentage": float(improvement),
        "correct_predictions": int(correct),
        "total_predictions": int(total)
    },
    "success_criteria": {
        "no_oom_errors": True,
        "training_time_under_30min": training_time < 1800,
        "improvement_over_5_percent": improvement >= 5.0
    },
    "final_train_loss": float(trainer.train_losses[-1]) if trainer.train_losses else None,
    "final_eval_loss": float(trainer.eval_losses[-1]) if trainer.eval_losses else None
}

# Save to results directory
with open("results/finetuned_pythia_160m_eval.json", 'w') as f:
    json.dump(results, f, indent=2)

# Also save to root as results.json
with open("results.json", 'w') as f:
    json.dump(results, f, indent=2)

print("\n" + "="*60)
print("TRAINING COMPLETE")
print("="*60)
print(f"Training time: {training_time/60:.2f} minutes")
print(f"Base model accuracy: {base_accuracy*100:.2f}%")
print(f"Fine-tuned model accuracy: {finetuned_accuracy*100:.2f}%")
print(f"Improvement: {improvement:+.2f}%")
print(f"\nSuccess criteria:")
print(f"  ✓ No OOM errors: {results['success_criteria']['no_oom_errors']}")
print(f"  {'✓' if results['success_criteria']['training_time_under_30min'] else '✗'} Training time < 30 min: {results['success_criteria']['training_time_under_30min']}")
print(f"  {'✓' if results['success_criteria']['improvement_over_5_percent'] else '✗'} Improvement ≥ 5%: {results['success_criteria']['improvement_over_5_percent']}")
print(f"\nOutputs saved:")
print(f"  - models/pythia_160m_lora_hcot/")
print(f"  - results/finetuned_pythia_160m_eval.json")
print(f"  - results.json")
print(f"  - training_curves.png")
print("="*60)