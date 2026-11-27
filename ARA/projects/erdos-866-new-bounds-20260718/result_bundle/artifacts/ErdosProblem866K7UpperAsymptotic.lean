import MathProject.ErdosProblem866K7UpperTail

open Finset Filter Topology
open scoped Classical

set_option autoImplicit false
set_option maxHeartbeats 1000000

namespace MathProject

/-!
# Analytic bookkeeping for the improved `k = 7` upper route

This file isolates the real-power comparisons used after the finite
central/tail dichotomy in `ErdosProblem866K7Upper`.
-/

/-- The five-core CES majorant at ambient scale `2x` has exponent `7/8`.
The constant `34` is deliberately elementary. -/
theorem boundPos_n_two_two_mul_le_rpow_seven_eighths
    (x : ℝ) (hx : 1 ≤ x) :
    boundPos_n 2 (2 * x) ≤ 34 * x ^ (7 / 8 : ℝ) := by
  have hformula :
      boundPos_n 2 (2 * x) =
        (2 : ℝ) ^ (7 / 8 : ℝ) * (2 * x) ^ (7 / 8 : ℝ) +
          15 * (2 * x) ^ (13 / 16 : ℝ) := by
    norm_num [boundPos_n]
  have hx0 : (0 : ℝ) ≤ x := le_trans (by norm_num) hx
  have h2a : (2 : ℝ) ^ (7 / 8 : ℝ) ≤ 2 := by
    simpa using Real.rpow_le_rpow_of_exponent_le
      (by norm_num : (1 : ℝ) ≤ 2) (by norm_num : (7 / 8 : ℝ) ≤ 1)
  have h2b : (2 : ℝ) ^ (13 / 16 : ℝ) ≤ 2 := by
    simpa using Real.rpow_le_rpow_of_exponent_le
      (by norm_num : (1 : ℝ) ≤ 2) (by norm_num : (13 / 16 : ℝ) ≤ 1)
  have hxba : x ^ (13 / 16 : ℝ) ≤ x ^ (7 / 8 : ℝ) :=
    Real.rpow_le_rpow_of_exponent_le hx (by norm_num)
  have hmainCoef :
      (2 : ℝ) ^ (7 / 8 : ℝ) * (2 : ℝ) ^ (7 / 8 : ℝ) ≤ 4 := by
    nlinarith [Real.rpow_nonneg (by norm_num : (0 : ℝ) ≤ 2) (7 / 8 : ℝ)]
  have hmain :
      (2 : ℝ) ^ (7 / 8 : ℝ) *
          ((2 : ℝ) ^ (7 / 8 : ℝ) * x ^ (7 / 8 : ℝ)) ≤
        4 * x ^ (7 / 8 : ℝ) := by
    rw [← mul_assoc]
    exact mul_le_mul_of_nonneg_right hmainCoef (Real.rpow_nonneg hx0 _)
  have htailBase :
      (2 : ℝ) ^ (13 / 16 : ℝ) * x ^ (13 / 16 : ℝ) ≤
        2 * x ^ (7 / 8 : ℝ) := by
    exact mul_le_mul h2b hxba (Real.rpow_nonneg hx0 _) (by norm_num)
  rw [hformula, Real.mul_rpow (by norm_num) hx0,
    Real.mul_rpow (by norm_num) hx0]
  nlinarith

