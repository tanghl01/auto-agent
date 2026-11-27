# GitHub Snapshot Audit

Audit date: 2026-07-29

## Fixed source

- Repository: <https://github.com/chainstart/formal_proof>
- Commit: `b7351db516d97340a8b967a5330eef9e80d5fbf5`
- Project directory: `a357513_general_supercongruence`
- Target Lean source:
  `AmraLibrary/OpenProblemBatches/TrueOpenNextRound20260606/04_general_supercongruence_zmod_cast.lean`

## Result

The inner archive `a357513_lean_support.v1.zip` was extracted and compared
recursively with the project directory in the GitHub snapshot at the fixed
commit.  The two directories contain the same 34 files, with no missing,
additional, or content-different file.

The target Lean source in all three locations has SHA-256
`eec4e116aa4e1c8083868b6f3ccb25100be59cffffe1b328ca514cfb1064e654`:

1. the fixed GitHub commit;
2. the inner source archive; and
3. the paper-local inspection copy under `sources/`.

No commit, push, or other write was made to the GitHub repository during
preparation of the revision.

## Paper-local files

The outer supplementary package also contains a README, checksums, a
paper-facing manifest, an unabridged clean-build log, its reusable driver,
the build-result summary, inspection copies, and an axiom audit.  These are
submission packaging and verification records; they do not alter the files
in the fixed GitHub project snapshot.

An earlier paper-local inner archive contained the same build-relevant 20
files but omitted 14 repository documentation and verification files.  Its
included files were byte-identical to the fixed commit, but describing it as
the complete tracked project was imprecise.  The current archive replaces it
with the exact 34-file project snapshot.  The earlier archive is preserved
outside the upload package under
`revision_working/support_archive_pre_exact_github_snapshot_2026-07-29/`.
