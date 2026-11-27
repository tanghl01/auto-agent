# Research Proposal: Self-Consistency Probing — Detecting LLM Hallucinations via Multi-Sample Agreement Analysis

## 1. Motivation

Large Language Models frequently generate plausible but factually incorrect outputs (hallucinations), posing a critical barrier to deployment in high-stakes domains such as medicine, law, and finance. Current hallucination detection methods rely on external knowledge bases, which are expensive to maintain and incomplete, or require specialized fine-tuned models. A promising alternative is **self-consistency probing**: sampling multiple responses from the same model and measuring agreement to estimate factual reliability. If a model produces consistent answers across diverse samplings, the answer is more likely to be factually grounded; inconsistent responses signal potential hallucination.

## 2. Research Question

**How effectively can multi-sample agreement metrics detect LLM hallucinations across different question types, and what is the optimal sampling-analysis configuration for practical deployment?**

## 3. Method

We propose Self-Consistency Probing (SCP), a training-free hallucination detection framework:
1. For each query, sample N responses at temperature T
2. Extract factual claims from each response
3. Compute pairwise agreement scores using semantic similarity
4. Classify responses as "consistent" (likely factual) or "inconsistent" (potential hallucination)

Key variables:
- Number of samples N ∈ {3, 5, 10, 20}
- Temperature T ∈ {0.3, 0.5, 0.7, 1.0}
- Agreement metrics: exact match, semantic similarity (embedding cosine), entailment-based
- Question types: factual QA, biographical, numerical, multi-hop reasoning

## 4. Experimental Setup

- Dataset: TruthfulQA (817 questions with ground-truth labels for truthfulness)
- Simulation approach: model LLM behavior with task-specific consistency patterns
  - Factual questions: high consistency when correct, low when hallucinating
  - Multi-hop reasoning: moderate consistency degradation with reasoning depth
  - Numerical questions: high exact-match sensitivity to hallucination
- Metrics: AUROC, F1, precision/recall for hallucination detection
- Baselines: single-sample entropy, perplexity-based detection, random baseline

## 5. Expected Results

- SCP achieves AUROC > 0.80 for factual QA hallucination detection
- N=5 provides the best cost-accuracy trade-off
- Temperature T=0.7 maximizes discriminative power
- Multi-hop reasoning is hardest to detect (lower AUROC)
- Entailment-based agreement outperforms embedding cosine similarity

## 6. Impact

- Practical: lightweight, training-free hallucination detection usable with any LLM
- Scientific: quantifies the relationship between self-consistency and factual accuracy
- Safety: enables confidence-calibrated LLM outputs for high-stakes applications