/-- Exact coefficient form of
`boundPos_n 4 (C*x) = O(x^(31/32))`, valid uniformly for `x ≥ 1`. -/
theorem boundPos_n_four_mul_le_rpow_thirty_one_thirty_seconds
    (C x : ℝ) (hC : 0 ≤ C) (hx : 1 ≤ x) :
    boundPos_n 4 (C * x) ≤
      ((2 : ℝ) ^ (31 / 32 : ℝ) * C ^ (31 / 32 : ℝ) +
        15 * C ^ (61 / 64 : ℝ)) * x ^ (31 / 32 : ℝ) := by
  have hformula :
      boundPos_n 4 (C * x) =
        (2 : ℝ) ^ (31 / 32 : ℝ) * (C * x) ^ (31 / 32 : ℝ) +
          15 * (C * x) ^ (61 / 64 : ℝ) := by
    norm_num [boundPos_n]
  have hx0 : (0 : ℝ) ≤ x := le_trans (by norm_num) hx
  have hxb : x ^ (61 / 64 : ℝ) ≤ x ^ (31 / 32 : ℝ) :=
    Real.rpow_le_rpow_of_exponent_le hx (by norm_num)
  have htail :
      15 * C ^ (61 / 64 : ℝ) * x ^ (61 / 64 : ℝ) ≤
        15 * C ^ (61 / 64 : ℝ) * x ^ (31 / 32 : ℝ) := by
    exact mul_le_mul_of_nonneg_left hxb
      (mul_nonneg (by norm_num) (Real.rpow_nonneg hC _))
  rw [hformula, Real.mul_rpow hC hx0, Real.mul_rpow hC hx0]
  nlinarith

/-- The uniform comparison behind the split `q+1 ≤ m` / `m < q+1`.
It is a weighted-geometric-mean bound with no loss in the constant. -/
theorem rpow_one_thirty_second_mul_rpow_thirty_one_thirty_seconds_le_add
    (m : ℝ) (q : ℕ) (hm : 1 ≤ m) :
    m ^ (1 / 32 : ℝ) * (((q + 1 : ℕ) : ℝ) ^ (31 / 32 : ℝ)) ≤
      m + (q : ℝ) := by
  let y : ℝ := ((q + 1 : ℕ) : ℝ)
  have hy : (1 : ℝ) ≤ y := by
    dsimp [y]
    exact_mod_cast (Nat.succ_le_succ (Nat.zero_le q))
  have hm0 : (0 : ℝ) < m := lt_of_lt_of_le zero_lt_one hm
  have hy0 : (0 : ℝ) < y := lt_of_lt_of_le zero_lt_one hy
  by_cases hym : y ≤ m
  · have hpow : y ^ (31 / 32 : ℝ) ≤ m ^ (31 / 32 : ℝ) :=
      Real.rpow_le_rpow hy0.le hym (by norm_num)
    calc
      m ^ (1 / 32 : ℝ) * (((q + 1 : ℕ) : ℝ) ^ (31 / 32 : ℝ)) =
          m ^ (1 / 32 : ℝ) * y ^ (31 / 32 : ℝ) := by rfl
      _ ≤ m ^ (1 / 32 : ℝ) * m ^ (31 / 32 : ℝ) :=
        mul_le_mul_of_nonneg_left hpow (Real.rpow_nonneg hm0.le _)
      _ = m := by
        rw [← Real.rpow_add hm0]
        norm_num
      _ ≤ m + (q : ℝ) := by
        have hq0 : (0 : ℝ) ≤ (q : ℝ) := by positivity
        linarith
  · have hmy : m ≤ y := le_of_not_ge hym
    have hpow : m ^ (1 / 32 : ℝ) ≤ y ^ (1 / 32 : ℝ) :=
      Real.rpow_le_rpow (le_trans (by norm_num) hm) hmy (by norm_num)
    calc
      m ^ (1 / 32 : ℝ) * (((q + 1 : ℕ) : ℝ) ^ (31 / 32 : ℝ)) =
          m ^ (1 / 32 : ℝ) * y ^ (31 / 32 : ℝ) := by rfl
      _ ≤ y ^ (1 / 32 : ℝ) * y ^ (31 / 32 : ℝ) :=
        mul_le_mul_of_nonneg_right hpow (Real.rpow_nonneg hy0.le _)
      _ = y := by
        rw [← Real.rpow_add hy0]
        norm_num
      _ ≤ m + (q : ℝ) := by
        dsimp [y]
        push_cast
        linarith

/-- The exact coefficient in the `boundPos_n 4 (C*x)` comparison. -/
noncomputable def k7BoundPosFourCoefficient (C : ℝ) : ℝ :=
  (2 : ℝ) ^ (31 / 32 : ℝ) * C ^ (31 / 32 : ℝ) +
    15 * C ^ (61 / 64 : ℝ)

