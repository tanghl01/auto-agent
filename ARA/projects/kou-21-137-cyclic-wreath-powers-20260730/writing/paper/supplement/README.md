# KOU-21.137 computational supplement

This directory is the manuscript's computational supplement.  See
`../supplement_manifest.md` for the full inventory, exact replay commands,
expected outputs, checksums, and verification boundaries.

The central files are:

- [`all_cayley_tables.txt.gz`](../../../result_bundle/artifacts/all_cayley_tables.txt.gz): complete deterministic raw table stream;
- `classification_certificate.json`: all 2669 per-group outcomes;
- `enumerate_smallgroups_tables.g`: predicate-free exporter;
- `verify_smallgroups_classification.py`: fail-closed table verifier;
- `gap_predicate_crosscheck.g` and `.txt`: native GAP cross-check;
- `requirements-replay.txt`: pinned Python replay dependency;
- `validate_order128_structure.g`: common quotient and presentation lifts;
- `validate_order128_parameter_orbits.g`: relation-level orbit check;
- `order128_structure.txt` and `order128_parameter_orbits.txt`: complete
  terminal transcripts for the two structural checks.

No file in this directory constitutes proof-assistant verification or
external replication.
