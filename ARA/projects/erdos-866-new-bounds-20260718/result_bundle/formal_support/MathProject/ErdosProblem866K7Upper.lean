import MathProject.ErdosProblem866Base

open Finset
open scoped Classical

set_option autoImplicit false

namespace MathProject

/-!
# A finite extension lemma for the `k = 7` upper-bound route

The main lemma in this file is deliberately independent of the asymptotic CES
bookkeeping.  It proves the new finite combinatorial step: five ordered
witnesses whose pair sums lie well inside `[1, 2N]` can be extended by two
witnesses, provided only few odd integers are missing from `A`.
-/

/-- The first `12(q+1)` positive odd integers. -/
def k7OddCandidates (q : ℕ) : Finset ℤ :=
  (Finset.range (12 * (q + 1))).image (fun j : ℕ => 2 * (j : ℤ) + 1)

/-- Odd integers in `[1,2N]` which are absent from `A`. -/
def k7MissingOdds (A : Finset ℤ) (N : ℕ) : Finset ℤ :=
  (Finset.Icc (1 : ℤ) (2 * (N : ℤ))).filter
    (fun z => z % 2 = 1 ∧ z ∉ A)

/-- Even elements of `A` whose distance from both endpoints is at least the
margin used by the finite extension lemma. -/
def k7CentralEvens (A : Finset ℤ) (N q : ℕ) : Finset ℤ :=
  A.filter (fun z =>
    z % 2 = 0 ∧
    24 * ((q + 1 : ℕ) : ℤ) + 1 ≤ z ∧
    z ≤ 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ))

/-- The even part of a set. -/
def k7EvenPart (A : Finset ℤ) : Finset ℤ :=
  A.filter (fun z => z % 2 = 0)

/-- Even elements before the central window. -/
def k7LeftTailEvens (A : Finset ℤ) (q : ℕ) : Finset ℤ :=
  (k7EvenPart A).filter
    (fun z => z < 24 * ((q + 1 : ℕ) : ℤ) + 1)

/-- Even elements after the central window. -/
def k7RightTailEvens (A : Finset ℤ) (N q : ℕ) : Finset ℤ :=
  (k7EvenPart A).filter
    (fun z => 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ) < z)

lemma mem_oddInterval_iff {N : ℕ} {z : ℤ} :
    z ∈ oddInterval N ↔
      z ∈ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) ∧ z % 2 = 1 := by
  constructor
  · intro hz
    obtain ⟨j, hj, rfl⟩ := Finset.mem_image.mp hz
    have hj' : j < N := Finset.mem_range.mp hj
    constructor
    · exact Finset.mem_Icc.mpr ⟨by omega, by exact_mod_cast (by omega : 2 * j + 1 ≤ 2 * N)⟩
    · omega
  · rintro ⟨hzIcc, hzodd⟩
    have hzlow := (Finset.mem_Icc.mp hzIcc).1
    have hzhigh := (Finset.mem_Icc.mp hzIcc).2
    let j : ℕ := Int.toNat (z / 2)
    have hzdiv_nonneg : 0 ≤ z / 2 := by omega
    have hjcast : (j : ℤ) = z / 2 := by
      exact Int.toNat_of_nonneg hzdiv_nonneg
    have hjlt : j < N := by
      have hjltZ : (j : ℤ) < (N : ℤ) := by
        rw [hjcast]
        omega
      exact_mod_cast hjltZ
    apply Finset.mem_image.mpr
    refine ⟨j, Finset.mem_range.mpr hjlt, ?_⟩
    dsimp [j] at hjcast ⊢
    omega

lemma k7MissingOdds_eq_sdiff (A : Finset ℤ) (N : ℕ) :
    k7MissingOdds A N = oddInterval N \ A := by
  ext z
  simp only [k7MissingOdds, Finset.mem_filter, Finset.mem_sdiff]
  rw [mem_oddInterval_iff]
  aesop

lemma oddInterval_card (N : ℕ) : (oddInterval N).card = N := by
  rw [oddInterval, Finset.card_image_of_injective]
  · simp
  · intro a b hab
    simp only at hab
    exact_mod_cast (by omega : a = b)

