import os
import json
import random
import numpy as np
import pandas as pd
from datasets import load_dataset
from collections import defaultdict
from pathlib import Path
import shutil

# Set random seeds for reproducibility
RANDOM_SEEDS = [42, 123, 456]
N_SHOTS = [10, 25, 50, 100]

# Dataset configurations
DATASET_CONFIGS = {
    'ag_news': {
        'path': 'ag_news',
        'config': None,
        'splits': {'train': 'train', 'test': 'test'},
        'text_col': 'text',
        'label_col': 'label',
        'num_classes': 4
    },
    'sst2': {
        'path': 'glue',
        'config': 'sst2',
        'splits': {'train': 'train', 'test': 'validation'},
        'text_col': 'sentence',
        'label_col': 'label',
        'num_classes': 2
    },
    'trec': {
        'path': 'trec',
        'config': None,
        'splits': {'train': 'train', 'test': 'test'},
        'text_col': 'text',
        'label_col': 'coarse_label',
        'num_classes': 6
    },
    'emotion': {
        'path': 'emotion',
        'config': None,
        'splits': {'train': 'train', 'test': 'test'},
        'text_col': 'text',
        'label_col': 'label',
        'num_classes': 6
    },
    'banking77': {
        'path': 'PolyAI/banking77',
        'config': None,
        'splits': {'train': 'train', 'test': 'test'},
        'text_col': 'text',
        'label_col': 'label',
        'num_classes': 77
    },
    'financial_phrasebank': {
        'path': 'financial_phrasebank',
        'config': 'sentences_allagree',
        'splits': {'train': 'train'},
        'text_col': 'sentence',
        'label_col': 'label',
        'num_classes': 3
    }
}

def set_seed(seed):
    """Set random seeds for reproducibility"""
    random.seed(seed)
    np.random.seed(seed)

def stratified_sample(dataset, text_col, label_col, n_per_class, seed):
    """Create stratified sample with n samples per class"""
    set_seed(seed)
    
    # Convert to pandas for easier manipulation
    df = dataset.to_pandas()
    
    # Group by label and sample
    sampled_dfs = []
    for label in sorted(df[label_col].unique()):
        label_df = df[df[label_col] == label]
        
        # If not enough samples, use all available
        n_samples = min(n_per_class, len(label_df))
        if n_samples < n_per_class:
            print(f"  Warning: Only {n_samples} samples available for label {label}, requested {n_per_class}")
        
        sampled = label_df.sample(n=n_samples, random_state=seed)
        sampled_dfs.append(sampled)
    
    result_df = pd.concat(sampled_dfs, ignore_index=True)
    
    # Shuffle the final dataset
    result_df = result_df.sample(frac=1, random_state=seed).reset_index(drop=True)
    
    return result_df

def create_train_test_split_for_financial(dataset, seed, train_ratio=0.8):
    """Create train/test split for financial_phrasebank which only has train split"""
    set_seed(seed)
    df = dataset.to_pandas()
    
    # Stratified split
    train_dfs = []
    test_dfs = []
    
    for label in sorted(df['label'].unique()):
        label_df = df[df['label'] == label]
        label_df = label_df.sample(frac=1, random_state=seed).reset_index(drop=True)
        
        n_train = int(len(label_df) * train_ratio)
        train_dfs.append(label_df[:n_train])
        test_dfs.append(label_df[n_train:])
    
    train_df = pd.concat(train_dfs, ignore_index=True).sample(frac=1, random_state=seed).reset_index(drop=True)
    test_df = pd.concat(test_dfs, ignore_index=True).sample(frac=1, random_state=seed).reset_index(drop=True)
    
    return train_df, test_df

