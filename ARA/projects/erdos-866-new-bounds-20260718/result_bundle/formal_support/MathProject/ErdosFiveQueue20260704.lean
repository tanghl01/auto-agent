import MathProject.GeneratedClaims
import MathProject.ErdosFiveQueue20260703

syntax (name := asciiExists) "exists " ident " : " term ", " term:max : term
macro_rules (kind := asciiExists)
  | `(exists $x:ident : $t:term, $p:term) => `(Exists (fun $x : $t => $p))

namespace MathProject

/- 2026-07-04 continuation file.  The verified finite CES development now
   proves the even-count source contract and composes it with the downstream
   final-window and threshold glue. -/

private lemma local_sqrt_nonneg_for_queue_20260704 (x : ℝ) : 0 ≤ Real.sqrt x := by
  exact Real.sqrt_nonneg x

/-- The verified large-even and sparse-central-even branches assemble into
the unconditional CES75 even-count dichotomy source contract. -/
theorem CES75EvenCountDichotomySourceExistsFact :
    CES75EvenCountDichotomySourceExistsStatement := by
  rcases ces75_large_even_count_hasPairwiseSums with ⟨Nlarge, hlarge⟩
  rcases ces75_sparse_central_even_hasPairwiseSums with ⟨Touter, hsparse⟩
  refine ⟨25, max Nlarge (Touter * Touter), by norm_num, ?_⟩
  intro A Ecent n m t hn hA hcard ht hEcent hm
  have hnlarge : Nlarge ≤ n :=
    (Nat.le_max_left Nlarge (Touter * Touter)).trans hn
  have hTn : Touter * Touter ≤ n :=
    (Nat.le_max_right Nlarge (Touter * Touter)).trans hn
  have hTnR : (Touter : ℝ) ^ 2 ≤ (n : ℝ) := by
    have hTnRmul : (Touter : ℝ) * (Touter : ℝ) ≤ (n : ℝ) := by
      exact_mod_cast hTn
    simpa [pow_two] using hTnRmul
  have hTsqrt : (Touter : ℝ) ≤ Real.sqrt (n : ℝ) :=
    Real.le_sqrt_of_sq_le hTnR
  have hmt : m ≤ t := ces75_even_count_ge_excess A n m t hA hcard ht
  have hTt : Touter ≤ t := by
    have hTltmR : (Touter : ℝ) < (m : ℝ) := by
      nlinarith [local_sqrt_nonneg_for_queue_20260704 (n : ℝ)]
    have hTltm : Touter < m := by exact_mod_cast hTltmR
    exact (Nat.le_of_lt hTltm).trans hmt
  by_cases htlarge : (n : ℝ) / 100 ≤ (t : ℝ)
  · exact Or.inl (hlarge A n t hnlarge hA ht htlarge)
  · have htn : (t : ℝ) < (n : ℝ) / 100 := lt_of_not_ge htlarge
    by_cases htcentral : t ≤ 2 * Ecent.card
    · refine Or.inr ⟨htn, htcentral, ?_⟩
      have hmtR : (m : ℝ) ≤ (t : ℝ) := by exact_mod_cast hmt
      have htcentralR : (t : ℝ) ≤ 2 * (Ecent.card : ℝ) := by
        exact_mod_cast htcentral
      nlinarith [local_sqrt_nonneg_for_queue_20260704 (n : ℝ)]
    · exact Or.inl
        (hsparse A Ecent n t hTt hA ht hEcent (Nat.lt_of_not_ge htcentral))

/-- Local downstream wrapper for the accepted CES75 `k = 5` source contract.
The source theorem remains an explicit hypothesis; this theorem only feeds the
contract into the even-count dichotomy after replacing a stronger coefficient
`K` by the CES75 coefficient `cCES`. -/
theorem CES75K5CertificateFeedsEvenCountDichotomyWrapper
    (K cCES : ℝ) (Nces : ℕ)
    (hsrc :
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
            12 * Real.sqrt (n : ℝ) < (Ecent.card : ℝ)))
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
      (mul_le_mul_of_nonneg_right hKge
        (local_sqrt_nonneg_for_queue_20260704 (n : ℝ))) hm
  exact hsrc A Ecent n m t hn hA hcard ht hEcent hthreshold

