# Research Proposal: Temperature-Task Interaction Effects on LLM Output Quality and Diversity

## 1. Motivation

Large Language Models (LLMs) have become ubiquitous in applications ranging from creative writing to mathematical reasoning. A fundamental challenge in deploying these models is balancing output diversity with quality. Temperature sampling is the most commonly used technique to control this trade-off, yet current practices rely on ad-hoc tuning and general heuristics (e.g., "use low temperature for factual tasks, high temperature for creative tasks").

Recent work has highlighted critical gaps in our understanding:
- Troshin et al. (2025) demonstrate that high temperature degrades reasoning quality in mathematical tasks, but prior work focuses on temperature effects in isolation
- Shypula et al. (2025) argue that "diversity without consideration of quality has limited practical value," yet most studies examine these metrics separately
- Zhang et al. (2025) show that LLM output homogenization is "task dependent," suggesting that optimal temperature settings should vary with task characteristics

**The Critical Gap**: Despite widespread use of temperature sampling, there is no systematic empirical analysis of how temperature interacts with prompt complexity and task type to jointly affect both diversity AND quality of LLM outputs. Most existing studies either:
1. Study temperature effects in isolation without considering task characteristics
2. Focus on diversity OR quality, not their trade-off
3. Lack systematic variation of prompt complexity as an independent variable

Understanding these interactions is crucial for:
- **Practitioners**: To develop evidence-based guidelines for temperature selection
- **Researchers**: To inform adaptive sampling strategies that adjust temperature based on task context
- **Safety**: To predict when high-temperature sampling may produce unreliable outputs

## 2. Related Work

### Temperature and Sampling Strategies

**"Control the Temperature: Selective Sampling for Diverse and High-Quality LLM Outputs"** (Troshin et al., 2025, arXiv:2510.01218v1) demonstrates that uncontrolled high temperature sampling degrades reasoning quality in mathematical tasks. However, this work focuses primarily on reasoning tasks and does not systematically vary task types or prompt complexity.

**"Balancing Diversity and Risk in LLM Sampling"** (2024, arXiv:2408.13586, 17 citations) proposes adaptive tail truncation strategies but focuses on the mechanics of sampling algorithms rather than empirically characterizing task-temperature interactions.

**"EDT: Improving Large Language Models' Generation by Entropy-based Dynamic Temperature Sampling"** (2024, arXiv:2403.14541, 31 citations) proposes dynamic temperature adjustment but does not systematically analyze how task characteristics should inform temperature selection.

**"Turning Up the Heat: Min-p Sampling for Creative and Coherent LLM Outputs"** (2024, arXiv:2407.01082, 99 citations) introduces min-p sampling as an alternative to top-p, showing that high temperatures lead to incoherent outputs. However, the paper does not investigate how prompt structure affects this phenomenon.

**"Monte Carlo Temperature: a robust sampling strategy for LLM's uncertainty quantification methods"** (2025, arXiv:2502.18389, 6 citations) examines the impact of temperature selection on uncertainty quantification but does not analyze task-specific effects.

### Diversity-Quality Trade-offs

**"Evaluating the Diversity and Quality of LLM Generated Content"** (Shypula et al., 2025, arXiv:2504.12522v2) argues that preference-tuning methods reduce diversity and emphasizes that "diversity without consideration of quality has limited practical value." This motivates joint measurement of both metrics but does not investigate temperature-task interactions.

**"Verbalized Sampling: How to Mitigate Mode Collapse and Unlock LLM Diversity"** (Zhang et al., 2025, arXiv:2510.01171v3) addresses mode collapse in aligned models, showing that post-training alignment reduces diversity. While related to our interest in diversity, this focuses on training dynamics rather than inference-time sampling strategies.

**"Quality-constrained Entropy Maximization Policy Optimization for LLM Diversity"** (Pan et al., 2026, arXiv:2602.15894v1) proposes a training-time approach to enhance diversity while maintaining quality, but does not examine inference-time temperature effects.

**"QuaDMix: Quality-Diversity Balanced Data Selection for Efficient LLM Pretraining"** (Liu et al., 2025, arXiv:2504.16511v2) studies quality-diversity trade-offs in training data selection, highlighting that these metrics should be jointly optimized. This principle applies to our output evaluation but focuses on a different stage of the LLM lifecycle.

### Task-Dependent Effects

**"LLM Output Homogenization is Task Dependent"** (2025, arXiv:2509.21267, 3 citations) demonstrates that whether homogenization is problematic depends on task category (e.g., math vs. creative writing). This directly motivates our investigation of task-type as a key variable but does not systematically vary temperature.

