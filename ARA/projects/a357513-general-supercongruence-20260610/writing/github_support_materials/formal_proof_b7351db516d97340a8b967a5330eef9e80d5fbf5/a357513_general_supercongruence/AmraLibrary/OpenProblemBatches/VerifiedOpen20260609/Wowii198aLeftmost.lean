import Mathlib.Combinatorics.SimpleGraph.Diam
import Mathlib.Combinatorics.SimpleGraph.Bipartite
import Mathlib.Combinatorics.SimpleGraph.Hamiltonian
import Mathlib.Data.List.OfFn
import Mathlib.Data.Real.Basic
import Mathlib.Tactic.SuppressCompilation

suppress_compilation

/-!
# WOWII 198a leftmost-edge certificate workspace

This file is the Lean formalizer workspace for the next WOWII 198a certificate
target selected by AMRA proof-lab:
`path_neighbors_subset_of_leftmostEligibleEdge`.

The file intentionally starts without trusted assumptions or unfinished
proofs. The formalizer should add the minimal local definitions
`IsDiametralGeodesic` and `LeftmostEligibleEdge`, then prove the boundary-safe
path-neighbor restriction before returning to the same-fiber clique lemma.
-/

namespace SimpleGraph

open Classical

set_option linter.unusedSectionVars false

variable {alpha : Type*}

/-- `largestInducedBipartiteSubgraphSize G` is the number of vertices in a
largest induced bipartite subgraph of `G`. -/
noncomputable def largestInducedBipartiteSubgraphSize [Fintype alpha]
    (G : SimpleGraph alpha) : ℕ :=
  sSup { n | ∃ s : Finset alpha, (G.induce (s : Set alpha)).IsBipartite ∧ s.card = n }

/-- WOWII notation for the order of a largest induced bipartite subgraph. -/
noncomputable abbrev b [Fintype alpha] (G : SimpleGraph alpha) : ℕ :=
  largestInducedBipartiteSubgraphSize G

/-- Any explicit induced bipartite subgraph gives a lower bound for
`largestInducedBipartiteSubgraphSize`. -/
theorem card_le_largestInducedBipartiteSubgraphSize_of_induce_isBipartite
    [Fintype alpha] {G : SimpleGraph alpha} {s : Finset alpha}
    (hs : (G.induce (s : Set alpha)).IsBipartite) :
    s.card ≤ largestInducedBipartiteSubgraphSize G := by
  classical
  unfold largestInducedBipartiteSubgraphSize
  apply le_csSup
  · exact ⟨Fintype.card alpha, by
      intro n hn
      rcases hn with ⟨t, _ht, rfl⟩
      exact Finset.card_le_univ t⟩
  · exact ⟨s, hs, rfl⟩

/-- Two disjoint independent finsets induce a bipartite graph on their union. -/
theorem induce_union_indep_isBipartite
    [Fintype alpha] [DecidableEq alpha] {G : SimpleGraph alpha} {A B : Finset alpha}
    (hA : G.IsIndepSet (A : Set alpha))
    (hB : G.IsIndepSet (B : Set alpha))
    (hdisj : Disjoint A B) :
    (G.induce ((A ∪ B : Finset alpha) : Set alpha)).IsBipartite := by
  classical
  let U : Set alpha := ((A ∪ B : Finset alpha) : Set alpha)
  let left : Set U := {x | x.1 ∈ A}
  let right : Set U := {x | x.1 ∈ B}
  change (G.induce U).IsBipartite
  refine (show (G.induce U).IsBipartiteWith left right from ?_).isBipartite
  constructor
  · rw [Set.disjoint_left]
    intro x hxA hxB
    exact (Finset.disjoint_left.mp hdisj hxA) hxB
  · intro x y hxy
    have hxmem : x.1 ∈ A ∪ B := x.2
    have hymem : y.1 ∈ A ∪ B := y.2
    rw [Finset.mem_union] at hxmem hymem
    rcases hxmem with hxA | hxB
    · rcases hymem with hyA | hyB
      · exact False.elim (hA hxA hyA (fun h => hxy.ne (Subtype.ext h)) hxy)
      · exact Or.inl ⟨hxA, hyB⟩
    · rcases hymem with hyA | hyB
      · exact Or.inr ⟨hxB, hyA⟩
      · exact False.elim (hB hxB hyB (fun h => hxy.ne (Subtype.ext h)) hxy)

/-- Source-name alias for the average vertex eccentricity. -/
noncomputable def averageEccentricity [Fintype alpha] [Nonempty alpha]
    (G : SimpleGraph alpha) : ℝ :=
  (∑ v : alpha, ((G.eccent v).toNat : ℝ)) / (Fintype.card alpha : ℝ)

lemma eccent_toNat_le_diam [Fintype alpha] [Nonempty alpha]
    {G : SimpleGraph alpha} (hconn : G.Connected) (v : alpha) :
    (G.eccent v).toNat ≤ G.diam := by
  exact ENat.toNat_le_toNat SimpleGraph.eccent_le_ediam
    (SimpleGraph.connected_iff_ediam_ne_top.mp hconn)

lemma averageEccentricity_le_diam [Fintype alpha] [Nonempty alpha]
    {G : SimpleGraph alpha} (hconn : G.Connected) :
    averageEccentricity G ≤ (G.diam : ℝ) := by
  classical
  unfold averageEccentricity
  have hsum :
      (∑ v : alpha, ((G.eccent v).toNat : ℝ))
        ≤ ∑ _v : alpha, (G.diam : ℝ) := by
    exact Finset.sum_le_sum fun v _hv => by
      exact_mod_cast eccent_toNat_le_diam (G := G) hconn v
  have hcard_pos : 0 < (Fintype.card alpha : ℝ) := by
    exact_mod_cast Fintype.card_pos
  rw [Finset.sum_const, Finset.card_univ, nsmul_eq_mul] at hsum
  rw [div_le_iff₀ hcard_pos]
  simpa [mul_comm] using hsum

/-- In a finite connected graph there is a geodesic walk whose length realizes
the diameter. -/
theorem exists_diameter_walk_with_dist
    [Fintype alpha] [Nonempty alpha] (G : SimpleGraph alpha) (h : G.Connected) :
    ∃ u v : alpha, ∃ p : G.Walk u v,
      p.IsPath ∧ p.length = G.dist u v ∧ p.length = G.diam := by
  classical
  obtain ⟨u, v, huv⟩ := G.exists_dist_eq_diam
  obtain ⟨p, hp_path, hp_dist⟩ := (h u v).exists_path_of_dist
  exact ⟨u, v, p, hp_path, hp_dist, by rw [hp_dist, huv]⟩

/-- The segment of a walk from index `i` to index `j` gives a route of length
`j - i`, hence the graph distance between those indexed vertices is at most
`j - i`. -/
theorem dist_getVert_getVert_le_index_sub
    {G : SimpleGraph alpha} {u v : alpha} (p : G.Walk u v) {i j : ℕ}
    (hi : i ≤ j) (hj : j ≤ p.length) :
    G.dist (p.getVert i) (p.getVert j) ≤ j - i := by
  let q : G.Walk (p.getVert i) (p.getVert j) :=
    ((p.drop i).take (j - i)).copy rfl (by
      rw [SimpleGraph.Walk.drop_getVert]
      have hji : j - i ≤ p.length - i := Nat.sub_le_sub_right hj i
      rw [add_tsub_cancel_of_le hi])
  have hdist := SimpleGraph.dist_le q
  have hlen : q.length = j - i := by
    simp [q, SimpleGraph.Walk.take_length, SimpleGraph.Walk.drop_length,
      Nat.min_eq_left (Nat.sub_le_sub_right hj i)]
  simpa [hlen] using hdist

/-- Along a walk whose length realizes the endpoint distance, the distance
between two ordered indexed vertices is exactly the difference of the indices. -/
theorem geodesic_getVert_dist_eq_index_sub
    {G : SimpleGraph alpha} {u w : alpha} (p : G.Walk u w)
    (hp : p.length = G.dist u w) {i j : ℕ}
    (hi : i ≤ j) (hj : j ≤ p.length) :
    G.dist (p.getVert i) (p.getVert j) = j - i := by
  have hupper := dist_getVert_getVert_le_index_sub (G := G) p hi hj
  refine le_antisymm hupper ?_
  have hi_len : i ≤ p.length := le_trans hi hj
  let q : G.Walk (p.getVert i) (p.getVert j) :=
    ((p.drop i).take (j - i)).copy rfl (by
      rw [SimpleGraph.Walk.drop_getVert]
      have hji : j - i ≤ p.length - i := Nat.sub_le_sub_right hj i
      rw [add_tsub_cancel_of_le hi])
  obtain ⟨s, hs_len⟩ := q.reachable.exists_walk_length_eq_dist
  let r : G.Walk u w := ((p.take i).append s).append (p.drop j)
  have hdist_le : p.length ≤ r.length := by
    simpa [hp] using SimpleGraph.dist_le r
  have hr_len :
      r.length = i + G.dist (p.getVert i) (p.getVert j) + (p.length - j) := by
    simp [r, hs_len, SimpleGraph.Walk.take_length, SimpleGraph.Walk.drop_length,
      Nat.min_eq_left hi_len]
  rw [hr_len] at hdist_le
  omega

/-- On a geodesic walk, any graph edge between two ordered indexed vertices
can only connect consecutive indices. -/
theorem geodesic_getVert_adj_index_sub_eq_one
    {G : SimpleGraph alpha} {u w : alpha} (p : G.Walk u w)
    (hp : p.length = G.dist u w) {i j : ℕ}
    (hij : i < j) (hj : j ≤ p.length)
    (hadj : G.Adj (p.getVert i) (p.getVert j)) :
    j - i = 1 := by
  have hdist_eq :
      G.dist (p.getVert i) (p.getVert j) = j - i :=
    geodesic_getVert_dist_eq_index_sub (G := G) p hp (Nat.le_of_lt hij) hj
  have hdist_le_one :
      G.dist (p.getVert i) (p.getVert j) ≤ 1 := by
    simpa using SimpleGraph.dist_le hadj.toWalk
  have hpos : 0 < j - i := Nat.sub_pos_of_lt hij
  omega

private lemma nat_mod_two_ne_succ (n : ℕ) : n % 2 ≠ (n + 1) % 2 := by
  intro h
  by_cases hn : Even n
  · have hn0 : n % 2 = 0 := Nat.even_iff.mp hn
    have hs0 : (n + 1) % 2 = 0 := by
      simpa [hn0] using h.symm
    have hsEven : Even (n + 1) := Nat.even_iff.mpr hs0
    exact (Nat.even_add_one.mp hsEven) hn
  · have hsEven : Even (n + 1) := Nat.even_add_one.mpr hn
    have hs0 : (n + 1) % 2 = 0 := Nat.even_iff.mp hsEven
    have hn0 : n % 2 = 0 := by
      simpa [hs0] using h
    exact hn (Nat.even_iff.mpr hn0)

