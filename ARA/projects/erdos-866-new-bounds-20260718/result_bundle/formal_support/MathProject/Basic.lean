namespace MathProject

def projectName : String := "erdos-866-ai-continuation-20260505"

def targetStatement : String :=
  "For fixed k ≥ 3, estimate the least g_k(N) such that every A ⊆ {1,…,2N} with |A| ≥ N + g_k(N) contains all pairwise sums of k distinct integers."

theorem sanity_check : 1 + 1 = (2 : Nat) := by
  decide

end MathProject
