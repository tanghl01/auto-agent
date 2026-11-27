# Terminology Ledger

| Canonical term | First-use definition | Variants in submitted source | Decision |
|---|---|---|---|
| Apéry-type | Apéry-type binomial sum/kernel | `Apery-type`, `Apery` | Use `Ap\'ery` in LaTeX prose and title. Preserve an official bibliographic title when quoted as source metadata. |
| \(u_m(n)\) | absolute reduced numerator of the stated rational sum | numerator, numerator in lowest terms | Define once, then use \(u_m(n)\); use “reduced numerator” when the distinction matters. |
| exceptional prime | a prime \(p\) for which \(u_m(p-1)\not\equiv0\pmod{p^4}\) | possible exceptional primes, exception set | Reserve for actual primes only. |
| finite witness set | \(E_m=\{0,1,\ldots,2m+6\}\subset\mathbb N\) used in the existential source statement | explicit exception set | Never call all elements of \(E_m\) exceptional primes. |
| explicit threshold | \(p>2m+6\) | explicit bound, eventual bound | Use “explicit threshold” or “explicit uniform bound”; state its non-sharpness once. |
| exact classification | \(p^4\mid u_m(p-1)\) iff \(p-1\nmid2m+4\) or \(p\mid2m+7\) | sharper bound, complete classification | Attribute this subsequent result to Kutal; do not claim it as a theorem of the present manuscript. |
| source-facing theorem | the FormalConjectures-compatible existential wrapper | public theorem type, source statement | Use only for the existential Lean declaration. |
| threshold-form Lean theorem | `zmod_u_vanish_mod_p4_of_large` | effective theorem | Use this name when discussing the declaration that exposes \(2m+6<p\) in its type. |
| Lean artifact | the checksummed, immutable supplementary Lean package | AMRA checkout, support package | Refer to the paper-local immutable archive; do not use a dirty checkout as the reproducibility identifier. |
| modulo \(p^4\) | congruence or equality in \(\mathbb Z/p^4\mathbb Z\) | mod-\(p^4\), modulo-\(p^4\) | Use mathematical notation in statements and “mod-\(p^4\)” adjectivally. |
