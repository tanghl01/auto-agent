# Drafting Brief Source

Topic: Conformal Test-Time Compute for Reliable LLM Reasoning

Stage-2 evidence: live-model pilot on GSM8K, TruthfulQA multiple-choice, and MBPP with 20 conformal
policy-search iterations. Selected iteration: 1. Selection rule: no configuration met the 0.10 tune risk target; selected lowest tune risk.

The manuscript should frame this as a pilot unless and until the next run scales the matrix and locks a
larger final holdout split. The strongest current writing angle is the artifact boundary: dataset/model
registry, cached response matrix, policy trace, and claim-backed validation for risk-aware test-time compute.