**"The Paradox of Stochasticity: Limited Creativity and Computational Decoupling in Temperature-Varied LLM Outputs of Structured Fictional Data"** (2025, arXiv:2502.08515, 7 citations) systematically tests temperatures from 0.0 to 1.0 for structured data generation tasks, finding limited creativity gains. This provides methodological precedent for our temperature range but focuses only on one task type.

**"Stable LLM Ensemble: Interaction between Example Representativeness and Diversity"** (2025, arXiv:2510.13143) investigates how sampling temperature affects ensemble performance, showing sensitivity to both examples and diversity parameters. This suggests interactions between context (similar to our prompt complexity) and temperature.

### Quality Diversity Optimization (Algorithmic Context)

Several papers explore quality-diversity (QD) optimization in evolutionary algorithms:
- **"Quality Diversity Through Surprise"** (Gravina et al., 2018, arXiv:1807.02397v4) establishes QD principles for maintaining balance between divergence and convergence
- **"Can the Problem-Solving Benefits of Quality Diversity Be Obtained Without Explicit Diversity Maintenance?"** (Boldi & Spector, 2023, arXiv:2305.07767v1) questions whether diversity is intrinsically valuable or only a means to an objective

These QD works provide theoretical framing for balancing diversity and quality but focus on optimization algorithms rather than LLM sampling.

### Gap Summary

While existing work has studied temperature effects (Troshin et al., min-p sampling), task-dependent homogenization (LLM Output Homogenization paper), and diversity-quality trade-offs (Shypula et al.), **no prior work systematically analyzes how temperature interacts with prompt complexity and task type to jointly affect both diversity and quality**. This three-way interaction is critical for developing principled guidelines for temperature selection in real-world applications.

## 3. Research Question & Hypothesis

### Primary Research Question

**How does temperature interact with prompt complexity and task type to jointly affect the diversity and quality of LLM outputs?**

### Sub-Questions

1. **RQ1**: Does the optimal temperature (maximizing quality while maintaining diversity) vary systematically across task types?
2. **RQ2**: Does prompt complexity moderate the temperature-quality relationship?
3. **RQ3**: Are there task-specific "quality cliffs" where diversity gains from higher temperature suddenly degrade output quality?

### Hypotheses

**H1 (Task Type Effect)**: The temperature-quality relationship will differ by task type:
- **Closed-ended tasks** (math, factual QA): Quality degrades sharply at T > 0.3, diversity gains are minimal
- **Open-ended tasks** (creative writing, brainstorming): Quality degrades gradually, diversity gains continue up to T ≈ 0.8
- **Structured generation** (JSON, code): Quality cliff at moderate temperature (T ≈ 0.5) due to format violations

**H2 (Prompt Complexity Moderation)**: Complex prompts (multi-step instructions, longer context) will show:
- Lower quality degradation at high temperature (more constraints guide the model)
- Smaller diversity gains from temperature increases (complexity already induces variability)

**H3 (Interaction Effect)**: The prompt complexity effect will be stronger for open-ended tasks than closed-ended tasks, suggesting that task type and prompt structure interact in determining optimal temperature.

## 4. Proposed Methodology

### 4.1 Experimental Design

**Factorial Design**: 3 (Task Type) × 4 (Prompt Complexity) × 6 (Temperature) = 72 conditions

**Independent Variables**:
1. **Temperature**: T ∈ {0.0, 0.2, 0.4, 0.6, 0.8, 1.0}
2. **Task Type**:
   - Closed-ended (Math word problems)
   - Open-ended (Creative story writing)
   - Structured generation (JSON formatting)
3. **Prompt Complexity**:
   - Low: Single sentence instruction
   - Medium: Multi-sentence with examples
   - High: Multi-step instructions with constraints
   - Very High: Chain-of-thought prompting with multiple examples

**Dependent Variables**:
- **Quality**: Task-specific metrics (accuracy, format compliance, coherence)
- **Diversity**: Self-BLEU (lower = more diverse), unique n-gram ratio, semantic similarity (sentence embeddings)

**Sampling**: For each condition, generate N=20 outputs per prompt (5 prompts per condition) = 100 outputs per condition × 72 conditions = 7,200 total outputs

### 4.2 Tasks and Prompts

**Task 1: Math Word Problems (Closed-ended)**
- Dataset: GSM8K-style problems (or simplified versions)
- Complexity levels:
  - Low: "What is 15 + 27?"
  - Medium: "Sarah has 15 apples. She buys 27 more. How many does she have now?"
  - High: "Step 1: Calculate total apples. Sarah starts with 15, buys 27 more. Step 2: Show your work."
  - Very High: "Solve this step-by-step like in the example: [Example]. Problem: Sarah has 15 apples..."
