import os
import json
import sys
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from datetime import datetime

def print_progress(message):
    """Print progress messages with timestamp"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}")
    sys.stdout.flush()

def verify_gpu():
    """Verify GPU availability and print details"""
    print_progress("Checking GPU availability...")
    
    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0)
        gpu_memory = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        print_progress(f"✓ GPU detected: {gpu_name}")
        print_progress(f"✓ GPU memory: {gpu_memory:.2f} GB")
        return True
    else:
        print_progress("⚠ No GPU detected. Using CPU.")
        return False

def create_directory_structure():
    """Create required directory structure"""
    print_progress("Creating directory structure...")
    
    directories = ['data', 'outputs', 'models', 'results']
    created_dirs = []
    
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
        created_dirs.append(directory)
        print_progress(f"✓ Created/verified directory: {directory}/")
    
    return created_dirs

def download_model(model_name, cache_dir="./models"):
    """Download and verify a model and its tokenizer"""
    print_progress(f"Downloading model: {model_name}")
    
    try:
        # Download tokenizer
        print_progress(f"  - Downloading tokenizer...")
        tokenizer = AutoTokenizer.from_pretrained(
            model_name,
            cache_dir=cache_dir,
            trust_remote_code=True
        )
        
        # Download model
        print_progress(f"  - Downloading model weights...")
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            cache_dir=cache_dir,
            trust_remote_code=True,
            torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            low_cpu_mem_usage=True
        )
        
        # Get model size
        num_params = sum(p.numel() for p in model.parameters())
        num_params_m = num_params / 1_000_000
        
        print_progress(f"✓ Successfully downloaded {model_name} ({num_params_m:.1f}M parameters)")
        
        # Clean up memory
        del model
        del tokenizer
        torch.cuda.empty_cache() if torch.cuda.is_available() else None
        
        return True, num_params_m
    
    except Exception as e:
        print_progress(f"✗ Failed to download {model_name}: {str(e)}")
        return False, 0

def save_config(models_info, gpu_available):
    """Save configuration file with model information"""
    config = {
        "models": models_info,
        "gpu_available": gpu_available,
        "cache_directory": "./models",
        "setup_timestamp": datetime.now().isoformat()
    }
    
    config_path = "models_config.json"
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)
    
    print_progress(f"✓ Saved configuration to {config_path}")
    return config

def main():
    print_progress("=" * 60)
    print_progress("Environment Setup and Model Download")
    print_progress("=" * 60)
    
    results = {
        "timestamp": datetime.now().isoformat(),
        "gpu_available": False,
        "directories_created": [],
        "models_downloaded": [],
        "models_failed": [],
        "success": False
    }
    
    try:
        # Step 1: Verify GPU
        results["gpu_available"] = verify_gpu()
        print()
        
        # Step 2: Create directory structure
        results["directories_created"] = create_directory_structure()
        print()
        
        # Step 3: Download models
        print_progress("Downloading pre-trained models...")
        print_progress("This may take several minutes depending on your internet connection...")
        print()
        
        models_to_download = [
            "gpt2",  # GPT-2 124M
            "EleutherAI/pythia-160m",  # Pythia-160M
            "EleutherAI/pythia-410m"   # Pythia-410M
        ]
        
        models_info = {}
        
        for model_name in models_to_download:
            success, num_params = download_model(model_name, cache_dir="./models")
            
            if success:
                results["models_downloaded"].append(model_name)
                models_info[model_name] = {
                    "parameters_millions": num_params,
                    "status": "downloaded"
                }
            else:
                results["models_failed"].append(model_name)
                models_info[model_name] = {
                    "status": "failed"
                }
            print()
        
        # Step 4: Save configuration
        config = save_config(models_info, results["gpu_available"])
        print()
        
        # Step 5: Verify success
        all_downloaded = len(results["models_downloaded"]) == len(models_to_download)
        results["success"] = all_downloaded and len(results["directories_created"]) > 0
        
        # Print summary
        print_progress("=" * 60)
        print_progress("Setup Summary")
        print_progress("=" * 60)
        print_progress(f"GPU Available: {'Yes' if results['gpu_available'] else 'No'}")
        print_progress(f"Directories Created: {len(results['directories_created'])}")
        print_progress(f"Models Downloaded: {len(results['models_downloaded'])}/{len(models_to_download)}")
        
        if results["models_downloaded"]:
            print_progress("\nSuccessfully downloaded models:")
            for model in results["models_downloaded"]:
                params = models_info[model].get("parameters_millions", 0)
                print_progress(f"  ✓ {model} ({params:.1f}M parameters)")
        
        if results["models_failed"]:
            print_progress("\nFailed to download models:")
            for model in results["models_failed"]:
                print_progress(f"  ✗ {model}")
        
        print_progress("\nDirectory structure:")
        for directory in results["directories_created"]:
            print_progress(f"  ✓ {directory}/")
        
        print_progress("=" * 60)
        
        if results["success"]:
            print_progress("✓ Environment setup completed successfully!")
        else:
            print_progress("⚠ Environment setup completed with warnings.")
        
        print_progress("=" * 60)
        
    except Exception as e:
        print_progress(f"✗ Error during setup: {str(e)}")
        results["error"] = str(e)
        results["success"] = False
    
    finally:
        # Save results
        results_path = "results.json"
        with open(results_path, 'w') as f:
            json.dump(results, f, indent=2)
        print_progress(f"\n✓ Results saved to {results_path}")

if __name__ == "__main__":
    main()