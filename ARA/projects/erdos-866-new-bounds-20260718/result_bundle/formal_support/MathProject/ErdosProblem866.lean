import MathProject.ErdosProblem866Base
import MathProject.ErdosFiveQueue20260704

lemma erdos_turan_sidon_collision
    (p i j k l : ℕ) (hp : Nat.Prime p)
    (hi : i < p) (hj : j < p) (hk : k < p) (hl : l < p)
    (hsum :
      (2 * p * i + i ^ 2 % p) + (2 * p * j + j ^ 2 % p) =
      (2 * p * k + k ^ 2 % p) + (2 * p * l + l ^ 2 % p)) :
    (i = k ∧ j = l) ∨ (i = l ∧ j = k) := by
  have hp0 : 0 < p := hp.pos
  have hi2 : i ^ 2 % p < p := Nat.mod_lt _ hp0
  have hj2 : j ^ 2 % p < p := Nat.mod_lt _ hp0
  have hk2 : k ^ 2 % p < p := Nat.mod_lt _ hp0
  have hl2 : l ^ 2 % p < p := Nat.mod_lt _ hp0
  have hsum' :
      2 * p * (i + j) + (i ^ 2 % p + j ^ 2 % p) =
      2 * p * (k + l) + (k ^ 2 % p + l ^ 2 % p) := by
    calc
      _ = (2 * p * i + i ^ 2 % p) + (2 * p * j + j ^ 2 % p) := by ring
      _ = _ := hsum
      _ = _ := by ring
  have hres : i ^ 2 % p + j ^ 2 % p = k ^ 2 % p + l ^ 2 % p := by
    have hm := congrArg (fun n : ℕ => n % (2 * p)) hsum'
    simpa [Nat.add_mod,
      Nat.mod_eq_of_lt (show i ^ 2 % p + j ^ 2 % p < 2 * p by omega),
      Nat.mod_eq_of_lt (show k ^ 2 % p + l ^ 2 % p < 2 * p by omega)] using hm
  have hind : i + j = k + l := by
    rw [hres] at hsum'
    exact Nat.mul_left_cancel (by positivity) (Nat.add_right_cancel hsum')
  by_cases hp2 : p = 2
  · subst p
    omega
  have hp_two : 2 < p := by
    have := hp.two_le
    omega
  letI : Fact (Nat.Prime p) := ⟨hp⟩
  have hs : (i : ZMod p) + j = k + l := by
    simpa only [Nat.cast_add] using congrArg (fun n : ℕ => (n : ZMod p)) hind
  have hsq : (i : ZMod p) ^ 2 + j ^ 2 = k ^ 2 + l ^ 2 := by
    have hz := congrArg (fun n : ℕ => (n : ZMod p)) hres
    simpa using hz
  have htwo : (2 : ZMod p) ≠ 0 := by
    intro h
    have h2cast : (2 : ZMod p) = ((2 : ℕ) : ZMod p) := by norm_num
    rw [h2cast] at h
    rw [ZMod.natCast_eq_zero_iff] at h
    exact (Nat.not_dvd_of_pos_of_lt (by omega) hp_two) h
  have htwoprod :
      (2 : ZMod p) * ((i : ZMod p) * j) = 2 * ((k : ZMod p) * l) := by
    calc
      2 * ((i : ZMod p) * j) = ((i : ZMod p) + j) ^ 2 - (i ^ 2 + j ^ 2) := by
        ring
      _ = ((k : ZMod p) + l) ^ 2 - (k ^ 2 + l ^ 2) := by rw [hs, hsq]
      _ = 2 * ((k : ZMod p) * l) := by ring
  have hprod : (i : ZMod p) * j = (k : ZMod p) * l :=
    mul_left_cancel₀ htwo htwoprod
  have hfactor : ((i : ZMod p) - k) * ((i : ZMod p) - l) = 0 := by
    calc
      ((i : ZMod p) - k) * ((i : ZMod p) - l) =
          (i : ZMod p) ^ 2 - i * (k + l) + k * l := by ring
      _ = (i : ZMod p) ^ 2 - i * (i + j) + i * j := by rw [← hs, ← hprod]
      _ = 0 := by ring
  rcases mul_eq_zero.mp hfactor with hik | hil
  · left
    have hik' : i = k := by
      have hm := (ZMod.natCast_eq_natCast_iff' i k p).mp (sub_eq_zero.mp hik)
      simpa [Nat.mod_eq_of_lt hi, Nat.mod_eq_of_lt hk] using hm
    omega
  · right
    have hil' : i = l := by
      have hm := (ZMod.natCast_eq_natCast_iff' i l p).mp (sub_eq_zero.mp hil)
      simpa [Nat.mod_eq_of_lt hi, Nat.mod_eq_of_lt hl] using hm
    omega

lemma erdos_turan_sidon_finset (p : ℕ) (hp : Nat.Prime p) :
    let S :=
      (Finset.range p).image
        (fun i => 2 * p * i + i ^ 2 % p)
    S.card = p ∧
      (∀ x ∈ S, x < 2 * p ^ 2) ∧
      ∀ a ∈ S, ∀ b ∈ S, ∀ c ∈ S, ∀ d ∈ S,
        a + b = c + d →
          (a = c ∧ b = d) ∨ (a = d ∧ b = c) := by
  let f : ℕ → ℕ := fun i => 2 * p * i + i ^ 2 % p
  change ((Finset.range p).image f).card = p ∧
    (∀ x ∈ (Finset.range p).image f, x < 2 * p ^ 2) ∧
    ∀ a ∈ (Finset.range p).image f, ∀ b ∈ (Finset.range p).image f,
      ∀ c ∈ (Finset.range p).image f, ∀ d ∈ (Finset.range p).image f,
        a + b = c + d → (a = c ∧ b = d) ∨ (a = d ∧ b = c)
  have hf_inj : Set.InjOn f (Finset.range p) := by
    intro i hi j hj hij
    have hi' : i < p := Finset.mem_range.mp hi
    have hj' : j < p := Finset.mem_range.mp hj
    have hcollision := erdos_turan_sidon_collision p i i j j hp hi' hi' hj' hj' (by
      simpa [f] using congrArg (fun x => x + x) hij)
    rcases hcollision with h | h <;> exact h.1
  refine ⟨?_, ?_, ?_⟩
  · simpa using Finset.card_image_of_injOn hf_inj
  · intro x hx
    obtain ⟨i, hi, rfl⟩ := Finset.mem_image.mp hx
    have hi' : i < p := Finset.mem_range.mp hi
    have hmod : i ^ 2 % p < p := Nat.mod_lt _ hp.pos
    dsimp [f]
    nlinarith
  · intro a ha b hb c hc d hd hsum
    obtain ⟨i, hi, rfl⟩ := Finset.mem_image.mp ha
    obtain ⟨j, hj, rfl⟩ := Finset.mem_image.mp hb
    obtain ⟨k, hk, rfl⟩ := Finset.mem_image.mp hc
    obtain ⟨l, hl, rfl⟩ := Finset.mem_image.mp hd
    have hcollision := erdos_turan_sidon_collision p i j k l hp
      (Finset.mem_range.mp hi) (Finset.mem_range.mp hj)
      (Finset.mem_range.mp hk) (Finset.mem_range.mp hl) (by simpa [f] using hsum)
    rcases hcollision with h | h <;> simp_all

lemma erdos_turan_prime_scale (N : ℕ) (hN : 16 ≤ N) :
    ∃ p : ℕ, Nat.Prime p ∧
      4 * p ^ 2 ≤ N ∧
      (1 / 8 : ℝ) * Real.sqrt (N : ℝ) < (p : ℝ) := by
  let t := Nat.sqrt N
  let q := t / 4
  have ht4 : 4 ≤ t := by
    change 4 ≤ Nat.sqrt N
    exact Nat.le_sqrt'.2 (by norm_num; omega)
  have hq0 : q ≠ 0 := by
    dsimp [q]
    omega
  obtain ⟨p, hp, hqp, hpq⟩ :=
    Nat.exists_prime_lt_and_le_two_mul q hq0
  refine ⟨p, hp, ?_, ?_⟩
  · have h4q : 4 * q ≤ t := by
      dsimp [q]
      omega
    have ht_sq : t ^ 2 ≤ N := by
      simpa [t] using Nat.sqrt_le' N
    nlinarith
  · have ht_lt : t < 4 * p := by
      dsimp [q] at hqp
      dsimp [t]
      omega
    have hsqrt_lt :
        Real.sqrt (N : ℝ) < ((t + 1 : ℕ) : ℝ) := by
      rw [Real.sqrt_lt' (by positivity)]
      exact_mod_cast Nat.lt_succ_sqrt' N
    have ht1 : t + 1 ≤ 2 * t := by omega
    have ht1R : ((t + 1 : ℕ) : ℝ) ≤ 2 * (t : ℝ) := by
      exact_mod_cast ht1
    have ht_ltR : (t : ℝ) < 4 * (p : ℝ) := by
      exact_mod_cast ht_lt
    nlinarith

lemma erdos_turan_embedded_sidon (N : ℕ) (hN : 16 ≤ N) :
    ∃ p : ℕ, Nat.Prime p ∧
      4 * p ^ 2 ≤ N ∧
      (1 / 8 : ℝ) * Real.sqrt (N : ℝ) < (p : ℝ) ∧
      let S :=
        (Finset.range p).image
          (fun i => 2 * p * i + i ^ 2 % p)
      let E :=
        S.image (fun s : ℕ => 4 * (s : ℤ) + 2)
      E.card = p ∧
        E ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) ∧
        (∀ x ∈ E, x % 4 = 2) ∧
        ∀ a ∈ E, ∀ b ∈ E, ∀ c ∈ E, ∀ d ∈ E,
          a + b = c + d →
            (a = c ∧ b = d) ∨ (a = d ∧ b = c) := by
  obtain ⟨p, hp, hpN, hp_lower⟩ := erdos_turan_prime_scale N hN
  refine ⟨p, hp, hpN, hp_lower, ?_⟩
  let S :=
    (Finset.range p).image
      (fun i => 2 * p * i + i ^ 2 % p)
  let E := S.image (fun s : ℕ => 4 * (s : ℤ) + 2)
  change E.card = p ∧
    E ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) ∧
    (∀ x ∈ E, x % 4 = 2) ∧
    ∀ a ∈ E, ∀ b ∈ E, ∀ c ∈ E, ∀ d ∈ E,
      a + b = c + d → (a = c ∧ b = d) ∨ (a = d ∧ b = c)
  have hS := erdos_turan_sidon_finset p hp
  change S.card = p ∧
      (∀ x ∈ S, x < 2 * p ^ 2) ∧
      ∀ a ∈ S, ∀ b ∈ S, ∀ c ∈ S, ∀ d ∈ S,
        a + b = c + d →
          (a = c ∧ b = d) ∨ (a = d ∧ b = c) at hS
  have h_embed_inj : Function.Injective (fun s : ℕ => 4 * (s : ℤ) + 2) := by
    intro s t hst
    norm_num at hst
    exact_mod_cast hst
  refine ⟨?_, ?_, ?_, ?_⟩
  · rw [show E = S.image (fun s : ℕ => 4 * (s : ℤ) + 2) by rfl,
      Finset.card_image_of_injective _ h_embed_inj]
    exact hS.1
  · intro x hx
    change x ∈ S.image (fun s : ℕ => 4 * (s : ℤ) + 2) at hx
    obtain ⟨s, hs, rfl⟩ := Finset.mem_image.mp hx
    have hslt := hS.2.1 s hs
    have hupper : 4 * s + 2 ≤ 2 * N := by omega
    exact Finset.mem_Icc.mpr ⟨by omega, by exact_mod_cast hupper⟩
  · intro x hx
    change x ∈ S.image (fun s : ℕ => 4 * (s : ℤ) + 2) at hx
    obtain ⟨s, hs, rfl⟩ := Finset.mem_image.mp hx
    omega
  · intro a ha b hb c hc d hd hsum
    change a ∈ S.image (fun s : ℕ => 4 * (s : ℤ) + 2) at ha
    change b ∈ S.image (fun s : ℕ => 4 * (s : ℤ) + 2) at hb
    change c ∈ S.image (fun s : ℕ => 4 * (s : ℤ) + 2) at hc
    change d ∈ S.image (fun s : ℕ => 4 * (s : ℤ) + 2) at hd
    obtain ⟨sa, hsa, rfl⟩ := Finset.mem_image.mp ha
    obtain ⟨sb, hsb, rfl⟩ := Finset.mem_image.mp hb
    obtain ⟨sc, hsc, rfl⟩ := Finset.mem_image.mp hc
    obtain ⟨sd, hsd, rfl⟩ := Finset.mem_image.mp hd
    have hsum_cast : (sa : ℤ) + sb = sc + sd := by linarith
    have hsum_nat : sa + sb = sc + sd := by exact_mod_cast hsum_cast
    rcases hS.2.2 sa hsa sb hsb sc hsc sd hsd hsum_nat with h | h
    · rcases h with ⟨rfl, rfl⟩
      exact Or.inl ⟨rfl, rfl⟩
    · rcases h with ⟨rfl, rfl⟩
      exact Or.inr ⟨rfl, rfl⟩

lemma odd_sidon_union_not_hasPairwiseSums_six
    (O E : Finset ℤ)
    (hO : ∀ x ∈ O, x % 2 = 1)
    (hE4 : ∀ x ∈ E, x % 4 = 2)
    (hSidon :
      ∀ a ∈ E, ∀ b ∈ E, ∀ c ∈ E, ∀ d ∈ E,
        a + b = c + d →
          (a = c ∧ b = d) ∨ (a = d ∧ b = c)) :
    ¬ HasPairwiseSums (O ∪ E) 6 := by
  rintro ⟨b, hb_inj, hb_sum⟩
  have hsum_mem (i j : Fin 6) (hij : i ≠ j) : b i + b j ∈ O ∪ E := by
    rcases lt_or_gt_of_ne hij with hij | hji
    · exact hb_sum i j hij
    · simpa [add_comm] using hb_sum j i hji
  have hsum_not_mod_four_zero (i j : Fin 6) (hij : i ≠ j)
      (hi : b i % 2 = 0) (hj : b j % 2 = 0) :
      (b i + b j) % 4 ≠ 0 := by
    intro hmod
    rcases Finset.mem_union.mp (hsum_mem i j hij) with hmemO | hmemE
    · have hodd := hO _ hmemO
      have heven : (b i + b j) % 2 = 0 := by
        rw [Int.add_emod, hi, hj]
        norm_num
      omega
    · have htwo := hE4 _ hmemE
      omega
  have hno_three_even (i j k : Fin 6)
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
  let Iodd : Finset (Fin 6) :=
    Finset.univ.filter (fun i => b i % 2 = 1)
  let Ieven : Finset (Fin 6) :=
    Finset.univ.filter (fun i => b i % 2 = 0)
  have hEvenCard : Ieven.card ≤ 2 := by
    by_contra hcard
    have hthree : 2 < Ieven.card := by omega
    obtain ⟨i, j, k, hi, hj, hk, hij, hik, hjk⟩ :=
      Finset.two_lt_card_iff.mp hthree
    simp only [Ieven, Finset.mem_filter, Finset.mem_univ, true_and] at hi hj hk
    exact hno_three_even i j k hij hik hjk hi hj hk
  have hnot_odd :
      (Finset.univ.filter (fun i : Fin 6 => ¬ b i % 2 = 1)) = Ieven := by
    ext i
    simp only [Ieven, Finset.mem_filter, Finset.mem_univ, true_and]
    rcases Int.emod_two_eq_zero_or_one (b i) with hi | hi <;> simp [hi]
  have hcards : Iodd.card + Ieven.card = 6 := by
    have hpartition := Finset.filter_card_add_filter_neg_card_eq_card
      (s := (Finset.univ : Finset (Fin 6))) (p := fun i => b i % 2 = 1)
    rw [hnot_odd] at hpartition
    simpa [Iodd] using hpartition
  have hOddCard : 3 < Iodd.card := by omega
  obtain ⟨i, j, k, l, hi, hj, hk, hl, hij, hik, hil, hjk, hjl, hkl⟩ :=
    Finset.three_lt_card_iff.mp hOddCard
  simp only [Iodd, Finset.mem_filter, Finset.mem_univ, true_and] at hi hj hk hl
  have hsum_E (u v : Fin 6) (huv : u ≠ v)
      (hu : b u % 2 = 1) (hv : b v % 2 = 1) : b u + b v ∈ E := by
    rcases Finset.mem_union.mp (hsum_mem u v huv) with hmemO | hmemE
    · have hodd := hO _ hmemO
      rw [Int.add_emod, hu, hv] at hodd
      norm_num at hodd
    · exact hmemE
  have hijE := hsum_E i j hij hi hj
  have hklE := hsum_E k l hkl hk hl
  have hikE := hsum_E i k hik hi hk
  have hjlE := hsum_E j l hjl hj hl
  rcases hSidon (b i + b j) hijE (b k + b l) hklE
      (b i + b k) hikE (b j + b l) hjlE (by ring) with h | h
  · exact hjk (hb_inj (by linarith [h.1]))
  · exact hil (hb_inj (by linarith [h.1]))

lemma erdos866_sidon_counterexample (N : ℕ) (hN : 16 ≤ N) :
    ∃ p : ℕ, Nat.Prime p ∧
      4 * p ^ 2 ≤ N ∧
      (1 / 8 : ℝ) * Real.sqrt (N : ℝ) < (p : ℝ) ∧
      let S :=
        (Finset.range p).image
          (fun i => 2 * p * i + i ^ 2 % p)
      let E :=
        S.image (fun s : ℕ => 4 * (s : ℤ) + 2)
      let O :=
        (Finset.range N).image (fun i : ℕ => 2 * (i : ℤ) + 1)
      let A := O ∪ E
      A.card = N + p ∧
        A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) ∧
        ¬ HasPairwiseSums A 6 := by
  obtain ⟨p, hp, hpN, hp_lower, hE⟩ := erdos_turan_embedded_sidon N hN
  refine ⟨p, hp, hpN, hp_lower, ?_⟩
  let S :=
    (Finset.range p).image
      (fun i => 2 * p * i + i ^ 2 % p)
  let E := S.image (fun s : ℕ => 4 * (s : ℤ) + 2)
  let O := (Finset.range N).image (fun i : ℕ => 2 * (i : ℤ) + 1)
  let A := O ∪ E
  change E.card = p ∧
      E ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) ∧
      (∀ x ∈ E, x % 4 = 2) ∧
      ∀ a ∈ E, ∀ b ∈ E, ∀ c ∈ E, ∀ d ∈ E,
        a + b = c + d →
          (a = c ∧ b = d) ∨ (a = d ∧ b = c) at hE
  rcases hE with ⟨hEcard, hEsub, hE4, hSidon⟩
  change A.card = N + p ∧
    A ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) ∧
    ¬ HasPairwiseSums A 6
  have h_odd_inj : Function.Injective (fun i : ℕ => 2 * (i : ℤ) + 1) := by
    intro i j hij
    have : (i : ℤ) = j := by linarith
    exact_mod_cast this
  have hOcard : O.card = N := by
    change ((Finset.range N).image (fun i : ℕ => 2 * (i : ℤ) + 1)).card = N
    rw [Finset.card_image_of_injective _ h_odd_inj, Finset.card_range]
  have hOsub : O ⊆ Finset.Icc (1 : ℤ) (2 * (N : ℤ)) := by
    intro x hx
    change x ∈ (Finset.range N).image (fun i : ℕ => 2 * (i : ℤ) + 1) at hx
    obtain ⟨i, hi, rfl⟩ := Finset.mem_image.mp hx
    have hi' : i < N := Finset.mem_range.mp hi
    exact Finset.mem_Icc.mpr ⟨by omega, by omega⟩
  have hOodd : ∀ x ∈ O, x % 2 = 1 := by
    intro x hx
    change x ∈ (Finset.range N).image (fun i : ℕ => 2 * (i : ℤ) + 1) at hx
    obtain ⟨i, hi, rfl⟩ := Finset.mem_image.mp hx
    omega
  have hOE : Disjoint O E := by
    rw [Finset.disjoint_left]
    intro x hxO hxE
    have hodd := hOodd x hxO
    have heven := hE4 x hxE
    omega
  refine ⟨?_, ?_, ?_⟩
  · rw [show A = O ∪ E by rfl, Finset.card_union_of_disjoint hOE, hOcard, hEcard]
  · intro x hx
    change x ∈ O ∪ E at hx
    rcases Finset.mem_union.mp hx with hxO | hxE
    · exact hOsub hxO
    · exact hEsub hxE
  · exact odd_sidon_union_not_hasPairwiseSums_six O E hOodd hE4 hSidon