/-- Exact parity bookkeeping at density `N+m`: the even surplus equals the
global surplus plus the number of missing odd integers. -/
theorem k7EvenPart_card_eq_excess_add_missing
    (A : Finset ℤ) (N m : ℕ)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hAcard : A.card = N + m) :
    (k7EvenPart A).card = m + (k7MissingOdds A N).card := by
  let O : Finset ℤ := A.filter (fun z => z % 2 = 1)
  have hnot_even :
      A.filter (fun z => ¬ z % 2 = 0) = O := by
    ext z
    simp only [O, Finset.mem_filter]
    by_cases hzA : z ∈ A <;> simp [hzA]
  have hpartition : (k7EvenPart A).card + O.card = A.card := by
    have h := Finset.filter_card_add_filter_neg_card_eq_card
      (s := A) (p := fun z : ℤ => z % 2 = 0)
    rw [hnot_even] at h
    simpa [k7EvenPart] using h
  have hOeq : O = oddInterval N ∩ A := by
    ext z
    simp only [O, Finset.mem_filter, Finset.mem_inter]
    constructor
    · rintro ⟨hzA, hzodd⟩
      exact ⟨mem_oddInterval_iff.mpr ⟨hA hzA, hzodd⟩, hzA⟩
    · rintro ⟨hzO, hzA⟩
      exact ⟨hzA, (mem_oddInterval_iff.mp hzO).2⟩
  have hodd_partition :
      (k7MissingOdds A N).card + O.card = N := by
    rw [k7MissingOdds_eq_sdiff, hOeq]
    calc
      (oddInterval N \ A).card + (oddInterval N ∩ A).card =
          (oddInterval N).card :=
        Finset.card_sdiff_add_card_inter (oddInterval N) A
      _ = N := oddInterval_card N
  omega

/-- If fewer than half of the even elements lie in the central window, one of
the two tails contains at least one quarter of all even elements.  The
`R < N` hypothesis records the regime in which each tail has span at most the
intended margin; the cardinal dichotomy itself only uses the three-set cover. -/
theorem k7_tail_card_dichotomy
    (A : Finset ℤ) (N q : ℕ)
    (hA : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (_hmargin : 24 * (q + 1) < N)
    (hcentral :
      2 * (k7CentralEvens A N q).card < (k7EvenPart A).card) :
    (k7EvenPart A).card ≤ 4 * (k7LeftTailEvens A q).card ∨
      (k7EvenPart A).card ≤ 4 * (k7RightTailEvens A N q).card := by
  let E := k7EvenPart A
  let C := k7CentralEvens A N q
  let L := k7LeftTailEvens A q
  let R := k7RightTailEvens A N q
  have hcover : E ⊆ C ∪ (L ∪ R) := by
    intro z hz
    have hzA : z ∈ A := (Finset.mem_filter.mp hz).1
    have hzeven : z % 2 = 0 := (Finset.mem_filter.mp hz).2
    have hzIcc := Finset.mem_Icc.mp (hA hzA)
    by_cases hleft : z < 24 * ((q + 1 : ℕ) : ℤ) + 1
    · exact Finset.mem_union.mpr <| Or.inr <| Finset.mem_union.mpr <| Or.inl <|
        Finset.mem_filter.mpr ⟨hz, hleft⟩
    by_cases hright :
        2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ) < z
    · exact Finset.mem_union.mpr <| Or.inr <| Finset.mem_union.mpr <| Or.inr <|
        Finset.mem_filter.mpr ⟨hz, hright⟩
    · exact Finset.mem_union.mpr <| Or.inl <|
        Finset.mem_filter.mpr ⟨hzA, hzeven, by omega, by omega⟩
  have hcard_cover : E.card ≤ C.card + L.card + R.card := by
    calc
      E.card ≤ (C ∪ (L ∪ R)).card := Finset.card_le_card hcover
      _ ≤ C.card + (L ∪ R).card := Finset.card_union_le _ _
      _ ≤ C.card + (L.card + R.card) := by
        gcongr
        exact Finset.card_union_le _ _
      _ = C.card + L.card + R.card := by omega
  change 2 * C.card < E.card at hcentral
  change E.card ≤ 4 * L.card ∨ E.card ≤ 4 * R.card
  omega

