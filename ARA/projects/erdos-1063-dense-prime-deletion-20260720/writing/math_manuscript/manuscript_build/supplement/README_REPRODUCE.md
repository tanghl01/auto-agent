# Erdős Problem 1063 computational supplement

The directory `result_bundle/` is a byte-for-byte paper-local copy of the
AMRA evidence bundle used by the manuscript.  All Python programs use only
the standard library.  They were replayed with Python 3.12.3.

From this `supplement/` directory, run:

```bash
cd result_bundle
python3 artifacts/round7_check_quadratic_over_log.py
python3 artifacts/verify_band_constants.py
python3 artifacts/qa_verify_round5.py
python3 artifacts/verify_asymptotic_constants.py
python3 artifacts/audit_bonferroni_and_padic_deletion.py
python3 artifacts/check_generalized_deletion.py
```

The first program reports `status=PASS` after 838,101 exact cell
configurations.  Each JSON-producing checker reports `PASS` or satisfies all
embedded assertions.  The corresponding archived outputs and certificates
are in `result_bundle/artifacts/`.

These programs are finite exact-arithmetic audits and falsifiers.  They do
not prove the asymptotic prime theorem or the manuscript's infinite
quantifiers; those remain symbolic arguments in the paper.

Integrity metadata:

- `result_bundle/artifacts/artifact_hashes.json` records hashes maintained by
  the AMRA evidence bundle.
- `SHA256SUMS` records every paper-local bundle file plus this README.
- `erdos1063_computational_support.v1.zip` is the submission-ready copy of
  the complete supplement.
