import MathProject.ErdosProblem866Base
import Mathlib.Data.Real.Archimedean
import Mathlib.Data.Finset.Interval
import Mathlib.Data.Finset.Sort
import Mathlib.Data.Fin.VecNotation
import Mathlib.Data.Int.Interval
import Mathlib.Data.Int.CardIntervalMod
import Mathlib.Data.Nat.Lattice
import Mathlib.Algebra.Order.BigOperators.Group.Finset
import Mathlib.Tactic.FinCases
import Mathlib.Topology.Instances.Real.Lemmas
import Mathlib.Topology.Order.Monotone

open Finset
open scoped Classical BigOperators

infixr:35 " and " => And
infixr:30 " or " => Or

set_option autoImplicit false

lemma ces75_local_sqrt_zero : Real.sqrt (0 : Real) = 0 := by
  exact Real.sqrt_zero

lemma ces75_local_sqrt_nonneg (x : Real) : 0 <= Real.sqrt x := by
  exact Real.sqrt_nonneg x

private lemma ces75_fFunPos_ge_one (k : Nat) (hk : 3 ≤ k)
    (x : Real) (hx : 2 ≤ x) :
    1 ≤ fFunPos k x := by
  induction' k, Nat.succ_le_iff.mpr hk using Nat.le_induction with k ih <;>
    unfold fFunPos <;> norm_num at *
  · exact le_add_of_nonneg_of_le (by positivity) (by norm_num)
  · rcases k with (_ | _ | _ | k) <;> norm_num at *
    exact le_add_of_le_of_nonneg
      (Real.le_sqrt_of_sq_le (by nlinarith)) (by norm_num)

theorem ces75_fFunPos_mono
    (k : Nat) (hk : 3 ≤ k) (x y : Real)
    (hx : 2 ≤ x) (hxy : x ≤ y) :
    fFunPos k x ≤ fFunPos k y := by
  induction' k, Nat.succ_le_iff.mpr hk using Nat.le_induction with k ih
    generalizing x y
  · unfold fFunPos
    norm_num
    gcongr
  · rcases k with (_ | _ | _ | k) <;> norm_num [fFunPos] at *
    gcongr
    · exact le_trans (by norm_num)
        (ces75_fFunPos_ge_one _ (by linarith) _ (by linarith))
    · linarith
    · solve_by_elim

theorem ces75_fFunPos_six_lt_linear :
    ∃ Nlinear : Nat, ∀ n : Nat, Nlinear ≤ n →
      fFunPos 6 (n : Real) < (n : Real) / 200 := by
  refine ⟨144 * 10^60, ?_⟩
  intro n hn
  let x : Real := n
  have hx : (144 * 10^60 : Real) ≤ x := by
    dsimp [x]
    exact_mod_cast hn
  have hx0 : 0 ≤ x := by positivity
  have hx1 : 1 ≤ x := by norm_num at hx ⊢; linarith
  have hsqrt_mono : Real.sqrt (x / 2) ≤ Real.sqrt x := by
    exact Real.sqrt_le_sqrt (by linarith)
  have hquarter : (x / 2) ^ ((1 : Real) / 4) ≤ Real.sqrt x := by
    have hxhalf1 : 1 ≤ x / 2 := by linarith
    calc
      (x / 2) ^ ((1 : Real) / 4) ≤ (x / 2) ^ ((1 : Real) / 2) :=
        Real.rpow_le_rpow_of_exponent_le hxhalf1 (by norm_num)
      _ = Real.sqrt (x / 2) := by rw [Real.sqrt_eq_rpow]
      _ ≤ Real.sqrt x := hsqrt_mono
  have hsqrtx : Real.sqrt x ≤ x / (12 * 10^30) := by
    apply (Real.sqrt_le_left (by positivity)).2
    have hmul := mul_le_mul_of_nonneg_right hx hx0
    nlinarith
  have hf3 : fFunPos 3 x ≤ x / 10^30 := by
    rw [fFunPos]
    nlinarith
  have hf4 : fFunPos 4 x ≤ x / 10^14 := by
    rw [show fFunPos 4 x =
        Real.sqrt (2 * x * fFunPos 3 x + 1 / 4) + 1 / 2 by rfl]
    have hs : Real.sqrt (2 * x * fFunPos 3 x + 1 / 4) ≤
        x / (2 * 10^14) := by
      apply (Real.sqrt_le_left (by positivity)).2
      have hxf := mul_le_mul_of_nonneg_left hf3 (by positivity : 0 ≤ 2 * x)
      nlinarith
    nlinarith
  have hf5 : fFunPos 5 x ≤ x / 10^6 := by
    rw [show fFunPos 5 x =
        Real.sqrt (2 * x * fFunPos 4 x + 1 / 4) + 1 / 2 by rfl]
    have hs : Real.sqrt (2 * x * fFunPos 4 x + 1 / 4) ≤
        x / (2 * 10^6) := by
      apply (Real.sqrt_le_left (by positivity)).2
      have hxf := mul_le_mul_of_nonneg_left hf4 (by positivity : 0 ≤ 2 * x)
      nlinarith
    nlinarith
  have hf6 : fFunPos 6 x ≤ x / 201 := by
    rw [show fFunPos 6 x =
        Real.sqrt (2 * x * fFunPos 5 x + 1 / 4) + 1 / 2 by rfl]
    have hs : Real.sqrt (2 * x * fFunPos 5 x + 1 / 4) ≤
        x / 402 := by
      apply (Real.sqrt_le_left (by positivity)).2
      have hxf := mul_le_mul_of_nonneg_left hf5 (by positivity : 0 ≤ 2 * x)
      nlinarith
    nlinarith
  dsimp [x] at hf6 ⊢
  nlinarith

lemma ces75_local_le_sqrt_mul_self (x : Real) (hx : 0 <= x) :
    x <= Real.sqrt x * Real.sqrt x := by
  nlinarith [Real.sq_sqrt hx]

lemma ces75_local_sqrt_le_of_sq_le {x y : Real}
    (hy : 0 <= y) (hxy : x <= y * y) :
    Real.sqrt x <= y := by
  exact (Real.sqrt_le_left hy).2 (by simpa [pow_two] using hxy)

private lemma ces75_rounded_half_sqrt_contraction (n : Nat) (hn : 98 <= n) :
    Real.sqrt ((n / 2 + 1 : Nat) : Real) <=
      (5 / 7 : Real) * Real.sqrt (n : Real) := by
  let s : Real := Real.sqrt (n : Real)
  have hs0 : 0 <= s := ces75_local_sqrt_nonneg (n : Real)
  have hnsq : (n : Real) <= s * s :=
    ces75_local_le_sqrt_mul_self (n : Real) (by positivity)
  have hm : ((n / 2 + 1 : Nat) : Real) <= (n : Real) / 2 + 1 := by
    have hmNat : 2 * (n / 2 + 1) <= n + 2 := by omega
    have hmReal : ((2 * (n / 2 + 1) : Nat) : Real) <=
        ((n + 2 : Nat) : Real) := by
      exact_mod_cast hmNat
    norm_num at hmReal ⊢
    linarith
  have hnR : (98 : Real) <= (n : Real) := by exact_mod_cast hn
  apply ces75_local_sqrt_le_of_sq_le (by positivity)
  dsimp [s] at hs0 hnsq ⊢
  nlinarith

private theorem ces75_open_dyadic_global_card_erase_lt :
    ∀ (n : Nat) (S : Finset Int),
      S ⊆ Finset.Icc (1 : Int) (2 * (n : Int)) ->
      (∀ u : Nat, 0 < u ->
        ((S.filter (fun x =>
          (u : Int) < x ∧ x < 2 * (u : Int))).card : Real) <
          3 * Real.sqrt (u : Real)) ->
      ((S.erase (2 * (n : Int))).card : Real) <
        97 + (21 / 2 : Real) * Real.sqrt (n : Real) := by
  intro n
  induction n using Nat.strong_induction_on with
  | h n ih =>
      intro S hS hsmall
      by_cases hnsmall : n < 98
      · by_cases hn0 : n = 0
        · subst n
          have hSempt : S = ∅ := by
            apply Finset.eq_empty_iff_forall_notMem.mpr
            intro x hx
            have := hS hx
            simp at this
          subst S
          simp
        have hnpos : 0 < n := Nat.pos_of_ne_zero hn0
        have herase : S.erase (2 * (n : Int)) ⊆
            Finset.Ico (1 : Int) (2 * (n : Int)) := by
          intro x hx
          have hxS := Finset.mem_of_mem_erase hx
          have hxI := hS hxS
          have hxne := Finset.ne_of_mem_erase hx
          simp only [Finset.mem_Icc] at hxI
          simp only [Finset.mem_Ico]
          exact ⟨hxI.1, lt_of_le_of_ne hxI.2 hxne⟩
        have hcard := Finset.card_le_card herase
        rw [Int.card_Ico] at hcard
        have hto : (2 * (n : Int) - 1).toNat = 2 * n - 1 := by omega
        rw [hto] at hcard
        have hcast : ((S.erase (2 * (n : Int))).card : Real) <=
            2 * (n : Real) - 1 := by
          calc
            ((S.erase (2 * (n : Int))).card : Real) <=
                ((2 * n - 1 : Nat) : Real) := by exact_mod_cast hcard
            _ = 2 * (n : Real) - 1 := by
              rw [Nat.cast_sub (by omega)]
              norm_num
        have hsnonneg := ces75_local_sqrt_nonneg (n : Real)
        have hsq := ces75_local_le_sqrt_mul_self (n : Real) (by positivity)
        have hnle : (n : Real) <= 100 := by
          exact_mod_cast (show n <= 100 by omega)
        have hslo : (n : Real) / 10 <= Real.sqrt (n : Real) := by
          nlinarith
        nlinarith
      · have hn98 : 98 <= n := by omega
        have hnpos : 0 < n := by omega
        let m : Nat := n / 2 + 1
        have hmpos : 0 < m := by dsimp [m]; omega
        have hmlt : m < n := by dsimp [m]; omega
        let low : Finset Int := S.filter (fun x => x <= 2 * (m : Int))
        let top : Finset Int := S.filter (fun x =>
          (n : Int) < x ∧ x < 2 * (n : Int))
        have hlowS : low ⊆ Finset.Icc (1 : Int) (2 * (m : Int)) := by
          intro x hx
          simp only [low, Finset.mem_filter] at hx
          have hxI := hS hx.1
          simp only [Finset.mem_Icc] at hxI ⊢
          exact ⟨hxI.1, hx.2⟩
        have hlowSmall : ∀ u : Nat, 0 < u ->
            ((low.filter (fun x =>
              (u : Int) < x ∧ x < 2 * (u : Int))).card : Real) <
              3 * Real.sqrt (u : Real) := by
          intro u hu
          have hsub : low.filter (fun x =>
                (u : Int) < x ∧ x < 2 * (u : Int)) ⊆
              S.filter (fun x =>
                (u : Int) < x ∧ x < 2 * (u : Int)) := by
            intro x hx
            simp only [low, Finset.mem_filter] at hx ⊢
            exact ⟨(show x ∈ S from hx.1.1), hx.2⟩
          have hc := Finset.card_le_card hsub
          exact lt_of_le_of_lt (by exact_mod_cast hc) (hsmall u hu)
        have hrec := ih m hmlt low hlowS hlowSmall
        have htop := hsmall n hnpos
        have hcover : S.erase (2 * (n : Int)) ⊆
            (low.erase (2 * (m : Int))) ∪ top := by
          intro x hx
          have hxS := Finset.mem_of_mem_erase hx
          have hxne := Finset.ne_of_mem_erase hx
          have hxI := hS hxS
          simp only [Finset.mem_Icc] at hxI
          by_cases hnx : (n : Int) < x
          · have hxlt : x < 2 * (n : Int) :=
              lt_of_le_of_ne hxI.2 hxne
            apply Finset.mem_union_right
            simp [top, hxS, hnx, hxlt]
          · apply Finset.mem_union_left
            have hnm : (n : Int) < 2 * (m : Int) := by
              dsimp [m]
              omega
            have hxle : x <= 2 * (m : Int) :=
              le_trans (le_of_not_gt hnx) hnm.le
            have hxnem : x ≠ 2 * (m : Int) :=
              ne_of_lt (lt_of_le_of_lt (le_of_not_gt hnx) hnm)
            simp [low, hxS, hxle, hxnem]
        have hcard1 := Finset.card_le_card hcover
        have hcard2 := Finset.card_union_le
            (low.erase (2 * (m : Int))) top
        have hcontr := ces75_rounded_half_sqrt_contraction n hn98
        calc
          ((S.erase (2 * (n : Int))).card : Real) <=
              (((low.erase (2 * (m : Int))) ∪ top).card : Real) := by
                exact_mod_cast hcard1
          _ <= ((low.erase (2 * (m : Int))).card : Real) +
                (top.card : Real) := by
                exact_mod_cast hcard2
          _ < (97 + (21 / 2 : Real) * Real.sqrt (m : Real)) +
                3 * Real.sqrt (n : Real) := add_lt_add hrec htop
          _ <= 97 + (21 / 2 : Real) * Real.sqrt (n : Real) := by
                nlinarith [hcontr]

theorem ces75_open_dyadic_global_card_lt
    (S : Finset Int) (n : Nat)
    (hn : 98 ≤ n)
    (hS : S ⊆ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hsmall : ∀ u : Nat, 0 < u →
      ((S.filter (fun x =>
        (u : Int) < x ∧ x < 2 * (u : Int))).card : Real) <
        3 * Real.sqrt (u : Real)) :
    (S.card : Real) <
      98 + (21 / 2 : Real) * Real.sqrt (n : Real) := by
  have haux := ces75_open_dyadic_global_card_erase_lt n S hS hsmall
  have hnR : (98 : Real) <= (n : Real) := by exact_mod_cast hn
  have hcard : S.card <= (S.erase (2 * (n : Int))).card + 1 := by
    by_cases hmem : 2 * (n : Int) ∈ S
    · rw [Finset.card_erase_of_mem hmem]
      have := Finset.card_pos.mpr ⟨_, hmem⟩
      omega
    · rw [Finset.erase_eq_of_notMem hmem]
      omega
  have hcardR : (S.card : Real) <=
      ((S.erase (2 * (n : Int))).card : Real) + 1 := by
    exact_mod_cast hcard
  nlinarith [hnR]

/-- The open-dyadic equal-sum-six statement without a positive lower bound on
`n1` is false: for `n1 = 0`, the empty set satisfies the density hypothesis
because the local square root of zero is zero, but cannot contain six
witnesses. -/
theorem ces75_open_dyadic_even_equal_sum_six_as_stated_false :
    ¬ (∀ (A B : Finset Int) (n1 : Nat),
      B ⊆ A →
      (∀ x : Int, x ∈ B → Even x) →
      (∀ x : Int, x ∈ B → (n1 : Int) < x and x < 2 * (n1 : Int)) →
      3 * Real.sqrt (n1 : Real) <= (B.card : Real) →
      ∃ (z1 z2 z3 z4 z5 z6 : Int),
        z1 ∈ A and z2 ∈ A and z3 ∈ A and
        z4 ∈ A and z5 ∈ A and z6 ∈ A and
        Even z1 and Even z2 and Even z3 and
        Even z4 and Even z5 and Even z6 and
        z1 + z2 = z3 + z4 and
        z3 + z4 = z5 + z6 and
        (n1 : Int) < z5 and z5 < z3 and z3 < z1 and
        z1 < z2 and z2 < z4 and z4 < z6 and
        z6 < 2 * (n1 : Int)) := by
  intro h
  have hBA : (∅ : Finset Int) ⊆ (∅ : Finset Int) := by
    intro x hx
    simp at hx
  have hBeven : ∀ x : Int, x ∈ (∅ : Finset Int) → Even x := by
    intro x hx
    simp at hx
  have hBopen :
      ∀ x : Int, x ∈ (∅ : Finset Int) →
        (0 : Int) < x and x < 2 * (0 : Int) := by
    intro x hx
    simp at hx
  have hBcard :
      3 * Real.sqrt ((0 : Nat) : Real) <=
        (((∅ : Finset Int).card : Nat) : Real) := by
    norm_num [ces75_local_sqrt_zero]
  rcases h (∅ : Finset Int) (∅ : Finset Int) 0 hBA hBeven hBopen hBcard with
    ⟨z1, _z2, _z3, _z4, _z5, _z6, hz⟩
  exact (by simpa using hz.1 : False)

