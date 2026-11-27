import MathProject.ErdosProblem866K7Layered
import MathProject.ErdosProblem866K7UpperAsymptotic

open scoped Classical

namespace MathProject

/-! # Fully verified `k = 7` frontier

This module packages the new lower and upper developments in one theorem.  It
does not claim matching exponents or a solution of the original problem.
-/

/-- The strongest end-to-end `k = 7` interval currently checked in this
workspace. -/
theorem erdos866_k7_verified_frontier
    (N : ℕ) (hN : 1 ≤ N) :
    (N : ℝ) ^ (5 / 9 : ℝ) < 288 * (gFun 7 N : ℝ) ∧
      (gFun 7 N : ℝ) <
        (k7UpperScale + 2) * (N : ℝ) ^ (7 / 8 : ℝ) := by
  exact ⟨gFun_seven_lower_all_ambient_real_rpow_five_ninths N hN,
    erdos866_k7_upper_seven_eighths N hN⟩

end MathProject
