import json
import random
import os
from typing import List, Dict, Any
from datasets import load_dataset

random.seed(42)

print("=" * 80)
print("Dataset Preparation and Format Generation")
print("=" * 80)

os.makedirs("data", exist_ok=True)

# =============================================================================
# 1. Download and prepare GSM8K subset (500 problems)
# =============================================================================
print("\n[1/5] Downloading GSM8K dataset...")
try:
    gsm8k = load_dataset("gsm8k", "main", split="train")
    gsm8k_sample = gsm8k.shuffle(seed=42).select(range(500))
    
    gsm8k_data = []
    for item in gsm8k_sample:
        question = item["question"]
        answer_text = item["answer"]
        final_answer = answer_text.split("####")[-1].strip()
        
        gsm8k_data.append({
            "question": question,
            "answer": final_answer,
            "reasoning_chain": answer_text.split("####")[0].strip(),
            "task_type": "arithmetic"
        })
    
    with open("data/gsm8k_500.json", "w") as f:
        json.dump(gsm8k_data, f, indent=2)
    
    print(f"✓ Saved {len(gsm8k_data)} GSM8K problems to data/gsm8k_500.json")
except Exception as e:
    print(f"✗ Error loading GSM8K: {e}")
    gsm8k_data = []

# =============================================================================
# 2. Generate synthetic syllogisms (300 problems)
# =============================================================================
print("\n[2/5] Generating synthetic syllogisms...")

categories = [
    "mammals", "birds", "fish", "reptiles", "insects", "trees", "flowers",
    "fruits", "vegetables", "metals", "gases", "liquids", "solids",
    "students", "teachers", "doctors", "engineers", "artists", "athletes"
]

properties = [
    "mortal", "living", "breathing", "growing", "moving", "thinking",
    "carbon-based", "water-dependent", "energy-consuming", "conscious",
    "organized", "structured", "complex", "simple", "natural", "artificial"
]

syllogism_templates = [
    {
        "type": "AAA-1",
        "premise1": "All {A} are {B}",
        "premise2": "All {B} are {C}",
        "conclusion": "All {A} are {C}",
        "valid": True
    },
    {
        "type": "EAE-1",
        "premise1": "No {A} are {B}",
        "premise2": "All {C} are {B}",
        "conclusion": "No {C} are {A}",
        "valid": True
    },
    {
        "type": "AII-1",
        "premise1": "All {A} are {B}",
        "premise2": "Some {C} are {A}",
        "conclusion": "Some {C} are {B}",
        "valid": True
    },
    {
        "type": "EIO-1",
        "premise1": "No {A} are {B}",
        "premise2": "Some {C} are {A}",
        "conclusion": "Some {C} are not {B}",
        "valid": True
    },
    {
        "type": "INVALID-1",
        "premise1": "All {A} are {B}",
        "premise2": "All {C} are {B}",
        "conclusion": "All {A} are {C}",
        "valid": False
    },
    {
        "type": "INVALID-2",
        "premise1": "Some {A} are {B}",
        "premise2": "Some {B} are {C}",
        "conclusion": "Some {A} are {C}",
        "valid": False
    }
]

syllogisms_data = []
for i in range(300):
    template = random.choice(syllogism_templates)
    
    if random.random() < 0.5:
        A = random.choice(categories)
        B = random.choice(properties)
        C = random.choice([c for c in categories if c != A])
    else:
        A = random.choice(properties)
        B = random.choice(properties)
        while B == A:
            B = random.choice(properties)
        C = random.choice(categories)
    
    premise1 = template["premise1"].format(A=A, B=B, C=C)
    premise2 = template["premise2"].format(A=A, B=B, C=C)
    conclusion = template["conclusion"].format(A=A, B=B, C=C)
    
    question = f"{premise1}. {premise2}. Does it follow that: {conclusion}?"
    answer = "Yes" if template["valid"] else "No"
    
    reasoning = f"Given: {premise1}\nGiven: {premise2}\n"
    if template["valid"]:
        reasoning += f"By the {template['type']} syllogistic form, the conclusion '{conclusion}' is valid."
    else:
        reasoning += f"The {template['type']} form is invalid. The conclusion '{conclusion}' does not necessarily follow."
    
    syllogisms_data.append({
        "question": question,
        "answer": answer,
        "reasoning_chain": reasoning,
        "task_type": "logical_reasoning"
    })

