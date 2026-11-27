import MathProject.GeneratedClaims

open Finset
open scoped Classical

private lemma hasPairwiseSums_mono {A B : Finset ℤ} {k : ℕ}
    (hAB : A ⊆ B) (hA : HasPairwiseSums A k) : HasPairwiseSums B k := by
  rcases hA with ⟨b, hb_inj, hb_sum⟩
  exact ⟨b, hb_inj, fun i j hij => hAB (hb_sum i j hij)⟩

private lemma gFun_admissible_mono {k n m m' : ℕ}
    (hmm' : m ≤ m')
    (hm : ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
      n + m ≤ A.card → HasPairwiseSums A k) :
    ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
      n + m' ≤ A.card → HasPairwiseSums A k := by
  intro A hA hcard
  exact hm A hA (le_trans (Nat.add_le_add_left hmm' n) hcard)

private lemma gFun_admissible_nonempty (k n : ℕ) :
    {m : ℕ | ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
      n + m ≤ A.card → HasPairwiseSums A k}.Nonempty := by
  let I : Finset ℤ := Finset.Icc (1 : ℤ) (2 * (n : ℤ))
  refine ⟨I.card + 1, ?_⟩
  intro A hA hcard
  have hAle : A.card ≤ I.card := Finset.card_le_card hA
  have hgt : I.card < n + (I.card + 1) := by omega
  have : I.card < A.card := lt_of_lt_of_le hgt hcard
  exact False.elim ((not_lt_of_ge hAle) this)

private lemma gFun_admissible (k n : ℕ) :
    gFun k n ∈ {m : ℕ | ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
      n + m ≤ A.card → HasPairwiseSums A k} := by
  unfold gFun
  exact Nat.sInf_mem (gFun_admissible_nonempty k n)

private lemma one_le_local_sqrt_nat {n : ℕ} (hn : 1 ≤ n) :
    (1 : ℝ) ≤ Real.sqrt (n : ℝ) := by
  apply Real.le_sqrt_of_sq_le
  norm_num
  exact_mod_cast hn

private lemma ces75_source_implies_g6upper :
    MathProject.CES75Theorem4IntegerSixWitnessUpperSourceStatement →
      ∃ C : ℝ, 0 < C ∧ ∃ N0 : ℕ, ∀ n : ℕ, N0 ≤ n →
        (gFun 6 n : ℝ) ≤ C * Real.sqrt (n : ℝ) := by
  rintro ⟨K, hK, N0, hsrc⟩
  refine ⟨K + 2, by linarith, max N0 1, ?_⟩
  intro n hn
  have hnN0 : N0 ≤ n := le_trans (Nat.le_max_left N0 1) hn
  have hn1 : 1 ≤ n := le_trans (Nat.le_max_right N0 1) hn
  let s : ℝ := Real.sqrt (n : ℝ)
  have hs1 : (1 : ℝ) ≤ s := one_le_local_sqrt_nat hn1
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
    exact hasPairwiseSums_mono hBA hBsrc
  have hg_le_M_nat : gFun 6 n ≤ M := by
    unfold gFun
    exact Nat.sInf_le hM_adm
  have hM_le : (M : ℝ) ≤ (K + 2) * s := by
    have hnonneg : 0 ≤ K * s + 1 := by nlinarith [hK, hs1]
    have hceil_lt : (M : ℝ) < K * s + 1 + 1 := Nat.ceil_lt_add_one hnonneg
    have htarget : K * s + 2 ≤ (K + 2) * s := by nlinarith [hs1]
    linarith
  exact le_trans (by exact_mod_cast hg_le_M_nat) hM_le

theorem ces75_theorem4_integer_six_witness_upper_source_iff_g6upper_sqrt_bound :
    MathProject.CES75Theorem4IntegerSixWitnessUpperSourceStatement ↔
      ∃ C : ℝ, 0 < C ∧ ∃ N0 : ℕ, ∀ n : ℕ, N0 ≤ n →
        (gFun 6 n : ℝ) ≤ C * Real.sqrt (n : ℝ) := by
  constructor
  · exact ces75_source_implies_g6upper
  · rintro ⟨C, hC, N0, hgupper⟩
    refine ⟨C + 1, by linarith, max N0 1, ?_⟩
    intro n hn m hm A hA hcard
    have hnN0 : N0 ≤ n := le_trans (Nat.le_max_left N0 1) hn
    have hn1 : 1 ≤ n := le_trans (Nat.le_max_right N0 1) hn
    let s : ℝ := Real.sqrt (n : ℝ)
    have hs1 : (1 : ℝ) ≤ s := one_le_local_sqrt_nat hn1
    have hg_lt_m : (gFun 6 n : ℝ) < (m : ℝ) := by
      have hg_le_Cs : (gFun 6 n : ℝ) ≤ C * s := hgupper n hnN0
      have hCs_le : C * s ≤ (C + 1) * s := by nlinarith [hs1]
      exact lt_of_le_of_lt (le_trans hg_le_Cs hCs_le) hm
    have hg_le_m : gFun 6 n ≤ m := by
      exact le_of_lt (Nat.cast_lt.mp hg_lt_m)
    have hm_adm :
        ∀ A : Finset ℤ, A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
          n + m ≤ A.card → HasPairwiseSums A 6 :=
      gFun_admissible_mono hg_le_m (gFun_admissible 6 n)
    exact hm_adm A hA (le_of_eq (Eq.symm hcard))
