import MathProject.ErdosProblem866K7Upper

open Finset
open scoped Classical

set_option autoImplicit false

namespace MathProject

/-!
# Tail branches for the improved `k = 7` upper bound

The left and right tails of the even part have span at most `24(q+1)`.
Consequently a tail exceeding the existing CES `k = 7` majorant already
contains seven witnesses by itself.
-/

lemma one_le_boundPos_n_four (x : ℝ) (hx : 1 ≤ x) :
    1 ≤ boundPos_n 4 x := by
  have hformula :
      boundPos_n 4 x =
        (2 : ℝ) ^ (31 / 32 : ℝ) * x ^ (31 / 32 : ℝ) +
          15 * x ^ (61 / 64 : ℝ) := by
    norm_num [boundPos_n]
  have hcoef : (1 : ℝ) ≤ (2 : ℝ) ^ (31 / 32 : ℝ) :=
    Real.one_le_rpow (by norm_num) (by norm_num)
  have hxpow : (1 : ℝ) ≤ x ^ (31 / 32 : ℝ) :=
    Real.one_le_rpow hx (by norm_num)
  rw [hformula]
  have hmain : (1 : ℝ) ≤
      (2 : ℝ) ^ (31 / 32 : ℝ) * x ^ (31 / 32 : ℝ) :=
    one_le_mul_of_one_le_of_one_le hcoef hxpow
  have htail : 0 ≤ 15 * x ^ (61 / 64 : ℝ) := by positivity
  linarith

lemma even_finset_range_ge_two
    (B : Finset ℤ) (hcard : 2 ≤ B.card)
    (heven : ∀ z ∈ B, (2 : ℤ) ∣ z) :
    ∀ hne : B.Nonempty, 2 ≤ B.max' hne - B.min' hne := by
  intro hne
  obtain ⟨a, ha, b, hb, hab⟩ := Finset.one_lt_card.mp hcard
  rcases hab.lt_or_gt with hab | hba
  · have hdvd : (2 : ℤ) ∣ b - a := Int.dvd_sub (heven b hb) (heven a ha)
    have hdiff : 2 ≤ b - a := Int.le_of_dvd (by linarith) hdvd
    exact le_trans hdiff
      (sub_le_sub (Finset.le_max' B b hb) (Finset.min'_le B a ha))
  · have hdvd : (2 : ℤ) ∣ a - b := Int.dvd_sub (heven a ha) (heven b hb)
    have hdiff : 2 ≤ a - b := Int.le_of_dvd (by linarith) hdvd
    exact le_trans hdiff
      (sub_le_sub (Finset.le_max' B a ha) (Finset.min'_le B b hb))

