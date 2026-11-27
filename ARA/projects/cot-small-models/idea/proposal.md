# Research Proposal: Compressed Chain-of-Thought Prompting for Sub-1B Parameter Language Models

## 1. Motivation

Chain-of-thought (CoT) prompting has revolutionized how we extract reasoning capabilities from large language models, but its applicability to sub-1B parameter models remains unexplored. This research gap is particularly critical because:

1. **Practical Necessity**: Sub-1B models are essential for edge deployment, mobile applications, and resource-constrained environments where multi-billion parameter models are infeasible due to memory, latency, and energy constraints.

2. **Theoretical Understanding**: The literature assumes CoT requires "sufficiently large" models, but we lack understanding of *why* model size matters. If the bottleneck is working memory capacity rather than reasoning ability per se, then reformatting CoT to reduce memory demands could unlock these capabilities in smaller models.

3. **Untapped Efficiency**: If small models can benefit from appropriately formatted CoT, we could achieve significant cost reductions in reasoning-dependent applications without sacrificing all reasoning capability.

This research investigates whether the verbose, natural-language CoT formats designed for large models are fundamentally mismatched to small models' capacity constraints, and whether compressed representations (symbolic notation, structured templates, abbreviations) can bridge this gap. Unlike existing work that treats CoT format as fixed, we hypothesize that format optimization is crucial at small scales where every token of context matters.

## 2. Related Work

**Chain-of-Thought Prompting Foundations**:
Wei et al. (2022) introduced CoT prompting, demonstrating that asking models to show intermediate reasoning steps improves performance on reasoning tasks. However, their work focused exclusively on models ≥100B parameters, establishing the "emergence at scale" narrative that dominates the field.

**CoT Variants and Optimizations**:
Recent work has explored CoT variations for large models: zero-shot CoT (Kojima et al., 2022), least-to-most prompting for compositional tasks, and self-consistency methods (Wang et al., 2023). However, these innovations still assume large model capacity and use verbose natural language formats.

**Reasoning in Small Models**:
The 2025 work on distilling reasoning capability to smaller models demonstrates that knowledge transfer is possible, but doesn't investigate optimal prompting strategies for the distilled models themselves. This leaves open the question of whether small models use reasoning structures differently than their larger counterparts.

**Working Memory in Neural Networks**:
Research on transformer working memory limitations (Deletang et al., 2023) suggests that context window utilization and intermediate computation capacity are bottlenecks separate from parameter count. This motivates our hypothesis that format compression could alleviate these constraints.

**Symbolic vs. Natural Language Reasoning**:
Work on neurosymbolic AI and structured representations in reasoning suggests that symbolic formats can be more efficient for certain inference patterns, though this hasn't been systematically tested in the CoT prompting context.

**Our Contribution**: We bridge these streams by systematically testing whether format compression—reducing the "working memory" demands of CoT chains—can unlock reasoning benefits in sub-1B models where standard CoT fails.

## 3. Research Question & Hypothesis

**Research Question**: 
Does compressed chain-of-thought prompting (using symbolic notation, abbreviations, and structured templates) improve reasoning performance in sub-1B parameter language models compared to both direct prompting and standard verbose CoT?

**Primary Hypothesis**: 
Sub-1B parameter models (350M-1B) demonstrate superior reasoning performance with compressed CoT formats compared to verbose natural language CoT, with performance improvements of 15-30% on arithmetic and logical reasoning tasks, due to reduced working memory demands and more efficient use of limited context capacity.

**Secondary Hypothesis**: 
The benefit of compression follows an inverted-U curve: moderate compression optimizes the trade-off between interpretability and efficiency, while extreme compression loses necessary semantic information.

**Null Hypothesis**: 
Format compression provides no significant benefit, suggesting that the limitation in small models is fundamental reasoning capacity rather than working memory/context efficiency.

## 4. Proposed Methodology

### 4.1 Data

**Model Selection**:
- **Primary**: Pythia model suite (160M, 410M, 1B parameters)
  - Rationale: Publicly available, well-documented training process, identical architecture across scales
  - Alternative: GPT-Neo (125M, 350M, 1.3B) as validation set
  
**Benchmark Datasets**:
1. **Arithmetic Reasoning**: 
   - GSM8K (subset of 500 problems spanning difficulty levels)
   - SVAMP (200 problems with structural variations)
   
