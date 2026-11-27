import MathProject.Basic
import MathProject.ErdosProblem866Core

namespace MathProject

/-- Source-facing CES75 Theorem 4 upper statement for the integer six-witness
route.  This is the local proposition that the CES75 source assembly is meant
to prove before it is bridged to the `gFun 6` square-root upper bound. -/
def CES75Theorem4IntegerSixWitnessUpperSourceStatement : Prop :=
  ∃ K : ℝ, 0 < K ∧ ∃ N0 : ℕ, ∀ n : ℕ, N0 ≤ n →
    ∀ m : ℕ, K * Real.sqrt (n : ℝ) < (m : ℝ) →
      ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
        A.card = n + m → HasPairwiseSums A 6

end MathProject
