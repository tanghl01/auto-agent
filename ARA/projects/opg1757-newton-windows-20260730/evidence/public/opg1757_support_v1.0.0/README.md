# Supporting evidence for endpoint Newton positivity

Version 1.0.0 — 30 July 2026

This record supports the manuscript *Endpoint Newton Positivity in the
First Rayleigh Layer of Complete-Split Forests*. It contains the
author-owned proof sources, exact verification programs, independent
reconstructions, machine-readable certificates, and regression tests used for
the manuscript.

## Scientific scope

The manuscript studies one coefficient family obtained from the
disjoint-core-edge orbit of the two-orbit weighted complete-split graph
\(K_s\vee\overline{K_v}\). It proves exact and asymptotic positivity results
near the two endpoints of the base-four Newton expansion of the first nonzero
spoke layer.

This record does **not** establish all Newton coefficients, the full
complete-split Rayleigh inequality, or negative association for uniform
forests on arbitrary finite graphs. OPG-1757 remains open.

## Contents

- `proof_sources/`: final theorem sources and independent audit reports
  selected for the manuscript.
- `code/q1_reduction/`: independent exact checks for the complete-split to
  complete-graph reduction and the base-four Newton expansion.
- `code/final_opg1757/`: curated exact verifiers, independent
  reconstructions, theorem-focused tests, and machine certificates for the
  bottom and top endpoint results.
- `environment/`: the Python runtime and pinned direct dependencies used for
  the deposited replay.
- `REPLAY.md`: short and complete replay instructions.
- `TEST_RESULTS.md`: exact results obtained from the curated pre-upload
  directory.
- `MANIFEST.sha256`: SHA-256 digest of every deposited file other than the
  manifest itself.

The theorem-to-artifact correspondence is summarized in `EVIDENCE_MAP.md`.

## Evidence boundary

The analytic theorems rest on the finite identities and explicit inequalities
in `proof_sources/`. Programs are used to reconstruct exact component
formulas, verify polynomial identities and finite residual cases, and audit
constants and boundary conventions. Passing tests are supporting evidence;
they are not a substitute for the infinite proofs.

The record deliberately excludes:

- third-party article PDFs;
- the manuscript and its internal review files;
- superseded exploratory and failed-attack notes;
- credentials and access tokens;
- private correspondence.

## Provenance

The scientific snapshot was curated from the AMRA OPG-1757 campaign at Git
commit `5a20dd69dba0e2a98083b41a7ee36bfc18dec0c2`. Packaging and manuscript
integration were performed in ARA at Git commit
`a927ec3a940a76c50e2344eb9c40ea2fac2a17f5`.

## Authors and affiliation

Zhipeng Chen, Jingyi Zhan, Qisheng Wang, Haolun Tang, and Yan Feng

AI Agent Lab, School of Artificial Intelligence and Data Science, Shanghai
DianJi University, Shanghai, China

Correspondence: chenzhipeng@sdju.edu.cn; 32118@sdju.edu.cn

## Funding

This work was supported by the National Natural Science Foundation of China
(Grant No. 62501380).

## License

This record is released under the Creative Commons Attribution 4.0
International license (CC BY 4.0). See `LICENSE.md`.

## Citation

The exact version used by the manuscript is identified by
<https://doi.org/10.5281/zenodo.21704611>. Use the creator list and title in
`CITATION.cff`.
