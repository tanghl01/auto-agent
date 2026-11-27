# WOWII induced-bipartite support package

This Lean package supports the combined manuscript on two Written on the Wall II
lower bounds for largest induced bipartite subgraphs.

It contains:

- `WowiiConjecture13`: a diameter plus local-neighborhood independence bound.
- `WowiiConjecture17`: an independence number plus one-third diameter bound.

Build the package with:

```bash
lake build
```

The root import is `AmraLibrary`.

Run the declaration-signature and axiom audit with:

```bash
lake env lean AxiomAudit.lean
```

The complete recorded output is
`DECLARATION_AND_AXIOM_AUDIT.txt`.  All eight declarations cited by the
manuscript depend only on `propext`, `Classical.choice`, and `Quot.sound`.
The independent clean-extraction check is recorded in
`CLEAN_BUILD_RESULT.md`.
