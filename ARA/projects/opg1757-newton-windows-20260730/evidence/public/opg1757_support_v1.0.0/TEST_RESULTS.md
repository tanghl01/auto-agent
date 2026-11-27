# Deposited-snapshot test results

Test date: 2026-07-30

Runtime:

- CPython 3.12.3
- pytest 9.0.3
- SymPy 1.12
- Linux

Results run directly in the public directory before archiving:

| Suite | Result | Wall time |
|---|---:|---:|
| `code/q1_reduction` | 5 passed | 0.25 s |
| `code/final_opg1757` | 42 passed | 174.18 s |
| **Curated deposited snapshot** | **47 passed** | **174.43 s** |

The larger final AMRA campaign directory, before release curation, was also
run on 2026-07-30 and returned 125 passed in 585.63 s. That larger count
includes tangential development regressions not required by the manuscript;
those exploratory materials are intentionally absent from this record.

No test failure was suppressed. Test success supports transcription,
certificate, boundary, and independent-reconstruction claims; it does not
replace the human proofs of infinite statements.

