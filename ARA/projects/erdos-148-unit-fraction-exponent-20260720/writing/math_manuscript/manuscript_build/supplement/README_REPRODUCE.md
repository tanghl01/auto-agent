# Erdős Problem 148 computational supplement

The directory `result_bundle/` is a byte-for-byte paper-local copy of the
AMRA evidence bundle used by the manuscript.  All Python programs use only
the standard library.  They were replayed with Python 3.12.3.

From this `supplement/` directory, run:

```bash
cd result_bundle
python3 artifacts/optimize_piecewise.py
python3 artifacts/optimize_majorants.py
python3 artifacts/round5_verify_critical_window.py
python3 artifacts/round7_probe_late_prime_residual.py
python3 artifacts/round7_probe_x3_padic_descent.py
python3 -c 'import sys; sys.path.insert(0, "artifacts"); import round7_probe_x3_padic_descent as m; m.main(19)'
```

The default prime in both round-seven probes is \(p=17\).  The final command
is the previously undocumented \(p=19\) replay that produces the second
archived x3-descent certificate.  The \(p=17\) and \(p=19\) x3 runs report
`PASS` after 1,559 and 1,306 residual triples, respectively.  The remaining
programs either emit exact rational certificates or complete all embedded
assertions.

These programs audit finite encoded identities and sampled boxes.  They do
not prove an asymptotic estimate, establish closure of an open-ended
majorant calculus, or replace the symbolic arguments in the paper.

Integrity metadata:

- `result_bundle/artifacts/artifact_hashes.json` records hashes maintained by
  the AMRA evidence bundle.
- `SHA256SUMS` records every paper-local bundle file plus this README.
- `erdos148_computational_support.v1.zip` is the submission-ready copy of the
  complete supplement.
