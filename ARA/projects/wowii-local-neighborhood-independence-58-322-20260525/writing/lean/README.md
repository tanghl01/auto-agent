# WOWII local-neighborhood independence support package

This Lean package supports the manuscript on two Written on the Wall II
statements governed by local-neighborhood independence.

It contains:

- `WowiiConjecture58`: a certified 61-vertex counterexample to the proposed
  local-average induced-forest inequality.
- `WowiiConjecture322`: a certified local-clique rigidity theorem implying
  well total domination under the WOWII 322 hypotheses.

Build the package with:

```bash
lake build
lake env lean AxiomAudit.lean
```

The root import is `AmraLibrary`.

The WOWII 322 declarations have the standard dependencies reported by
`#print axioms`: `propext`, `Classical.choice`, and `Quot.sound`. The finite
WOWII 58 certificate uses `native_decide`; consequently its audit additionally
reports `Lean.ofReduceBool` and `Lean.trustCompiler`. The certificate is
therefore reproducible under Lean's native-evaluation trust boundary, not a
pure kernel-reduction certificate.

The independent clean-extraction build is recorded in
`CLEAN_BUILD_RESULT.md`.
