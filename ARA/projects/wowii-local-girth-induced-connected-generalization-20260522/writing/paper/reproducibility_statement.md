# Reproducibility Statement

The mathematical proof is self-contained in the manuscript. The companion Lean support package is public:

Zenodo Version DOI: `10.5281/zenodo.21559539`
Published attachment: `local-girth-induced-tree-lean-support-v1.0.0.zip`
Published attachment SHA-256: `c050e4d83fff30afe4c3811360e0b3346cf03d78ab298b06be2551ec29aefc7f`

https://github.com/chainstart/formal_proof/tree/0392cb2f2cb270e025aebf2c3a246b159117775d/local_girth_induced_tree_bound

Immutable public commit:
`0392cb2f2cb270e025aebf2c3a246b159117775d`

Target source SHA-256:
`9cca441b163868a8b7c3e032ec87fb573b3eecd450c317f5485e18974cc0cccf`

Paper-local Lean archive:
`../../submission_package/local_girth_induced_tree_lean_supplement_20260530.zip`

Lean archive SHA-256:
`ff39d9cb40ab6ceecf50408973e2c10fc7ad066bd8bcf02747665e22008835ee`

A fresh reproduction should run:

```bash
cd formal_proof/local_girth_induced_tree_bound
lake exe cache get
lake build FormalConjectures.WrittenOnTheWallII.LocalGirthInducedTreeBound
lake env lean AxiomAudit.lean
rg -n "\bsorry\b|\badmit\b|axiom|constant|opaque" FormalConjectures/WrittenOnTheWallII/LocalGirthInducedTreeBound.lean
```

The paper-local archive was replayed from a clean extraction. Dependency
retrieval and the target build passed, the target file has zero placeholder
matches, and all three declarations report only `propext`,
`Classical.choice`, and `Quot.sound`.

The earlier standalone WOWII 141 artifact is retained only as historical support. The submission should cite the local-girth package above as the primary formal evidence, because its main theorem directly implies the 141 corollary.
