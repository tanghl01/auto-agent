# Literature digest — Erdős #866

Last checked: 2026-07-17.

1. The official page still marks the problem open and asks for estimates of
   the unrestricted-witness function `g_k(N)`:
   https://www.erdosproblems.com/866
2. Choi–Erdős–Szemerédi (1975) prove the positive-witness results through six
   witnesses and explicitly state that the order is unknown from seven onward:
   https://users.renyi.hu/~p_erdos/1975-39.pdf
3. van Doorn (2026) corrects the positivity ambiguity, proves
   `g_k≤h_k≤g_{k+1}`, exact small cases, and a general upper bound:
   https://arxiv.org/abs/2605.00040
4. The newest official-forum-linked Lean artifacts sharpen constants but still
   use exponent `31/32` at `k=7`:
   https://github.com/demonstrandum-research/artifacts/tree/main/problems/p4-erdos866

No primary source found before this attack contains matching `k=7` bounds.
The new `5/9` lower and `7/8` upper routes in this workspace are therefore
treated as new derivations and are not attributed to the literature.