private lemma nat_mod_two_ne_of_sub_eq_one {i j : ℕ}
    (hij : i < j) (hsub : j - i = 1) : i % 2 ≠ j % 2 := by
  have hji : j = i + 1 := by
    simpa [Nat.add_comm] using
      (Nat.sub_eq_iff_eq_add (Nat.le_of_lt hij)).mp hsub
  simpa [hji] using nat_mod_two_ne_succ i

private lemma geodesic_getVert_not_adj_of_same_parity
    {G : SimpleGraph alpha} {u v : alpha} (p : G.Walk u v)
    (hpDist : p.length = G.dist u v)
    {i j : ℕ}
    (hi : i ≤ p.length) (hj : j ≤ p.length)
    (hpar : i % 2 = j % 2)
    (hij_ne : i ≠ j) :
    ¬ G.Adj (p.getVert i) (p.getVert j) := by
  intro hadj
  rcases Nat.lt_or_gt_of_ne hij_ne with hij | hji
  · have hdist_eq : G.dist (p.getVert i) (p.getVert j) = j - i :=
      geodesic_getVert_dist_eq_index_sub (G := G) p hpDist (Nat.le_of_lt hij) hj
    have hdist_le_one : G.dist (p.getVert i) (p.getVert j) ≤ 1 := by
      simpa using SimpleGraph.dist_le hadj.toWalk
    have hsub_le : j - i ≤ 1 := by
      simpa [hdist_eq] using hdist_le_one
    have hsub_ge : 1 ≤ j - i := Nat.succ_le_iff.mpr (Nat.sub_pos_of_lt hij)
    have hsub : j - i = 1 := le_antisymm hsub_le hsub_ge
    exact nat_mod_two_ne_of_sub_eq_one hij hsub hpar
  · have hdist_eq : G.dist (p.getVert j) (p.getVert i) = i - j :=
      geodesic_getVert_dist_eq_index_sub (G := G) p hpDist (Nat.le_of_lt hji) hi
    have hdist_le_one : G.dist (p.getVert j) (p.getVert i) ≤ 1 := by
      simpa using SimpleGraph.dist_le hadj.symm.toWalk
    have hsub_le : i - j ≤ 1 := by
      simpa [hdist_eq] using hdist_le_one
    have hsub_ge : 1 ≤ i - j := Nat.succ_le_iff.mpr (Nat.sub_pos_of_lt hji)
    have hsub : i - j = 1 := le_antisymm hsub_le hsub_ge
    exact nat_mod_two_ne_of_sub_eq_one hji hsub hpar.symm

private lemma geodesic_path_parity_side_independent
    [Fintype alpha] [DecidableEq alpha]
    {G : SimpleGraph alpha} {u v : alpha} (p : G.Walk u v)
    (hpDist : p.length = G.dist u v) (r : ℕ) :
    G.IsIndepSet
      (((Finset.range (p.length + 1)).filter fun i => i % 2 = r).image p.getVert :
        Finset alpha) := by
  intro x hx y hy hxy_ne hxy
  change x ∈ (((Finset.range (p.length + 1)).filter fun i => i % 2 = r).image
    p.getVert : Finset alpha) at hx
  change y ∈ (((Finset.range (p.length + 1)).filter fun i => i % 2 = r).image
    p.getVert : Finset alpha) at hy
  rw [Finset.mem_image] at hx hy
  rcases hx with ⟨i, hi, rfl⟩
  rcases hy with ⟨j, hj, rfl⟩
  rw [Finset.mem_filter, Finset.mem_range] at hi hj
  rcases hi with ⟨hiRange, hiParity⟩
  rcases hj with ⟨hjRange, hjParity⟩
  have hi : i ≤ p.length := by omega
  have hj : j ≤ p.length := by omega
  have hij_ne : i ≠ j := by
    intro hij
    exact hxy_ne (by subst hij; rfl)
  have hpar : i % 2 = j % 2 := hiParity.trans hjParity.symm
  exact geodesic_getVert_not_adj_of_same_parity
    (G := G) p hpDist hi hj hpar hij_ne hxy

private lemma geodesic_path_parity_sides_disjoint
    [Fintype alpha] [DecidableEq alpha]
    {G : SimpleGraph alpha} {u v : alpha} (p : G.Walk u v)
    (hpPath : p.IsPath) :
    Disjoint
      (((Finset.range (p.length + 1)).filter fun i => i % 2 = 0).image p.getVert :
        Finset alpha)
      (((Finset.range (p.length + 1)).filter fun i => i % 2 = 1).image p.getVert :
        Finset alpha) := by
  rw [Finset.disjoint_left]
  intro x hx hy
  rw [Finset.mem_image] at hx hy
  rcases hx with ⟨i, hi, hix⟩
  rcases hy with ⟨j, hj, hjx⟩
  rw [Finset.mem_filter, Finset.mem_range] at hi hj
  rcases hi with ⟨hiRange, hiParity⟩
  rcases hj with ⟨hjRange, hjParity⟩
  have hi : i ≤ p.length := by omega
  have hj : j ≤ p.length := by omega
  have hij : i = j :=
    hpPath.getVert_injOn (by simpa using hi) (by simpa using hj) (hix.trans hjx.symm)
  omega

private lemma geodesic_path_parity_sides_union
    [Fintype alpha] [DecidableEq alpha]
    {G : SimpleGraph alpha} {u v : alpha} (p : G.Walk u v) :
    ((((Finset.range (p.length + 1)).filter fun i => i % 2 = 0).image p.getVert :
        Finset alpha) ∪
      (((Finset.range (p.length + 1)).filter fun i => i % 2 = 1).image p.getVert :
        Finset alpha))
      = (Finset.range (p.length + 1)).image p.getVert := by
  ext x
  constructor
  · intro hx
    rw [Finset.mem_union] at hx
    rcases hx with hx | hx
    · rw [Finset.mem_image] at hx ⊢
      rcases hx with ⟨i, hi, hix⟩
      exact ⟨i, (Finset.mem_filter.mp hi).1, hix⟩
    · rw [Finset.mem_image] at hx ⊢
      rcases hx with ⟨i, hi, hix⟩
      exact ⟨i, (Finset.mem_filter.mp hi).1, hix⟩
  · intro hx
    rw [Finset.mem_image] at hx
    rcases hx with ⟨i, hiRange, hix⟩
    rw [Finset.mem_union]
    have hcases := Nat.mod_two_eq_zero_or_one i
    rcases hcases with h0 | h1
    · left
      rw [Finset.mem_image]
      exact ⟨i, Finset.mem_filter.mpr ⟨hiRange, h0⟩, hix⟩
    · right
      rw [Finset.mem_image]
      exact ⟨i, Finset.mem_filter.mpr ⟨hiRange, h1⟩, hix⟩

private lemma geodesic_path_vertex_set_isBipartite
    [Fintype alpha] [DecidableEq alpha]
    {G : SimpleGraph alpha} {u v : alpha} (p : G.Walk u v)
    (hpPath : p.IsPath)
    (hpDist : p.length = G.dist u v) :
    (G.induce (((Finset.range (p.length + 1)).image p.getVert : Finset alpha) : Set alpha)).IsBipartite := by
  classical
  let A : Finset alpha :=
    ((Finset.range (p.length + 1)).filter fun i => i % 2 = 0).image p.getVert
  let B : Finset alpha :=
    ((Finset.range (p.length + 1)).filter fun i => i % 2 = 1).image p.getVert
  have hA : G.IsIndepSet (A : Set alpha) := by
    dsimp [A]
    exact geodesic_path_parity_side_independent (G := G) p hpDist 0
  have hB : G.IsIndepSet (B : Set alpha) := by
    dsimp [B]
    exact geodesic_path_parity_side_independent (G := G) p hpDist 1
  have hdisj : Disjoint A B := by
    dsimp [A, B]
    exact geodesic_path_parity_sides_disjoint (G := G) p hpPath
  have hBip : (G.induce ((A ∪ B : Finset alpha) : Set alpha)).IsBipartite :=
    SimpleGraph.induce_union_indep_isBipartite (G := G) (A := A) (B := B) hA hB hdisj
  have hUnion :
      A ∪ B = (Finset.range (p.length + 1)).image p.getVert := by
    dsimp [A, B]
    exact geodesic_path_parity_sides_union (G := G) p
  have hUnionSet :
      ((A ∪ B : Finset alpha) : Set alpha) =
        (((Finset.range (p.length + 1)).image p.getVert : Finset alpha) : Set alpha) :=
    congrArg (fun s : Finset alpha => (s : Set alpha)) hUnion
  rw [← hUnionSet]
  exact hBip

lemma diam_add_one_le_b [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    {G : SimpleGraph alpha} (hconn : G.Connected) :
    G.diam + 1 ≤ b G := by
  classical
  rcases exists_diameter_walk_with_dist (G := G) hconn with
    ⟨u, v, p, hpPath, hpDist, hpDiam⟩
  let s : Finset alpha := (Finset.range (p.length + 1)).image p.getVert
  have hsBip : (G.induce (s : Set alpha)).IsBipartite := by
    dsimp [s]
    exact geodesic_path_vertex_set_isBipartite (G := G) p hpPath hpDist
  have hsCard : s.card = p.length + 1 := by
    dsimp [s]
    have hinj : Set.InjOn p.getVert (Finset.range (p.length + 1)) := by
      intro i hi j hj hij
      have hi' : i ≤ p.length := by
        exact Nat.lt_succ_iff.mp (by simpa using hi)
      have hj' : j ≤ p.length := by
        exact Nat.lt_succ_iff.mp (by simpa using hj)
      exact hpPath.getVert_injOn (by simpa using hi') (by simpa using hj') hij
    rw [Finset.card_image_of_injOn hinj]
    simp
  have hsLargest : s.card ≤ b G :=
    SimpleGraph.card_le_largestInducedBipartiteSubgraphSize_of_induce_isBipartite
      (G := G) (s := s) hsBip
  omega

lemma source_bound_forces_b_eq_diam_add_one_or_two
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : ((b G : Nat) : Real) <= 2 + averageEccentricity G) :
    b G = G.diam + 1 \/ b G = G.diam + 2 := by
  have hlow : G.diam + 1 ≤ b G := diam_add_one_le_b (G := G) hconn
  have hupperR : ((b G : Nat) : Real) ≤ ((G.diam + 2 : Nat) : Real) := by
    calc
      ((b G : Nat) : Real) ≤ 2 + averageEccentricity G := hb
      _ ≤ 2 + (G.diam : Real) :=
        by
          simpa [add_comm] using
            add_le_add_left (averageEccentricity_le_diam (G := G) hconn) 2
      _ = ((G.diam + 2 : Nat) : Real) := by
        simp [Nat.cast_add, add_comm]
  have hupper : b G ≤ G.diam + 2 := by
    exact Nat.cast_le.mp hupperR
  rcases Nat.eq_or_lt_of_le hlow with hEq | hLt
  · exact Or.inl hEq.symm
  · right
    have hge : G.diam + 2 ≤ b G := by
      have hsucc : (G.diam + 1) + 1 ≤ b G := Nat.succ_le_of_lt hLt
      simpa [Nat.add_assoc] using hsucc
    exact le_antisymm hupper hge

