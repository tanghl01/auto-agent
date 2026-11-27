# Generalizing the Conjecture 141 Proof

Date: 2026-05-22

## Objective

Start a new research thread, without modifying the original Conjecture 141
manuscript, to test whether the proof mechanism can be generalized to broader
local parameters or induced connected subgraph problems.

The original proof uses:

1. a local certificate at one vertex, namely an induced star from an independent
   set in a neighborhood;
2. a path starting at the same vertex;
3. girth inequalities to rule out all extra induced edges between the local
   certificate and the path.

## Main Candidate Strengthening

Let `tree(G)` be the maximum order of an induced tree in a finite simple graph
`G`. For a vertex `v`, let

```text
l(v) = alpha(G[N(v)]),    L(G) = max_v l(v).
```

Let `g = girth(G)` for a connected graph containing a cycle.

### Candidate Theorem A

If `G` is a finite simple connected graph containing a cycle, then

```text
tree(G) >= L(G) + max(1, g - 3).
```

For `g >= 4`, every neighborhood is independent, so `L(G)=Delta(G)`, and the
theorem becomes

```text
tree(G) >= Delta(G) + g - 3.
```

This implies the original WOWII Conjecture 141 ceiling form because

```text
max(1, g - 3) >= ceil(g/2) - 1
```

for every `g >= 3`.

## Proof Sketch

The case `g=3` follows from the induced-star bound:

```text
tree(G) >= L(G) + 1.
```

Assume `g >= 4`. Then the graph is triangle-free, so every neighborhood is
independent and `L(G)=Delta(G)`.

Choose a vertex `v` of maximum degree. Since `G` is connected and contains a
cycle of length `g`, there is a simple path starting at `v` of length at least
`g-3`: take a shortest path from `v` to a shortest cycle and then traverse the
cycle, or, if `v` lies on such a cycle, traverse the cycle directly.

Let

```text
P = (v=x_0, x_1, ..., x_{g-3})
```

be the initial segment of length `g-3`, and set

```text
X = N(v) union V(P).
```

Because `g >= 4`, `N(v)` is independent. The girth condition also excludes:

- another vertex `x_i`, `i>=2`, of the path lying in `N(v)`;
- chords of the path;
- edges from `N(v) \\ {x_1}` back into the path.

The longest forbidden cycle created this way has length at most `(g-3)+2 = g-1`,
which is still shorter than the girth. Therefore `G[X]` is an induced broom:
a path starting at `v` with all other neighbors of `v` attached as leaves.
It has

```text
|N(v)| + (g - 3) = Delta(G) + g - 3
```

vertices.

## Structural Form

The argument proves more than a size lower bound.

### Candidate Theorem B

If `G` is finite, simple, connected, and has girth `g >= 4`, then for every
vertex `v`, `G` contains an induced broom rooted at `v` with

```text
d(v) + g - 3
```

vertices. In particular, choosing a maximum-degree vertex gives Theorem A for
`g >= 4`.

This is a stronger and cleaner statement than the original Conjecture 141 proof:
it replaces the half-girth contribution by an almost full-girth contribution.

## Sharpness Checks

The bound is exact on several standard families.

- Complete graphs: `K_n` has `g=3`, `L=1`, and `tree(K_n)=2`.
- Complete bipartite graphs: `K_{a,b}` with `a,b>=2` has `g=4`,
  `L=max(a,b)`, and largest induced trees are stars of order `max(a,b)+1`.
- Cycles: `C_m`, `m>=5`, has `L=2`, `g=m`, and `tree(C_m)=m-1`;
  the new bound gives `2+m-3=m-1`.

These examples suggest the strengthening is not merely cosmetic.

## Computational Checks

The script `scripts/check_strong_bound.py` verifies Candidate Theorem A on:

- all connected cyclic graphs on 3, 4, 5, and 6 vertices;
- randomized connected cyclic graphs on 7-10 vertices;
- complete graphs, complete bipartite graphs, and cycles.

No counterexample was found in the initial run.

## Toward More General Local Parameters

The same mechanism also suggests a broader induced-connected-subgraph template.

Let `S` be a chosen subset of `N(v)`, and let `P=(v=x_0,x_1,...,x_q)` be a
path from `v`. If all unwanted edges between `S` and the path are excluded by
girth, then the induced subgraph on

```text
S union {v} union V(P)
```

is controlled by the internal structure of `G[S union {x_1}]`.

This gives a possible family of local parameters for induced connected
subgraphs with bounded cyclomatic number:

```text
mu_c(v, x_1) = max |S| such that S subset N(v)\\{x_1}
               and G[S union {x_1}] spans at most c edges.
```

Then the same path attachment should produce an induced connected subgraph with
cyclomatic number at most `c` and order roughly `mu_c(v,x_1)+q+1`.

This is less mature than Theorem A. It needs a clean statement, exact edge-count
bookkeeping, and counterexample search.

## Literature Positioning

The obvious related lines are:

- maximum induced trees in graphs, initiated by Erdos--Saks--Sos;
- large induced trees in triangle-free or `K_r`-free graphs, such as
  Fox--Loh--Sudakov and Pfender;
- induced forests in sparse and large-girth graphs;
- induced brooms in chromatic graph theory.

Initial web searches did not find the exact bound `tree(G) >= Delta(G)+g-3` or
the exact induced-broom formulation, but this is not yet a complete literature
audit. The theorem is elementary enough that it may be known, folklore, or
hidden inside a more general induced-tree result.

## Next Tasks

1. Search MathSciNet/Zentralblatt/Google Scholar more carefully for
   `Delta + girth - 3`, `maximum degree plus girth`, and induced broom bounds.
2. Formalize Candidate Theorem A in Lean by modifying the Conjecture 141 proof.
3. Extend the brute-force script to enumerate unlabeled graphs up to 8 or 9
   vertices using graph generation tools, rather than all labeled graphs.
4. Develop or reject the bounded-cyclomatic-number local parameter extension.
5. If the literature audit is clean, write a short note centered on Theorem B,
   with WOWII Conjecture 141 as a corollary rather than the main theorem.

