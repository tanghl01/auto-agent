import AmraLibrary.Combinatorics.SimpleGraph.GraphConjectures.WowiiConjecture13
import Mathlib.Data.Fintype.Card
import Mathlib.Order.Interval.Finset.Nat
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.SuppressCompilation

suppress_compilation

namespace Wowii16CentralCore20260609

open Classical
open SimpleGraph

lemma centralIntervalDeepPredOffBaseCore
    {α : Type*} [DecidableEq α]
    (H0 Avail : Finset α)
    (pred : α → α) (depth : α → ℕ)
    (H0_depth_zero : ∀ x, x ∈ H0 → depth x = 0)
    (pred_depth_succ : ∀ x, x ∈ Avail → 0 < depth x →
      depth x = depth (pred x) + 1)
    {z : α}
    (hzAvail : z ∈ Avail)
    (hzDepth : 2 ≤ depth z) :
    pred z ∉ H0 := by
  intro hzPred
  have hPredDepth : depth (pred z) = 0 :=
    H0_depth_zero (pred z) hzPred
  have hzPos : 0 < depth z :=
    lt_of_lt_of_le (by decide : 0 < 2) hzDepth
  have hStep : depth z = depth (pred z) + 1 :=
    pred_depth_succ z hzAvail hzPos
  have hzOne : depth z = 1 := by
    calc
      depth z = depth (pred z) + 1 := hStep
      _ = 0 + 1 := by rw [hPredDepth]
      _ = 1 := rfl
  have hBad : 2 ≤ 1 := by
    rw [hzOne] at hzDepth
    exact hzDepth
  exact (by decide : ¬ 2 ≤ 1) hBad

lemma centralIntervalSharedFirstStepIndexGapLeTwo
    {α : Type*}
    (dist : α → α → ℕ) (Adj : α → α → Prop)
    (p z : ℕ → α) (pred : α → α)
    (commonNeighbor_dist_le_two :
      ∀ x y a, Adj x a → Adj a y → dist x y ≤ 2)
    {i j : ℕ}
    (_hij : i ≤ j)
    (hGeod : dist (p i) (p j) = j - i)
    (hFirst_i : Adj (p i) (pred (z i)))
    (hFirst_j : Adj (pred (z j)) (p j))
    (hShare : pred (z i) = pred (z j)) :
    j - i ≤ 2 := by
  rw [← hGeod]
  exact commonNeighbor_dist_le_two (p i) (p j) (pred (z i))
    hFirst_i (by simpa [hShare] using hFirst_j)

lemma centralIntervalFarApartFirstStepsPrivate
    {alpha : Type*}
    (dist : alpha -> alpha -> Nat) (Adj : alpha -> alpha -> Prop)
    (p z : Nat -> alpha) (pred : alpha -> alpha)
    (commonNeighbor_dist_le_two :
      forall x y a, Adj x a -> Adj a y -> dist x y <= 2)
    {i j : Nat}
    (hij : i <= j)
    (hGeod : dist (p i) (p j) = j - i)
    (hFirst_i : Adj (p i) (pred (z i)))
    (hFirst_j : Adj (pred (z j)) (p j))
    (hFar : 2 < j - i) :
    pred (z i) ≠ pred (z j) := by
  intro hShare
  have hGap : j - i <= 2 :=
    centralIntervalSharedFirstStepIndexGapLeTwo dist Adj p z pred
      commonNeighbor_dist_le_two hij hGeod hFirst_i hFirst_j hShare
  exact (not_lt_of_ge hGap) hFar

