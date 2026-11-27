# Primary Contribution

The clear primary contribution is an action-aware conformal test-time compute policy: instead of only accepting or abstaining, the policy first asks whether direct answering, extra sampling, verifier-style checking, or retrieval/checking is the cheapest risk-certified action for the current item.

In this pilot, conformal_ttc reaches false-answer risk 0.114 with coverage 0.502 and cost per accepted answer 7.331. Fixed self-consistency has risk 0.178 and cost per accepted answer 5.000; verifier-only has risk 0.217 and cost per accepted answer 8.000.
