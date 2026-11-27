import MathProject.ErdosProblem866Base

open Finset
open scoped Pointwise Classical

set_option autoImplicit false
set_option maxHeartbeats 2000000

/-!
# The first collision-counting layer for the `k = 7` construction

For a five-element witness `C`, `sumK5PairSums C` forgets how many
unordered pairs give each sum.  This file retains those representations and
proves the basic rigidity fact needed by the `r = 8, 9` layers: a fixed sum
has at most two unordered representations from `C`.
-/

/-- Increasing (hence unordered, without duplication) pairs from `C` whose
sum is `s`. -/
def sumK5PairRepresentations (C : Finset ℤ) (s : ℤ) : Finset (ℤ × ℤ) :=
  C.offDiag.filter (fun p => p.1 < p.2 ∧ p.1 + p.2 = s)

/-- The ten increasing pairs of a five-element witness. -/
def sumK5IncreasingPairs (C : Finset ℤ) : Finset (ℤ × ℤ) :=
  C.offDiag.filter (fun p => p.1 < p.2)

private def sumK5DecreasingPairs (C : Finset ℤ) : Finset (ℤ × ℤ) :=
  C.offDiag.filter (fun p => p.2 < p.1)

lemma sumK5IncreasingPairs_union_decreasingPairs (C : Finset ℤ) :
    sumK5IncreasingPairs C ∪ sumK5DecreasingPairs C = C.offDiag := by
  ext p
  simp only [sumK5IncreasingPairs, sumK5DecreasingPairs, Finset.mem_union,
    Finset.mem_filter, Finset.mem_offDiag]
  constructor
  · rintro (⟨hp, _⟩ | ⟨hp, _⟩) <;> exact hp
  · intro hp
    rcases lt_or_gt_of_ne hp.2.2 with hlt | hgt
    · exact Or.inl ⟨hp, hlt⟩
    · exact Or.inr ⟨hp, hgt⟩

lemma sumK5IncreasingPairs_disjoint_decreasingPairs (C : Finset ℤ) :
    Disjoint (sumK5IncreasingPairs C) (sumK5DecreasingPairs C) := by
  rw [Finset.disjoint_left]
  intro p hp hq
  simp only [sumK5IncreasingPairs, sumK5DecreasingPairs, Finset.mem_filter] at hp hq
  omega

lemma sumK5IncreasingPairs_swap_image (C : Finset ℤ) :
    (sumK5IncreasingPairs C).image (fun p : ℤ × ℤ => (p.2, p.1)) =
      sumK5DecreasingPairs C := by
  ext p
  constructor
  · intro hp
    obtain ⟨q, hq, rfl⟩ := Finset.mem_image.mp hp
    rcases Finset.mem_filter.mp hq with ⟨hqC, hq_lt⟩
    rcases Finset.mem_offDiag.mp hqC with ⟨hq1, hq2, hqne⟩
    exact Finset.mem_filter.mpr ⟨Finset.mem_offDiag.mpr
      ⟨hq2, hq1, hqne.symm⟩, hq_lt⟩
  · intro hp
    rcases Finset.mem_filter.mp hp with ⟨hpC, hp_lt⟩
    rcases Finset.mem_offDiag.mp hpC with ⟨hp1, hp2, hpne⟩
    apply Finset.mem_image.mpr
    exact ⟨(p.2, p.1), Finset.mem_filter.mpr ⟨
      Finset.mem_offDiag.mpr ⟨hp2, hp1, hpne.symm⟩, hp_lt⟩, by simp⟩

lemma sumK5IncreasingPairs_card (C : Finset ℤ) (hC : C.card = 5) :
    (sumK5IncreasingPairs C).card = 10 := by
  have hswap_inj : Function.Injective (fun p : ℤ × ℤ => (p.2, p.1)) := by
    intro p q h
    exact Prod.ext (congrArg Prod.snd h) (congrArg Prod.fst h)
  have hcardswap : (sumK5DecreasingPairs C).card =
      (sumK5IncreasingPairs C).card := by
    rw [← sumK5IncreasingPairs_swap_image C,
      Finset.card_image_of_injective _ hswap_inj]
  have hoffdiag : C.offDiag.card = 20 := by
    simp [Finset.offDiag_card, hC]
  have hunion := Finset.card_union_of_disjoint
    (sumK5IncreasingPairs_disjoint_decreasingPairs C)
  rw [sumK5IncreasingPairs_union_decreasingPairs C, hoffdiag, hcardswap] at hunion
  omega

lemma sumK5IncreasingPairs_sum_image (C : Finset ℤ) :
    (sumK5IncreasingPairs C).image (fun p : ℤ × ℤ => p.1 + p.2) =
      sumK5PairSums C := by
  ext s
  constructor
  · intro hs
    obtain ⟨p, hp, rfl⟩ := Finset.mem_image.mp hs
    apply Finset.mem_image.mpr
    exact ⟨p, (Finset.mem_filter.mp hp).1, rfl⟩
  · intro hs
    obtain ⟨p, hp, rfl⟩ := Finset.mem_image.mp hs
    rcases Finset.mem_offDiag.mp hp with ⟨hp1, hp2, hpne⟩
    rcases lt_or_gt_of_ne hpne with hp12 | hp21
    · exact Finset.mem_image.mpr ⟨p,
        Finset.mem_filter.mpr ⟨hp, hp12⟩, rfl⟩
    · apply Finset.mem_image.mpr
      refine ⟨(p.2, p.1), Finset.mem_filter.mpr ⟨?_, hp21⟩, ?_⟩
      · exact Finset.mem_offDiag.mpr ⟨hp2, hp1, hpne.symm⟩
      · simp [add_comm]

