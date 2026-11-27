Write a concise formal mathematics paper proving Written on the Wall II Conjecture 141.

The main theorem must be stated for finite simple connected graphs. Define `tree(G)` as the number of vertices in a largest induced tree, `girth(G)` as the shortest cycle length with the Lean convention `girth(G)=0` for acyclic graphs, and `l(v)` as the independence number of the subgraph induced by the neighbors of `v`.

Use the strengthened ceil version:

```text
tree(G) >= ceil(girth(G) / 2) - 1 + max_v l(v).
```

The paper may mention that the original FormalConjectures Lean file used the weaker floor version, while the local verified artifact proves the ceil formulation corresponding to the Written on the Wall II statement. Do not claim upstream acceptance until a public review or pull request has been completed.
