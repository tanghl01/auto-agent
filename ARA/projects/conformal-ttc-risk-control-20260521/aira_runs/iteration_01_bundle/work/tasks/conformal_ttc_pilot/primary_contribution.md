# Primary Contribution

The clear primary contribution is an action-aware conformal test-time compute policy: instead of only accepting or abstaining, the policy first asks whether direct answering, extra sampling, verifier-style checking, or retrieval/checking is the cheapest risk-certified action for the current item.

In this pilot, conformal_ttc reaches false-answer risk 0.028 with coverage 0.239 and cost per accepted answer 9.254. Fixed self-consistency has risk 0.167 and cost per accepted answer 5.000; verifier-only has risk 0.206 and cost per accepted answer 8.000.