lemma equal_sum_ordered_pairs_disjoint
    {x y u v : ℤ}
    (hxy : x < y) (huv : u < v) (hsum : x + y = u + v)
    (hne : (x, y) ≠ (u, v)) :
    x ≠ u ∧ x ≠ v ∧ y ≠ u ∧ y ≠ v := by
  constructor
  · intro hxu
    apply hne
    simp only [Prod.mk.injEq]
    constructor
    · exact hxu
    · omega
  constructor
  · intro hxv
    omega
  constructor
  · intro hyu
    omega
  · intro hyv
    apply hne
    simp only [Prod.mk.injEq]
    constructor <;> omega

/-- Among five distinct integers, a fixed value is the sum of at most two
unordered pairs. -/
theorem sumK5PairRepresentations_card_le_two
    (C : Finset ℤ) (hC : C.card = 5) (s : ℤ) :
    (sumK5PairRepresentations C s).card ≤ 2 := by
  by_contra hle
  have hlarge : 2 < (sumK5PairRepresentations C s).card := by omega
  obtain ⟨p, q, r, hp, hq, hr, hpq, hpr, hqr⟩ :=
    Finset.two_lt_card_iff.mp hlarge
  have hp' := Finset.mem_filter.mp hp
  have hq' := Finset.mem_filter.mp hq
  have hr' := Finset.mem_filter.mp hr
  have hpC := Finset.mem_offDiag.mp hp'.1
  have hqC := Finset.mem_offDiag.mp hq'.1
  have hrC := Finset.mem_offDiag.mp hr'.1
  have hpq_disjoint := equal_sum_ordered_pairs_disjoint
    hp'.2.1 hq'.2.1 (hp'.2.2.trans hq'.2.2.symm) hpq
  have hpr_disjoint := equal_sum_ordered_pairs_disjoint
    hp'.2.1 hr'.2.1 (hp'.2.2.trans hr'.2.2.symm) hpr
  have hqr_disjoint := equal_sum_ordered_pairs_disjoint
    hq'.2.1 hr'.2.1 (hq'.2.2.trans hr'.2.2.symm) hqr
  rcases hpq_disjoint with ⟨hpq00, hpq01, hpq10, hpq11⟩
  rcases hpr_disjoint with ⟨hpr00, hpr01, hpr10, hpr11⟩
  rcases hqr_disjoint with ⟨hqr00, hqr01, hqr10, hqr11⟩
  let f : Fin 6 → ℤ := ![p.1, p.2, q.1, q.2, r.1, r.2]
  have hf_mem (i : Fin 6) : f i ∈ C := by
    fin_cases i <;> simp [f] <;>
      first
      | exact hpC.1
      | exact hpC.2.1
      | exact hqC.1
      | exact hqC.2.1
      | exact hrC.1
      | exact hrC.2.1
  have hf_inj : Function.Injective f := by
    intro i j hij
    fin_cases i <;> fin_cases j <;> simp [f] at hij ⊢ <;> omega
  have hsub : Finset.univ.image f ⊆ C := by
    intro x hx
    obtain ⟨i, _hi, rfl⟩ := Finset.mem_image.mp hx
    exact hf_mem i
  have hcard : 6 ≤ C.card := by
    calc
      6 = (Finset.univ.image f).card := by
        rw [Finset.card_image_of_injective _ hf_inj]
        simp
      _ ≤ C.card := Finset.card_le_card hsub
  omega

/-- If fewer than ten distinct pair sums occur, two different increasing
pairs collide. -/
theorem exists_sumK5_pair_collision_of_card_lt_ten
    (C : Finset ℤ) (hC : C.card = 5)
    (hcard : (sumK5PairSums C).card < 10) :
    ∃ p ∈ sumK5IncreasingPairs C, ∃ q ∈ sumK5IncreasingPairs C,
      p ≠ q ∧ p.1 + p.2 = q.1 + q.2 := by
  let f : ℤ × ℤ → ℤ := fun p => p.1 + p.2
  have hsmall : ((sumK5IncreasingPairs C).image f).card <
      (sumK5IncreasingPairs C).card := by
    rw [sumK5IncreasingPairs_card C hC]
    simpa [f, sumK5IncreasingPairs_sum_image C] using hcard
  simpa [f] using
    (Finset.exists_ne_map_eq_of_card_image_lt hsmall)

/-- The `r = 9` layer has a genuine four-vertex additive collision. -/
theorem sumK5_card_nine_has_disjoint_collision
    (C : Finset ℤ) (hC : C.card = 5)
    (hcard : (sumK5PairSums C).card = 9) :
    ∃ p ∈ sumK5IncreasingPairs C, ∃ q ∈ sumK5IncreasingPairs C,
      p ≠ q ∧ p.1 + p.2 = q.1 + q.2 ∧
      p.1 ≠ q.1 ∧ p.1 ≠ q.2 ∧ p.2 ≠ q.1 ∧ p.2 ≠ q.2 := by
  obtain ⟨p, hp, q, hq, hpq, hsum⟩ :=
    exists_sumK5_pair_collision_of_card_lt_ten C hC (by omega)
  have hp' := (Finset.mem_filter.mp hp).2
  have hq' := (Finset.mem_filter.mp hq).2
  have hd := equal_sum_ordered_pairs_disjoint hp' hq' hsum hpq
  exact ⟨p, hp, q, hq, hpq, hsum, hd⟩

