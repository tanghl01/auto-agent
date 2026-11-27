# Research canon

## Locked objects and notation

- \(S_{s,r}=K_s\vee\overline{K_r}\) is the complete-split graph with
  \(s\) core vertices and \(r\) independent vertices.
- Core edges have activity \(\alpha>0\); core--independent edges
  (“spokes”) have activity \(\beta>0\).
- \(e,f\) always denote two fixed disjoint core edges, so their four endpoints
  determine the base point in the shifted Newton basis.
- For a weighted forest generating polynomial \(Z\),
  \[
  \Delta(e,f)=Z_eZ_f-ZZ_{ef}
  \]
  is the Rayleigh difference, with the forced edge activities included in
  \(Z_e,Z_f,Z_{ef}\).
- After the complete-split transfer and page-count Newton expansion, the
  \(k\)-page coefficient has the factorization
  \[
  B_k=2k(k-1)\beta^4(1+s\beta)^{2s-2k-4}F_k(s,\beta).
  \]
- The first possible coefficient of \(F_k\) is
  \[
  c_k(s):=[\beta^{2(k-2)}]F_k(s,\beta).
  \]
- For \(h=0,1,2\), \(\Phi_h(x)\) is the forest polynomial of \(K_s\)
  containing a prescribed matching of size \(h\), after deleting the forced
  edge factors.
- The complete-graph determinant and normalization are
  \[
  C_k(s)=[x^k]\bigl(\Phi_1(x)^2-\Phi_0(x)\Phi_2(x)\bigr),\qquad
  c_k(s)=\frac{(k-2)!}{2}C_k(s).
  \]
- The natural base-four Newton expansion is
  \[
  c_k(s)=\sum_{q=0}^{2k-4}a_{k,q}\binom{s-4}{q}.
  \]
  Put \(q_0=\lfloor(k-2)/2\rfloor\) and \(m=2k-4\).
- At the top endpoint,
  \[
  p_{k,d}:=\frac{a_{k,m-d}}{(m-d)!},\qquad
  T_{n,r}:=[(s-4)_{\underline{n-r}}]s^n
          ={n\brace n-r}_4>0.
  \]

The index \(r\) used for bottom Newton depth must not be confused with the
number of independent vertices in \(S_{s,r}\); in the manuscript the graph
parameter is written \(v\) after the initial definition whenever both occur
in the same section.

## Hard mathematical facts

1. The complete-split transfer is nilpotent after the diagonal
   \(1+s\beta\) is removed, so page-count dependence has an exact Newton
   expansion.  The factorization of \(B_k\), the identity
   \(\min\deg_\beta F_k=2(k-2)\), and the complete-graph determinant
   extraction are algebraic identities, not fitted patterns.
2. The Newton support begins exactly at
   \[
   q_0=\left\lfloor\frac{k-2}{2}\right\rfloor.
   \]
   Below this boundary the determinant is empty, except for one even-parity
   tree layer that cancels exactly.
3. The first two active coefficients have exact parity-dependent formulas
   and are positive for all admissible \(k\).  In particular,
   \[
   a_{k,q_0}=
   \begin{cases}
   2(k-2)!((k+5)/2)^{k-3},&k\ \mathrm{odd},\\
   \frac{(k-2)!}{2}(k^2+20k-12)((k+6)/2)^{k-4},
      &k\ \mathrm{even}.
   \end{cases}
   \]
4. The first seven active layers \(a_{k,q_0+r}\), \(0\le r\le6\),
   are strictly positive whenever the layer is in active support, with the
   seventh-layer theorem stated for \(k\ge6\).
5. For each fixed \(r\),
   \[
   a_{k,q_0+r}
   =\frac{2(k-2)!}{(t_r-3)!}n_r^{2n_r-8}
    O_r\!\left((k-2)!n_r^{2n_r-9}\right),
   \]
   where \(n_r=q_0+4+r\), and \(t_r=3+2r\) for odd \(k\) and
   \(4+2r\) for even \(k\).
6. Uniformly for \(r=o(\sqrt{k})\), the same positive main term has relative
   error \(o(1)\).
7. The explicit critical-scale specialization is
   \[
   k\ge9\cdot2^{58},\qquad
   0\le r\le\left\lfloor2^{-28}\sqrt{k}\right\rfloor
   \Longrightarrow a_{k,q_0+r}>0.
   \]
8. Replacing every determinant by its heat-leading term gives the critical
   alternating-model limit
   \[
   \exp(-e^{-2}R^2/N),
   \]
   hence \(\exp(-8e^{-2}\tau^2)\) when \(r/\sqrt{k}\to\tau\).
   This is not an exact-coefficient scaling theorem.
9. The top nine existing Newton coefficients are nonnegative and every
   active one is positive; exact formulas are available for depths
   \(0,\ldots,8\).
10. Uniformly for \(0\le d\le k^{1/8}\),
    \[
    p_{k,d}=T_{m,d}(1+o(1))>0.
    \]
    The explicit proof gives the effective sufficient threshold
    \(k\ge2^{2584}\).
11. The middle Newton coefficients remain unresolved.  None of the endpoint
    results proves coefficientwise positivity of \(c_k\), the full
    complete-split Rayleigh inequality, or OPG-1757.

## Literature and priority boundary

- Grimmett--Winkler formulated the finite-graph uniform-forest edge-negative
  association conjecture and verified it computationally for all graphs on
  at most eight vertices and for nine-vertex graphs with at most 18 edges.
- Semple--Welsh established an infinite nontrivial class of graphs and
  matroids satisfying generalized forms.
- Stark proved the conjecture for \(K_n\) when \(n\) is sufficiently large.
- Huang treated parameter regimes for arboreal gas, including complete
  graphs.
- Tang--Zhang proved pairwise negative correlation for several complete-graph
  spanning-subgraph families, including fixed-component forests for
  sufficiently large \(n\).
- These results forbid presenting complete-graph negative correlation itself
  as the contribution.  The candidate contribution is the base-four Newton
  structure of the first complete-split Rayleigh layer and its two endpoint
  positivity windows.
- Strongly Rayleigh or complete-log-concavity results do not automatically
  prove the uniform measure on all independent sets of an arbitrary graphic
  matroid is pairwise negatively correlated.  No such shortcut is asserted.
- The Liu--Chow complete-graph forest formula is the only external
  enumeration input in the first-layer derivation; the AMRA audit also
  reconstructs the required specializations by labeled-tree generating
  functions.

## Forbidden claims

- “We solve OPG-1757.”
- “Uniform forests are negatively associated on all complete-split graphs.”
- “All Newton coefficients are positive.”
- “The critical exponential is the scaling limit of the exact coefficient.”
- “The finite tests prove an infinite theorem.”
- “The work has been externally peer reviewed” or “formally verified.”