lemma k7BoundPosFourCoefficient_nonneg (C : ℝ) (hC : 0 ≤ C) :
    0 ≤ k7BoundPosFourCoefficient C := by
  unfold k7BoundPosFourCoefficient
  positivity

/-- Direct uniform tail criterion.  The weighted-geometric-mean comparison
absorbs every value of `q`; no upper bound on `q` is needed. -/
theorem scale_mul_boundPos_n_four_mul_lt_add
    (C L m : ℝ) (q : ℕ)
    (hC : 0 ≤ C) (hL : 0 ≤ L) (hm : 1 ≤ m)
    (hcoefficient :
      L * k7BoundPosFourCoefficient C < m ^ (1 / 32 : ℝ)) :
    L * boundPos_n 4 (C * (((q + 1 : ℕ) : ℝ)) ) < m + (q : ℝ) := by
  let y : ℝ := ((q + 1 : ℕ) : ℝ)
  have hy : (1 : ℝ) ≤ y := by
    dsimp [y]
    exact_mod_cast (Nat.succ_le_succ (Nat.zero_le q))
  have hbound : boundPos_n 4 (C * y) ≤
      k7BoundPosFourCoefficient C * y ^ (31 / 32 : ℝ) := by
    simpa [k7BoundPosFourCoefficient] using
      boundPos_n_four_mul_le_rpow_thirty_one_thirty_seconds C y hC hy
  have hyPowPos : (0 : ℝ) < y ^ (31 / 32 : ℝ) := by positivity
  have hscaled :
      L * boundPos_n 4 (C * y) ≤
        (L * k7BoundPosFourCoefficient C) * y ^ (31 / 32 : ℝ) := by
    calc
      L * boundPos_n 4 (C * y) ≤
          L * (k7BoundPosFourCoefficient C * y ^ (31 / 32 : ℝ)) :=
        mul_le_mul_of_nonneg_left hbound hL
      _ = _ := by ring
  have hstrict :
      (L * k7BoundPosFourCoefficient C) * y ^ (31 / 32 : ℝ) <
        m ^ (1 / 32 : ℝ) * y ^ (31 / 32 : ℝ) :=
    mul_lt_mul_of_pos_right hcoefficient hyPowPos
  have huniform :=
    rpow_one_thirty_second_mul_rpow_thirty_one_thirty_seconds_le_add m q hm
  exact lt_of_le_of_lt hscaled (lt_of_lt_of_le hstrict (by simpa [y] using huniform))