/-- At `r = 8` there are two collision classes, with different sum values.
This is the exact finite statement that supplies two independent additive
relations for the next counting layer. -/
theorem sumK5_card_eight_has_two_distinct_collisions
    (C : Finset ℤ) (hC : C.card = 5)
    (hcard : (sumK5PairSums C).card = 8) :
    ∃ p ∈ sumK5IncreasingPairs C, ∃ q ∈ sumK5IncreasingPairs C,
      ∃ r ∈ sumK5IncreasingPairs C, ∃ u ∈ sumK5IncreasingPairs C,
        p ≠ q ∧ r ≠ u ∧
        p.1 + p.2 = q.1 + q.2 ∧
        r.1 + r.2 = u.1 + u.2 ∧
        p.1 + p.2 ≠ r.1 + r.2 := by
  let P := sumK5IncreasingPairs C
  let f : ℤ × ℤ → ℤ := fun p => p.1 + p.2
  have hPcard : P.card = 10 := by
    simpa [P] using sumK5IncreasingPairs_card C hC
  have hImage : P.image f = sumK5PairSums C := by
    simpa [P, f] using sumK5IncreasingPairs_sum_image C
  have hsmall : (P.image f).card < P.card := by
    rw [hImage, hcard, hPcard]
    norm_num
  obtain ⟨p, hp, q, hq, hpq, hpqsum⟩ :=
    Finset.exists_ne_map_eq_of_card_image_lt hsmall
  let P' := P.erase p
  have hP'card : P'.card = 9 := by
    simp [P', Finset.card_erase_of_mem hp, hPcard]
  have hP'image_le : (P'.image f).card ≤ 8 := by
    calc
      (P'.image f).card ≤ (P.image f).card := by
        apply Finset.card_le_card
        exact Finset.image_mono f (Finset.erase_subset p P)
      _ = 8 := by rw [hImage, hcard]
  have hsmall' : (P'.image f).card < P'.card := by omega
  obtain ⟨r, hr, u, hu, hru, hrusum⟩ :=
    Finset.exists_ne_map_eq_of_card_image_lt hsmall'
  have hrP : r ∈ P := (Finset.mem_erase.mp hr).2
  have huP : u ∈ P := (Finset.mem_erase.mp hu).2
  have hrp : r ≠ p := (Finset.mem_erase.mp hr).1
  have hup : u ≠ p := (Finset.mem_erase.mp hu).1
  have hsums_ne : f p ≠ f r := by
    intro hsums
    have hpRep : p ∈ sumK5PairRepresentations C (f p) := by
      rcases Finset.mem_filter.mp hp with ⟨hpOff, hpLt⟩
      exact Finset.mem_filter.mpr ⟨hpOff, hpLt, rfl⟩
    have hrRep : r ∈ sumK5PairRepresentations C (f p) := by
      rcases Finset.mem_filter.mp hrP with ⟨hrOff, hrLt⟩
      exact Finset.mem_filter.mpr ⟨hrOff, hrLt, hsums.symm⟩
    have huRep : u ∈ sumK5PairRepresentations C (f p) := by
      rcases Finset.mem_filter.mp huP with ⟨huOff, huLt⟩
      exact Finset.mem_filter.mpr ⟨huOff, huLt, by
        change f u = f p
        exact hrusum.symm.trans hsums.symm⟩
    have hthree : 2 < (sumK5PairRepresentations C (f p)).card :=
      Finset.two_lt_card_iff.mpr ⟨p, r, u, hpRep, hrRep, huRep,
        hrp.symm, hup.symm, hru⟩
    exact (not_lt_of_ge (sumK5PairRepresentations_card_le_two C hC (f p))) hthree
  exact ⟨p, by simpa [P] using hp, q, by simpa [P] using hq,
    r, by simpa [P] using hrP, u, by simpa [P] using huP,
    hpq, hru, hpqsum, hrusum, hsums_ne⟩

/-- Reconstruct a five-set with one chosen additive collision from four free
coordinates `((x,y),(u,z))`; the fourth collision endpoint is `x+y-u`. -/
def sumK5OneCollisionWitness (t : (ℤ × ℤ) × (ℤ × ℤ)) : Finset ℤ :=
  {t.1.1, t.1.2, t.2.1, t.1.1 + t.1.2 - t.2.1, t.2.2}

def sumK5OneCollisionEncoding (t : (ℤ × ℤ) × (ℤ × ℤ)) : Finset ℤ :=
  sumK5PairSums (sumK5OneCollisionWitness t)

