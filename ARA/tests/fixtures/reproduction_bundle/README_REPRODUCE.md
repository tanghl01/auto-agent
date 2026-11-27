# Reproduce

The independent reproduction gate reads the bundled artifact manifest,
expected results, tolerance policy, and JSON artifacts.

This fixture includes deterministic domain templates for ABRA replay evidence,
AMRA Lean proof summaries, and AIRA benchmark summaries. The gate checks only
local bundled artifacts; it does not run live RPC, live model APIs, or long Lean
campaigns.