with open("data/syllogisms_300.json", "w") as f:
    json.dump(syllogisms_data, f, indent=2)

print(f"✓ Saved {len(syllogisms_data)} syllogisms to data/syllogisms_300.json")

# =============================================================================
# 3. Generate boolean SAT problems (200 instances)
# =============================================================================
print("\n[3/5] Generating boolean SAT problems...")

def generate_sat_problem(num_vars=3, num_clauses=4):
    vars_list = [chr(65 + i) for i in range(num_vars)]
    
    clauses = []
    for _ in range(num_clauses):
        clause_size = random.randint(2, min(3, num_vars))
        clause_vars = random.sample(vars_list, clause_size)
        clause = []
        for var in clause_vars:
            if random.random() < 0.5:
                clause.append(f"¬{var}")
            else:
                clause.append(var)
        clauses.append(clause)
    
    assignment = {var: random.choice([True, False]) for var in vars_list}
    
    satisfied = all(
        any(
            (literal.startswith("¬") and not assignment[literal[1:]]) or
            (not literal.startswith("¬") and assignment[literal])
            for literal in clause
        )
        for clause in clauses
    )
    
    return clauses, assignment, satisfied, vars_list

sat_data = []
for i in range(200):
    num_vars = random.randint(3, 5)
    num_clauses = random.randint(3, 6)
    
    clauses, assignment, satisfied, vars_list = generate_sat_problem(num_vars, num_clauses)
    
    clause_strs = [" ∨ ".join(clause) for clause in clauses]
    formula = " ∧ ".join([f"({c})" for c in clause_strs])
    
    assignment_str = ", ".join([f"{k}={v}" for k, v in assignment.items()])
    
    question = f"Is the following boolean formula satisfiable with the assignment [{assignment_str}]?\nFormula: {formula}"
    answer = "Yes" if satisfied else "No"
    
    reasoning = f"Evaluating each clause:\n"
    for idx, clause in enumerate(clauses):
        clause_eval = []
        for literal in clause:
            if literal.startswith("¬"):
                var = literal[1:]
                val = not assignment[var]
                clause_eval.append(f"¬{var}={val}")
            else:
                val = assignment[literal]
                clause_eval.append(f"{literal}={val}")
        
        clause_satisfied = any(
            (literal.startswith("¬") and not assignment[literal[1:]]) or
            (not literal.startswith("¬") and assignment[literal])
            for literal in clause
        )
        reasoning += f"Clause {idx + 1} ({' ∨ '.join(clause)}): {' ∨ '.join(clause_eval)} = {clause_satisfied}\n"
    
    reasoning += f"\nAll clauses satisfied: {satisfied}"
    
    sat_data.append({
        "question": question,
        "answer": answer,
        "reasoning_chain": reasoning,
        "task_type": "boolean_sat"
    })

with open("data/sat_200.json", "w") as f:
    json.dump(sat_data, f, indent=2)

print(f"✓ Saved {len(sat_data)} SAT problems to data/sat_200.json")

# =============================================================================
# 4. Download and prepare StrategyQA subset (500 questions)
# =============================================================================
print("\n[4/5] Downloading StrategyQA dataset...")
try:
    strategyqa = load_dataset("wics/strategy-qa", split="train")
    strategyqa_sample = strategyqa.shuffle(seed=42).select(range(min(500, len(strategyqa))))
    
    strategyqa_data = []
    for item in strategyqa_sample:
        question = item["question"]
        answer = "Yes" if item["answer"] else "No"
        
        facts = item.get("facts", [])
        reasoning = "\n".join([f"- {fact}" for fact in facts]) if facts else "Requires multi-hop reasoning."
        
        strategyqa_data.append({
            "question": question,
            "answer": answer,
            "reasoning_chain": reasoning,
            "task_type": "commonsense_reasoning"
        })
    
    with open("data/strategyqa_500.json", "w") as f:
        json.dump(strategyqa_data, f, indent=2)
    
    print(f"✓ Saved {len(strategyqa_data)} StrategyQA questions to data/strategyqa_500.json")
