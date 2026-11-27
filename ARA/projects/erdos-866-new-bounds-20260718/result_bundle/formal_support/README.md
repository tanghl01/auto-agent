# Lean support for the Erdős 866 manuscript

This directory is a standalone Lean 4 project for the machine-checked part of
“New Bounds and Algebraic Obstructions for an Erdős Pairwise-Sum Problem.”
The manuscript's natural-language `N^(2/3)` construction and quadratic-graph
barrier are not claimed to be formalized here.

The terminal declaration is
`MathProject.erdos866_k7_verified_frontier`.  Its upper component proves an
explicit `O(N^(7/8))` bound; its lower component is the weaker formal
`N^(5/9) < 288 g_7(N)` bound.  The stronger `N^(2/3)` lower bound in the
manuscript remains outside the machine-checked frontier.

See `BUILD.md` for exact commands and the expected axiom report.
