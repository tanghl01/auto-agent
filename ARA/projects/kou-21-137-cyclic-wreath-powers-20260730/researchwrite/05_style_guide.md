# Style and terminology guide

## Voice

- Use compact specialist prose.
- Lead each section with the mathematical purpose, then prove it.
- Prefer explicit hypotheses to retrospective caveats.
- Use “we prove” only for claims backed by the bundle.
- Use “computer-assisted” for the minimum-order theorem.
- Use “candidate contribution” or neutral statements instead of “novel”
  until priority blockers are cleared.

## Notation rules

- Always write \(V_p(G)\) for the raw value set.
- Always write \(G^p=\langle V_p(G)\rangle\) for the verbal subgroup.
- Use \(A^{\times p}\) in prose when a Cartesian direct power might be
  confused with \(A^p\); the LaTeX command `\Base{A}{p}` is preferred.
- Use \(W=A\wr C_p\) after the first definition.
- Use \(G_i=\operatorname{SmallGroup}(128,i)\) only after defining the
  catalogue notation.

## Evidence language

- “The proof package establishes” for natural-language proof.
- “The certificate records” for exact computational output.
- “The independent GAP route agrees” for cross-checking.
- Never write “formally verified” unless referring specifically to Judin's
  prior Lean gist.
- Do not turn a bounded scan into a global theorem.

## Citation style

- Cite primary or authoritative sources near the first dependent statement.
- Cite the official Kourovka Notebook for the problem statement.
- Cite the public gist for the individual counterexample's priority.
- Keep the pre-submission blockers visible in the evidence-scope section.
- No Nature/CNS references are expected: none directly supports these
  specialist group-theory claims.