2. **Logical Reasoning**:
   - Simple syllogisms (custom dataset of 300 problems, structured similarly to LogiQA but simplified)
   - Boolean satisfiability problems (200 instances with 3-5 variables)

3. **Multi-step Common Sense**:
   - StrategyQA (500 yes/no questions requiring 2-4 inference steps)

**Dataset Creation**:
- All datasets will be filtered for length (questions <100 tokens) to ensure small model compatibility
- We'll manually verify that no training contamination exists by checking web presence pre-2023
- Create held-out test sets (20%) that are never seen during prompt development

### 4.2 Method

**CoT Format Variants** (designed in increasing compression levels):

1. **Baseline (Direct)**: 
   ```
   Q: [Question]
   A: [Answer]
   ```

2. **Standard CoT (Verbose)**:
   ```
   Q: [Question]
   A: Let's think step by step.
   First, we need to identify...
   Then, we calculate...
   Therefore, the answer is [Answer]
   ```

3. **Compressed CoT (C-CoT)**:
   ```
   Q: [Question]
   A: Steps:
   1. [Action]: [Result]
   2. [Action]: [Result]
   Answer: [Answer]
   ```

4. **Symbolic CoT (S-CoT)**:
   ```
   Q: [Question]
   A: Given: [x=5, y=3]
   → x+y = 8
   → 8*2 = 16
   Answer: 16
   ```

5. **Hybrid CoT (H-CoT)**:
   ```
   Q: [Question]
   A: Find: sum → S=x+y=8
   Double: A=S*2=16
   Answer: 16
   ```

6. **Ultra-Compressed (U-CoT)**:
   ```
   Q: [Question]
   A: [x=5,y=3]→[8]→[16]
   ```

**Experimental Design**:

*Phase 1: Format Effectiveness*
- Test each model size with each format on each benchmark
- Few-shot prompting (3 examples) to establish format pattern
- Temperature=0 for consistency
- Measure accuracy, average response length, response time

*Phase 2: Compression Sensitivity Analysis*
- Create 10 intermediate compression levels between Verbose and Ultra-Compressed
- Test on subset of data (100 problems per benchmark)
- Map compression ratio vs. accuracy to find optimal point

*Phase 3: Task-Format Interaction*
- Test whether optimal compression level varies by task type
- Arithmetic may benefit from more symbolic formats
- Logic may require more structural templates
- Create task-specific format recommendations

*Phase 4: Ablation Studies*
- Remove specific compression elements (e.g., symbols only, structure only, abbreviations only)
- Identify which compression techniques contribute most to improvements
- Test generalization to unseen problem types within each domain

### 4.3 Evaluation

**Primary Metrics**:
1. **Accuracy**: Exact match for final answers
2. **Token Efficiency**: (Correct answers) / (Total tokens generated)
3. **Reasoning Chain Quality**: 
   - Step validity (are intermediate steps logically sound?)
   - Step necessity (are steps relevant to solution?)
   - Manual annotation on sample of 100 problems per condition

**Secondary Metrics**:
1. **Calibration**: Confidence alignment with correctness
2. **Error Analysis**: 
   - Categorize errors (arithmetic, logical, parsing, etc.)
   - Compare error distributions across formats
3. **Consistency**: Same question with rephrased wording should yield same answer

**Baselines**:
1. Direct prompting (no CoT)
2. Standard CoT (from Wei et al.)
3. Zero-shot CoT ("Let's think step by step")
4. Few-shot direct (3 examples without reasoning chains)

