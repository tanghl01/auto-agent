# Deposited-snapshot test results

Canonical replay date: 2026-07-31

Runtime:

- CPython 3.12.3
- pytest 9.0.3
- SymPy 1.12
- Linux

Results from `bash replay_all.sh` in the version 1.1.0 public directory
before archiving:

| Suite | Result | Wall time |
|---|---:|---:|
| `code/q1_reduction` | 5 passed | 0.22 s |
| `code/final_opg1757` | 42 passed | 151.05 s |
| **Curated deposited snapshot** | **47 passed** | **151.27 s** |

The wrapper validated the complete SHA-256 manifest before running either
suite and emitted the required final JSON record with
`"status":"PASS"`, `"manifest":"PASS"`, `"total_tests":47`,
`"claim_audit":"PASS"`, and `"claim_count":19`.  The claim-oriented
replay separately passed all six mapped groups: five parity-paired
third-through-seventh bottom-layer verifiers and the exact plus independent
top-nine verifiers.  Its JSON output records all nineteen claim results:
ten parity-specific bottom claims and nine depth-specific top claims.
The warnings reported by pytest are upstream SymPy/mpmath deprecation
warnings; there were no failed, errored, or skipped tests.

The larger final AMRA campaign directory, before release curation, was also
run on 2026-07-30 and returned 125 passed in 585.63 s. That larger count
includes tangential development regressions not required by the manuscript;
those exploratory materials are intentionally absent from this record.

No test failure was suppressed. Test success supports transcription,
certificate, boundary, and independent-reconstruction claims; it does not
replace the human proofs of infinite statements.