except Exception as e:
    print(f"✗ Error loading StrategyQA: {e}")
    strategyqa_data = []

# =============================================================================
# 5. Create few-shot examples for each CoT format variant
# =============================================================================
print("\n[5/5] Creating few-shot examples for 6 CoT format variants...")

fewshot_examples = {
    "direct": [
        {
            "question": "What is 15 + 27?",
            "reasoning": "42",
            "answer": "42"
        },
        {
            "question": "All cats are mammals. All mammals breathe. Do cats breathe?",
            "reasoning": "Yes",
            "answer": "Yes"
        },
        {
            "question": "Is a bicycle a good mode of transportation on the moon?",
            "reasoning": "No",
            "answer": "No"
        }
    ],
    "verbose_cot": [
        {
            "question": "Janet has 3 apples. She buys 2 more bags of apples with 4 apples in each bag. How many apples does Janet have now?",
            "reasoning": "Let's think through this step by step. First, Janet starts with 3 apples. Then, she buys 2 bags of apples. Each bag contains 4 apples. So, the number of apples she buys is 2 bags × 4 apples per bag = 8 apples. Now, to find the total number of apples Janet has, we need to add the apples she started with to the apples she bought. That would be 3 apples (initial) + 8 apples (bought) = 11 apples in total. Therefore, Janet now has 11 apples.",
            "answer": "11"
        },
        {
            "question": "All birds have wings. All robins are birds. Therefore, do all robins have wings?",
            "reasoning": "Let's analyze this logical argument carefully. We are given two premises. The first premise states that all birds have wings. The second premise states that all robins are birds. Now, if all robins fall into the category of birds, and all birds have the property of having wings, then by the transitive property of logical deduction, all robins must also have wings. This is a valid syllogism of the form AAA-1 (Barbara). Therefore, the conclusion that all robins have wings is logically valid and true.",
            "answer": "Yes"
        },
        {
            "question": "Could a penguin survive in the Sahara Desert?",
            "reasoning": "Let's think about this question carefully by considering the characteristics of penguins and the environment of the Sahara Desert. Penguins are birds that are adapted to cold climates, particularly Antarctica and sub-Antarctic regions. They have thick layers of blubber and dense feathers to insulate them against freezing temperatures. The Sahara Desert, on the other hand, is one of the hottest places on Earth, with daytime temperatures often exceeding 50°C (122°F). Penguins would quickly overheat in such extreme heat. Additionally, penguins rely on the ocean for food, primarily fish, krill, and squid. The Sahara Desert has no ocean access and very limited water sources. Without access to water and food, and unable to regulate their body temperature in extreme heat, a penguin could not survive in the Sahara Desert.",
            "answer": "No"
        }
    ],
    "compressed_cot": [
        {
            "question": "If a train travels 60 miles in 1 hour, how far does it travel in 3 hours?",
            "reasoning": "Speed = 60 mph. Distance = 60 × 3 = 180 miles.",
            "answer": "180"
        },
        {
            "question": "All A are B. All B are C. Are all A also C?",
            "reasoning": "A ⊆ B, B ⊆ C → A ⊆ C. Valid syllogism.",
            "answer": "Yes"
        },
        {
            "question": "Can a human breathe underwater without equipment?",
            "reasoning": "Humans lack gills. Need oxygen from air. Cannot extract O2 from water.",
            "answer": "No"
        }
    ],
    "symbolic_cot": [
        {
            "question": "Solve: 2x + 5 = 13",
            "reasoning": "2x + 5 = 13 | -5 → 2x = 8 | ÷2 → x = 4",
            "answer": "4"
        },
        {
            "question": "P → Q, Q → R, therefore P → R. Valid?",
            "reasoning": "P→Q ∧ Q→R ⊢ P→R (hypothetical syllogism). ∴ Valid.",
            "answer": "Yes"
        },
        {
            "question": "Is the formula (A ∨ ¬A) always true?",
            "reasoning": "A=T: T∨F=T | A=F: F∨T=T | ∴ Tautology.",
            "answer": "Yes"
        }
    ],
    "hybrid_cot": [
        {
            "question": "A store sells pencils for $0.25 each. How much do 12 pencils cost?",
            "reasoning": "Cost per pencil = $0.25. Total = 12 × $0.25. Calculating: 12 × 0.25 = 3.00. Therefore, 12 pencils cost $3.00.",
            "answer": "$3.00"
        },
        {
            "question": "No mammals lay eggs. Platypuses lay eggs. Are platypuses mammals?",
            "reasoning": "Premise: M→¬E (mammals don't lay eggs). Fact: Platypus has E (lays eggs). Logically: ¬M. However, platypuses ARE mammals (exception to rule). Biological reality > logical form.",
            "answer": "Yes (special case)"
        },
        {
            "question": "Would a wooden boat sink in mercury?",
            "reasoning": "ρ(wood) ≈ 0.6 g/cm³, ρ(Hg) = 13.6 g/cm³. Since ρ(wood) < ρ(Hg), boat floats by Archimedes' principle.",
            "answer": "No"
        }
    ],
    "ultra_compressed_cot": [
        {
            "question": "8 × 7 = ?",
            "reasoning": "8×7=56",
            "answer": "56"
        },
        {
            "question": "A→B, B→C ⊢ A→C?",
            "reasoning": "HS. Valid.",
            "answer": "Yes"
        },
        {
            "question": "Can fish drown?",
            "reasoning": "O2 depletion → yes.",
            "answer": "Yes"
        }
    ]
}

