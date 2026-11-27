# Final validation record

Date: 2026-07-30

## Canonical manuscript

- PDF: `writing/paper/main.pdf`
- Pages: 27
- Size: 460,669 bytes
- PDF SHA-256:
  `2a3557e07c2bb4b4557246bebe3446ff60f7634957ff543eeecedf5c92bb98fa`
- LaTeX result: successful
- Undefined citations/references: 0
- Overfull/underfull box warnings: 0
- Other final-log warnings: 0

The canonical manuscript includes the post-review Zenodo data citation and
the Mann (2005) full-text comparison.  The ARA-generated trees described
below are retained as the immutable round-11 review snapshot; the three
post-review bibliographic/status amendments were made in `writing/paper/`
and validated separately.

## ARA evidence pipeline

- Command family: `ara manuscript math-from-bundle`
- Status: completed
- Result-bundle type: `amra_result_bundle`
- Evidence artifacts: 21
- Bundle errors: 0
- Bundle warnings: 0
- Claim-evidence status: supported
- Generated PDF validation: pass
- Bibliography validation: pass
- LaTeX-log validation: pass
- Generic deterministic preflight: 6.1
- Mathematical structural preflight: 7.25

The canonical and generated computational-evidence manifests are
byte-identical:

`a1cff09c91a46bb44bf1d109248ed2f4e927e5e8ccc6958201aacdff79b6dac1`

This manifest is an evidence index with no target-theorem declarations; it
does not claim proof-assistant verification.

## Order-128 replay

The strengthened structural verifier completed with:

```text
PASS|Q_presentation_order=64|Q_id=[64,138]|target_iff_central_cover=10|D_types=6|Q_types=4|Camina_bases=5|near_misses=4|ordinary_wreath_endpoints=[928,937]
PARAMETERS|D=[ 928, 931, 929, 932, 929, 932, 930, 933 ]|Q=[ 934, 936, 935, 936, 935, 936, 935, 937 ]
DONE
```

Verifier SHA-256:
`67b021115d53646a52975fcf3439289ad5efa5b191136bfc7320fff1e3cd9a8e`

The verifier now explicitly checks both `Source(isomorphism)=fp_group` and
`IsBijective(isomorphism)` before using the pc image.

## Final internal review

- Round: 11
- Overall score: 8/10
- Dimension scores: clarity 8, soundness 8, significance 8, novelty 7
- Mathematical blocker found: no
- Review category: internal ARA LLM self-review, not external peer review

## Unresolved external conditions

The computational supplement is publicly archived as Zenodo version 1.0.0
under CC BY 4.0, with Version DOI
`10.5281/zenodo.21700749` and ZIP SHA-256
`26c2225a296d4b6dfdbcb6b05478795c8b7c7d3030711e025f52c02953800974`.
Mann (2005) has been inspected in full from the author-supplied PDF; the
definition, Corollary 6, and Theorem 16 were checked against page images.
Bennett (2012) remains unavailable in full.  External computational
replication, external peer review, and the odd-prime KOU-21.137 subproblem
remain outstanding.