lemma source_bound_forces_averageEccentricity_eq_diam_of_b_eq_diam_add_two
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : ((b G : Nat) : Real) <= 2 + averageEccentricity G)
    (hb2 : b G = G.diam + 2) :
    averageEccentricity G = (G.diam : Real) := by
  apply le_antisymm (averageEccentricity_le_diam (G := G) hconn)
  have hsource :
      ((G.diam + 2 : Nat) : Real) ≤ 2 + averageEccentricity G := by
    simpa [hb2] using hb
  have hsource' :
      (G.diam : Real) + 2 ≤ averageEccentricity G + 2 := by
    simpa [Nat.cast_add, add_comm, add_left_comm, add_assoc] using hsource
  exact (add_le_add_iff_right (2 : Real)).mp hsource'

private lemma averageEccentricity_eq_diam_forces_all_eccent_toNat_eq_diam
    [Fintype alpha] [Nonempty alpha]
    {G : SimpleGraph alpha}
    (hconn : G.Connected)
    (havg : averageEccentricity G = (G.diam : Real)) :
    ∀ v : alpha, (G.eccent v).toNat = G.diam := by
  classical
  have hcard_pos : 0 < (Fintype.card alpha : Real) := by
    exact_mod_cast Fintype.card_pos
  have hsum_eq :
      (∑ v : alpha, ((G.eccent v).toNat : Real)) =
        (Fintype.card alpha : Real) * (G.diam : Real) := by
    have hm :=
      congrArg (fun x : Real => x * (Fintype.card alpha : Real)) havg
    unfold averageEccentricity at hm
    change
      ((∑ v : alpha, ((G.eccent v).toNat : Real)) / (Fintype.card alpha : Real)) *
          (Fintype.card alpha : Real) =
        (G.diam : Real) * (Fintype.card alpha : Real) at hm
    rw [div_mul_cancel₀ _ hcard_pos.ne'] at hm
    simpa [mul_comm] using hm
  have hdefsum :
      (∑ v : alpha, ((G.diam : Real) - ((G.eccent v).toNat : Real))) = 0 := by
    rw [Finset.sum_sub_distrib, Finset.sum_const, Finset.card_univ, nsmul_eq_mul]
    rw [hsum_eq, sub_self]
  have hnonneg :
      ∀ v ∈ (Finset.univ : Finset alpha),
        0 ≤ ((G.diam : Real) - ((G.eccent v).toNat : Real)) := by
    intro v _hv
    exact sub_nonneg.mpr (by
      exact_mod_cast eccent_toNat_le_diam (G := G) hconn v)
  have hzero_all :
      ∀ v ∈ (Finset.univ : Finset alpha),
        ((G.diam : Real) - ((G.eccent v).toNat : Real)) = 0 :=
    (Finset.sum_eq_zero_iff_of_nonneg hnonneg).mp (by simpa using hdefsum)
  intro v
  have hvzero :
      ((G.diam : Real) - ((G.eccent v).toNat : Real)) = 0 :=
    hzero_all v (Finset.mem_univ v)
  have hcast : ((G.eccent v).toNat : Real) = (G.diam : Real) := by
    exact (sub_eq_zero.mp hvzero).symm
  exact_mod_cast hcast

lemma source_bound_forces_all_eccent_eq_diam_of_b_eq_diam_add_two
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : ((b G : Nat) : Real) <= 2 + averageEccentricity G)
    (hb2 : b G = G.diam + 2) :
    forall v : alpha, (G.eccent v).toNat = G.diam := by
  exact averageEccentricity_eq_diam_forces_all_eccent_toNat_eq_diam
    (G := G) hconn
    (source_bound_forces_averageEccentricity_eq_diam_of_b_eq_diam_add_two
      (G := G) (hconn := hconn) (hb := hb) (hb2 := hb2))

end SimpleGraph

#exit

namespace Wowii198aLeftmost20260609

open Classical

set_option linter.unusedSectionVars false
set_option linter.unnecessarySimpa false

variable {alpha : Type*}

private lemma exists_walk_of_chain_cons
    (G : SimpleGraph alpha)
    (a : alpha)
    (tail : List alpha)
    (hchain : List.IsChain G.Adj (a :: tail)) :
    ∃ b : alpha, ∃ p : G.Walk a b,
      p.support = a :: tail := by
  cases tail with
  | nil =>
      exact ⟨a, Walk.nil, by simp⟩
  | cons b rest =>
      cases hchain with
      | cons_cons hab htail =>
      rcases exists_walk_of_chain_cons (G := G) b rest htail with ⟨c, p, hp⟩
      refine ⟨c, Walk.cons hab p, ?_⟩
      simpa [hp]

lemma exists_walk_of_nonempty_chain_with_support
    (G : SimpleGraph alpha)
    (order : List alpha)
    (hne : order ≠ [])
    (hchain : List.IsChain G.Adj order) :
    ∃ a b : alpha, ∃ p : G.Walk a b,
      p.support = order := by
  cases order with
  | nil => exact False.elim (hne rfl)
  | cons a tail =>
      rcases exists_walk_of_chain_cons (G := G) a tail hchain with ⟨b, p, hp⟩
      exact ⟨a, b, p, hp⟩

lemma exists_hamiltonian_walk_of_universal_nodup_chain
    (G : SimpleGraph alpha)
    (order : List alpha)
    (hne : order ≠ [])
    (hchain : List.IsChain G.Adj order)
    (hN : order.Nodup)
    (hcover : ∀ v : alpha, v ∈ order) :
    ∃ a b : alpha, ∃ p : G.Walk a b, p.IsHamiltonian := by
  rcases exists_walk_of_nonempty_chain_with_support
      (G := G) (order := order) hne hchain with
    ⟨a, b, p, hp_support⟩
  refine ⟨a, b, p, ?_⟩
  have hpN : p.support.Nodup := by
    simpa [hp_support] using hN
  have hp_mem : ∀ v : alpha, v ∈ p.support := by
    intro v
    rw [hp_support]
    exact hcover v
  exact (Walk.IsPath.mk' hpN).isHamiltonian_of_mem hp_mem

/-- The left endpoint of the edge indexed by `i` on a path with `G.diam + 1`
vertices. -/
def edgeLeft (G : SimpleGraph alpha) (i : Fin G.diam) : Fin (G.diam + 1) :=
  ⟨i.val, by omega⟩

/-- The right endpoint of the edge indexed by `i` on a path with `G.diam + 1`
vertices. -/
def edgeRight (G : SimpleGraph alpha) (i : Fin G.diam) : Fin (G.diam + 1) :=
  ⟨i.val + 1, by omega⟩

/-- Local certificate data for a diametral geodesic path indexed from `0` to
`G.diam`. The `dist_eq` field packages the standard shortcut-exclusion fact for
subsegments of a geodesic. -/
structure IsDiametralGeodesic (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) → alpha) : Prop where
  endpoints_dist :
    G.dist (P ⟨0, by omega⟩) (P ⟨G.diam, by omega⟩) = G.diam
  injective : Function.Injective P
  adj_succ : ∀ i : Fin G.diam, G.Adj (P (edgeLeft G i)) (P (edgeRight G i))
  dist_eq : ∀ a b : Fin (G.diam + 1),
    G.dist (P a) (P b) =
      if a.val ≤ b.val then b.val - a.val else a.val - b.val

/-- `i` is the first consecutive path edge whose two endpoints are both
adjacent to `z`. -/
structure LeftmostEligibleEdge (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) → alpha) (z : alpha) (i : Fin G.diam) : Prop where
  adj_left : G.Adj z (P (edgeLeft G i))
  adj_right : G.Adj z (P (edgeRight G i))
  not_before : ∀ k : Fin G.diam, k.val < i.val →
    ¬ (G.Adj z (P (edgeLeft G k)) ∧ G.Adj z (P (edgeRight G k)))

private lemma three_le_succ_sub_of_add_two_le {a b : Nat} (h : b + 2 ≤ a) :
    3 ≤ a + 1 - b := by
  have hsucc : b + 2 + 1 ≤ a + 1 := Nat.succ_le_succ h
  exact Nat.le_sub_of_add_le
    (by simpa [Nat.add_assoc, Nat.add_comm, Nat.add_left_comm] using hsucc)

lemma dist_path_vertex_to_right_edge_le_two
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) → alpha)
    (z : alpha) (i : Fin G.diam) (j : Fin (G.diam + 1))
    (hzi : LeftmostEligibleEdge G P z i)
    (hzj : G.Adj z (P j)) :
    G.dist (P j) (P (edgeRight G i)) ≤ 2 := by
  let p : G.Walk (P j) (P (edgeRight G i)) :=
    Walk.cons hzj.symm (Walk.cons hzi.adj_right Walk.nil)
  have hdist := SimpleGraph.dist_le p
  simpa [p] using hdist

lemma dist_left_edge_to_path_vertex_le_two
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) → alpha)
    (z : alpha) (i : Fin G.diam) (j : Fin (G.diam + 1))
    (hzi : LeftmostEligibleEdge G P z i)
    (hzj : G.Adj z (P j)) :
    G.dist (P (edgeLeft G i)) (P j) ≤ 2 := by
  let p : G.Walk (P (edgeLeft G i)) (P j) :=
    Walk.cons hzi.adj_left.symm (Walk.cons hzj Walk.nil)
  have hdist := SimpleGraph.dist_le p
  simpa [p] using hdist

lemma not_path_neighbor_two_or_more_left_of_leftmost
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) → alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha) (i : Fin G.diam)
    (hzi : LeftmostEligibleEdge G P z i)
    (j : Fin (G.diam + 1))
    (hzj : G.Adj z (P j))
    (hfar : j.val + 2 ≤ i.val) : False := by
  have hle_two :
      G.dist (P j) (P (edgeRight G i)) ≤ 2 :=
    dist_path_vertex_to_right_edge_le_two (G := G) hconn P z i j hzi hzj
  have hdist :
      G.dist (P j) (P (edgeRight G i)) = i.val + 1 - j.val := by
    have hji : j.val ≤ (edgeRight G i).val := by
      have hj_le_i : j.val ≤ i.val :=
        Nat.le_trans (Nat.le_add_right j.val 2) hfar
      simpa [edgeRight] using Nat.le_trans hj_le_i (Nat.le_succ i.val)
    have hraw := hP.dist_eq j (edgeRight G i)
    rw [if_pos hji] at hraw
    simpa [edgeRight] using hraw
  have hdist_ge_three : 3 ≤ G.dist (P j) (P (edgeRight G i)) := by
    rw [hdist]
    exact three_le_succ_sub_of_add_two_le hfar
  have hthree_le_two : 3 ≤ 2 := Nat.le_trans hdist_ge_three hle_two
  nomatch hthree_le_two