/-- Finite exact-cardinality closure of the central/tail proof.  The three
analytic hypotheses no longer mention the missing-odd parameter `q`. -/
theorem k7_of_card_eq_excess_of_analytic_bounds
    (A : Finset ℤ) (N m : ℕ)
    (hN : 1 ≤ N)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hAcard : A.card = N + m)
    (hfive : 68 * (N : ℝ) ^ (7 / 8 : ℝ) < (m : ℝ))
    (htail24 :
      4 * k7BoundPosFourCoefficient 24 < (m : ℝ) ^ (1 / 32 : ℝ))
    (htail48 :
      k7BoundPosFourCoefficient 48 < (m : ℝ) ^ (1 / 32 : ℝ)) :
    HasPairwiseSums A 7 := by
  let q : ℕ := (k7MissingOdds A N).card
  have hEvenEq : (k7EvenPart A).card = m + q := by
    simpa [q] using k7EvenPart_card_eq_excess_add_missing A N m hA hAcard
  have hEvenEqR : ((k7EvenPart A).card : ℝ) = (m : ℝ) + (q : ℝ) := by
    exact_mod_cast hEvenEq
  have hNR : (1 : ℝ) ≤ (N : ℝ) := by exact_mod_cast hN
  have hNpow : (1 : ℝ) ≤ (N : ℝ) ^ (7 / 8 : ℝ) :=
    Real.one_le_rpow hNR (by norm_num)
  have hmR : (1 : ℝ) ≤ (m : ℝ) := by nlinarith
  have hfiveBound :=
    boundPos_n_two_two_mul_le_rpow_seven_eighths (N : ℝ) hNR
  have heven_five :
      2 * boundPos_n 2 (2 * (N : ℝ)) < ((k7EvenPart A).card : ℝ) := by
    rw [hEvenEqR]
    have hq0 : (0 : ℝ) ≤ (q : ℝ) := by positivity
    nlinarith
  have htail24' :
      4 * boundPos_n 4 (24 * (((q + 1 : ℕ) : ℝ)) ) <
        (m : ℝ) + (q : ℝ) := by
    exact scale_mul_boundPos_n_four_mul_lt_add
      24 4 (m : ℝ) q (by norm_num) (by norm_num) hmR htail24
  have htail48' :
      boundPos_n 4 (48 * (((q + 1 : ℕ) : ℝ)) ) <
        (m : ℝ) + (q : ℝ) := by
    simpa using scale_mul_boundPos_n_four_mul_lt_add
      48 1 (m : ℝ) q (by norm_num) (by norm_num) hmR (by simpa using htail48)
  by_cases hmargin : 24 * (q + 1) < N
  · apply k7_central_or_tail_of_CES_bounds A N q hN hA hmargin
    · simp [q]
    · exact heven_five
    · rw [hEvenEqR]
      exact htail24'
  · apply k7_large_margin_of_CES_seven_bound A N q hA (le_of_not_gt hmargin)
    rw [hEvenEqR]
    exact htail48'

/-- A single explicit (very generous) scale constant that closes all three
analytic inequalities for every `N ≥ 1`. -/
noncomputable def k7UpperScale : ℝ :=
  69 + (4 * k7BoundPosFourCoefficient 24 + 1) ^ 32 +
    (k7BoundPosFourCoefficient 48 + 1) ^ 32

/-- Integer excess used for the finite-density upper theorem. -/
noncomputable def k7UpperExcess (N : ℕ) : ℕ :=
  Nat.ceil (k7UpperScale * (N : ℝ) ^ (7 / 8 : ℝ)) + 1

lemma k7UpperScale_ge_sixty_nine : (69 : ℝ) ≤ k7UpperScale := by
  unfold k7UpperScale
  have h24 : 0 ≤ (4 * k7BoundPosFourCoefficient 24 + 1) ^ 32 := by positivity
  have h48 : 0 ≤ (k7BoundPosFourCoefficient 48 + 1) ^ 32 := by positivity
  linarith

