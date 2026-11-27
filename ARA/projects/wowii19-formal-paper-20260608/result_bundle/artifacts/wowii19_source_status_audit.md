# WOWII 19 Source And Status Audit

Generated: 2026-06-08

## Target

FormalConjectures source:

- `data/research_open/raw/formal_conjectures/FormalConjectures/WrittenOnTheWallII/GraphConjecture19.lean`
- Header: "Written on the Wall II - Conjecture 19"
- Reference: E. DeLaVina, Written on the Wall II, Conjectures of Graffiti.pc, http://cms.dt.uh.edu/faculty/delavinae/research/wowII/
- Raw statement: for a simple connected graph `G`, the largest induced bipartite subgraph size satisfies
  `floor(average vertex eccentricity + max local independence) <= b(G)`.
- FormalConjectures category: `research open`.

## Official Online Source

Official pages fetched on 2026-06-08:

- Main WOWII page: http://cms.dt.uh.edu/faculty/delavinae/research/wowII/
- Intro/list page: http://cms.dt.uh.edu/faculty/delavinae/research/wowII/list.htm
- Open list: http://cms.dt.uh.edu/faculty/delavinae/research/wowII/open.html
- Resolved list: http://cms.dt.uh.edu/faculty/delavinae/research/wowII/resolved.htm

The official menu says:

- `O` denotes "open (as far as I know)".
- `T` denotes true, `E` denotes easily true, and `F` denotes false.
- `open.html` Last-Modified header: 2020-04-08.
- `resolved.htm` Last-Modified header: 2019-02-12.

In `open.html`, WOWII #19 appears with status `O`:

```text
19. If G is a simple connected graph, then
b(G) >= FLOOR(average of ecc(v)+maximum of l(v))
July 3, 2003. June 22, 2005, note: if average of ecc(v) <= diam -1,
then this conjecture follows from wowII #13.
```

In `resolved.htm`, the local #18/#20 neighborhood contains #18 and #20 but not #19. This matches the official open-list classification.

## Published/Secondary Grounding

The paper "Some History of the Development of Graffiti" by Ermelinda DeLaVina says the bipartite-number Dalmatian list became part of Written on the Wall II, available at the WOWII URL. In its notation section:

- `b(G)` is the bipartite number.
- `ecc(G)` is average eccentricity.
- `lambda(G)` is maximum local independence.

The same paper lists the corresponding bipartite-number inequality as Conjecture 30:

```text
b(G) >= floor(ecc(G) + lambda(G)).
```

This is the same mathematical statement as WOWII online #19, with paper-local numbering.

## Lean Semantic Match

Current AMRA theorem:

- File: `amra_library/formal/AmraLibrary/OpenProblemBatches/TrueOpenNextRound20260606/05_wowii_conjecture19.lean`
- Theorem: `wowii19_formal_conjectures_original_shape`
- Statement:

```lean
theorem wowii19_formal_conjectures_original_shape
    [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (G : SimpleGraph alpha) [DecidableRel G.Adj] (h_conn : G.Connected) :
    floor ((sum v in univ, ((eccentricity G v).toNat : Real)) / card alpha
      + sSup (Set.range (indepNeighbors G))) <= (b G : Real)
```

Semantic comparison:

- Same domain: finite nontrivial simple connected graph.
- Same left side: average vertex eccentricity plus supremum of local-neighborhood independence numbers.
- Same right side: `b(G)`, the largest induced bipartite subgraph size; AMRA casts the local natural-number implementation to `Real`.
- `SimpleGraph.eccentricity` is defined as `G.eccent`, and `eccentricity_toNat_eq_vertexEccentricityNat` proves it agrees with AMRA's computable eccentricity bridge under connected finite graphs.
- `SimpleGraph.indepNeighbors` is defined as the real-valued version of AMRA's independent-neighborhood cardinality.
- `[DecidableRel G.Adj]` is a Lean implementation typeclass requirement, not a graph-theoretic strengthening.

Conclusion: the verified AMRA theorem is semantically the same as FormalConjectures/WOWII #19, modulo Lean implementation names and the harmless `Nat` to `Real` cast for `b(G)`.

## Open/First-Proof Status

Evidence supporting open status:

- Official WOWII `open.html` still lists #19 with status `O`.
- Official `resolved.htm` does not list #19 in the #18/#20 neighborhood.
- FormalConjectures marks the Lean source as `research open`.
- Web/literature searches for exact and synonymized forms of the statement did not find a public proof:
  - "Written on the Wall II" "Conjecture 19"
  - "bipartite number" "average eccentricity" "local independence"
  - "largest induced bipartite subgraph" "average eccentricity" "local independence"
  - "b(G)" "average of ecc" "l(v)"
  - Crossref/OpenAlex searches for the same terms

Recommended claim:

- Strong: "AMRA has produced a Lean-verified proof of WOWII Conjecture 19, which is still listed as open on the official WOWII open-list page and as research-open in FormalConjectures."
- Cautious: "We found no public prior proof in the searched literature/web sources."
- Avoid without further confirmation: "This is definitively the first proof in the mathematical literature."

To make a first-proof claim publishable, prepare a short note/preprint and, if possible, contact the WOWII maintainer or graph-theory experts for provenance confirmation.