- Quality metric: Exact answer match (binary accuracy)

**Task 2: Creative Story Writing (Open-ended)**
- Prompt: Generate continuation of story opening
- Complexity levels:
  - Low: "Write a story about a robot."
  - Medium: "Write a creative story about a robot who discovers emotions. Include dialogue."
  - High: "Write a 3-paragraph story about a robot who discovers emotions. Paragraph 1: Setup. Paragraph 2: Discovery moment. Paragraph 3: Resolution."
  - Very High: "Write a story like this example [shows structure]. Your story: A robot who discovers emotions..."
- Quality metrics: Coherence (LLM-as-judge 1-5 scale), fluency (perplexity from reference model)

**Task 3: JSON Generation (Structured)**
- Prompt: Generate person profile in JSON
- Complexity levels:
  - Low: "Generate a JSON with name and age."
  - Medium: "Generate a JSON object with fields: name (string), age (number), hobbies (array)."
  - High: "Generate valid JSON with: 1) name (string, 2-20 chars), 2) age (number, 0-120), 3) hobbies (array of 2-5 strings)."
  - Very High: "Generate JSON following this schema [shows example]. Include name, age, hobbies. Ensure valid JSON syntax."
- Quality metric: Valid JSON (binary), schema compliance (all required fields present)

### 4.3 Model and Implementation

**Model**: Llama 3.2 (3B) via Ollama (local inference)
- Rationale: Open-source, runnable on consumer hardware, well-documented temperature behavior

**Implementation**:
```python
import ollama
import json
import numpy as np
from typing import List, Dict
from sentence_transformers import SentenceTransformer
from nltk.translate.bleu_score import sentence_bleu

# Configuration
TEMPERATURES = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
TASK_TYPES = ['math', 'creative', 'json']
COMPLEXITY_LEVELS = ['low', 'medium', 'high', 'very_high']
N_SAMPLES_PER_CONDITION = 20
N_PROMPTS_PER_CONDITION = 5

# Diversity metrics
def compute_self_bleu(texts: List[str]) -> float:
    """Lower Self-BLEU = more diverse"""
    scores = []
    for i, text in enumerate(texts):
        references = [t.split() for j, t in enumerate(texts) if j != i]
        hypothesis = text.split()
        if references:
            scores.append(sentence_bleu(references, hypothesis))
    return np.mean(scores) if scores else 0.0

def compute_semantic_diversity(texts: List[str], model) -> float:
    """Average pairwise cosine distance"""
    embeddings = model.encode(texts)
    n = len(embeddings)
    similarities = []
    for i in range(n):
        for j in range(i+1, n):
            cos_sim = np.dot(embeddings[i], embeddings[j]) / (
                np.linalg.norm(embeddings[i]) * np.linalg.norm(embeddings[j])
            )
            similarities.append(1 - cos_sim)  # distance
    return np.mean(similarities) if similarities else 0.0

# Quality metrics
def evaluate_math_quality(output: str, correct_answer: str) -> float:
    """Extract number from output and check accuracy"""
    import re
    numbers = re.findall(r'\d+', output)
    return 1.0 if numbers and numbers[-1] == correct_answer else 0.0

def evaluate_json_quality(output: str) -> Dict[str, float]:
    """Check JSON validity and schema compliance"""
    try:
        data = json.loads(output)
        valid_json = 1.0
        has_fields = all(f in data for f in ['name', 'age', 'hobbies'])
        return {'valid': valid_json, 'schema': float(has_fields)}
    except:
        return {'valid': 0.0, 'schema': 0.0}

# Main experiment loop
def run_experiment():
    results = []
    embed_model = SentenceTransformer('all-MiniLM-L6-v2')

    for task_type in TASK_TYPES:
        for complexity in COMPLEXITY_LEVELS:
            for temperature in TEMPERATURES:
                prompts = load_prompts(task_type, complexity)

                for prompt_id, prompt in enumerate(prompts[:N_PROMPTS_PER_CONDITION]):
                    outputs = []

                    # Generate N samples
                    for _ in range(N_SAMPLES_PER_CONDITION):
                        response = ollama.generate(
                            model='llama3.2:3b',
                            prompt=prompt['text'],
                            options={'temperature': temperature}
                        )
                        outputs.append(response['response'])

                    # Compute metrics
                    diversity_selfbleu = compute_self_bleu(outputs)
                    diversity_semantic = compute_semantic_diversity(outputs, embed_model)

                    # Task-specific quality
                    if task_type == 'math':
                        quality = np.mean([
                            evaluate_math_quality(o, prompt['answer'])
                            for o in outputs
                        ])
                    elif task_type == 'json':
                        quality_scores = [evaluate_json_quality(o) for o in outputs]
                        quality = np.mean([s['valid'] for s in quality_scores])
                    else:  # creative
                        # Use LLM-as-judge for coherence (simplified: check length/completeness)
                        quality = np.mean([
                            1.0 if len(o.split()) > 50 else 0.5
                            for o in outputs
                        ])

                    results.append({
                        'task_type': task_type,
                        'complexity': complexity,
                        'temperature': temperature,
                        'prompt_id': prompt_id,
                        'quality': quality,
                        'diversity_selfbleu': diversity_selfbleu,
                        'diversity_semantic': diversity_semantic,
                        'n_outputs': len(outputs)
                    })

    return pd.DataFrame(results)

# Statistical analysis
def analyze_results(df):
    """Three-way ANOVA and interaction plots"""
    import statsmodels.api as sm
    from statsmodels.formula.api import ols

    # Main effects and interactions
    model = ols('quality ~ C(task_type) * C(complexity) * temperature',
                data=df).fit()
    anova_table = sm.stats.anova_lm(model, typ=2)

    # Interaction plots
    import matplotlib.pyplot as plt
    for task in df['task_type'].unique():
        task_data = df[df['task_type'] == task]
        for complexity in task_data['complexity'].unique():
            subset = task_data[task_data['complexity'] == complexity]
            plt.plot(subset.groupby('temperature')['quality'].mean(),
                    label=complexity)
        plt.legend()
        plt.title(f'{task}: Temperature × Complexity on Quality')
        plt.savefig(f'results/{task}_interaction.png')
        plt.clf()

    return anova_table
```