theorem k7UpperExcess_analytic_bounds
    (N : ℕ) (hN : 1 ≤ N) :
    68 * (N : ℝ) ^ (7 / 8 : ℝ) < (k7UpperExcess N : ℝ) ∧
    4 * k7BoundPosFourCoefficient 24 <
      (k7UpperExcess N : ℝ) ^ (1 / 32 : ℝ) ∧
    k7BoundPosFourCoefficient 48 <
      (k7UpperExcess N : ℝ) ^ (1 / 32 : ℝ) := by
  let K : ℝ := k7UpperScale
  let z : ℝ := K * (N : ℝ) ^ (7 / 8 : ℝ)
  have hNR : (1 : ℝ) ≤ (N : ℝ) := by exact_mod_cast hN
  have hNpow : (1 : ℝ) ≤ (N : ℝ) ^ (7 / 8 : ℝ) :=
    Real.one_le_rpow hNR (by norm_num)
  have hK69 : (69 : ℝ) ≤ K := by
    simpa [K] using k7UpperScale_ge_sixty_nine
  have hK0 : (0 : ℝ) ≤ K := by linarith
  have hz0 : (0 : ℝ) ≤ z := mul_nonneg hK0 (le_trans (by norm_num) hNpow)
  have hceil : z ≤ (Nat.ceil z : ℝ) := Nat.le_ceil z
  have hmLower : z ≤ (k7UpperExcess N : ℝ) := by
    dsimp [k7UpperExcess, z, K] at hceil ⊢
    push_cast
    linarith
  have hfive :
      68 * (N : ℝ) ^ (7 / 8 : ℝ) < (k7UpperExcess N : ℝ) := by
    have hstrict :
        68 * (N : ℝ) ^ (7 / 8 : ℝ) <
          K * (N : ℝ) ^ (7 / 8 : ℝ) := by
      apply mul_lt_mul_of_pos_right
      · linarith
      · exact lt_of_lt_of_le zero_lt_one hNpow
    exact hstrict.trans_le hmLower
  have hD24 : 0 ≤ k7BoundPosFourCoefficient 24 :=
    k7BoundPosFourCoefficient_nonneg 24 (by norm_num)
  have hD48 : 0 ≤ k7BoundPosFourCoefficient 48 :=
    k7BoundPosFourCoefficient_nonneg 48 (by norm_num)
  have hK_le_z : K ≤ z := by
    dsimp [z]
    exact le_mul_of_one_le_right hK0 hNpow
  have hm0 : (0 : ℝ) ≤ (k7UpperExcess N : ℝ) := by positivity
  have hroot24 :
      4 * k7BoundPosFourCoefficient 24 <
        (k7UpperExcess N : ℝ) ^ (1 / 32 : ℝ) := by
    let b : ℝ := 4 * k7BoundPosFourCoefficient 24 + 1
    have hb0 : (0 : ℝ) ≤ b := by dsimp [b]; positivity
    have hbpowK : b ^ 32 ≤ K := by
      dsimp [b, K, k7UpperScale]
      have h48 : 0 ≤ (k7BoundPosFourCoefficient 48 + 1) ^ 32 := by positivity
      linarith
    have hbpowM : b ^ 32 ≤ (k7UpperExcess N : ℝ) :=
      hbpowK.trans (hK_le_z.trans hmLower)
    have hbpowR : b ^ (32 : ℝ) ≤ (k7UpperExcess N : ℝ) := by
      calc
        b ^ (32 : ℝ) = b ^ (32 : ℕ) := Real.rpow_natCast b 32
        _ ≤ (k7UpperExcess N : ℝ) := hbpowM
    have hbrootRaw :
        b ≤ (k7UpperExcess N : ℝ) ^ (32 : ℝ)⁻¹ :=
      (Real.le_rpow_inv_iff_of_pos hb0 hm0 (by norm_num)).2 hbpowR
    have hbroot : b ≤ (k7UpperExcess N : ℝ) ^ (1 / 32 : ℝ) := by
      simpa [one_div] using hbrootRaw
    exact (by dsimp [b]; linarith : 4 * k7BoundPosFourCoefficient 24 < b).trans_le hbroot
  have hroot48 :
      k7BoundPosFourCoefficient 48 <
        (k7UpperExcess N : ℝ) ^ (1 / 32 : ℝ) := by
    let b : ℝ := k7BoundPosFourCoefficient 48 + 1
    have hb0 : (0 : ℝ) ≤ b := by dsimp [b]; positivity
    have hbpowK : b ^ 32 ≤ K := by
      dsimp [b, K, k7UpperScale]
      have h24 : 0 ≤ (4 * k7BoundPosFourCoefficient 24 + 1) ^ 32 := by positivity
      linarith
    have hbpowM : b ^ 32 ≤ (k7UpperExcess N : ℝ) :=
      hbpowK.trans (hK_le_z.trans hmLower)
    have hbpowR : b ^ (32 : ℝ) ≤ (k7UpperExcess N : ℝ) := by
      calc
        b ^ (32 : ℝ) = b ^ (32 : ℕ) := Real.rpow_natCast b 32
        _ ≤ (k7UpperExcess N : ℝ) := hbpowM
    have hbrootRaw :
        b ≤ (k7UpperExcess N : ℝ) ^ (32 : ℝ)⁻¹ :=
      (Real.le_rpow_inv_iff_of_pos hb0 hm0 (by norm_num)).2 hbpowR
    have hbroot : b ≤ (k7UpperExcess N : ℝ) ^ (1 / 32 : ℝ) := by
      simpa [one_div] using hbrootRaw
    exact (by dsimp [b]; linarith : k7BoundPosFourCoefficient 48 < b).trans_le hbroot
  exact ⟨hfive, hroot24, hroot48⟩

