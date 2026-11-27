import MathProject.Basic
import MathProject.BernoulliProbe
import Mathlib.Data.Int.Basic
import Mathlib.Data.Finset.Interval
import Mathlib.Data.Nat.Log
import Mathlib.Data.Real.Basic
import Mathlib.Data.ZMod.Basic
import Mathlib.Analysis.SpecialFunctions.Pow.NthRootLemmas
import Mathlib.Analysis.SpecialFunctions.Pow.Real
import Mathlib.Analysis.SpecialFunctions.Sqrt
import Mathlib.NumberTheory.Bertrand
import Mathlib.Tactic

open Finset
open scoped Pointwise Classical

set_option autoImplicit false
set_option maxHeartbeats 800000

/-- There exist `k` distinct integers whose pairwise sums are all in `A`. -/
def HasPairwiseSums (A : Finset ℤ) (k : ℕ) : Prop :=
  ∃ b : Fin k → ℤ, Function.Injective b ∧
    ∀ i j : Fin k, i < j → b i + b j ∈ A

/-- There exist `k` distinct positive integers whose pairwise sums are all in `A`. -/
def HasPosPairwiseSums (A : Finset ℤ) (k : ℕ) : Prop :=
  ∃ b : Fin k → ℤ, Function.Injective b ∧ (∀ i : Fin k, 0 < b i) ∧
    ∀ i j : Fin k, i < j → b i + b j ∈ A

/-- `g_k(n)`, using the convention from the upstream Erdős 866 source. -/
noncomputable def gFun (k n : ℕ) : ℕ :=
  sInf {m : ℕ | ∀ A : Finset ℤ, A ⊆ Icc (1 : ℤ) (2 * (n : ℤ)) →
    n + m ≤ A.card → HasPairwiseSums A k}

/-- `h_k(n)`, the positive-witness variant from the upstream Erdős 866 source. -/
noncomputable def hFun (k n : ℕ) : ℕ :=
  sInf {m : ℕ | ∀ A : Finset ℤ, A ⊆ Icc (1 : ℤ) (2 * (n : ℤ)) →
    n + m ≤ A.card → HasPosPairwiseSums A k}

/-- The positive odd integers in the interval `[1, 2 * N]`. -/
def oddInterval (N : ℕ) : Finset ℤ :=
  (Finset.range N).image (fun i : ℕ => 2 * (i : ℤ) + 1)

lemma witness_bounded_of_three_sums
    (N : ℕ) (x y z : ℤ)
    (hxy : x + y ∈ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hxz : x + z ∈ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hyz : y + z ∈ Finset.Icc (1 : ℤ) (2 * (N : ℤ))) :
    x ∈ Finset.Icc (1 - (N : ℤ)) (2 * (N : ℤ) - 1) := by
  obtain ⟨hxy_lower, hxy_upper⟩ := Finset.mem_Icc.mp hxy
  obtain ⟨hxz_lower, hxz_upper⟩ := Finset.mem_Icc.mp hxz
  obtain ⟨hyz_lower, hyz_upper⟩ := Finset.mem_Icc.mp hyz
  apply Finset.mem_Icc.mpr
  omega

lemma exists_five_odd_indices
    (b : Fin 7 → ℤ)
    (hEvenCard :
      (Finset.univ.filter (fun i : Fin 7 => b i % 2 = 0)).card ≤ 2) :
    ∃ f : Fin 5 → Fin 7, Function.Injective f ∧
      ∀ i, b (f i) % 2 = 1 := by
  let Iodd : Finset (Fin 7) :=
    Finset.univ.filter (fun i => b i % 2 = 1)
  have hnot_odd :
      (Finset.univ.filter (fun i : Fin 7 => ¬ b i % 2 = 1)) =
        Finset.univ.filter (fun i : Fin 7 => b i % 2 = 0) := by
    ext i
    simp only [Finset.mem_filter, Finset.mem_univ, true_and]
    rcases Int.emod_two_eq_zero_or_one (b i) with hi | hi <;> simp [hi]
  have hcards : Iodd.card +
      (Finset.univ.filter (fun i : Fin 7 => b i % 2 = 0)).card = 7 := by
    have hpartition := Finset.filter_card_add_filter_neg_card_eq_card
      (s := (Finset.univ : Finset (Fin 7))) (p := fun i => b i % 2 = 1)
    rw [hnot_odd] at hpartition
    simpa [Iodd] using hpartition
  have hOddCard : 5 ≤ Iodd.card := by omega
  let f : Fin 5 → Fin 7 := Iodd.orderEmbOfCardLe hOddCard
  refine ⟨f, (Iodd.orderEmbOfCardLe hOddCard).injective, ?_⟩
  intro i
  have hi := Finset.orderEmbOfCardLe_mem Iodd hOddCard i
  simpa [f, Iodd] using hi

lemma seven_pairwise_sums_force_sumK5
    (N : ℕ) (E : Finset ℤ)
    (hEsub : E ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hE4 : ∀ e ∈ E, e % 4 = 2)
    (hseven : HasPairwiseSums (oddInterval N ∪ E) 7) :
    ∃ c : Fin 5 → ℤ, Function.Injective c ∧
      (∀ i, c i ∈
        Finset.Icc (1 - (N : ℤ)) (2 * (N : ℤ) - 1)) ∧
      ∀ i j, i < j → c i + c j ∈ E := by
  obtain ⟨b, hb_inj, hb_sum⟩ := hseven
  have hodd (x : ℤ) (hx : x ∈ oddInterval N) : x % 2 = 1 := by
    obtain ⟨i, hi, rfl⟩ := Finset.mem_image.mp hx
    omega
  have hodd_sub : oddInterval N ⊆
      Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
    intro x hx
    obtain ⟨i, hi, rfl⟩ := Finset.mem_image.mp hx
    simp only [Finset.mem_range] at hi
    apply Finset.mem_Icc.mpr
    constructor <;> omega
  have hsum_mem (i j : Fin 7) (hij : i ≠ j) :
      b i + b j ∈ oddInterval N ∪ E := by
    rcases lt_or_gt_of_ne hij with hij | hji
    · exact hb_sum i j hij
    · simpa [add_comm] using hb_sum j i hji
  have hsum_not_mod_four_zero (i j : Fin 7) (hij : i ≠ j)
      (hi : b i % 2 = 0) (hj : b j % 2 = 0) :
      (b i + b j) % 4 ≠ 0 := by
    intro hmod
    rcases Finset.mem_union.mp (hsum_mem i j hij) with hmemO | hmemE
    · have hsodd := hodd _ hmemO
      have hseven : (b i + b j) % 2 = 0 := by
        rw [Int.add_emod, hi, hj]
        norm_num
      omega
    · have htwo := hE4 _ hmemE
      omega
  have hno_three_even (i j k : Fin 7)
      (hij : i ≠ j) (hik : i ≠ k) (hjk : j ≠ k)
      (hi : b i % 2 = 0) (hj : b j % 2 = 0) (hk : b k % 2 = 0) : False := by
    have hi4 : b i % 4 = 0 ∨ b i % 4 = 2 := by omega
    have hj4 : b j % 4 = 0 ∨ b j % 4 = 2 := by omega
    have hk4 : b k % 4 = 0 ∨ b k % 4 = 2 := by omega
    have hpigeon :
        b i % 4 = b j % 4 ∨ b i % 4 = b k % 4 ∨ b j % 4 = b k % 4 := by
      omega
    rcases hpigeon with hs | hs | hs
    · apply hsum_not_mod_four_zero i j hij hi hj
      rw [Int.add_emod, hs]
      omega
    · apply hsum_not_mod_four_zero i k hik hi hk
      rw [Int.add_emod, hs]
      omega
    · apply hsum_not_mod_four_zero j k hjk hj hk
      rw [Int.add_emod, hs]
      omega
  have hEvenCard :
      (Finset.univ.filter (fun i : Fin 7 => b i % 2 = 0)).card ≤ 2 := by
    by_contra hcard
    have hthree : 2 <
        (Finset.univ.filter (fun i : Fin 7 => b i % 2 = 0)).card := by omega
    obtain ⟨i, j, k, hi, hj, hk, hij, hik, hjk⟩ :=
      Finset.two_lt_card_iff.mp hthree
    simp only [Finset.mem_filter, Finset.mem_univ, true_and] at hi hj hk
    exact hno_three_even i j k hij hik hjk hi hj hk
  obtain ⟨f, hf_inj, hf_odd⟩ := exists_five_odd_indices b hEvenCard
  let c : Fin 5 → ℤ := fun i => b (f i)
  have hc_inj : Function.Injective c := hb_inj.comp hf_inj
  have hsum_E (i j : Fin 5) (hij : i ≠ j) : c i + c j ∈ E := by
    have hfij : f i ≠ f j := hf_inj.ne hij
    rcases Finset.mem_union.mp (hsum_mem (f i) (f j) hfij) with hmemO | hmemE
    · have hsodd := hodd _ hmemO
      rw [Int.add_emod, hf_odd i, hf_odd j] at hsodd
      norm_num at hsodd
    · exact hmemE
  have hsum_Icc (i j : Fin 5) (hij : i ≠ j) :
      c i + c j ∈ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
    have hfij : f i ≠ f j := hf_inj.ne hij
    rcases Finset.mem_union.mp (hsum_mem (f i) (f j) hfij) with hmemO | hmemE
    · exact hodd_sub hmemO
    · exact hEsub hmemE
  have hc_bound (i : Fin 5) :
      c i ∈ Finset.Icc (1 - (N : ℤ)) (2 * (N : ℤ) - 1) := by
    fin_cases i
    · exact witness_bounded_of_three_sums N (c 0) (c 1) (c 2)
        (hsum_Icc 0 1 (by decide)) (hsum_Icc 0 2 (by decide))
        (hsum_Icc 1 2 (by decide))
    · exact witness_bounded_of_three_sums N (c 1) (c 0) (c 2)
        (hsum_Icc 1 0 (by decide)) (hsum_Icc 1 2 (by decide))
        (hsum_Icc 0 2 (by decide))
    · exact witness_bounded_of_three_sums N (c 2) (c 0) (c 1)
        (hsum_Icc 2 0 (by decide)) (hsum_Icc 2 1 (by decide))
        (hsum_Icc 0 1 (by decide))
    · exact witness_bounded_of_three_sums N (c 3) (c 0) (c 1)
        (hsum_Icc 3 0 (by decide)) (hsum_Icc 3 1 (by decide))
        (hsum_Icc 0 1 (by decide))
    · exact witness_bounded_of_three_sums N (c 4) (c 0) (c 1)
        (hsum_Icc 4 0 (by decide)) (hsum_Icc 4 1 (by decide))
        (hsum_Icc 0 1 (by decide))
  exact ⟨c, hc_inj, hc_bound, fun i j hij => hsum_E i j (ne_of_lt hij)⟩

/-- There is no bounded set of five distinct integer witnesses whose pairwise sums lie in `E`. -/
def SumK5Free (N : ℕ) (E : Finset ℤ) : Prop :=
  ¬ ∃ c : Fin 5 → ℤ, Function.Injective c ∧
      (∀ i, c i ∈ Finset.Icc (1 - (N : ℤ)) (2 * (N : ℤ) - 1)) ∧
      ∀ i j, i < j → c i + c j ∈ E

lemma gFun_lt_of_counterexample
    (k n p : ℕ) (A : Finset ℤ)
    (hsub : A ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)))
    (hcard : A.card = n + p)
    (hno : ¬ HasPairwiseSums A k) :
    p < gFun k n := by
  have hadmissible_nonempty :
      {m : ℕ | ∀ B : Finset ℤ, B ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
        n + m ≤ B.card → HasPairwiseSums B k}.Nonempty := by
    let I : Finset ℤ := Finset.Icc (1 : ℤ) (2 * (n : ℤ))
    refine ⟨I.card + 1, ?_⟩
    intro B hB hBcard
    have hBle : B.card ≤ I.card := Finset.card_le_card hB
    have hgt : I.card < n + (I.card + 1) := by omega
    have : I.card < B.card := lt_of_lt_of_le hgt hBcard
    exact False.elim ((not_lt_of_ge hBle) this)
  have hadmissible :
      ∀ B : Finset ℤ, B ⊆ Finset.Icc (1 : ℤ) (2 * (n : ℤ)) →
        n + gFun k n ≤ B.card → HasPairwiseSums B k := by
    unfold gFun
    exact Nat.sInf_mem hadmissible_nonempty
  by_contra hnot
  have hgp : gFun k n ≤ p := Nat.le_of_not_gt hnot
  apply hno
  apply hadmissible A hsub
  rw [hcard]
  exact Nat.add_le_add_left hgp n

theorem gFun_seven_gt_of_sumCliqueFree
    (N : ℕ) (E : Finset ℤ)
    (hEsub : E ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)))
    (hE4 : ∀ e ∈ E, e % 4 = 2)
    (hfree : SumK5Free N E) :
    E.card < gFun 7 N := by
  let A : Finset ℤ := oddInterval N ∪ E
  have hodd_inj : Function.Injective (fun i : ℕ => 2 * (i : ℤ) + 1) := by
    intro i j hij
    dsimp only at hij
    have : (i : ℤ) = j := by omega
    exact_mod_cast this
  have hOcard : (oddInterval N).card = N := by
    simp only [oddInterval]
    rw [Finset.card_image_of_injective _ hodd_inj, Finset.card_range]
  have hOsub : oddInterval N ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
    intro x hx
    obtain ⟨i, hi, rfl⟩ := Finset.mem_image.mp hx
    have hi' : i < N := Finset.mem_range.mp hi
    exact Finset.mem_Icc.mpr ⟨by omega, by omega⟩
  have hOodd : ∀ x ∈ oddInterval N, x % 2 = 1 := by
    intro x hx
    obtain ⟨i, _hi, rfl⟩ := Finset.mem_image.mp hx
    omega
  have hOE : Disjoint (oddInterval N) E := by
    rw [Finset.disjoint_left]
    intro x hxO hxE
    have hodd := hOodd x hxO
    have htwo := hE4 x hxE
    omega
  have hAcard : A.card = N + E.card := by
    dsimp [A]
    rw [Finset.card_union_of_disjoint hOE, hOcard]
  have hAsub : A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
    intro x hx
    rcases Finset.mem_union.mp hx with hxO | hxE
    · exact hOsub hxO
    · exact hEsub hxE
  have hAno : ¬ HasPairwiseSums A 7 := by
    intro hseven
    apply hfree
    exact seven_pairwise_sums_force_sumK5 N E hEsub hE4 hseven
  exact gFun_lt_of_counterexample 7 N E.card A hAsub hAcard hAno

/-- The possible sums in `[1, 2 * N]` that are congruent to `2` modulo `4`. -/
def sumK5Candidates (N : ℕ) : Finset ℤ :=
  (Finset.Icc (1 : ℤ) (2 * (N : ℤ))).filter (fun e => e % 4 = 2)