lemma centralIntervalSpacedIndexFirstStepInjective
    {alpha beta : Type*}
    (dist : alpha -> alpha -> Nat) (Adj : alpha -> alpha -> Prop)
    (p z : Nat -> alpha) (pred : alpha -> alpha)
    (commonNeighbor_dist_le_two :
      forall x y a, Adj x a -> Adj a y -> dist x y <= 2)
    (idx : beta -> Nat)
    (hGeod : forall {i j : Nat}, i <= j -> dist (p i) (p j) = j - i)
    (hFirstL : forall i : Nat, Adj (p i) (pred (z i)))
    (hFirstR : forall i : Nat, Adj (pred (z i)) (p i))
    (hSep : forall a b : beta, a ≠ b ->
      (idx a <= idx b /\ 2 < idx b - idx a) \/
      (idx b <= idx a /\ 2 < idx a - idx b)) :
    Function.Injective (fun a : beta => pred (z (idx a))) := by
  intro a b hShare
  by_contra hne
  rcases hSep a b hne with hForward | hReverse
  · rcases hForward with ⟨hLe, hGap⟩
    have hPrivate :
        pred (z (idx a)) ≠ pred (z (idx b)) :=
      centralIntervalFarApartFirstStepsPrivate dist Adj p z pred
        commonNeighbor_dist_le_two hLe (hGeod hLe)
        (hFirstL (idx a)) (hFirstR (idx b)) hGap
    exact hPrivate hShare
  · rcases hReverse with ⟨hLe, hGap⟩
    have hPrivate :
        pred (z (idx b)) ≠ pred (z (idx a)) :=
      centralIntervalFarApartFirstStepsPrivate dist Adj p z pred
        commonNeighbor_dist_le_two hLe (hGeod hLe)
        (hFirstL (idx b)) (hFirstR (idx a)) hGap
    exact hPrivate hShare.symm

lemma centralIntervalSpacedIndexFirstStepCardLeContainer
    {alpha beta : Type*}
    (dist : alpha -> alpha -> Nat) (Adj : alpha -> alpha -> Prop)
    (p z : Nat -> alpha) (pred : alpha -> alpha)
    (commonNeighbor_dist_le_two :
      forall x y a, Adj x a -> Adj a y -> dist x y <= 2)
    (idx : beta -> Nat)
    (S : Finset beta) (P : Finset alpha)
    (hGeod : forall {i j : Nat}, i <= j -> dist (p i) (p j) = j - i)
    (hFirstL : forall i : Nat, Adj (p i) (pred (z i)))
    (hFirstR : forall i : Nat, Adj (pred (z i)) (p i))
    (hSep : forall a b : beta, a ≠ b ->
      (idx a <= idx b /\ 2 < idx b - idx a) \/
      (idx b <= idx a /\ 2 < idx a - idx b))
    (hPrivateIn : forall a : beta, a ∈ S -> pred (z (idx a)) ∈ P) :
    S.card <= P.card := by
  have hInjective :
      Function.Injective (fun a : beta => pred (z (idx a))) :=
    centralIntervalSpacedIndexFirstStepInjective dist Adj p z pred
      commonNeighbor_dist_le_two idx hGeod hFirstL hFirstR hSep
  exact Finset.card_le_card_of_injOn
    (fun a : beta => pred (z (idx a)))
    (fun a ha => hPrivateIn a ha)
    (fun a _ha b _hb hEq => hInjective hEq)

lemma centralIntervalSameResidueGapGtTwo
    {i j r : Nat}
    (hi : i % 3 = r)
    (hj : j % 3 = r)
    (hle : i <= j)
    (hne : i ≠ j) :
    2 < j - i := by
  omega