lemma not_path_neighbor_three_or_more_right_of_leftmost
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) → alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha) (i : Fin G.diam)
    (hzi : LeftmostEligibleEdge G P z i)
    (j : Fin (G.diam + 1))
    (hzj : G.Adj z (P j))
    (hfar : i.val + 3 ≤ j.val) : False := by
  have hle_two :
      G.dist (P (edgeLeft G i)) (P j) ≤ 2 :=
    dist_left_edge_to_path_vertex_le_two (G := G) hconn P z i j hzi hzj
  have hdist :
      G.dist (P (edgeLeft G i)) (P j) = j.val - i.val := by
    have hij : (edgeLeft G i).val ≤ j.val := by
      simp [edgeLeft]
      omega
    have hraw := hP.dist_eq (edgeLeft G i) j
    rw [if_pos hij] at hraw
    simpa [edgeLeft] using hraw
  have hgt : 2 < G.dist (P (edgeLeft G i)) (P j) := by
    rw [hdist]
    omega
  omega

lemma not_immediate_left_neighbor_of_leftmost
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) → alpha)
    (z : alpha) (i : Fin G.diam)
    (hzi : LeftmostEligibleEdge G P z i)
    (j : Fin (G.diam + 1))
    (hzj : G.Adj z (P j))
    (hj : j.val + 1 = i.val) : False := by
  let k : Fin G.diam := ⟨j.val, by omega⟩
  have hklt : k.val < i.val := by
    simp [k]
    omega
  have hk_left : edgeLeft G k = j := by
    ext
    simp [edgeLeft, k]
  have hk_right : edgeRight G k = edgeLeft G i := by
    ext
    simp [edgeRight, edgeLeft, k]
    omega
  exact hzi.not_before k hklt ⟨by simpa [hk_left], by simpa [hk_right] using hzi.adj_left⟩

lemma path_neighbors_subset_of_leftmostEligibleEdge
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hzP : z ∉ Set.range P)
    (i : Fin G.diam)
    (hzi : LeftmostEligibleEdge G P z i)
    (j : Fin (G.diam + 1))
    (hzj : G.Adj z (P j))
    (hdel : j.val ≠ i.val + 1) :
    j.val = i.val ∨ j.val = i.val + 2 := by
  have _ : z ∉ Set.range P := hzP
  have hge : i.val ≤ j.val := by
    by_contra hnot
    have hlt : j.val < i.val := Nat.lt_of_not_ge hnot
    by_cases hfar : j.val + 2 ≤ i.val
    · exact (not_path_neighbor_two_or_more_left_of_leftmost
        (G := G) hconn P hP z i hzi j hzj hfar).elim
    · have hj : j.val + 1 = i.val := by omega
      exact (not_immediate_left_neighbor_of_leftmost
        (G := G) P z i hzi j hzj hj).elim
  have hle : j.val ≤ i.val + 2 := by
    by_contra hnot
    have hfar : i.val + 3 ≤ j.val := by omega
    exact (not_path_neighbor_three_or_more_right_of_leftmost
      (G := G) hconn P hP z i hzi j hzj hfar).elim
  have hcases : j.val = i.val ∨ j.val = i.val + 1 ∨ j.val = i.val + 2 := by
    omega
  rcases hcases with h | h | h
  · exact Or.inl h
  · exact False.elim (hdel h)
  · exact Or.inr h

lemma not_adj_path_vertices_same_parity
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (a b : Fin (G.diam + 1))
    (hpar : a.val % 2 = b.val % 2)
    (hne : a.val ≠ b.val) :
    ¬ G.Adj (P a) (P b) := by
  intro hadj
  have hle_one : G.dist (P a) (P b) ≤ 1 := by
    simpa using SimpleGraph.dist_le hadj.toWalk
  have hdist := hP.dist_eq a b
  have hge_two : 2 ≤ G.dist (P a) (P b) := by
    rw [hdist]
    by_cases hab : a.val ≤ b.val
    · rw [if_pos hab]
      omega
    · rw [if_neg hab]
      omega
  omega

lemma not_adj_leftmost_to_opposite_erased_path_vertex
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hzP : z ∉ Set.range P)
    (i : Fin G.diam)
    (hzi : LeftmostEligibleEdge G P z i)
    (j : Fin (G.diam + 1))
    (hjpar : j.val % 2 ≠ i.val % 2)
    (hjdel : P j ≠ P (edgeRight G i)) :
    ¬ G.Adj z (P j) := by
  intro hzj
  have hdel : j.val ≠ i.val + 1 := by
    intro hj
    apply hjdel
    apply congrArg P
    ext
    simp [edgeRight]
    omega
  have hcases :=
    path_neighbors_subset_of_leftmostEligibleEdge
      (G := G) hconn P hP z hzP i hzi j hzj hdel
  omega

noncomputable def leftmostSameParityPathSide
    (G : SimpleGraph alpha) [Fintype alpha]
    (P : Fin (G.diam + 1) -> alpha) (i : Fin G.diam) : Finset alpha :=
  (Finset.univ.filter fun j : Fin (G.diam + 1) => j.val % 2 = i.val % 2).image P

noncomputable def leftmostOppositePathSideErased
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha]
    (P : Fin (G.diam + 1) -> alpha) (i : Fin G.diam) : Finset alpha :=
  ((Finset.univ.filter fun j : Fin (G.diam + 1) => j.val % 2 ≠ i.val % 2).image P).erase
    (P (edgeRight G i))

noncomputable def leftmostPairWitness
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha]
    (P : Fin (G.diam + 1) -> alpha) (z w : alpha) (i : Fin G.diam) : Finset alpha :=
  ((Finset.univ.image P).erase (P (edgeRight G i))) ∪ ({z, w} : Finset alpha)

lemma leftmost_same_parity_path_side_independent
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (i : Fin G.diam) :
    G.IsIndepSet ((leftmostSameParityPathSide G P i : Finset alpha) : Set alpha) := by
  intro x hx y hy hxy_ne hxy
  simp only [leftmostSameParityPathSide, Finset.mem_coe, Finset.mem_image,
    Finset.mem_filter, Finset.mem_univ, true_and] at hx hy
  rcases hx with ⟨a, ha, rfl⟩
  rcases hy with ⟨b, hb, rfl⟩
  have hab_ne : a.val ≠ b.val := by
    intro hv
    apply hxy_ne
    exact congrArg P (Fin.ext hv)
  exact (not_adj_path_vertices_same_parity (G := G) P hP a b (by omega) hab_ne) hxy

lemma leftmost_opposite_path_side_erased_independent
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (i : Fin G.diam) :
    G.IsIndepSet ((leftmostOppositePathSideErased G P i : Finset alpha) : Set alpha) := by
  intro x hx y hy hxy_ne hxy
  simp only [leftmostOppositePathSideErased, Finset.mem_coe, Finset.mem_erase,
    Finset.mem_image, Finset.mem_filter, Finset.mem_univ, true_and] at hx hy
  rcases hx with ⟨_hxdel, a, ha, rfl⟩
  rcases hy with ⟨_hydel, b, hb, rfl⟩
  have hab_ne : a.val ≠ b.val := by
    intro hv
    apply hxy_ne
    exact congrArg P (Fin.ext hv)
  have hpar : a.val % 2 = b.val % 2 := by
    have hi_cases := Nat.mod_two_eq_zero_or_one i.val
    have ha_cases := Nat.mod_two_eq_zero_or_one a.val
    have hb_cases := Nat.mod_two_eq_zero_or_one b.val
    rcases hi_cases with hi0 | hi1
    · rcases ha_cases with ha0 | ha1
      · exact False.elim (ha (by rw [ha0, hi0]))
      · rcases hb_cases with hb0 | hb1
        · exact False.elim (hb (by rw [hb0, hi0]))
        · rw [ha1, hb1]
    · rcases ha_cases with ha0 | ha1
      · rcases hb_cases with hb0 | hb1
        · rw [ha0, hb0]
        · exact False.elim (hb (by rw [hb1, hi1]))
      · exact False.elim (ha (by rw [ha1, hi1]))
  exact (not_adj_path_vertices_same_parity (G := G) P hP a b hpar hab_ne) hxy

lemma leftmost_opposite_side_with_pair_independent
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z w : alpha)
    (hzP : z ∉ Set.range P)
    (hwP : w ∉ Set.range P)
    (i : Fin G.diam)
    (hzi : LeftmostEligibleEdge G P z i)
    (hwi : LeftmostEligibleEdge G P w i)
    (hzw_nonadj : ¬ G.Adj z w) :
    G.IsIndepSet
      (((leftmostOppositePathSideErased G P i : Finset alpha) ∪ ({z, w} : Finset alpha)) :
        Set alpha) := by
  intro x hx y hy hxy_ne hxy
  simp only [Set.mem_union, Finset.mem_coe] at hx hy
  rcases hx with hxPath | hxPair
  · rcases hy with hyPath | hyPair
    · exact leftmost_opposite_path_side_erased_independent
        (G := G) P hP i hxPath hyPath hxy_ne hxy
    · rw [Finset.mem_insert, Finset.mem_singleton] at hyPair
      rcases Finset.mem_erase.mp hxPath with ⟨hxdel, hxImage⟩
      rcases Finset.mem_image.mp hxImage with ⟨j, hjFilter, hxj⟩
      have hjpar : j.val % 2 ≠ i.val % 2 := (Finset.mem_filter.mp hjFilter).2
      rcases hyPair with hyz | hyw
      · have hxdel' : P j ≠ P (edgeRight G i) := by
          intro h
          exact hxdel (hxj.symm.trans h)
        have hnot := not_adj_leftmost_to_opposite_erased_path_vertex
          (G := G) hconn P hP z hzP i hzi j hjpar hxdel'
        exact hnot (by simpa [hxj, hyz] using hxy.symm)
      · have hxdel' : P j ≠ P (edgeRight G i) := by
          intro h
          exact hxdel (hxj.symm.trans h)
        have hnot := not_adj_leftmost_to_opposite_erased_path_vertex
          (G := G) hconn P hP w hwP i hwi j hjpar hxdel'
        exact hnot (by simpa [hxj, hyw] using hxy.symm)
  · simp only [Finset.mem_insert, Finset.mem_singleton] at hxPair
    rcases hy with hyPath | hyPair
    · rcases hxPair with hxz | hxw
      · rcases Finset.mem_erase.mp hyPath with ⟨hydel, hyImage⟩
        rcases Finset.mem_image.mp hyImage with ⟨j, hjFilter, hyj⟩
        have hjpar : j.val % 2 ≠ i.val % 2 := (Finset.mem_filter.mp hjFilter).2
        have hydel' : P j ≠ P (edgeRight G i) := by
          intro h
          exact hydel (hyj.symm.trans h)
        have hnot := not_adj_leftmost_to_opposite_erased_path_vertex
          (G := G) hconn P hP z hzP i hzi j hjpar hydel'
        exact hnot (by simpa [hyj, hxz] using hxy)
      · rcases Finset.mem_erase.mp hyPath with ⟨hydel, hyImage⟩
        rcases Finset.mem_image.mp hyImage with ⟨j, hjFilter, hyj⟩
        have hjpar : j.val % 2 ≠ i.val % 2 := (Finset.mem_filter.mp hjFilter).2
        have hydel' : P j ≠ P (edgeRight G i) := by
          intro h
          exact hydel (hyj.symm.trans h)
        have hnot := not_adj_leftmost_to_opposite_erased_path_vertex
          (G := G) hconn P hP w hwP i hwi j hjpar hydel'
        exact hnot (by simpa [hyj, hxw] using hxy)
    · simp only [Finset.mem_insert, Finset.mem_singleton] at hyPair
      rcases hxPair with hxz | hxw <;> rcases hyPair with hyz | hyw
      · exact hxy_ne (hxz.trans hyz.symm)
      · exact hzw_nonadj (by simpa [hxz, hyw] using hxy)
      · exact hzw_nonadj (by simpa [hxw, hyz] using hxy.symm)
      · exact hxy_ne (hxw.trans hyw.symm)

