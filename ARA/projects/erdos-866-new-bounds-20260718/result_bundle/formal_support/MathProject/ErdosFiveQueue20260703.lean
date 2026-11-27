import MathProject.GeneratedClaims

namespace MathProject

/- Queued promotion file for Erdos #866.  Prove only local wrappers/glue here;
   CES75 source dichotomies must remain explicit assumptions/contracts unless
   the source theorem itself is being formalized. -/

/- Source provenance for the contract below is the supplied proof-lab record:
   CES75 PDF https://users.renyi.hu/~p_erdos/1975-39.pdf,
   Erdős Problem #866 https://www.erdosproblems.com/866, and
   van Doorn arXiv page https://arxiv.org/abs/2605.00040. -/

/-- Source-facing CES75 even-count dichotomy contract used by the `gFun 6`
route.  The first alternative is the direct six-witness conclusion; the second
is the residual central-even supply used by the later counting wrapper. -/
def CES75EvenCountDichotomySource (cCES : ℝ) (Nces : ℕ) : Prop :=
  ∀ (A Ecent : Finset ℤ) (n m t : ℕ),
    Nces ≤ n →
    A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
    A.card = n + m →
    t = (A.filter fun x => Even x).card →
    Ecent =
      A.filter (fun x =>
        Even x ∧ 40 * (t : ℤ) ≤ x ∧
          x ≤ 2 * (n : ℤ) - 40 * (t : ℤ)) →
    cCES * Real.sqrt (n : ℝ) < (m : ℝ) →
    HasPairwiseSums A 6 ∨
      ((t : ℝ) < (n : ℝ) / 100 ∧
        t ≤ 2 * Ecent.card ∧
        12 * Real.sqrt (n : ℝ) < (Ecent.card : ℝ))

/-- The exact source proposition selected by the supervisor for this round. -/
def CES75EvenCountDichotomySourceExistsStatement : Prop :=
  ∃ cCES Nces, 24 < cCES ∧ CES75EvenCountDichotomySource cCES Nces

/-- Named source obligation selected by the supervisor.  This is intentionally
only a proposition-valued contract: proving it requires the external CES75
source theorem, so this file does not assert it as a fact. -/
def ces75_even_count_dichotomy_source_exists : Prop :=
  CES75EvenCountDichotomySourceExistsStatement

private lemma local_sqrt_nonneg (x : ℝ) : 0 ≤ Real.sqrt x := by
  exact Real.sqrt_nonneg x

/-- Local wrapper from an explicitly assumed CES75 even-count source contract
to the case-reduction conclusion used downstream.  This does not assert the
external CES75 source theorem; it only transports the threshold from a larger
coefficient `K` to the source coefficient `cCES`. -/
theorem ces75_theorem4_even_count_case_reduction_from_source
    (K cCES : ℝ) (Nces : ℕ)
    (hsrc : CES75EvenCountDichotomySource cCES Nces)
    (_hcCESlarge : 24 < cCES) (hKge : cCES ≤ K)
    (A Ecent : Finset ℤ) (n m t : ℕ)
    (hn : Nces ≤ n)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)))
    (hcard : A.card = n + m)
    (ht : t = (A.filter fun x => Even x).card)
    (hEcent :
      Ecent =
        A.filter (fun x =>
          Even x ∧ 40 * (t : ℤ) ≤ x ∧
            x ≤ 2 * (n : ℤ) - 40 * (t : ℤ)))
    (hm : K * Real.sqrt (n : ℝ) < (m : ℝ)) :
    HasPairwiseSums A 6 ∨
      ((t : ℝ) < (n : ℝ) / 100 ∧
        t ≤ 2 * Ecent.card ∧
        12 * Real.sqrt (n : ℝ) < (Ecent.card : ℝ)) := by
  have hthreshold : cCES * Real.sqrt (n : ℝ) < (m : ℝ) := by
    exact lt_of_le_of_lt
      (mul_le_mul_of_nonneg_right hKge (local_sqrt_nonneg (n : ℝ))) hm
  exact hsrc A Ecent n m t hn hA hcard ht hEcent hthreshold

end MathProject
