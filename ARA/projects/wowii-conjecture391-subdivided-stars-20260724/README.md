# WOWII Conjecture 391: unbounded counterexamples

This ARA project contains a claim-gated evidence bundle and a journal-style
manuscript disproving Written on the Wall II Conjecture 391.

The main family \(B_m\) is obtained from an \(m\)-vertex path by subdividing
every path edge and attaching two leaves to each original path vertex.  It is
a bipartite caterpillar of maximum degree at most four, and the paper proves

\[
\gamma_2(B_m)=3m-1,\qquad \rho(B_m)=2m-1,
\]

while both degree-induced correction terms vanish.  Thus the violation gap is
\(m-1\), unbounded even in this restricted class.  The paper also completely
classifies trees of radius at most two, proves a degree-crossing correction,
and uses an exact audit of all connected unlabelled graphs through order seven
to certify that the five-vertex subdivided star \(H_3\) is the unique
minimum-order counterexample.

## Reproduce

From the distributed paper's `supplement/` directory:

```bash
python -m pip install -r requirements-lock.txt
python verify_wowii_391.py \
  --output verification_certificate.regenerated.json \
  --compare-to verification_certificate.json --quiet
```

The command leaves the archived certificate unchanged and compares every
mathematical field.  The checker uses exact subset enumeration and subset
dynamic programming; its only non-standard dependency is the pinned NetworkX
3.5, used to read the complete Graph Atlas through order seven.

The formal ARA manuscript entry point is:

```bash
python -m ara manuscript math-from-bundle \
  projects/wowii-conjecture391-subdivided-stars-20260724/result_bundle \
  --project wowii-conjecture391-subdivided-stars-20260724 \
  --title "Unbounded Counterexamples and a Radius-Two Classification for WOWII Conjecture 391" \
  --no-chinese
```

Internal ARA scores are pre-submission diagnostics, not external peer review.