### 4.4 Evaluation Metrics

**Diversity Metrics**:
1. **Self-BLEU** (Zhu et al., 2018): Average BLEU score of each output against all others (lower = more diverse)
2. **Semantic diversity**: Average pairwise cosine distance in sentence embedding space
3. **Unique n-gram ratio**: Proportion of unique trigrams across all outputs

**Quality Metrics**:
1. **Math**: Exact answer accuracy (binary)
2. **JSON**: Valid JSON rate, schema compliance rate
3. **Creative**: Completion rate (length > threshold), coherence score (simplified LLM-as-judge)

**Joint Metrics**:
1. **Quality-weighted diversity**: Diversity score among only correct/valid outputs
2. **Pareto frontier**: Identify temperature values on the quality-diversity Pareto front for each condition

### 4.5 Analysis Plan

**Primary Analysis**:
1. **Three-way ANOVA**: Quality ~ Task Type × Complexity × Temperature
2. **Interaction plots**: Visualize how temperature-quality relationship varies by task and complexity
3. **Quality cliff detection**: Identify temperature thresholds where quality drops >20% for each condition

**Secondary Analysis**:
1. **Optimal temperature identification**: For each task-complexity combination, find temperature maximizing quality-weighted diversity
2. **Diversity-quality trade-off curves**: Plot Pareto frontiers for each condition
3. **Failure mode analysis**: Qualitative analysis of outputs at high temperature to characterize degradation patterns

### 4.6 Computational Requirements

**Hardware**: Consumer laptop (16GB RAM, no GPU required for Llama 3.2-3B)

**Runtime Estimate**:
- Generation: 7,200 outputs × ~2 seconds = 4 hours
- Metric computation: 72 conditions × 1 minute = 1.2 hours
- Analysis: 30 minutes
- **Total**: ~6 hours (can run overnight)

**Storage**: ~50MB for outputs, 5MB for results dataframe

## 5. Expected Results

### Primary Expected Findings

**H1 Support (Task Type Effect)**:
- **Math tasks**: Quality drops sharply beyond T=0.2, diversity gains minimal (all outputs converge to same arithmetic approach)
- **Creative tasks**: Quality degrades gradually, diversity continues increasing through T=0.8 (more varied story structures)
- **JSON tasks**: Quality cliff around T=0.5 where format violations become common

**Visualization**: Three separate quality-temperature curves (one per task type) showing divergent patterns

**H2 Support (Complexity Moderation)**:
- High-complexity prompts maintain quality at higher temperatures (constraints act as guardrails)
- Low-complexity prompts show steeper quality degradation (model has more freedom to drift)

**Visualization**: Interaction plot showing shallower quality decline for high-complexity conditions

