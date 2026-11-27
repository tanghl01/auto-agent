# Supplementary proof sources and exact verifiers

Read `../supplement_manifest.md` for the claim map, provenance, and replay
command. The published source of record is Zenodo version 1.1.0,
doi:10.5281/zenodo.21712313. Its single canonical full-package command is
`bash replay_all.sh` at the extracted archive root. The manuscript-local
fixed-top-depth theorem is identified separately and its proof is reproduced
in the paper.

This directory is a relocated review subset, not the archive root.  Verify
every file in this local layout with

```bash
cd supplement
sha256sum -c LOCAL_MANIFEST.sha256
```

`ZENODO_V1_1_MANIFEST.sha256` retains the deposited archive paths;
`LOCAL_MANIFEST.sha256` is the machine-checkable mapping for the 50 files
actually included here, including the deposited claim-level
`CLAIM_SCHEMA.json`.  Generated Python bytecode and test caches are
intentionally excluded.