lemma sumK5_card_lt_ten_has_four_coordinate_encoding
    (W C : Finset ℤ) (hCW : C ⊆ W) (hC : C.card = 5)
    (hcard : (sumK5PairSums C).card < 10) :
    ∃ t ∈ (W ×ˢ W) ×ˢ (W ×ˢ W),
      sumK5OneCollisionEncoding t = sumK5PairSums C := by
  obtain ⟨p, hp, q, hq, hpq, hsum⟩ :=
    exists_sumK5_pair_collision_of_card_lt_ten C hC hcard
  rcases Finset.mem_filter.mp hp with ⟨hpOff, hpLt⟩
  rcases Finset.mem_filter.mp hq with ⟨hqOff, hqLt⟩
  obtain ⟨hpq00, hpq01, hpq10, hpq11⟩ :=
    equal_sum_ordered_pairs_disjoint hpLt hqLt hsum hpq
  rcases Finset.mem_offDiag.mp hpOff with ⟨hp1C, hp2C, hpne⟩
  rcases Finset.mem_offDiag.mp hqOff with ⟨hq1C, hq2C, hqne⟩
  let D : Finset ℤ := {p.1, p.2, q.1, q.2}
  have hDcard : D.card = 4 := by
    simp [D, hpne, hqne, hpq00, hpq01, hpq10, hpq11]
  have hDltC : D.card < C.card := by omega
  obtain ⟨z, hzC, hzD⟩ := Finset.exists_mem_notMem_of_card_lt_card hDltC
  let t : (ℤ × ℤ) × (ℤ × ℤ) := ((p.1, p.2), (q.1, z))
  have hderived : p.1 + p.2 - q.1 = q.2 := by omega
  have hWitness : sumK5OneCollisionWitness t = C := by
    apply Finset.eq_of_subset_of_card_le
    · intro x hx
      simp only [sumK5OneCollisionWitness, t, Finset.mem_insert,
        Finset.mem_singleton] at hx
      rcases hx with hx | hx | hx | hx | hx
      · simpa [hx] using hp1C
      · simpa [hx] using hp2C
      · simpa [hx] using hq1C
      · rw [hderived] at hx
        simpa [hx] using hq2C
      · simpa [hx] using hzC
    · have hz_ne_p1 : z ≠ p.1 := by
        intro h
        apply hzD
        simp [D, h]
      have hz_ne_p2 : z ≠ p.2 := by
        intro h
        apply hzD
        simp [D, h]
      have hz_ne_q1 : z ≠ q.1 := by
        intro h
        apply hzD
        simp [D, h]
      have hz_ne_q2 : z ≠ q.2 := by
        intro h
        apply hzD
        simp [D, h]
      rw [hC]
      simp only [sumK5OneCollisionWitness, t]
      rw [hderived]
      change 5 ≤ ({p.1, p.2, q.1, q.2, z} : Finset ℤ).card
      have hZD : ({p.1, p.2, q.1, q.2, z} : Finset ℤ) = insert z D := by
        ext x
        simp only [D, Finset.mem_insert, Finset.mem_singleton]
        tauto
      rw [hZD, Finset.card_insert_of_notMem hzD, hDcard]
  refine ⟨t, ?_, ?_⟩
  · apply Finset.mem_product.mpr
    constructor <;> apply Finset.mem_product.mpr
    · exact ⟨hCW hp1C, hCW hp2C⟩
    · exact ⟨hCW hq1C, hCW hzC⟩
  · simp [sumK5OneCollisionEncoding, hWitness]

lemma sumK5_card_nine_has_four_coordinate_encoding
    (W C : Finset ℤ) (hCW : C ⊆ W) (hC : C.card = 5)
    (hcard : (sumK5PairSums C).card = 9) :
    ∃ t ∈ (W ×ˢ W) ×ˢ (W ×ˢ W),
      sumK5OneCollisionEncoding t = sumK5PairSums C := by
  exact sumK5_card_lt_ten_has_four_coordinate_encoding W C hCW hC (by omega)

/-- Explicit `O(w^4)` bound for the `r = 9` hyperedge layer. -/
theorem sumK5Hyperedges_card_eq_nine_le_witnesses_pow_four
    (N : ℕ) :
    ((sumK5Hyperedges N).filter (fun S => S.card = 9)).card ≤
      (sumK5Witnesses N).card ^ 4 := by
  let W := sumK5Witnesses N
  let domain : Finset ((ℤ × ℤ) × (ℤ × ℤ)) :=
    (W ×ˢ W) ×ˢ (W ×ˢ W)
  let encodings : Finset (Finset ℤ) := domain.image sumK5OneCollisionEncoding
  have hsub :
      (sumK5Hyperedges N).filter (fun S => S.card = 9) ⊆ encodings := by
    intro S hS
    rcases Finset.mem_filter.mp hS with ⟨hShyper, hScard⟩
    rcases Finset.mem_filter.mp hShyper with ⟨hSimage, _hScandidates⟩
    rcases Finset.mem_image.mp hSimage with ⟨C, hCfilter, rfl⟩
    rcases Finset.mem_filter.mp hCfilter with ⟨hCpowerset, hCcard⟩
    have hCW : C ⊆ W := by
      simpa [W] using Finset.mem_powerset.mp hCpowerset
    obtain ⟨t, ht, htEncode⟩ :=
      sumK5_card_nine_has_four_coordinate_encoding W C hCW hCcard hScard
    apply Finset.mem_image.mpr
    exact ⟨t, by simpa [domain] using ht, htEncode⟩
  calc
    ((sumK5Hyperedges N).filter (fun S => S.card = 9)).card
        ≤ encodings.card := Finset.card_le_card hsub
    _ ≤ domain.card := Finset.card_image_le
    _ = (sumK5Witnesses N).card ^ 4 := by
      simp [domain, W, pow_succ]
      ring