/-- Source-facing certificate for the final CES75 Theorem 4 window step, at
the boundary needed by the local Lean chain.  It supplies an accepted
even-count dichotomy source contract and states that the residual central-even
case produced by that dichotomy yields six integer witnesses. -/
def CES75Theorem4FinalWindowParagraphTranscriptionSourceCertificate : Prop :=
  ∃ (K cCES : ℝ) (Nces : ℕ),
    0 < K ∧ 24 < cCES ∧ cCES ≤ K ∧
      (∀ (A Ecent : Finset ℤ) (n m t : ℕ),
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
            12 * Real.sqrt (n : ℝ) < (Ecent.card : ℝ))) ∧
      (∀ (A Ecent : Finset ℤ) (n m t : ℕ),
        Nces ≤ n →
        A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
        A.card = n + m →
        t = (A.filter fun x => Even x).card →
        Ecent =
          A.filter (fun x =>
            Even x ∧ 40 * (t : ℤ) ≤ x ∧
              x ≤ 2 * (n : ℤ) - 40 * (t : ℤ)) →
        ((t : ℝ) < (n : ℝ) / 100 ∧
          t ≤ 2 * Ecent.card ∧
          12 * Real.sqrt (n : ℝ) < (Ecent.card : ℝ)) →
        HasPairwiseSums A 6)

/-- Assemble the final-window certificate from the explicit CES75 dichotomy
source contract and the verified local residual closure. -/
theorem CES75EvenCountDichotomySourceImpliesFinalWindowCertificate
    (cCES : Real) (Nsource : Nat)
    (hsrc : CES75EvenCountDichotomySource cCES Nsource)
    (hcCES : 24 < cCES) :
    CES75Theorem4FinalWindowParagraphTranscriptionSourceCertificate := by
  rcases CES75FinalWindowResidualCentralEvenSourceClosure with
    ⟨Nresidual, hresidual⟩
  refine ⟨cCES, cCES, max Nsource Nresidual, ?_, hcCES, le_rfl, ?_, ?_⟩
  · linarith
  · intro A Ecent n m t hn hA hcard ht hEcent hm
    exact hsrc A Ecent n m t
      (le_trans (Nat.le_max_left Nsource Nresidual) hn)
      hA hcard ht hEcent hm
  · intro A Ecent n m t hn hA hcard ht hEcent hcentral
    exact hresidual A Ecent n m t
      (le_trans (Nat.le_max_right Nsource Nresidual) hn)
      hA hcard ht hEcent hcentral

/-- Local chain from the accepted final-window source certificate and the
previously verified `k = 5` dichotomy wrapper to the source statement used by
the `gFun 6` bridge. -/
theorem CES75K5DichotomyToIntegerSixWitnessUpperSourceChain
    (hfinal : CES75Theorem4FinalWindowParagraphTranscriptionSourceCertificate)
    (hwrap :
      ∀ (K cCES : ℝ) (Nces : ℕ)
        (_hsrc :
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
                12 * Real.sqrt (n : ℝ) < (Ecent.card : ℝ)))
        (_hcCESlarge : 24 < cCES) (_hKge : cCES ≤ K)
        (A Ecent : Finset ℤ) (n m t : ℕ),
        Nces ≤ n →
        A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
        A.card = n + m →
        t = (A.filter fun x => Even x).card →
        Ecent =
          A.filter (fun x =>
            Even x ∧ 40 * (t : ℤ) ≤ x ∧
              x ≤ 2 * (n : ℤ) - 40 * (t : ℤ)) →
        K * Real.sqrt (n : ℝ) < (m : ℝ) →
        HasPairwiseSums A 6 ∨
          ((t : ℝ) < (n : ℝ) / 100 ∧
            t ≤ 2 * Ecent.card ∧
            12 * Real.sqrt (n : ℝ) < (Ecent.card : ℝ))) :
    CES75Theorem4IntegerSixWitnessUpperSourceStatement := by
  rcases hfinal with ⟨K, cCES, Nces, hKpos, hcCESlarge, hKge, hsrc, hclose⟩
  refine ⟨K, hKpos, Nces, ?_⟩
  intro n hn m hm A hA hcard
  let t : ℕ := (A.filter fun x => Even x).card
  let Ecent : Finset ℤ :=
    A.filter (fun x =>
      Even x ∧ 40 * (t : ℤ) ≤ x ∧
        x ≤ 2 * (n : ℤ) - 40 * (t : ℤ))
  have ht : t = (A.filter fun x => Even x).card := rfl
  have hEcent :
      Ecent =
        A.filter (fun x =>
          Even x ∧ 40 * (t : ℤ) ≤ x ∧
            x ≤ 2 * (n : ℤ) - 40 * (t : ℤ)) := rfl
  have hdich :
      HasPairwiseSums A 6 ∨
        ((t : ℝ) < (n : ℝ) / 100 ∧
          t ≤ 2 * Ecent.card ∧
          12 * Real.sqrt (n : ℝ) < (Ecent.card : ℝ)) :=
    hwrap K cCES Nces hsrc hcCESlarge hKge A Ecent n m t
      hn hA hcard ht hEcent hm
  exact hdich.elim id (hclose A Ecent n m t hn hA hcard ht hEcent)