with open("data/fewshot_examples.json", "w") as f:
    json.dump(fewshot_examples, f, indent=2)

print(f"✓ Saved few-shot examples for 6 formats to data/fewshot_examples.json")

# =============================================================================
# 6. Generate results summary
# =============================================================================
print("\n" + "=" * 80)
print("Summary")
print("=" * 80)

total_problems = len(gsm8k_data) + len(syllogisms_data) + len(sat_data) + len(strategyqa_data)

results = {
    "datasets": {
        "gsm8k": {
            "count": len(gsm8k_data),
            "file": "data/gsm8k_500.json",
            "task_type": "arithmetic"
        },
        "syllogisms": {
            "count": len(syllogisms_data),
            "file": "data/syllogisms_300.json",
            "task_type": "logical_reasoning"
        },
        "sat": {
            "count": len(sat_data),
            "file": "data/sat_200.json",
            "task_type": "boolean_sat"
        },
        "strategyqa": {
            "count": len(strategyqa_data),
            "file": "data/strategyqa_500.json",
            "task_type": "commonsense_reasoning"
        }
    },
    "fewshot_formats": {
        "count": 6,
        "formats": list(fewshot_examples.keys()),
        "examples_per_format": 3,
        "file": "data/fewshot_examples.json"
    },
    "total_problems": total_problems,
    "success": True
}

with open("results.json", "w") as f:
    json.dump(results, f, indent=2)

print(f"\nTotal problems generated: {total_problems}")
print(f"  - GSM8K: {len(gsm8k_data)}")
print(f"  - Syllogisms: {len(syllogisms_data)}")
print(f"  - SAT: {len(sat_data)}")
print(f"  - StrategyQA: {len(strategyqa_data)}")
print(f"\nFew-shot formats created: {len(fewshot_examples)}")
print(f"  - {', '.join(fewshot_examples.keys())}")
print(f"\n✓ All datasets saved to data/ directory")
print(f"✓ Results summary saved to results.json")
print("\n" + "=" * 80)
print("Dataset preparation complete!")
print("=" * 80)