lemma leftmost_partition_disjoint
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z w : alpha)
    (hzP : z ∉ Set.range P)
    (hwP : w ∉ Set.range P)
    (i : Fin G.diam) :
    Disjoint (leftmostSameParityPathSide G P i)
      ((leftmostOppositePathSideErased G P i : Finset alpha) ∪ ({z, w} : Finset alpha)) := by
  rw [Finset.disjoint_left]
  intro x hxA hxB
  simp only [leftmostSameParityPathSide, Finset.mem_image, Finset.mem_filter,
    Finset.mem_univ, true_and] at hxA
  rcases hxA with ⟨a, ha, hax⟩
  rw [Finset.mem_union] at hxB
  rcases hxB with hxPath | hxPair
  · simp only [leftmostOppositePathSideErased, Finset.mem_erase, Finset.mem_image,
      Finset.mem_filter, Finset.mem_univ, true_and] at hxPath
    rcases hxPath with ⟨_hxdel, b, hb, hbx⟩
    have hab : a = b := hP.injective (hax.trans hbx.symm)
    have hcontra : a.val % 2 = b.val % 2 := by rw [hab]
    exact hb (hcontra.symm.trans ha)
  · simp only [Finset.mem_insert, Finset.mem_singleton] at hxPair
    rcases hxPair with hxz | hxw
    · exact hzP ⟨a, hax.trans hxz⟩
    · exact hwP ⟨a, hax.trans hxw⟩

lemma leftmost_partition_union_eq_pair_witness
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z w : alpha)
    (i : Fin G.diam) :
    leftmostSameParityPathSide G P i ∪
        ((leftmostOppositePathSideErased G P i : Finset alpha) ∪ ({z, w} : Finset alpha)) =
      leftmostPairWitness G P z w i := by
  ext x
  simp only [leftmostSameParityPathSide, leftmostOppositePathSideErased, leftmostPairWitness,
    Finset.mem_union, Finset.mem_image, Finset.mem_filter, Finset.mem_univ, true_and,
    Finset.mem_erase, Finset.mem_insert, Finset.mem_singleton]
  constructor
  · rintro (⟨a, ha, hax⟩ | (⟨hxdel, b, hb, hbx⟩ | hxz | hxw))
    · left
      constructor
      · intro hxright
        have ha_right : a = edgeRight G i := hP.injective (hax.trans hxright)
        have : a.val % 2 ≠ i.val % 2 := by
          rw [ha_right]
          simp [edgeRight]
          omega
        exact this ha
      · exact ⟨a, hax⟩
    · exact Or.inl ⟨hxdel, b, hbx⟩
    · exact Or.inr (Or.inl hxz)
    · exact Or.inr (Or.inr hxw)
  · rintro (⟨hxdel, j, hjx⟩ | hxz | hxw)
    · by_cases hjpar : j.val % 2 = i.val % 2
      · exact Or.inl ⟨j, hjpar, hjx⟩
      · exact Or.inr (Or.inl ⟨hxdel, j, hjpar, hjx⟩)
    · exact Or.inr (Or.inr (Or.inl hxz))
    · exact Or.inr (Or.inr (Or.inr hxw))

lemma leftmost_pair_witness_card
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z w : alpha)
    (hzP : z ∉ Set.range P)
    (hwP : w ∉ Set.range P)
    (hzw : z ≠ w)
    (i : Fin G.diam) :
    (leftmostPairWitness G P z w i).card = G.diam + 2 := by
  classical
  let pathSet : Finset alpha := Finset.univ.image P
  have hpath_card : pathSet.card = G.diam + 1 := by
    dsimp [pathSet]
    rw [Finset.card_image_of_injective _ hP.injective]
    simp
  have hright_mem : P (edgeRight G i) ∈ pathSet := by
    dsimp [pathSet]
    exact Finset.mem_image.mpr ⟨edgeRight G i, Finset.mem_univ _, rfl⟩
  have herase_card : (pathSet.erase (P (edgeRight G i))).card = G.diam := by
    rw [Finset.card_erase_of_mem hright_mem, hpath_card]
    omega
  have hdisj : Disjoint (pathSet.erase (P (edgeRight G i))) ({z, w} : Finset alpha) := by
    rw [Finset.disjoint_left]
    intro x hx hp
    simp only [Finset.mem_insert, Finset.mem_singleton] at hp
    rcases hp with rfl | rfl
    · rcases Finset.mem_image.mp (Finset.mem_erase.mp hx).2 with ⟨j, _hj, hj⟩
      exact hzP ⟨j, hj⟩
    · rcases Finset.mem_image.mp (Finset.mem_erase.mp hx).2 with ⟨j, _hj, hj⟩
      exact hwP ⟨j, hj⟩
  have hpair_card : ({z, w} : Finset alpha).card = 2 := by
    simp [hzw]
  dsimp [leftmostPairWitness, pathSet] at *
  rw [Finset.card_union_of_disjoint hdisj, herase_card, hpair_card]

lemma leftmost_same_edge_fiber_pair_adjacent_of_b_eq_diam_add_one
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : b G = G.diam + 1)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z w : alpha)
    (hzP : z ∉ Set.range P)
    (hwP : w ∉ Set.range P)
    (hzw : z ≠ w)
    (i : Fin G.diam)
    (hzi : LeftmostEligibleEdge G P z i)
    (hwi : LeftmostEligibleEdge G P w i) :
    G.Adj z w := by
  by_contra hnonadj
  let A : Finset alpha := leftmostSameParityPathSide G P i
  let B : Finset alpha := leftmostOppositePathSideErased G P i ∪ ({z, w} : Finset alpha)
  have hA : G.IsIndepSet (A : Set alpha) := by
    dsimp [A]
    exact leftmost_same_parity_path_side_independent (G := G) P hP i
  have hB : G.IsIndepSet (B : Set alpha) := by
    have hB' := leftmost_opposite_side_with_pair_independent
      (G := G) hconn P hP z w hzP hwP i hzi hwi hnonadj
    simpa [B, Finset.coe_union] using hB'
  have hdisj : Disjoint A B := by
    dsimp [A, B]
    exact leftmost_partition_disjoint (G := G) P hP z w hzP hwP i
  have hBip : (G.induce ((A ∪ B : Finset alpha) : Set alpha)).IsBipartite :=
    SimpleGraph.induce_union_indep_isBipartite (G := G) (A := A) (B := B) hA hB hdisj
  have hlower : (A ∪ B).card ≤ b G := by
    simpa [b] using
      SimpleGraph.card_le_largestInducedBipartiteSubgraphSize_of_induce_isBipartite
        (G := G) (s := A ∪ B) hBip
  have hcard : (A ∪ B).card = G.diam + 2 := by
    have hunion :
        A ∪ B = leftmostPairWitness G P z w i := by
      dsimp [A, B]
      exact leftmost_partition_union_eq_pair_witness (G := G) P hP z w i
    rw [hunion]
    exact leftmost_pair_witness_card (G := G) P hP z w hzP hwP hzw i
  have hbad : G.diam + 2 ≤ G.diam + 1 := by
    simpa [hcard, hb] using hlower
  have hlt : G.diam + 1 < G.diam + 2 := by
    simpa [Nat.add_assoc] using Nat.lt_succ_self (G.diam + 1)
  exact (Nat.lt_irrefl (G.diam + 2)) (lt_of_le_of_lt hbad hlt)

noncomputable def pathParitySide
    (G : SimpleGraph alpha) [Fintype alpha]
    (P : Fin (G.diam + 1) -> alpha) (p : ℕ) : Finset alpha :=
  (Finset.univ.filter fun j : Fin (G.diam + 1) => j.val % 2 = p).image P

noncomputable def pathNonParitySide
    (G : SimpleGraph alpha) [Fintype alpha]
    (P : Fin (G.diam + 1) -> alpha) (p : ℕ) : Finset alpha :=
  (Finset.univ.filter fun j : Fin (G.diam + 1) => j.val % 2 ≠ p).image P

noncomputable def leftmostSingleWitness
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha]
    (P : Fin (G.diam + 1) -> alpha) (z : alpha) : Finset alpha :=
  (Finset.univ.image P) ∪ ({z} : Finset alpha)

lemma path_parity_side_independent
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (p : ℕ) :
    G.IsIndepSet ((pathParitySide G P p : Finset alpha) : Set alpha) := by
  intro x hx y hy hxy_ne hxy
  simp only [pathParitySide, Finset.mem_coe, Finset.mem_image,
    Finset.mem_filter, Finset.mem_univ, true_and] at hx hy
  rcases hx with ⟨a, ha, rfl⟩
  rcases hy with ⟨b, hb, rfl⟩
  have hab_ne : a.val ≠ b.val := by
    intro hv
    apply hxy_ne
    exact congrArg P (Fin.ext hv)
  have hpar : a.val % 2 = b.val % 2 := by
    rw [ha, hb]
  exact (not_adj_path_vertices_same_parity (G := G) P hP a b hpar hab_ne) hxy

