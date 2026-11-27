import json
import os
import random
import time
from pathlib import Path
from datetime import datetime
import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    get_linear_schedule_with_warmup,
)
from torch.optim import AdamW
from datasets import load_from_disk
from tqdm import tqdm

def set_seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

class TextDataset(Dataset):
    def __init__(self, texts, labels, tokenizer, max_length=128):
        self.texts = texts
        self.labels = labels
        self.tokenizer = tokenizer
        self.max_length = max_length
    
    def __len__(self):
        return len(self.texts)
    
    def __getitem__(self, idx):
        encoding = self.tokenizer(
            self.texts[idx],
            truncation=True,
            padding='max_length',
            max_length=self.max_length,
            return_tensors='pt'
        )
        return {
            'input_ids': encoding['input_ids'].squeeze(),
            'attention_mask': encoding['attention_mask'].squeeze(),
            'labels': torch.tensor(self.labels[idx], dtype=torch.long)
        }

def freeze_base_model(model):
    for name, param in model.named_parameters():
        if 'classifier' not in name and 'pre_classifier' not in name:
            param.requires_grad = False

def train_epoch(model, dataloader, optimizer, scheduler, device):
    model.train()
    total_loss = 0
    correct = 0
    total = 0
    
    for batch in dataloader:
        input_ids = batch['input_ids'].to(device)
        attention_mask = batch['attention_mask'].to(device)
        labels = batch['labels'].to(device)
        
        optimizer.zero_grad()
        outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
        loss = outputs.loss
        
        loss.backward()
        optimizer.step()
        scheduler.step()
        
        total_loss += loss.item()
        predictions = torch.argmax(outputs.logits, dim=-1)
        correct += (predictions == labels).sum().item()
        total += labels.size(0)
    
    return total_loss / len(dataloader), correct / total

def evaluate(model, dataloader, device):
    model.eval()
    correct = 0
    total = 0
    
    with torch.no_grad():
        for batch in dataloader:
            input_ids = batch['input_ids'].to(device)
            attention_mask = batch['attention_mask'].to(device)
            labels = batch['labels'].to(device)
            
            outputs = model(input_ids=input_ids, attention_mask=attention_mask)
            predictions = torch.argmax(outputs.logits, dim=-1)
            correct += (predictions == labels).sum().item()
            total += labels.size(0)
    
    return correct / total

def load_dataset_split(dataset_name, n_samples, seed):
    dataset_path = Path(f"../task_01/datasets/{dataset_name}/n_{n_samples}_seed_{seed}")
    
    if not dataset_path.exists():
        print(f"Warning: Dataset not found at {dataset_path}")
        return None, None
    
    try:
        train_data = load_from_disk(str(dataset_path / "train"))
        test_data = load_from_disk(str(dataset_path / "test"))
        return train_data, test_data
    except Exception as e:
        print(f"Error loading dataset {dataset_name}: {e}")
        return None, None

def train_model(dataset_name, n_samples, seed, device, results_dir):
    print(f"\nTraining {dataset_name} with n={n_samples}, seed={seed}")
    set_seed(seed)
    
    train_data, test_data = load_dataset_split(dataset_name, n_samples, seed)
    if train_data is None:
        return None
    
    tokenizer = AutoTokenizer.from_pretrained('distilbert-base-uncased')
    
    num_labels = len(set(train_data['label']))
    model = AutoModelForSequenceClassification.from_pretrained(
        'distilbert-base-uncased',
        num_labels=num_labels
    )
    
    freeze_base_model(model)
    model.to(device)
    
    train_texts = train_data['text']
    train_labels = train_data['label']
    test_texts = test_data['text']
    test_labels = test_data['label']
    
    train_dataset = TextDataset(train_texts, train_labels, tokenizer)
    test_dataset = TextDataset(test_texts, test_labels, tokenizer)
    
    train_loader = DataLoader(train_dataset, batch_size=16, shuffle=True)
    test_loader = DataLoader(test_dataset, batch_size=32, shuffle=False)
    
    optimizer = AdamW(filter(lambda p: p.requires_grad, model.parameters()), lr=3e-4)
    
    num_training_steps = len(train_loader) * 20
    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        num_warmup_steps=int(0.1 * num_training_steps),
        num_training_steps=num_training_steps
    )
    
    best_val_acc = 0
    patience = 5
    patience_counter = 0
    best_model_state = None
    
    for epoch in range(20):
        train_loss, train_acc = train_epoch(model, train_loader, optimizer, scheduler, device)
        val_acc = evaluate(model, test_loader, device)
        
        print(f"Epoch {epoch+1}/20 - Train Loss: {train_loss:.4f}, Train Acc: {train_acc:.4f}, Val Acc: {val_acc:.4f}")
        
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            best_model_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= patience:
                print(f"Early stopping at epoch {epoch+1}")
                break
    
    if best_model_state is not None:
        model.load_state_dict(best_model_state)
    
    final_train_acc = evaluate(model, train_loader, device)
    final_test_acc = evaluate(model, test_loader, device)
    
    checkpoint_dir = results_dir / f"checkpoints/{dataset_name}_n{n_samples}_seed{seed}"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), checkpoint_dir / "model.pt")
    
    return {
        'dataset': dataset_name,
        'n_samples': n_samples,
        'seed': seed,
        'train_accuracy': final_train_acc,
        'test_accuracy': final_test_acc,
        'best_val_accuracy': best_val_acc
    }

def main():
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Using device: {device}")
    
    results_dir = Path(".")
    results_dir.mkdir(exist_ok=True)
    
    datasets = ['sst2', 'agnews', 'trec', 'yelp', 'dbpedia', 'yahoo']
    n_samples_list = [10, 25, 50, 100]
    seeds = [42, 43, 44]
    
    all_results = []
    
    start_time = time.time()
    max_training_time = 30 * 60
    
    for dataset_name in datasets:
        for n_samples in n_samples_list:
            for seed in seeds:
                elapsed_time = time.time() - start_time
                if elapsed_time > max_training_time:
                    print(f"\nReached 30 minute time limit. Stopping training.")
                    break
                
                try:
                    result = train_model(dataset_name, n_samples, seed, device, results_dir)
                    if result is not None:
                        all_results.append(result)
                        
                        with open('results.json', 'w') as f:
                            json.dump(all_results, f, indent=2)
                        
                        print(f"Result: Train Acc: {result['train_accuracy']:.4f}, Test Acc: {result['test_accuracy']:.4f}")
                except Exception as e:
                    print(f"Error training {dataset_name} n={n_samples} seed={seed}: {e}")
                    continue
            
            if time.time() - start_time > max_training_time:
                break
        
        if time.time() - start_time > max_training_time:
            break
    
    final_results = {
        'timestamp': datetime.now().isoformat(),
        'device': str(device),
        'total_configurations': len(all_results),
        'results': all_results
    }
    
    with open('results.json', 'w') as f:
        json.dump(final_results, f, indent=2)
    
    baseline_results = {
        'method': 'baseline_linear_probing',
        'timestamp': datetime.now().isoformat(),
        'results': all_results
    }
    
    baseline_results_path = Path('results')
    baseline_results_path.mkdir(exist_ok=True)
    
    with open(baseline_results_path / 'baseline_linear_probing.json', 'w') as f:
        json.dump(baseline_results, f, indent=2)
    
    print(f"\nTraining completed!")
    print(f"Total configurations trained: {len(all_results)}")
    print(f"Results saved to results.json and results/baseline_linear_probing.json")

if __name__ == "__main__":
    main()