# Baseline Confusion Notes

## Overview
The coarse status baseline cleanly covers all cases, but it compresses several operationally different remediation paths into the same label.
The blocker-field baseline exposes more implementation detail than status alone, but it still inherits contradictions and omits scope distinctions for not-yet-implemented cases.

## Baseline 1: Coarse Replay Status
- `failed`: 2 cases
- `no_test`: 9 cases
- `verified`: 1 cases
- `no_test` collapses at least three materially different states: EVM cases that mainly need a replay test, non-EVM incidents that need a new harness, and Balancer V2 which requires a multi-chain or complex-EVM setup.
- `failed` collapses BonqDAO and Lendf.Me even though BonqDAO is dominated by Polygon archive access, while Lendf.Me presents a replay execution/assertion failure signature.

## Baseline 2: Existing Blocker Field
- `archive_state_unavailable`: 1 cases
- `replay_assertion_or_execution_failure`: 1 cases
- `replay_test_not_implemented`: 9 cases
- `verified_no_blocker`: 1 cases
- `replay_test_not_implemented` absorbs nine cases, but those cases span standard EVM backlog, non-EVM out-of-scope work, and multi-chain harness design.
- The blocker baseline distinguishes BonqDAO (`archive_state_unavailable`) from Lendf.Me (`replay_assertion_or_execution_failure`), so it is more specific than the status baseline for implemented failures.
- The blocker baseline still misses secondary blockers such as BonqDAO's `rpc_database_error` because the primary blocker field only carries one headline label.

## Named Collapse Cases
- Euler Finance: the case is `verified`, but `blocker_labels` still contains `archive_state_unavailable` while `primary_blocker_label` is blank. Any blocker-only baseline must either override the verified outcome or invent a special no-blocker label.
- BonqDAO & AllianceBlock: the coarse status baseline only says `failed`, masking that the immediate remediation is archive-grade Polygon state access rather than replay logic work.
- Lendf.Me: the primary blocker is `replay_assertion_or_execution_failure`, but the multi-label blocker field also carries `archive_state_unavailable`, so the blocker evidence itself is internally mixed.

## Metric Highlights
- Status specificity proxy: 0.4394 pairwise distinguishability; blocker specificity proxy: 0.4545.
- Status actionability proxy: 0.0833; blocker actionability proxy: 0.1667.
