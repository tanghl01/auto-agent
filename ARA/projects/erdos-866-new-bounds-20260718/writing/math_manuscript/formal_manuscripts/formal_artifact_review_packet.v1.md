# Formal artifact review packet

This packet is included in the referee input so that the manuscript's Lean
claim can be assessed without relying on inaccessible local paths.  The
distributed archive is `erdos866_lean_support.v1.zip`.
Its SHA-256 digest is
`4113996a47b50905171fc0e48c60011b8fd502b8006d446596e29afe21e8338c`.

## Exact verification boundary

The paper claims machine checking only for the `O(N^(7/8))` upper bound.  The
stronger prose lower bound `N^(2/3) << g_7(N)` and the quadratic-graph barrier
are not formalized.  The terminal combined declaration contains the weaker
formal lower exponent `5/9`:

```lean
theorem MathProject.erdos866_k7_verified_frontier
    (N : Nat) (hN : 1 ≤ N) :
    (N : Real) ^ (5 / 9 : Real) < 288 * (gFun 7 N : Real) ∧
      (gFun 7 N : Real) <
        (k7UpperScale + 2) * (N : Real) ^ (7 / 8 : Real)
```

The upper theorem is independently exposed as:

```lean
theorem MathProject.erdos866_k7_upper_seven_eighths
    (N : Nat) (hN : 1 ≤ N) :
    (gFun 7 N : Real) <
      (k7UpperScale + 2) * (N : Real) ^ (7 / 8 : Real)
```

The formal proof includes the exact-cardinality reduction, positive
sparse-even-set recurrence, explicit majorants, central five-core extension,
tail split, missing-odd comparison, and final real-power asymptotics.

## Standalone contents

The archive contains 8,041 lines of Lean source in the complete
`MathProject` tree, together with:

- `lean-toolchain`: Lean `v4.26.0`;
- `lakefile.lean`: the mathlib dependency declaration;
- `lake-manifest.json`: mathlib commit
  `2df2f0150c275ad53cb3c90f7c98ec15a56a1a67` and every transitive pin;
- `MathProject/ErdosProblem866K7AxiomAudit.lean`;
- `README.md`, `BUILD.md`, and `formal_build_report.json`.

The SHA-256 digest over all Lean source and dependency lockfiles is
`70d92d5083717c7302465e6bf3774dd2d51fb3237c038dc88470292051db2eaa`.

## Reproduction and observed result

The referee packet places the ZIP at
`erdos866_lean_support.v1.zip` in this directory.  From the extracted archive
root (the directory containing `lakefile.lean`):

```sh
lake build
lake env lean MathProject/ErdosProblem866K7AxiomAudit.lean
```

On 19 July 2026, the copied standalone tree completed `lake build` with exit
status 0 (`3087` Lake jobs).  The subsequent axiom audit also returned 0 and
printed, for each of the combined frontier theorem, the explicit upper
theorem, and its `IsBigO` packaging:

```text
[propext, Classical.choice, Quot.sound]
```

A word-boundary scan of every distributed `.lean` file found zero uses of
`sorry`, `admit`, user `axiom`, `opaque`, or `placeholder`.  Compiler linter
warnings about unused or unnecessary tactics do not affect theorem checking;
no build error or unsound user declaration was reported.

## File-to-claim map

- `ErdosProblem866Base.lean`: definitions, the CES recurrence, and explicit
  real-power majorants.
- `ErdosProblem866K7Upper.lean`: central extension and finite layer split.
- `ErdosProblem866K7UpperTail.lean`: finite tail regimes.
- `ErdosProblem866K7UpperAsymptotic.lean`: complete seven-eighths upper bound.
- `ErdosProblem866K7Layered.lean`: the weaker formal five-ninths lower bound.
- `ErdosProblem866K7Frontier.lean`: terminal conjunction and evidence boundary.

The artifact therefore supports the manuscript's formalization statement,
but it is not evidence for the prose-only two-thirds lower construction or
the quadratic barrier.

## Definition correspondence

- `[1,2N]` is `Finset.Icc (1 : Int) (2 * (N : Int))`.
- Distinct witnesses are an injective function `Fin k -> Int`.
- `HasPairwiseSums A k` requires `b i + b j ∈ A` for every `i < j`.
- `gFun k N` is the natural-number infimum of the same universal
  interval/cardinality property used to define `g_k(N)` in the paper.
- `k7_of_card_ge_upper_excess` performs the manuscript's reduction from a
  set above the threshold to a subset of exact threshold cardinality.