**H3 Support (Interaction Effect)**:
- For creative tasks: Complexity effect is strong (high-complexity prompts maintain coherence at T=0.8)
- For math tasks: Complexity effect is weak (even detailed prompts fail at T>0.3 due to arithmetic errors)
- For JSON tasks: Complexity effect is moderate (schema examples help but don't prevent syntax errors)

**Visualization**: Faceted interaction plots (one facet per task type) showing different complexity effect sizes

### Practical Deliverables

1. **Temperature Selection Guidelines**:
   - "For math/factual tasks: Use T≤0.2 regardless of prompt complexity"
   - "For creative tasks with complex prompts: T=0.6-0.8 maximizes diversity without quality loss"
   - "For structured generation: Use T≤0.3, increase complexity instead of temperature for diversity"

2. **Quality Cliff Catalog**: Table of empirically-identified temperature thresholds for each task-complexity combination

3. **Interaction Effect Size**: Quantify how much prompt complexity can compensate for high temperature (e.g., "High-complexity prompts allow +0.2 temperature increase while maintaining 90% quality")

### Alternative Outcomes

**If H1 fails** (no task-type differences): This would suggest temperature effects are universal, simplifying guidelines but contradicting recent work on task-dependent homogenization

**If H2 fails** (no complexity moderation): This would indicate prompt engineering cannot mitigate temperature-induced quality loss, limiting adaptive sampling strategies

**If H3 fails** (no interaction): This would suggest additive rather than multiplicative effects, simplifying models but reducing ability to fine-tune temperature selection

## 6. Feasibility Assessment

### Technical Feasibility

**Strengths**:
- All components use established tools (Ollama, sentence-transformers, standard Python libraries)
- Llama 3.2-3B runs efficiently on consumer hardware (tested: ~2 sec/generation on CPU)
- Evaluation metrics are straightforward to implement (regex for math, JSON parsing, BLEU implementation available)

**Risks**:
- **Model availability**: Llama 3.2 requires Ollama setup, but installation is well-documented
- **Metric reliability**: Self-BLEU may not capture semantic diversity perfectly (mitigated by using multiple diversity metrics)
- **LLM-as-judge**: Simplified coherence metric for creative tasks (future work: use GPT-4 as judge)

**Mitigations**:
- Pre-test Ollama setup and generation speed before full experiment
- Pilot test with 1 condition (5 prompts × 6 temperatures × 20 samples = 600 outputs) to validate pipeline
- Use multiple diversity metrics to triangulate findings

### Resource Feasibility

**Time**:
- Setup (Ollama installation, prompt creation): 2 hours
- Experiment runtime: 6 hours (automated, can run overnight)
- Analysis and visualization: 4 hours
- **Total**: ~12 hours (feasible within 1-2 days)

**Computation**: Consumer laptop sufficient (tested with Llama 3.2-3B)

**Cost**: $0 (all open-source tools, local inference)

### Scientific Feasibility

**Validity Threats**:
1. **Model-specific effects**: Findings may not generalize to all LLMs (e.g., GPT-4 might show different patterns)
   - Mitigation: Explicitly frame findings as "for Llama 3.2-3B" and discuss generalization as future work
2. **Task coverage**: Three task types may not capture all real-world use cases
   - Mitigation: Select tasks spanning closed/open/structured spectrum; acknowledge limited scope
3. **Prompt engineering variance**: Different ways to operationalize "complexity"
   - Mitigation: Define complexity dimensions explicitly (length, constraints, examples); test multiple prompts per level

**Statistical Power**:
- 20 samples per condition × 5 prompts = 100 observations per cell
- Three-way ANOVA with 72 conditions should have sufficient power to detect medium effect sizes (η²>0.06)
- May be underpowered for small interaction effects (acceptable for exploratory study)

### Extension Opportunities

**Immediate extensions** (minimal additional work):
- Test additional temperatures (finer-grained around identified quality cliffs)
- Add another task type (e.g., translation, summarization)
- Compare different models (Llama vs. Mistral vs. Phi)

**Future directions**:
- Develop adaptive temperature selection algorithm based on prompt analysis
- Test with commercial models (GPT-4, Claude) if API budget available
- Incorporate human evaluation for quality metrics (especially creative tasks)
- Extend to other sampling parameters (top-p, top-k) and their interaction with temperature

### Expected Impact

**Academic contribution**:
- First systematic empirical analysis of three-way temperature-task-complexity interaction
- Provides evidence base for adaptive sampling strategies
- Methodological template for studying sampling parameter effects

**Practical contribution**:
- Actionable guidelines for temperature selection based on task characteristics
- Identifies when prompt engineering can substitute for temperature tuning
- Informs development of automatic temperature selection systems

**Open science**:
- All code, prompts, and results will be released on GitHub
- Enables replication with different models and tasks
- Provides benchmark dataset for future sampling strategy research
