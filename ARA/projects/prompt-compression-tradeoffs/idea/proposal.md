# Research Proposal: Compressing Without Losing — A Systematic Analysis of Prompt Compression Strategies and Their Impact on LLM Task Performance

## 1. Motivation

Long context windows in LLMs enable rich in-context learning but incur substantial computational costs: inference cost scales linearly with prompt length, and latency increases with each additional token. Prompt compression — reducing the length of input prompts while preserving task-relevant information — has emerged as a practical strategy for reducing costs. However, no systematic study quantifies how different compression strategies affect task performance across diverse task types.

## 2. Research Question

**How do different prompt compression strategies (extractive, abstractive, hybrid) affect LLM task performance across task types, and what compression ratios are achievable without significant accuracy loss?**

## 3. Method

We study three compression families:
1. **Extractive**: Select most informative sentences/tokens (e.g., LLMLingua-style)
2. **Abstractive**: LLM-based summarization of context
3. **Hybrid**: Extractive pre-filtering + abstractive refinement

Variables:
- Compression ratio: 25%, 50%, 75% (retain percentage)
- Task types: QA, summarization, code generation, multi-turn dialogue
- Information density: low (repetitive context), medium, high (every token matters)

## 4. Expected Results

- Extractive compression maintains >95% accuracy at 50% compression for QA
- Abstractive compression is superior for summarization tasks
- Hybrid achieves best cost-performance frontier
- High information density content is most sensitive to compression
- A "compression cliff" exists for each task type below which accuracy drops sharply