/-- The finite interval containing every possible witness vertex. -/
def sumK5Witnesses (N : ℕ) : Finset ℤ :=
  Finset.Icc (1 - (N : ℤ)) (2 * (N : ℤ) - 1)

/-- The set of distinct sums of two different elements of `C`. -/
def sumK5PairSums (C : Finset ℤ) : Finset ℤ :=
  C.offDiag.image (fun p : ℤ × ℤ => p.1 + p.2)

theorem sumK5PairSums_card_ge_seven
       (C : Finset ℤ) (hC : C.card = 5) :
       7 ≤ (sumK5PairSums C).card := by
  let c : Fin 5 → ℤ := fun i => (C.orderIsoOfFin hC i : ℤ)
  have hc_mem (i : Fin 5) : c i ∈ C :=
    (C.orderIsoOfFin hC i).property
  have hc_lt {i j : Fin 5} (hij : i < j) : c i < c j := by
    exact (C.orderIsoOfFin hC).strictMono hij
  let s : Fin 7 → ℤ :=
    ![c 0 + c 1, c 0 + c 2, c 0 + c 3, c 0 + c 4,
      c 1 + c 4, c 2 + c 4, c 3 + c 4]
  have hs_inj : Function.Injective s := by
    have h01 := hc_lt (show (0 : Fin 5) < 1 by decide)
    have h12 := hc_lt (show (1 : Fin 5) < 2 by decide)
    have h23 := hc_lt (show (2 : Fin 5) < 3 by decide)
    have h34 := hc_lt (show (3 : Fin 5) < 4 by decide)
    intro i j hij
    fin_cases i <;> fin_cases j <;> simp [s] at hij ⊢ <;> omega
  have hs_mem (i : Fin 7) : s i ∈ sumK5PairSums C := by
    apply Finset.mem_image.mpr
    fin_cases i
    all_goals
      simp only [s]
      first
      | exact ⟨(c 0, c 1), Finset.mem_offDiag.mpr
          ⟨hc_mem 0, hc_mem 1, by exact ne_of_lt (hc_lt (by decide))⟩, rfl⟩
      | exact ⟨(c 0, c 2), Finset.mem_offDiag.mpr
          ⟨hc_mem 0, hc_mem 2, by exact ne_of_lt (hc_lt (by decide))⟩, rfl⟩
      | exact ⟨(c 0, c 3), Finset.mem_offDiag.mpr
          ⟨hc_mem 0, hc_mem 3, by exact ne_of_lt (hc_lt (by decide))⟩, rfl⟩
      | exact ⟨(c 0, c 4), Finset.mem_offDiag.mpr
          ⟨hc_mem 0, hc_mem 4, by exact ne_of_lt (hc_lt (by decide))⟩, rfl⟩
      | exact ⟨(c 1, c 4), Finset.mem_offDiag.mpr
          ⟨hc_mem 1, hc_mem 4, by exact ne_of_lt (hc_lt (by decide))⟩, rfl⟩
      | exact ⟨(c 2, c 4), Finset.mem_offDiag.mpr
          ⟨hc_mem 2, hc_mem 4, by exact ne_of_lt (hc_lt (by decide))⟩, rfl⟩
      | exact ⟨(c 3, c 4), Finset.mem_offDiag.mpr
          ⟨hc_mem 3, hc_mem 4, by exact ne_of_lt (hc_lt (by decide))⟩, rfl⟩
  have hsub : Finset.univ.image s ⊆ sumK5PairSums C := by
    intro x hx
    obtain ⟨i, _hi, rfl⟩ := Finset.mem_image.mp hx
    exact hs_mem i
  calc
    7 = (Finset.univ.image s).card := by
      rw [Finset.card_image_of_injective _ hs_inj]
      simp
    _ ≤ (sumK5PairSums C).card := Finset.card_le_card hsub

theorem sumK5PairSums_card_eq_seven_imp_arithmeticProgression
    (C : Finset ℤ) (hC : C.card = 5)
    (hcard : (sumK5PairSums C).card = 7) :
    ∃ a d : ℤ, 0 < d ∧
      C = Finset.univ.image
        (fun i : Fin 5 => a + ((i : ℕ) : ℤ) * d) := by
  let c : Fin 5 → ℤ := fun i => (C.orderIsoOfFin hC i : ℤ)
  have hc_mem (i : Fin 5) : c i ∈ C :=
    (C.orderIsoOfFin hC i).property
  have hc_lt {i j : Fin 5} (hij : i < j) : c i < c j := by
    exact (C.orderIsoOfFin hC).strictMono hij
  have hc_inj : Function.Injective c := by
    intro i j hij
    apply (C.orderIsoOfFin hC).injective
    apply Subtype.ext
    exact hij
  have h01 := hc_lt (show (0 : Fin 5) < 1 by decide)
  have h12 := hc_lt (show (1 : Fin 5) < 2 by decide)
  have h23 := hc_lt (show (2 : Fin 5) < 3 by decide)
  have h34 := hc_lt (show (3 : Fin 5) < 4 by decide)
  let s : Fin 7 → ℤ :=
    ![c 0 + c 1, c 0 + c 2, c 0 + c 3, c 0 + c 4,
      c 1 + c 4, c 2 + c 4, c 3 + c 4]
  have hs_inj : Function.Injective s := by
    intro i j hij
    fin_cases i <;> fin_cases j <;> simp [s] at hij ⊢ <;> omega
  have hs_mem (i : Fin 7) : s i ∈ sumK5PairSums C := by
    apply Finset.mem_image.mpr
    fin_cases i
    all_goals
      simp only [s]
      first
      | exact ⟨(c 0, c 1), Finset.mem_offDiag.mpr
          ⟨hc_mem 0, hc_mem 1, by exact ne_of_lt h01⟩, rfl⟩
      | exact ⟨(c 0, c 2), Finset.mem_offDiag.mpr
          ⟨hc_mem 0, hc_mem 2, by omega⟩, rfl⟩
      | exact ⟨(c 0, c 3), Finset.mem_offDiag.mpr
          ⟨hc_mem 0, hc_mem 3, by omega⟩, rfl⟩
      | exact ⟨(c 0, c 4), Finset.mem_offDiag.mpr
          ⟨hc_mem 0, hc_mem 4, by omega⟩, rfl⟩
      | exact ⟨(c 1, c 4), Finset.mem_offDiag.mpr
          ⟨hc_mem 1, hc_mem 4, by omega⟩, rfl⟩
      | exact ⟨(c 2, c 4), Finset.mem_offDiag.mpr
          ⟨hc_mem 2, hc_mem 4, by omega⟩, rfl⟩
      | exact ⟨(c 3, c 4), Finset.mem_offDiag.mpr
          ⟨hc_mem 3, hc_mem 4, by exact ne_of_lt h34⟩, rfl⟩
  have hsub : Finset.univ.image s ⊆ sumK5PairSums C := by
    intro x hx
    obtain ⟨i, _hi, rfl⟩ := Finset.mem_image.mp hx
    exact hs_mem i
  have hexhaust : Finset.univ.image s = sumK5PairSums C := by
    apply Finset.eq_of_subset_of_card_le hsub
    rw [Finset.card_image_of_injective _ hs_inj, hcard]
    simp
  have pair_mem {i j : Fin 5} (hij : i ≠ j) :
      c i + c j ∈ Finset.univ.image s := by
    rw [hexhaust]
    apply Finset.mem_image.mpr
    exact ⟨(c i, c j), Finset.mem_offDiag.mpr
      ⟨hc_mem i, hc_mem j, hc_inj.ne hij⟩, rfl⟩
  have h13 : c 1 + c 3 = c 0 + c 4 := by
    obtain ⟨i, _hi, hi⟩ := Finset.mem_image.mp (pair_mem (show (1 : Fin 5) ≠ 3 by decide))
    fin_cases i <;> simp [s] at hi <;> omega
  have h23' : c 2 + c 3 = c 1 + c 4 := by
    obtain ⟨i, _hi, hi⟩ := Finset.mem_image.mp (pair_mem (show (2 : Fin 5) ≠ 3 by decide))
    fin_cases i <;> simp [s] at hi <;> omega
  have h12' : c 1 + c 2 = c 0 + c 3 := by
    obtain ⟨i, _hi, hi⟩ := Finset.mem_image.mp (pair_mem (show (1 : Fin 5) ≠ 2 by decide))
    fin_cases i <;> simp [s] at hi <;> omega
  refine ⟨c 0, c 1 - c 0, by omega, ?_⟩
  ext x
  constructor
  · intro hx
    obtain ⟨i, hi⟩ := (C.orderIsoOfFin hC).surjective ⟨x, hx⟩
    apply Finset.mem_image.mpr
    refine ⟨i, Finset.mem_univ i, ?_⟩
    have hx_eq : x = c i := by
      simpa [c] using congrArg Subtype.val hi.symm
    fin_cases i <;> simp [hx_eq] <;> omega
  · intro hx
    obtain ⟨i, _hi, rfl⟩ := Finset.mem_image.mp hx
    fin_cases i
    · simpa using hc_mem 0
    · convert hc_mem 1 using 1 <;> simp <;> omega
    · convert hc_mem 2 using 1 <;> simp <;> omega
    · convert hc_mem 3 using 1 <;> simp <;> omega
    · convert hc_mem 4 using 1 <;> simp <;> omega

/-- The deduplicated pair-sum hyperedges generated by bounded five-element sets. -/
def sumK5Hyperedges (N : ℕ) : Finset (Finset ℤ) :=
  (((sumK5Witnesses N).powerset.filter (fun C => C.card = 5)).image
    sumK5PairSums).filter (fun S => S ⊆ sumK5Candidates N)

theorem sumK5Hyperedge_card_ge_seven
    (N : ℕ) (S : Finset ℤ)
    (hS : S ∈ sumK5Hyperedges N) :
    7 ≤ S.card := by
  rcases Finset.mem_filter.mp hS with ⟨hSimage, _hScandidates⟩
  rcases Finset.mem_image.mp hSimage with ⟨C, hCfilter, rfl⟩
  exact sumK5PairSums_card_ge_seven C (Finset.mem_filter.mp hCfilter).2

theorem sumK5Hyperedges_card_le_choose_witnesses
    (N : ℕ) :
    (sumK5Hyperedges N).card ≤
      Nat.choose ((sumK5Witnesses N).card) 5 := by
  unfold sumK5Hyperedges
  calc
    _ ≤ ((((sumK5Witnesses N).powerset.filter (fun C => C.card = 5)).image
        sumK5PairSums)).card := Finset.card_filter_le _ _
    _ ≤ ((sumK5Witnesses N).powerset.filter (fun C => C.card = 5)).card :=
      Finset.card_image_le
    _ = Nat.choose ((sumK5Witnesses N).card) 5 := by
      rw [← Finset.powersetCard_eq_filter, Finset.card_powersetCard]

theorem exists_subset_avoiding_hyperedges
    {α : Type*} [DecidableEq α]
    (H : Finset (Finset α))
    (hne : ∀ S ∈ H, S.Nonempty)
    (R : Finset α) :
    ∃ E : Finset α,
      E ⊆ R ∧
      (∀ S ∈ H, ¬ S ⊆ E) ∧
      R.card - (H.filter fun S => S ⊆ R).card ≤ E.card := by
  classical
  induction H using Finset.induction_on with
  | empty =>
      refine ⟨R, Finset.Subset.rfl, ?_, by simp⟩
      simp
  | @insert S H hSH ih =>
      have hSnonempty : S.Nonempty := hne S (Finset.mem_insert_self S H)
      have hneH : ∀ T ∈ H, T.Nonempty := by
        intro T hT
        exact hne T (Finset.mem_insert_of_mem hT)
      obtain ⟨E, hER, havoid, hcard⟩ := ih hneH
      by_cases hSE : S ⊆ E
      · obtain ⟨x, hxS⟩ := hSnonempty
        have hxE : x ∈ E := hSE hxS
        refine ⟨E.erase x, (Finset.erase_subset x E).trans hER, ?_, ?_⟩
        · intro T hT
          rcases Finset.mem_insert.mp hT with rfl | hTH
          · intro hsub
            exact (Finset.notMem_erase x E) (hsub hxS)
          · intro hsub
            exact havoid T hTH (fun y hy => Finset.mem_of_mem_erase (hsub hy))
        · have hSR : S ⊆ R := hSE.trans hER
          have hfilter :
              ((insert S H).filter fun T => T ⊆ R).card =
                (H.filter fun T => T ⊆ R).card + 1 := by
            simp [Finset.filter_insert, hSH, hSR]
          rw [hfilter, Finset.card_erase_of_mem hxE]
          omega
      · refine ⟨E, hER, ?_, ?_⟩
        · intro T hT
          rcases Finset.mem_insert.mp hT with rfl | hTH
          · exact hSE
          · exact havoid T hTH
        · by_cases hSR : S ⊆ R
          · have hfilter :
                ((insert S H).filter fun T => T ⊆ R).card =
                  (H.filter fun T => T ⊆ R).card + 1 := by
              simp [Finset.filter_insert, hSH, hSR]
            rw [hfilter]
            omega
          · simpa [Finset.filter_insert, hSH, hSR] using hcard

