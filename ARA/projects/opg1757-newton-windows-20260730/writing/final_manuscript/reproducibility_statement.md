# Reproducibility statement

The manuscript source contains a reviewable supplement with theorem sources,
exact verifiers, independent reconstruction programs, and the replay command
in `supplement_manifest.md`. On 2026-07-31 the manuscript-local suite passed
all 24 collected tests in 92.26 seconds.

The published source of record is Zenodo version 1.1.0,
doi:10.5281/zenodo.21712313, under CC BY 4.0. Its canonical command,
`bash replay_all.sh`, validated the manifest, created the fully pinned
environment, replayed the two prescribed suites with 5 and 42 tests, and
emitted the required machine-readable `PASS` record. Its separate claim audit
mapped and validated all 19 manuscript claims. Anonymous downloads of both
deposited files were checked against the local sizes and MD5 checksums after
publication. Version 1.1.0 is a packaging-only update; the theorem sources,
certificates, and verification programs are unchanged from version 1.0.0.

Exact programs reconstruct finite symbolic identities and close explicitly
listed residual parameter sets. They do not replace the manuscript's human
proofs of the infinite statements.
