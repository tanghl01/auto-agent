# Contribution Information

Project: wowii-local-girth-induced-tree-20260522

Manuscript title: A Sharp Local-Additive Girth Bound for Induced Trees

Main result: For a finite simple connected cyclic graph \(G\),
\(\operatorname{tree}(G)\ge L(G)+\max\{1,\operatorname{girth}(G)-3\}\), where
\(L(G)=\max_v\alpha(G[N(v)])\).

Scope: This is an elementary sharp note. It determines the pointwise largest
girth-only correction in the fixed template
\(\operatorname{tree}(G)\ge L(G)+a(\operatorname{girth}(G))\); it does not
claim an equality classification or exhaustive historical priority.

Historical sourcing: No immutable source substantiating exact online catalogue
entry numbers and hypotheses is supplied. The manuscript therefore makes no
numbered historical attribution.

Formal proof package:
https://github.com/chainstart/formal_proof/tree/0392cb2f2cb270e025aebf2c3a246b159117775d/local_girth_induced_tree_bound

Formal proof package tag: local-girth-induced-tree-bound

Formalization status: verified from a clean extraction of the paper-local
source archive. The public tag resolves to immutable commit
`0392cb2f2cb270e025aebf2c3a246b159117775d`; the target source hash matches
the public file. All three declaration-level axiom reports contain only
`propext`, `Classical.choice`, and `Quot.sound`.

Reported Lean declarations:

- `WrittenOnTheWallII.LocalGirthInducedTreeBound.local_girth_induced_tree_bound`
- `WrittenOnTheWallII.LocalGirthInducedTreeBound.conjecture140_from_local_girth_strong`
- `WrittenOnTheWallII.LocalGirthInducedTreeBound.conjecture141_from_local_girth_strong`

Reported Lean assumptions: `{α : Type*} [Fintype α] [DecidableEq α]
[Nontrivial α]`, a graph `G : SimpleGraph α`, and connectedness. The
`Nontrivial α` assumption excludes \(K_1\) from the reported local-star
consequence; it does not restrict the cyclic main theorem.