/-- The `r = 8` and `r = 9` layers are covered simultaneously by the same
four-coordinate collision reconstruction. -/
theorem sumK5Hyperedges_card_eight_or_nine_le_witnesses_pow_four
    (N : ℕ) :
    ((sumK5Hyperedges N).filter (fun S => S.card = 8 ∨ S.card = 9)).card ≤
      (sumK5Witnesses N).card ^ 4 := by
  let W := sumK5Witnesses N
  let domain : Finset ((ℤ × ℤ) × (ℤ × ℤ)) :=
    (W ×ˢ W) ×ˢ (W ×ˢ W)
  let encodings : Finset (Finset ℤ) := domain.image sumK5OneCollisionEncoding
  have hsub :
      (sumK5Hyperedges N).filter (fun S => S.card = 8 ∨ S.card = 9) ⊆
        encodings := by
    intro S hS
    rcases Finset.mem_filter.mp hS with ⟨hShyper, hScard⟩
    rcases Finset.mem_filter.mp hShyper with ⟨hSimage, _hScandidates⟩
    rcases Finset.mem_image.mp hSimage with ⟨C, hCfilter, rfl⟩
    rcases Finset.mem_filter.mp hCfilter with ⟨hCpowerset, hCcard⟩
    have hCW : C ⊆ W := by
      simpa [W] using Finset.mem_powerset.mp hCpowerset
    obtain ⟨t, ht, htEncode⟩ :=
      sumK5_card_lt_ten_has_four_coordinate_encoding W C hCW hCcard (by omega)
    apply Finset.mem_image.mpr
    exact ⟨t, by simpa [domain] using ht, htEncode⟩
  calc
    ((sumK5Hyperedges N).filter (fun S => S.card = 8 ∨ S.card = 9)).card
        ≤ encodings.card := Finset.card_le_card hsub
    _ ≤ domain.card := Finset.card_image_le
    _ = (sumK5Witnesses N).card ^ 4 := by
      simp [domain, W, pow_succ]
      ring

theorem sumK5Hyperedge_card_le_ten
    (N : ℕ) (S : Finset ℤ) (hS : S ∈ sumK5Hyperedges N) :
    S.card ≤ 10 := by
  rcases Finset.mem_filter.mp hS with ⟨hSimage, _hScandidates⟩
  rcases Finset.mem_image.mp hSimage with ⟨C, hCfilter, rfl⟩
  have hCcard : C.card = 5 := (Finset.mem_filter.mp hCfilter).2
  calc
    (sumK5PairSums C).card =
        ((sumK5IncreasingPairs C).image
          (fun p : ℤ × ℤ => p.1 + p.2)).card := by
      rw [sumK5IncreasingPairs_sum_image C]
    _ ≤ (sumK5IncreasingPairs C).card := Finset.card_image_le
    _ = 10 := sumK5IncreasingPairs_card C hCcard

