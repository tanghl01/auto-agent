import MathProject.Basic
import Mathlib.Tactic

open Finset
open scoped BigOperators

set_option autoImplicit false

def bw {α : Type*} [DecidableEq α]
    (V R : Finset α) (p : ℚ) : ℚ :=
  p ^ R.card * (1-p) ^ (V.card - R.card)

lemma bw_mass {α : Type*} [DecidableEq α]
    (V : Finset α) (p : ℚ) :
    ∑ R ∈ V.powerset, bw V R p = 1 := by
  simpa [bw] using (Finset.sum_pow_mul_eq_add_pow p (1-p) V)

private lemma bw_insert_left {α : Type*} [DecidableEq α]
    {a : α} {V R : Finset α} (ha : a ∉ V) (hRV : R ⊆ V) (p : ℚ) :
    bw (insert a V) R p = (1-p) * bw V R p := by
  have hc := Finset.card_le_card hRV
  simp only [bw, Finset.card_insert_of_notMem ha]
  rw [show V.card + 1 - R.card = (V.card - R.card) + 1 by omega, pow_succ]
  ring

private lemma bw_insert_right {α : Type*} [DecidableEq α]
    {a : α} {V R : Finset α} (ha : a ∉ V) (hRV : R ⊆ V) (p : ℚ) :
    bw (insert a V) (insert a R) p = p * bw V R p := by
  have haR : a ∉ R := notMem_mono hRV ha
  simp only [bw, Finset.card_insert_of_notMem ha, Finset.card_insert_of_notMem haR]
  rw [show V.card + 1 - (R.card + 1) = V.card - R.card by omega, pow_succ]
  ring

lemma bw_card {α : Type*} [DecidableEq α]
    (V : Finset α) (p : ℚ) :
    ∑ R ∈ V.powerset, bw V R p * (R.card : ℚ) = p * V.card := by
  induction V using Finset.induction_on with
  | empty => simp [bw]
  | @insert a V ha ih =>
      rw [Finset.sum_powerset_insert ha]
      have hfirst :
          (∑ R ∈ V.powerset, bw (insert a V) R p * (R.card : ℚ)) =
            (1-p) * ∑ R ∈ V.powerset, bw V R p * (R.card : ℚ) := by
        rw [Finset.mul_sum]
        apply Finset.sum_congr rfl
        intro R hR
        have hRV := Finset.mem_powerset.mp hR
        have hcardR : R.card ≤ V.card := Finset.card_le_card hRV
        simp only [bw, Finset.card_insert_of_notMem ha]
        rw [show V.card + 1 - R.card = (V.card - R.card) + 1 by omega, pow_succ]
        ring
      have hsecond :
          (∑ R ∈ V.powerset,
              bw (insert a V) (insert a R) p * ((insert a R).card : ℚ)) =
            p * ((∑ R ∈ V.powerset, bw V R p * (R.card : ℚ)) +
              ∑ R ∈ V.powerset, bw V R p) := by
        rw [mul_add, Finset.mul_sum, Finset.mul_sum, ← Finset.sum_add_distrib]
        apply Finset.sum_congr rfl
        intro R hR
        have hRV := Finset.mem_powerset.mp hR
        have haR : a ∉ R := notMem_mono hRV ha
        simp only [bw, Finset.card_insert_of_notMem ha, Finset.card_insert_of_notMem haR]
        rw [show V.card + 1 - (R.card + 1) = V.card - R.card by omega]
        push_cast
        ring
      rw [hfirst, hsecond, ih, bw_mass]
      simp only [Finset.card_insert_of_notMem ha]
      push_cast
      ring