def main():
    print("Starting dataset preparation...")
    
    # Create directories
    datasets_dir = Path("datasets")
    datasets_dir.mkdir(exist_ok=True)
    
    metadata = {
        'datasets': {},
        'n_shots': N_SHOTS,
        'seeds': RANDOM_SEEDS,
        'total_files': 0,
        'total_size_mb': 0
    }
    
    results = {
        'datasets_processed': [],
        'splits_created': [],
        'errors': []
    }
    
    # Process each dataset
    for dataset_name, config in DATASET_CONFIGS.items():
        print(f"\n{'='*60}")
        print(f"Processing dataset: {dataset_name}")
        print(f"{'='*60}")
        
        try:
            # Load dataset
            print(f"Loading {dataset_name}...")
            if config['config']:
                raw_dataset = load_dataset(config['path'], config['config'])
            else:
                raw_dataset = load_dataset(config['path'])
            
            # Get train and test splits
            train_split_name = config['splits']['train']
            train_dataset = raw_dataset[train_split_name]
            
            # Handle financial_phrasebank special case (no test split)
            if dataset_name == 'financial_phrasebank':
                print(f"Creating train/test split for {dataset_name}...")
                train_df, test_df = create_train_test_split_for_financial(train_dataset, RANDOM_SEEDS[0])
                
                # Save full test set
                test_path = datasets_dir / f"{dataset_name}_test.parquet"
                test_df.to_parquet(test_path, index=False)
                print(f"Saved test set: {len(test_df)} samples")
                
            else:
                test_split_name = config['splits']['test']
                test_dataset = raw_dataset[test_split_name]
                test_df = test_dataset.to_pandas()
                
                # Save full test set
                test_path = datasets_dir / f"{dataset_name}_test.parquet"
                test_df.to_parquet(test_path, index=False)
                print(f"Saved test set: {len(test_df)} samples")
                
                train_df = train_dataset.to_pandas()
            
            # Store metadata
            metadata['datasets'][dataset_name] = {
                'num_classes': config['num_classes'],
                'text_column': config['text_col'],
                'label_column': config['label_col'],
                'train_size': len(train_df),
                'test_size': len(test_df),
                'splits': {}
            }
            
            # Create few-shot splits
            for n_shot in N_SHOTS:
                print(f"\nCreating {n_shot}-shot splits...")
                
                for seed in RANDOM_SEEDS:
                    # Create stratified sample
                    if dataset_name == 'financial_phrasebank':
                        # Use the already split train_df
                        from datasets import Dataset
                        temp_dataset = Dataset.from_pandas(train_df)
                        sampled_df = stratified_sample(
                            temp_dataset,
                            config['text_col'],
                            config['label_col'],
                            n_shot,
                            seed
                        )
                    else:
                        sampled_df = stratified_sample(
                            train_dataset,
                            config['text_col'],
                            config['label_col'],
                            n_shot,
                            seed
                        )
                    
                    # Save to parquet
                    filename = f"{dataset_name}_{n_shot}shot_seed{seed}.parquet"
                    filepath = datasets_dir / filename
                    sampled_df.to_parquet(filepath, index=False)
                    
                    split_key = f"{n_shot}shot_seed{seed}"
                    metadata['datasets'][dataset_name]['splits'][split_key] = {
                        'filename': filename,
                        'num_samples': len(sampled_df),
                        'size_bytes': filepath.stat().st_size
                    }
                    
                    print(f"  Seed {seed}: {len(sampled_df)} samples -> {filename}")
                    
                    results['splits_created'].append({
                        'dataset': dataset_name,
                        'n_shot': n_shot,
                        'seed': seed,
                        'samples': len(sampled_df)
                    })
            
            results['datasets_processed'].append(dataset_name)
            print(f"\n✓ Completed {dataset_name}")
            
        except Exception as e:
            error_msg = f"Error processing {dataset_name}: {str(e)}"
            print(f"\n✗ {error_msg}")
            results['errors'].append(error_msg)
            continue
    
    # Calculate total storage
    total_size = 0
    total_files = 0
    for file in datasets_dir.glob("*.parquet"):
        total_size += file.stat().st_size
        total_files += 1
    
    total_size_mb = total_size / (1024 * 1024)
    metadata['total_files'] = total_files
    metadata['total_size_mb'] = round(total_size_mb, 2)
    
    print(f"\n{'='*60}")
    print("Summary")
    print(f"{'='*60}")
    print(f"Total datasets processed: {len(results['datasets_processed'])}")
    print(f"Total splits created: {len(results['splits_created'])}")
    print(f"Total files: {total_files}")
    print(f"Total storage: {total_size_mb:.2f} MB")
    print(f"Storage check: {'✓ PASS' if total_size_mb < 500 else '✗ FAIL'} (<500MB)")
    
    if results['errors']:
        print(f"\nErrors encountered: {len(results['errors'])}")
        for error in results['errors']:
            print(f"  - {error}")
    
    # Save metadata
    with open('metadata.json', 'w') as f:
        json.dump(metadata, f, indent=2)
    print("\n✓ Saved metadata.json")
    
    # Save results
    results['summary'] = {
        'total_datasets': len(results['datasets_processed']),
        'total_splits': len(results['splits_created']),
        'total_files': total_files,
        'total_size_mb': total_size_mb,
        'storage_ok': total_size_mb < 500
    }
    
    with open('results.json', 'w') as f:
        json.dump(results, f, indent=2)
    print("✓ Saved results.json")
    
    # Create requirements.txt
    requirements = [
        "datasets==2.16.1",
        "pandas==2.1.4",
        "numpy==1.24.3",
        "pyarrow==14.0.2",
        "transformers==4.36.2",
        "torch==2.1.2",
        "scikit-learn==1.3.2",
        "accelerate==0.25.0",
        "peft==0.7.1",
        "bitsandbytes==0.41.3"
    ]
    
    with open('requirements.txt', 'w') as f:
        f.write('\n'.join(requirements))
    print("✓ Saved requirements.txt")
    
    print("\n" + "="*60)
    print("Dataset preparation complete!")
    print("="*60)

if __name__ == "__main__":
    main()