# An Elementary Optimal Local-Girth Bound for Induced Trees

This directory contains the Lean support package for the manuscript named
above.  It is designed to be reproducible from the files in this public
repository, without local build caches.

Public repository commit:
<https://github.com/chainstart/formal_proof/tree/0392cb2f2cb270e025aebf2c3a246b159117775d/local_girth_induced_tree_bound>

## Main Lean Artifacts

Target source file:

```text
FormalConjectures/WrittenOnTheWallII/LocalGirthInducedTreeBound.lean
```

Target module:

```text
FormalConjectures.WrittenOnTheWallII.LocalGirthInducedTreeBound
```

Verified declarations:

- `WrittenOnTheWallII.LocalGirthInducedTreeBound.local_girth_induced_tree_bound`
- `WrittenOnTheWallII.LocalGirthInducedTreeBound.conjecture140_from_local_girth_strong`
- `WrittenOnTheWallII.LocalGirthInducedTreeBound.conjecture141_from_local_girth_strong`

Local verification status recorded by the packaging pipeline:
`verified`.

The target source SHA-256 is
`9cca441b163868a8b7c3e032ec87fb573b3eecd450c317f5485e18974cc0cccf`.
The paper-local source was built from a clean extraction, and
`AxiomAudit.lean` reports only `propext`, `Classical.choice`, and
`Quot.sound` for all three declarations. See `CLEAN_BUILD_RESULT.md` and
`DECLARATION_AND_AXIOM_AUDIT.txt`.

See `DEPENDENCIES_AND_REPRODUCTION.md` for setup and build commands.