lemma path_nonparity_side_independent
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (p : ℕ) (hp : p < 2) :
    G.IsIndepSet ((pathNonParitySide G P p : Finset alpha) : Set alpha) := by
  intro x hx y hy hxy_ne hxy
  simp only [pathNonParitySide, Finset.mem_coe, Finset.mem_image,
    Finset.mem_filter, Finset.mem_univ, true_and] at hx hy
  rcases hx with ⟨a, ha, rfl⟩
  rcases hy with ⟨b, hb, rfl⟩
  have hab_ne : a.val ≠ b.val := by
    intro hv
    apply hxy_ne
    exact congrArg P (Fin.ext hv)
  have hp_cases : p = 0 ∨ p = 1 := by omega
  have ha_cases := Nat.mod_two_eq_zero_or_one a.val
  have hb_cases := Nat.mod_two_eq_zero_or_one b.val
  have hpar : a.val % 2 = b.val % 2 := by
    rcases hp_cases with rfl | rfl
    · rcases ha_cases with ha0 | ha1
      · exact False.elim (ha ha0)
      · rcases hb_cases with hb0 | hb1
        · exact False.elim (hb hb0)
        · rw [ha1, hb1]
    · rcases ha_cases with ha0 | ha1
      · rcases hb_cases with hb0 | hb1
        · rw [ha0, hb0]
        · exact False.elim (hb hb1)
      · exact False.elim (ha ha1)
  exact (not_adj_path_vertices_same_parity (G := G) P hP a b hpar hab_ne) hxy

lemma path_parity_side_with_vertex_independent
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha) (p : ℕ)
    (hz_no : ∀ j : Fin (G.diam + 1), j.val % 2 = p → ¬ G.Adj z (P j)) :
    G.IsIndepSet (((pathParitySide G P p : Finset alpha) ∪ {z}) : Set alpha) := by
  intro x hx y hy hxy_ne hxy
  simp only [Set.mem_union, Finset.mem_coe] at hx hy
  rcases hx with hxPath | hxz
  · rcases hy with hyPath | hyz
    · exact path_parity_side_independent (G := G) P hP p hxPath hyPath hxy_ne hxy
    · simp only [pathParitySide, Finset.mem_image, Finset.mem_filter,
        Finset.mem_univ, true_and] at hxPath
      rw [Set.mem_singleton_iff] at hyz
      rcases hxPath with ⟨j, hjpar, hxj⟩
      exact (hz_no j hjpar) (by subst y; simpa [hxj] using hxy.symm)
  · rcases hy with hyPath | hyz
    · simp only [pathParitySide, Finset.mem_image, Finset.mem_filter,
        Finset.mem_univ, true_and] at hyPath
      rw [Set.mem_singleton_iff] at hxz
      rcases hyPath with ⟨j, hjpar, hyj⟩
      exact (hz_no j hjpar) (by subst x; simpa [hyj] using hxy)
    · rw [Set.mem_singleton_iff] at hxz hyz
      exact hxy_ne (hxz.trans hyz.symm)

lemma path_parity_with_vertex_disjoint_nonparity
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hzP : z ∉ Set.range P)
    (p : ℕ) :
    Disjoint ((pathParitySide G P p : Finset alpha) ∪ {z}) (pathNonParitySide G P p) := by
  rw [Finset.disjoint_left]
  intro x hxA hxB
  simp only [Finset.mem_union, Finset.mem_singleton] at hxA
  simp only [pathNonParitySide, Finset.mem_image, Finset.mem_filter,
    Finset.mem_univ, true_and] at hxB
  rcases hxB with ⟨b, hb, hbx⟩
  rcases hxA with hxPath | hxz
  · simp only [pathParitySide, Finset.mem_image, Finset.mem_filter,
      Finset.mem_univ, true_and] at hxPath
    rcases hxPath with ⟨a, ha, hax⟩
    have hab : a = b := hP.injective (hax.trans hbx.symm)
    have : b.val % 2 = p := by
      rw [← hab]
      exact ha
    exact hb this
  · exact hzP ⟨b, hbx.trans hxz⟩

lemma path_parity_partition_union_eq_single_witness
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (z : alpha) (p : ℕ) :
    ((pathParitySide G P p : Finset alpha) ∪ {z}) ∪ pathNonParitySide G P p =
      leftmostSingleWitness G P z := by
  ext x
  simp only [pathParitySide, pathNonParitySide, leftmostSingleWitness,
    Finset.mem_union, Finset.mem_image, Finset.mem_filter, Finset.mem_univ,
    true_and, Finset.mem_singleton]
  constructor
  · rintro ((⟨j, _hjpar, hjx⟩ | hxz) | ⟨j, _hjpar, hjx⟩)
    · exact Or.inl ⟨j, hjx⟩
    · exact Or.inr hxz
    · exact Or.inl ⟨j, hjx⟩
  · rintro (⟨j, hjx⟩ | hxz)
    · by_cases hjpar : j.val % 2 = p
      · exact Or.inl (Or.inl ⟨j, hjpar, hjx⟩)
      · exact Or.inr ⟨j, hjpar, hjx⟩
    · exact Or.inl (Or.inr hxz)

lemma leftmost_single_witness_card
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hzP : z ∉ Set.range P) :
    (leftmostSingleWitness G P z).card = G.diam + 2 := by
  classical
  let pathSet : Finset alpha := Finset.univ.image P
  have hpath_card : pathSet.card = G.diam + 1 := by
    dsimp [pathSet]
    rw [Finset.card_image_of_injective _ hP.injective]
    simp
  have hdisj : Disjoint pathSet ({z} : Finset alpha) := by
    rw [Finset.disjoint_left]
    intro x hx hz
    simp only [Finset.mem_singleton] at hz
    rcases Finset.mem_image.mp hx with ⟨j, _hj, hj⟩
    exact hzP ⟨j, hj.trans hz⟩
  dsimp [leftmostSingleWitness, pathSet] at *
  calc
    (Finset.univ.image P ∪ ({z} : Finset alpha)).card =
        (Finset.univ.image P).card + ({z} : Finset alpha).card := by
      simpa using Finset.card_union_of_disjoint hdisj
    _ = G.diam + 2 := by
      rw [hpath_card]
      simp

lemma path_neighbor_parity_eq_of_no_eligible
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hno : ∀ i : Fin G.diam,
      ¬ (G.Adj z (P (edgeLeft G i)) ∧ G.Adj z (P (edgeRight G i))))
    (a b : Fin (G.diam + 1))
    (hza : G.Adj z (P a))
    (hzb : G.Adj z (P b)) :
    a.val % 2 = b.val % 2 := by
  by_contra hpar
  have hle_two : G.dist (P a) (P b) ≤ 2 := by
    have haz : G.dist (P a) z ≤ 1 := by
      simpa using SimpleGraph.dist_le hza.symm.toWalk
    have hzb' : G.dist z (P b) ≤ 1 := by
      simpa using SimpleGraph.dist_le hzb.toWalk
    have htri :
        G.dist (P a) (P b) ≤ G.dist (P a) z + G.dist z (P b) :=
      hconn.dist_triangle
    omega
  have hdist := hP.dist_eq a b
  by_cases hab : a.val ≤ b.val
  · have hdiff_le : b.val - a.val ≤ 2 := by
      rw [if_pos hab] at hdist
      omega
    have hsucc : b.val = a.val + 1 := by omega
    let i : Fin G.diam := ⟨a.val, by omega⟩
    have hleft : edgeLeft G i = a := by
      ext
      simp [edgeLeft, i]
    have hright : edgeRight G i = b := by
      ext
      simp [edgeRight, i]
      omega
    exact hno i ⟨by simpa [hleft], by simpa [hright]⟩
  · have hba : b.val ≤ a.val := by omega
    have hdiff_le : a.val - b.val ≤ 2 := by
      rw [if_neg hab] at hdist
      omega
    have hsucc : a.val = b.val + 1 := by omega
    let i : Fin G.diam := ⟨b.val, by omega⟩
    have hleft : edgeLeft G i = b := by
      ext
      simp [edgeLeft, i]
    have hright : edgeRight G i = a := by
      ext
      simp [edgeRight, i]
      omega
    exact hno i ⟨by simpa [hleft] using hzb,
      by simpa [hright] using hza⟩

lemma exists_path_parity_avoiding_z_neighbors_of_no_eligible
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hno : ∀ i : Fin G.diam,
      ¬ (G.Adj z (P (edgeLeft G i)) ∧ G.Adj z (P (edgeRight G i)))) :
    ∃ p : ℕ, p < 2 ∧ ∀ j : Fin (G.diam + 1), j.val % 2 = p → ¬ G.Adj z (P j) := by
  by_cases hsome : ∃ j : Fin (G.diam + 1), G.Adj z (P j)
  · rcases hsome with ⟨a, hza⟩
    refine ⟨(a.val + 1) % 2, by omega, ?_⟩
    intro j hjpar hzj
    have hsame := path_neighbor_parity_eq_of_no_eligible
      (G := G) hconn P hP z hno a j hza hzj
    have hdiff : a.val % 2 ≠ (a.val + 1) % 2 := by omega
    exact hdiff (hsame.trans hjpar)
  · refine ⟨0, by omega, ?_⟩
    intro j _hjpar hzj
    exact hsome ⟨j, hzj⟩

lemma no_eligible_edge_contradicts_b_eq_diam_add_one
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : b G = G.diam + 1)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hzP : z ∉ Set.range P)
    (hno : ∀ i : Fin G.diam,
      ¬ (G.Adj z (P (edgeLeft G i)) ∧ G.Adj z (P (edgeRight G i)))) :
    False := by
  rcases exists_path_parity_avoiding_z_neighbors_of_no_eligible
    (G := G) hconn P hP z hno with ⟨p, hp, hz_no⟩
  let A : Finset alpha := pathParitySide G P p ∪ {z}
  let B : Finset alpha := pathNonParitySide G P p
  have hA : G.IsIndepSet (A : Set alpha) := by
    have hA' :=
      path_parity_side_with_vertex_independent (G := G) P hP z p hz_no
    simpa [A, Finset.coe_union] using hA'
  have hB : G.IsIndepSet (B : Set alpha) := by
    dsimp [B]
    exact path_nonparity_side_independent (G := G) P hP p hp
  have hdisj : Disjoint A B := by
    dsimp [A, B]
    exact path_parity_with_vertex_disjoint_nonparity (G := G) P hP z hzP p
  have hBip : (G.induce ((A ∪ B : Finset alpha) : Set alpha)).IsBipartite :=
    SimpleGraph.induce_union_indep_isBipartite (G := G) (A := A) (B := B) hA hB hdisj
  have hlower : (A ∪ B).card ≤ b G := by
    simpa [b] using
      SimpleGraph.card_le_largestInducedBipartiteSubgraphSize_of_induce_isBipartite
        (G := G) (s := A ∪ B) hBip
  have hcard : (A ∪ B).card = G.diam + 2 := by
    have hunion : A ∪ B = leftmostSingleWitness G P z := by
      dsimp [A, B]
      exact path_parity_partition_union_eq_single_witness (G := G) P z p
    rw [hunion]
    exact leftmost_single_witness_card (G := G) P hP z hzP
  omega