lemma centralIntervalResidueAttachCardLeContainer
    {alpha : Type*} [DecidableEq alpha]
    (dist : alpha -> alpha -> Nat) (Adj : alpha -> alpha -> Prop)
    (p z : Nat -> alpha) (pred : alpha -> alpha)
    (commonNeighbor_dist_le_two :
      forall x y a, Adj x a -> Adj a y -> dist x y <= 2)
    (lo hi r : Nat) (P : Finset alpha)
    (hGeod : forall {i j : Nat}, i <= j -> dist (p i) (p j) = j - i)
    (hFirstL : forall i : Nat, Adj (p i) (pred (z i)))
    (hFirstR : forall i : Nat, Adj (pred (z i)) (p i))
    (hPrivateIn : forall i : Nat, i ∈ Finset.Icc lo hi -> pred (z i) ∈ P) :
    ((Finset.Icc lo hi).filter (fun i => i % 3 = r)).card <= P.card := by
  let T : Finset Nat := (Finset.Icc lo hi).filter (fun i => i % 3 = r)
  let beta : Type := {i : Nat // i ∈ T}
  let idx : beta -> Nat := Subtype.val
  let S : Finset beta := T.attach
  have hSep : forall a b : beta, a ≠ b ->
      (idx a <= idx b /\ 2 < idx b - idx a) \/
      (idx b <= idx a /\ 2 < idx a - idx b) := by
    intro a b hne
    have haT : idx a ∈ (Finset.Icc lo hi).filter (fun i => i % 3 = r) := by
      simpa only [T, idx] using a.property
    have hbT : idx b ∈ (Finset.Icc lo hi).filter (fun i => i % 3 = r) := by
      simpa only [T, idx] using b.property
    have haResidue : idx a % 3 = r := by
      exact (Finset.mem_filter.mp haT).2
    have hbResidue : idx b % 3 = r := by
      exact (Finset.mem_filter.mp hbT).2
    rcases le_total (idx a) (idx b) with hle | hle
    · left
      refine ⟨hle, centralIntervalSameResidueGapGtTwo haResidue hbResidue hle ?_⟩
      intro hEq
      exact hne (Subtype.ext hEq)
    · right
      refine ⟨hle, centralIntervalSameResidueGapGtTwo hbResidue haResidue hle ?_⟩
      intro hEq
      exact hne (Subtype.ext hEq.symm)
  have hPrivateInAttach : forall a : beta, a ∈ S -> pred (z (idx a)) ∈ P := by
    intro a _ha
    have haT : idx a ∈ (Finset.Icc lo hi).filter (fun i => i % 3 = r) := by
      simpa only [T, idx] using a.property
    have haIcc : idx a ∈ Finset.Icc lo hi :=
      (Finset.mem_filter.mp haT).1
    exact hPrivateIn (idx a) haIcc
  have hCardAttach : S.card <= P.card :=
    centralIntervalSpacedIndexFirstStepCardLeContainer dist Adj p z pred
      commonNeighbor_dist_le_two idx S P hGeod hFirstL hFirstR hSep
      hPrivateInAttach
  change T.card <= P.card
  rw [← Finset.card_attach (s := T)]
  simpa only [S] using hCardAttach

lemma centralIntervalGraphBridgeToConjecture16
    {alpha : Type*} [DecidableEq alpha]
    (dist : alpha -> alpha -> Nat) (Adj : alpha -> alpha -> Prop)
    (p z : Nat -> alpha) (pred : alpha -> alpha)
    (commonNeighbor_dist_le_two :
      forall x y a, Adj x a -> Adj a y -> dist x y <= 2)
    (lo hi r : Nat) (P : Finset alpha)
    (hGeod : forall {i j : Nat}, i <= j -> dist (p i) (p j) = j - i)
    (hFirstL : forall i : Nat, Adj (p i) (pred (z i)))
    (hFirstR : forall i : Nat, Adj (pred (z i)) (p i))
    (hPrivateIn : forall i : Nat, i ∈ Finset.Icc lo hi -> pred (z i) ∈ P) :
    ((Finset.Icc lo hi).filter (fun i => i % 3 = r)).card <= P.card := by
  exact centralIntervalResidueAttachCardLeContainer dist Adj p z pred
    commonNeighbor_dist_le_two lo hi r P hGeod hFirstL hFirstR hPrivateIn

lemma centralIntervalFullIndexCardLeThreeContainer
    {alpha : Type*} [DecidableEq alpha]
    (dist : alpha -> alpha -> Nat) (Adj : alpha -> alpha -> Prop)
    (p z : Nat -> alpha) (pred : alpha -> alpha)
    (commonNeighbor_dist_le_two :
      forall x y a, Adj x a -> Adj a y -> dist x y <= 2)
    (lo hi : Nat) (P : Finset alpha)
    (hGeod : forall {i j : Nat}, i <= j -> dist (p i) (p j) = j - i)
    (hFirstL : forall i : Nat, Adj (p i) (pred (z i)))
    (hFirstR : forall i : Nat, Adj (pred (z i)) (p i))
    (hPrivateIn : forall i : Nat, i ∈ Finset.Icc lo hi -> pred (z i) ∈ P) :
    (Finset.Icc lo hi).card <= 3 * P.card := by
  let A : Finset Nat := Finset.Icc lo hi
  let T0 : Finset Nat := A.filter (fun i => i % 3 = 0)
  let T1 : Finset Nat := A.filter (fun i => i % 3 = 1)
  let T2 : Finset Nat := A.filter (fun i => i % 3 = 2)
  have hT0 : T0.card <= P.card := by
    simpa only [A, T0] using
      centralIntervalResidueAttachCardLeContainer dist Adj p z pred
        commonNeighbor_dist_le_two lo hi 0 P hGeod hFirstL hFirstR hPrivateIn
  have hT1 : T1.card <= P.card := by
    simpa only [A, T1] using
      centralIntervalResidueAttachCardLeContainer dist Adj p z pred
        commonNeighbor_dist_le_two lo hi 1 P hGeod hFirstL hFirstR hPrivateIn
  have hT2 : T2.card <= P.card := by
    simpa only [A, T2] using
      centralIntervalResidueAttachCardLeContainer dist Adj p z pred
        commonNeighbor_dist_le_two lo hi 2 P hGeod hFirstL hFirstR hPrivateIn
  have hCover : A ⊆ T0 ∪ T1 ∪ T2 := by
    intro i hiA
    have hmodlt : i % 3 < 3 := Nat.mod_lt i (by decide : 0 < 3)
    have hmodCases : i % 3 = 0 ∨ i % 3 = 1 ∨ i % 3 = 2 := by
      omega
    rcases hmodCases with h0 | h1 | h2
    · exact Finset.mem_union_left _ (Finset.mem_union_left _ (by simp [T0, hiA, h0]))
    · exact Finset.mem_union_left _ (Finset.mem_union_right _ (by simp [T1, hiA, h1]))
    · exact Finset.mem_union_right _ (by simp [T2, hiA, h2])
  have hUnion01 : (T0 ∪ T1).card <= T0.card + T1.card :=
    Finset.card_union_le T0 T1
  have hUnion012 : (T0 ∪ T1 ∪ T2).card <= (T0 ∪ T1).card + T2.card :=
    Finset.card_union_le (T0 ∪ T1) T2
  calc
    (Finset.Icc lo hi).card = A.card := rfl
    _ <= (T0 ∪ T1 ∪ T2).card := Finset.card_le_card hCover
    _ <= (T0 ∪ T1).card + T2.card := hUnion012
    _ <= (T0.card + T1.card) + T2.card := Nat.add_le_add_right hUnion01 T2.card
    _ <= (P.card + P.card) + P.card := Nat.add_le_add (Nat.add_le_add hT0 hT1) hT2
    _ <= 3 * P.card := by omega

/-- Definitional bridge from the source theorem's inline maximum to the named
maximum used by the reusable WOWII13 support file.  The remaining mathematical
work is the radius-level induced-bipartite witness bound in the hypothesis. -/
theorem conjecture16_from_maxIndepNeighborsCard_radius_bridge
    {α : Type*} [Fintype α] [DecidableEq α] [Nontrivial α]
    (G : SimpleGraph α) (_h : G.Connected)
    (hbridge :
      2 * (((G.radius.toNat : ℝ) - 1)) + (maxIndepNeighborsCard G : ℝ) ≤ b G) :
    letI maxL := (Finset.univ.image (fun v => indepNeighborsCard G v)).max' (by simp)
    letI r := G.radius.toNat
    2 * ((r : ℝ) - 1) + (maxL : ℝ) ≤ b G := by
  classical
  simpa [SimpleGraph.maxIndepNeighborsCard] using hbridge

/-- WOWII16 follows from WOWII13 once the missing source-level bridge supplies
the required radius/diameter comparison for the chosen bipartite witness.  The
plain arithmetic comparison `2 * (radius - 1) ≤ diam - 1` is false in general
(for example odd cycles), so this lemma intentionally records the exact
remaining hypothesis rather than using it as an unproved assumption in the
target theorem. -/
theorem conjecture16_from_conjecture13_of_radius_diam_bridge
    {α : Type*} [Fintype α] [DecidableEq α] [Nontrivial α]
    (G : SimpleGraph α) (h : G.Connected)
    (hradius :
      2 * (((G.radius.toNat : ℝ) - 1)) ≤ (G.diam : ℝ) - 1) :
    2 * ((G.radius.toNat : ℝ) - 1)
        + (((Finset.univ.image (fun v => indepNeighborsCard G v)).max' (by simp) : ℕ) : ℝ)
      ≤ b G := by
  classical
  let maxL := (Finset.univ.image (fun v => indepNeighborsCard G v)).max' (by simp)
  have h13 : (G.diam : ℝ) + (maxL : ℝ) - 1 ≤ b G := by
    simpa [maxL] using SimpleGraph.conjecture13 (G := G) h
  have hleft :
      2 * ((G.radius.toNat : ℝ) - 1) + (maxL : ℝ)
        ≤ (G.diam : ℝ) + (maxL : ℝ) - 1 := by
    linarith
  simpa [maxL] using le_trans hleft h13

end Wowii16CentralCore20260609
