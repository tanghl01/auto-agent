# Literature Review: Conformal Test-Time Compute for Reliable LLM Reasoning

## Query Seeds

- `Conformal Test-Time Compute for Reliable LLM Reasoning`
- `"Conformal Test-Time Compute for Reliable LLM Reasoning" prior art`
- `Conformal Test-Time Compute for Reliable LLM Reasoning benchmark artifact`
- `Conformal Test-Time Compute for Reliable LLM Reasoning reproducibility`
- `Conformal Test-Time Compute for Reliable LLM Reasoning baseline comparison`

## Prior-Art Table

| Paper | Relation | Methods | Key Claims | Limitations | Open Questions | Gap For This Idea |
| --- | --- | --- | --- | --- | --- | --- |
| Scaling LLM Test-Time Compute Optimally can be More Effective than Scaling Model Parameters | direct | test-time compute scaling<br>adaptive compute allocation<br>verifier-guided search | Adaptive inference-time compute can improve reasoning performance without increasing model size.<br>Best-of-N is not always the compute-optimal way to spend inference budget. | The objective is primarily performance/cost, not finite-sample accepted-answer risk control. | Can a compute allocation policy expose a calibrated risk certificate before deciding to answer? | Use as a direct baseline; novelty must add a sharper claim, broader setting, or stronger evidence. |
| Conformal Linguistic Calibration: Trading-off between Factuality and Specificity | adjacent | conformal calibration<br>factuality-specificity tradeoff<br>language generation | Conformal calibration can control reliability properties of generated linguistic outputs.<br>Factuality and specificity can be traded through calibrated response transformations. | Does not primarily optimize token or compute allocation across multiple inference actions. | Can response calibration be paired with compute allocation to decide whether to verify, sample, or abstain? | Borrow evaluation structure, but state why the new topic differs from this adjacent work. |
| Learning Conformal Abstention Policies for Adaptive Risk Management in Large Language and Vision-Language Models | adjacent | conformal prediction<br>abstention policy<br>risk management | Conformal abstention can provide risk-aware response filtering for generative models.<br>Learned policies can adapt abstention thresholds to improve utility under risk constraints. | The action space centers on abstention rather than buying additional test-time computation before answering. | How should conformal abstention interact with extra sampling, verification, and retrieval actions? | Borrow evaluation structure, but state why the new topic differs from this adjacent work. |
| What Does It Take to Build a Performant Selective Classifier? | background | selective classification<br>accuracy-coverage analysis<br>risk-coverage evaluation | Selective classification performance depends on ranking examples by answerability, not only calibrated confidence.<br>Distribution shift and optimization error can create looseness between theoretical and practical selective performance. | Does not study test-time compute actions as a controllable part of the selective decision. | Can action-aware selective prediction improve risk-coverage-cost tradeoffs for LLM reasoning? | Background context only; do not rely on it as the primary novelty contrast. |

## Idea Seeds

- **Conformal Test-Time Compute gap audit after Scaling LLM Test-Time Compute Optimally can be More Effective than Scaling Model Parameters**: Use as a direct baseline; novelty must add a sharper claim, broader setting, or stronger evidence.
- **Conformal Test-Time Compute gap audit after Conformal Linguistic Calibration: Trading-off between Factuality and Specificity**: Borrow evaluation structure, but state why the new topic differs from this adjacent work.
- **Conformal Test-Time Compute gap audit after Learning Conformal Abstention Policies for Adaptive Risk Management in Large Language and Vision-Language Models**: Borrow evaluation structure, but state why the new topic differs from this adjacent work.