lemma hasPairwiseSums_mono
    {A B : Finset ℤ} {k : ℕ} (hAB : A ⊆ B)
    (hA : HasPairwiseSums A k) : HasPairwiseSums B k := by
  rcases hA with ⟨b, hb_inj, hb_sum⟩
  exact ⟨b, hb_inj, fun i j hij => hAB (hb_sum i j hij)⟩

/-- The explicit excess closes the exact-cardinality finite problem. -/
theorem k7_of_card_eq_upper_excess
    (A : Finset ℤ) (N : ℕ)
    (hN : 1 ≤ N)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hAcard : A.card = N + k7UpperExcess N) :
    HasPairwiseSums A 7 := by
  obtain ⟨hfive, htail24, htail48⟩ := k7UpperExcess_analytic_bounds N hN
  exact k7_of_card_eq_excess_of_analytic_bounds A N (k7UpperExcess N)
    hN hA hAcard hfive htail24 htail48

/-- Sets above the threshold are reduced to exact cardinality before applying
the finite theorem. -/
theorem k7_of_card_ge_upper_excess
    (A : Finset ℤ) (N : ℕ)
    (hN : 1 ≤ N)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hAcard : N + k7UpperExcess N ≤ A.card) :
    HasPairwiseSums A 7 := by
  obtain ⟨B, hBA, hBcard⟩ := Finset.exists_subset_card_eq hAcard
  have hBinterval : B ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := hBA.trans hA
  have hBseven : HasPairwiseSums B 7 :=
    k7_of_card_eq_upper_excess B N hN hBinterval hBcard
  exact hasPairwiseSums_mono hBA hBseven

theorem gFun_seven_le_k7UpperExcess (N : ℕ) (hN : 1 ≤ N) :
    gFun 7 N ≤ k7UpperExcess N := by
  unfold gFun
  apply Nat.sInf_le
  intro A hA hcard
  exact k7_of_card_ge_upper_excess A N hN hA hcard

lemma k7UpperExcess_cast_lt_scale_mul
    (N : ℕ) (hN : 1 ≤ N) :
    (k7UpperExcess N : ℝ) <
      (k7UpperScale + 2) * (N : ℝ) ^ (7 / 8 : ℝ) := by
  let pN : ℝ := (N : ℝ) ^ (7 / 8 : ℝ)
  let z : ℝ := k7UpperScale * pN
  have hNR : (1 : ℝ) ≤ (N : ℝ) := by exact_mod_cast hN
  have hpN : (1 : ℝ) ≤ pN := by
    dsimp [pN]
    exact Real.one_le_rpow hNR (by norm_num)
  have hK0 : (0 : ℝ) ≤ k7UpperScale :=
    le_trans (by norm_num) k7UpperScale_ge_sixty_nine
  have hz0 : (0 : ℝ) ≤ z := mul_nonneg hK0 (le_trans (by norm_num) hpN)
  have hceil : (Nat.ceil z : ℝ) < z + 1 := Nat.ceil_lt_add_one hz0
  have htwo : (2 : ℝ) ≤ 2 * pN := by nlinarith
  change ((Nat.ceil (k7UpperScale * (N : ℝ) ^ (7 / 8 : ℝ)) + 1 : ℕ) : ℝ) < _
  push_cast
  dsimp [z, pN] at hceil htwo
  nlinarith