theorem exists_subset_with_bernoulli_score
    {α : Type*} [DecidableEq α]
    (V : Finset α) (H : Finset (Finset α))
    (p : ℚ) (hp0 : 0 ≤ p) (hp1 : p ≤ 1) :
    ∃ R : Finset α, R ⊆ V ∧
      p * (V.card : ℚ) -
          ∑ S ∈ H.filter (fun S => S ⊆ V), p ^ S.card
        ≤
      (R.card : ℚ) -
          ((H.filter (fun S => S ⊆ R)).card : ℚ) := by
  let score : Finset α → ℚ := fun R =>
    (R.card : ℚ) - ((H.filter (fun S => S ⊆ R)).card : ℚ)
  have hp' : 0 ≤ 1 - p := sub_nonneg.mpr hp1
  have hweight (R : Finset α) : 0 ≤ bw V R p := by
    exact mul_nonneg (pow_nonneg hp0 _) (pow_nonneg hp' _)
  have haverage :
      ∑ R ∈ V.powerset, bw V R p * score R =
        p * (V.card : ℚ) -
          ∑ S ∈ H.filter (fun S => S ⊆ V), p ^ S.card := by
    simp only [score, mul_sub]
    rw [Finset.sum_sub_distrib, bw_card V p, bw_edges V H p]
  have hpow_nonempty : V.powerset.Nonempty :=
    ⟨∅, Finset.mem_powerset.mpr (Finset.empty_subset V)⟩
  obtain ⟨R, hRpow, hRmax⟩ :=
    Finset.exists_max_image V.powerset score hpow_nonempty
  refine ⟨R, Finset.mem_powerset.mp hRpow, ?_⟩
  change _ ≤ score R
  rw [← haverage]
  calc
    _ ≤ ∑ X ∈ V.powerset, bw V X p * score R := by
      apply Finset.sum_le_sum
      intro X hX
      exact mul_le_mul_of_nonneg_left (hRmax X hX) (hweight X)
    _ = score R := by
      rw [← Finset.sum_mul, bw_mass V p, one_mul]

theorem sumK5Hyperedges_card_eq_seven_le_square_witnesses
    (N : ℕ) :
    ((sumK5Hyperedges N).filter (fun S => S.card = 7)).card ≤
      (sumK5Witnesses N).card ^ 2 := by
  let progression : ℤ × ℤ → Finset ℤ := fun p =>
    Finset.univ.image
      (fun i : Fin 5 => p.1 + ((i : ℕ) : ℤ) * (p.2 - p.1))
  let encode : ℤ × ℤ → Finset ℤ := fun p =>
    sumK5PairSums (progression p)
  let encodings : Finset (Finset ℤ) :=
    ((sumK5Witnesses N) ×ˢ (sumK5Witnesses N)).image encode
  have hsub :
      (sumK5Hyperedges N).filter (fun S => S.card = 7) ⊆ encodings := by
    intro S hS
    rcases Finset.mem_filter.mp hS with ⟨hShyper, hScard⟩
    rcases Finset.mem_filter.mp hShyper with ⟨hSimage, _hScandidates⟩
    rcases Finset.mem_image.mp hSimage with ⟨C, hCfilter, rfl⟩
    rcases Finset.mem_filter.mp hCfilter with ⟨hCpowerset, hCcard⟩
    have hCsub : C ⊆ sumK5Witnesses N := Finset.mem_powerset.mp hCpowerset
    obtain ⟨a, d, hd, hCap⟩ :=
      sumK5PairSums_card_eq_seven_imp_arithmeticProgression C hCcard hScard
    have haC : a ∈ C := by
      rw [hCap]
      exact Finset.mem_image.mpr ⟨0, Finset.mem_univ 0, by simp⟩
    have hadC : a + d ∈ C := by
      rw [hCap]
      exact Finset.mem_image.mpr ⟨1, Finset.mem_univ 1, by simp⟩
    apply Finset.mem_image.mpr
    refine ⟨(a, a + d), Finset.mem_product.mpr ⟨hCsub haC, hCsub hadC⟩, ?_⟩
    dsimp [encode, progression]
    congr 1
    rw [hCap]
    congr 1
    funext i
    ring
  calc
    ((sumK5Hyperedges N).filter (fun S => S.card = 7)).card
        ≤ encodings.card := Finset.card_le_card hsub
    _ ≤ ((sumK5Witnesses N) ×ˢ (sumK5Witnesses N)).card :=
      Finset.card_image_le
    _ = (sumK5Witnesses N).card ^ 2 := by
      rw [Finset.card_product]
      simp [pow_two]

theorem sumK5Hyperedges_bernoulli_penalty_le
    (N : ℕ) (p : ℚ) (hp0 : 0 ≤ p) (hp1 : p ≤ 1) :
    (∑ S ∈ sumK5Hyperedges N, p ^ S.card) ≤
      (((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 +
      (Nat.choose ((sumK5Witnesses N).card) 5 : ℚ) * p ^ 8 := by
  let H := sumK5Hyperedges N
  have hseven :
      (∑ S ∈ H.filter (fun S => S.card = 7), p ^ S.card) ≤
        (((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 := by
    calc
      (∑ S ∈ H.filter (fun S => S.card = 7), p ^ S.card) =
          ∑ _S ∈ H.filter (fun S => S.card = 7), p ^ 7 := by
            apply Finset.sum_congr rfl
            intro S hS
            rw [(Finset.mem_filter.mp hS).2]
      _ = ((H.filter (fun S => S.card = 7)).card : ℚ) * p ^ 7 := by
        simp
      _ ≤ (((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 := by
        apply mul_le_mul_of_nonneg_right
        · exact_mod_cast sumK5Hyperedges_card_eq_seven_le_square_witnesses N
        · exact pow_nonneg hp0 7
  have hother :
      (∑ S ∈ H.filter (fun S => ¬ S.card = 7), p ^ S.card) ≤
        (Nat.choose ((sumK5Witnesses N).card) 5 : ℚ) * p ^ 8 := by
    calc
      (∑ S ∈ H.filter (fun S => ¬ S.card = 7), p ^ S.card) ≤
          ∑ _S ∈ H.filter (fun S => ¬ S.card = 7), p ^ 8 := by
            apply Finset.sum_le_sum
            intro S hS
            have hSge : 7 ≤ S.card :=
              sumK5Hyperedge_card_ge_seven N S (Finset.mem_filter.mp hS).1
            have hSne : S.card ≠ 7 := (Finset.mem_filter.mp hS).2
            have hS8 : 8 ≤ S.card := by
              omega
            exact pow_le_pow_of_le_one hp0 hp1 hS8
      _ = ((H.filter (fun S => ¬ S.card = 7)).card : ℚ) * p ^ 8 := by
        simp
      _ ≤ (H.card : ℚ) * p ^ 8 := by
        apply mul_le_mul_of_nonneg_right
        · exact_mod_cast Finset.card_filter_le H (fun S => ¬ S.card = 7)
        · exact pow_nonneg hp0 8
      _ ≤ (Nat.choose ((sumK5Witnesses N).card) 5 : ℚ) * p ^ 8 := by
        apply mul_le_mul_of_nonneg_right
        · exact_mod_cast sumK5Hyperedges_card_le_choose_witnesses N
        · exact pow_nonneg hp0 8
  rw [← Finset.sum_filter_add_sum_filter_not H (fun S => S.card = 7)]
  exact add_le_add hseven hother

theorem sumK5Free_iff_avoids_hyperedges
    (N : ℕ) (E : Finset ℤ)
    (hE : E ⊆ sumK5Candidates N) :
    SumK5Free N E ↔
      ∀ S ∈ sumK5Hyperedges N, ¬ S ⊆ E := by
  constructor
  · intro hfree S hS
    rcases Finset.mem_filter.mp hS with ⟨hSimage, _hScandidates⟩
    rcases Finset.mem_image.mp hSimage with ⟨C, hCfilter, rfl⟩
    rcases Finset.mem_filter.mp hCfilter with ⟨hCpowerset, hCcard⟩
    have hCsub : C ⊆ sumK5Witnesses N := Finset.mem_powerset.mp hCpowerset
    intro hsumsub
    apply hfree
    let c : Fin 5 → ℤ := fun i => (C.orderIsoOfFin hCcard i : ℤ)
    have hcinj : Function.Injective c := by
      intro i j hij
      apply (C.orderIsoOfFin hCcard).injective
      exact Subtype.ext hij
    refine ⟨c, hcinj, ?_, ?_⟩
    · intro i
      exact hCsub (C.orderIsoOfFin hCcard i).property
    · intro i j hij
      apply hsumsub
      apply Finset.mem_image.mpr
      refine ⟨(c i, c j), Finset.mem_offDiag.mpr ⟨?_, ?_, ?_⟩, rfl⟩
      · exact (C.orderIsoOfFin hCcard i).property
      · exact (C.orderIsoOfFin hCcard j).property
      · exact hcinj.ne (ne_of_lt hij)
  · intro havoid
    rintro ⟨c, hcinj, hcbound, hcsum⟩
    let C : Finset ℤ := Finset.univ.image c
    let S : Finset ℤ := sumK5PairSums C
    have hCcard : C.card = 5 := by
      dsimp [C]
      rw [Finset.card_image_of_injective _ hcinj]
      simp
    have hCsub : C ⊆ sumK5Witnesses N := by
      intro x hx
      rcases Finset.mem_image.mp hx with ⟨i, _hi, rfl⟩
      exact hcbound i
    have hSE : S ⊆ E := by
      intro s hs
      rcases Finset.mem_image.mp hs with ⟨p, hp, rfl⟩
      rcases Finset.mem_offDiag.mp hp with ⟨hpx, hpy, hpne⟩
      rcases Finset.mem_image.mp hpx with ⟨i, _hi, hi⟩
      rcases Finset.mem_image.mp hpy with ⟨j, _hj, hj⟩
      have hij : i ≠ j := by
        intro hij
        apply hpne
        rw [← hi, ← hj, hij]
      rcases lt_or_gt_of_ne hij with hij | hji
      · simpa [hi, hj] using hcsum i j hij
      · simpa [hi, hj, add_comm] using hcsum j i hji
    have hSin : S ∈ sumK5Hyperedges N := by
      apply Finset.mem_filter.mpr
      constructor
      · apply Finset.mem_image.mpr
        refine ⟨C, Finset.mem_filter.mpr ⟨Finset.mem_powerset.mpr hCsub, hCcard⟩, rfl⟩
      · exact fun s hs => hE (hSE hs)
    exact (havoid S hSin) hSE

theorem exists_sumK5Free_with_bernoulli_bound
    (N : ℕ) (p : ℚ) (hp0 : 0 ≤ p) (hp1 : p ≤ 1) :
    ∃ E : Finset ℤ,
      E ⊆ sumK5Candidates N ∧
      SumK5Free N E ∧
      p * ((sumK5Candidates N).card : ℚ) -
          ((((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 +
           (Nat.choose ((sumK5Witnesses N).card) 5 : ℚ) * p ^ 8)
        ≤ (E.card : ℚ) := by
  let V := sumK5Candidates N
  let H := sumK5Hyperedges N
  have hHV : H.filter (fun S => S ⊆ V) = H := by
    apply Finset.filter_eq_self.mpr
    intro S hS
    exact (Finset.mem_filter.mp hS).2
  obtain ⟨R, hRV, hRscore⟩ :=
    exists_subset_with_bernoulli_score V H p hp0 hp1
  rw [hHV] at hRscore
  have hpenalty := sumK5Hyperedges_bernoulli_penalty_le N p hp0 hp1
  have hHnonempty : ∀ S ∈ H, S.Nonempty := by
    intro S hS
    exact Finset.card_pos.mp
      (lt_of_lt_of_le (by omega) (sumK5Hyperedge_card_ge_seven N S hS))
  obtain ⟨E, hER, hEavoid, hdelete⟩ :=
    exists_subset_avoiding_hyperedges H hHnonempty R
  refine ⟨E, hER.trans hRV, ?_, ?_⟩
  · exact (sumK5Free_iff_avoids_hyperedges N E (hER.trans hRV)).2 hEavoid
  · have hbound :
        p * (V.card : ℚ) -
            ((((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 +
             (Nat.choose ((sumK5Witnesses N).card) 5 : ℚ) * p ^ 8)
          ≤ (R.card : ℚ) - ((H.filter (fun S => S ⊆ R)).card : ℚ) := by
      exact le_trans (sub_le_sub_left hpenalty (p * (V.card : ℚ))) hRscore
    refine le_trans (by simpa [V] using hbound) ?_
    by_cases hm : (H.filter (fun S => S ⊆ R)).card ≤ R.card
    · have hdeleteQ :
          ((R.card - (H.filter (fun S => S ⊆ R)).card : ℕ) : ℚ) ≤ E.card := by
        exact_mod_cast hdelete
      rw [Nat.cast_sub hm] at hdeleteQ
      exact hdeleteQ
    · have hmQ : (R.card : ℚ) < (H.filter (fun S => S ⊆ R)).card := by
        exact_mod_cast Nat.lt_of_not_ge hm
      have hEcard : (0 : ℚ) ≤ E.card := by positivity
      linarith

lemma sumK5Candidates_card_double_ge (N : ℕ) :
    N ≤ 2 * (sumK5Candidates N).card := by
  let f : ℕ → ℤ := fun i => 4 * (i : ℤ) + 2
  have hf : Function.Injective f := by
    intro i j h
    dsimp [f] at h
    omega
  have hsub : (Finset.range ((N + 1) / 2)).image f ⊆ sumK5Candidates N := by
    intro x hx
    rcases Finset.mem_image.mp hx with ⟨i, hi, rfl⟩
    simp only [Finset.mem_range] at hi
    apply Finset.mem_filter.mpr
    constructor
    · apply Finset.mem_Icc.mpr
      have hiN : 2 * i + 1 ≤ N := by omega
      have hiNZ : (2 * (i : ℤ) + 1) ≤ (N : ℤ) := by exact_mod_cast hiN
      dsimp [f]
      constructor <;> omega
    · dsimp [f]
      omega
  have hc : (N + 1) / 2 ≤ (sumK5Candidates N).card := by
    rw [← Finset.card_range ((N + 1) / 2),
      ← Finset.card_image_of_injective _ hf]
    exact Finset.card_le_card hsub
  omega

lemma sumK5Witnesses_card_le (N : ℕ) :
    (sumK5Witnesses N).card ≤ 3 * N := by
  simp only [sumK5Witnesses, Int.card_Icc]
  omega

theorem exists_sumK5Free_at_seventh_power
    (t : ℕ) (ht : 1 ≤ t) :
    ∃ E : Finset ℤ,
      E ⊆ sumK5Candidates (t ^ 7) ∧
      SumK5Free (t ^ 7) E ∧
      t ^ 3 ≤ 9 * E.card := by
  let p : ℚ := 1 / (4 * (t : ℚ) ^ 4)
  have htQ : (1 : ℚ) ≤ (t : ℚ) := by exact_mod_cast ht
  have htQpos : (0 : ℚ) < (t : ℚ) := lt_of_lt_of_le zero_lt_one htQ
  have hp0 : (0 : ℚ) ≤ p := by
    dsimp [p]
    positivity
  have hp1 : p ≤ (1 : ℚ) := by
    dsimp [p]
    rw [div_le_one (by positivity)]
    nlinarith [show (1 : ℚ) ≤ (t : ℚ) ^ 4 from one_le_pow₀ htQ]
  obtain ⟨E, hEsub, hEfree, hEbound⟩ :=
    exists_sumK5Free_with_bernoulli_bound (t ^ 7) p hp0 hp1
  refine ⟨E, hEsub, hEfree, ?_⟩
  let c : ℚ := ((sumK5Candidates (t ^ 7)).card : ℚ)
  let w : ℚ := ((sumK5Witnesses (t ^ 7)).card : ℚ)
  let q : ℚ := (Nat.choose ((sumK5Witnesses (t ^ 7)).card) 5 : ℚ)
  have hc : ((t : ℚ) ^ 7) ≤ 2 * c := by
    dsimp [c]
    exact_mod_cast sumK5Candidates_card_double_ge (t ^ 7)
  have hw : w ≤ 3 * (t : ℚ) ^ 7 := by
    dsimp [w]
    exact_mod_cast sumK5Witnesses_card_le (t ^ 7)
  have hw0 : (0 : ℚ) ≤ w := by dsimp [w]; positivity
  have hq : q ≤ w ^ 5 := by
    dsimp [q, w]
    exact_mod_cast Nat.choose_le_pow ((sumK5Witnesses (t ^ 7)).card) 5
  have hmass : (t : ℚ) ^ 3 / 8 ≤ p * c := by
    dsimp [p]
    rw [div_eq_mul_inv]
    field_simp
    nlinarith [hc]
  have hedge7 : w ^ 2 * p ^ 7 ≤ (9 / 16384 : ℚ) * (t : ℚ) ^ 3 := by
    have hsq : w ^ 2 ≤ (3 * (t : ℚ) ^ 7) ^ 2 := by
      exact pow_le_pow_left₀ hw0 hw 2
    have ht14 : (1 : ℚ) ≤ (t : ℚ) ^ 17 := one_le_pow₀ htQ
    dsimp [p]
    field_simp
    nlinarith [hsq]
  have hedge8 : q * p ^ 8 ≤ (243 / 65536 : ℚ) * (t : ℚ) ^ 3 := by
    have hw5 : w ^ 5 ≤ (3 * (t : ℚ) ^ 7) ^ 5 := by
      exact pow_le_pow_left₀ hw0 hw 5
    have hq' : q ≤ (3 * (t : ℚ) ^ 7) ^ 5 := hq.trans hw5
    dsimp [p]
    field_simp
    nlinarith [hq']
  have harith :
      (t : ℚ) ^ 3 / 9 ≤ p * c - (w ^ 2 * p ^ 7 + q * p ^ 8) := by
    nlinarith [hmass, hedge7, hedge8, pow_pos htQpos 3]
  have hEbound' :
      p * c - (w ^ 2 * p ^ 7 + q * p ^ 8) ≤ (E.card : ℚ) := by
    simpa [c, w, q] using hEbound
  have hfinalQ : ((t : ℚ) ^ 3) ≤ 9 * (E.card : ℚ) := by
    nlinarith [harith.trans hEbound']
  exact_mod_cast hfinalQ

theorem gFun_seven_lower_at_seventh_power
       (t : ℕ) (ht : 1 ≤ t) :
       t ^ 3 < 9 * gFun 7 (t ^ 7) := by
  obtain ⟨E, hEsub, hEfree, hEcard⟩ :=
    exists_sumK5Free_at_seventh_power t ht
  have hEinterval :
      E ⊆ Finset.Icc (1 : ℤ) (2 * ((t ^ 7 : ℕ) : ℤ)) := by
    intro e he
    exact (Finset.mem_filter.mp (hEsub he)).1
  have hEmod : ∀ e ∈ E, e % 4 = 2 := by
    intro e he
    exact (Finset.mem_filter.mp (hEsub he)).2
  have hE_lt : E.card < gFun 7 (t ^ 7) :=
    gFun_seven_gt_of_sumCliqueFree (t ^ 7) E hEinterval hEmod hEfree
  omega

theorem sumK5Free_ambient_transfer
    (M N : ℕ) (E : Finset ℤ)
    (hMN : M ≤ N)
    (hEsub : E ⊆ sumK5Candidates M)
    (hfree : SumK5Free M E) :
    SumK5Free N E := by
  unfold SumK5Free at hfree ⊢
  rintro ⟨c, hc_inj, hc_bound_N, hsum⟩
  apply hfree
  refine ⟨c, hc_inj, ?_, hsum⟩
  have hsum_Icc (i j : Fin 5) (hij : i ≠ j) :
      c i + c j ∈ Finset.Icc (1 : ℤ) (2 * (M : ℤ)) := by
    apply (Finset.mem_filter.mp (hEsub ?_)).1
    rcases lt_or_gt_of_ne hij with hij | hji
    · exact hsum i j hij
    · simpa [add_comm] using hsum j i hji
  intro i
  fin_cases i
  · exact witness_bounded_of_three_sums M (c 0) (c 1) (c 2)
      (hsum_Icc 0 1 (by decide)) (hsum_Icc 0 2 (by decide))
      (hsum_Icc 1 2 (by decide))
  · exact witness_bounded_of_three_sums M (c 1) (c 0) (c 2)
      (hsum_Icc 1 0 (by decide)) (hsum_Icc 1 2 (by decide))
      (hsum_Icc 0 2 (by decide))
  · exact witness_bounded_of_three_sums M (c 2) (c 0) (c 1)
      (hsum_Icc 2 0 (by decide)) (hsum_Icc 2 1 (by decide))
      (hsum_Icc 0 1 (by decide))
  · exact witness_bounded_of_three_sums M (c 3) (c 0) (c 1)
      (hsum_Icc 3 0 (by decide)) (hsum_Icc 3 1 (by decide))
      (hsum_Icc 0 1 (by decide))
  · exact witness_bounded_of_three_sums M (c 4) (c 0) (c 1)
      (hsum_Icc 4 0 (by decide)) (hsum_Icc 4 1 (by decide))
      (hsum_Icc 0 1 (by decide))

theorem gFun_seven_lower_of_seventh_power_le
       (t N : ℕ) (ht : 1 ≤ t) (hpow : t ^ 7 ≤ N) :
       t ^ 3 < 9 * gFun 7 N := by
  obtain ⟨E, hEsub, hEfree, hEcard⟩ :=
    exists_sumK5Free_at_seventh_power t ht
  have hEinterval :
      E ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
    intro e he
    have heIcc := (Finset.mem_filter.mp (hEsub he)).1
    apply Finset.mem_Icc.mpr
    have hpowZ : ((t ^ 7 : ℕ) : ℤ) ≤ (N : ℤ) := by
      exact_mod_cast hpow
    exact ⟨(Finset.mem_Icc.mp heIcc).1, by
      linarith [(Finset.mem_Icc.mp heIcc).2]⟩
  have hEmod : ∀ e ∈ E, e % 4 = 2 := by
    intro e he
    exact (Finset.mem_filter.mp (hEsub he)).2
  have hEfreeN : SumK5Free N E :=
    sumK5Free_ambient_transfer (t ^ 7) N E hpow hEsub hEfree
  have hE_lt : E.card < gFun 7 N :=
    gFun_seven_gt_of_sumCliqueFree N E hEinterval hEmod hEfreeN
  omega

theorem exists_seventh_power_scale
    (N : ℕ) (hN : 1 ≤ N) :
    ∃ t : ℕ, 1 ≤ t ∧ t ^ 7 ≤ N ∧ N < 128 * t ^ 7 := by
  let t := Nat.nthRoot 7 N
  have hpow : t ^ 7 ≤ N := by
    exact Nat.pow_nthRoot_le (Or.inl (by norm_num))
  have hnext : N < (t + 1) ^ 7 := by
    exact Nat.lt_pow_nthRoot_add_one (by norm_num) N
  have ht : 1 ≤ t := by
    rw [show t = Nat.nthRoot 7 N by rfl]
    rw [Nat.le_nthRoot_iff (by norm_num)]
    simpa using hN
  refine ⟨t, ht, hpow, lt_of_lt_of_le hnext ?_⟩
  have htwo : t + 1 ≤ 2 * t := by omega
  calc
    (t + 1) ^ 7 ≤ (2 * t) ^ 7 := Nat.pow_le_pow_left htwo 7
    _ = 128 * t ^ 7 := by ring

theorem gFun_seven_lower_all_ambient_nat_power
    (N : ℕ) (hN : 1 ≤ N) :
    N ^ 3 < (72 * gFun 7 N) ^ 7 := by
  obtain ⟨t, ht, hpow, hscale⟩ := exists_seventh_power_scale N hN
  have htg : t ^ 3 < 9 * gFun 7 N :=
    gFun_seven_lower_of_seventh_power_le t N ht hpow
  have hcube : N ^ 3 < (128 * t ^ 7) ^ 3 :=
    Nat.pow_lt_pow_left hscale (by norm_num)
  have hscaled : 8 * t ^ 3 < 72 * gFun 7 N := by
    omega
  have hseventh : (8 * t ^ 3) ^ 7 < (72 * gFun 7 N) ^ 7 :=
    Nat.pow_lt_pow_left hscaled (by norm_num)
  calc
    N ^ 3 < (128 * t ^ 7) ^ 3 := hcube
    _ = (8 * t ^ 3) ^ 7 := by ring
    _ < (72 * gFun 7 N) ^ 7 := hseventh

theorem gFun_seven_lower_all_ambient_real_rpow
    (N : ℕ) (hN : 1 ≤ N) :
    (N : ℝ) ^ (3 / 7 : ℝ) < 72 * (gFun 7 N : ℝ) := by
  have hnat := gFun_seven_lower_all_ambient_nat_power N hN
  have hpow :
      (N : ℝ) ^ 3 < (72 * (gFun 7 N : ℝ)) ^ 7 := by
    exact_mod_cast hnat
  have hroot := Real.rpow_lt_rpow
    (show 0 ≤ (N : ℝ) ^ 3 by positivity) hpow
    (show 0 < (1 / 7 : ℝ) by norm_num)
  calc
    (N : ℝ) ^ (3 / 7 : ℝ) = ((N : ℝ) ^ 3) ^ (1 / 7 : ℝ) := by
      rw [← Real.rpow_natCast]
      rw [← Real.rpow_mul (by positivity)]
      congr 1
      norm_num
    _ < ((72 * (gFun 7 N : ℝ)) ^ 7) ^ (1 / 7 : ℝ) := hroot
    _ = 72 * (gFun 7 N : ℝ) := by
      rw [← Real.rpow_natCast]
      rw [← Real.rpow_mul (by positivity)]
      norm_num

/-- Executable check that `E` is an admissible candidate set avoiding every
deduplicated five-witness pair-sum hyperedge. -/
def sumK5FreeCheck (N : ℕ) (E : Finset ℤ) : Bool :=
  decide (E ⊆ sumK5Candidates N) &&
    decide (∀ S ∈ sumK5Hyperedges N, ¬ S ⊆ E)

theorem sumK5FreeCheck_eq_true_iff
    (N : ℕ) (E : Finset ℤ) :
    sumK5FreeCheck N E = true ↔
      E ⊆ sumK5Candidates N ∧ SumK5Free N E := by
  constructor
  · intro hcheck
    rw [sumK5FreeCheck, Bool.and_eq_true] at hcheck
    have hE : E ⊆ sumK5Candidates N := of_decide_eq_true hcheck.1
    have havoid : ∀ S ∈ sumK5Hyperedges N, ¬ S ⊆ E := by
      exact of_decide_eq_true hcheck.2
    exact ⟨hE, (sumK5Free_iff_avoids_hyperedges N E hE).2 havoid⟩
  · rintro ⟨hE, hfree⟩
    rw [sumK5FreeCheck, Bool.and_eq_true]
    exact ⟨decide_eq_true hE,
      decide_eq_true ((sumK5Free_iff_avoids_hyperedges N E hE).1 hfree)⟩

/-- The largest cardinality of a `K₅`-free subset of the possible sums. -/
noncomputable def sumK5FreeOpt (N : ℕ) : ℕ :=
  ((sumK5Candidates N).powerset.filter (SumK5Free N)).sup Finset.card

theorem sumK5FreeOpt_lt_gFun (N : ℕ) :
    sumK5FreeOpt N < gFun 7 N := by
  let F : Finset (Finset ℤ) :=
    (sumK5Candidates N).powerset.filter (SumK5Free N)
  have hempty_free : SumK5Free N ∅ := by
    rintro ⟨c, _hc_inj, _hc_bound, hc_sum⟩
    have := hc_sum 0 1 (by decide)
    simp at this
  have hFne : F.Nonempty := by
    refine ⟨∅, ?_⟩
    simp [F, hempty_free]
  have hmax := Finset.sup_mem_of_nonempty (f := Finset.card) hFne
  change sumK5FreeOpt N ∈ Finset.card '' (↑F : Set (Finset ℤ)) at hmax
  rcases hmax with ⟨E, hEF, hEcard⟩
  have hEF' : E ⊆ sumK5Candidates N ∧ SumK5Free N E := by
    simpa [F] using hEF
  have hEsub : E ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
    intro e he
    exact (Finset.mem_filter.mp (hEF'.1 he)).1
  have hE4 : ∀ e ∈ E, e % 4 = 2 := by
    intro e he
    exact (Finset.mem_filter.mp (hEF'.1 he)).2
  rw [← hEcard]
  exact gFun_seven_gt_of_sumCliqueFree N E hEsub hE4 hEF'.2

/-- The positive CES threshold function used by the upstream route. -/
noncomputable def fFunPos : ℕ → ℝ → ℝ
  | 0, _ | 1, _ | 2, _ => 0
  | 3, x => 2 * Real.sqrt (x / 2) + 4 * (x / 2) ^ ((1 : ℝ) / 4) + 11
  | n + 4, x => Real.sqrt (2 * x * fFunPos (n + 3) x + 1 / 4) + 1 / 2

/-- The explicit comparison majorant used by the upstream CES certificate. -/
noncomputable def boundPos (k : ℕ) (x : ℝ) : ℝ :=
  x ^ (1 - 1 / (2 : ℝ) ^ ((k : ℝ) - 2)) +
    15 * x ^ (1 - 3 / (2 : ℝ) ^ ((k : ℝ) - 1))

/-- The corrected explicit majorant for `fFunPos (m + 3)`. -/
noncomputable def boundPos_n (m : Nat) (x : Real) : Real :=
  (2 : Real) ^ ((1 : Real) - 1 / (2 : Real) ^ (m + 1)) *
    x ^ ((1 : Real) - 1 / (2 : Real) ^ (m + 1)) +
  15 * x ^ ((1 : Real) - 3 / (2 : Real) ^ (m + 2))

private theorem fFunPos_le_boundPos_n_base (x : Real) (hx : 1 ≤ x) :
    fFunPos 3 x ≤ boundPos_n 0 x := by
  unfold boundPos_n
  simp [fFunPos]
  norm_num [← Real.sqrt_eq_rpow]
  rw [show (x / 2 : Real) ^ (1 / 4 : Real) =
      (x ^ (1 / 4 : Real)) / (2 ^ (1 / 4 : Real)) by
    rw [Real.div_rpow (by positivity) (by positivity)]]
  ring_nf
  norm_num
  rw [← Real.sqrt_div_self]
  ring_nf
  rw [← Real.rpow_neg] <;> norm_num
  nlinarith [show x ^ (1 / 4 : Real) ≥ 1 by
      exact Real.one_le_rpow hx (by norm_num),
    show (2 : Real) ^ (-(1 / 4 : Real)) ≤ 1 by
      rw [Real.rpow_le_one_iff_of_pos] <;> norm_num]

private theorem fFunPos_le_boundPos_n_step (n : Nat)
    (ih : ∀ x : Real, 1 ≤ x → fFunPos (n + 3) x ≤ boundPos_n n x)
    (x : Real) (hx : 1 ≤ x) :
    fFunPos (n + 4) x ≤ boundPos_n (n + 1) x := by
  have h_ind : fFunPos (n + 4) x ≤
      Real.sqrt (2 * x * boundPos_n n x + 1 / 4) + 1 / 2 := by
    refine add_le_add (Real.sqrt_le_sqrt ?_) le_rfl
    gcongr
    exact ih x hx
  refine le_trans h_ind ?_
  rw [show boundPos_n (n + 1) x =
      (2 : Real) ^ ((1 : Real) - 1 / (2 : Real) ^ (n + 2)) *
          x ^ ((1 : Real) - 1 / (2 : Real) ^ (n + 2)) +
        15 * x ^ ((1 : Real) - 3 / (2 : Real) ^ (n + 3)) by rfl]
  have h_simp :
      2 * (2 : Real) ^ (1 - 1 / (2 : Real) ^ (n + 2)) *
          x ^ (1 - 1 / (2 : Real) ^ (n + 2)) *
          (15 * x ^ (1 - 3 / (2 : Real) ^ (n + 3))) ≥
        (2 : Real) ^ (1 - 1 / (2 : Real) ^ (n + 2)) *
          x ^ (1 - 1 / (2 : Real) ^ (n + 2)) +
          15 * x ^ (1 - 3 / (2 : Real) ^ (n + 3)) := by
    have h_one : (2 : Real) ^ (1 - 1 / (2 : Real) ^ (n + 2)) *
        x ^ (1 - 1 / (2 : Real) ^ (n + 2)) ≥ 1 := by
      exact one_le_mul_of_one_le_of_one_le
        (Real.one_le_rpow (by norm_num)
          (sub_nonneg.2 <| div_le_self (by norm_num) <| one_le_pow₀ <| by norm_num))
        (Real.one_le_rpow hx
          (sub_nonneg.2 <| div_le_self (by norm_num) <| one_le_pow₀ <| by norm_num))
    nlinarith [show (15 : Real) * x ^ (1 - 3 / (2 : Real) ^ (n + 3)) ≥ 15 by
      exact le_mul_of_one_le_right (by norm_num)
        (Real.one_le_rpow hx (sub_nonneg.mpr <| by
          rw [div_le_iff₀ (by positivity)]
          linarith [pow_le_pow_right₀ (by norm_num : (1 : Real) ≤ 2)
            (by linarith : n + 3 ≥ 3)]))]
  rw [← le_sub_iff_add_le']
  rw [le_sub_comm, Real.sqrt_le_left]
  · rw [show boundPos_n n x =
        (2 : Real) ^ ((1 : Real) - 1 / (2 : Real) ^ (n + 1)) *
            x ^ ((1 : Real) - 1 / (2 : Real) ^ (n + 1)) +
          15 * x ^ ((1 : Real) - 3 / (2 : Real) ^ (n + 2)) by rfl]
    ring_nf at *
    norm_num at *
    norm_num [sq, mul_assoc, ← Real.rpow_add (by positivity : 0 < x),
      ← Real.rpow_add (by positivity : 0 < (2 : Real))] at *
    ring_nf at *
    norm_num at *
    norm_num [Real.rpow_add (by positivity : 0 < (2 : Real)),
      Real.rpow_add (by positivity : 0 < x)] at *
    ring_nf at *
    norm_num at *
    nlinarith [show 0 < x ^ 2 * 2 ^ (-((1 / 2 : Real) ^ n * (1 / 4))) *
        x ^ (-((1 / 2 : Real) ^ n * (5 / 8))) by positivity,
      show 0 < x ^ 2 * x ^ (-((1 / 2 : Real) ^ n * (3 / 4))) by positivity]
  · exact sub_nonneg_of_le (le_trans (by norm_num)
      (add_le_add
        (one_le_mul_of_one_le_of_one_le
          (Real.one_le_rpow (by norm_num)
            (sub_nonneg.mpr <| div_le_self zero_le_one <| one_le_pow₀ <| by norm_num))
          (Real.one_le_rpow hx
            (sub_nonneg.mpr <| div_le_self zero_le_one <| one_le_pow₀ <| by norm_num)))
        (one_le_mul_of_one_le_of_one_le (by norm_num)
          (Real.one_le_rpow hx (sub_nonneg.mpr <| by
            rw [div_le_iff₀ (by positivity)]
            linarith [pow_le_pow_right₀ (by norm_num : (1 : Real) ≤ 2)
              (show n + 3 ≥ 3 by linarith)])))))

theorem fFunPos_le_boundPos_n (m : Nat) :
    ∀ x : Real, 1 ≤ x →
      fFunPos (m + 3) x ≤ boundPos_n m x := by
  induction m with
  | zero => exact fun x hx => fFunPos_le_boundPos_n_base x hx
  | succ n ih => exact fun x hx => fFunPos_le_boundPos_n_step n ih x hx

lemma HasPosPairwiseSums.mono {A B : Finset ℤ} {k : ℕ}
    (hAB : A ⊆ B) (h : HasPosPairwiseSums A k) :
    HasPosPairwiseSums B k := by
  rcases h with ⟨b, hb_inj, hb_pos, hb_sum⟩
  exact ⟨b, hb_inj, hb_pos, fun i j hij => hAB (hb_sum i j hij)⟩

lemma HasPosPairwiseSums.toHasPairwiseSums {A : Finset ℤ} {k : ℕ}
    (h : HasPosPairwiseSums A k) :
    HasPairwiseSums A k := by
  rcases h with ⟨b, hb_inj, _hb_pos, hb_sum⟩
  exact ⟨b, hb_inj, hb_sum⟩

/-- If `k + 1` arbitrary integer witnesses have all pairwise sums in the
positive interval, deleting at most one nonpositive witness leaves `k`
positive witnesses. -/
lemma HasPairwiseSums_succ_to_HasPosPairwiseSums
    {A : Finset ℤ} {k n : ℕ}
    (hA : A ⊆ Icc (1 : ℤ) (2 * (n : ℤ)))
    (h : HasPairwiseSums A (k + 1)) :
    HasPosPairwiseSums A k := by
  obtain ⟨b, hb_inj, hb_sum⟩ := h
  obtain ⟨i, hi⟩ :
      ∃ i : Fin (k + 1), ∀ j : Fin (k + 1), j ≠ i → 0 < b j := by
    have h_nonpos :
        (Finset.univ.filter (fun i : Fin (k + 1) => b i ≤ 0)).card ≤ 1 := by
      have h_two_nonpos :
          ∀ i j : Fin (k + 1), i ≠ j → b i ≤ 0 → b j ≤ 0 → False := by
        intro i j hij hi_nonpos hj_nonpos
        rcases lt_or_gt_of_ne hij with hij_lt | hji_lt
        · have hsum := Finset.mem_Icc.mp (hA (hb_sum i j hij_lt))
          linarith
        · have hsum := Finset.mem_Icc.mp (hA (hb_sum j i hji_lt))
          linarith
      exact Finset.card_le_one.mpr fun i hi_mem j hj_mem =>
        Classical.not_not.mp fun hij =>
          h_two_nonpos i j hij
            (Finset.mem_filter.mp hi_mem).2
            (Finset.mem_filter.mp hj_mem).2
    interval_cases hcard :
        (Finset.univ.filter (fun i : Fin (k + 1) => b i ≤ 0)).card <;>
      simp_all +decide [Finset.card_eq_one]
    obtain ⟨i, hi_filter⟩ := ‹_›
    refine ⟨i, ?_⟩
    intro j hji
    rw [Finset.ext_iff] at hi_filter
    specialize hi_filter j
    aesop
  refine ⟨fun j => b (Fin.succAbove i j), ?_, ?_, ?_⟩
  · exact hb_inj.comp Fin.succAbove_right_injective
  · intro j
    exact hi (Fin.succAbove i j) (Fin.succAbove_ne i j)
  · intro a₁ a₂ ha
    have hne : Fin.succAbove i a₁ ≠ Fin.succAbove i a₂ := by
      exact Fin.succAbove_right_injective.ne (ne_of_lt ha)
    rcases lt_or_gt_of_ne hne with hlt | hgt
    · exact hb_sum _ _ hlt
    · simpa [add_comm] using hb_sum _ _ hgt

/-- Positive subset-sum CES package from the upstream Erdős 866 source. -/
def HasPosSubsetSumsContaining (A : Finset ℤ) : (k : ℕ) → Prop
  | 0 => True
  | k + 1 => ∃ b : Fin (k + 1) → ℤ,
    (∀ i : Fin (k + 1), 0 < b i) ∧
    (∀ i j : Fin (k + 1), 1 ≤ i.val → 1 ≤ j.val → i ≠ j → b i ≠ b j) ∧
    (∀ S : Finset (Fin (k + 1)), (0 : Fin (k + 1)) ∈ S → ∑ i ∈ S, b i ∈ A)

lemma pos_subsetsums_to_pairwise (A : Finset ℤ) (k : ℕ) (hk : 3 ≤ k)
    (heven : ∀ a ∈ A, (2 : ℤ) ∣ a)
    (hSSC : HasPosSubsetSumsContaining A k) :
    HasPosPairwiseSums A k := by
  rcases k with (_ | _ | k) <;> simp_all +decide [HasPosSubsetSumsContaining]
  obtain ⟨b, hb₁, hb₂, hb₃⟩ := hSSC
  have hb_pos : 0 < b 0 := hb₁ 0
  have hb_even : (2 : ℤ) ∣ b 0 := by
    simpa using heven _ (hb₃ {0} (by simp +decide))
  use fun i => if i = 0 then b 0 / 2 else b 0 / 2 + b i
  refine ⟨?_, ?_, ?_⟩
  · intro i j
    by_cases hi : i = 0 <;> by_cases hj : j = 0 <;> simp_all +decide
    · exact fun h => absurd h (ne_of_gt (hb₁ j))
    · linarith [hb₁ i]
    · exact fun h => Classical.not_not.1 fun hi' =>
        hb₂ i j (Fin.pos_iff_ne_zero.2 hi) (Fin.pos_iff_ne_zero.2 hj) hi' h
  · grind +ring
  · intro i j hij
    convert hb₃ {0, i, j} (by aesop) using 1
    · simp +decide
      ring_nf
      grind

lemma ceslemprelim_pos_base3 (A₀ : Finset ℤ) (hne : A₀.Nonempty)
    (heven : ∀ a ∈ A₀, (2 : ℤ) ∣ a) (hpos : ∀ a ∈ A₀, 2 ≤ a)
    (hrange : 2 ≤ A₀.max' hne - A₀.min' hne)
    (hcard : (A₀.card : ℝ) > fFunPos 3 (↑(A₀.max' hne - A₀.min' hne))) :
    HasPosSubsetSumsContaining A₀ 3 := by
  set N := (A₀.max' hne - A₀.min' hne) / 2
  set B := A₀.image (fun x => x / 2)
  have h_pairs : ∃ Δ : ℤ, 0 < Δ ∧ (B.filter (fun x => x + Δ ∈ B)).card ≥ 3 := by
    have h_pairs : ∑ Δ ∈ Finset.Icc 1 N, (B.filter (fun x => x + Δ ∈ B)).card ≥
        (B.card : ℝ) * ((B.card : ℝ) - 1) / 2 := by
      have h_pairs : ∑ Δ ∈ Finset.Icc 1 N, (B.filter (fun x => x + Δ ∈ B)).card ≥
          (∑ x ∈ B, ∑ y ∈ B, if x < y then 1 else 0) := by
        have h_pairs : ∀ x ∈ B, ∀ y ∈ B, x < y → ∃ Δ ∈ Finset.Icc 1 N, x + Δ = y := by
          intros x hx y hy hxy
          obtain ⟨a, ha, rfl⟩ := Finset.mem_image.mp hx
          obtain ⟨b, hb, rfl⟩ := Finset.mem_image.mp hy
          have h_diff : 1 ≤ (b / 2) - (a / 2) ∧ (b / 2) - (a / 2) ≤ N := by
            exact ⟨by linarith,
              Int.le_ediv_of_mul_le (by norm_num) (by
                linarith [Int.ediv_mul_cancel (heven a ha), Int.ediv_mul_cancel (heven b hb),
                  Finset.min'_le _ _ ha, Finset.le_max' _ _ ha,
                  Finset.min'_le _ _ hb, Finset.le_max' _ _ hb])⟩
          exact ⟨b / 2 - a / 2, Finset.mem_Icc.mpr ⟨by linarith, by linarith⟩, by ring⟩
        have h_pairs : ∀ x ∈ B, ∀ y ∈ B, x < y →
            ∑ Δ ∈ Finset.Icc 1 N, (if x + Δ = y then 1 else 0) ≥ 1 := by
          intro x hx y hy hxy
          obtain ⟨Δ, hΔ₁, hΔ₂⟩ := h_pairs x hx y hy hxy
          exact le_trans (by aesop) (Finset.single_le_sum (fun Δ _ => by positivity) hΔ₁)
        have h_pairs : ∑ x ∈ B, ∑ y ∈ B, (if x < y then 1 else 0) ≤
            ∑ Δ ∈ Finset.Icc 1 N, ∑ x ∈ B, ∑ y ∈ B, (if x + Δ = y then 1 else 0) := by
          have h_pairs : ∑ x ∈ B, ∑ y ∈ B, (if x < y then 1 else 0) ≤
              ∑ x ∈ B, ∑ y ∈ B, ∑ Δ ∈ Finset.Icc 1 N, (if x + Δ = y then 1 else 0) := by
            exact Finset.sum_le_sum fun x hx => Finset.sum_le_sum fun y hy => by
              specialize h_pairs x hx y hy
              aesop
          convert h_pairs using 1
          exact Finset.sum_comm.trans (Finset.sum_congr rfl fun _ _ => Finset.sum_comm)
        refine le_trans h_pairs ?_
        simp +decide
      have h_pairs : ∑ x ∈ B, ∑ y ∈ B, (if x < y then 1 else 0) =
          (B.card * (B.card - 1)) / 2 := by
        have h_pairs : ∑ x ∈ B, ∑ y ∈ B, (if x < y then 1 else 0) =
            ∑ x ∈ B, ∑ y ∈ B, (if x > y then 1 else 0) := by
          rw [Finset.sum_comm]
        have h_pairs : ∑ x ∈ B, ∑ y ∈ B, (if x < y then 1 else 0) +
              ∑ x ∈ B, ∑ y ∈ B, (if x > y then 1 else 0) +
              ∑ x ∈ B, ∑ y ∈ B, (if x = y then 1 else 0) = B.card * B.card := by
          simp +decide only [← sum_add_distrib]
          rw [Finset.sum_congr rfl fun x hx => Finset.sum_congr rfl fun y hy => ?_]
          rotate_left
          use fun x y => 1
          · grind
          · norm_num
        simp_all +decide
        exact Eq.symm (Nat.div_eq_of_eq_mul_left zero_lt_two (by
          nlinarith only [Nat.sub_add_cancel
            (show 1 ≤ Finset.card B from Finset.card_pos.mpr
              ⟨_, Finset.mem_image_of_mem _ (Finset.min'_mem _ hne)⟩), h_pairs]))
      rcases k : Finset.card B with (_ | _ | k) <;> simp_all +decide
      · exact Finset.sum_nonneg fun _ _ => Nat.cast_nonneg _
      · rw [div_le_iff₀] <;> norm_cast
        nlinarith [Nat.div_mul_cancel
          (show 2 ∣ (‹_› + 1 + 1) * (‹_› + 1) from
            Nat.dvd_of_mod_eq_zero (by norm_num [Nat.add_mod, Nat.mod_two_of_bodd]))]
    have h_card_B : (B.card : ℝ) > 2 * Real.sqrt N + 4 * N ^ ((1 : ℝ) / 4) + 11 := by
      rw [Finset.card_image_of_injOn]
      · refine lt_of_le_of_lt ?_ hcard
        rw [show (A₀.max' hne - A₀.min' hne : ℤ) = 2 * N by
          rw [Int.mul_ediv_cancel']
          exact even_iff_two_dvd.mp (by
            exact even_iff_two_dvd.mpr (by
              exact Int.dvd_of_emod_eq_zero (by
                rw [Int.sub_emod, Int.emod_eq_zero_of_dvd (heven _ <| Finset.max'_mem _ _),
                  Int.emod_eq_zero_of_dvd (heven _ <| Finset.min'_mem _ _)]
                norm_num)))]
        norm_num [fFunPos]
      · exact fun x hx y hy hxy => by
          linarith [Int.ediv_mul_cancel (heven x hx), Int.ediv_mul_cancel (heven y hy)]
    contrapose! h_pairs
    refine lt_of_le_of_lt
      (Nat.cast_le.mpr <| Finset.sum_le_sum fun x hx => Nat.le_of_lt_succ <|
        h_pairs x <| Finset.mem_Icc.mp hx |>.1) ?_
    norm_num
    rcases N with (_ | _ | N) <;> norm_num at *
    · rename_i k
      rcases k with (_ | _ | k) <;> norm_num at *
      · exact mul_pos (Nat.cast_pos.mpr (pos_of_gt h_card_B))
          (sub_pos.mpr (Nat.one_lt_cast.mpr (lt_of_le_of_lt (by norm_num) h_card_B)))
      · nlinarith [show (B.card : ℝ) ≥ 18 by exact_mod_cast h_card_B]
      · nlinarith [show 1 ≤ Real.sqrt (k + 1 + 1) by
            exact Real.le_sqrt_of_sq_le (by linarith),
          show 1 ≤ (k + 1 + 1 : ℝ) ^ (1 / 4 : ℝ) by
            exact Real.one_le_rpow (by linarith) (by norm_num),
          Real.mul_self_sqrt (show 0 ≤ (k : ℝ) + 1 + 1 by linarith)]
    · norm_num [Real.rpow_def_of_neg] at h_card_B
      nlinarith [show 0 < Real.cos (1 / 4 * Real.pi) by
        exact Real.cos_pos_of_mem_Ioo ⟨by linarith [Real.pi_pos], by linarith [Real.pi_pos]⟩]
    · exact mul_pos
        (Nat.cast_pos.mpr (Finset.card_pos.mpr ⟨_, Finset.mem_image_of_mem _ (Finset.min'_mem _ hne)⟩))
        (sub_pos.mpr (Nat.one_lt_cast.mpr (Finset.one_lt_card.mpr
          ⟨_, Finset.mem_image_of_mem _ (Finset.min'_mem _ hne),
            _, Finset.mem_image_of_mem _ (Finset.max'_mem _ hne), by
              linarith [hpos _ (Finset.min'_mem _ hne), hpos _ (Finset.max'_mem _ hne),
                Int.ediv_mul_cancel (heven _ (Finset.min'_mem _ hne)),
                Int.ediv_mul_cancel (heven _ (Finset.max'_mem _ hne))]⟩)))
  obtain ⟨Δ, hΔ_pos, hΔ_pairs⟩ := h_pairs
  obtain ⟨a₁, a₂, a₃, ha₁, ha₂, ha₃, ha₁₂, ha₂₃⟩ :
      ∃ a₁ a₂ a₃ : ℤ, a₁ ∈ B ∧ a₂ ∈ B ∧ a₃ ∈ B ∧ a₁ < a₂ ∧ a₂ < a₃ ∧
        a₁ + Δ ∈ B ∧ a₂ + Δ ∈ B ∧ a₃ + Δ ∈ B := by
    obtain ⟨s, hs⟩ := Finset.exists_subset_card_eq hΔ_pairs
    obtain ⟨a₁, a₂, a₃, ha₁, ha₂, ha₃⟩ :
        ∃ a₁ a₂ a₃ : ℤ, a₁ ∈ s ∧ a₂ ∈ s ∧ a₃ ∈ s ∧ a₁ < a₂ ∧ a₂ < a₃ := by
      rcases Finset.card_eq_three.mp hs.2 with ⟨a₁, a₂, a₃, ha₁, ha₂, ha₃⟩
      cases lt_trichotomy a₁ a₂ <;> cases lt_trichotomy a₂ a₃ <;>
        cases lt_trichotomy a₁ a₃ <;> aesop
    exact ⟨a₁, a₂, a₃,
      Finset.mem_filter.mp (hs.1 ha₁) |>.1,
      Finset.mem_filter.mp (hs.1 ha₂) |>.1,
      Finset.mem_filter.mp (hs.1 ha₃.1) |>.1,
      ha₃.2.1, ha₃.2.2,
      Finset.mem_filter.mp (hs.1 ha₁) |>.2,
      Finset.mem_filter.mp (hs.1 ha₂) |>.2,
      Finset.mem_filter.mp (hs.1 ha₃.1) |>.2⟩
  by_cases h_case : a₂ = a₁ + Δ
  · use ![2 * a₁, 2 * (a₃ - a₁), 2 * Δ]
    simp_all +decide [Fin.forall_fin_succ]
    refine ⟨⟨?_, ?_⟩, ⟨?_, ?_⟩, ?_⟩ <;> try linarith
    · grind
    · intro S hS
      fin_cases S <;> simp_all +decide
      · grind
      · grind
      · grind
      · obtain ⟨x, hx, hx'⟩ := Finset.mem_image.mp ha₃
        obtain ⟨y, hy, hy'⟩ := Finset.mem_image.mp ha₂₃.2.2.2
        use by
          convert hy using 1
          linarith [Int.ediv_mul_cancel (heven _ hx), Int.ediv_mul_cancel (heven _ hy)]
  · use ![2 * a₁, 2 * (a₂ - a₁), 2 * Δ]
    simp_all +decide [Fin.forall_fin_succ]
    refine ⟨?_, ?_, ?_⟩
    · grind
    · grind
    · intro S hS
      fin_cases S <;> simp_all +decide
      · rw [Finset.mem_image] at ha₁
        obtain ⟨x, hx, rfl⟩ := ha₁
        specialize heven x hx
        obtain ⟨k, hk⟩ := heven
        aesop
      · rw [Finset.mem_image] at ha₂
        obtain ⟨x, hx, rfl⟩ := ha₂
        convert hx using 1
        linarith [Int.ediv_mul_cancel (heven x hx)]
      · grind
      · grind

private lemma fFunPos_ge_one_early (k : ℕ) (hk : 3 ≤ k) (x : ℝ) (hx : 2 ≤ x) :
    1 ≤ fFunPos k x := by
  induction' k, Nat.succ_le_iff.mpr hk using Nat.le_induction with k ih <;>
    unfold fFunPos <;> norm_num at *
  · exact le_add_of_nonneg_of_le (by positivity) (by norm_num)
  · rcases k with (_ | _ | _ | k) <;> norm_num at *
    exact le_add_of_le_of_nonneg (Real.le_sqrt_of_sq_le (by nlinarith)) (by norm_num)

private lemma fFunPos_mono_early (k : ℕ) (hk : 3 ≤ k) (x y : ℝ)
    (hx : 2 ≤ x) (hxy : x ≤ y) :
    fFunPos k x ≤ fFunPos k y := by
  induction' k, Nat.succ_le_iff.mpr hk using Nat.le_induction with k ih generalizing x y
  · unfold fFunPos
    norm_num
    gcongr
  · rcases k with (_ | _ | _ | k) <;> norm_num [fFunPos] at *
    gcongr
    · exact le_trans (by norm_num) (fFunPos_ge_one_early _ (by linarith) _ (by linarith))
    · linarith
    · solve_by_elim

lemma ceslemgeneral_pos_pigeonhole_strong (k : ℕ) (hk : 4 ≤ k)
    (A₀ : Finset ℤ) (hne : A₀.Nonempty)
    (heven : ∀ a ∈ A₀, (2 : ℤ) ∣ a)
    (hrange : 2 ≤ A₀.max' hne - A₀.min' hne)
    (hcard : (A₀.card : ℝ) > fFunPos k (↑(A₀.max' hne - A₀.min' hne))) :
    ∃ d : ℤ, 2 ≤ d ∧ d ≤ A₀.max' hne - A₀.min' hne ∧ (2 : ℤ) ∣ d ∧
      ((A₀.filter (fun a => a + d ∈ A₀)).card : ℝ) >
        2 * fFunPos (k - 1) (↑(A₀.max' hne - A₀.min' hne)) := by
  revert A₀ hne heven hrange hcard
  intro A₀ hne heven hrange hcard
  have h_pigeonhole :
      ∑ d ∈ Finset.filter (fun d => (2 : ℤ) ∣ d ∧ 2 ≤ d ∧ d ≤ A₀.max' hne - A₀.min' hne)
          (Finset.Icc 2 (A₀.max' hne - A₀.min' hne)),
        (Finset.filter (fun a => a + d ∈ A₀) A₀).card ≥
        A₀.card * (A₀.card - 1) / 2 := by
    have h_pigeonhole :
        ∑ d ∈ Finset.filter (fun d => (2 : ℤ) ∣ d ∧ 2 ≤ d ∧ d ≤ A₀.max' hne - A₀.min' hne)
            (Finset.Icc 2 (A₀.max' hne - A₀.min' hne)),
          (Finset.filter (fun a => a + d ∈ A₀) A₀).card ≥
          Finset.card (Finset.filter (fun p => p.1 < p.2) (A₀ ×ˢ A₀)) := by
      have h_pigeonhole : Finset.filter (fun p => p.1 < p.2) (A₀ ×ˢ A₀) ⊆
          Finset.biUnion
            (Finset.filter (fun d => (2 : ℤ) ∣ d ∧ 2 ≤ d ∧ d ≤ A₀.max' hne - A₀.min' hne)
              (Finset.Icc 2 (A₀.max' hne - A₀.min' hne)))
            (fun d => Finset.image (fun a => (a, a + d))
              (Finset.filter (fun a => a + d ∈ A₀) A₀)) := by
        intro p hp
        simp_all +decide
        refine ⟨p.2 - p.1, ?_, p.1, ?_, ?_⟩ <;>
          simp_all +decide [← even_iff_two_dvd, parity_simps]
        exact ⟨by
          obtain ⟨m, hm⟩ := heven p.1 hp.1.1
          obtain ⟨n, hn⟩ := heven p.2 hp.1.2
          omega, by
          linarith [Finset.le_max' _ _ hp.1.1, Finset.le_max' _ _ hp.1.2,
            Finset.min'_le _ _ hp.1.1, Finset.min'_le _ _ hp.1.2]⟩
      refine le_trans (Finset.card_le_card h_pigeonhole) ?_
      exact le_trans (Finset.card_biUnion_le) (Finset.sum_le_sum fun x hx => Finset.card_image_le)
    have h_pigeonhole :
        Finset.card (Finset.filter (fun p => p.1 < p.2) (A₀ ×ˢ A₀)) =
          Finset.card (Finset.powersetCard 2 A₀) := by
      refine Finset.card_bij (fun p hp => {p.1, p.2}) ?_ ?_ ?_ <;>
        simp +contextual [Finset.mem_powersetCard]
      · grind
      · simp +contextual [Finset.Subset.antisymm_iff, Finset.subset_iff]
        intros
        omega
      · intro b hb hb'
        rw [Finset.card_eq_two] at hb'
        obtain ⟨a, b, hab, rfl⟩ := hb'
        cases lt_trichotomy a b <;> aesop
    simp_all +decide [Nat.choose_two_right]
  contrapose! hcard
  have h_sum_bound :
      ∑ d ∈ Finset.filter (fun d => (2 : ℤ) ∣ d ∧ 2 ≤ d ∧ d ≤ A₀.max' hne - A₀.min' hne)
          (Finset.Icc 2 (A₀.max' hne - A₀.min' hne)),
        (Finset.filter (fun a => a + d ∈ A₀) A₀).card ≤
        (A₀.max' hne - A₀.min' hne) * fFunPos (k - 1) (A₀.max' hne - A₀.min' hne) := by
    have h_sum_bound :
        ∑ d ∈ Finset.filter (fun d => (2 : ℤ) ∣ d ∧ 2 ≤ d ∧ d ≤ A₀.max' hne - A₀.min' hne)
            (Finset.Icc 2 (A₀.max' hne - A₀.min' hne)),
          (Finset.filter (fun a => a + d ∈ A₀) A₀).card ≤
          (Finset.filter (fun d => (2 : ℤ) ∣ d ∧ 2 ≤ d ∧ d ≤ A₀.max' hne - A₀.min' hne)
            (Finset.Icc 2 (A₀.max' hne - A₀.min' hne))).card * 2 *
            fFunPos (k - 1) (A₀.max' hne - A₀.min' hne) := by
      push_cast [mul_assoc]
      convert Finset.sum_le_card_nsmul _ _ _ _ using 2
      · ext
        norm_num
      · infer_instance
      · aesop
    refine le_trans h_sum_bound ?_
    gcongr
    · rcases k with (_ | _ | _ | k) <;> norm_num [fFunPos] at *
      exact le_trans (by norm_num) (fFunPos_ge_one_early _ (by linarith) _ (by norm_cast))
    · rw [show (Finset.filter (fun d => (2 : ℤ) ∣ d ∧ 2 ≤ d ∧ d ≤ A₀.max' hne - A₀.min' hne)
            (Finset.Icc 2 (A₀.max' hne - A₀.min' hne))) =
          Finset.image (fun d => 2 * d) (Finset.Icc 1 ((A₀.max' hne - A₀.min' hne) / 2)) from ?_,
        Finset.card_image_of_injective] <;> norm_num [Function.Injective]
      · norm_cast
        grind
      · ext
        simp [Finset.mem_image]
        exact ⟨fun h => ⟨‹_› / 2, ⟨by omega, by omega⟩, by omega⟩,
          by rintro ⟨a, ⟨ha₁, ha₂⟩, rfl⟩
             exact ⟨⟨by omega, by omega⟩, by omega, by omega, by omega⟩⟩
  rcases k with (_ | _ | _ | _ | k) <;> norm_num [fFunPos] at *
  rw [← @Nat.cast_le ℝ] at *
  norm_num at *
  rw [Nat.cast_div] at * <;> norm_num at *
  · rw [Nat.cast_sub] at * <;> norm_num at *
    · rw [← sub_le_iff_le_add]
      exact Real.le_sqrt_of_sq_le (by linarith!)
    · assumption
  · exact even_iff_two_dvd.mp (Nat.even_mul_pred_self _)

lemma disjoint_half_subset (B : Finset ℤ) (d : ℤ) (hd : 0 < d)
    (M : ℝ) (hB : (B.card : ℝ) > 2 * M) :
    ∃ S : Finset ℤ, S ⊆ B ∧ (S.card : ℝ) > M ∧ (∀ a ∈ S, a + d ∉ S) := by
  set S_even := B.filter (fun a => (a / d) % 2 = 0)
  set S_odd := B.filter (fun a => (a / d) % 2 = 1)
  by_cases h_even : (S_even.card : ℝ) > M
  · refine ⟨S_even, Finset.filter_subset _ _, h_even, ?_⟩
    intro a ha
    simp_all +decide
    simp +zetaDelta at *
    rw [Int.add_ediv_of_dvd_right] <;> norm_num [hd.ne', ha.2]
    exact fun _ => by
      rw [Int.add_emod, Int.emod_eq_zero_of_dvd ha.2]
      norm_num
  · refine ⟨S_odd, ?_, ?_, ?_⟩
    · exact Finset.filter_subset _ _
    · have h_union : S_even.card + S_odd.card = B.card := by
        rw [Finset.card_filter, Finset.card_filter]
        rw [← Finset.sum_add_distrib]
        exact Finset.card_eq_sum_ones _ ▸ by
          congr
          ext x
          aesop
      push_cast [← @Nat.cast_inj ℝ] at *
      linarith
    · intros a ha
      simp [S_odd] at ha ⊢
      intro h
      rw [Int.add_ediv_of_dvd_right] <;> norm_num [ha.2, hd.ne']
      exact Int.dvd_of_emod_eq_zero (by
        rw [Int.add_emod, ha.2]
        norm_num)

lemma ceslemprelim_pos_extend (k : ℕ) (hk : 4 ≤ k)
    (A₀ S : Finset ℤ) (d : ℤ)
    (hS_sub : S ⊆ A₀)
    (hd_lb : 1 ≤ d)
    (hS_shift : ∀ a ∈ S, a + d ∈ A₀)
    (hS_disj : ∀ a ∈ S, a + d ∉ S)
    (hSSC : HasPosSubsetSumsContaining S (k - 1)) :
    HasPosSubsetSumsContaining A₀ k := by
  rcases k with (_ | _ | _ | _ | k) <;> norm_num [HasPosSubsetSumsContaining] at *
  obtain ⟨b, hb₁, hb₂, hb₃⟩ := hSSC
  refine ⟨Fin.snoc b d, ?_, ?_, ?_⟩ <;> simp_all +decide
  · intro i
    induction i using Fin.lastCases <;> simp +decide [*]
    linarith
  · intro i j hi hj hij
    cases i using Fin.lastCases <;> cases j using Fin.lastCases <;> simp_all +decide [Fin.snoc]
    · contrapose! hS_disj
      use b 0
      have := hb₃ {0}
      have := hb₃ {0, ‹_›}
      simp_all +decide
      convert hb₃ {0, ‹_›} (by simp +decide) using 1
      rw [Finset.sum_pair]
      aesop
    · contrapose! hS_disj
      rename_i i
      use ∑ j ∈ Finset.univ.filter (fun j => j.val < i.val), b j
      convert hb₃ (Finset.univ.filter (fun j => j.val < i.val) ∪ {i}) ?_ using 1
      · rw [Finset.sum_union] <;> aesop
      · exact Finset.mem_union_left _ (by
          simp
          change (0 : ℕ) < i.val
          omega)
  · intro T hT
    by_cases h : Fin.last (k + 3) ∈ T <;> simp_all +decide [Fin.snoc]
    · convert hS_shift _ (hb₃ (Finset.univ.filter fun i => Fin.castSucc i ∈ T) (by aesop)) using 1
      rw [Finset.sum_eq_sum_diff_singleton_add h]
      rw [show (T \ {Fin.last (k + 3)} : Finset (Fin (k + 3 + 1))) =
          Finset.image (Fin.castSucc) (Finset.filter (fun i : Fin (k + 3) => Fin.castSucc i ∈ T) Finset.univ) from ?_,
        Finset.sum_image] <;> norm_num
      ext i
      simp [Finset.mem_image]
      exact ⟨fun hi => ⟨⟨i.val, lt_of_le_of_ne (Fin.le_last _) (by simpa [Fin.ext_iff] using hi.2)⟩,
          by simpa [Fin.ext_iff] using hi.1, rfl⟩,
        by rintro ⟨a, ha₁, rfl⟩
           exact ⟨ha₁, ne_of_lt (Fin.castSucc_lt_last _)⟩⟩
    · obtain ⟨T', hT'⟩ : ∃ T' : Finset (Fin (k + 3)), T = Finset.image (fun i => Fin.castSucc i) T' := by
        use Finset.filter (fun i => Fin.castSucc i ∈ T) (Finset.univ : Finset (Fin (k + 3)))
        ext i
        simp [Finset.mem_image]
        induction i using Fin.lastCases <;> aesop
      aesop

theorem ceslemprelim_pos (k : ℕ) (hk : 3 ≤ k) (A₀ : Finset ℤ) (hne : A₀.Nonempty)
    (heven : ∀ a ∈ A₀, (2 : ℤ) ∣ a)
    (hpos : ∀ a ∈ A₀, 2 ≤ a)
    (hrange : 2 ≤ A₀.max' hne - A₀.min' hne)
    (hcard : (A₀.card : ℝ) > fFunPos k (↑(A₀.max' hne - A₀.min' hne))) :
    HasPosSubsetSumsContaining A₀ k := by
  revert A₀
  induction' hk with k hk ih
  · exact fun A₀ hne heven hpos hrange hcard =>
      ceslemprelim_pos_base3 A₀ hne heven hpos hrange hcard
  · intro A₀ hne heven hpos hrange hcard
    obtain ⟨d, hd1, hd2, hd3, hd4⟩ :=
      ceslemgeneral_pos_pigeonhole_strong (k + 1) (by linarith [Nat.succ_le_succ hk])
        A₀ hne heven hrange hcard
    obtain ⟨S, hS_sub, hS_card, hS_disj⟩ :=
      disjoint_half_subset (A₀.filter (fun a => a + d ∈ A₀)) d (by linarith)
        (fFunPos k (A₀.max' hne - A₀.min' hne)) (by grind +qlia)
    apply ceslemprelim_pos_extend (k + 1) (by linarith [Nat.succ_le_iff.mp hk]) A₀ S d
    · exact fun x hx => Finset.mem_filter.mp (hS_sub hx) |>.1
    · linarith
    · exact fun x hx => Finset.mem_filter.mp (hS_sub hx) |>.2
    · assumption
    · apply ih S
      · exact fun a ha => heven a <| Finset.mem_filter.mp (hS_sub ha) |>.1
      · exact fun a ha => hpos a <| Finset.mem_filter.mp (hS_sub ha) |>.1
      any_goals exact Finset.nonempty_of_ne_empty (by
        rintro rfl
        norm_num at hS_card
        linarith [show (0 : ℝ) < fFunPos k (A₀.max' hne - A₀.min' hne) from by
          exact lt_of_lt_of_le zero_lt_one (fFunPos_ge_one_early k hk _ (by norm_cast))])
      · all_goals generalize_proofs at *
        have hS_card_ge_two : 2 ≤ S.card := by
          contrapose! hS_card
          interval_cases _ : Finset.card S <;> simp_all +decide
          exact fFunPos_ge_one_early k hk _ (by
            linarith [show (A₀.max' hne : ℝ) - A₀.min' hne ≥ 2 by exact_mod_cast hrange])
        have hS_card_ge_two : ∃ a b : ℤ, a ∈ S ∧ b ∈ S ∧ a < b ∧ b - a ≥ 2 := by
          obtain ⟨a, ha, b, hb, hab⟩ := Finset.one_lt_card.mp hS_card_ge_two
          cases lt_or_gt_of_ne hab with
          | inl hlt =>
              exact ⟨a, b, ha, hb, hlt, by
                obtain ⟨ka, hka⟩ := heven a (Finset.mem_filter.mp (hS_sub ha) |>.1)
                obtain ⟨kb, hkb⟩ := heven b (Finset.mem_filter.mp (hS_sub hb) |>.1)
                omega⟩
          | inr hgt =>
              exact ⟨b, a, hb, ha, hgt, by
                obtain ⟨ka, hka⟩ := heven a (Finset.mem_filter.mp (hS_sub ha) |>.1)
                obtain ⟨kb, hkb⟩ := heven b (Finset.mem_filter.mp (hS_sub hb) |>.1)
                omega⟩
        obtain ⟨a, b, ha, hb, hab, h⟩ := hS_card_ge_two
        linarith [Finset.min'_le _ _ ha, Finset.le_max' _ _ hb]
      · all_goals generalize_proofs at *
        refine lt_of_le_of_lt ?_ hS_card
        apply_rules [fFunPos_mono_early]
        · norm_cast
          have hS_card_ge_two : 2 ≤ S.card := by
            contrapose! hS_card
            interval_cases _ : Finset.card S <;> simp_all +decide
            exact fFunPos_ge_one_early k hk _ (by
              linarith [show (A₀.max' hne : ℝ) - A₀.min' hne ≥ 2 by exact_mod_cast hrange])
          have hS_card_ge_two : ∃ a b : ℤ, a ∈ S ∧ b ∈ S ∧ a < b ∧ b - a ≥ 2 := by
            obtain ⟨a, ha, b, hb, hab⟩ := Finset.one_lt_card.mp hS_card_ge_two
            cases lt_or_gt_of_ne hab with
            | inl hlt =>
                exact ⟨a, b, ha, hb, hlt, by
                  obtain ⟨ka, hka⟩ := heven a (Finset.mem_filter.mp (hS_sub ha) |>.1)
                  obtain ⟨kb, hkb⟩ := heven b (Finset.mem_filter.mp (hS_sub hb) |>.1)
                  omega⟩
            | inr hgt =>
                exact ⟨b, a, hb, ha, hgt, by
                  obtain ⟨ka, hka⟩ := heven a (Finset.mem_filter.mp (hS_sub ha) |>.1)
                  obtain ⟨kb, hkb⟩ := heven b (Finset.mem_filter.mp (hS_sub hb) |>.1)
                  omega⟩
          obtain ⟨a, b, ha, hb, hab, h⟩ := hS_card_ge_two
          exact le_trans h (by
            linarith [Finset.le_max' _ _ ha, Finset.le_max' _ _ hb,
              Finset.min'_le _ _ ha, Finset.min'_le _ _ hb])
        · norm_cast
          exact sub_le_sub
            (Finset.max'_mem _ _ |> fun x => Finset.mem_filter.mp (hS_sub x) |>.1 |>
              fun y => Finset.le_max' _ _ y)
            (Finset.min'_mem _ _ |> fun x => Finset.mem_filter.mp (hS_sub x) |>.1 |>
              fun y => Finset.min'_le _ _ y)

theorem ceslemgeneral_pos (k : ℕ) (hk : 3 ≤ k) (A₀ : Finset ℤ) (hne : A₀.Nonempty)
    (heven : ∀ a ∈ A₀, (2 : ℤ) ∣ a)
    (hpos : ∀ a ∈ A₀, 2 ≤ a)
    (hrange : 2 ≤ A₀.max' hne - A₀.min' hne)
    (hcard : (A₀.card : ℝ) > fFunPos k (↑(A₀.max' hne - A₀.min' hne))) :
    HasPosPairwiseSums A₀ k := by
  exact pos_subsetsums_to_pairwise A₀ k hk heven
    (ceslemprelim_pos k hk A₀ hne heven hpos hrange hcard)

theorem ceslemgeneral_pos_with_bound
    (k : Nat) (hk : 3 ≤ k)
    (A₀ : Finset ℤ) (hne : A₀.Nonempty)
    (heven : ∀ a ∈ A₀, (2 : ℤ) ∣ a)
    (hpos : ∀ a ∈ A₀, 2 ≤ a)
    (hrange : 2 ≤ A₀.max' hne - A₀.min' hne)
    (n : Nat) (hn : 1 ≤ n)
    (hrange_le : A₀.max' hne - A₀.min' hne ≤ (n : ℤ))
    (hcard : (A₀.card : Real) > boundPos_n (k - 3) (n : Real)) :
    HasPosPairwiseSums A₀ k := by
  apply ceslemgeneral_pos k hk A₀ hne heven hpos hrange
  refine lt_of_le_of_lt ?_ hcard
  refine le_trans (fFunPos_mono_early k hk
    (↑(A₀.max' hne - A₀.min' hne) : Real) n (by exact_mod_cast hrange)
    (by exact_mod_cast hrange_le)) ?_
  simpa [Nat.sub_add_cancel hk] using
    (fFunPos_le_boundPos_n (k - 3) (n : Real) (by exact_mod_cast hn))

theorem hk_upper_aux
    (k : Nat) (hk : 3 ≤ k) (n : Nat) (hn : 1 ≤ n)
    (A : Finset ℤ)
    (hA : A ⊆ Icc (1 : ℤ) (2 * (n : ℤ)))
    (hcard : (A.card : Real) >
      (n : Real) + boundPos_n (k - 3) (2 * (n : Real))) :
    HasPosPairwiseSums A k := by
  let E := A.filter Even
  have hE_card : (E.card : Real) > boundPos_n (k - 3) (2 * (n : Real)) := by
    have hodd_card : (A.filter (fun x => ¬ Even x)).card ≤ n := by
      have hodd_subset : A.filter (fun x => ¬ Even x) ⊆
          Finset.image (fun x : Nat => (2 * x + 1 : Nat)) (Finset.range n) := by
        intro x hx
        have hxA := hA (Finset.mem_filter.mp hx).1
        simp only [Finset.mem_image, Finset.mem_range]
        rcases Int.not_even_iff_odd.mp (Finset.mem_filter.mp hx).2 with ⟨m, hm⟩
        refine ⟨Int.toNat m, ?_, ?_⟩
        · have hm_nonneg : 0 ≤ m := by
            have hx_lower := (Finset.mem_Icc.mp hxA).1
            omega
          have hm_toNat : (Int.toNat m : Int) = m := Int.toNat_of_nonneg hm_nonneg
          have hx_upper := (Finset.mem_Icc.mp hxA).2
          omega
        · have hm_nonneg : 0 ≤ m := by
            have hx_lower := (Finset.mem_Icc.mp hxA).1
            omega
          have hm_toNat : (Int.toNat m : Int) = m := Int.toNat_of_nonneg hm_nonneg
          omega
      exact le_trans (Finset.card_le_card hodd_subset)
        (le_trans Finset.card_image_le (by simp))
    have hpartition : E.card + (A.filter (fun x => ¬ Even x)).card = A.card := by
      simpa [E, ← Finset.card_eq_sum_ones] using
        (Finset.sum_filter_add_sum_filter_not A Even (fun _ => (1 : Nat)))
    have hpartition_real : (E.card : Real) +
        ((A.filter (fun x => ¬ Even x)).card : Real) = A.card := by
      exact_mod_cast hpartition
    have hodd_card_real : ((A.filter (fun x => ¬ Even x)).card : Real) ≤ n := by
      exact_mod_cast hodd_card
    linarith
  have hE_nonempty : E.Nonempty := by
    have hbound_one : (1 : Real) ≤ boundPos_n (k - 3) (2 * (n : Real)) := by
      refine le_trans (fFunPos_ge_one_early k hk (2 * (n : Real)) ?_) ?_
      · exact_mod_cast (show (2 : Nat) ≤ 2 * n by omega)
      · simpa [Nat.sub_add_cancel hk] using
          (fFunPos_le_boundPos_n (k - 3) (2 * (n : Real)) (by
            exact_mod_cast (show (1 : Nat) ≤ 2 * n by omega)))
    have hE_card_pos : (0 : Real) < E.card :=
      lt_trans zero_lt_one (lt_of_le_of_lt hbound_one hE_card)
    exact Finset.card_pos.mp (by exact_mod_cast hE_card_pos)
  have hE_even : ∀ a ∈ E, (2 : ℤ) ∣ a := by
    intro a ha
    exact even_iff_two_dvd.mp (Finset.mem_filter.mp ha).2
  have hE_pos : ∀ a ∈ E, 2 ≤ a := by
    intro a ha
    have haA := hA (Finset.mem_filter.mp ha).1
    exact Int.le_of_dvd (by linarith [Finset.mem_Icc.mp haA]) (hE_even a ha)
  have hE_range : 2 ≤ E.max' hE_nonempty - E.min' hE_nonempty := by
    have hbound_one : (1 : Real) ≤ boundPos_n (k - 3) (2 * (n : Real)) := by
      refine le_trans (fFunPos_ge_one_early k hk (2 * (n : Real)) ?_) ?_
      · exact_mod_cast (show (2 : Nat) ≤ 2 * n by omega)
      · simpa [Nat.sub_add_cancel hk] using
          (fFunPos_le_boundPos_n (k - 3) (2 * (n : Real)) (by
            exact_mod_cast (show (1 : Nat) ≤ 2 * n by omega)))
    have hE_card_ge_two : 2 ≤ E.card := by
      by_contra h
      have hle : E.card ≤ 1 := by omega
      have hcast : (E.card : Real) ≤ 1 := by exact_mod_cast hle
      linarith
    obtain ⟨a, ha, b, hb, hab⟩ := Finset.one_lt_card.mp hE_card_ge_two
    rcases hab.lt_or_gt with hab | hba
    · have hdvd : (2 : ℤ) ∣ b - a := Int.dvd_sub (hE_even b hb) (hE_even a ha)
      have hdiff : 2 ≤ b - a := Int.le_of_dvd (by linarith) hdvd
      exact le_trans hdiff
        (sub_le_sub (Finset.le_max' E b hb) (Finset.min'_le E a ha))
    · have hdvd : (2 : ℤ) ∣ a - b := Int.dvd_sub (hE_even a ha) (hE_even b hb)
      have hdiff : 2 ≤ a - b := Int.le_of_dvd (by linarith) hdvd
      exact le_trans hdiff
        (sub_le_sub (Finset.le_max' E a ha) (Finset.min'_le E b hb))
  have hE_spread : E.max' hE_nonempty - E.min' hE_nonempty ≤ (2 * n : Nat) := by
    have hmaxA := hA (Finset.mem_filter.mp (Finset.max'_mem E hE_nonempty)).1
    have hminA := hA (Finset.mem_filter.mp (Finset.min'_mem E hE_nonempty)).1
    change E.max' hE_nonempty - E.min' hE_nonempty ≤ (2 * (n : Int))
    linarith [Finset.mem_Icc.mp hmaxA, Finset.mem_Icc.mp hminA]
  have hE_result := ceslemgeneral_pos_with_bound k hk E hE_nonempty hE_even hE_pos
    hE_range (2 * n) (by omega) hE_spread (by simpa using hE_card)
  exact hE_result.mono (Finset.filter_subset Even A)

theorem hk_upper
    (k : Nat) (hk : 3 ≤ k) (n : Nat) (hn : 1 ≤ n) :
    hFun k n ≤
      Nat.ceil (boundPos_n (k - 3) (2 * (n : Real))) + 1 := by
  unfold hFun
  apply Nat.sInf_le
  intro A hA hcard
  apply hk_upper_aux k hk n hn A hA
  have hceil : boundPos_n (k - 3) (2 * (n : Real)) ≤
      (Nat.ceil (boundPos_n (k - 3) (2 * (n : Real))) : Real) :=
    Nat.le_ceil _
  have hcard_real :
      ((n + (Nat.ceil (boundPos_n (k - 3) (2 * (n : Real))) + 1) : Nat) : Real) ≤
        (A.card : Real) := by
    exact_mod_cast hcard
  push_cast at hcard_real
  linarith

theorem boundPos_n_eventually_lt_general_upper
    (k : Nat) (hk : 3 ≤ k) :
    ∃ N0 : Nat, ∀ n : Nat, N0 ≤ n →
      boundPos_n (k - 3) (2 * (n : Real)) + 2 <
        4 * (n : Real) ^
          ((1 : Real) - 1 / 2 ^ ((k : Real) - 2)) := by
  open Filter Topology in
    obtain ⟨m, rfl⟩ := Nat.exists_eq_add_of_le hk
    let a : Real := 1 - 1 / (2 : Real) ^ (m + 1)
    let b : Real := 1 - 3 / (2 : Real) ^ (m + 2)
    let q : Real := a - b
    let C : Real := (2 : Real) ^ (2 * a)
    have ha : 0 < a := by
      dsimp [a]
      rw [sub_pos, div_lt_one (by positivity)]
      exact one_lt_pow₀ (by norm_num) (by omega)
    have ha_one : a < 1 := by
      dsimp [a]
      have : 0 < 1 / (2 : Real) ^ (m + 1) := by positivity
      linarith
    have hq : 0 < q := by
      dsimp [q, a, b]
      have hp : (2 : Real) ^ (m + 2) = 2 * (2 : Real) ^ (m + 1) := by
        rw [show m + 2 = (m + 1) + 1 by omega, pow_succ]
        ring
      rw [hp]
      field_simp
      ring_nf
      norm_num
    have hC : C < 4 := by
      dsimp [C]
      convert Real.strictMono_rpow_of_base_gt_one (by norm_num : (1 : Real) < 2)
        (show 2 * a < 2 by linarith) using 1 <;> norm_num
    have hq_lim : Filter.Tendsto (fun n : Nat => (n : Real) ^ (-q))
        Filter.atTop (nhds 0) :=
      (tendsto_rpow_neg_atTop hq).comp tendsto_natCast_atTop_atTop
    have ha_lim : Filter.Tendsto (fun n : Nat => (n : Real) ^ (-a))
        Filter.atTop (nhds 0) :=
      (tendsto_rpow_neg_atTop ha).comp tendsto_natCast_atTop_atTop
    have hlim : Filter.Tendsto
        (fun n : Nat => C + 15 * (2 : Real) ^ b * (n : Real) ^ (-q) +
          2 * (n : Real) ^ (-a)) Filter.atTop (nhds C) := by
      simpa [mul_assoc] using
        (tendsto_const_nhds.add (hq_lim.const_mul (15 * (2 : Real) ^ b))).add
          (ha_lim.const_mul 2)
    have hev : ∀ᶠ n : Nat in Filter.atTop,
        C + 15 * (2 : Real) ^ b * (n : Real) ^ (-q) +
          2 * (n : Real) ^ (-a) < 4 :=
      hlim.eventually (Iio_mem_nhds hC)
    rcases Filter.eventually_atTop.1 (hev.and (Filter.eventually_ge_atTop 1)) with ⟨N0, hN0⟩
    refine ⟨N0, fun n hn => ?_⟩
    have hn_data := hN0 n hn
    have hn_pos : (0 : Real) < n := by exact_mod_cast hn_data.2
    have hpow_b : (n : Real) ^ b = (n : Real) ^ a * (n : Real) ^ (-q) := by
      rw [← Real.rpow_add hn_pos]
      congr 1
      dsimp [q]
      ring
    have hpow_a_neg : (n : Real) ^ a * (n : Real) ^ (-a) = 1 := by
      rw [← Real.rpow_add hn_pos]
      simp
    have hbound_eq :
        boundPos_n m (2 * (n : Real)) + 2 =
          (n : Real) ^ a *
            (C + 15 * (2 : Real) ^ b * (n : Real) ^ (-q) +
              2 * (n : Real) ^ (-a)) := by
      unfold boundPos_n
      change (2 : Real) ^ a * (2 * (n : Real)) ^ a +
          15 * (2 * (n : Real)) ^ b + 2 = _
      rw [Real.mul_rpow (by norm_num) hn_pos.le,
        Real.mul_rpow (by norm_num) hn_pos.le, hpow_b]
      calc
        _ = (n : Real) ^ a *
            (((2 : Real) ^ a * (2 : Real) ^ a) +
              15 * (2 : Real) ^ b * (n : Real) ^ (-q) +
              2 * (n : Real) ^ (-a)) := by
                ring_nf at hpow_a_neg ⊢
                nlinarith
        _ = _ := by
          congr 2
          dsimp [C]
          rw [← Real.rpow_add (by norm_num : (0 : Real) < 2)]
          congr 1
          ring
    simp only [Nat.add_sub_cancel_left]
    rw [hbound_eq]
    have hna_pos : 0 < (n : Real) ^ a := Real.rpow_pos_of_pos hn_pos a
    have hmain := mul_lt_mul_of_pos_left hn_data.1 hna_pos
    have ha_target :
        ((1 : Real) - 1 / 2 ^ (((3 + m : Nat) : Real) - 2)) = a := by
      dsimp [a]
      congr 2
      have he : ((3 + m : Nat) : Real) - 2 = ((m + 1 : Nat) : Real) := by
        push_cast
        ring
      rw [he]
      exact Real.rpow_natCast 2 (m + 1)
    rw [ha_target]
    simpa [mul_comm] using hmain

theorem gFun_le_hFun (k n : Nat) :
  gFun k n ≤ hFun k n := by
  unfold gFun hFun
  apply le_csInf
  · refine ⟨n + 1, ?_⟩
    intro A hA hcard
    exfalso
    have hcard_le := Finset.card_le_card hA
    rw [Int.card_Icc] at hcard_le
    norm_num at hcard_le
    omega
  · intro m hm
    apply Nat.sInf_le
    intro A hA hcard
    exact (hm A hA hcard).toHasPairwiseSums

/-- The standard bridge between the positive and unrestricted variants:
`h_k(n) ≤ g_{k+1}(n)`. -/
theorem hFun_le_gFun_succ (k n : Nat) :
    hFun k n ≤ gFun (k + 1) n := by
  unfold hFun gFun
  apply le_csInf
  · refine ⟨n + 1, ?_⟩
    intro A hA hcard
    exfalso
    have hcard_le := Finset.card_le_card hA
    rw [Int.card_Icc] at hcard_le
    norm_num at hcard_le
    omega
  · intro m hm
    apply Nat.sInf_le
    intro A hA hcard
    exact HasPairwiseSums_succ_to_HasPosPairwiseSums hA (hm A hA hcard)

/-- Increasing the requested number of witnesses cannot decrease `gFun`. -/
theorem gFun_mono_succ (k n : Nat) :
    gFun k n ≤ gFun (k + 1) n :=
  (gFun_le_hFun k n).trans (hFun_le_gFun_succ k n)

local infixr:35 " and " => And

theorem erdos866_general_upper (k : Nat) (hk : 3 <= k) :
  exists N0 : Nat, forall n : Nat, N0 <= n ->
    gFun k n <= hFun k n and
    (hFun k n : Real) <
      4 * (n : Real) ^ ((1 : Real) - 1 / 2 ^ ((k : Real) - 2)) := by
  obtain ⟨N0, hN0⟩ := boundPos_n_eventually_lt_general_upper k hk
  refine ⟨max N0 1, fun n hn => ⟨gFun_le_hFun k n, ?_⟩⟩
  have hnN0 : N0 ≤ n := le_trans (Nat.le_max_left N0 1) hn
  have hn_one : 1 ≤ n := le_trans (Nat.le_max_right N0 1) hn
  let B : Real := boundPos_n (k - 3) (2 * (n : Real))
  have hh_nat : hFun k n ≤ Nat.ceil B + 1 := by
    simpa [B] using hk_upper k hk n hn_one
  have hh_real : (hFun k n : Real) ≤ (Nat.ceil B : Real) + 1 := by
    exact_mod_cast hh_nat
  have hB : 0 ≤ B := by
    dsimp [B, boundPos_n]
    positivity
  have hceil : (Nat.ceil B : Real) + 1 < B + 2 := by
    linarith [Nat.ceil_lt_add_one hB]
  exact lt_trans (lt_of_le_of_lt hh_real hceil) (by
    simpa [B] using hN0 n hnN0)

theorem gFun_seven_eventual_two_sided :
    ∃ N0 : ℕ, ∀ N : ℕ, N0 ≤ N →
      (N : ℝ) ^ (3 / 7 : ℝ) < 72 * (gFun 7 N : ℝ) ∧
      (gFun 7 N : ℝ) < 4 * (N : ℝ) ^ (31 / 32 : ℝ) := by
  obtain ⟨N0, hN0⟩ := erdos866_general_upper 7 (by norm_num)
  refine ⟨max N0 1, fun N hN => ?_⟩
  have hN_upper : N0 ≤ N := le_trans (Nat.le_max_left N0 1) hN
  have hN_one : 1 ≤ N := le_trans (Nat.le_max_right N0 1) hN
  refine ⟨gFun_seven_lower_all_ambient_real_rpow N hN_one, ?_⟩
  obtain ⟨hgh, hh⟩ := hN0 N hN_upper
  have hgh_real : (gFun 7 N : ℝ) ≤ (hFun 7 N : ℝ) := by
    exact_mod_cast hgh
  have hupper := lt_of_le_of_lt hgh_real hh
  convert hupper using 1 <;> norm_num
