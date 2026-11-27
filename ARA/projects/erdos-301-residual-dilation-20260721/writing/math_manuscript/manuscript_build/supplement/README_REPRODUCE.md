# Erdős Problem 301 computational supplement

The directory `result_bundle/` is a byte-for-byte paper-local copy of the
AMRA evidence bundle used to prepare the manuscript.  All three verification
programs use only the Python standard library.  They were replayed with
Python 3.12.3.

From this `supplement/` directory, run:

```bash
cd result_bundle
python3 artifacts/verify_joint_residual_certificate.py > /tmp/erdos301_joint_residual_certificate.json
cmp /tmp/erdos301_joint_residual_certificate.json artifacts/joint_residual_certificate.json
python3 artifacts/verify_fractional_dual.py > /tmp/erdos301_fractional_dual.json
python3 artifacts/verify_720.py
```

The joint verifier checks the 29-edge finite certificate, the countable
residual-dilation constants, and the exhaustive 63-vertex binary macro-box
search.  `cmp` confirms that its fresh output is exactly the archived
certificate.  The fractional-dual verifier completes all embedded
exact-arithmetic assertions.  The 720 verifier ends with
`weighted_sum=139/240`, `dilation_density=120/403`,
`forced_omission_density=139/806`, and `upper_bound=667/806`.

These programs audit finite certificates and exact constants.  They do not
replace the manuscript's symbolic arguments for asymptotic statements or
infinite quantifiers, and no Lean formalization is claimed for this paper.

Integrity metadata:

- `result_bundle/artifacts/artifact_hashes.json` records the final round-five
  hashes maintained by the AMRA evidence bundle.
- `SHA256SUMS` records every paper-local bundle file, this README, the
  external supplement manifest, and the submission archive.
- `erdos301_computational_support.v1.zip` is the submission-ready copy of
  this README and the complete evidence bundle.