/-- Unconditional CES75 Theorem 4 integer source fact, obtained by composing
the verified even-count source dichotomy with the final-window closure and the
local threshold wrapper. -/
theorem CES75Theorem4IntegerSixWitnessUpperSourceFact :
    CES75Theorem4IntegerSixWitnessUpperSourceStatement := by
  rcases CES75EvenCountDichotomySourceExistsFact with
    ⟨cCES, Nsource, hcCES, hsrc⟩
  exact CES75K5DichotomyToIntegerSixWitnessUpperSourceChain
    (CES75EvenCountDichotomySourceImpliesFinalWindowCertificate
      cCES Nsource hsrc hcCES)
    CES75K5CertificateFeedsEvenCountDichotomyWrapper

private lemma queue20260704_hasPairwiseSums_mono {A B : Finset ℤ} {k : ℕ}
    (hAB : A ⊆ B) (hA : HasPairwiseSums A k) : HasPairwiseSums B k := by
  rcases hA with ⟨b, hb_inj, hb_sum⟩
  exact ⟨b, hb_inj, fun i j hij => hAB (hb_sum i j hij)⟩

private lemma queue20260704_gFun_admissible_mono {k n m m' : ℕ}
    (hmm' : m ≤ m')
    (hm : ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
      n + m ≤ A.card → HasPairwiseSums A k) :
    ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
      n + m' ≤ A.card → HasPairwiseSums A k := by
  intro A hA hcard
  exact hm A hA (le_trans (Nat.add_le_add_left hmm' n) hcard)

private lemma queue20260704_gFun_admissible_nonempty (k n : ℕ) :
    {m : ℕ | ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
      n + m ≤ A.card → HasPairwiseSums A k}.Nonempty := by
  let I : Finset ℤ := Finset.Icc (1 : ℤ) (2 * (n : ℤ))
  refine ⟨I.card + 1, ?_⟩
  intro A hA hcard
  have hAle : A.card ≤ I.card := Finset.card_le_card hA
  have hgt : I.card < n + (I.card + 1) := by omega
  have : I.card < A.card := lt_of_lt_of_le hgt hcard
  exact False.elim ((not_lt_of_ge hAle) this)

private lemma queue20260704_gFun_admissible (k n : ℕ) :
    gFun k n ∈ {m : ℕ | ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
      n + m ≤ A.card → HasPairwiseSums A k} := by
  unfold gFun
  exact Nat.sInf_mem (queue20260704_gFun_admissible_nonempty k n)

private lemma queue20260704_one_le_local_sqrt_nat {n : ℕ} (hn : 1 ≤ n) :
    (1 : ℝ) ≤ Real.sqrt (n : ℝ) := by
  apply Real.le_sqrt_of_sq_le
  norm_num
  exact_mod_cast hn

private lemma queue20260704_ces75_source_implies_g6upper :
    CES75Theorem4IntegerSixWitnessUpperSourceStatement →
      ∃ C : ℝ, 0 < C ∧ ∃ N0 : ℕ, ∀ n : ℕ, N0 ≤ n →
        (gFun 6 n : ℝ) ≤ C * Real.sqrt (n : ℝ) := by
  rintro ⟨K, hK, N0, hsrc⟩
  refine ⟨K + 2, by linarith, max N0 1, ?_⟩
  intro n hn
  have hnN0 : N0 ≤ n := le_trans (Nat.le_max_left N0 1) hn
  have hn1 : 1 ≤ n := le_trans (Nat.le_max_right N0 1) hn
  let s : ℝ := Real.sqrt (n : ℝ)
  have hs1 : (1 : ℝ) ≤ s := queue20260704_one_le_local_sqrt_nat hn1
  let M : ℕ := Nat.ceil (K * s + 1)
  have hM_adm :
      M ∈ {m : ℕ | ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
        n + m ≤ A.card → HasPairwiseSums A 6} := by
    intro A hA hcard
    obtain ⟨B, hBA, hBcard⟩ := Finset.exists_subset_card_eq hcard
    have hKltM : K * s < (M : ℝ) := by
      have hceil : K * s + 1 ≤ (M : ℝ) := Nat.le_ceil (K * s + 1)
      linarith
    have hBsrc : HasPairwiseSums B 6 := by
      exact hsrc n hnN0 M hKltM B (fun x hx => hA (hBA hx)) hBcard
    exact queue20260704_hasPairwiseSums_mono hBA hBsrc
  have hg_le_M_nat : gFun 6 n ≤ M := by
    unfold gFun
    exact Nat.sInf_le hM_adm
  have hM_le : (M : ℝ) ≤ (K + 2) * s := by
    have hnonneg : 0 ≤ K * s + 1 := by nlinarith [hK, hs1]
    have hceil_lt : (M : ℝ) < K * s + 1 + 1 := Nat.ceil_lt_add_one hnonneg
    have htarget : K * s + 2 ≤ (K + 2) * s := by nlinarith [hs1]
    linarith
  exact le_trans (by exact_mod_cast hg_le_M_nat) hM_le

/-- Final local composition from the accepted CES75 final-window source
certificate to the `gFun 6` square-root upper bound. -/
theorem CES75FinalWindowSourceImpliesG6UpperSqrtBound
    (hfinal : CES75Theorem4FinalWindowParagraphTranscriptionSourceCertificate) :
    ∃ C : ℝ, 0 < C ∧ ∃ N0 : ℕ, ∀ n : ℕ, N0 ≤ n →
      (gFun 6 n : ℝ) ≤ C * Real.sqrt (n : ℝ) := by
  exact queue20260704_ces75_source_implies_g6upper
    (CES75K5DichotomyToIntegerSixWitnessUpperSourceChain hfinal
      CES75K5CertificateFeedsEvenCountDichotomyWrapper)

/-- Promoted lower-case handle for the source-facing final-window bridge. -/
theorem ces75_theorem4_integer_six_witness_upper_source_iff_g6upper_sqrt_bound
    (hfinal : CES75Theorem4FinalWindowParagraphTranscriptionSourceCertificate) :
    exists C : Real, 0 < C and exists N0 : Nat, forall n : Nat, N0 <= n ->
      (gFun 6 n : Real) <= C * Real.sqrt (n : Real) := by
  exact CES75FinalWindowSourceImpliesG6UpperSqrtBound hfinal

/-- Local equivalence between the integer six-witness source statement and
the square-root upper bound for `gFun 6`. -/
theorem CES75IntegerSixWitnessUpperSourceIffG6UpperSqrtBound :
    CES75Theorem4IntegerSixWitnessUpperSourceStatement ↔
      ∃ C : ℝ, 0 < C ∧ ∃ N0 : ℕ, ∀ n : ℕ, N0 ≤ n →
        (gFun 6 n : ℝ) ≤ C * Real.sqrt (n : ℝ) := by
  constructor
  · exact queue20260704_ces75_source_implies_g6upper
  · rintro ⟨C, hC, N0, hgupper⟩
    refine ⟨C + 1, by linarith, max N0 1, ?_⟩
    intro n hn m hm A hA hcard
    have hnN0 : N0 ≤ n := le_trans (Nat.le_max_left N0 1) hn
    have hn1 : 1 ≤ n := le_trans (Nat.le_max_right N0 1) hn
    let s : ℝ := Real.sqrt (n : ℝ)
    have hs1 : (1 : ℝ) ≤ s := queue20260704_one_le_local_sqrt_nat hn1
    have hg_lt_m : (gFun 6 n : ℝ) < (m : ℝ) := by
      have hg_le_Cs : (gFun 6 n : ℝ) ≤ C * s := hgupper n hnN0
      have hCs_le : C * s ≤ (C + 1) * s := by nlinarith [hs1]
      exact lt_of_le_of_lt (le_trans hg_le_Cs hCs_le) hm
    have hg_le_m : gFun 6 n ≤ m := by
      exact le_of_lt (Nat.cast_lt.mp hg_lt_m)
    have hm_adm :
        ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
          n + m ≤ A.card → HasPairwiseSums A 6 :=
      queue20260704_gFun_admissible_mono hg_le_m
        (queue20260704_gFun_admissible 6 n)
    exact hm_adm A hA (le_of_eq (Eq.symm hcard))

end MathProject