theorem erdos866_g6_sqrt_lower (N : ℕ) (hN : 16 ≤ N) :
       (1 / 8 : ℝ) * Real.sqrt (N : ℝ) ≤ (gFun 6 N : ℝ) := by
  obtain ⟨p, _hp, _hpN, hp_lower, hA⟩ := erdos866_sidon_counterexample N hN
  dsimp only at hA
  rcases hA with ⟨hcard, hsub, hno⟩
  have hpg : p < gFun 6 N :=
    gFun_lt_of_counterexample 6 N p _ hsub hcard hno
  have hpg_real : (p : ℝ) < (gFun 6 N : ℝ) := by
    exact_mod_cast hpg
  exact le_of_lt (lt_trans hp_lower hpg_real)

/-- The verified `g_6` Sidon lower bound transfers to `g_7` by monotonicity in
the number of requested witnesses.  This improves the earlier `N^(3/7)`
lower bound for `g_7` to order `sqrt N`. -/
theorem erdos866_g7_sqrt_lower (N : ℕ) (hN : 16 ≤ N) :
    (1 / 8 : ℝ) * Real.sqrt (N : ℝ) ≤ (gFun 7 N : ℝ) := by
  have h67 : gFun 6 N ≤ gFun 7 N := by
    simpa using gFun_mono_succ 6 N
  exact (erdos866_g6_sqrt_lower N hN).trans (by exact_mod_cast h67)