lemma sumK5Hyperedges_seven_penalty_le
    (N : ℕ) (p : ℚ) (hp0 : 0 ≤ p) :
    (∑ S ∈ (sumK5Hyperedges N).filter (fun S => S.card = 7), p ^ S.card) ≤
      (((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 := by
  calc
    _ = ∑ _S ∈ (sumK5Hyperedges N).filter (fun S => S.card = 7), p ^ 7 := by
      apply Finset.sum_congr rfl
      intro S hS
      rw [(Finset.mem_filter.mp hS).2]
    _ = (((sumK5Hyperedges N).filter (fun S => S.card = 7)).card : ℚ) * p ^ 7 := by
      simp
    _ ≤ (((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 := by
      apply mul_le_mul_of_nonneg_right
      · exact_mod_cast sumK5Hyperedges_card_eq_seven_le_square_witnesses N
      · exact pow_nonneg hp0 7

lemma sumK5Hyperedges_eight_nine_penalty_le
    (N : ℕ) (p : ℚ) (hp0 : 0 ≤ p) (hp1 : p ≤ 1) :
    (∑ S ∈ (sumK5Hyperedges N).filter
        (fun S => S.card = 8 ∨ S.card = 9), p ^ S.card) ≤
      (((sumK5Witnesses N).card ^ 4 : ℕ) : ℚ) * p ^ 8 := by
  calc
    _ ≤ ∑ _S ∈ (sumK5Hyperedges N).filter
          (fun S => S.card = 8 ∨ S.card = 9), p ^ 8 := by
      apply Finset.sum_le_sum
      intro S hS
      have hS8 : 8 ≤ S.card := by
        rcases (Finset.mem_filter.mp hS).2 with h | h <;> omega
      exact pow_le_pow_of_le_one hp0 hp1 hS8
    _ = (((sumK5Hyperedges N).filter
        (fun S => S.card = 8 ∨ S.card = 9)).card : ℚ) * p ^ 8 := by simp
    _ ≤ (((sumK5Witnesses N).card ^ 4 : ℕ) : ℚ) * p ^ 8 := by
      apply mul_le_mul_of_nonneg_right
      · exact_mod_cast sumK5Hyperedges_card_eight_or_nine_le_witnesses_pow_four N
      · exact pow_nonneg hp0 8

lemma sumK5Hyperedges_ten_penalty_le
    (N : ℕ) (p : ℚ) (hp0 : 0 ≤ p) :
    (∑ S ∈ (sumK5Hyperedges N).filter (fun S => S.card = 10), p ^ S.card) ≤
      (((sumK5Witnesses N).card ^ 5 : ℕ) : ℚ) * p ^ 10 := by
  have htenCard :
      ((sumK5Hyperedges N).filter (fun S => S.card = 10)).card ≤
        (sumK5Witnesses N).card ^ 5 := by
    calc
      _ ≤ (sumK5Hyperedges N).card := Finset.card_filter_le _ _
      _ ≤ Nat.choose (sumK5Witnesses N).card 5 :=
        sumK5Hyperedges_card_le_choose_witnesses N
      _ ≤ (sumK5Witnesses N).card ^ 5 := Nat.choose_le_pow _ _
  calc
    _ = ∑ _S ∈ (sumK5Hyperedges N).filter (fun S => S.card = 10), p ^ 10 := by
      apply Finset.sum_congr rfl
      intro S hS
      rw [(Finset.mem_filter.mp hS).2]
    _ = (((sumK5Hyperedges N).filter (fun S => S.card = 10)).card : ℚ) * p ^ 10 := by
      simp
    _ ≤ (((sumK5Witnesses N).card ^ 5 : ℕ) : ℚ) * p ^ 10 := by
      apply mul_le_mul_of_nonneg_right
      · exact_mod_cast htenCard
      · exact pow_nonneg hp0 10

lemma sumK5Hyperedges_sum_split_7_89_10 (N : ℕ) (p : ℚ) :
    (∑ S ∈ sumK5Hyperedges N, p ^ S.card) =
      (∑ S ∈ (sumK5Hyperedges N).filter (fun S => S.card = 7), p ^ S.card) +
      (∑ S ∈ (sumK5Hyperedges N).filter
        (fun S => S.card = 8 ∨ S.card = 9), p ^ S.card) +
      (∑ S ∈ (sumK5Hyperedges N).filter (fun S => S.card = 10), p ^ S.card) := by
  let H := sumK5Hyperedges N
  have h89eq :
      (H.filter (fun S => ¬ S.card = 7)).filter
          (fun S => S.card = 8 ∨ S.card = 9) =
        H.filter (fun S => S.card = 8 ∨ S.card = 9) := by
    ext S
    simp only [Finset.mem_filter]
    constructor
    · rintro ⟨⟨hSH, _hS7⟩, hS89⟩
      exact ⟨hSH, hS89⟩
    · rintro ⟨hSH, hS89⟩
      refine ⟨⟨hSH, ?_⟩, hS89⟩
      rcases hS89 with hS8 | hS9 <;> omega
  have h10eq :
      (H.filter (fun S => ¬ S.card = 7)).filter
          (fun S => ¬ (S.card = 8 ∨ S.card = 9)) =
        H.filter (fun S => S.card = 10) := by
    ext S
    simp only [Finset.mem_filter]
    constructor
    · rintro ⟨⟨hSH, hS7⟩, hS89⟩
      have hge := sumK5Hyperedge_card_ge_seven N S (by simpa [H] using hSH)
      have hle := sumK5Hyperedge_card_le_ten N S (by simpa [H] using hSH)
      exact ⟨hSH, by omega⟩
    · rintro ⟨hSH, hS10⟩
      exact ⟨⟨hSH, by omega⟩, by omega⟩
  rw [← Finset.sum_filter_add_sum_filter_not H (fun S => S.card = 7)]
  rw [← Finset.sum_filter_add_sum_filter_not
    (H.filter (fun S => ¬ S.card = 7))
    (fun S => S.card = 8 ∨ S.card = 9)]
  rw [h89eq, h10eq]
  dsimp [H]
  ring

/-- Layered Bernoulli penalty: the `7`, `8/9`, and `10` layers have
respectively two, four, and five free witness coordinates. -/
theorem sumK5Hyperedges_layered_bernoulli_penalty_le
    (N : ℕ) (p : ℚ) (hp0 : 0 ≤ p) (hp1 : p ≤ 1) :
    (∑ S ∈ sumK5Hyperedges N, p ^ S.card) ≤
      (((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 +
      (((sumK5Witnesses N).card ^ 4 : ℕ) : ℚ) * p ^ 8 +
      (((sumK5Witnesses N).card ^ 5 : ℕ) : ℚ) * p ^ 10 := by
  rw [sumK5Hyperedges_sum_split_7_89_10 N p]
  exact add_le_add
    (add_le_add (sumK5Hyperedges_seven_penalty_le N p hp0)
      (sumK5Hyperedges_eight_nine_penalty_le N p hp0 hp1))
    (sumK5Hyperedges_ten_penalty_le N p hp0)

theorem exists_sumK5Free_with_layered_bernoulli_bound
    (N : ℕ) (p : ℚ) (hp0 : 0 ≤ p) (hp1 : p ≤ 1) :
    ∃ E : Finset ℤ,
      E ⊆ sumK5Candidates N ∧
      SumK5Free N E ∧
      p * ((sumK5Candidates N).card : ℚ) -
          (((((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 +
            (((sumK5Witnesses N).card ^ 4 : ℕ) : ℚ) * p ^ 8) +
           (((sumK5Witnesses N).card ^ 5 : ℕ) : ℚ) * p ^ 10)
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
  have hpenalty := sumK5Hyperedges_layered_bernoulli_penalty_le N p hp0 hp1
  have hHnonempty : ∀ S ∈ H, S.Nonempty := by
    intro S hS
    exact Finset.card_pos.mp
      (lt_of_lt_of_le (by omega)
        (sumK5Hyperedge_card_ge_seven N S (by simpa [H] using hS)))
  obtain ⟨E, hER, hEavoid, hdelete⟩ :=
    exists_subset_avoiding_hyperedges H hHnonempty R
  refine ⟨E, hER.trans hRV, ?_, ?_⟩
  · exact (sumK5Free_iff_avoids_hyperedges N E (hER.trans hRV)).2 hEavoid
  · have hbound :
        p * (V.card : ℚ) -
            (((((sumK5Witnesses N).card ^ 2 : ℕ) : ℚ) * p ^ 7 +
              (((sumK5Witnesses N).card ^ 4 : ℕ) : ℚ) * p ^ 8) +
             (((sumK5Witnesses N).card ^ 5 : ℕ) : ℚ) * p ^ 10)
          ≤ (R.card : ℚ) - ((H.filter (fun S => S ⊆ R)).card : ℚ) := by
      exact le_trans
        (sub_le_sub_left hpenalty (p * (V.card : ℚ))) hRscore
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

/-- The layered count upgrades the random construction from seventh powers
to ninth powers. -/
theorem exists_sumK5Free_at_ninth_power
    (t : ℕ) (ht : 1 ≤ t) :
    ∃ E : Finset ℤ,
      E ⊆ sumK5Candidates (t ^ 9) ∧
      SumK5Free (t ^ 9) E ∧
      t ^ 5 ≤ 9 * E.card := by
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
    exists_sumK5Free_with_layered_bernoulli_bound (t ^ 9) p hp0 hp1
  refine ⟨E, hEsub, hEfree, ?_⟩
  let c : ℚ := ((sumK5Candidates (t ^ 9)).card : ℚ)
  let w : ℚ := ((sumK5Witnesses (t ^ 9)).card : ℚ)
  have hc : ((t : ℚ) ^ 9) ≤ 2 * c := by
    dsimp [c]
    exact_mod_cast sumK5Candidates_card_double_ge (t ^ 9)
  have hw : w ≤ 3 * (t : ℚ) ^ 9 := by
    dsimp [w]
    exact_mod_cast sumK5Witnesses_card_le (t ^ 9)
  have hw0 : (0 : ℚ) ≤ w := by dsimp [w]; positivity
  have hmass : (t : ℚ) ^ 5 / 8 ≤ p * c := by
    dsimp [p]
    rw [div_eq_mul_inv]
    field_simp
    nlinarith [hc]
  have hedge7 : w ^ 2 * p ^ 7 ≤ (9 / 16384 : ℚ) * (t : ℚ) ^ 5 := by
    have hw2 : w ^ 2 ≤ (3 * (t : ℚ) ^ 9) ^ 2 :=
      pow_le_pow_left₀ hw0 hw 2
    have ht18_33 : (t : ℚ) ^ 18 ≤ (t : ℚ) ^ 33 :=
      pow_le_pow_right₀ htQ (by omega)
    dsimp [p]
    field_simp
    nlinarith [hw2, ht18_33]
  have hedge89 : w ^ 4 * p ^ 8 ≤ (81 / 65536 : ℚ) * (t : ℚ) ^ 5 := by
    have hw4 : w ^ 4 ≤ (3 * (t : ℚ) ^ 9) ^ 4 :=
      pow_le_pow_left₀ hw0 hw 4
    have ht36_37 : (t : ℚ) ^ 36 ≤ (t : ℚ) ^ 37 :=
      pow_le_pow_right₀ htQ (by omega)
    dsimp [p]
    field_simp
    nlinarith [hw4, ht36_37]
  have hedge10 : w ^ 5 * p ^ 10 ≤ (243 / 1048576 : ℚ) * (t : ℚ) ^ 5 := by
    have hw5 : w ^ 5 ≤ (3 * (t : ℚ) ^ 9) ^ 5 :=
      pow_le_pow_left₀ hw0 hw 5
    dsimp [p]
    field_simp
    nlinarith [hw5]
  have harith :
      (t : ℚ) ^ 5 / 9 ≤
        p * c - ((w ^ 2 * p ^ 7 + w ^ 4 * p ^ 8) + w ^ 5 * p ^ 10) := by
    nlinarith [hmass, hedge7, hedge89, hedge10, pow_pos htQpos 5]
  have hEbound' :
      p * c - ((w ^ 2 * p ^ 7 + w ^ 4 * p ^ 8) + w ^ 5 * p ^ 10) ≤
        (E.card : ℚ) := by
    simpa [c, w] using hEbound
  have hfinalQ : ((t : ℚ) ^ 5) ≤ 9 * (E.card : ℚ) := by
    nlinarith [harith.trans hEbound']
  exact_mod_cast hfinalQ

theorem gFun_seven_lower_at_ninth_power
    (t : ℕ) (ht : 1 ≤ t) :
    t ^ 5 < 9 * gFun 7 (t ^ 9) := by
  obtain ⟨E, hEsub, hEfree, hEcard⟩ :=
    exists_sumK5Free_at_ninth_power t ht
  have hEinterval :
      E ⊆ Finset.Icc (1 : ℤ) (2 * ((t ^ 9 : ℕ) : ℤ)) := by
    intro e he
    exact (Finset.mem_filter.mp (hEsub he)).1
  have hEmod : ∀ e ∈ E, e % 4 = 2 := by
    intro e he
    exact (Finset.mem_filter.mp (hEsub he)).2
  have hE_lt : E.card < gFun 7 (t ^ 9) :=
    gFun_seven_gt_of_sumCliqueFree (t ^ 9) E hEinterval hEmod hEfree
  omega

theorem gFun_seven_lower_of_ninth_power_le
    (t N : ℕ) (ht : 1 ≤ t) (hpow : t ^ 9 ≤ N) :
    t ^ 5 < 9 * gFun 7 N := by
  obtain ⟨E, hEsub, hEfree, hEcard⟩ :=
    exists_sumK5Free_at_ninth_power t ht
  have hEinterval : E ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
    intro e he
    have heIcc := (Finset.mem_filter.mp (hEsub he)).1
    apply Finset.mem_Icc.mpr
    have hpowZ : ((t ^ 9 : ℕ) : ℤ) ≤ (N : ℤ) := by exact_mod_cast hpow
    exact ⟨(Finset.mem_Icc.mp heIcc).1, by
      linarith [(Finset.mem_Icc.mp heIcc).2]⟩
  have hEmod : ∀ e ∈ E, e % 4 = 2 := by
    intro e he
    exact (Finset.mem_filter.mp (hEsub he)).2
  have hEfreeN : SumK5Free N E :=
    sumK5Free_ambient_transfer (t ^ 9) N E hpow hEsub hEfree
  have hE_lt : E.card < gFun 7 N :=
    gFun_seven_gt_of_sumCliqueFree N E hEinterval hEmod hEfreeN
  omega

theorem exists_ninth_power_scale
    (N : ℕ) (hN : 1 ≤ N) :
    ∃ t : ℕ, 1 ≤ t ∧ t ^ 9 ≤ N ∧ N < 512 * t ^ 9 := by
  let t := Nat.nthRoot 9 N
  have hpow : t ^ 9 ≤ N := by
    exact Nat.pow_nthRoot_le (Or.inl (by norm_num))
  have hnext : N < (t + 1) ^ 9 := by
    exact Nat.lt_pow_nthRoot_add_one (by norm_num) N
  have ht : 1 ≤ t := by
    rw [show t = Nat.nthRoot 9 N by rfl]
    rw [Nat.le_nthRoot_iff (by norm_num)]
    simpa using hN
  refine ⟨t, ht, hpow, lt_of_lt_of_le hnext ?_⟩
  have htwo : t + 1 ≤ 2 * t := by omega
  calc
    (t + 1) ^ 9 ≤ (2 * t) ^ 9 := Nat.pow_le_pow_left htwo 9
    _ = 512 * t ^ 9 := by ring

theorem gFun_seven_lower_all_ambient_nat_power_five_ninths
    (N : ℕ) (hN : 1 ≤ N) :
    N ^ 5 < (288 * gFun 7 N) ^ 9 := by
  obtain ⟨t, ht, hpow, hscale⟩ := exists_ninth_power_scale N hN
  have htg : t ^ 5 < 9 * gFun 7 N :=
    gFun_seven_lower_of_ninth_power_le t N ht hpow
  have hfifth : N ^ 5 < (512 * t ^ 9) ^ 5 :=
    Nat.pow_lt_pow_left hscale (by norm_num)
  have hscaled : 32 * t ^ 5 < 288 * gFun 7 N := by omega
  have hninth : (32 * t ^ 5) ^ 9 < (288 * gFun 7 N) ^ 9 :=
    Nat.pow_lt_pow_left hscaled (by norm_num)
  calc
    N ^ 5 < (512 * t ^ 9) ^ 5 := hfifth
    _ = (32 * t ^ 5) ^ 9 := by ring
    _ < (288 * gFun 7 N) ^ 9 := hninth

theorem gFun_seven_lower_all_ambient_real_rpow_five_ninths
    (N : ℕ) (hN : 1 ≤ N) :
    (N : ℝ) ^ (5 / 9 : ℝ) < 288 * (gFun 7 N : ℝ) := by
  have hnat := gFun_seven_lower_all_ambient_nat_power_five_ninths N hN
  have hpow :
      (N : ℝ) ^ 5 < (288 * (gFun 7 N : ℝ)) ^ 9 := by
    exact_mod_cast hnat
  have hroot := Real.rpow_lt_rpow
    (show 0 ≤ (N : ℝ) ^ 5 by positivity) hpow
    (show 0 < (1 / 9 : ℝ) by norm_num)
  calc
    (N : ℝ) ^ (5 / 9 : ℝ) = ((N : ℝ) ^ 5) ^ (1 / 9 : ℝ) := by
      rw [← Real.rpow_natCast]
      rw [← Real.rpow_mul (by positivity)]
      congr 1
      norm_num
    _ < ((288 * (gFun 7 N : ℝ)) ^ 9) ^ (1 / 9 : ℝ) := hroot
    _ = 288 * (gFun 7 N : ℝ) := by
      rw [← Real.rpow_natCast]
      rw [← Real.rpow_mul (by positivity)]
      norm_num

/-- The strongest fully Lean-verified `k = 7` interval currently available in
this workspace.  The exponents remain nonmatching. -/
theorem gFun_seven_eventual_two_sided_five_ninths :
    ∃ N0 : ℕ, ∀ N : ℕ, N0 ≤ N →
      (N : ℝ) ^ (5 / 9 : ℝ) < 288 * (gFun 7 N : ℝ) ∧
      (gFun 7 N : ℝ) < 4 * (N : ℝ) ^ (31 / 32 : ℝ) := by
  obtain ⟨N0, hN0⟩ := gFun_seven_eventual_two_sided
  refine ⟨max N0 1, ?_⟩
  intro N hN
  have hN0' : N0 ≤ N := (Nat.le_max_left N0 1).trans hN
  have hN1 : 1 ≤ N := (Nat.le_max_right N0 1).trans hN
  exact ⟨gFun_seven_lower_all_ambient_real_rpow_five_ninths N hN1,
    (hN0 N hN0').2⟩
