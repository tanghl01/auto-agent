# Local-Girth Induced Connected Subgraph Generalization

This is a separate research thread from the Conjecture 141 manuscript. The original
manuscript workspace is treated as read-only background.

## Starting Point

The proof of Written on the Wall II Conjecture 141 uses a local star at a vertex
and then attaches a girth-forced path while preserving inducedness. The first
research question is whether that mechanism proves a stronger theorem or extends
to other induced connected subgraph parameters.

## Current Status

The initial analysis suggests a stronger induced-tree theorem:

> If `G` is a finite simple connected graph containing a cycle of girth `g`, and
> `L(G)=max_v alpha(G[N(v)])`, then
> `tree(G) >= L(G) + max(1, g - 3)`.

For `g >= 4`, this becomes `tree(G) >= Delta(G) + g - 3`, and the proof actually
finds an induced broom centered at any chosen vertex.

This strictly strengthens the Conjecture 141 ceiling bound because
`max(1, g - 3) >= ceil(g/2) - 1` for every cyclic graph.

## Files

- `notes/generalization_report.md`: proof sketch, implications, risks, and next steps.
- `notes/natural_language_proof.md`: complete natural-language proof of the strengthened theorem.
- `scripts/check_strong_bound.py`: exact and randomized checks for the strengthened bound.
- `experiments/`: generated validation outputs.