/-- Fully packaged improved upper bound.  It is valid already for every
positive `N`, hence in particular eventually. -/
theorem erdos866_k7_upper_seven_eighths
    (N : ℕ) (hN : 1 ≤ N) :
    (gFun 7 N : ℝ) <
      (k7UpperScale + 2) * (N : ℝ) ^ (7 / 8 : ℝ) := by
  have hg : (gFun 7 N : ℝ) ≤ (k7UpperExcess N : ℝ) := by
    exact_mod_cast gFun_seven_le_k7UpperExcess N hN
  exact hg.trans_lt (k7UpperExcess_cast_lt_scale_mul N hN)

theorem erdos866_k7_upper_seven_eighths_eventually :
    ∃ C : ℝ, 0 < C ∧ ∃ N0 : ℕ, ∀ N : ℕ, N0 ≤ N →
      (gFun 7 N : ℝ) < C * (N : ℝ) ^ (7 / 8 : ℝ) := by
  refine ⟨k7UpperScale + 2, by
    linarith [k7UpperScale_ge_sixty_nine], 1, ?_⟩
  intro N hN
  exact erdos866_k7_upper_seven_eighths N hN

theorem boundPos_n_two_two_mul_isBigO_seven_eighths :
    (fun N : ℕ => boundPos_n 2 (2 * (N : ℝ))) =O[Filter.atTop]
      (fun N : ℕ => (N : ℝ) ^ (7 / 8 : ℝ)) := by
  refine Asymptotics.IsBigO.of_bound 34 ?_
  filter_upwards [Filter.eventually_ge_atTop 1] with N hN
  have hNR : (1 : ℝ) ≤ (N : ℝ) := by exact_mod_cast hN
  have hbound := boundPos_n_two_two_mul_le_rpow_seven_eighths (N : ℝ) hNR
  have hleft0 : (0 : ℝ) ≤ boundPos_n 2 (2 * (N : ℝ)) := by
    unfold boundPos_n
    positivity
  rw [Real.norm_eq_abs, abs_of_nonneg hleft0, Real.norm_eq_abs,
    abs_of_nonneg (Real.rpow_nonneg (by positivity) _)]
  exact hbound

theorem boundPos_n_four_mul_isBigO_thirty_one_thirty_seconds
    (C : ℝ) (hC : 0 ≤ C) :
    (fun q : ℕ => boundPos_n 4 (C * (((q + 1 : ℕ) : ℝ)))) =O[Filter.atTop]
      (fun q : ℕ => (((q + 1 : ℕ) : ℝ) ^ (31 / 32 : ℝ))) := by
  refine Asymptotics.IsBigO.of_bound (k7BoundPosFourCoefficient C) ?_
  filter_upwards [] with q
  have hy : (1 : ℝ) ≤ ((q + 1 : ℕ) : ℝ) := by
    exact_mod_cast (Nat.succ_le_succ (Nat.zero_le q))
  have hbound := boundPos_n_four_mul_le_rpow_thirty_one_thirty_seconds
    C (((q + 1 : ℕ) : ℝ)) hC hy
  have hleft0 :
      (0 : ℝ) ≤ boundPos_n 4 (C * (((q + 1 : ℕ) : ℝ))) := by
    unfold boundPos_n
    positivity
  rw [Real.norm_eq_abs, abs_of_nonneg hleft0, Real.norm_eq_abs,
    abs_of_nonneg (Real.rpow_nonneg (by positivity) _)]
  simpa [k7BoundPosFourCoefficient] using hbound

theorem erdos866_k7_upper_isBigO_seven_eighths :
    (fun N : ℕ => (gFun 7 N : ℝ)) =O[Filter.atTop]
      (fun N : ℕ => (N : ℝ) ^ (7 / 8 : ℝ)) := by
  refine Asymptotics.IsBigO.of_bound (k7UpperScale + 2) ?_
  filter_upwards [Filter.eventually_ge_atTop 1] with N hN
  have hbound := (erdos866_k7_upper_seven_eighths N hN).le
  rw [Real.norm_eq_abs, abs_of_nonneg (by positivity : (0 : ℝ) ≤ (gFun 7 N : ℝ)),
    Real.norm_eq_abs, abs_of_nonneg (Real.rpow_nonneg (by positivity) _)]
  exact hbound

end MathProject