lemma exists_eligible_edge_of_b_eq_diam_add_one
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : b G = G.diam + 1)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hzP : z ∉ Set.range P) :
    ∃ i : Fin G.diam, G.Adj z (P (edgeLeft G i)) ∧ G.Adj z (P (edgeRight G i)) := by
  by_contra hno_exists
  have hno : ∀ i : Fin G.diam,
      ¬ (G.Adj z (P (edgeLeft G i)) ∧ G.Adj z (P (edgeRight G i))) := by
    intro i hi
    exact hno_exists ⟨i, hi⟩
  exact no_eligible_edge_contradicts_b_eq_diam_add_one
    (G := G) (hconn := hconn) (hb := hb) (P := P) (hP := hP)
    (z := z) (hzP := hzP) hno

lemma exists_leftmostEligibleEdge_of_b_eq_diam_add_one
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : b G = G.diam + 1)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (z : alpha)
    (hzP : z ∉ Set.range P) :
    ∃ i : Fin G.diam, LeftmostEligibleEdge G P z i := by
  classical
  let eligible : Finset (Fin G.diam) :=
    Finset.univ.filter fun i : Fin G.diam =>
      G.Adj z (P (edgeLeft G i)) ∧ G.Adj z (P (edgeRight G i))
  have hnonempty : eligible.Nonempty := by
    rcases exists_eligible_edge_of_b_eq_diam_add_one
      (G := G) hconn hb P hP z hzP with ⟨i, hi⟩
    exact ⟨i, by simp [eligible, hi]⟩
  rcases eligible.exists_minimal hnonempty with ⟨i, hi_min⟩
  have hi_mem : i ∈ eligible := hi_min.1
  simp only [eligible, Finset.mem_filter, Finset.mem_univ, true_and] at hi_mem
  refine ⟨i, ?_⟩
  refine ⟨hi_mem.1, hi_mem.2, ?_⟩
  intro k hklt hk
  have hk_mem : k ∈ eligible := by
    simp [eligible, hk]
  have hki_le : k ≤ i := by
    exact le_of_lt hklt
  have hik_le : i ≤ k := hi_min.2 hk_mem hki_le
  exact (not_lt_of_ge hik_le) hklt

