# Limitations

The original problem asks for the order of growth for every fixed `k`; this
paper bundle gives nonmatching bounds only for the first open case `k = 7`.

The `N^(2/3)` construction, its exact homomorphism classification, and the
quadratic-graph barrier have complete natural-language proofs in the bundle
but have not yet been formalized in Lean. They require independent expert
audit before submission.

Lean currently verifies the earlier `N^(5/9) < 288 g_7(N)` lower bound and
the new `g_7(N) = O(N^(7/8))` upper bound. The formal frontier theorem must not
be cited as a machine verification of the stronger `N^(2/3)` lower bound.

The literature snapshot located the 1975 Choi--Erdős--Szemerédi paper, the
2026 van Doorn preprint, and the official problem page and discussion history.
An absolute first-proof or priority claim requires a final bibliographic and
expert literature check.

The manuscript is an author-review draft. All AI-assisted prose, proofs,
references, and provenance statements must be checked and disclosed by the
human authors before public release or submission.
