# Reproducibility Statement

The mathematical proof is self-contained in the manuscript. The companion Lean support package is public:

https://github.com/chainstart/formal_proof/tree/local-girth-induced-tree-bound/local_girth_induced_tree_bound

A fresh reproduction should run:

```bash
cd formal_proof/local_girth_induced_tree_bound
lake exe cache get
lake build FormalConjectures.WrittenOnTheWallII.LocalGirthInducedTreeBound
rg -n "\bsorry\b|\badmit\b|axiom|constant|opaque" FormalConjectures/WrittenOnTheWallII/LocalGirthInducedTreeBound.lean
```

The local packaging run recorded a successful cache fetch, successful target build, and zero placeholder matches in the target Lean file.

The earlier standalone WOWII 141 artifact is retained only as historical support. The submission should cite the local-girth package above as the primary unaudited supplementary source record, because its main theorem directly implies the 141 corollary.