private lemma bw_contains {α : Type*} [DecidableEq α]
    (V S : Finset α) (hSV : S ⊆ V) (p : ℚ) :
    ∑ R ∈ V.powerset, (if S ⊆ R then bw V R p else 0) = p ^ S.card := by
  induction V using Finset.induction_on generalizing S with
  | empty =>
      have : S = ∅ := Finset.Subset.antisymm hSV (Finset.empty_subset S)
      subst S
      simp [bw]
  | @insert a V ha ih =>
      rw [Finset.sum_powerset_insert ha]
      by_cases haS : a ∈ S
      · have hSV' : S.erase a ⊆ V := Finset.subset_insert_iff.mp hSV
        have hcardS : S.card = (S.erase a).card + 1 := by
          exact (Finset.card_erase_add_one haS).symm
        have hleft :
            (∑ R ∈ V.powerset, (if S ⊆ R then bw (insert a V) R p else 0)) = 0 := by
          apply Finset.sum_eq_zero
          intro R hR
          have hRV := Finset.mem_powerset.mp hR
          split_ifs with hSR
          · exact False.elim ((notMem_mono hRV ha) (hSR haS))
          · rfl
        have hright :
            (∑ R ∈ V.powerset,
                (if S ⊆ insert a R then bw (insert a V) (insert a R) p else 0)) =
              p * ∑ R ∈ V.powerset,
                (if S.erase a ⊆ R then bw V R p else 0) := by
          rw [Finset.mul_sum]
          apply Finset.sum_congr rfl
          intro R hR
          simp only [Finset.subset_insert_iff,
            bw_insert_right ha (Finset.mem_powerset.mp hR)]
          split_ifs <;> ring
        rw [hleft, hright, ih (S.erase a) hSV', hcardS, pow_succ]
        ring
      · have hSV' : S ⊆ V := (Finset.subset_insert_iff_of_notMem haS).mp hSV
        have hleft :
            (∑ R ∈ V.powerset, (if S ⊆ R then bw (insert a V) R p else 0)) =
              (1-p) * ∑ R ∈ V.powerset, (if S ⊆ R then bw V R p else 0) := by
          rw [Finset.mul_sum]
          apply Finset.sum_congr rfl
          intro R hR
          rw [bw_insert_left ha (Finset.mem_powerset.mp hR)]
          split_ifs <;> ring
        have hright :
            (∑ R ∈ V.powerset,
                (if S ⊆ insert a R then bw (insert a V) (insert a R) p else 0)) =
              p * ∑ R ∈ V.powerset, (if S ⊆ R then bw V R p else 0) := by
          rw [Finset.mul_sum]
          apply Finset.sum_congr rfl
          intro R hR
          simp only [Finset.subset_insert_iff_of_notMem haS,
            bw_insert_right ha (Finset.mem_powerset.mp hR)]
          split_ifs <;> ring
        rw [hleft, hright, ih S hSV']
        ring

lemma bw_edges {α : Type*} [DecidableEq α]
    (V : Finset α) (H : Finset (Finset α)) (p : ℚ) :
    ∑ R ∈ V.powerset,
        bw V R p * ((H.filter (fun S => S ⊆ R)).card : ℚ) =
      ∑ S ∈ H.filter (fun S => S ⊆ V), p ^ S.card := by
  let HV := H.filter (fun S => S ⊆ V)
  have hfilter (R : Finset α) (hRV : R ⊆ V) :
      H.filter (fun S => S ⊆ R) = HV.filter (fun S => S ⊆ R) := by
    ext S
    simp only [HV, Finset.mem_filter]
    constructor
    · rintro ⟨hSH, hSR⟩
      exact ⟨⟨hSH, fun x hx => hRV (hSR hx)⟩, hSR⟩
    · rintro ⟨⟨hSH, _⟩, hSR⟩
      exact ⟨hSH, hSR⟩
  calc
    _ = ∑ R ∈ V.powerset,
        ∑ S ∈ HV, (if S ⊆ R then bw V R p else 0) := by
      apply Finset.sum_congr rfl
      intro R hR
      rw [hfilter R (Finset.mem_powerset.mp hR)]
      simp only [Nat.cast_sum, Finset.card_eq_sum_ones, Finset.sum_filter]
      rw [Finset.mul_sum]
      apply Finset.sum_congr rfl
      intro S hS
      split_ifs <;> ring
    _ = ∑ S ∈ HV,
        ∑ R ∈ V.powerset, (if S ⊆ R then bw V R p else 0) := by
      rw [Finset.sum_comm]
    _ = ∑ S ∈ HV, p ^ S.card := by
      apply Finset.sum_congr rfl
      intro S hS
      exact bw_contains V S (Finset.mem_filter.mp hS).2 p
    _ = _ := rfl