def HasLeftmostCliqueFiberAssignment
    (G : SimpleGraph alpha) [Fintype alpha]
    (P : Fin (G.diam + 1) -> alpha) : Prop :=
  ∃ assign : {z : alpha // z ∉ Set.range P} -> Fin G.diam,
    (∀ z : {z : alpha // z ∉ Set.range P},
      LeftmostEligibleEdge G P z.1 (assign z)) ∧
    (∀ z w : {z : alpha // z ∉ Set.range P},
      z.1 ≠ w.1 -> assign z = assign w -> G.Adj z.1 w.1)

lemma exists_leftmost_edge_assignment_with_clique_fibers_of_b_eq_diam_add_one
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : b G = G.diam + 1)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P) :
    HasLeftmostCliqueFiberAssignment G P := by
  classical
  let assign : {z : alpha // z ∉ Set.range P} -> Fin G.diam :=
    fun z => Classical.choose
      (exists_leftmostEligibleEdge_of_b_eq_diam_add_one
        (G := G) (hconn := hconn) (hb := hb) (P := P) (hP := hP)
        (z := z.1) (hzP := z.2))
  have hassign :
      ∀ z : {z : alpha // z ∉ Set.range P},
        LeftmostEligibleEdge G P z.1 (assign z) := by
    intro z
    exact Classical.choose_spec
      (exists_leftmostEligibleEdge_of_b_eq_diam_add_one
        (G := G) (hconn := hconn) (hb := hb) (P := P) (hP := hP)
        (z := z.1) (hzP := z.2))
  refine ⟨assign, hassign, ?_⟩
  intro z w hzw hsame
  have hz : LeftmostEligibleEdge G P z.1 (assign z) := hassign z
  have hw : LeftmostEligibleEdge G P w.1 (assign z) := by
    rw [hsame]
    exact hassign w
  exact leftmost_same_edge_fiber_pair_adjacent_of_b_eq_diam_add_one
    (G := G) (hconn := hconn) (hb := hb) (P := P) (hP := hP)
    (z := z.1) (w := w.1) (hzP := z.2) (hwP := w.2)
    (hzw := hzw) (i := assign z) (hzi := hz) (hwi := hw)

theorem hamiltonian_path_from_leftmost_clique_fibers
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : b G = G.diam + 1)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P) :
    HasLeftmostCliqueFiberAssignment G P := by
  exact exists_leftmost_edge_assignment_with_clique_fibers_of_b_eq_diam_add_one
    (G := G) (hconn := hconn) (hb := hb) (P := P) (hP := hP)

lemma exists_leftmost_ordered_fiber_lists
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hA : HasLeftmostCliqueFiberAssignment G P) :
    ∃ assign : {z : alpha // z ∉ Set.range P} -> Fin G.diam,
      (∀ z : {z : alpha // z ∉ Set.range P},
        LeftmostEligibleEdge G P z.1 (assign z)) ∧
      (∀ z w : {z : alpha // z ∉ Set.range P},
        z.1 ≠ w.1 -> assign z = assign w -> G.Adj z.1 w.1) ∧
      ∃ fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P},
        (∀ i, (fiber i).Nodup) ∧
        (∀ i z, z ∈ fiber i ↔ assign z = i) ∧
        (∀ i z, z ∈ fiber i ->
          G.Adj (P (edgeLeft G i)) z.1 ∧ G.Adj z.1 (P (edgeRight G i))) ∧
        (∀ i z w, z ∈ fiber i -> w ∈ fiber i -> z.1 ≠ w.1 -> G.Adj z.1 w.1) := by
  classical
  rcases hA with ⟨assign, hassign, hclique⟩
  let fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P} :=
    fun i => (Finset.univ.filter fun z : {z : alpha // z ∉ Set.range P} =>
      assign z = i).toList
  have hfiber_mem : ∀ i z, z ∈ fiber i ↔ assign z = i := by
    intro i z
    dsimp [fiber]
    rw [Finset.mem_toList, Finset.mem_filter]
    exact ⟨fun h => h.2, fun h => ⟨Finset.mem_univ z, h⟩⟩
  refine ⟨assign, hassign, hclique, fiber, ?_, hfiber_mem, ?_, ?_⟩
  · intro i
    dsimp [fiber]
    exact Finset.nodup_toList _
  · intro i z hz
    have hzi_assign : assign z = i := (hfiber_mem i z).mp hz
    have hzi : LeftmostEligibleEdge G P z.1 i := by
      simpa [hzi_assign] using hassign z
    exact ⟨hzi.adj_left.symm, hzi.adj_right⟩
  · intro i z w hz hw hzw
    have hz_assign : assign z = i := (hfiber_mem i z).mp hz
    have hw_assign : assign w = i := (hfiber_mem i w).mp hw
    exact hclique z w hzw (hz_assign.trans hw_assign.symm)

private noncomputable def splicedBlock
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (j : Fin (G.diam + 1)) : List alpha :=
  P j :: if hj : j.val < G.diam then (fiber ⟨j.val, hj⟩).map Subtype.val else []

private lemma mem_splicedBlock
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (j : Fin (G.diam + 1)) (x : alpha) :
    x ∈ splicedBlock G P fiber j ↔
      x = P j ∨
        ∃ hj : j.val < G.diam, ∃ z : {z : alpha // z ∉ Set.range P},
          z ∈ fiber ⟨j.val, hj⟩ ∧ z.1 = x := by
  unfold splicedBlock
  by_cases hj : j.val < G.diam
  · simp [hj, eq_comm]
  · simp [hj]

private lemma splicedBlock_ne_nil
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (j : Fin (G.diam + 1)) :
    splicedBlock G P fiber j ≠ [] := by
  simp [splicedBlock]

private lemma splicedBlock_head?
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (j : Fin (G.diam + 1)) :
    (splicedBlock G P fiber j).head? = some (P j) := by
  simp [splicedBlock]

private lemma splicedBlock_nodup
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (hfiber_nodup : ∀ i, (fiber i).Nodup)
    (j : Fin (G.diam + 1)) :
    (splicedBlock G P fiber j).Nodup := by
  unfold splicedBlock
  by_cases hj : j.val < G.diam
  · simp only [hj, dite_true]
    refine List.Nodup.cons ?_ ((hfiber_nodup ⟨j.val, hj⟩).map Subtype.val_injective)
    intro hmem
    rcases List.mem_map.mp hmem with ⟨z, _hz, hz_eq⟩
    exact z.2 ⟨j, hz_eq.symm⟩
  · simp [hj]

private lemma splicedBlock_disjoint
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (assign : {z : alpha // z ∉ Set.range P} -> Fin G.diam)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (hfiber_mem : ∀ i z, z ∈ fiber i ↔ assign z = i)
    {j k : Fin (G.diam + 1)} (hjk : j ≠ k) :
    List.Disjoint (splicedBlock G P fiber j) (splicedBlock G P fiber k) := by
  intro x hxj hxk
  rw [mem_splicedBlock] at hxj hxk
  rcases hxj with hxj | hxj
  · rcases hxk with hxk | hxk
    · apply hjk
      exact hP.injective (hxj.symm.trans hxk)
    · rcases hxk with ⟨hk, z, _hzk, hz_eq⟩
      exact z.2 ⟨j, hxj.symm.trans hz_eq.symm⟩
  · rcases hxj with ⟨hj, z, hzj, hz_eq⟩
    rcases hxk with hxk | hxk
    · exact z.2 ⟨k, (hz_eq.trans hxk).symm⟩
    · rcases hxk with ⟨hk, w, hwk, hw_eq⟩
      have hzw : z = w := Subtype.ext (hz_eq.trans hw_eq.symm)
      have hz_assign : assign z = ⟨j.val, hj⟩ := (hfiber_mem ⟨j.val, hj⟩ z).mp hzj
      have hw_assign : assign w = ⟨k.val, hk⟩ := (hfiber_mem ⟨k.val, hk⟩ w).mp hwk
      have hval : j.val = k.val := by
        have hfin : (⟨j.val, hj⟩ : Fin G.diam) = ⟨k.val, hk⟩ := by
          exact hz_assign.symm.trans ((congrArg assign hzw).trans hw_assign)
        exact congrArg (fun i : Fin G.diam => i.val) hfin
      exact hjk (Fin.ext hval)

private lemma splicedBlock_pairwise_adj
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (hfiber_nodup : ∀ i, (fiber i).Nodup)
    (hfiber_endpoint : ∀ i z, z ∈ fiber i ->
      G.Adj (P (edgeLeft G i)) z.1 ∧ G.Adj z.1 (P (edgeRight G i)))
    (hfiber_clique : ∀ i z w, z ∈ fiber i -> w ∈ fiber i ->
      z.1 ≠ w.1 -> G.Adj z.1 w.1)
    (j : Fin (G.diam + 1)) :
    (splicedBlock G P fiber j).Pairwise G.Adj := by
  refine (splicedBlock_nodup (G := G) (P := P) (fiber := fiber) hfiber_nodup j).pairwise_of_forall_ne ?_
  intro x hx y hy hxy
  rw [mem_splicedBlock] at hx hy
  rcases hx with hx | hx
  · rcases hy with hy | hy
    · exact False.elim (hxy (hx.trans hy.symm))
    · rcases hy with ⟨hj, z, hz, hz_eq⟩
      have hleft : edgeLeft G ⟨j.val, hj⟩ = j := by
        ext
        simp [edgeLeft]
      have hadj := (hfiber_endpoint ⟨j.val, hj⟩ z hz).1
      simpa [hx, hz_eq, hleft] using hadj
  · rcases hx with ⟨hj, z, hz, hz_eq⟩
    rcases hy with hy | hy
    · have hleft : edgeLeft G ⟨j.val, hj⟩ = j := by
        ext
        simp [edgeLeft]
      have hadj := (hfiber_endpoint ⟨j.val, hj⟩ z hz).1
      simpa [hz_eq, hy, hleft] using hadj.symm
    · rcases hy with ⟨hj', w, hw, hw_eq⟩
      have hidx : (⟨j.val, hj⟩ : Fin G.diam) = ⟨j.val, hj'⟩ := by
        ext
        rfl
      have hw' : w ∈ fiber ⟨j.val, hj⟩ := by
        simpa [hidx] using hw
      have hzw : z.1 ≠ w.1 := by
        intro h
        exact hxy (hz_eq.symm.trans (h.trans hw_eq))
      simpa [hz_eq, hw_eq] using
        hfiber_clique ⟨j.val, hj⟩ z w hz hw' hzw

private lemma splicedBlock_isChain
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (hfiber_nodup : ∀ i, (fiber i).Nodup)
    (hfiber_endpoint : ∀ i z, z ∈ fiber i ->
      G.Adj (P (edgeLeft G i)) z.1 ∧ G.Adj z.1 (P (edgeRight G i)))
    (hfiber_clique : ∀ i z w, z ∈ fiber i -> w ∈ fiber i ->
      z.1 ≠ w.1 -> G.Adj z.1 w.1)
    (j : Fin (G.diam + 1)) :
    List.IsChain G.Adj (splicedBlock G P fiber j) :=
  (splicedBlock_pairwise_adj (G := G) (P := P) (fiber := fiber)
    hfiber_nodup hfiber_endpoint hfiber_clique j).isChain

private lemma splicedBlock_boundary_adj
    (G : SimpleGraph alpha)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (hfiber_endpoint : ∀ i z, z ∈ fiber i ->
      G.Adj (P (edgeLeft G i)) z.1 ∧ G.Adj z.1 (P (edgeRight G i)))
    {n : ℕ} (hn : n + 1 < G.diam + 1)
    {x y : alpha}
    (hx : x ∈ (splicedBlock G P fiber ⟨n, Nat.lt_of_succ_lt hn⟩).getLast?)
    (hy : y ∈ (splicedBlock G P fiber ⟨n + 1, hn⟩).head?) :
    G.Adj x y := by
  have hn_diam : n < G.diam := by omega
  have hy_eq : y = P ⟨n + 1, hn⟩ := by
    simpa [splicedBlock_head?] using hy.symm
  have hxmem := List.mem_of_mem_getLast? hx
  rw [mem_splicedBlock] at hxmem
  rcases hxmem with hxP | hxF
  · have hi : (edgeLeft G ⟨n, hn_diam⟩) = ⟨n, Nat.lt_of_succ_lt hn⟩ := by
      ext
      simp [edgeLeft]
    have hr : (edgeRight G ⟨n, hn_diam⟩) = ⟨n + 1, hn⟩ := by
      ext
      simp [edgeRight]
    simpa [hxP, hy_eq, hi, hr] using hP.adj_succ ⟨n, hn_diam⟩
  · rcases hxF with ⟨hj, z, hz, hz_eq⟩
    have hi_eq : (⟨n, hj⟩ : Fin G.diam) = ⟨n, hn_diam⟩ := by
      ext
      rfl
    have hr : (edgeRight G ⟨n, hn_diam⟩) = ⟨n + 1, hn⟩ := by
      ext
      simp [edgeRight]
    have hz0 : z ∈ fiber (⟨n, hj⟩ : Fin G.diam) := by
      simpa using hz
    have hz' : z ∈ fiber ⟨n, hn_diam⟩ := by
      simpa [hi_eq] using hz0
    have hadj := (hfiber_endpoint ⟨n, hn_diam⟩ z hz').2
    simpa [hz_eq, hy_eq, hr] using hadj

lemma exists_spliced_order_of_leftmost_ordered_fibers
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P)
    (assign : {z : alpha // z ∉ Set.range P} -> Fin G.diam)
    (fiber : Fin G.diam -> List {z : alpha // z ∉ Set.range P})
    (hfiber_nodup : ∀ i, (fiber i).Nodup)
    (hfiber_mem : ∀ i z, z ∈ fiber i ↔ assign z = i)
    (hfiber_endpoint : ∀ i z, z ∈ fiber i ->
      G.Adj (P (edgeLeft G i)) z.1 ∧ G.Adj z.1 (P (edgeRight G i)))
    (hfiber_clique : ∀ i z w, z ∈ fiber i -> w ∈ fiber i ->
      z.1 ≠ w.1 -> G.Adj z.1 w.1) :
    ∃ order : List alpha,
      order.Nodup ∧
      (∀ v : alpha, v ∈ order) ∧
      List.IsChain G.Adj order := by
  classical
  let blocks : Fin (G.diam + 1) -> List alpha := splicedBlock G P fiber
  let order : List alpha := (List.ofFn blocks).flatten
  refine ⟨order, ?_, ?_, ?_⟩
  · dsimp [order, blocks]
    rw [List.nodup_flatten]
    constructor
    · intro l hl
      rcases List.mem_ofFn.mp hl with ⟨j, rfl⟩
      exact splicedBlock_nodup (G := G) (P := P) (fiber := fiber) hfiber_nodup j
    · rw [List.pairwise_ofFn]
      intro j k hjk
      exact splicedBlock_disjoint (G := G) (P := P) (hP := hP)
        (assign := assign) (fiber := fiber) (hfiber_mem := hfiber_mem)
        (show j ≠ k by exact ne_of_lt hjk)
  · intro v
    dsimp [order, blocks]
    rw [List.mem_flatten]
    by_cases hvP : v ∈ Set.range P
    · rcases hvP with ⟨j, rfl⟩
      refine ⟨splicedBlock G P fiber j, ?_, ?_⟩
      · rw [List.mem_ofFn]
        exact ⟨j, rfl⟩
      · rw [mem_splicedBlock]
        exact Or.inl rfl
    · let z : {z : alpha // z ∉ Set.range P} := ⟨v, hvP⟩
      let i : Fin G.diam := assign z
      let j : Fin (G.diam + 1) := edgeLeft G i
      refine ⟨splicedBlock G P fiber j, ?_, ?_⟩
      · rw [List.mem_ofFn]
        exact ⟨j, rfl⟩
      · rw [mem_splicedBlock]
        refine Or.inr ?_
        have hj : j.val < G.diam := by
          dsimp [j]
          simpa [edgeLeft] using i.isLt
        refine ⟨hj, z, ?_, rfl⟩
        have hidx : (⟨j.val, hj⟩ : Fin G.diam) = i := by
          ext
          dsimp [j]
          simp [edgeLeft]
        rw [hfiber_mem, hidx]
  · dsimp [order, blocks]
    rw [List.isChain_flatten]
    · constructor
      · intro l hl
        rcases List.mem_ofFn.mp hl with ⟨j, rfl⟩
        exact splicedBlock_isChain (G := G) (P := P) (fiber := fiber)
          hfiber_nodup hfiber_endpoint hfiber_clique j
      · rw [List.isChain_iff_getElem]
        simp only [List.length_ofFn, List.getElem_ofFn]
        intro n hn x hx y hy
        exact splicedBlock_boundary_adj (G := G) (P := P) (hP := hP)
          (fiber := fiber) (hfiber_endpoint := hfiber_endpoint) hn hx hy
    · intro hnil
      rcases List.mem_ofFn.mp hnil with ⟨j, hj⟩
      exact splicedBlock_ne_nil (G := G) (P := P) (fiber := fiber) j hj

lemma exists_hamiltonian_walk_of_b_eq_diam_add_one_diametral_geodesic
    (G : SimpleGraph alpha) [Fintype alpha] [DecidableEq alpha] [Nontrivial alpha]
    (hconn : G.Connected)
    (hb : b G = G.diam + 1)
    (P : Fin (G.diam + 1) -> alpha)
    (hP : IsDiametralGeodesic G P) :
    ∃ a b : alpha, ∃ p : G.Walk a b, p.IsHamiltonian := by
  classical
  have hA : HasLeftmostCliqueFiberAssignment G P :=
    hamiltonian_path_from_leftmost_clique_fibers
      (G := G) (hconn := hconn) (hb := hb) (P := P) (hP := hP)
  rcases exists_leftmost_ordered_fiber_lists
      (G := G) (P := P) hA with
    ⟨assign, _hassign, _hclique, fiber, hfiber_nodup, hfiber_mem,
      hfiber_endpoint, hfiber_clique⟩
  rcases exists_spliced_order_of_leftmost_ordered_fibers
      (G := G) (P := P) (hP := hP) (assign := assign) (fiber := fiber)
      hfiber_nodup hfiber_mem hfiber_endpoint hfiber_clique with
    ⟨order, hN, hcover, hchain⟩
  have hne : order ≠ [] := by
    rcases exists_pair_ne alpha with ⟨v, _w, _hvw⟩
    intro hnil
    have hv : v ∈ ([] : List alpha) := by
      simpa [hnil] using hcover v
    simpa using hv
  rcases exists_walk_of_nonempty_chain_with_support
      (G := G) (order := order) hne hchain with
    ⟨a, c, p, hp_support⟩
  refine ⟨a, c, p, ?_⟩
  have hpN : p.support.Nodup := by
    simpa [hp_support] using hN
  have hp_mem : ∀ v : alpha, v ∈ p.support := by
    intro v
    rw [hp_support]
    exact hcover v
  exact (Walk.IsPath.mk' hpN).isHamiltonian_of_mem hp_mem

end Wowii198aLeftmost20260609