lemma one_le_boundPos_n_two (x : ℝ) (hx : 1 ≤ x) :
    1 ≤ boundPos_n 2 x := by
  have hformula :
      boundPos_n 2 x =
        (2 : ℝ) ^ (7 / 8 : ℝ) * x ^ (7 / 8 : ℝ) +
          15 * x ^ (13 / 16 : ℝ) := by
    norm_num [boundPos_n]
  have hcoef : (1 : ℝ) ≤ (2 : ℝ) ^ (7 / 8 : ℝ) :=
    Real.one_le_rpow (by norm_num) (by norm_num)
  have hxpow : (1 : ℝ) ≤ x ^ (7 / 8 : ℝ) :=
    Real.one_le_rpow hx (by norm_num)
  rw [hformula]
  have hmain : (1 : ℝ) ≤
      (2 : ℝ) ^ (7 / 8 : ℝ) * x ^ (7 / 8 : ℝ) :=
    one_le_mul_of_one_le_of_one_le hcoef hxpow
  have htail : 0 ≤ 15 * x ^ (13 / 16 : ℝ) := by positivity
  linarith

lemma k7OddCandidates_card (q : ℕ) :
    (k7OddCandidates q).card = 12 * (q + 1) := by
  rw [k7OddCandidates, Finset.card_image_of_injective]
  · simp
  · intro a b hab
    simp only at hab
    exact_mod_cast (by omega : a = b)

lemma k7OddCandidates_spec {q : ℕ} {t : ℤ}
    (ht : t ∈ k7OddCandidates q) :
    0 < t ∧ t % 2 = 1 ∧ t < 24 * ((q + 1 : ℕ) : ℤ) := by
  obtain ⟨j, hj, rfl⟩ := Finset.mem_image.mp ht
  have hj' : j < 12 * (q + 1) := Finset.mem_range.mp hj
  constructor
  · omega
  constructor
  · omega
  · exact_mod_cast (by omega : 2 * j + 1 < 24 * (q + 1))

