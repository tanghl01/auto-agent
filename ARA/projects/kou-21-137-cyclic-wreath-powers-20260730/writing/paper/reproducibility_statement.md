# Reproducibility statement

The manuscript separates natural-language theorems from
computer-assisted classification theorems.

The complete computational supplement contains:

- the full 15,789,051-byte compressed Cayley-table stream for all 2669
  SmallGroups coordinates in the declared scope;
- the detailed 946,412-byte fail-closed classification certificate,
  regenerated after adding exact-coordinate and duplicate-envelope checks;
- the deterministic, predicate-free GAP exporter;
- the Python/NumPy table verifier;
- the native GAP predicate cross-check and transcript;
- the common-quotient and parameter-orbit structural verifiers and their
  complete terminal transcripts;
- a pinned NumPy replay requirement and path-parameterized GAP invocation;
- exact commands, expected terminal records, byte sizes, and SHA-256
  values in `supplement_manifest.md`.

The minimum-order scan used GAP 4.12.1, SmallGrp 1.5.3, and NumPy 2.3.5.
The certificate is emitted only after complete catalogue traversal, all
table integrity and associativity checks, and agreement of the two
predicate implementations.

The two implementations share the GAP SmallGroups catalogue and initial
export environment.  They cross-check predicate, parser, and transport
logic; they are not independent catalogue replications.  The structural
scripts add relation-level and presentation-level checks but are also
GAP-based.

Claim-evidence status: supported by natural-language proof or declared
computer-assisted evidence, as applicable.

Formal-verification status: not proof-assistant verified.
Accordingly, the generated file `formal_proof_support_manifest.json` is a
computational evidence index retained under the ARA schema filename for
pipeline compatibility.  It has no target theorem declarations; its six
`allowed_claims` records are the operative evidence map.

External-replication status: not externally replicated.

Archive status: publicly archived as the immutable Zenodo version 1.0.0
identified by Version DOI `10.5281/zenodo.21700749`.  The deposited ZIP has
SHA-256
`26c2225a296d4b6dfdbcb6b05478795c8b7c7d3030711e025f52c02953800974`,
which matches the paper-local release package and its checksum manifest.