/-- The left tail is contained in `A`, consists of positive even integers, and
has span at most `24(q+1)`. -/
lemma k7LeftTailEvens_geometry
    (A : Finset ℤ) (N q : ℕ)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ))) :
    let B := k7LeftTailEvens A q
    B ⊆ A ∧
    (∀ z ∈ B, (2 : ℤ) ∣ z) ∧
    (∀ z ∈ B, 2 ≤ z) ∧
    ∀ hne : B.Nonempty,
      B.max' hne - B.min' hne ≤ (24 * (q + 1) : ℕ) := by
  dsimp
  constructor
  · intro z hz
    exact (Finset.mem_filter.mp (Finset.mem_filter.mp hz).1).1
  constructor
  · intro z hz
    have hzmod := (Finset.mem_filter.mp (Finset.mem_filter.mp hz).1).2
    exact Int.dvd_of_emod_eq_zero hzmod
  constructor
  · intro z hz
    have hzA := (Finset.mem_filter.mp (Finset.mem_filter.mp hz).1).1
    have hzlow := (Finset.mem_Icc.mp (hA hzA)).1
    have hzmod := (Finset.mem_filter.mp (Finset.mem_filter.mp hz).1).2
    omega
  · intro hne
    have hmaxTail := (Finset.mem_filter.mp (Finset.max'_mem _ hne)).2
    have hminA :=
      hA ((Finset.mem_filter.mp
        (Finset.mem_filter.mp (Finset.min'_mem _ hne)).1).1)
    have hminLow := (Finset.mem_Icc.mp hminA).1
    omega

/-- The right tail has the same CES-ready geometry as the left tail. -/
lemma k7RightTailEvens_geometry
    (A : Finset ℤ) (N q : ℕ)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ))) :
    let B := k7RightTailEvens A N q
    B ⊆ A ∧
    (∀ z ∈ B, (2 : ℤ) ∣ z) ∧
    (∀ z ∈ B, 2 ≤ z) ∧
    ∀ hne : B.Nonempty,
      B.max' hne - B.min' hne ≤ (24 * (q + 1) : ℕ) := by
  dsimp
  constructor
  · intro z hz
    exact (Finset.mem_filter.mp (Finset.mem_filter.mp hz).1).1
  constructor
  · intro z hz
    have hzmod := (Finset.mem_filter.mp (Finset.mem_filter.mp hz).1).2
    exact Int.dvd_of_emod_eq_zero hzmod
  constructor
  · intro z hz
    have hzA := (Finset.mem_filter.mp (Finset.mem_filter.mp hz).1).1
    have hzlow := (Finset.mem_Icc.mp (hA hzA)).1
    have hzmod := (Finset.mem_filter.mp (Finset.mem_filter.mp hz).1).2
    omega
  · intro hne
    have hminTail := (Finset.mem_filter.mp (Finset.min'_mem _ hne)).2
    have hmaxA :=
      hA ((Finset.mem_filter.mp
        (Finset.mem_filter.mp (Finset.max'_mem _ hne)).1).1)
    have hmaxHigh := (Finset.mem_Icc.mp hmaxA).2
    omega

/-- A left tail above the CES `k = 7` threshold already proves the target. -/
theorem k7_left_tail_of_CES_seven_bound
    (A : Finset ℤ) (N q : ℕ)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hcard :
      (k7LeftTailEvens A q).card >
        boundPos_n 4 (24 * ((q + 1 : ℕ) : ℝ))) :
    HasPairwiseSums A 7 := by
  let B := k7LeftTailEvens A q
  obtain ⟨hBA, hBeven, hBpos, hBrange_le⟩ :=
    k7LeftTailEvens_geometry A N q hA
  have hxone : (1 : ℝ) ≤ 24 * ((q + 1 : ℕ) : ℝ) := by
    exact_mod_cast (show (1 : ℕ) ≤ 24 * (q + 1) by omega)
  have hbound_one : (1 : ℝ) ≤
      boundPos_n 4 (24 * ((q + 1 : ℕ) : ℝ)) :=
    one_le_boundPos_n_four _ hxone
  have hBcard_real : (1 : ℝ) < B.card :=
    lt_of_le_of_lt hbound_one (by simpa [B] using hcard)
  have hBcard : 2 ≤ B.card := by exact_mod_cast hBcard_real
  have hBne : B.Nonempty := Finset.card_pos.mp (by omega)
  have hBrange : 2 ≤ B.max' hBne - B.min' hBne :=
    even_finset_range_ge_two B hBcard hBeven hBne
  have hseven : HasPosPairwiseSums B 7 := by
    apply ceslemgeneral_pos_with_bound 7 (by norm_num) B hBne hBeven hBpos
      hBrange (24 * (q + 1)) (by omega) (hBrange_le hBne)
    simpa [B] using hcard
  exact (hseven.mono hBA).toHasPairwiseSums

/-- Symmetric CES closure for a large right tail. -/
theorem k7_right_tail_of_CES_seven_bound
    (A : Finset ℤ) (N q : ℕ)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hcard :
      (k7RightTailEvens A N q).card >
        boundPos_n 4 (24 * ((q + 1 : ℕ) : ℝ))) :
    HasPairwiseSums A 7 := by
  let B := k7RightTailEvens A N q
  obtain ⟨hBA, hBeven, hBpos, hBrange_le⟩ :=
    k7RightTailEvens_geometry A N q hA
  have hxone : (1 : ℝ) ≤ 24 * ((q + 1 : ℕ) : ℝ) := by
    exact_mod_cast (show (1 : ℕ) ≤ 24 * (q + 1) by omega)
  have hbound_one : (1 : ℝ) ≤
      boundPos_n 4 (24 * ((q + 1 : ℕ) : ℝ)) :=
    one_le_boundPos_n_four _ hxone
  have hBcard_real : (1 : ℝ) < B.card :=
    lt_of_le_of_lt hbound_one (by simpa [B] using hcard)
  have hBcard : 2 ≤ B.card := by exact_mod_cast hBcard_real
  have hBne : B.Nonempty := Finset.card_pos.mp (by omega)
  have hBrange : 2 ≤ B.max' hBne - B.min' hBne :=
    even_finset_range_ge_two B hBcard hBeven hBne
  have hseven : HasPosPairwiseSums B 7 := by
    apply ceslemgeneral_pos_with_bound 7 (by norm_num) B hBne hBeven hBpos
      hBrange (24 * (q + 1)) (by omega) (hBrange_le hBne)
    simpa [B] using hcard
  exact (hseven.mono hBA).toHasPairwiseSums

/-- Unified finite tail branch. -/
theorem k7_tail_of_CES_seven_bound
    (A : Finset ℤ) (N q : ℕ)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hlarge :
      (k7LeftTailEvens A q).card >
          boundPos_n 4 (24 * ((q + 1 : ℕ) : ℝ)) ∨
      (k7RightTailEvens A N q).card >
          boundPos_n 4 (24 * ((q + 1 : ℕ) : ℝ))) :
    HasPairwiseSums A 7 := by
  rcases hlarge with hleft | hright
  · exact k7_left_tail_of_CES_seven_bound A N q hA hleft
  · exact k7_right_tail_of_CES_seven_bound A N q hA hright

/-- A finite central-or-tail theorem.  The two numerical assumptions say that
the whole even part is more than twice the central `k = 5` CES threshold and
more than four times the tail `k = 7` CES threshold.  The cardinal dichotomy
then forces one of the already-closed branches. -/
theorem k7_central_or_tail_of_CES_bounds
    (A : Finset ℤ) (N q : ℕ) (hN : 1 ≤ N)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hmargin : 24 * (q + 1) < N)
    (hmissing : (k7MissingOdds A N).card ≤ q)
    (heven_five :
      2 * boundPos_n 2 (2 * (N : ℝ)) < (k7EvenPart A).card)
    (heven_seven :
      4 * boundPos_n 4 (24 * ((q + 1 : ℕ) : ℝ)) <
        (k7EvenPart A).card) :
    HasPairwiseSums A 7 := by
  by_cases hcentral_large :
      boundPos_n 2 (2 * (N : ℝ)) < (k7CentralEvens A N q).card
  · exact k7_central_branch_of_CES_five_bound
      A N q hN hcentral_large hmissing
  have hcentral_le : (k7CentralEvens A N q).card ≤
      boundPos_n 2 (2 * (N : ℝ)) := le_of_not_gt hcentral_large
  have hcentral_small_real :
      (2 * (k7CentralEvens A N q).card : ℕ) <
        (k7EvenPart A).card := by
    exact_mod_cast (show
      (2 : ℝ) * (k7CentralEvens A N q).card <
        (k7EvenPart A).card by
      nlinarith)
  rcases k7_tail_card_dichotomy A N q hA hmargin hcentral_small_real with
      hleft | hright
  · apply k7_left_tail_of_CES_seven_bound A N q hA
    have hleftR : ((k7EvenPart A).card : ℝ) ≤
        4 * (k7LeftTailEvens A q).card := by exact_mod_cast hleft
    nlinarith
  · apply k7_right_tail_of_CES_seven_bound A N q hA
    have hrightR : ((k7EvenPart A).card : ℝ) ≤
        4 * (k7RightTailEvens A N q).card := by exact_mod_cast hright
    nlinarith

/-- If the margin is at least `N`, the whole even part has span at most twice
the margin, so a single CES `k = 7` invocation closes this complementary
regime. -/
theorem k7_large_margin_of_CES_seven_bound
    (A : Finset ℤ) (N q : ℕ)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hmargin : N ≤ 24 * (q + 1))
    (hcard :
      (k7EvenPart A).card >
        boundPos_n 4 (48 * ((q + 1 : ℕ) : ℝ))) :
    HasPairwiseSums A 7 := by
  let B := k7EvenPart A
  have hBA : B ⊆ A := by
    intro z hz
    exact (Finset.mem_filter.mp hz).1
  have hBeven : ∀ z ∈ B, (2 : ℤ) ∣ z := by
    intro z hz
    exact Int.dvd_of_emod_eq_zero (Finset.mem_filter.mp hz).2
  have hBpos : ∀ z ∈ B, 2 ≤ z := by
    intro z hz
    have hzA := (Finset.mem_filter.mp hz).1
    have hzlow := (Finset.mem_Icc.mp (hA hzA)).1
    have hzmod := (Finset.mem_filter.mp hz).2
    omega
  have hxone : (1 : ℝ) ≤ 48 * ((q + 1 : ℕ) : ℝ) := by
    exact_mod_cast (show (1 : ℕ) ≤ 48 * (q + 1) by omega)
  have hbound_one : (1 : ℝ) ≤
      boundPos_n 4 (48 * ((q + 1 : ℕ) : ℝ)) :=
    one_le_boundPos_n_four _ hxone
  have hBcard_real : (1 : ℝ) < B.card :=
    lt_of_le_of_lt hbound_one (by simpa [B] using hcard)
  have hBcard : 2 ≤ B.card := by exact_mod_cast hBcard_real
  have hBne : B.Nonempty := Finset.card_pos.mp (by omega)
  have hBrange : 2 ≤ B.max' hBne - B.min' hBne :=
    even_finset_range_ge_two B hBcard hBeven hBne
  have hBrange_le :
      B.max' hBne - B.min' hBne ≤ (48 * (q + 1) : ℕ) := by
    have hmaxA := hA ((Finset.mem_filter.mp (Finset.max'_mem B hBne)).1)
    have hminA := hA ((Finset.mem_filter.mp (Finset.min'_mem B hBne)).1)
    have hmax := (Finset.mem_Icc.mp hmaxA).2
    have hmin := (Finset.mem_Icc.mp hminA).1
    push_cast
    omega
  have hseven : HasPosPairwiseSums B 7 := by
    apply ceslemgeneral_pos_with_bound 7 (by norm_num) B hBne hBeven hBpos
      hBrange (48 * (q + 1)) (by omega) hBrange_le
    simpa [B] using hcard
  exact (hseven.mono hBA).toHasPairwiseSums

end MathProject