/-- A centered five-witness core extends to seven witnesses.  The two new
witnesses are `x 1 + t` and `x 2 - t`.  There are ten possible cross-sum
obstructions for each missing odd integer, and one further forbidden value of
`t` at which the two new witnesses coincide. -/
theorem centered_five_core_extends_to_seven
    (A : Finset ℤ) (N q : ℕ) (x : Fin 5 → ℤ)
    (hstrict : StrictMono x)
    (hparity : ∀ i, x i % 2 = x 0 % 2)
    (hcore : ∀ i j, i < j → x i + x j ∈ A)
    (hcenter : ∀ i j, i < j →
      24 * ((q + 1 : ℕ) : ℤ) + 1 ≤ x i + x j ∧
      x i + x j ≤ 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ))
    (hmissing : (k7MissingOdds A N).card ≤ q) :
    HasPairwiseSums A 7 := by
  let M := k7MissingOdds A N
  let P : Finset (ℤ × Fin 5) := M ×ˢ (Finset.univ : Finset (Fin 5))
  let badPlus : Finset ℤ :=
    P.image (fun z => z.1 - (x 1 + x z.2))
  let badMinus : Finset ℤ :=
    P.image (fun z => (x 2 + x z.2) - z.1)
  let badEqual : Finset ℤ :=
    (k7OddCandidates q).filter (fun t => x 1 + t = x 2 - t)
  let bad := (badPlus ∪ badMinus) ∪ badEqual
  have hPcard : P.card = M.card * 5 := by
    simp [P]
  have hplus_card : badPlus.card ≤ 5 * q := by
    calc
      badPlus.card ≤ P.card := Finset.card_image_le
      _ = M.card * 5 := hPcard
      _ ≤ 5 * q := by
        have hM : M.card ≤ q := by simpa [M] using hmissing
        omega
  have hminus_card : badMinus.card ≤ 5 * q := by
    calc
      badMinus.card ≤ P.card := Finset.card_image_le
      _ = M.card * 5 := hPcard
      _ ≤ 5 * q := by
        have hM : M.card ≤ q := by simpa [M] using hmissing
        omega
  have hequal_card : badEqual.card ≤ 1 := by
    apply Finset.card_le_one.mpr
    intro a ha b hb
    have ha' := (Finset.mem_filter.mp ha).2
    have hb' := (Finset.mem_filter.mp hb).2
    omega
  have hbad_card : bad.card ≤ 10 * q + 1 := by
    calc
      bad.card ≤ (badPlus ∪ badMinus).card + badEqual.card :=
        Finset.card_union_le (badPlus ∪ badMinus) badEqual
      _ ≤ (badPlus.card + badMinus.card) + badEqual.card := by
        gcongr
        exact Finset.card_union_le badPlus badMinus
      _ ≤ 10 * q + 1 := by omega
  have hcandidate_card : (k7OddCandidates q).card = 12 * (q + 1) :=
    k7OddCandidates_card q
  obtain ⟨t, ht_candidate, ht_good⟩ :
      ∃ t ∈ k7OddCandidates q, t ∉ bad := by
    by_contra h
    push_neg at h
    have hsub : k7OddCandidates q ⊆ bad := by
      intro t ht
      exact h t ht
    have hle := Finset.card_le_card hsub
    rw [hcandidate_card] at hle
    omega
  have ht_spec := k7OddCandidates_spec ht_candidate
  have ht_pos : 0 < t := ht_spec.1
  have ht_odd : t % 2 = 1 := ht_spec.2.1
  have ht_margin : t < 24 * ((q + 1 : ℕ) : ℤ) := ht_spec.2.2
  have ht_not_plus : t ∉ badPlus := by
    intro ht
    exact ht_good (by simp [bad, ht])
  have ht_not_minus : t ∉ badMinus := by
    intro ht
    exact ht_good (by simp [bad, ht])
  have ht_not_equal : t ∉ badEqual := by
    intro ht
    exact ht_good (by simp [bad, ht])
  have hx01 : x 0 < x 1 := hstrict (by decide)
  have hx12 : x 1 < x 2 := hstrict (by decide)
  have hx23 : x 2 < x 3 := hstrict (by decide)
  have hx34 : x 3 < x 4 := hstrict (by decide)
  have houter_low := (hcenter 0 1 (by decide)).1
  have houter_high := (hcenter 3 4 (by decide)).2
  have hplus_center (i : Fin 5) :
      24 * ((q + 1 : ℕ) : ℤ) + 1 ≤ x 1 + x i ∧
      x 1 + x i ≤ 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ) := by
    fin_cases i
    · simpa [add_comm] using hcenter 0 1 (by decide)
    · change 24 * ((q + 1 : ℕ) : ℤ) + 1 ≤ x 1 + x 1 ∧
        x 1 + x 1 ≤ 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ)
      constructor <;> linarith
    · exact hcenter 1 2 (by decide)
    · exact hcenter 1 3 (by decide)
    · exact hcenter 1 4 (by decide)
  have hminus_center (i : Fin 5) :
      24 * ((q + 1 : ℕ) : ℤ) + 1 ≤ x 2 + x i ∧
      x 2 + x i ≤ 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ) := by
    fin_cases i
    · simpa [add_comm] using hcenter 0 2 (by decide)
    · simpa [add_comm] using hcenter 1 2 (by decide)
    · change 24 * ((q + 1 : ℕ) : ℤ) + 1 ≤ x 2 + x 2 ∧
        x 2 + x 2 ≤ 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ)
      constructor <;> linarith
    · exact hcenter 2 3 (by decide)
    · exact hcenter 2 4 (by decide)
  have hplus_even (i : Fin 5) : (x 1 + x i) % 2 = 0 := by
    have hi := hparity i
    have h1 := hparity 1
    omega
  have hminus_even (i : Fin 5) : (x 2 + x i) % 2 = 0 := by
    have hi := hparity i
    have h2 := hparity 2
    omega
  have hplus_mem (i : Fin 5) : x 1 + t + x i ∈ A := by
    have hc := hplus_center i
    have hrange : x 1 + t + x i ∈ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
      apply Finset.mem_Icc.mpr
      constructor <;> linarith
    have hodd : (x 1 + t + x i) % 2 = 1 := by
      have he := hplus_even i
      omega
    by_contra hnot
    have hM : x 1 + t + x i ∈ M := by
      simp [M, k7MissingOdds, hrange, hodd, hnot]
    apply ht_not_plus
    apply Finset.mem_image.mpr
    refine ⟨(x 1 + t + x i, i), ?_, ?_⟩
    · simp [P, hM]
    · simp
  have hminus_mem (i : Fin 5) : x 2 - t + x i ∈ A := by
    have hc := hminus_center i
    have hrange : x 2 - t + x i ∈ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
      apply Finset.mem_Icc.mpr
      constructor <;> linarith
    have hodd : (x 2 - t + x i) % 2 = 1 := by
      have he := hminus_even i
      omega
    by_contra hnot
    have hM : x 2 - t + x i ∈ M := by
      simp [M, k7MissingOdds, hrange, hodd, hnot]
    apply ht_not_minus
    apply Finset.mem_image.mpr
    refine ⟨(x 2 - t + x i, i), ?_, ?_⟩
    · simp [P, hM]
    · simp
  have hnew_ne : x 1 + t ≠ x 2 - t := by
    intro hEq
    apply ht_not_equal
    exact Finset.mem_filter.mpr ⟨ht_candidate, hEq⟩
  let b : Fin 7 → ℤ :=
    ![x 0, x 1, x 2, x 3, x 4, x 1 + t, x 2 - t]
  refine ⟨b, ?_, ?_⟩
  · intro i j hij
    have hnewPlusParity : (x 1 + t) % 2 ≠ x 0 % 2 := by
      have h1 := hparity 1
      omega
    have hnewMinusParity : (x 2 - t) % 2 ≠ x 0 % 2 := by
      have h2 := hparity 2
      omega
    have hp0 := hparity 0
    have hp1 := hparity 1
    have hp2 := hparity 2
    have hp3 := hparity 3
    have hp4 := hparity 4
    fin_cases i <;> fin_cases j <;> simp [b] at hij ⊢ <;>
      try omega
  · intro i j hij
    fin_cases i <;> fin_cases j <;> simp [b] at hij ⊢
    all_goals first
      | exact hcore _ _ (by decide)
      | simpa [add_assoc, add_left_comm, add_comm] using hplus_mem (0 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hplus_mem (1 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hplus_mem (2 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hplus_mem (3 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hplus_mem (4 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hminus_mem (0 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hminus_mem (1 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hminus_mem (2 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hminus_mem (3 : Fin 5)
      | simpa [add_assoc, add_left_comm, add_comm] using hminus_mem (4 : Fin 5)

/-- Coordinate-free wrapper around `centered_five_core_extends_to_seven`.
It sorts an arbitrary positive five-core supplied by the CES machinery and
then uses the second and third ordered witnesses as the two centers. -/
theorem centered_even_five_core_extends_to_seven
    (A B : Finset ℤ) (N q : ℕ)
    (hBA : B ⊆ A)
    (hBeven : ∀ z ∈ B, z % 2 = 0)
    (hBcenter : ∀ z ∈ B,
      24 * ((q + 1 : ℕ) : ℤ) + 1 ≤ z ∧
      z ≤ 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ))
    (hfive : HasPosPairwiseSums B 5)
    (hmissing : (k7MissingOdds A N).card ≤ q) :
    HasPairwiseSums A 7 := by
  rcases hfive with ⟨w, hw_inj, _hw_pos, hw_sum⟩
  let C : Finset ℤ := Finset.univ.image w
  have hCcard : C.card = 5 := by
    change (Finset.univ.image w).card = 5
    rw [Finset.card_image_of_injective _ hw_inj]
    simp
  let x : Fin 5 → ℤ := fun i => (C.orderIsoOfFin hCcard i : ℤ)
  have hx_mem_C (i : Fin 5) : x i ∈ C :=
    (C.orderIsoOfFin hCcard i).property
  have hx_strict : StrictMono x := by
    intro i j hij
    exact (C.orderIsoOfFin hCcard).strictMono hij
  have hx_rep (i : Fin 5) : ∃ a : Fin 5, w a = x i := by
    obtain ⟨a, _ha, ha⟩ := Finset.mem_image.mp (hx_mem_C i)
    exact ⟨a, ha⟩
  have hx_sum_B (i j : Fin 5) (hij : i < j) : x i + x j ∈ B := by
    obtain ⟨a, ha⟩ := hx_rep i
    obtain ⟨b, hb⟩ := hx_rep j
    have hab : a ≠ b := by
      intro hab
      subst b
      apply (ne_of_lt (hx_strict hij))
      exact ha.symm.trans hb
    rcases lt_or_gt_of_ne hab with hab | hba
    · simpa [ha, hb] using hw_sum a b hab
    · simpa [ha, hb, add_comm] using hw_sum b a hba
  have hx_parity (i : Fin 5) : x i % 2 = x 0 % 2 := by
    by_cases hi : i = 0
    · subst i
      rfl
    · have h0i : (0 : Fin 5) < i := Fin.pos_iff_ne_zero.mpr hi
      have heven := hBeven _ (hx_sum_B 0 i h0i)
      omega
  apply centered_five_core_extends_to_seven A N q x hx_strict hx_parity
  · intro i j hij
    exact hBA (hx_sum_B i j hij)
  · intro i j hij
    exact hBcenter _ (hx_sum_B i j hij)
  · exact hmissing

/-- The central branch of the improved `k = 7` upper-bound argument.  A CES
five-core in the centered even part of `A` is enough; the finite extension
lemma supplies the remaining two witnesses through the almost-complete odd
part. -/
theorem k7_central_branch_of_CES_five_bound
    (A : Finset ℤ) (N q : ℕ) (hN : 1 ≤ N)
    (hcard :
      (k7CentralEvens A N q).card >
        boundPos_n 2 (2 * (N : ℝ)))
    (hmissing : (k7MissingOdds A N).card ≤ q) :
    HasPairwiseSums A 7 := by
  let B := k7CentralEvens A N q
  have hxone : (1 : ℝ) ≤ 2 * (N : ℝ) := by
    exact_mod_cast (show (1 : ℕ) ≤ 2 * N by omega)
  have hbound_one : (1 : ℝ) ≤ boundPos_n 2 (2 * (N : ℝ)) :=
    one_le_boundPos_n_two _ hxone
  have hBcard_real : (1 : ℝ) < B.card := by
    exact lt_of_le_of_lt hbound_one (by simpa [B] using hcard)
  have hBcard : 2 ≤ B.card := by
    exact_mod_cast hBcard_real
  have hBne : B.Nonempty := Finset.card_pos.mp (by omega)
  have hBA : B ⊆ A := by
    intro z hz
    exact (Finset.mem_filter.mp hz).1
  have hBeven : ∀ z ∈ B, z % 2 = 0 := by
    intro z hz
    exact (Finset.mem_filter.mp hz).2.1
  have hBcenter : ∀ z ∈ B,
      24 * ((q + 1 : ℕ) : ℤ) + 1 ≤ z ∧
      z ≤ 2 * (N : ℤ) - 24 * ((q + 1 : ℕ) : ℤ) := by
    intro z hz
    exact (Finset.mem_filter.mp hz).2.2
  have hBpos : ∀ z ∈ B, 2 ≤ z := by
    intro z hz
    have hzcenter := (hBcenter z hz).1
    omega
  have hBrange : 2 ≤ B.max' hBne - B.min' hBne := by
    obtain ⟨a, ha, b, hb, hab⟩ := Finset.one_lt_card.mp hBcard
    rcases hab.lt_or_gt with hab | hba
    · have hdvd : (2 : ℤ) ∣ b - a := by
        exact Int.dvd_sub
          (even_iff_two_dvd.mp (by simpa [even_iff_two_dvd] using hBeven b hb))
          (even_iff_two_dvd.mp (by simpa [even_iff_two_dvd] using hBeven a ha))
      have hdiff : 2 ≤ b - a := Int.le_of_dvd (by linarith) hdvd
      exact le_trans hdiff
        (sub_le_sub (Finset.le_max' B b hb) (Finset.min'_le B a ha))
    · have hdvd : (2 : ℤ) ∣ a - b := by
        exact Int.dvd_sub
          (even_iff_two_dvd.mp (by simpa [even_iff_two_dvd] using hBeven a ha))
          (even_iff_two_dvd.mp (by simpa [even_iff_two_dvd] using hBeven b hb))
      have hdiff : 2 ≤ a - b := Int.le_of_dvd (by linarith) hdvd
      exact le_trans hdiff
        (sub_le_sub (Finset.le_max' B a ha) (Finset.min'_le B b hb))
  have hBrange_le :
      B.max' hBne - B.min' hBne ≤ (2 * N : ℕ) := by
    have hmax := hBcenter _ (Finset.max'_mem B hBne)
    have hmin := hBcenter _ (Finset.min'_mem B hBne)
    push_cast
    linarith
  have hBeven_dvd : ∀ z ∈ B, (2 : ℤ) ∣ z := by
    intro z hz
    exact Int.dvd_of_emod_eq_zero (hBeven z hz)
  have hfive : HasPosPairwiseSums B 5 := by
    apply ceslemgeneral_pos_with_bound 5 (by norm_num) B hBne hBeven_dvd hBpos
      hBrange (2 * N) (by omega) hBrange_le
    simpa [B] using hcard
  exact centered_even_five_core_extends_to_seven
    A B N q hBA hBeven hBcenter hfive hmissing

end MathProject