**Statistical Testing**:
- Paired t-tests for accuracy comparisons (each problem tested in all conditions)
- Bonferroni correction for multiple comparisons
- Effect size reporting (Cohen's d)
- Bootstrap confidence intervals (1000 samples) for robustness

**Qualitative Analysis**:
- Manual inspection of 50 reasoning chains per format
- Identify common patterns in successful vs. failed reasoning
- Document specific failure modes for each compression level

## 5. Expected Results

### 5.1 Outcomes Supporting the Hypothesis

**Strong Support**:
1. **Performance Gap**: Compressed CoT formats (C-CoT, S-CoT, H-CoT) achieve 15-30% higher accuracy than both direct prompting and standard verbose CoT for models ≤1B parameters
2. **Inverted-U Curve**: Moderate compression (C-CoT or H-CoT) outperforms both verbose and ultra-compressed formats
3. **Task Specificity**: 
   - Arithmetic tasks benefit most from symbolic formats (S-CoT)
   - Logical reasoning benefits from structured templates (C-CoT)
   - Multi-step tasks benefit from hybrid approaches (H-CoT)
4. **Scale Dependency**: The benefit of compression increases as model size decreases (strongest effect at 160M, diminishing by 1B)
5. **Token Efficiency**: Compressed formats achieve similar or better accuracy with 30-50% fewer generated tokens

**Moderate Support**:
1. Compressed CoT shows 10-15% improvement over standard CoT
2. Benefits are consistent across 2-3 task types but not all
3. Token efficiency improvements without accuracy gains

### 5.2 Outcomes Rejecting the Hypothesis

**Strong Rejection**:
1. Standard verbose CoT performs equally well or better than compressed formats
2. All CoT formats fail to improve over direct prompting in small models
3. No consistent pattern across model sizes or task types
4. Ultra-compressed formats perform as well as moderate compression (suggesting format doesn't matter, only prompting does)

**Partial Rejection**:
1. Benefits exist but are marginal (<5% improvement)
2. Improvements are limited to one task type (suggesting overfitting to task rather than general principle)
3. Benefits disappear on held-out test sets (suggesting memorization of format patterns)

### 5.3 Interpretation Framework

| Outcome Pattern | Interpretation | Next Steps |
|----------------|----------------|------------|
| Compression helps across all tasks | Working memory is the bottleneck | Investigate optimal compression ratios; test on more model families |
| Compression helps only on arithmetic | Symbolic processing is key | Focus on symbolic reasoning capabilities in small models |
| No CoT format helps | Fundamental capacity limitation | Investigate distillation or fine-tuning approaches instead |
| Ultra-compression equals moderate | Semantic content is unnecessary | Models are pattern-matching, not reasoning |

### 5.4 Mechanistic Insights

To understand *why* compression helps (if it does), we'll analyze:

1. **Attention Patterns**: Do compressed formats lead to more focused attention on relevant tokens?
2. **Perplexity**: Are compressed reasoning chains more "natural" for small models (lower perplexity)?
3. **Hidden State Analysis**: Using probing classifiers, do compressed formats create clearer intermediate representations?

## 6. Feasibility Assessment

### 6.1 Compute Requirements

**Model Inference** (Primary Cost):
- 3 model sizes × 6 formats × 3 benchmarks × ~1200 problems = 64,800 inferences
- Estimated tokens per inference: 200 (input) + 150 (output) = 350 tokens
- Total: ~22.7M tokens

**Compute Breakdown**:
- Pythia-160M: ~0.001 GPU-hours per 1000 tokens → ~23 GPU-hours
- Pythia-410M: ~0.002 GPU-hours per 1000 tokens → ~45 GPU-hours  
- Pythia-1B: ~0.004 GPU-hours per 1000 tokens → ~91 GPU-hours
- **Total: ~160 GPU-hours** (single A100 GPU)

**Additional Costs**:
- Ablation studies: +30 GPU-hours
- Validation on GPT-Neo models: +60 GPU-hours
- Failed experiments/debugging: +50 GPU-hours
- **Buffer Total: ~300 GPU-hours**

**Feasibility**: HIGH - This is achievable with a single A100 GPU over 2-3 weeks, or faster with multiple GPUs. Many academic labs have this level of access.

### 6.2 Data Availability

**Existing Datasets**:
- ✅ GSM8K: Publicly available, Apache 2.0 license
- ✅ SVAMP: Publicly available
- ✅ StrategyQA: Publicly available

**Data to Create**:
- Simple syllogisms dataset (300 problems)
  - Can be generated programmatically using templates
  - Estimated effort: 20-30 hours for generation + validation
- Boolean SAT problems (200 instances)
  - Can use existing SAT solvers to generate and verify
  - Estimated effort: 10-15 hours

**Feasibility**: HIGH - Minimal data creation required, mostly using existing benchmarks

### 6.3 Timeline Estimate

**Phase 1: Setup and Preparation** (2 weeks)
- Week 1: Environment setup, model downloads, baseline testing
- Week 2: Format design, few-shot example creation, pipeline development

**Phase 2: Primary Experiments** (3 weeks)
- Week 3: Format effectiveness experiments (Phase 1)
- Week 4: Compression sensitivity analysis (Phase 2)
- Week 5: Task-format interaction studies (Phase 3)

**Phase 3: Analysis and Ablations** (2 weeks)
- Week 6: Ablation studies, error analysis
- Week 7: Attention analysis, mechanistic investigations

**Phase 4: Validation and Documentation** (2 weeks)
- Week 8: Validation on GPT-Neo models, robustness checks
- Week 9: Paper writing, figure generation, additional experiments as needed

**Total Estimated Timeline**: 9 weeks of active experimentation

**Feasibility**: HIGH - Realistic for a focused research project with a single researcher or small team

### 6.4 Key Risks and Mitigation Strategies

**Risk 1: Null Results (No Format Benefits)**
- **Probability**: Medium (30%)
- **Impact**: Medium - Still publishable as negative result
- **Mitigation**: 
  - Design experiments to be informative even if hypothesis is rejected
  - Include analysis of *why* compression doesn't help
  - Pivot to investigating alternative bottlenecks (e.g., knowledge vs. reasoning)

**Risk 2: Training Contamination**
- **Probability**: Low-Medium (20%)
- **Impact**: High - Would invalidate results
- **Mitigation**:
  - Use post-training-cutoff problems where possible
  - Create custom datasets for critical tests
  - Test on multiple datasets with different contamination risks
  - Report contamination analysis transparently

**Risk 3: Format Overfitting to Specific Tasks**
- **Probability**: Medium (40%)
- **Impact**: Medium - Reduces generalizability
- **Mitigation**:
  - Test on diverse task types
  - Use held-out validation sets
  - Report per-task results separately
  - Frame contribution around task-specific format design if needed

**Risk 4: Insufficient Model Diversity**
- **Probability**: Low (15%)
- **Impact**: Medium - Questions generalizability
- **Mitigation**:
  - Include GPT-Neo as validation
  - If resources allow, test on OPT or BLOOM models
  - Focus on Pythia as primary contribution, others as confirmation

**Risk 5: Subjective Evaluation Issues**
- **Probability**: Low (10%)
- **Impact**: Medium - Could bias qualitative findings
- **Mitigation**:
  - Use objective metrics (exact match accuracy) as primary
  - Double-blind annotation for reasoning chain quality
  - Inter-annotator agreement scores
  - Quantitative metrics dominate conclusions

### 6.5 Resource Requirements Summary

**Essential**:
- ✅ Access to A100 GPU (or equivalent ~300 GPU-hours)
- ✅ Standard ML software stack (PyTorch, Transformers, etc.)
- ✅ Publicly available models and datasets

**Desirable but Optional**:
- Multiple GPUs for parallelization (reduces timeline)
- Access to additional model families for validation
- Funding for annotation if qualitative analysis is extensive

**Human Resources**:
- 1 researcher (full-time) for 9 weeks
- Optional: 1 annotation assistant for 20-30 hours (reasoning chain quality)

**Overall Feasibility Score**: **9/10** - This project is highly feasible with standard academic research resources. The compute requirements are modest, datasets are mostly available, and the timeline is realistic. The primary uncertainties are scientific (whether the hypothesis is true) rather than logistical.

---

## 7. Expected Contributions and Impact

### 7.1 Scientific Contributions

1. **First systematic study** of CoT format optimization for sub-1B models
2. **Empirical characterization** of working memory bottlenecks in small-scale reasoning
3. **Novel compression techniques** specifically designed for capacity-constrained models
4. **Task-format interaction map** guiding when to use which CoT variant

### 7.2 Practical Impact

1. **Deployment guidelines** for reasoning in resource-constrained environments
2. **Prompt engineering best practices** for small models
3. **Cost-performance tradeoffs** enabling informed model selection
4. **Edge AI applications** where reasoning is currently infeasible

### 7.3 Publication Venues

**Primary targets**: 
- ACL, EMNLP (computational linguistics + practical NLP)
- NeurIPS, ICML (if mechanistic insights are strong)

**Alternative venues**:
- Findings of ACL/EMNLP (shorter format if results are narrower)
- Workshop on Efficient NLP
- Workshop on Reasoning in Large Language Models

**Expected reception**: Even null results would be valuable to the community, as they would establish empirical boundaries on CoT applicability and guide future research toward more promising directions for small-model reasoning.