/-- Relabel the sorted three equal-sum pairs into the `z1,...,z6` order used
in the CES75 Theorem 4 source text.  This is the final deterministic step
after the dense-dyadic pigeonhole argument has produced the sorted witnesses
`w1 < ... < w6` with pairings `(w1,w6)`, `(w2,w5)`, `(w3,w4)`. -/
theorem ces75_ordered_equal_sum_six_from_sorted_symmetric_pairs
    (A : Finset Int) (n1 : Nat) (w1 w2 w3 w4 w5 w6 : Int)
    (hw1A : w1 ∈ A) (hw2A : w2 ∈ A) (hw3A : w3 ∈ A)
    (hw4A : w4 ∈ A) (hw5A : w5 ∈ A) (hw6A : w6 ∈ A)
    (hw1even : Even w1) (hw2even : Even w2) (hw3even : Even w3)
    (hw4even : Even w4) (hw5even : Even w5) (hw6even : Even w6)
    (hn1lo : (n1 : Int) < w1)
    (hw12 : w1 < w2) (hw23 : w2 < w3) (hw34 : w3 < w4)
    (hw45 : w4 < w5) (hw56 : w5 < w6)
    (hw6hi : w6 < 2 * (n1 : Int))
    (hs12 : w1 + w6 = w2 + w5)
    (hs23 : w2 + w5 = w3 + w4) :
    ∃ (n1' : Nat) (z1 z2 z3 z4 z5 z6 : Int),
      z1 ∈ A and z2 ∈ A and z3 ∈ A and
      z4 ∈ A and z5 ∈ A and z6 ∈ A and
      Even z1 and Even z2 and Even z3 and
      Even z4 and Even z5 and Even z6 and
      z1 + z2 = z3 + z4 and
      z3 + z4 = z5 + z6 and
      (n1' : Int) < z5 and z5 < z3 and z3 < z1 and
      z1 < z2 and z2 < z4 and z4 < z6 and
      z6 < 2 * (n1' : Int) := by
  refine ⟨n1, w3, w4, w2, w5, w1, w6,
    hw3A, hw4A, hw2A, hw5A, hw1A, hw6A,
    hw3even, hw4even, hw2even, hw5even, hw1even, hw6even,
    ?_, ?_, hn1lo, hw12, hw23, hw34, hw45, hw56, hw6hi⟩
  · exact hs23.symm
  · exact hs12.symm

/-- A finite pigeonhole lemma in the exact multiplicity-three form needed for
the dyadic equal-pair-sum step: if `S` maps into `T` and `S` has more than
twice as many elements as `T`, then one fiber contains three distinct
preimages. -/
theorem ces75_three_same_fiber_of_two_mul_card_lt
    {α β : Type*} [DecidableEq α] [DecidableEq β]
    (S : Finset α) (T : Finset β) (f : α -> β)
    (hf : forall x : α, x ∈ S -> f x ∈ T)
    (hcard : 2 * T.card < S.card) :
    ∃ a b c : α,
      a ∈ S and b ∈ S and c ∈ S and
      a ≠ b and a ≠ c and b ≠ c and
      f a = f b and f a = f c := by
  classical
  let fiber : β -> Finset α := fun y => S.filter fun x => f x = y
  have hfiber_big : ∃ y ∈ T, 2 < (fiber y).card := by
    by_contra hnone
    push_neg at hnone
    have hS_subset : S ⊆ T.biUnion fiber := by
      intro x hx
      exact Finset.mem_biUnion.mpr ⟨f x, hf x hx, by simp [fiber, hx]⟩
    have hS_le_sum : S.card ≤ ∑ y ∈ T, (fiber y).card := by
      calc
        S.card ≤ (T.biUnion fiber).card := Finset.card_le_card hS_subset
        _ ≤ ∑ y ∈ T, (fiber y).card := Finset.card_biUnion_le
    have hsum_le : ∑ y ∈ T, (fiber y).card ≤ ∑ _y ∈ T, (2 : Nat) := by
      exact Finset.sum_le_sum fun y hy => hnone y hy
    have hsum_eq : (∑ _y ∈ T, (2 : Nat)) = 2 * T.card := by
      simp [Nat.mul_comm]
    have hS_le : S.card ≤ 2 * T.card := by
      calc
        S.card ≤ ∑ y ∈ T, (fiber y).card := hS_le_sum
        _ ≤ ∑ _y ∈ T, (2 : Nat) := hsum_le
        _ = 2 * T.card := hsum_eq
    omega
  rcases hfiber_big with ⟨y, _hyT, hybig⟩
  have h3 : 3 ≤ (fiber y).card := by omega
  rcases Finset.exists_subset_card_eq (s := fiber y) h3 with ⟨U, hUsub, hUcard⟩
  rw [Finset.card_eq_three] at hUcard
  rcases hUcard with ⟨a, b, c, hab, hac, hbc, hUeq⟩
  have haU : a ∈ U := by simp [hUeq]
  have hbU : b ∈ U := by simp [hUeq]
  have hcU : c ∈ U := by simp [hUeq]
  have hafiber_mem : a ∈ fiber y := hUsub haU
  have hbfiber_mem : b ∈ fiber y := hUsub hbU
  have hcfiber_mem : c ∈ fiber y := hUsub hcU
  have ha_filter : a ∈ S and f a = y := by simpa [fiber] using hafiber_mem
  have hb_filter : b ∈ S and f b = y := by simpa [fiber] using hbfiber_mem
  have hc_filter : c ∈ S and f c = y := by simpa [fiber] using hcfiber_mem
  refine ⟨a, b, c, ha_filter.1, hb_filter.1, hc_filter.1,
    hab, hac, hbc, ?_, ?_⟩
  · exact ha_filter.2.trans hb_filter.2.symm
  · exact ha_filter.2.trans hc_filter.2.symm

/-- Instantiate the abstract multiplicity-three pigeonhole lemma for unordered
two-element subsets and their integer sums.  This is the first Lean bridge from
the dyadic block cardinal count to three distinct equal-sum pairs. -/
theorem ces75_three_same_pair_sums_of_pair_count
    (B T : Finset Int)
    (hmap : forall p : Finset Int, p ∈ B.powersetCard 2 -> p.sum id ∈ T)
    (hcount : 2 * T.card < (B.powersetCard 2).card) :
    ∃ p q r : Finset Int,
      p ∈ B.powersetCard 2 and q ∈ B.powersetCard 2 and
      r ∈ B.powersetCard 2 and
      p ≠ q and p ≠ r and q ≠ r and
      p.sum id = q.sum id and p.sum id = r.sum id := by
  exact ces75_three_same_fiber_of_two_mul_card_lt
    (B.powersetCard 2) T (fun p : Finset Int => p.sum id) hmap hcount

/-- If two ordered pairs of integers have the same sum and share an endpoint,
then their underlying two-element sets are equal.  This is the algebraic reason
that distinct equal-sum two-element sets are disjoint. -/
theorem ces75_equal_sum_pairs_share_endpoint_forces_pair_set_eq
    (a b c d : Int)
    (hsum : a + b = c + d)
    (hshare : a = c or a = d or b = c or b = d) :
    ({a, b} : Finset Int) = ({c, d} : Finset Int) := by
  rcases hshare with hac | had | hbc | hbd
  · subst c
    have hbd : b = d := by omega
    subst d
    rfl
  · subst d
    have hbc : b = c := by omega
    subst c
    exact Finset.pair_comm a b
  · subst c
    have had : a = d := by omega
    subst d
    exact Finset.pair_comm a b
  · subst d
    have hac : a = c := by omega
    subst c
    rfl

/-- Distinct two-element integer sets with the same sum have no common element. -/
theorem ces75_distinct_card_two_equal_sum_pairs_no_common_mem
    (p q : Finset Int)
    (hp : p.card = 2) (hq : q.card = 2)
    (hsum : p.sum id = q.sum id)
    (hne : p ≠ q) :
    forall x : Int, x ∈ p -> x ∈ q -> False := by
  classical
  rw [Finset.card_eq_two] at hp
  rw [Finset.card_eq_two] at hq
  rcases hp with ⟨a, b, hab, hpEq⟩
  rcases hq with ⟨c, d, hcd, hqEq⟩
  subst p
  subst q
  have hsum_abcd : a + b = c + d := by
    simpa [hab, hcd] using hsum
  intro x hxP hxQ
  simp at hxP hxQ
  have hshare : a = c or a = d or b = c or b = d := by
    rcases hxP with hxa | hxb <;> rcases hxQ with hxc | hxd
    · exact Or.inl (hxa.symm.trans hxc)
    · exact Or.inr (Or.inl (hxa.symm.trans hxd))
    · exact Or.inr (Or.inr (Or.inl (hxb.symm.trans hxc)))
    · exact Or.inr (Or.inr (Or.inr (hxb.symm.trans hxd)))
  exact hne (ces75_equal_sum_pairs_share_endpoint_forces_pair_set_eq
    a b c d hsum_abcd hshare)

/-- Candidate even pair sums from an open dyadic interval `(n1, 2*n1)`. -/
def ces75OpenDyadicEvenSumCarrier (n1 : Nat) : Finset Int :=
  (Finset.Icc ((n1 : Int) + 1) (2 * (n1 : Int))).image fun k => 2 * k

/-- The simple cardinal bound for the admissible even-sum carrier.  The image
may identify values only if the doubling map is non-injective in a future
semiring generalization, so `card_image_le` is enough here. -/
theorem ces75_open_dyadic_even_sum_carrier_card_le (n1 : Nat) :
    (ces75OpenDyadicEvenSumCarrier n1).card <= n1 + 1 := by
  unfold ces75OpenDyadicEvenSumCarrier
  calc
    ((Finset.Icc ((n1 : Int) + 1) (2 * (n1 : Int))).image
        fun k : Int => 2 * k).card
        <= (Finset.Icc ((n1 : Int) + 1) (2 * (n1 : Int))).card :=
      Finset.card_image_le
    _ <= n1 + 1 := by
      rw [Int.card_Icc]
      omega

/-- Every unordered pair from an even open-dyadic block has its sum in the
finite carrier of admissible even sums. -/
theorem ces75_pair_sum_mem_open_dyadic_even_sum_carrier
    (B : Finset Int) (n1 : Nat)
    (hBeven : forall x : Int, x ∈ B -> Even x)
    (hBopen : forall x : Int, x ∈ B -> (n1 : Int) < x and x < 2 * (n1 : Int)) :
    forall p : Finset Int, p ∈ B.powersetCard 2 ->
      p.sum id ∈ ces75OpenDyadicEvenSumCarrier n1 := by
  classical
  intro p hp
  rw [Finset.mem_powersetCard] at hp
  rcases hp with ⟨hpSub, hpCard⟩
  rw [Finset.card_eq_two] at hpCard
  rcases hpCard with ⟨a, b, hab, hpEq⟩
  subst p
  have haMemPair : a ∈ ({a, b} : Finset Int) := by simp
  have hbMemPair : b ∈ ({a, b} : Finset Int) := by simp
  have haB : a ∈ B := hpSub haMemPair
  have hbB : b ∈ B := hpSub hbMemPair
  have hsum : ({a, b} : Finset Int).sum id = a + b := by
    simp [hab]
  have haOpen := hBopen a haB
  have hbOpen := hBopen b hbB
  have hsumEven : Even (({a, b} : Finset Int).sum id) := by
    rw [hsum]
    exact (hBeven a haB).add (hBeven b hbB)
  rw [hsum, even_iff_two_dvd] at hsumEven
  rcases hsumEven with ⟨k, hk⟩
  rw [hsum]
  simp only [ces75OpenDyadicEvenSumCarrier, Finset.mem_image, Finset.mem_Icc]
  refine ⟨k, ?_, ?_⟩
  · constructor <;> omega
  · omega

/-- The open-dyadic pair-count pigeonhole step up to unordered two-element
sets: enough unordered pairs in an even open dyadic block force three distinct
two-element subsets with one common sum. -/
theorem ces75_three_equal_pair_sums_from_open_dyadic_pair_count
    (B : Finset Int) (n1 : Nat)
    (hBeven : forall x : Int, x ∈ B -> Even x)
    (hBopen : forall x : Int, x ∈ B -> (n1 : Int) < x and x < 2 * (n1 : Int))
    (hpairCount : 2 * (n1 + 1) < (B.powersetCard 2).card) :
    ∃ p q r : Finset Int,
      p ∈ B.powersetCard 2 and q ∈ B.powersetCard 2 and
      r ∈ B.powersetCard 2 and
      p ≠ q and p ≠ r and q ≠ r and
      p.sum id = q.sum id and p.sum id = r.sum id := by
  have hcarrierCount :
      2 * (ces75OpenDyadicEvenSumCarrier n1).card < (B.powersetCard 2).card := by
    have hle := ces75_open_dyadic_even_sum_carrier_card_le n1
    omega
  exact ces75_three_same_pair_sums_of_pair_count B
    (ces75OpenDyadicEvenSumCarrier n1)
    (ces75_pair_sum_mem_open_dyadic_even_sum_carrier B n1 hBeven hBopen)
    hcarrierCount

/-- Unpack the three equal-sum two-element sets from the open-dyadic pair-count
step into six concrete elements of `B`, with pairwise disjointness retained at
the level of the three pairs. -/
theorem ces75_three_disjoint_equal_sum_pairs_from_open_dyadic_pair_count
    (B : Finset Int) (n1 : Nat)
    (hBeven : forall x : Int, x ∈ B -> Even x)
    (hBopen : forall x : Int, x ∈ B -> (n1 : Int) < x and x < 2 * (n1 : Int))
    (hpairCount : 2 * (n1 + 1) < (B.powersetCard 2).card) :
    ∃ a b c d e f : Int,
      a ∈ B and b ∈ B and c ∈ B and d ∈ B and e ∈ B and f ∈ B and
      a ≠ b and c ≠ d and e ≠ f and
      (forall x : Int, x ∈ ({a, b} : Finset Int) -> x ∈ ({c, d} : Finset Int) ->
        False) and
      (forall x : Int, x ∈ ({a, b} : Finset Int) -> x ∈ ({e, f} : Finset Int) ->
        False) and
      (forall x : Int, x ∈ ({c, d} : Finset Int) -> x ∈ ({e, f} : Finset Int) ->
        False) and
      a + b = c + d and a + b = e + f := by
  classical
  rcases ces75_three_equal_pair_sums_from_open_dyadic_pair_count
      B n1 hBeven hBopen hpairCount with
    ⟨p, q, r, hp, hq, hr, hpq, hpr, hqr, hsum_pq, hsum_pr⟩
  rw [Finset.mem_powersetCard] at hp hq hr
  rcases hp with ⟨hpSub, hpCard⟩
  rcases hq with ⟨hqSub, hqCard⟩
  rcases hr with ⟨hrSub, hrCard⟩
  rw [Finset.card_eq_two] at hpCard hqCard hrCard
  rcases hpCard with ⟨a, b, hab, hpEq⟩
  rcases hqCard with ⟨c, d, hcd, hqEq⟩
  rcases hrCard with ⟨e, f, hef, hrEq⟩
  subst p
  subst q
  subst r
  have haB : a ∈ B := hpSub (by simp)
  have hbB : b ∈ B := hpSub (by simp)
  have hcB : c ∈ B := hqSub (by simp)
  have hdB : d ∈ B := hqSub (by simp)
  have heB : e ∈ B := hrSub (by simp)
  have hfB : f ∈ B := hrSub (by simp)
  have hsum_ab_cd : a + b = c + d := by
    simpa [hab, hcd] using hsum_pq
  have hsum_ab_ef : a + b = e + f := by
    simpa [hab, hef] using hsum_pr
  have hpq_disjoint :
      forall x : Int, x ∈ ({a, b} : Finset Int) ->
        x ∈ ({c, d} : Finset Int) -> False :=
    ces75_distinct_card_two_equal_sum_pairs_no_common_mem
      ({a, b} : Finset Int) ({c, d} : Finset Int)
      (by simp [hab]) (by simp [hcd]) hsum_pq hpq
  have hpr_disjoint :
      forall x : Int, x ∈ ({a, b} : Finset Int) ->
        x ∈ ({e, f} : Finset Int) -> False :=
    ces75_distinct_card_two_equal_sum_pairs_no_common_mem
      ({a, b} : Finset Int) ({e, f} : Finset Int)
      (by simp [hab]) (by simp [hef]) hsum_pr hpr
  have hsum_qr : ({c, d} : Finset Int).sum id = ({e, f} : Finset Int).sum id := by
    exact hsum_pq.symm.trans hsum_pr
  have hqr_disjoint :
      forall x : Int, x ∈ ({c, d} : Finset Int) ->
        x ∈ ({e, f} : Finset Int) -> False :=
    ces75_distinct_card_two_equal_sum_pairs_no_common_mem
      ({c, d} : Finset Int) ({e, f} : Finset Int)
      (by simp [hcd]) (by simp [hef]) hsum_qr hqr
  exact ⟨a, b, c, d, e, f,
    haB, hbB, hcB, hdB, heB, hfB,
    hab, hcd, hef, hpq_disjoint, hpr_disjoint, hqr_disjoint,
    hsum_ab_cd, hsum_ab_ef⟩

/-- Three disjoint two-element witness pairs give the full list of six-element
distinctness facts.  This is the small bookkeeping bridge needed before
sorting the witnesses into the final CES75 order. -/
theorem ces75_disjoint_three_pair_witnesses_all_distinct
    (a b c d e f : Int)
    (hab : a ≠ b) (hcd : c ≠ d) (hef : e ≠ f)
    (hpq : forall x : Int, x ∈ ({a, b} : Finset Int) ->
      x ∈ ({c, d} : Finset Int) -> False)
    (hpr : forall x : Int, x ∈ ({a, b} : Finset Int) ->
      x ∈ ({e, f} : Finset Int) -> False)
    (hqr : forall x : Int, x ∈ ({c, d} : Finset Int) ->
      x ∈ ({e, f} : Finset Int) -> False) :
    a ≠ b and a ≠ c and a ≠ d and a ≠ e and a ≠ f and
    b ≠ c and b ≠ d and b ≠ e and b ≠ f and
    c ≠ d and c ≠ e and c ≠ f and d ≠ e and d ≠ f and e ≠ f := by
  have hac : a ≠ c := by
    intro h
    subst c
    exact hpq a (by simp) (by simp)
  have had : a ≠ d := by
    intro h
    subst d
    exact hpq a (by simp) (by simp)
  have hae : a ≠ e := by
    intro h
    subst e
    exact hpr a (by simp) (by simp)
  have haf : a ≠ f := by
    intro h
    subst f
    exact hpr a (by simp) (by simp)
  have hbc : b ≠ c := by
    intro h
    subst c
    exact hpq b (by simp) (by simp)
  have hbd : b ≠ d := by
    intro h
    subst d
    exact hpq b (by simp) (by simp)
  have hbe : b ≠ e := by
    intro h
    subst e
    exact hpr b (by simp) (by simp)
  have hbf : b ≠ f := by
    intro h
    subst f
    exact hpr b (by simp) (by simp)
  have hce : c ≠ e := by
    intro h
    subst e
    exact hqr c (by simp) (by simp)
  have hcf : c ≠ f := by
    intro h
    subst f
    exact hqr c (by simp) (by simp)
  have hde : d ≠ e := by
    intro h
    subst e
    exact hqr d (by simp) (by simp)
  have hdf : d ≠ f := by
    intro h
    subst f
    exact hqr d (by simp) (by simp)
  exact ⟨hab, hac, had, hae, haf, hbc, hbd, hbe, hbf,
    hcd, hce, hcf, hde, hdf, hef⟩

/-- Six witnesses with the full distinctness package really form a six-element
finset. -/
theorem ces75_six_witness_finset_card_of_all_distinct
    (a b c d e f : Int)
    (hab : a ≠ b) (hac : a ≠ c) (had : a ≠ d) (hae : a ≠ e) (haf : a ≠ f)
    (hbc : b ≠ c) (hbd : b ≠ d) (hbe : b ≠ e) (hbf : b ≠ f)
    (hcd : c ≠ d) (hce : c ≠ e) (hcf : c ≠ f)
    (hde : d ≠ e) (hdf : d ≠ f) (hef : e ≠ f) :
    ({a, b, c, d, e, f} : Finset Int).card = 6 := by
  simp [hab, hac, had, hae, haf, hbc, hbd, hbe, hbf, hcd, hce, hcf, hde, hdf, hef]

/-- In a sorted six-tuple, each middle element lies strictly between the two
extremes. -/
theorem ces75_sorted_middle_between_extremes
    (w1 w2 w3 w4 w5 w6 x : Int)
    (hw12 : w1 < w2) (hw23 : w2 < w3) (hw34 : w3 < w4)
    (hw45 : w4 < w5) (hw56 : w5 < w6)
    (hx : x ∈ ({w2, w3, w4, w5} : Finset Int)) :
    w1 < x and x < w6 := by
  simp at hx
  rcases hx with rfl | rfl | rfl | rfl <;> omega

/-- The extremal obstruction behind the CES75 sorting bridge: in a sorted
six-tuple, a sum using the smallest point and a middle point cannot equal a
sum using the largest point and a middle point.  Hence, in any equal-sum
perfect matching, the smallest and largest witnesses must be matched together. -/
theorem ces75_sorted_extreme_middle_pair_sum_ne
    (w1 w2 w3 w4 w5 w6 x y : Int)
    (hw12 : w1 < w2) (hw23 : w2 < w3) (hw34 : w3 < w4)
    (hw45 : w4 < w5) (hw56 : w5 < w6)
    (hx : x ∈ ({w2, w3, w4, w5} : Finset Int))
    (hy : y ∈ ({w2, w3, w4, w5} : Finset Int)) :
    w1 + x ≠ w6 + y := by
  have hxbounds :=
    ces75_sorted_middle_between_extremes w1 w2 w3 w4 w5 w6 x
      hw12 hw23 hw34 hw45 hw56 hx
  have hybounds :=
    ces75_sorted_middle_between_extremes w1 w2 w3 w4 w5 w6 y
      hw12 hw23 hw34 hw45 hw56 hy
  intro hsum
  omega

/-- In the inner sorted four-tuple, each middle element lies strictly between
the two inner extremes. -/
theorem ces75_sorted_inner_middle_between_extremes
    (w2 w3 w4 w5 x : Int)
    (hw23 : w2 < w3) (hw34 : w3 < w4) (hw45 : w4 < w5)
    (hx : x ∈ ({w3, w4} : Finset Int)) :
    w2 < x and x < w5 := by
  simp at hx
  rcases hx with rfl | rfl <;> omega

/-- The second-layer extremal obstruction: after the smallest and largest
witnesses have been paired, the second-smallest and second-largest witnesses
must be paired in any remaining equal-sum matching. -/
theorem ces75_sorted_inner_extreme_middle_pair_sum_ne
    (w2 w3 w4 w5 x y : Int)
    (hw23 : w2 < w3) (hw34 : w3 < w4) (hw45 : w4 < w5)
    (hx : x ∈ ({w3, w4} : Finset Int))
    (hy : y ∈ ({w3, w4} : Finset Int)) :
    w2 + x ≠ w5 + y := by
  have hxbounds :=
    ces75_sorted_inner_middle_between_extremes w2 w3 w4 w5 x
      hw23 hw34 hw45 hx
  have hybounds :=
    ces75_sorted_inner_middle_between_extremes w2 w3 w4 w5 y
      hw23 hw34 hw45 hy
  intro hsum
  omega

/-- Direct package of the pair-count step with the six concrete witnesses made
fully distinct. -/
theorem ces75_three_equal_sum_pairs_all_distinct_from_open_dyadic_pair_count
    (B : Finset Int) (n1 : Nat)
    (hBeven : forall x : Int, x ∈ B -> Even x)
    (hBopen : forall x : Int, x ∈ B -> (n1 : Int) < x and x < 2 * (n1 : Int))
    (hpairCount : 2 * (n1 + 1) < (B.powersetCard 2).card) :
    ∃ a b c d e f : Int,
      a ∈ B and b ∈ B and c ∈ B and d ∈ B and e ∈ B and f ∈ B and
      a ≠ b and a ≠ c and a ≠ d and a ≠ e and a ≠ f and
      b ≠ c and b ≠ d and b ≠ e and b ≠ f and
      c ≠ d and c ≠ e and c ≠ f and d ≠ e and d ≠ f and e ≠ f and
      a + b = c + d and a + b = e + f := by
  rcases ces75_three_disjoint_equal_sum_pairs_from_open_dyadic_pair_count
      B n1 hBeven hBopen hpairCount with
    ⟨a, b, c, d, e, f,
      haB, hbB, hcB, hdB, heB, hfB,
      hab, hcd, hef, hpq, hpr, hqr, hsum_ab_cd, hsum_ab_ef⟩
  have hdist :=
    ces75_disjoint_three_pair_witnesses_all_distinct
      a b c d e f hab hcd hef hpq hpr hqr
  exact ⟨a, b, c, d, e, f,
    haB, hbB, hcB, hdB, heB, hfB,
    hdist.1, hdist.2.1, hdist.2.2.1, hdist.2.2.2.1, hdist.2.2.2.2.1,
    hdist.2.2.2.2.2.1, hdist.2.2.2.2.2.2.1,
    hdist.2.2.2.2.2.2.2.1, hdist.2.2.2.2.2.2.2.2.1,
    hdist.2.2.2.2.2.2.2.2.2.1,
    hdist.2.2.2.2.2.2.2.2.2.2.1,
    hdist.2.2.2.2.2.2.2.2.2.2.2.1,
    hdist.2.2.2.2.2.2.2.2.2.2.2.2.1,
    hdist.2.2.2.2.2.2.2.2.2.2.2.2.2.1,
    hdist.2.2.2.2.2.2.2.2.2.2.2.2.2.2,
    hsum_ab_cd, hsum_ab_ef⟩

/-- A fixed-point-free involution pairing a sorted six-element set at one
common sum must pair its elements symmetrically. -/
theorem ces75_sorted_symmetric_pair_sums_of_mate
    (S : Finset Int) (mate : Int -> Int) (s : Int)
    (w1 w2 w3 w4 w5 w6 : Int)
    (hw12 : w1 < w2) (hw23 : w2 < w3) (hw34 : w3 < w4)
    (hw45 : w4 < w5) (hw56 : w5 < w6)
    (hset : S = {w1, w2, w3, w4, w5, w6})
    (hmate_mem : forall x : Int, x ∈ S -> mate x ∈ S)
    (hmate_ne : forall x : Int, x ∈ S -> mate x ≠ x)
    (hmate_inv : forall x : Int, x ∈ S -> mate (mate x) = x)
    (hmate_sum : forall x : Int, x ∈ S -> x + mate x = s) :
    w1 + w6 = w2 + w5 and w2 + w5 = w3 + w4 := by
  have hw1S : w1 ∈ S := by rw [hset]; simp
  have hw2S : w2 ∈ S := by rw [hset]; simp
  have hw3S : w3 ∈ S := by rw [hset]; simp
  have hw5S : w5 ∈ S := by rw [hset]; simp
  have hw6S : w6 ∈ S := by rw [hset]; simp
  have mate_cases (x : Int) (hx : x ∈ S) :
      mate x = w1 or mate x = w2 or mate x = w3 or
        mate x = w4 or mate x = w5 or mate x = w6 := by
    have hm := hmate_mem x hx
    rw [hset] at hm
    simpa only [Finset.mem_insert, Finset.mem_singleton] using hm
  have hm1eq6 : mate w1 = w6 := by
    by_contra hm1ne6
    have hm1mid : w2 ≤ mate w1 and mate w1 ≤ w5 := by
      rcases mate_cases w1 hw1S with h | h | h | h | h | h
      · exact False.elim ((hmate_ne w1 hw1S) h)
      · omega
      · omega
      · omega
      · omega
      · exact False.elim (hm1ne6 h)
    have hm6ne1 : mate w6 ≠ w1 := by
      intro h
      have heq : w6 = mate w1 := by
        calc
          w6 = mate (mate w6) := (hmate_inv w6 hw6S).symm
          _ = mate w1 := congrArg mate h
      exact hm1ne6 heq.symm
    have hm6mid : w2 ≤ mate w6 and mate w6 ≤ w5 := by
      rcases mate_cases w6 hw6S with h | h | h | h | h | h
      · exact False.elim (hm6ne1 h)
      · omega
      · omega
      · omega
      · omega
      · exact False.elim ((hmate_ne w6 hw6S) h)
    have hs1 := hmate_sum w1 hw1S
    have hs6 := hmate_sum w6 hw6S
    omega
  have hm6eq1 : mate w6 = w1 := by
    have h := congrArg mate hm1eq6
    rw [hmate_inv w1 hw1S] at h
    exact h.symm
  have hm2eq5 : mate w2 = w5 := by
    by_contra hm2ne5
    have hm2ne1 : mate w2 ≠ w1 := by
      intro h
      have hi := congrArg mate h
      rw [hmate_inv w2 hw2S, hm1eq6] at hi
      omega
    have hm2ne6 : mate w2 ≠ w6 := by
      intro h
      have hi := congrArg mate h
      rw [hmate_inv w2 hw2S, hm6eq1] at hi
      omega
    have hm2mid : mate w2 = w3 or mate w2 = w4 := by
      rcases mate_cases w2 hw2S with h | h | h | h | h | h
      · exact False.elim (hm2ne1 h)
      · exact False.elim ((hmate_ne w2 hw2S) h)
      · exact Or.inl h
      · exact Or.inr h
      · exact False.elim (hm2ne5 h)
      · exact False.elim (hm2ne6 h)
    have hm5ne1 : mate w5 ≠ w1 := by
      intro h
      have hi := congrArg mate h
      rw [hmate_inv w5 hw5S, hm1eq6] at hi
      omega
    have hm5ne2 : mate w5 ≠ w2 := by
      intro h
      have hi := congrArg mate h
      rw [hmate_inv w5 hw5S] at hi
      exact hm2ne5 hi.symm
    have hm5ne6 : mate w5 ≠ w6 := by
      intro h
      have hi := congrArg mate h
      rw [hmate_inv w5 hw5S, hm6eq1] at hi
      omega
    have hm5mid : mate w5 = w3 or mate w5 = w4 := by
      rcases mate_cases w5 hw5S with h | h | h | h | h | h
      · exact False.elim (hm5ne1 h)
      · exact False.elim (hm5ne2 h)
      · exact Or.inl h
      · exact Or.inr h
      · exact False.elim ((hmate_ne w5 hw5S) h)
      · exact False.elim (hm5ne6 h)
    have hs2 := hmate_sum w2 hw2S
    have hs5 := hmate_sum w5 hw5S
    rcases hm2mid with h | h <;> rcases hm5mid with h' | h' <;> omega
  have hm5eq2 : mate w5 = w2 := by
    have h := congrArg mate hm2eq5
    rw [hmate_inv w2 hw2S] at h
    exact h.symm
  have hm3eq4 : mate w3 = w4 := by
    rcases mate_cases w3 hw3S with h | h | h | h | h | h
    · have hi := congrArg mate h
      rw [hmate_inv w3 hw3S, hm1eq6] at hi
      omega
    · have hi := congrArg mate h
      rw [hmate_inv w3 hw3S, hm2eq5] at hi
      omega
    · exact False.elim ((hmate_ne w3 hw3S) h)
    · exact h
    · have hi := congrArg mate h
      rw [hmate_inv w3 hw3S, hm5eq2] at hi
      omega
    · have hi := congrArg mate h
      rw [hmate_inv w3 hw3S, hm6eq1] at hi
      omega
  have hs1 := hmate_sum w1 hw1S
  have hs2 := hmate_sum w2 hw2S
  have hs3 := hmate_sum w3 hw3S
  constructor <;> omega

/-- If three disjoint equal-sum pairs are written in increasing order, the
outer, next-outer, and middle points are the three equal-sum pairs. -/
theorem ces75_sorted_symmetric_pair_sums_of_equal_pair_partition
    (a b c d e f w1 w2 w3 w4 w5 w6 : Int)
    (hab : a ≠ b) (hac : a ≠ c) (had : a ≠ d) (hae : a ≠ e) (haf : a ≠ f)
    (hbc : b ≠ c) (hbd : b ≠ d) (hbe : b ≠ e) (hbf : b ≠ f)
    (hcd : c ≠ d) (hce : c ≠ e) (hcf : c ≠ f)
    (hde : d ≠ e) (hdf : d ≠ f) (hef : e ≠ f)
    (hw12 : w1 < w2) (hw23 : w2 < w3) (hw34 : w3 < w4)
    (hw45 : w4 < w5) (hw56 : w5 < w6)
    (hset : ({a, b, c, d, e, f} : Finset Int) = {w1, w2, w3, w4, w5, w6})
    (hsum_ab_cd : a + b = c + d) (hsum_ab_ef : a + b = e + f) :
    w1 + w6 = w2 + w5 and w2 + w5 = w3 + w4 := by
  let S : Finset Int := {a, b, c, d, e, f}
  let mate : Int -> Int := fun x =>
    if x = a then b else if x = b then a else
    if x = c then d else if x = d then c else
    if x = e then f else e
  have hba : b ≠ a := hab.symm
  have hca : c ≠ a := hac.symm
  have hda : d ≠ a := had.symm
  have hea : e ≠ a := hae.symm
  have hfa : f ≠ a := haf.symm
  have hcb : c ≠ b := hbc.symm
  have hdb : d ≠ b := hbd.symm
  have heb : e ≠ b := hbe.symm
  have hfb : f ≠ b := hbf.symm
  have hdc : d ≠ c := hcd.symm
  have hec : e ≠ c := hce.symm
  have hfc : f ≠ c := hcf.symm
  have hed : e ≠ d := hde.symm
  have hfd : f ≠ d := hdf.symm
  have hfe : f ≠ e := hef.symm
  apply ces75_sorted_symmetric_pair_sums_of_mate S mate (a + b)
      w1 w2 w3 w4 w5 w6 hw12 hw23 hw34 hw45 hw56
      (by simpa [S] using hset)
  · intro x hx
    simp only [S, Finset.mem_insert, Finset.mem_singleton] at hx ⊢
    rcases hx with rfl | rfl | rfl | rfl | rfl | rfl <;>
      simp [mate, *]
  · intro x hx
    simp only [S, Finset.mem_insert, Finset.mem_singleton] at hx
    rcases hx with rfl | rfl | rfl | rfl | rfl | rfl <;>
      simp [mate, *]
  · intro x hx
    simp only [S, Finset.mem_insert, Finset.mem_singleton] at hx
    rcases hx with rfl | rfl | rfl | rfl | rfl | rfl <;>
      simp [mate, *]
  · intro x hx
    simp only [S, Finset.mem_insert, Finset.mem_singleton] at hx
    rcases hx with rfl | rfl | rfl | rfl | rfl | rfl <;>
      simp [mate, *] <;> omega

/-- Sort the six concrete endpoints supplied by the triple-pair pigeonhole
step and expose the symmetric equal-sum pairing. -/
theorem ces75_sorted_symmetric_pairs_from_open_dyadic_pair_count
    (B : Finset Int) (n1 : Nat)
    (hBeven : forall x : Int, x ∈ B -> Even x)
    (hBopen : forall x : Int, x ∈ B -> (n1 : Int) < x and x < 2 * (n1 : Int))
    (hpairCount : 2 * (n1 + 1) < (B.powersetCard 2).card) :
    ∃ w1 w2 w3 w4 w5 w6 : Int,
      w1 ∈ B and w2 ∈ B and w3 ∈ B and w4 ∈ B and w5 ∈ B and w6 ∈ B and
      w1 < w2 and w2 < w3 and w3 < w4 and w4 < w5 and w5 < w6 and
      w1 + w6 = w2 + w5 and w2 + w5 = w3 + w4 := by
  classical
  rcases ces75_three_equal_sum_pairs_all_distinct_from_open_dyadic_pair_count
      B n1 hBeven hBopen hpairCount with
    ⟨a, b, c, d, e, f, haB, hbB, hcB, hdB, heB, hfB,
      hab, hac, had, hae, haf, hbc, hbd, hbe, hbf,
      hcd, hce, hcf, hde, hdf, hef, hsum_ab_cd, hsum_ab_ef⟩
  let S : Finset Int := {a, b, c, d, e, f}
  have hScard : S.card = 6 := by
    exact ces75_six_witness_finset_card_of_all_distinct
      a b c d e f hab hac had hae haf hbc hbd hbe hbf
        hcd hce hcf hde hdf hef
  let w : Fin 6 -> Int := S.orderEmbOfFin hScard
  have hwmem (i : Fin 6) : w i ∈ S := by
    exact Finset.orderEmbOfFin_mem S hScard i
  have hwlt {i j : Fin 6} (hij : i < j) : w i < w j := by
    exact (S.orderEmbOfFin hScard).strictMono hij
  have hw12 : w 0 < w 1 := hwlt (by decide)
  have hw23 : w 1 < w 2 := hwlt (by decide)
  have hw34 : w 2 < w 3 := hwlt (by decide)
  have hw45 : w 3 < w 4 := hwlt (by decide)
  have hw56 : w 4 < w 5 := hwlt (by decide)
  have hWsub : ({w 0, w 1, w 2, w 3, w 4, w 5} : Finset Int) ⊆ S := by
    intro x hx
    simp only [Finset.mem_insert, Finset.mem_singleton] at hx
    rcases hx with rfl | rfl | rfl | rfl | rfl | rfl <;> apply hwmem
  have hWcard : ({w 0, w 1, w 2, w 3, w 4, w 5} : Finset Int).card = 6 := by
    apply ces75_six_witness_finset_card_of_all_distinct <;> omega
  have hWeq : ({w 0, w 1, w 2, w 3, w 4, w 5} : Finset Int) = S := by
    exact (Finset.subset_iff_eq_of_card_le (by omega)).mp hWsub
  have hsums := ces75_sorted_symmetric_pair_sums_of_equal_pair_partition
    a b c d e f (w 0) (w 1) (w 2) (w 3) (w 4) (w 5)
    hab hac had hae haf hbc hbd hbe hbf hcd hce hcf hde hdf hef
    hw12 hw23 hw34 hw45 hw56 (by simpa [S] using hWeq.symm)
    hsum_ab_cd hsum_ab_ef
  have hSB : S ⊆ B := by
    intro x hx
    simp only [S, Finset.mem_insert, Finset.mem_singleton] at hx
    rcases hx with rfl | rfl | rfl | rfl | rfl | rfl <;> assumption
  exact ⟨w 0, w 1, w 2, w 3, w 4, w 5,
    hSB (hwmem 0), hSB (hwmem 1), hSB (hwmem 2),
    hSB (hwmem 3), hSB (hwmem 4), hSB (hwmem 5),
    hw12, hw23, hw34, hw45, hw56, hsums.1, hsums.2⟩

/-- The finite pair-count stage of the CES75 open-dyadic extraction. -/
theorem ces75_open_dyadic_even_equal_sum_six_pair_count_stage
    (A B : Finset Int) (n1 : Nat)
    (hBA : B ⊆ A)
    (hBeven : forall x : Int, x ∈ B -> Even x)
    (hBopen : forall x : Int, x ∈ B -> (n1 : Int) < x and x < 2 * (n1 : Int))
    (hpairCount : 2 * (n1 + 1) < B.card * (B.card - 1) / 2) :
    ∃ (z1 z2 z3 z4 z5 z6 : Int),
      z1 ∈ A and z2 ∈ A and z3 ∈ A and
      z4 ∈ A and z5 ∈ A and z6 ∈ A and
      Even z1 and Even z2 and Even z3 and
      Even z4 and Even z5 and Even z6 and
      z1 + z2 = z3 + z4 and
      z3 + z4 = z5 + z6 and
      (n1 : Int) < z5 and z5 < z3 and z3 < z1 and
      z1 < z2 and z2 < z4 and z4 < z6 and
      z6 < 2 * (n1 : Int) := by
  classical
  have hpowersetCount : 2 * (n1 + 1) < (B.powersetCard 2).card := by
    rw [Finset.card_powersetCard, Nat.choose_two_right]
    exact hpairCount
  rcases ces75_sorted_symmetric_pairs_from_open_dyadic_pair_count
      B n1 hBeven hBopen hpowersetCount with
    ⟨w1, w2, w3, w4, w5, w6,
      hw1B, hw2B, hw3B, hw4B, hw5B, hw6B,
      hw12, hw23, hw34, hw45, hw56, hs12, hs23⟩
  exact ⟨w3, w4, w2, w5, w1, w6,
    hBA hw3B, hBA hw4B, hBA hw2B, hBA hw5B, hBA hw1B, hBA hw6B,
    hBeven w3 hw3B, hBeven w4 hw4B, hBeven w2 hw2B,
    hBeven w5 hw5B, hBeven w1 hw1B, hBeven w6 hw6B,
    hs23.symm, hs12.symm,
    (hBopen w1 hw1B).1, hw12, hw23, hw34, hw45, hw56,
    (hBopen w6 hw6B).2⟩

theorem ces75_open_dyadic_even_equal_sum_six_pos
    (A B : Finset Int) (n1 : Nat)
    (hn1pos : 0 < n1)
    (hBA : B ⊆ A)
    (hBeven : forall x : Int, x ∈ B -> Even x)
    (hBopen : forall x : Int, x ∈ B -> (n1 : Int) < x and x < 2 * (n1 : Int))
    (hBcard : 3 * Real.sqrt (n1 : Real) <= (B.card : Real)) :
    ∃ (z1 z2 z3 z4 z5 z6 : Int),
      z1 ∈ A and z2 ∈ A and z3 ∈ A and
      z4 ∈ A and z5 ∈ A and z6 ∈ A and
      Even z1 and Even z2 and Even z3 and
      Even z4 and Even z5 and Even z6 and
      z1 + z2 = z3 + z4 and
      z3 + z4 = z5 + z6 and
      (n1 : Int) < z5 and z5 < z3 and z3 < z1 and
      z1 < z2 and z2 < z4 and z4 < z6 and
      z6 < 2 * (n1 : Int) := by
  have hn1nonneg : (0 : Real) <= (n1 : Real) := by positivity
  have hsqrtNonneg : (0 : Real) <= Real.sqrt (n1 : Real) :=
    ces75_local_sqrt_nonneg (n1 : Real)
  have hsqrtSq :
      (n1 : Real) <= Real.sqrt (n1 : Real) * Real.sqrt (n1 : Real) :=
    ces75_local_le_sqrt_mul_self (n1 : Real) hn1nonneg
  by_cases hn1one : n1 = 1
  · subst n1
    have hBempty : B = ∅ := by
      apply Finset.eq_empty_iff_forall_notMem.mpr
      intro x hx
      have hxopen := hBopen x hx
      norm_num at hxopen
      omega
    subst B
    norm_num at hsqrtNonneg hsqrtSq hBcard
  · have hn1two : 2 <= n1 := by omega
    have hsqCard :
        9 * (n1 : Real) <= (B.card : Real) * (B.card : Real) := by
      nlinarith [sq_nonneg (3 * Real.sqrt (n1 : Real) - (B.card : Real))]
    have hcardRealGtFour : (4 : Real) < (B.card : Real) := by
      by_contra hnot
      have hle : (B.card : Real) <= 4 := le_of_not_gt hnot
      have hn1twoReal : (2 : Real) <= (n1 : Real) := by
        exact_mod_cast hn1two
      have hsquareLe : (B.card : Real) * (B.card : Real) <= 4 * 4 :=
        mul_self_le_mul_self (by positivity) hle
      nlinarith
    have hcardFive : 5 <= B.card := by
      exact_mod_cast hcardRealGtFour
    have hcardRealFive : (5 : Real) <= (B.card : Real) := by
      exact_mod_cast hcardFive
    have haux :
        (0 : Real) <= ((B.card : Real) - 5) * (5 * (B.card : Real) + 16) := by
      exact mul_nonneg (by nlinarith) (by nlinarith)
    have hmulReal :
        (4 : Real) * ((n1 : Real) + 1) <
          (B.card : Real) * ((B.card : Real) - 1) := by
      nlinarith
    have hmulNat : 4 * (n1 + 1) < B.card * (B.card - 1) := by
      have hcastSub :
          ((B.card - 1 : Nat) : Real) = (B.card : Real) - 1 := by
        rw [Nat.cast_sub (by omega : 1 <= B.card)]
        norm_num
      rw [← hcastSub] at hmulReal
      exact_mod_cast hmulReal
    have hpairCount : 2 * (n1 + 1) < B.card * (B.card - 1) / 2 := by
      rcases Nat.even_mul_pred_self B.card with ⟨k, hk⟩
      rw [hk] at hmulNat ⊢
      omega
    exact ces75_open_dyadic_even_equal_sum_six_pair_count_stage
      A B n1 hBA hBeven hBopen hpairCount

lemma ces75_centered_window_partner_mem
    (c x R : Int)
    (hx : x ∈ Finset.Icc (c - R) (c + R)) :
    2 * c - x ∈ Finset.Icc (c - R) (c + R) := by
  simp only [Finset.mem_Icc] at hx ⊢
  omega

lemma ces75_centered_window_partner_ne_of_ne_center
    (c x : Int) (hx : x ≠ c) :
    x ≠ 2 * c - x := by
  omega

lemma ces75_centered_window_partner_sum
    (c x : Int) :
    x + (2 * c - x) = 2 * c := by
  ring

lemma ces75_centered_window_partner_same_parity
    (c x : Int) :
    Even ((2 * c - x) - x) := by
  refine ⟨c - x, ?_⟩
  ring

/-- The one-endpoint, lower-half, parity-filtered CES75 final-window
candidate set. -/
def ces75LeftHalfCandidates (c : Int) (t : Nat) : Finset Int :=
  {x ∈ Finset.Ico (c - 20 * (t : Int)) c |
    x ≡ c - 20 * (t : Int) [ZMOD 2]}

/-- The one-endpoint, lower-half CES75 final-window candidate set with an
explicit selected endpoint parity.  This matches the paper's final paragraph:
the selected parity is opposite to the parity of the four old witnesses, and
need not be the parity of the center `c = z5 / 2`. -/
def ces75LeftHalfCandidatesWithParity (c : Int) (t : Nat) (q : Int) : Finset Int :=
  {x ∈ Finset.Ico (c - 20 * (t : Int)) c | x ≡ q [ZMOD 2]}

/-- Missing elements of `A` in `[1,2n]` lying in one fixed parity class. -/
def ces75MissingParitySet (A : Finset Int) (n : Nat) (p : Int) : Finset Int :=
  {y ∈ Finset.Icc (1 : Int) (2 * (n : Int)) | y ∉ A ∧ y ≡ p [ZMOD 2]}

lemma ces75_missing_parity_set_mem
    {A : Finset Int} {n : Nat} {p y : Int}
    (hyrange : y ∈ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hyA : y ∉ A)
    (hyparity : y ≡ p [ZMOD 2]) :
    y ∈ ces75MissingParitySet A n p := by
  simp [ces75MissingParitySet, hyrange, hyA, hyparity]

lemma ces75_centered_window_card_int
    (c R : Int) (hR : 0 ≤ R) :
    ((Finset.Icc (c - R) (c + R)).card : Int) = 2 * R + 1 := by
  rw [Int.card_Icc_of_le]
  · ring
  · omega

lemma ces75_centered_left_half_window_card_int
    (c R : Int) (hR : 0 ≤ R) :
    ((Finset.Ico (c - R) c).card : Int) = R := by
  rw [Int.card_Ico_of_le]
  · ring
  · omega

lemma ces75_left_half_window_lower_parity_card
    (c : Int) (t : Nat) :
    (({x ∈ Finset.Ico (c - 20 * (t : Int)) c |
      x ≡ c - 20 * (t : Int) [ZMOD 2]}).card : Int) = 10 * (t : Int) := by
  rw [Int.Ico_filter_modEq_card (c - 20 * (t : Int)) c (by norm_num)
    (c - 20 * (t : Int))]
  have hceil_arg_right :
      (((c : Rat) - ((c - 20 * (t : Int) : Int) : Rat)) / ((2 : Int) : Rat)) =
        ((10 * (t : Int) : Int) : Rat) := by
    norm_num
    ring
  have hceil_arg_left :
      ((((c - 20 * (t : Int) : Int) : Rat) -
        ((c - 20 * (t : Int) : Int) : Rat)) / ((2 : Int) : Rat)) = 0 := by
    ring
  rw [hceil_arg_right, hceil_arg_left]
  rw [Int.ceil_intCast]
  norm_num

lemma ces75_left_half_window_lower_parity_card_nat
    (c : Int) (t : Nat) :
    ({x ∈ Finset.Ico (c - 20 * (t : Int)) c |
      x ≡ c - 20 * (t : Int) [ZMOD 2]}).card = 10 * t := by
  exact_mod_cast ces75_left_half_window_lower_parity_card c t

lemma ces75_left_half_window_selected_parity_card
    (c q : Int) (t : Nat) :
    (({x ∈ Finset.Ico (c - 20 * (t : Int)) c |
      x ≡ q [ZMOD 2]}).card : Int) = 10 * (t : Int) := by
  rw [Int.Ico_filter_modEq_card (c - 20 * (t : Int)) c (by norm_num) q]
  have hshift :
      ((((c - 20 * (t : Int) : Int) : Rat) - (q : Rat)) / ((2 : Int) : Rat)) =
        (((c - q : Int) : Rat) / ((2 : Int) : Rat)) -
          ((10 * (t : Int) : Int) : Rat) := by
    norm_num
    ring
  rw [hshift]
  rw [Int.ceil_sub_intCast]
  norm_num

lemma ces75_left_half_window_selected_parity_card_nat
    (c q : Int) (t : Nat) :
    ({x ∈ Finset.Ico (c - 20 * (t : Int)) c |
      x ≡ q [ZMOD 2]}).card = 10 * t := by
  exact_mod_cast ces75_left_half_window_selected_parity_card c q t

lemma ces75_left_half_candidates_card
    (c : Int) (t : Nat) :
    (ces75LeftHalfCandidates c t).card = 10 * t := by
  simpa [ces75LeftHalfCandidates] using
    ces75_left_half_window_lower_parity_card_nat c t

lemma ces75_left_half_candidates_with_parity_card
    (c q : Int) (t : Nat) :
    (ces75LeftHalfCandidatesWithParity c t q).card = 10 * t := by
  simpa [ces75LeftHalfCandidatesWithParity] using
    ces75_left_half_window_selected_parity_card_nat c q t

lemma ces75_left_half_candidates_ten_t_le_card
    (c : Int) (t : Nat) :
    10 * t <= (ces75LeftHalfCandidates c t).card := by
  rw [ces75_left_half_candidates_card]

lemma ces75_left_half_candidates_with_parity_ten_t_le_card
    (c q : Int) (t : Nat) :
    10 * t <= (ces75LeftHalfCandidatesWithParity c t q).card := by
  rw [ces75_left_half_candidates_with_parity_card]

lemma ces75_left_half_candidates_mem_Ico
    {c x : Int} {t : Nat}
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    x ∈ Finset.Ico (c - 20 * (t : Int)) c := by
  have hx' :
      (c ≤ x + 20 * (t : Int) ∧ x < c) ∧
        x ≡ c - 20 * (t : Int) [ZMOD 2] := by
    simpa [ces75LeftHalfCandidates] using hx
  simpa [Finset.mem_Ico] using hx'.1

lemma ces75_left_half_candidates_lt_center
    {c x : Int} {t : Nat}
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    x < c := by
  exact (Finset.mem_Ico.mp (ces75_left_half_candidates_mem_Ico hx)).2

lemma ces75_left_half_candidates_mem_centered_window
    (c x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    x ∈ Finset.Icc (c - 20 * (t : Int)) (c + 20 * (t : Int)) := by
  have hxIco := ces75_left_half_candidates_mem_Ico hx
  simp only [Finset.mem_Ico] at hxIco
  simp only [Finset.mem_Icc]
  omega

lemma ces75_left_half_candidates_partner_mem_centered_window
    (c x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    2 * c - x ∈ Finset.Icc (c - 20 * (t : Int)) (c + 20 * (t : Int)) := by
  exact ces75_centered_window_partner_mem c x (20 * (t : Int))
    (ces75_left_half_candidates_mem_centered_window c x t hx)

lemma ces75_left_half_candidates_partner_mem_right_half
    (c x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    2 * c - x ∈ Finset.Ioc c (c + 20 * (t : Int)) := by
  have hxIco := ces75_left_half_candidates_mem_Ico hx
  simp only [Finset.mem_Ico] at hxIco
  simp only [Finset.mem_Ioc]
  omega

lemma ces75_left_half_candidates_ne_center
    (c x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    x ≠ c := by
  have hxlt := ces75_left_half_candidates_lt_center hx
  omega

lemma ces75_left_half_candidates_ne_partner
    (c x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    x ≠ 2 * c - x := by
  exact ces75_centered_window_partner_ne_of_ne_center c x
    (ces75_left_half_candidates_ne_center c x t hx)

lemma ces75_left_half_candidates_ne_reflection
    (c z x : Int) (t : Nat)
    (hz : z = 2 * c)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    x ≠ z - x := by
  subst z
  exact ces75_left_half_candidates_ne_partner c x t hx

lemma ces75_left_half_candidates_modEq_lower
    (c x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    x ≡ c - 20 * (t : Int) [ZMOD 2] := by
  have hx' :
      (c ≤ x + 20 * (t : Int) ∧ x < c) ∧
        x ≡ c - 20 * (t : Int) [ZMOD 2] := by
    simpa [ces75LeftHalfCandidates] using hx
  exact hx'.2

lemma ces75_left_half_candidates_modEq_center
    (c x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    x ≡ c [ZMOD 2] := by
  have hxlower := ces75_left_half_candidates_modEq_lower c x t hx
  have hlower_center : c - 20 * (t : Int) ≡ c [ZMOD 2] := by
    rw [Int.modEq_iff_dvd]
    refine ⟨10 * (t : Int), ?_⟩
    ring
  exact hxlower.trans hlower_center

lemma ces75_left_half_candidates_reflection_modEq_center
    (c z x : Int) (t : Nat)
    (hz : z = 2 * c)
    (hx : x ∈ ces75LeftHalfCandidates c t) :
    z - x ≡ c [ZMOD 2] := by
  subst z
  have hxcenter := ces75_left_half_candidates_modEq_center c x t hx
  rw [Int.modEq_iff_dvd] at hxcenter ⊢
  have hneg : 2 ∣ -(c - x) := Int.dvd_neg.mpr hxcenter
  convert hneg using 1
  ring

lemma ces75_left_half_candidates_with_parity_mem_Ico
    {c q x : Int} {t : Nat}
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    x ∈ Finset.Ico (c - 20 * (t : Int)) c := by
  have hx' :
      (c ≤ x + 20 * (t : Int) ∧ x < c) ∧ x ≡ q [ZMOD 2] := by
    simpa [ces75LeftHalfCandidatesWithParity] using hx
  simpa [Finset.mem_Ico] using hx'.1

lemma ces75_left_half_candidates_with_parity_lt_center
    {c q x : Int} {t : Nat}
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    x < c := by
  exact (Finset.mem_Ico.mp (ces75_left_half_candidates_with_parity_mem_Ico hx)).2

lemma ces75_left_half_candidates_with_parity_mem_centered_window
    (c q x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    x ∈ Finset.Icc (c - 20 * (t : Int)) (c + 20 * (t : Int)) := by
  have hxIco := ces75_left_half_candidates_with_parity_mem_Ico hx
  simp only [Finset.mem_Ico] at hxIco
  simp only [Finset.mem_Icc]
  omega

lemma ces75_left_half_candidates_with_parity_partner_mem_centered_window
    (c q x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    2 * c - x ∈ Finset.Icc (c - 20 * (t : Int)) (c + 20 * (t : Int)) := by
  exact ces75_centered_window_partner_mem c x (20 * (t : Int))
    (ces75_left_half_candidates_with_parity_mem_centered_window c q x t hx)

lemma ces75_left_half_candidates_with_parity_partner_mem_right_half
    (c q x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    2 * c - x ∈ Finset.Ioc c (c + 20 * (t : Int)) := by
  have hxIco := ces75_left_half_candidates_with_parity_mem_Ico hx
  simp only [Finset.mem_Ico] at hxIco
  simp only [Finset.mem_Ioc]
  omega

lemma ces75_left_half_candidates_with_parity_ne_center
    (c q x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    x ≠ c := by
  have hxlt := ces75_left_half_candidates_with_parity_lt_center hx
  omega

lemma ces75_left_half_candidates_with_parity_ne_partner
    (c q x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    x ≠ 2 * c - x := by
  exact ces75_centered_window_partner_ne_of_ne_center c x
    (ces75_left_half_candidates_with_parity_ne_center c q x t hx)

lemma ces75_left_half_candidates_with_parity_ne_reflection
    (c z q x : Int) (t : Nat)
    (hz : z = 2 * c)
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    x ≠ z - x := by
  subst z
  exact ces75_left_half_candidates_with_parity_ne_partner c q x t hx

lemma ces75_left_half_candidates_with_parity_modEq
    (c q x : Int) (t : Nat)
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    x ≡ q [ZMOD 2] := by
  have hx' :
      (c ≤ x + 20 * (t : Int) ∧ x < c) ∧ x ≡ q [ZMOD 2] := by
    simpa [ces75LeftHalfCandidatesWithParity] using hx
  exact hx'.2

lemma ces75_left_half_candidates_with_parity_reflection_modEq
    (c z q x : Int) (t : Nat)
    (hz : z = 2 * c)
    (hx : x ∈ ces75LeftHalfCandidatesWithParity c t q) :
    z - x ≡ q [ZMOD 2] := by
  subst z
  have hxq := ces75_left_half_candidates_with_parity_modEq c q x t hx
  rw [Int.modEq_iff_dvd] at hxq ⊢
  rcases hxq with ⟨k, hk⟩
  refine ⟨q - c - k, ?_⟩
  calc
    q - (2 * c - x) = -(q - x) + 2 * (q - c) := by ring
    _ = -(2 * k) + 2 * (q - c) := by rw [hk]
    _ = 2 * (q - c - k) := by ring

lemma ces75_final_window_pair_exists_paper_window
    (A C M : Finset ℤ) (b : Fin 4 → ℤ) (z : ℤ) (t : ℕ)
    (hCcard : 8 * t < C.card)
    (hMcard : M.card ≤ t)
    (hCdistinct :
      ∀ x ∈ C, x ≠ z - x ∧ ∀ i : Fin 4, x ≠ b i ∧ z - x ≠ b i)
    (hcover :
      ∀ x ∈ C,
        (∃ i : Fin 4, b i + x ∉ A ∨ b i + (z - x) ∉ A) →
          ∃ y ∈ M, ∃ i : Fin 4,
            y = b i + x ∨ y = b i + (z - x))
    (hfiber :
      ∀ y ∈ M,
        ({x ∈ C | ∃ i : Fin 4,
          y = b i + x ∨ y = b i + (z - x)}).card ≤ 8) :
    ∃ b5 b6 : ℤ,
      b5 ∈ C ∧ b6 = z - b5 ∧ b5 ≠ b6 ∧
        (∀ i : Fin 4, b5 ≠ b i ∧ b6 ≠ b i) ∧
        ∀ i : Fin 4, b i + b5 ∈ A ∧ b i + b6 ∈ A := by
  classical
  let fiber : ℤ → Finset ℤ := fun y =>
    C.filter fun x => ∃ i : Fin 4, y = b i + x ∨ y = b i + (z - x)
  let bad : Finset ℤ := C.filter fun x =>
    ∃ y ∈ M, ∃ i : Fin 4, y = b i + x ∨ y = b i + (z - x)
  have hbad_subset_union : bad ⊆ M.biUnion fiber := by
    intro x hx
    simp [bad, fiber] at hx ⊢
    rcases hx with ⟨hxC, y, hyM, i, hi⟩
    exact ⟨y, hyM, hxC, i, hi⟩
  have hbad_card_le_sum :
      bad.card ≤ ∑ y ∈ M, (fiber y).card := by
    calc
      bad.card ≤ (M.biUnion fiber).card := Finset.card_le_card hbad_subset_union
      _ ≤ ∑ y ∈ M, (fiber y).card := Finset.card_biUnion_le
  have hbad_card_le : bad.card ≤ 8 * t := by
    calc
      bad.card ≤ ∑ y ∈ M, (fiber y).card := hbad_card_le_sum
      _ ≤ ∑ _y ∈ M, (8 : ℕ) := by
        exact Finset.sum_le_sum fun y hy => by
          simpa [fiber] using hfiber y hy
      _ = 8 * M.card := by
        rw [Finset.sum_const_nat (s := M) (m := 8) (f := fun _ : ℤ => 8)
          (fun _ _ => rfl)]
        exact Nat.mul_comm M.card 8
      _ ≤ 8 * t := Nat.mul_le_mul_left 8 hMcard
  have hbad_card_lt_C : bad.card < C.card := lt_of_le_of_lt hbad_card_le hCcard
  obtain ⟨x, hxC, hxnotbad⟩ :=
    Finset.exists_mem_notMem_of_card_lt_card hbad_card_lt_C
  have hx_not_covered :
      ¬ ∃ y ∈ M, ∃ i : Fin 4, y = b i + x ∨ y = b i + (z - x) := by
    intro hxcover
    exact hxnotbad (by simpa [bad, hxC] using hxcover)
  have hno_missing :
      ¬ ∃ i : Fin 4, b i + x ∉ A ∨ b i + (z - x) ∉ A := by
    intro hmissing
    exact hx_not_covered (hcover x hxC hmissing)
  have hAall : ∀ i : Fin 4, b i + x ∈ A ∧ b i + (z - x) ∈ A := by
    intro i
    have hnot : ¬ (b i + x ∉ A ∨ b i + (z - x) ∉ A) := by
      intro hi
      exact hno_missing ⟨i, hi⟩
    constructor
    · by_contra hnotin
      exact hnot (Or.inl hnotin)
    · by_contra hnotin
      exact hnot (Or.inr hnotin)
  rcases hCdistinct x hxC with ⟨hxdistinct, hx_avoid⟩
  exact ⟨x, z - x, hxC, rfl, hxdistinct, hx_avoid, hAall⟩

lemma ces75_final_window_pair_exists_with_bad_endpoint_bounds
    (A C : Finset ℤ) (b : Fin 4 → ℤ) (z : ℤ) (t : ℕ)
    (hCcard : 8 * t < C.card)
    (hCdistinct :
      ∀ x ∈ C, x ≠ z - x ∧ ∀ i : Fin 4, x ≠ b i ∧ z - x ≠ b i)
    (hleft_bad_card :
      ∀ i : Fin 4, (C.filter fun x => b i + x ∉ A).card ≤ t)
    (hright_bad_card :
      ∀ i : Fin 4, (C.filter fun x => b i + (z - x) ∉ A).card ≤ t) :
    ∃ b5 b6 : ℤ,
      b5 ∈ C ∧ b6 = z - b5 ∧ b5 ≠ b6 ∧
        (∀ i : Fin 4, b5 ≠ b i ∧ b6 ≠ b i) ∧
        ∀ i : Fin 4, b i + b5 ∈ A ∧ b i + b6 ∈ A := by
  classical
  let leftBad : Fin 4 → Finset ℤ := fun i =>
    C.filter fun x => b i + x ∉ A
  let rightBad : Fin 4 → Finset ℤ := fun i =>
    C.filter fun x => b i + (z - x) ∉ A
  let badFor : Fin 4 → Finset ℤ := fun i => leftBad i ∪ rightBad i
  let bad : Finset ℤ := C.filter fun x =>
    ∃ i : Fin 4, b i + x ∉ A ∨ b i + (z - x) ∉ A
  have hbad_subset_union :
      bad ⊆ (Finset.univ : Finset (Fin 4)).biUnion badFor := by
    intro x hx
    simp only [bad, Finset.mem_filter] at hx
    rcases hx with ⟨hxC, i, hi | hi⟩
    · exact Finset.mem_biUnion.mpr
        ⟨i, Finset.mem_univ i, by
          simp [badFor, leftBad, rightBad, hxC, hi]⟩
    · exact Finset.mem_biUnion.mpr
        ⟨i, Finset.mem_univ i, by
          simp [badFor, leftBad, rightBad, hxC, hi]⟩
  have hbadFor_card : ∀ i : Fin 4, (badFor i).card ≤ 2 * t := by
    intro i
    calc
      (badFor i).card ≤ (leftBad i).card + (rightBad i).card := by
        simpa [badFor] using Finset.card_union_le (leftBad i) (rightBad i)
      _ ≤ t + t := Nat.add_le_add
        (by simpa [leftBad] using hleft_bad_card i)
        (by simpa [rightBad] using hright_bad_card i)
      _ = 2 * t := by omega
  have hbad_card_le : bad.card ≤ 8 * t := by
    calc
      bad.card ≤ ((Finset.univ : Finset (Fin 4)).biUnion badFor).card :=
        Finset.card_le_card hbad_subset_union
      _ ≤ ∑ i ∈ (Finset.univ : Finset (Fin 4)), (badFor i).card :=
        Finset.card_biUnion_le
      _ ≤ ∑ _i ∈ (Finset.univ : Finset (Fin 4)), (2 * t) := by
        exact Finset.sum_le_sum fun i _hi => hbadFor_card i
      _ = 8 * t := by
        simp
        omega
  have hbad_card_lt_C : bad.card < C.card := lt_of_le_of_lt hbad_card_le hCcard
  obtain ⟨x, hxC, hxnotbad⟩ :=
    Finset.exists_mem_notMem_of_card_lt_card hbad_card_lt_C
  have hno_missing :
      ¬ ∃ i : Fin 4, b i + x ∉ A ∨ b i + (z - x) ∉ A := by
    intro hmissing
    exact hxnotbad (by simpa [bad, hxC] using hmissing)
  have hAall : ∀ i : Fin 4, b i + x ∈ A ∧ b i + (z - x) ∈ A := by
    intro i
    have hnot : ¬ (b i + x ∉ A ∨ b i + (z - x) ∉ A) := by
      intro hi
      exact hno_missing ⟨i, hi⟩
    constructor
    · by_contra hnotin
      exact hnot (Or.inl hnotin)
    · by_contra hnotin
      exact hnot (Or.inr hnotin)
  rcases hCdistinct x hxC with ⟨hxdistinct, hx_avoid⟩
  exact ⟨x, z - x, hxC, rfl, hxdistinct, hx_avoid, hAall⟩

theorem ces75_final_window_fiber_card_le_eight
    (C : Finset Int) (b : Fin 4 -> Int) (z y : Int) :
    ({x ∈ C | exists i : Fin 4,
      y = b i + x or y = b i + (z - x)}).card <= 8 := by
  classical
  let candidates : Finset Int :=
    ((Finset.univ : Finset (Fin 4)).image fun i => y - b i) ∪
      ((Finset.univ : Finset (Fin 4)).image fun i => z + b i - y)
  have hsubset :
      ({x ∈ C | exists i : Fin 4,
        y = b i + x or y = b i + (z - x)}) ⊆ candidates := by
    intro x hx
    simp only [Finset.mem_filter] at hx
    rcases hx with ⟨_hxC, i, h | h⟩
    · have hxval : y - b i = x := by omega
      have hmem_left : x ∈ ((Finset.univ : Finset (Fin 4)).image fun i => y - b i) := by
        exact Finset.mem_image.mpr ⟨i, Finset.mem_univ i, hxval⟩
      have hmem :
          x ∈ (((Finset.univ : Finset (Fin 4)).image fun i => y - b i) ∪
            ((Finset.univ : Finset (Fin 4)).image fun i => z + b i - y)) := by
        exact Finset.mem_union.mpr (Or.inl hmem_left)
      simpa [candidates] using hmem
    · have hxval : z + b i - y = x := by omega
      have hmem_right :
          x ∈ ((Finset.univ : Finset (Fin 4)).image fun i => z + b i - y) := by
        exact Finset.mem_image.mpr ⟨i, Finset.mem_univ i, hxval⟩
      have hmem :
          x ∈ (((Finset.univ : Finset (Fin 4)).image fun i => y - b i) ∪
            ((Finset.univ : Finset (Fin 4)).image fun i => z + b i - y)) := by
        exact Finset.mem_union.mpr (Or.inr hmem_right)
      simpa [candidates] using hmem
  calc
    ({x ∈ C | exists i : Fin 4,
      y = b i + x or y = b i + (z - x)}).card ≤ candidates.card :=
        Finset.card_le_card hsubset
    _ ≤ ((Finset.univ : Finset (Fin 4)).image fun i => y - b i).card +
        ((Finset.univ : Finset (Fin 4)).image fun i => z + b i - y).card := by
      simpa [candidates] using Finset.card_union_le
        ((Finset.univ : Finset (Fin 4)).image fun i => y - b i)
        ((Finset.univ : Finset (Fin 4)).image fun i => z + b i - y)
    _ ≤ (Finset.univ : Finset (Fin 4)).card +
        (Finset.univ : Finset (Fin 4)).card := by
      exact Nat.add_le_add Finset.card_image_le Finset.card_image_le
    _ = 8 := by
      rw [Finset.card_fin]

lemma ces75_final_window_pair_exists_without_hfiber
    (A C M : Finset ℤ) (b : Fin 4 → ℤ) (z : ℤ) (t : ℕ)
    (hCcard : 8 * t < C.card)
    (hMcard : M.card ≤ t)
    (hCdistinct :
      ∀ x ∈ C, x ≠ z - x ∧ ∀ i : Fin 4, x ≠ b i ∧ z - x ≠ b i)
    (hcover :
      ∀ x ∈ C,
        (∃ i : Fin 4, b i + x ∉ A ∨ b i + (z - x) ∉ A) →
          ∃ y ∈ M, ∃ i : Fin 4,
            y = b i + x ∨ y = b i + (z - x)) :
    ∃ b5 b6 : ℤ,
      b5 ∈ C ∧ b6 = z - b5 ∧ b5 ≠ b6 ∧
        (∀ i : Fin 4, b5 ≠ b i ∧ b6 ≠ b i) ∧
        ∀ i : Fin 4, b i + b5 ∈ A ∧ b i + b6 ∈ A := by
  exact ces75_final_window_pair_exists_paper_window A C M b z t
    hCcard hMcard hCdistinct hcover
    (by
      intro y _hy
      exact ces75_final_window_fiber_card_le_eight C b z y)

lemma ces75_final_window_pair_exists_with_missing_set
    (A C M : Finset Int) (b : Fin 4 -> Int) (z : Int) (t : Nat)
    (hCcard : 8 * t < C.card)
    (hMcard : M.card <= t)
    (hCdistinct :
      forall x, x ∈ C -> x ≠ z - x and
        forall i : Fin 4, x ≠ b i and z - x ≠ b i)
    (hMleft :
      forall x, x ∈ C -> forall i : Fin 4, b i + x ∉ A -> b i + x ∈ M)
    (hMright :
      forall x, x ∈ C -> forall i : Fin 4,
        b i + (z - x) ∉ A -> b i + (z - x) ∈ M) :
    ∃ b5 b6 : Int,
      b5 ∈ C ∧ b6 = z - b5 ∧ b5 ≠ b6 ∧
        (∀ i : Fin 4, b5 ≠ b i ∧ b6 ≠ b i) ∧
        ∀ i : Fin 4, b i + b5 ∈ A ∧ b i + b6 ∈ A := by
  exact ces75_final_window_pair_exists_without_hfiber A C M b z t
    hCcard hMcard hCdistinct
    (by
      intro x hxC hmissing
      rcases hmissing with ⟨i, hi | hi⟩
      · exact ⟨b i + x, hMleft x hxC i hi, i, Or.inl rfl⟩
      · exact ⟨b i + (z - x), hMright x hxC i hi, i, Or.inr rfl⟩)

set_option linter.unnecessarySimpa false in
set_option linter.unreachableTactic false in
set_option linter.unusedTactic false in
theorem ces75_final_window_extend_four_to_six_paper_window
    (A C M : Finset Int) (b : Fin 4 -> Int) (z : Int) (t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hCcard : 8 * t < C.card)
    (hMcard : M.card <= t)
    (hCdistinct :
      forall x, x ∈ C -> x != z - x and
        forall i : Fin 4, x != b i and z - x != b i)
    (hcover :
      forall x, x ∈ C ->
        (exists i : Fin 4, b i + x ∉ A or b i + (z - x) ∉ A) ->
          exists y, y ∈ M and exists i : Fin 4,
            y = b i + x or y = b i + (z - x))
    (hfiber :
      forall y, y ∈ M ->
        ({x ∈ C | exists i : Fin 4,
          y = b i + x or y = b i + (z - x)}).card <= 8) :
    HasPairwiseSums A 6 := by
  classical
  have hCdistinct_ne :
      ∀ x ∈ C, x ≠ z - x ∧ ∀ i : Fin 4, x ≠ b i ∧ z - x ≠ b i := by
    intro x hxC
    rcases hCdistinct x hxC with ⟨hx, hxb⟩
    constructor
    · intro h
      rw [h] at hx
      simp at hx
      exact hx h.symm
    · intro i
      rcases hxb i with ⟨hxi, hzxi⟩
      constructor
      · intro h
        rw [h] at hxi
        simp at hxi
      · intro h
        rw [h] at hzxi
        simp at hzxi
  obtain ⟨b5, b6, _hb5C, hb6, hb56, havoid, hnew⟩ :=
    ces75_final_window_pair_exists_paper_window A C M b z t
      hCcard hMcard hCdistinct_ne hcover hfiber
  let B : Fin 6 -> Int := ![b 0, b 1, b 2, b 3, b5, b6]
  refine ⟨B, ?_, ?_⟩
  · intro i j hij
    fin_cases i <;> fin_cases j <;>
      simp [B] at hij ⊢
    all_goals try
      first
      | have hfin := hb4_inj hij
        simpa using hfin
      | have hfin := hb4_inj hij.symm
        simpa using hfin.symm
      | exact (havoid 0).1 hij
      | exact (havoid 1).1 hij
      | exact (havoid 2).1 hij
      | exact (havoid 3).1 hij
      | exact (havoid 0).1 hij.symm
      | exact (havoid 1).1 hij.symm
      | exact (havoid 2).1 hij.symm
      | exact (havoid 3).1 hij.symm
      | exact (havoid 0).2 hij
      | exact (havoid 1).2 hij
      | exact (havoid 2).2 hij
      | exact (havoid 3).2 hij
      | exact (havoid 0).2 hij.symm
      | exact (havoid 1).2 hij.symm
      | exact (havoid 2).2 hij.symm
      | exact (havoid 3).2 hij.symm
      | exact hb56 hij
      | exact hb56 hij.symm
  · intro i j hij
    fin_cases i <;> fin_cases j <;>
      simp [B] at hij ⊢
    · exact hb4_sum 0 1 (by decide)
    · exact hb4_sum 0 2 (by decide)
    · exact hb4_sum 0 3 (by decide)
    · exact (hnew 0).1
    · exact (hnew 0).2
    · exact hb4_sum 1 2 (by decide)
    · exact hb4_sum 1 3 (by decide)
    · exact (hnew 1).1
    · exact (hnew 1).2
    · exact hb4_sum 2 3 (by decide)
    · exact (hnew 2).1
    · exact (hnew 2).2
    · exact (hnew 3).1
    · exact (hnew 3).2
    · simpa [hb6, add_comm] using hzA

set_option linter.unnecessarySimpa false in
set_option linter.unreachableTactic false in
set_option linter.unusedTactic false in
theorem ces75_final_window_extend_four_to_six_with_bad_endpoint_bounds
    (A C : Finset Int) (b : Fin 4 -> Int) (z : Int) (t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hCcard : 8 * t < C.card)
    (hCdistinct :
      forall x, x ∈ C -> x ≠ z - x and
        forall i : Fin 4, x ≠ b i and z - x ≠ b i)
    (hleft_bad_card :
      forall i : Fin 4, (C.filter fun x => b i + x ∉ A).card <= t)
    (hright_bad_card :
      forall i : Fin 4, (C.filter fun x => b i + (z - x) ∉ A).card <= t) :
    HasPairwiseSums A 6 := by
  classical
  obtain ⟨b5, b6, _hb5C, hb6, hb56, havoid, hnew⟩ :=
    ces75_final_window_pair_exists_with_bad_endpoint_bounds A C b z t
      hCcard hCdistinct hleft_bad_card hright_bad_card
  let B : Fin 6 -> Int := ![b 0, b 1, b 2, b 3, b5, b6]
  refine ⟨B, ?_, ?_⟩
  · intro i j hij
    fin_cases i <;> fin_cases j <;>
      simp [B] at hij ⊢
    all_goals try
      first
      | have hfin := hb4_inj hij
        simpa using hfin
      | have hfin := hb4_inj hij.symm
        simpa using hfin.symm
      | exact (havoid 0).1 hij
      | exact (havoid 1).1 hij
      | exact (havoid 2).1 hij
      | exact (havoid 3).1 hij
      | exact (havoid 0).1 hij.symm
      | exact (havoid 1).1 hij.symm
      | exact (havoid 2).1 hij.symm
      | exact (havoid 3).1 hij.symm
      | exact (havoid 0).2 hij
      | exact (havoid 1).2 hij
      | exact (havoid 2).2 hij
      | exact (havoid 3).2 hij
      | exact (havoid 0).2 hij.symm
      | exact (havoid 1).2 hij.symm
      | exact (havoid 2).2 hij.symm
      | exact (havoid 3).2 hij.symm
      | exact hb56 hij
      | exact hb56 hij.symm
  · intro i j hij
    fin_cases i <;> fin_cases j <;>
      simp [B] at hij ⊢
    · exact hb4_sum 0 1 (by decide)
    · exact hb4_sum 0 2 (by decide)
    · exact hb4_sum 0 3 (by decide)
    · exact (hnew 0).1
    · exact (hnew 0).2
    · exact hb4_sum 1 2 (by decide)
    · exact hb4_sum 1 3 (by decide)
    · exact (hnew 1).1
    · exact (hnew 1).2
    · exact hb4_sum 2 3 (by decide)
    · exact (hnew 2).1
    · exact (hnew 2).2
    · exact (hnew 3).1
    · exact (hnew 3).2
    · simpa [hb6, add_comm] using hzA

theorem ces75_final_window_extend_four_to_six_without_hfiber
    (A C M : Finset Int) (b : Fin 4 -> Int) (z : Int) (t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hCcard : 8 * t < C.card)
    (hMcard : M.card <= t)
    (hCdistinct :
      forall x, x ∈ C -> x != z - x and
        forall i : Fin 4, x != b i and z - x != b i)
    (hcover :
      forall x, x ∈ C ->
        (exists i : Fin 4, b i + x ∉ A or b i + (z - x) ∉ A) ->
          exists y, y ∈ M and exists i : Fin 4,
            y = b i + x or y = b i + (z - x)) :
    HasPairwiseSums A 6 := by
  exact ces75_final_window_extend_four_to_six_paper_window A C M b z t
    hb4_inj hb4_sum hzA hCcard hMcard hCdistinct hcover
    (by
      intro y _hy
      exact ces75_final_window_fiber_card_le_eight C b z y)

theorem ces75_final_window_extend_four_to_six_with_missing_set
    (A C M : Finset Int) (b : Fin 4 -> Int) (z : Int) (t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hCcard : 8 * t < C.card)
    (hMcard : M.card <= t)
    (hCdistinct :
      forall x, x ∈ C -> x != z - x and
        forall i : Fin 4, x != b i and z - x != b i)
    (hMleft :
      forall x, x ∈ C -> forall i : Fin 4, b i + x ∉ A -> b i + x ∈ M)
    (hMright :
      forall x, x ∈ C -> forall i : Fin 4,
        b i + (z - x) ∉ A -> b i + (z - x) ∈ M) :
    HasPairwiseSums A 6 := by
  exact ces75_final_window_extend_four_to_six_without_hfiber A C M b z t
    hb4_inj hb4_sum hzA hCcard hMcard hCdistinct
    (by
      intro x hxC hmissing
      rcases hmissing with ⟨i, hi | hi⟩
      · exact ⟨b i + x, hMleft x hxC i hi, i, Or.inl rfl⟩
      · exact ⟨b i + (z - x), hMright x hxC i hi, i, Or.inr rfl⟩)

theorem ces75_final_window_extend_four_to_six_with_ten_t_choices
    (A C M : Finset Int) (b : Fin 4 -> Int) (z : Int) (t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (htpos : 0 < t)
    (hCcard10 : 10 * t <= C.card)
    (hMcard : M.card <= t)
    (hCdistinct :
      forall x, x ∈ C -> x != z - x and
        forall i : Fin 4, x != b i and z - x != b i)
    (hMleft :
      forall x, x ∈ C -> forall i : Fin 4, b i + x ∉ A -> b i + x ∈ M)
    (hMright :
      forall x, x ∈ C -> forall i : Fin 4,
        b i + (z - x) ∉ A -> b i + (z - x) ∈ M) :
    HasPairwiseSums A 6 := by
  have hCcard : 8 * t < C.card := by
    omega
  exact ces75_final_window_extend_four_to_six_with_missing_set A C M b z t
    hb4_inj hb4_sum hzA hCcard hMcard hCdistinct hMleft hMright

theorem ces75_final_window_extend_four_to_six_with_left_half_candidates
    (A M : Finset Int) (b : Fin 4 -> Int) (c z : Int) (t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hz : z = 2 * c)
    (htpos : 0 < t)
    (hMcard : M.card <= t)
    (havoid :
      forall x, x ∈ ces75LeftHalfCandidates c t ->
        forall i : Fin 4, x != b i and z - x != b i)
    (hMleft :
      forall x, x ∈ ces75LeftHalfCandidates c t ->
        forall i : Fin 4, b i + x ∉ A -> b i + x ∈ M)
    (hMright :
      forall x, x ∈ ces75LeftHalfCandidates c t ->
        forall i : Fin 4, b i + (z - x) ∉ A -> b i + (z - x) ∈ M) :
    HasPairwiseSums A 6 := by
  exact
    ces75_final_window_extend_four_to_six_with_ten_t_choices A
      (ces75LeftHalfCandidates c t) M b z t
      hb4_inj hb4_sum hzA htpos
      (ces75_left_half_candidates_ten_t_le_card c t) hMcard
      (by
        intro x hx
        have hxne : x ≠ z - x :=
          ces75_left_half_candidates_ne_reflection c z x t hz hx
        exact ⟨by simpa using (bne_iff_ne.mpr hxne), havoid x hx⟩)
      hMleft hMright

theorem ces75_final_window_extend_four_to_six_with_missing_parity_set
    (A : Finset Int) (b : Fin 4 -> Int) (c z p : Int) (n t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hz : z = 2 * c)
    (htpos : 0 < t)
    (hMcard : (ces75MissingParitySet A n p).card <= t)
    (havoid :
      forall x, x ∈ ces75LeftHalfCandidates c t ->
        forall i : Fin 4, x != b i and z - x != b i)
    (hleft_range :
      forall x, x ∈ ces75LeftHalfCandidates c t -> forall i : Fin 4,
        b i + x ∉ A -> b i + x ∈ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hleft_parity :
      forall x, x ∈ ces75LeftHalfCandidates c t -> forall i : Fin 4,
        b i + x ∉ A -> b i + x ≡ p [ZMOD 2])
    (hright_range :
      forall x, x ∈ ces75LeftHalfCandidates c t -> forall i : Fin 4,
        b i + (z - x) ∉ A -> b i + (z - x) ∈ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hright_parity :
      forall x, x ∈ ces75LeftHalfCandidates c t -> forall i : Fin 4,
        b i + (z - x) ∉ A -> b i + (z - x) ≡ p [ZMOD 2]) :
    HasPairwiseSums A 6 := by
  exact
    ces75_final_window_extend_four_to_six_with_left_half_candidates A
      (ces75MissingParitySet A n p) b c z t
      hb4_inj hb4_sum hzA hz htpos hMcard havoid
      (by
        intro x hx i hnot
        exact ces75_missing_parity_set_mem
          (hleft_range x hx i hnot) hnot (hleft_parity x hx i hnot))
      (by
        intro x hx i hnot
        exact ces75_missing_parity_set_mem
          (hright_range x hx i hnot) hnot (hright_parity x hx i hnot))

theorem ces75_final_window_missing_parity_source_package
    (A : Finset Int) (b : Fin 4 -> Int) (c z p : Int) (n t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hz : z = 2 * c)
    (htpos : 0 < t)
    (hMcard : (ces75MissingParitySet A n p).card <= t)
    (havoid :
      forall x, x ∈ ces75LeftHalfCandidates c t ->
        forall i : Fin 4, x != b i and z - x != b i)
    (hleft_range :
      forall x, x ∈ ces75LeftHalfCandidates c t -> forall i : Fin 4,
        b i + x ∉ A -> b i + x ∈ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hleft_parity :
      forall x, x ∈ ces75LeftHalfCandidates c t -> forall i : Fin 4,
        b i + x ∉ A -> b i + x ≡ p [ZMOD 2])
    (hright_range :
      forall x, x ∈ ces75LeftHalfCandidates c t -> forall i : Fin 4,
        b i + (z - x) ∉ A -> b i + (z - x) ∈ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hright_parity :
      forall x, x ∈ ces75LeftHalfCandidates c t -> forall i : Fin 4,
        b i + (z - x) ∉ A -> b i + (z - x) ≡ p [ZMOD 2]) :
    HasPairwiseSums A 6 := by
  exact
    ces75_final_window_extend_four_to_six_with_missing_parity_set A b c z p n t
      hb4_inj hb4_sum hzA hz htpos hMcard havoid
      hleft_range hleft_parity hright_range hright_parity

theorem ces75_final_window_missing_parity_source_from_center_margin
    (A : Finset Int) (b : Fin 4 -> Int) (c z p : Int) (n t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hz : z = 2 * c)
    (htpos : 0 < t)
    (hMcard : (ces75MissingParitySet A n p).card <= t)
    (hcenter_range : forall i : Fin 4,
      b i + c ∈ Finset.Icc
        (1 + 20 * (t : Int))
        (2 * (n : Int) - 20 * (t : Int)))
    (hprior_parity_sep : forall i : Fin 4, ¬ (b i ≡ c [ZMOD 2]))
    (hcross_center_parity : forall i : Fin 4, b i + c ≡ p [ZMOD 2]) :
    HasPairwiseSums A 6 := by
  exact
    ces75_final_window_extend_four_to_six_with_missing_parity_set A b c z p n t
      hb4_inj hb4_sum hzA hz htpos hMcard
      (by
        intro x hx i
        have hxcenter := ces75_left_half_candidates_modEq_center c x t hx
        have hrefcenter :=
          ces75_left_half_candidates_reflection_modEq_center c z x t hz hx
        have hxne : x ≠ b i := by
          intro h
          exact hprior_parity_sep i (by simpa [h] using hxcenter)
        have hrefne : z - x ≠ b i := by
          intro h
          exact hprior_parity_sep i (by simpa [h] using hrefcenter)
        exact ⟨by simpa using (bne_iff_ne.mpr hxne),
          by simpa using (bne_iff_ne.mpr hrefne)⟩)
      (by
        intro x hx i _hnot
        have hxIco := ces75_left_half_candidates_mem_Ico hx
        have hcenter := hcenter_range i
        simp only [Finset.mem_Ico] at hxIco
        simp only [Finset.mem_Icc] at hcenter ⊢
        omega)
      (by
        intro x hx i _hnot
        exact (ces75_left_half_candidates_modEq_center c x t hx).add_left (b i) |>.trans
          (hcross_center_parity i))
      (by
        intro x hx i _hnot
        subst z
        have hxIco := ces75_left_half_candidates_mem_Ico hx
        have hcenter := hcenter_range i
        simp only [Finset.mem_Ico] at hxIco
        simp only [Finset.mem_Icc] at hcenter ⊢
        omega)
      (by
        intro x hx i _hnot
        exact (ces75_left_half_candidates_reflection_modEq_center c z x t hz hx).add_left
          (b i) |>.trans (hcross_center_parity i))

theorem ces75_final_window_center_margin_source_package
    (A : Finset Int) (b : Fin 4 -> Int) (c z p : Int) (n t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hz : z = 2 * c)
    (htpos : 0 < t)
    (hMcard : (ces75MissingParitySet A n p).card <= t)
    (hcenter_range : forall i : Fin 4,
      b i + c ∈ Finset.Icc
        (1 + 20 * (t : Int))
        (2 * (n : Int) - 20 * (t : Int)))
    (hprior_parity_sep : forall i : Fin 4, ¬ (b i ≡ c [ZMOD 2]))
    (hcross_center_parity : forall i : Fin 4, b i + c ≡ p [ZMOD 2]) :
    HasPairwiseSums A 6 := by
  exact
    ces75_final_window_missing_parity_source_from_center_margin A b c z p n t
      hb4_inj hb4_sum hzA hz htpos hMcard hcenter_range
      hprior_parity_sep hcross_center_parity

theorem ces75_final_window_left_half_bad_endpoint_source_package
    (A : Finset Int) (b : Fin 4 -> Int) (c z : Int) (t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hz : z = 2 * c)
    (htpos : 0 < t)
    (hprior_parity_sep : forall i : Fin 4, ¬ (b i ≡ c [ZMOD 2]))
    (hleft_bad_card :
      forall i : Fin 4,
        ((ces75LeftHalfCandidates c t).filter fun x => b i + x ∉ A).card <= t)
    (hright_bad_card :
      forall i : Fin 4,
        ((ces75LeftHalfCandidates c t).filter fun x =>
          b i + (z - x) ∉ A).card <= t) :
    HasPairwiseSums A 6 := by
  have hCcard : 8 * t < (ces75LeftHalfCandidates c t).card := by
    have hten := ces75_left_half_candidates_ten_t_le_card c t
    omega
  exact
    ces75_final_window_extend_four_to_six_with_bad_endpoint_bounds A
      (ces75LeftHalfCandidates c t) b z t
      hb4_inj hb4_sum hzA hCcard
      (by
        intro x hx
        have hxne : x ≠ z - x :=
          ces75_left_half_candidates_ne_reflection c z x t hz hx
        constructor
        · exact hxne
        · intro i
          have hxcenter := ces75_left_half_candidates_modEq_center c x t hx
          have hrefcenter :=
            ces75_left_half_candidates_reflection_modEq_center c z x t hz hx
          constructor
          · intro h
            exact hprior_parity_sep i (by simpa [h] using hxcenter)
          · intro h
            exact hprior_parity_sep i (by simpa [h] using hrefcenter))
      hleft_bad_card hright_bad_card

theorem ces75_final_window_left_half_selected_parity_bad_endpoint_source_package
    (A : Finset Int) (b : Fin 4 -> Int) (c z q : Int) (t : Nat)
    (hb4_inj : Function.Injective b)
    (hb4_sum : forall i j : Fin 4, i < j -> b i + b j ∈ A)
    (hzA : z ∈ A)
    (hz : z = 2 * c)
    (htpos : 0 < t)
    (hprior_parity_sep : forall i : Fin 4, ¬ (b i ≡ q [ZMOD 2]))
    (hleft_bad_card :
      forall i : Fin 4,
        ((ces75LeftHalfCandidatesWithParity c t q).filter fun x =>
          b i + x ∉ A).card <= t)
    (hright_bad_card :
      forall i : Fin 4,
        ((ces75LeftHalfCandidatesWithParity c t q).filter fun x =>
          b i + (z - x) ∉ A).card <= t) :
    HasPairwiseSums A 6 := by
  have hCcard : 8 * t < (ces75LeftHalfCandidatesWithParity c t q).card := by
    have hten := ces75_left_half_candidates_with_parity_ten_t_le_card c q t
    omega
  exact
    ces75_final_window_extend_four_to_six_with_bad_endpoint_bounds A
      (ces75LeftHalfCandidatesWithParity c t q) b z t
      hb4_inj hb4_sum hzA hCcard
      (by
        intro x hx
        have hxne : x ≠ z - x :=
          ces75_left_half_candidates_with_parity_ne_reflection c z q x t hz hx
        constructor
        · exact hxne
        · intro i
          have hxq := ces75_left_half_candidates_with_parity_modEq c q x t hx
          have hrefq :=
            ces75_left_half_candidates_with_parity_reflection_modEq c z q x t hz hx
          constructor
          · intro h
            exact hprior_parity_sep i (by simpa [h] using hxq)
          · intro h
            exact hprior_parity_sep i (by simpa [h] using hrefq))
      hleft_bad_card hright_bad_card

theorem ces75_dense_even_open_dyadic_interval :
    ∃ Ndyadic : Nat, ∀ (A Ecent : Finset Int) (n t : Nat),
      Ndyadic ≤ n →
      A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)) →
      Ecent =
        A.filter (fun x =>
          Even x ∧ 40 * (t : Int) ≤ x ∧
            x ≤ 2 * (n : Int) - 40 * (t : Int)) →
      (t : Real) < (n : Real) / 100 →
      t ≤ 2 * Ecent.card →
      12 * Real.sqrt (n : Real) < (Ecent.card : Real) →
      ∃ (n1 : Nat) (B : Finset Int),
        0 < n1 ∧
        B = Ecent.filter (fun x =>
          (n1 : Int) < x ∧ x < 2 * (n1 : Int)) ∧
        3 * Real.sqrt (n1 : Real) ≤ (B.card : Real) := by
  classical
  refine ⟨4356, ?_⟩
  intro A Ecent n t hn hA hEcent _htn _htcard hEcard
  have hn98 : 98 ≤ n := by omega
  have hEcentIcc : Ecent ⊆ Finset.Icc (1 : Int) (2 * (n : Int)) := by
    rw [hEcent]
    exact (Finset.filter_subset _ A).trans hA
  have hnotSmall : ¬ ∀ u : Nat, 0 < u →
      ((Ecent.filter (fun x =>
        (u : Int) < x ∧ x < 2 * (u : Int))).card : Real) <
        3 * Real.sqrt (u : Real) := by
    intro hsmall
    have hglobal :=
      ces75_open_dyadic_global_card_lt Ecent n hn98 hEcentIcc hsmall
    have hsnonneg := ces75_local_sqrt_nonneg (n : Real)
    have hsquare :=
      ces75_local_le_sqrt_mul_self (n : Real) (by positivity)
    have hnReal : (4356 : Real) ≤ (n : Real) := by exact_mod_cast hn
    have hs66 : (66 : Real) ≤ Real.sqrt (n : Real) := by
      nlinarith
    nlinarith
  push_neg at hnotSmall
  rcases hnotSmall with ⟨n1, hn1, hlarge⟩
  refine ⟨n1, Ecent.filter (fun x =>
    (n1 : Int) < x ∧ x < 2 * (n1 : Int)), hn1, rfl, ?_⟩
  exact hlarge

theorem CES75ResidualCentralEvenToOrderedEqualSumSixSourceClaim :
    ∃ Nces : Nat, ∀ (A Ecent : Finset Int) (n t : Nat),
      Nces ≤ n →
      A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)) →
      Ecent =
        A.filter (fun x =>
          Even x ∧ 40 * (t : Int) ≤ x ∧
            x ≤ 2 * (n : Int) - 40 * (t : Int)) →
      (t : Real) < (n : Real) / 100 →
      t ≤ 2 * Ecent.card →
      12 * Real.sqrt (n : Real) < (Ecent.card : Real) →
      ∃ (n1 : Nat) (z1 z2 z3 z4 z5 z6 : Int),
        z1 ∈ A ∧ z2 ∈ A ∧ z3 ∈ A ∧
        z4 ∈ A ∧ z5 ∈ A ∧ z6 ∈ A ∧
        Even z1 ∧ Even z2 ∧ Even z3 ∧
        Even z4 ∧ Even z5 ∧ Even z6 ∧
        z1 + z2 = z3 + z4 ∧
        z3 + z4 = z5 + z6 ∧
        (n1 : Int) < z5 ∧ z5 < z3 ∧ z3 < z1 ∧
        z1 < z2 ∧ z2 < z4 ∧ z4 < z6 ∧
        z6 < 2 * (n1 : Int) := by
  classical
  rcases ces75_dense_even_open_dyadic_interval with ⟨Nces, hdyadic⟩
  refine ⟨Nces, ?_⟩
  intro A Ecent n t hn hA hEcent htn htcard hEcard
  rcases hdyadic A Ecent n t hn hA hEcent htn htcard hEcard with
    ⟨n1, B, hn1pos, hB, hBcard⟩
  have hBA : B ⊆ A := by
    intro x hxB
    rw [hB] at hxB
    have hxEcent : x ∈ Ecent := (Finset.mem_filter.mp hxB).1
    rw [hEcent] at hxEcent
    exact (Finset.mem_filter.mp hxEcent).1
  have hBeven : ∀ x : Int, x ∈ B → Even x := by
    intro x hxB
    rw [hB] at hxB
    have hxEcent : x ∈ Ecent := (Finset.mem_filter.mp hxB).1
    rw [hEcent] at hxEcent
    exact (Finset.mem_filter.mp hxEcent).2.1
  have hBopen : ∀ x : Int, x ∈ B →
      (n1 : Int) < x ∧ x < 2 * (n1 : Int) := by
    intro x hxB
    rw [hB] at hxB
    exact (Finset.mem_filter.mp hxB).2
  rcases ces75_open_dyadic_even_equal_sum_six_pos
      A B n1 hn1pos hBA hBeven hBopen hBcard with
    ⟨z1, z2, z3, z4, z5, z6, hz⟩
  exact ⟨n1, z1, z2, z3, z4, z5, z6, hz⟩

theorem CES75ResidualCentralEvenToOrderedEqualSumSixCentralSourceClaim :
    ∃ Nces : Nat, ∀ (A Ecent : Finset Int) (n t : Nat),
      Nces ≤ n →
      A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)) →
      Ecent =
        A.filter (fun x =>
          Even x ∧ 40 * (t : Int) ≤ x ∧
            x ≤ 2 * (n : Int) - 40 * (t : Int)) →
      (t : Real) < (n : Real) / 100 →
      t ≤ 2 * Ecent.card →
      12 * Real.sqrt (n : Real) < (Ecent.card : Real) →
      ∃ (n1 : Nat) (z1 z2 z3 z4 z5 z6 : Int),
        z1 ∈ Ecent ∧ z2 ∈ Ecent ∧ z3 ∈ Ecent ∧
        z4 ∈ Ecent ∧ z5 ∈ Ecent ∧ z6 ∈ Ecent ∧
        Even z1 ∧ Even z2 ∧ Even z3 ∧
        Even z4 ∧ Even z5 ∧ Even z6 ∧
        z1 + z2 = z3 + z4 ∧
        z3 + z4 = z5 + z6 ∧
        (n1 : Int) < z5 ∧ z5 < z3 ∧ z3 < z1 ∧
        z1 < z2 ∧ z2 < z4 ∧ z4 < z6 ∧
        z6 < 2 * (n1 : Int) := by
  classical
  rcases ces75_dense_even_open_dyadic_interval with ⟨Nces, hdyadic⟩
  refine ⟨Nces, ?_⟩
  intro A Ecent n t hn hA hEcent htn htcard hEcard
  rcases hdyadic A Ecent n t hn hA hEcent htn htcard hEcard with
    ⟨n1, B, hn1pos, hB, hBcard⟩
  have hBEcent : B ⊆ Ecent := by
    rw [hB]
    exact Finset.filter_subset _ Ecent
  have hBeven : ∀ x : Int, x ∈ B → Even x := by
    intro x hxB
    have hxEcent : x ∈ Ecent := hBEcent hxB
    rw [hEcent] at hxEcent
    exact (Finset.mem_filter.mp hxEcent).2.1
  have hBopen : ∀ x : Int, x ∈ B →
      (n1 : Int) < x ∧ x < 2 * (n1 : Int) := by
    intro x hxB
    rw [hB] at hxB
    exact (Finset.mem_filter.mp hxB).2
  rcases ces75_open_dyadic_even_equal_sum_six_pos
      Ecent B n1 hn1pos hBEcent hBeven hBopen hBcard with
    ⟨z1, z2, z3, z4, z5, z6, hz⟩
  exact ⟨n1, z1, z2, z3, z4, z5, z6, hz⟩

theorem ces75_four_witness_core_from_equal_sum_six
    (A : Finset Int) (n1 : Nat) (z1 z2 z3 z4 z5 z6 : Int)
    (hz1A : z1 ∈ A) (hz2A : z2 ∈ A) (hz3A : z3 ∈ A)
    (hz4A : z4 ∈ A) (hz5A : z5 ∈ A) (hz6A : z6 ∈ A)
    (hz1even : Even z1) (hz2even : Even z2) (hz3even : Even z3)
    (hz4even : Even z4) (hz5even : Even z5) (hz6even : Even z6)
    (hsum13 : z1 + z2 = z3 + z4)
    (hsum35 : z3 + z4 = z5 + z6)
    (horder :
      (n1 : Int) < z5 ∧ z5 < z3 ∧ z3 < z1 ∧
      z1 < z2 ∧ z2 < z4 ∧ z4 < z6 ∧
      z6 < 2 * (n1 : Int)) :
    ∃ (b : Fin 4 → Int) (p : Int),
      Function.Injective b ∧
      (∀ i j : Fin 4, i < j → b i + b j ∈ A) ∧
      (∀ i : Fin 4, 0 < b i) ∧
      (∀ i : Fin 4, b i ≡ p [ZMOD 2]) := by
  rcases hz1even with ⟨a1, ha1⟩
  rcases hz2even with ⟨a2, ha2⟩
  rcases hz3even with ⟨a3, ha3⟩
  rcases hz4even with ⟨a4, ha4⟩
  rcases hz5even with ⟨a5, ha5⟩
  rcases hz6even with ⟨a6, ha6⟩
  have hz1 : z1 = 2 * a1 := by omega
  have hz2 : z2 = 2 * a2 := by omega
  have hz3 : z3 = 2 * a3 := by omega
  have hz4 : z4 = 2 * a4 := by omega
  have hz5 : z5 = 2 * a5 := by omega
  have hz6 : z6 = 2 * a6 := by omega
  let b : Fin 4 → Int :=
    ![a3 + a5 - a2,
      2 * a1 - a3 - a5 + a2,
      a3 - a5 + a2,
      a5 - a3 + a2]
  have hb03 : b 0 < b 3 := by simp [b]; omega
  have hb32 : b 3 < b 2 := by simp [b]; omega
  have hb21 : b 2 < b 1 := by simp [b]; omega
  have hb01sum : b 0 + b 1 = z1 := by simp [b]; omega
  have hb02sum : b 0 + b 2 = z3 := by simp [b]; omega
  have hb03sum : b 0 + b 3 = z5 := by simp [b]; omega
  have hb12sum : b 1 + b 2 = z6 := by simp [b]; omega
  have hb13sum : b 1 + b 3 = z4 := by simp [b]; omega
  have hb23sum : b 2 + b 3 = z2 := by simp [b]; omega
  refine ⟨b, b 0, ?_, ?_, ?_, ?_⟩
  · intro i j hij
    fin_cases i <;> fin_cases j <;> simp [b] at hij ⊢ <;> omega
  · intro i j hij
    fin_cases i <;> fin_cases j
    all_goals simp only [Fin.mk_lt_mk] at hij
    all_goals try omega
    · change b 0 + b 1 ∈ A
      rw [hb01sum]
      exact hz1A
    · change b 0 + b 2 ∈ A
      rw [hb02sum]
      exact hz3A
    · change b 0 + b 3 ∈ A
      rw [hb03sum]
      exact hz5A
    · change b 1 + b 2 ∈ A
      rw [hb12sum]
      exact hz6A
    · change b 1 + b 3 ∈ A
      rw [hb13sum]
      exact hz4A
    · change b 2 + b 3 ∈ A
      rw [hb23sum]
      exact hz2A
  · intro i
    fin_cases i <;> simp_all [b] <;> omega
  · intro i
    fin_cases i
    · exact Int.ModEq.refl _
    · rw [Int.modEq_iff_dvd]
      exact ⟨a3 + a5 - a2 - a1, by simp [b]; ring⟩
    · rw [Int.modEq_iff_dvd]
      exact ⟨a5 - a2, by simp [b]; ring⟩
    · rw [Int.modEq_iff_dvd]
      exact ⟨a3 - a2, by simp [b]; ring⟩

theorem ces75_four_witness_structured_from_equal_sum_six
    (A : Finset Int) (n1 : Nat) (z1 z2 z3 z4 z5 z6 : Int)
    (hz1A : z1 ∈ A) (hz2A : z2 ∈ A) (hz3A : z3 ∈ A)
    (hz4A : z4 ∈ A) (hz5A : z5 ∈ A) (hz6A : z6 ∈ A)
    (hz1even : Even z1) (hz2even : Even z2) (hz3even : Even z3)
    (hz4even : Even z4) (hz5even : Even z5) (hz6even : Even z6)
    (hsum13 : z1 + z2 = z3 + z4)
    (hsum35 : z3 + z4 = z5 + z6)
    (horder :
      (n1 : Int) < z5 ∧ z5 < z3 ∧ z3 < z1 ∧
      z1 < z2 ∧ z2 < z4 ∧ z4 < z6 ∧
      z6 < 2 * (n1 : Int)) :
    ∃ (b : Fin 4 → Int) (p : Int),
      Function.Injective b ∧
      (∀ i j : Fin 4, i < j → b i + b j ∈ A) ∧
      (∀ i : Fin 4, 0 < b i) ∧
      (∀ i : Fin 4, b i ≡ p [ZMOD 2]) ∧
      b 0 < b 3 ∧ b 3 < b 2 ∧ b 2 < b 1 ∧
      b 0 + b 3 = z5 ∧ b 1 + b 2 = z6 := by
  rcases hz1even with ⟨a1, ha1⟩
  rcases hz2even with ⟨a2, ha2⟩
  rcases hz3even with ⟨a3, ha3⟩
  rcases hz4even with ⟨a4, ha4⟩
  rcases hz5even with ⟨a5, ha5⟩
  rcases hz6even with ⟨a6, ha6⟩
  have hz1 : z1 = 2 * a1 := by omega
  have hz2 : z2 = 2 * a2 := by omega
  have hz3 : z3 = 2 * a3 := by omega
  have hz4 : z4 = 2 * a4 := by omega
  have hz5 : z5 = 2 * a5 := by omega
  have hz6 : z6 = 2 * a6 := by omega
  let b : Fin 4 → Int :=
    ![a3 + a5 - a2,
      2 * a1 - a3 - a5 + a2,
      a3 - a5 + a2,
      a5 - a3 + a2]
  have hb03 : b 0 < b 3 := by simp [b]; omega
  have hb32 : b 3 < b 2 := by simp [b]; omega
  have hb21 : b 2 < b 1 := by simp [b]; omega
  have hb01sum : b 0 + b 1 = z1 := by simp [b]; omega
  have hb02sum : b 0 + b 2 = z3 := by simp [b]; omega
  have hb03sum : b 0 + b 3 = z5 := by simp [b]; omega
  have hb12sum : b 1 + b 2 = z6 := by simp [b]; omega
  have hb13sum : b 1 + b 3 = z4 := by simp [b]; omega
  have hb23sum : b 2 + b 3 = z2 := by simp [b]; omega
  refine ⟨b, b 0, ?_, ?_, ?_, ?_, hb03, hb32, hb21, hb03sum, hb12sum⟩
  · intro i j hij
    fin_cases i <;> fin_cases j <;> simp [b] at hij ⊢ <;> omega
  · intro i j hij
    fin_cases i <;> fin_cases j
    all_goals simp only [Fin.mk_lt_mk] at hij
    all_goals try omega
    · change b 0 + b 1 ∈ A
      rw [hb01sum]
      exact hz1A
    · change b 0 + b 2 ∈ A
      rw [hb02sum]
      exact hz3A
    · change b 0 + b 3 ∈ A
      rw [hb03sum]
      exact hz5A
    · change b 1 + b 2 ∈ A
      rw [hb12sum]
      exact hz6A
    · change b 1 + b 3 ∈ A
      rw [hb13sum]
      exact hz4A
    · change b 2 + b 3 ∈ A
      rw [hb23sum]
      exact hz2A
  · intro i
    fin_cases i <;> simp_all [b] <;> omega
  · intro i
    fin_cases i
    · exact Int.ModEq.refl _
    · rw [Int.modEq_iff_dvd]
      exact ⟨a3 + a5 - a2 - a1, by simp [b]; ring⟩
    · rw [Int.modEq_iff_dvd]
      exact ⟨a5 - a2, by simp [b]; ring⟩
    · rw [Int.modEq_iff_dvd]
      exact ⟨a3 - a2, by simp [b]; ring⟩

theorem ces75_four_witness_center_margin_from_equal_sum_six
    (A Ecent : Finset Int) (n t n1 : Nat)
    (z1 z2 z3 z4 z5 z6 : Int)
    (hEcent :
      Ecent =
        A.filter (fun x =>
          Even x ∧ 40 * (t : Int) ≤ x ∧
            x ≤ 2 * (n : Int) - 40 * (t : Int)))
    (hz1E : z1 ∈ Ecent) (hz2E : z2 ∈ Ecent)
    (hz3E : z3 ∈ Ecent) (hz4E : z4 ∈ Ecent)
    (hz5E : z5 ∈ Ecent) (hz6E : z6 ∈ Ecent)
    (hsum13 : z1 + z2 = z3 + z4)
    (hsum35 : z3 + z4 = z5 + z6)
    (horder :
      (n1 : Int) < z5 ∧ z5 < z3 ∧ z3 < z1 ∧
      z1 < z2 ∧ z2 < z4 ∧ z4 < z6 ∧
      z6 < 2 * (n1 : Int)) :
    ∃ (b : Fin 4 → Int) (p c : Int),
      Function.Injective b ∧
      (∀ i j : Fin 4, i < j → b i + b j ∈ A) ∧
      (∀ i : Fin 4, 0 < b i) ∧
      (∀ i : Fin 4, b i ≡ p [ZMOD 2]) ∧
      z5 = 2 * c ∧
      (∀ i : Fin 4,
        b i + c ∈ Finset.Icc
          (1 + 20 * (t : Int))
          (2 * (n : Int) - 20 * (t : Int))) := by
  rw [hEcent] at hz1E hz2E hz3E hz4E hz5E hz6E
  simp only [Finset.mem_filter] at hz1E hz2E hz3E hz4E hz5E hz6E
  rcases hz5E.2.1 with ⟨c, hc⟩
  have hz5 : z5 = 2 * c := by omega
  rcases ces75_four_witness_structured_from_equal_sum_six
      A n1 z1 z2 z3 z4 z5 z6
      hz1E.1 hz2E.1 hz3E.1 hz4E.1 hz5E.1 hz6E.1
      hz1E.2.1 hz2E.2.1 hz3E.2.1 hz4E.2.1 ⟨c, hc⟩ hz6E.2.1
      hsum13 hsum35 horder with
    ⟨b, p, hbinj, hbsum, hbpos, hbparity,
      hb03, hb32, hb21, hb03sum, hb12sum⟩
  refine ⟨b, p, c, hbinj, hbsum, hbpos, hbparity, hz5, ?_⟩
  have hclower : 20 * (t : Int) ≤ c := by
    have := hz5E.2.2.1
    omega
  have hc3 : c < b 3 := by omega
  have hc2 : c < b 2 := by omega
  have hc1 : c < b 1 := by omega
  intro i
  simp only [Finset.mem_Icc]
  constructor
  · have := hbpos i
    omega
  · fin_cases i
    · change b 0 + c ≤ 2 * (n : Int) - 20 * (t : Int)
      have := hz5E.2.2.2
      omega
    · change b 1 + c ≤ 2 * (n : Int) - 20 * (t : Int)
      have := hz6E.2.2.2
      omega
    · change b 2 + c ≤ 2 * (n : Int) - 20 * (t : Int)
      have := hz6E.2.2.2
      omega
    · change b 3 + c ≤ 2 * (n : Int) - 20 * (t : Int)
      have := hz6E.2.2.2
      omega

theorem ces75_missing_odd_card_le_even_card
    (A : Finset Int) (n m t : Nat)
    (hA : A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hcard : A.card = n + m)
    (ht : t = (A.filter fun x => Even x).card) :
    (ces75MissingParitySet A n 1).card ≤ t := by
  classical
  let O : Finset Int :=
    {x ∈ Finset.Icc (1 : Int) (2 * (n : Int)) |
      x ≡ (1 : Int) [ZMOD (2 : Int)]}
  let AO : Finset Int :=
    A.filter fun x => x ≡ (1 : Int) [ZMOD (2 : Int)]
  have hmod : ∀ x : Int,
      (x ≡ (1 : Int) [ZMOD (2 : Int)]) ↔ ¬ Even x := by
    intro x
    constructor
    · intro hx heven
      rcases heven with ⟨k, hk⟩
      rw [Int.modEq_iff_dvd] at hx
      rcases hx with ⟨q, hq⟩
      omega
    · intro hx
      rcases Int.even_or_odd' x with ⟨k, hk | hk⟩
      · exact False.elim (hx ⟨k, by omega⟩)
      · rw [Int.modEq_iff_dvd]
        exact ⟨-k, by omega⟩
  have hOcard : O.card = n := by
    have hO : O =
        (Finset.Ico (0 : Int) (n : Int)).image (fun k => 2 * k + 1) := by
      ext x
      simp only [O, Finset.mem_filter, Finset.mem_Icc, Finset.mem_image,
        Finset.mem_Ico]
      constructor
      · rintro ⟨⟨hxlow, hxhigh⟩, hxmod⟩
        rw [Int.modEq_iff_dvd] at hxmod
        rcases hxmod with ⟨q, hq⟩
        refine ⟨-q, ⟨by omega, by omega⟩, by omega⟩
      · rintro ⟨k, ⟨hklow, hkhigh⟩, rfl⟩
        constructor
        · constructor <;> omega
        · rw [Int.modEq_iff_dvd]
          exact ⟨-k, by ring⟩
    rw [hO, Finset.card_image_of_injective]
    · rw [Int.card_Ico]
      simp
    · intro x y hxy
      linarith
  have hAOsub : AO ⊆ O := by
    intro x hx
    have hx' := Finset.mem_filter.mp hx
    exact Finset.mem_filter.mpr ⟨hA hx'.1, hx'.2⟩
  have hmissing : ces75MissingParitySet A n 1 = O \ AO := by
    ext x
    simp only [ces75MissingParitySet, O, AO, Finset.mem_filter,
      Finset.mem_sdiff]
    constructor
    · rintro ⟨hxrange, hxnotA, hxmod⟩
      exact ⟨⟨hxrange, hxmod⟩, fun hxAO => hxnotA hxAO.1⟩
    · rintro ⟨⟨hxrange, hxmod⟩, hxnotAO⟩
      exact ⟨hxrange, fun hxA => hxnotAO ⟨hxA, hxmod⟩, hxmod⟩
  have hambient : (ces75MissingParitySet A n 1).card + AO.card = n := by
    rw [hmissing, Finset.card_sdiff_add_card_eq_card hAOsub, hOcard]
  have hnotEvenFilter : (A.filter fun x => ¬ Even x) = AO := by
    ext x
    simp only [Finset.mem_filter, AO]
    exact and_congr_right (fun _ => (hmod x).symm)
  have hApartition :
      (A.filter fun x => Even x).card + AO.card = A.card := by
    rw [← hnotEvenFilter]
    exact Finset.filter_card_add_filter_neg_card_eq_card
      (s := A) (fun x : Int => Even x)
  omega

theorem ces75_even_count_ge_excess
    (A : Finset Int) (n m t : Nat)
    (hA : A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hcard : A.card = n + m)
    (ht : t = (A.filter fun x => Even x).card) :
    m ≤ t := by
  classical
  let O : Finset Int :=
    {x ∈ Finset.Icc (1 : Int) (2 * (n : Int)) |
      x ≡ (1 : Int) [ZMOD (2 : Int)]}
  let AO : Finset Int :=
    A.filter fun x => x ≡ (1 : Int) [ZMOD (2 : Int)]
  have hmod : ∀ x : Int,
      (x ≡ (1 : Int) [ZMOD (2 : Int)]) ↔ ¬ Even x := by
    intro x
    constructor
    · intro hx heven
      rcases heven with ⟨k, hk⟩
      rw [Int.modEq_iff_dvd] at hx
      rcases hx with ⟨q, hq⟩
      omega
    · intro hx
      rcases Int.even_or_odd' x with ⟨k, hk | hk⟩
      · exact False.elim (hx ⟨k, by omega⟩)
      · rw [Int.modEq_iff_dvd]
        exact ⟨-k, by omega⟩
  have hOcard : O.card = n := by
    have hO : O =
        (Finset.Ico (0 : Int) (n : Int)).image (fun k => 2 * k + 1) := by
      ext x
      simp only [O, Finset.mem_filter, Finset.mem_Icc, Finset.mem_image,
        Finset.mem_Ico]
      constructor
      · rintro ⟨⟨hxlow, hxhigh⟩, hxmod⟩
        rw [Int.modEq_iff_dvd] at hxmod
        rcases hxmod with ⟨q, hq⟩
        refine ⟨-q, ⟨by omega, by omega⟩, by omega⟩
      · rintro ⟨k, ⟨hklow, hkhigh⟩, rfl⟩
        constructor
        · constructor <;> omega
        · rw [Int.modEq_iff_dvd]
          exact ⟨-k, by ring⟩
    rw [hO, Finset.card_image_of_injective]
    · rw [Int.card_Ico]
      simp
    · intro x y hxy
      linarith
  have hAOsub : AO ⊆ O := by
    intro x hx
    have hx' := Finset.mem_filter.mp hx
    exact Finset.mem_filter.mpr ⟨hA hx'.1, hx'.2⟩
  have hAOcard : AO.card ≤ n := by
    rw [← hOcard]
    exact Finset.card_le_card hAOsub
  have hnotEvenFilter : (A.filter fun x => ¬ Even x) = AO := by
    ext x
    simp only [Finset.mem_filter, AO]
    exact and_congr_right (fun _ => (hmod x).symm)
  have hApartition :
      (A.filter fun x => Even x).card + AO.card = A.card := by
    rw [← hnotEvenFilter]
    exact Finset.filter_card_add_filter_neg_card_eq_card
      (s := A) (fun x : Int => Even x)
  omega

theorem ces75_final_window_selected_parity_bad_endpoint_bounds_from_missing_odd
    (A : Finset Int) (b : Fin 4 → Int) (c z p : Int) (n m t : Nat)
    (hA : A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)))
    (hcard : A.card = n + m)
    (ht : t = (A.filter fun x => Even x).card)
    (hz : z = 2 * c)
    (hbparity : ∀ i : Fin 4, b i ≡ p [ZMOD 2])
    (hcenter : ∀ i : Fin 4,
      b i + c ∈ Finset.Icc
        (1 + 20 * (t : Int))
        (2 * (n : Int) - 20 * (t : Int))) :
    ∃ q : Int,
      (∀ i : Fin 4, ¬ (b i ≡ q [ZMOD 2])) ∧
      (∀ i : Fin 4,
        ((ces75LeftHalfCandidatesWithParity c t q).filter fun x =>
          b i + x ∉ A).card ≤ t) ∧
      (∀ i : Fin 4,
        ((ces75LeftHalfCandidatesWithParity c t q).filter fun x =>
          b i + (z - x) ∉ A).card ≤ t) := by
  classical
  let q : Int := 1 - p
  have hmissing : (ces75MissingParitySet A n 1).card ≤ t :=
    ces75_missing_odd_card_le_even_card A n m t hA hcard ht
  refine ⟨q, ?_, ?_, ?_⟩
  · intro i hi
    have hip := hbparity i
    rw [Int.modEq_iff_dvd] at hi hip
    rcases hi with ⟨k, hk⟩
    rcases hip with ⟨l, hl⟩
    dsimp [q] at hk
    omega
  · intro i
    let S : Finset Int :=
      (ces75LeftHalfCandidatesWithParity c t q).filter fun x => b i + x ∉ A
    have hSM : S.card ≤ (ces75MissingParitySet A n 1).card := by
      apply Finset.card_le_card_of_injOn (fun x : Int => b i + x)
      · intro x hx
        have hxS : x ∈ S := hx
        rw [Finset.mem_filter] at hxS
        have hxIco :=
          ces75_left_half_candidates_with_parity_mem_Ico hxS.1
        have hci := hcenter i
        simp only [Finset.mem_Ico] at hxIco
        simp only [Finset.mem_Icc] at hci
        apply ces75_missing_parity_set_mem
        · simp only [Finset.mem_Icc]
          omega
        · exact hxS.2
        · have hxq :=
            ces75_left_half_candidates_with_parity_modEq c q x t hxS.1
          have hsum := (hbparity i).add hxq
          convert hsum using 1 <;> dsimp [q] <;> ring
      · intro x _hx y _hy hxy
        exact add_left_cancel hxy
    exact hSM.trans hmissing

  · intro i
    let S : Finset Int :=
      (ces75LeftHalfCandidatesWithParity c t q).filter fun x =>
        b i + (z - x) ∉ A
    have hSM : S.card ≤ (ces75MissingParitySet A n 1).card := by
      apply Finset.card_le_card_of_injOn (fun x : Int => b i + (z - x))
      · intro x hx
        have hxS : x ∈ S := hx
        rw [Finset.mem_filter] at hxS
        have hxIco :=
          ces75_left_half_candidates_with_parity_mem_Ico hxS.1
        have hci := hcenter i
        simp only [Finset.mem_Ico] at hxIco
        simp only [Finset.mem_Icc] at hci
        apply ces75_missing_parity_set_mem
        · simp only [Finset.mem_Icc]
          omega
        · exact hxS.2
        · have hxq :=
            ces75_left_half_candidates_with_parity_reflection_modEq
              c z q x t hz hxS.1
          have hsum := (hbparity i).add hxq
          convert hsum using 1 <;> dsimp [q] <;> ring
      · intro x _hx y _hy hxy
        have hsub : z - x = z - y := add_left_cancel hxy
        omega
    exact hSM.trans hmissing

theorem CES75FinalWindowResidualCentralEvenSourceClosure :
    ∃ Nces : Nat, ∀ (A Ecent : Finset Int) (n m t : Nat),
      Nces ≤ n →
      A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)) →
      A.card = n + m →
      t = (A.filter fun x => Even x).card →
      Ecent =
        A.filter (fun x =>
          Even x ∧ 40 * (t : Int) ≤ x ∧
            x ≤ 2 * (n : Int) - 40 * (t : Int)) →
      ((t : Real) < (n : Real) / 100 ∧
        t ≤ 2 * Ecent.card ∧
        12 * Real.sqrt (n : Real) < (Ecent.card : Real)) →
      HasPairwiseSums A 6 := by
  classical
  rcases CES75ResidualCentralEvenToOrderedEqualSumSixCentralSourceClaim with
    ⟨Nces, hcentral⟩
  refine ⟨Nces, ?_⟩
  intro A Ecent n m t hn hA hcard ht hEcent hresidual
  rcases hresidual with ⟨htn, htcard, hEcard⟩
  rcases hcentral A Ecent n t hn hA hEcent htn htcard hEcard with
    ⟨n1, z1, z2, z3, z4, z5, z6,
      hz1E, hz2E, hz3E, hz4E, hz5E, hz6E,
      hz1even, hz2even, hz3even, hz4even, hz5even, hz6even,
      hsum13, hsum35, horder⟩
  have hz5A : z5 ∈ A := by
    have hz5E' := hz5E
    rw [hEcent] at hz5E'
    exact (Finset.mem_filter.mp hz5E').1
  have htpos : 0 < t := by
    rw [ht]
    exact Finset.card_pos.mpr
      ⟨z5, Finset.mem_filter.mpr ⟨hz5A, hz5even⟩⟩
  rcases ces75_four_witness_center_margin_from_equal_sum_six
      A Ecent n t n1 z1 z2 z3 z4 z5 z6 hEcent
      hz1E hz2E hz3E hz4E hz5E hz6E hsum13 hsum35 horder with
    ⟨b, p, c, hbinj, hbsum, _hbpos, hbparity, hz5center, hcenter⟩
  rcases ces75_final_window_selected_parity_bad_endpoint_bounds_from_missing_odd
      A b c z5 p n m t hA hcard ht hz5center hbparity hcenter with
    ⟨q, hparity_sep, hleft_bad, hright_bad⟩
  exact ces75_final_window_left_half_selected_parity_bad_endpoint_source_package
    A b c z5 q t hbinj hbsum hz5A hz5center htpos
    hparity_sep hleft_bad hright_bad

theorem ces75_large_even_count_hasPairwiseSums :
    ∃ Nlarge : Nat, ∀ (A : Finset Int) (n t : Nat),
      Nlarge ≤ n →
      A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)) →
      t = (A.filter fun x => Even x).card →
      (n : Real) / 100 ≤ (t : Real) →
      HasPairwiseSums A 6 := by
  classical
  rcases ces75_fFunPos_six_lt_linear with ⟨Nlinear, hlinear⟩
  refine ⟨max Nlinear 200, ?_⟩
  intro A n t hn hA ht htlarge
  let B : Finset Int := A.filter fun x => Even x
  have hNlinear : Nlinear ≤ n := (Nat.le_max_left _ _).trans hn
  have hn200 : 200 ≤ n := (Nat.le_max_right _ _).trans hn
  have hBcardR : (n : Real) / 100 ≤ (B.card : Real) := by
    rw [ht] at htlarge
    simpa [B] using htlarge
  have hBcard : 2 ≤ B.card := by
    have hn200R : (200 : Real) ≤ (n : Real) := by exact_mod_cast hn200
    have htwoR : (2 : Real) ≤ (B.card : Real) := by linarith
    exact_mod_cast htwoR
  have hBne : B.Nonempty := by
    have hBcardpos : 0 < B.card := by omega
    exact Finset.card_pos.mp hBcardpos
  have hBeven : ∀ a ∈ B, Even a := by
    intro a ha
    exact (Finset.mem_filter.mp ha).2
  have hBtwo_dvd : ∀ a ∈ B, (2 : Int) ∣ a := by
    intro a ha
    rcases hBeven a ha with ⟨u, hu⟩
    exact ⟨u, by omega⟩
  have hBpos : ∀ a ∈ B, 2 ≤ a := by
    intro a ha
    have haA : a ∈ A := (Finset.mem_filter.mp ha).1
    have harange := hA haA
    simp only [Finset.mem_Icc] at harange
    rcases hBeven a ha with ⟨u, hu⟩
    omega
  have hBrange : 2 ≤ B.max' hBne - B.min' hBne := by
    have hminlt : B.min' hBne < B.max' hBne :=
      B.min'_lt_max'_of_card (by omega)
    have hmineven := hBeven (B.min' hBne) (Finset.min'_mem B hBne)
    have hmaxeven := hBeven (B.max' hBne) (Finset.max'_mem B hBne)
    rcases hmineven with ⟨u, hu⟩
    rcases hmaxeven with ⟨v, hv⟩
    omega
  have hBdiameter :
      B.max' hBne - B.min' hBne ≤ 2 * (n : Int) := by
    have hminA : B.min' hBne ∈ A :=
      (Finset.mem_filter.mp (Finset.min'_mem B hBne)).1
    have hmaxA : B.max' hBne ∈ A :=
      (Finset.mem_filter.mp (Finset.max'_mem B hBne)).1
    have hminbounds := hA hminA
    have hmaxbounds := hA hmaxA
    simp only [Finset.mem_Icc] at hminbounds hmaxbounds
    omega
  have hlinear' :
      fFunPos 6 (2 * (n : Real)) < (n : Real) / 100 := by
    have h := hlinear (2 * n) (by omega)
    norm_num [Nat.cast_mul] at h ⊢
    linarith
  have hmono :
      fFunPos 6 ((B.max' hBne - B.min' hBne : Int) : Real) ≤
        fFunPos 6 (2 * (n : Real)) := by
    apply ces75_fFunPos_mono 6 (by norm_num)
    · exact_mod_cast hBrange
    · exact_mod_cast hBdiameter
  have hBthreshold :
      fFunPos 6 ((B.max' hBne - B.min' hBne : Int) : Real) <
        (B.card : Real) :=
    hmono.trans_lt (hlinear'.trans_le hBcardR)
  have hposSums : HasPosPairwiseSums B 6 :=
    ceslemgeneral_pos 6 (by norm_num) B hBne hBtwo_dvd hBpos hBrange hBthreshold
  exact (hposSums.mono (by
    intro a ha
    exact (Finset.mem_filter.mp ha).1)).toHasPairwiseSums

theorem ces75_sparse_central_even_hasPairwiseSums :
    ∃ Touter : Nat, ∀ (A Ecent : Finset Int) (n t : Nat),
      Touter ≤ t →
      A ⊆ Finset.Icc (1 : Int) (2 * (n : Int)) →
      t = (A.filter fun x => Even x).card →
      Ecent =
        A.filter (fun x =>
          Even x ∧ 40 * (t : Int) ≤ x ∧
            x ≤ 2 * (n : Int) - 40 * (t : Int)) →
      2 * Ecent.card < t →
      HasPairwiseSums A 6 := by
  classical
  rcases ces75_fFunPos_six_lt_linear with ⟨Nlinear, hlinear⟩
  refine ⟨max Nlinear 8, ?_⟩
  intro A Ecent n t htlarge hA ht hEcent hEsmall
  let B : Finset Int := A.filter fun x => Even x
  let L : Finset Int := B.filter fun x => x < 40 * (t : Int)
  let U : Finset Int := B.filter fun x =>
    2 * (n : Int) - 40 * (t : Int) < x
  have hNlinear : Nlinear ≤ t := (Nat.le_max_left _ _).trans htlarge
  have ht8 : 8 ≤ t := (Nat.le_max_right _ _).trans htlarge
  have hBcard : B.card = t := by
    simpa [B] using ht.symm
  have hEsubB : Ecent ⊆ B := by
    intro x hx
    rw [hEcent] at hx
    simp only [Finset.mem_filter] at hx
    simpa only [B, Finset.mem_filter] using
      (show x ∈ A ∧ Even x from ⟨hx.1, hx.2.1⟩)
  have houtside : B \ Ecent ⊆ L ∪ U := by
    intro x hx
    simp only [Finset.mem_sdiff] at hx
    have hxB := Finset.mem_filter.mp hx.1
    by_cases hxL : x < 40 * (t : Int)
    · exact Finset.mem_union_left _ (Finset.mem_filter.mpr ⟨hx.1, hxL⟩)
    · by_cases hxU : 2 * (n : Int) - 40 * (t : Int) < x
      · exact Finset.mem_union_right _ (Finset.mem_filter.mpr ⟨hx.1, hxU⟩)
      · exfalso
        apply hx.2
        rw [hEcent]
        exact Finset.mem_filter.mpr
          ⟨hxB.1, hxB.2, le_of_not_gt hxL, le_of_not_gt hxU⟩
  have houtsideCard : (B \ Ecent).card ≤ L.card + U.card :=
    (Finset.card_le_card houtside).trans (Finset.card_union_le L U)
  have hpartition : (B \ Ecent).card + Ecent.card = t := by
    rw [Finset.card_sdiff_add_card_eq_card hEsubB, hBcard]
  have hdense : 4 * L.card > t ∨ 4 * U.card > t := by
    by_contra h
    push_neg at h
    omega
  have endpoint_hasPairwiseSums
      (S : Finset Int) (hSB : S ⊆ B)
      (hspan : ∀ x ∈ S, ∀ y ∈ S, y - x ≤ 40 * (t : Int))
      (hScardDense : 4 * S.card > t) :
      HasPairwiseSums A 6 := by
    have hScard : 2 ≤ S.card := by omega
    have hSne : S.Nonempty := Finset.card_pos.mp (by omega)
    have hSeven : ∀ a ∈ S, Even a := by
      intro a ha
      exact (Finset.mem_filter.mp (hSB ha)).2
    have hStwo_dvd : ∀ a ∈ S, (2 : Int) ∣ a := by
      intro a ha
      rcases hSeven a ha with ⟨u, hu⟩
      exact ⟨u, by omega⟩
    have hSpos : ∀ a ∈ S, 2 ≤ a := by
      intro a ha
      have haA : a ∈ A := (Finset.mem_filter.mp (hSB ha)).1
      have harange := hA haA
      simp only [Finset.mem_Icc] at harange
      rcases hSeven a ha with ⟨u, hu⟩
      omega
    have hSrange : 2 ≤ S.max' hSne - S.min' hSne := by
      have hminlt : S.min' hSne < S.max' hSne :=
        S.min'_lt_max'_of_card (by omega)
      have hmineven := hSeven (S.min' hSne) (Finset.min'_mem S hSne)
      have hmaxeven := hSeven (S.max' hSne) (Finset.max'_mem S hSne)
      rcases hmineven with ⟨u, hu⟩
      rcases hmaxeven with ⟨v, hv⟩
      omega
    have hSdiameter :
        S.max' hSne - S.min' hSne ≤ 40 * (t : Int) :=
      hspan (S.min' hSne) (Finset.min'_mem S hSne)
        (S.max' hSne) (Finset.max'_mem S hSne)
    have hlinear' :
        fFunPos 6 (40 * (t : Real)) < (t : Real) / 5 := by
      have h := hlinear (40 * t) (by omega)
      norm_num [Nat.cast_mul] at h ⊢
      linarith
    have hmono :
        fFunPos 6 ((S.max' hSne - S.min' hSne : Int) : Real) ≤
          fFunPos 6 (40 * (t : Real)) := by
      apply ces75_fFunPos_mono 6 (by norm_num)
      · exact_mod_cast hSrange
      · exact_mod_cast hSdiameter
    have hcardR : (t : Real) < 4 * (S.card : Real) := by
      exact_mod_cast hScardDense
    have hthreshold :
        fFunPos 6 ((S.max' hSne - S.min' hSne : Int) : Real) <
          (S.card : Real) := by
      have htposR : (0 : Real) < t := by exact_mod_cast (show 0 < t by omega)
      exact hmono.trans_lt (lt_of_lt_of_le hlinear' (by linarith))
    have hposSums : HasPosPairwiseSums S 6 :=
      ceslemgeneral_pos 6 (by norm_num) S hSne hStwo_dvd hSpos hSrange hthreshold
    exact (hposSums.mono (by
      intro a ha
      exact (Finset.mem_filter.mp (hSB ha)).1)).toHasPairwiseSums
  rcases hdense with hLdense | hUdense
  · apply endpoint_hasPairwiseSums L (by
      intro x hx
      exact (Finset.mem_filter.mp hx).1) _ hLdense
    intro x hx y hy
    have hxL := Finset.mem_filter.mp hx
    have hyL := Finset.mem_filter.mp hy
    have hxA : x ∈ A := (Finset.mem_filter.mp hxL.1).1
    have hxrange := hA hxA
    simp only [Finset.mem_Icc] at hxrange
    omega
  · apply endpoint_hasPairwiseSums U (by
      intro x hx
      exact (Finset.mem_filter.mp hx).1) _ hUdense
    intro x hx y hy
    have hxU := Finset.mem_filter.mp hx
    have hyU := Finset.mem_filter.mp hy
    have hyA : y ∈ A := (Finset.mem_filter.mp hyU.1).1
    have hyrange := hA hyA
    simp only [Finset.mem_Icc] at hyrange
    omega