/-- Current unconditional `k = 7` interval: a square-root lower bound and the
verified general `31/32` upper exponent.  The exponents do not yet match. -/
theorem erdos866_g7_current_two_sided :
    ∃ N0 : ℕ, ∀ N : ℕ, N0 ≤ N →
      (1 / 8 : ℝ) * Real.sqrt (N : ℝ) ≤ (gFun 7 N : ℝ) ∧
      (gFun 7 N : ℝ) < 4 * (N : ℝ) ^ (31 / 32 : ℝ) := by
  obtain ⟨N0, hN0⟩ := gFun_seven_eventual_two_sided
  refine ⟨max N0 16, ?_⟩
  intro N hN
  constructor
  · exact erdos866_g7_sqrt_lower N ((Nat.le_max_right N0 16).trans hN)
  · exact (hN0 N ((Nat.le_max_left N0 16).trans hN)).2

theorem erdos866_g6_sqrt_bounds :
    ∃ C : ℝ, 0 < C ∧ ∃ N0 : ℕ, ∀ N : ℕ, N0 ≤ N →
      (1 / 8 : ℝ) * Real.sqrt (N : ℝ) ≤ (gFun 6 N : ℝ) ∧
      (gFun 6 N : ℝ) ≤ C * Real.sqrt (N : ℝ) := by
  obtain ⟨C, hC, N0, hupper⟩ :=
    MathProject.CES75IntegerSixWitnessUpperSourceIffG6UpperSqrtBound.mp
      MathProject.CES75Theorem4IntegerSixWitnessUpperSourceFact
  refine ⟨C, hC, max N0 16, ?_⟩
  intro N hN
  constructor
  · exact erdos866_g6_sqrt_lower N ((Nat.le_max_right N0 16).trans hN)
  · exact hupper N ((Nat.le_max_left N0 16).trans hN)
