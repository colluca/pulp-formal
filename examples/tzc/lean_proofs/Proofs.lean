/-
Copyright 2026 ETH Zurich and University of Bologna.
Solderpad Hardware License, Version 0.51, see LICENSE for details.
SPDX-License-Identifier: SHL-0.51
-/
import Propositions
import SVCore.Lemmas

open SVCore

namespace Proofs

/-!
# `tzc`: its obligations, for every legal `Width`

The proofs of the propositions that `pulp-formal prepare dut` generates, for the design and the
spec of the tutorial (`docs/tutorial.md`), which explains them. They come in two parts: the
idea, which knows nothing of SystemVerilog, and its application to the generated programs.
-/

/-! ## The idea -/

/-- Among the bits `t` from `lo` to `hi - 1`, either there is a one (`found`), and `x` is the
position of the first, or there is none, and `x` can be anything. -/
def First (t : Nat → Bool) (lo hi : Nat) (found : Bool) (x : Nat) : Prop :=
  if found then lo ≤ x ∧ x < hi ∧ t x = true ∧ ∀ j, lo ≤ j → j < x → t j = false
  else ∀ j, lo ≤ j → j < hi → t j = false

/-- The first one of a single bit. -/
theorem First.single (t : Nat → Bool) (k : Nat) : First t k (k + 1) (t k) k := by
  grind [First]

/-- The first one of two neighbouring blocks: that of the lower block if it has a one, and that
of the upper block otherwise. -/
theorem First.merge {t : Nat → Bool} {lo mid hi : Nat} {f f' : Bool} {x x' : Nat}
    (lower : First t lo mid f x) (upper : First t mid hi f' x')
    (h1 : lo ≤ mid) (h2 : mid ≤ hi) :
    First t lo hi (f || f') (if f then x else x') := by
  grind [First]

/-- Zeros after a block do not change its first one. -/
theorem First.extend {t : Nat → Bool} {lo mid hi : Nat} {f : Bool} {x : Nat}
    (h : First t lo mid f x) (h1 : mid ≤ hi) (h2 : ∀ j, mid ≤ j → t j = false) :
    First t lo hi f x := by
  grind [First]

/-- There is only one first one. -/
theorem First.unique {t : Nat → Bool} {lo hi : Nat} {f f' : Bool} {x x' : Nat}
    (h : First t lo hi f x) (h' : First t lo hi f' x') : f = f' ∧ (f = true → x = x') := by
  grind [First]

/-- The number of the `k`-th node of level `l`, where level 0 is the root. -/
def node (l k : Nat) : Nat := 2 ^ l - 1 + k

theorem node_lower (l k : Nat) : node (l + 1) (2 * k) = 2 * node l k + 1 := by
  have := Nat.two_pow_pos l; unfold node; omega

theorem node_upper (l k : Nat) : node (l + 1) (2 * k + 1) = 2 * node l k + 2 := by
  have := Nat.two_pow_pos l; unfold node; omega

theorem node_lt {l k L : Nat} (hl : l < L) (hk : k < 2 ^ l) : node l k < 2 ^ L - 1 := by
  have := Nat.pow_le_pow_right (n := 2) (by omega) (show l + 1 ≤ L from hl)
  unfold node; omega

/-- A tree with `2^L` leaves finds the first one of the bits `t` at its leaves. -/
theorem tree {t : Nat → Bool} {found : Nat → Bool} {index : Nat → Nat} {L : Nat}
    (leaf_found : ∀ k, k < 2 ^ L → found (2 ^ L - 1 + k) = t k)
    (leaf_index : ∀ k, k < 2 ^ L → index (2 ^ L - 1 + k) = k)
    (node_found : ∀ n, n < 2 ^ L - 1 → found n = (found (2 * n + 1) || found (2 * n + 2)))
    (node_index : ∀ n, n < 2 ^ L - 1 →
      index n = if found (2 * n + 1) then index (2 * n + 1) else index (2 * n + 2)) :
    First t 0 (2 ^ L) (found 0) (index 0) := by
  -- Every node finds the first one of the `2^h` leaves below it, where `h` is its height.
  have block : ∀ h l k, l + h = L → k < 2 ^ l →
      First t (k * 2 ^ h) ((k + 1) * 2 ^ h) (found (node l k)) (index (node l k)) := by
    intro h
    induction h with
    | zero =>
      -- A leaf.
      intro l k hl hk
      obtain rfl : l = L := hl
      rw [node, leaf_found k hk, leaf_index k hk]
      simpa using First.single t k
    | succ h ih =>
      -- A node with two children, for which the claim holds by induction.
      intro l k hl hk
      have lower := ih (l + 1) (2 * k) (by omega) (by omega)
      have upper := ih (l + 1) (2 * k + 1) (by omega) (by omega)
      have both := lower.merge upper (Nat.mul_le_mul_right _ (by omega))
        (Nat.mul_le_mul_right _ (by omega))
      rw [node_lower, node_upper, ← node_found _ (node_lt (by omega) hk),
        ← node_index _ (node_lt (by omega) hk)] at both
      rw [show k * 2 ^ (h + 1) = 2 * k * 2 ^ h by grind,
        show (k + 1) * 2 ^ (h + 1) = (2 * k + 1 + 1) * 2 ^ h by grind]
      exact both
  -- The root is the node of height `L`.
  simpa [node] using block L 0 0 (by omega) (by omega)

/-! ## The generated programs

What remains is to show that the programs that sv2lean generates from the RTL and from the spec
find the first one, too. -/

/-! ### Loops -/

/-- A loop that writes the element `a + k` in iteration `k`. -/
theorem forUpLoop_writes {α β : Type} (get : α → Nat → β) (body : Nat → α → α)
    (a size : Nat) (v : Nat → β) (n : Nat)
    (h : ∀ k, k < n → ∀ s e, e < size →
      get (body k s) e = if e = a + k then v k else get s e) (s : α) (e : Nat) (he : e < size) :
    get (forUpLoop body n s) e = if a ≤ e ∧ e < a + n then v (e - a) else get s e := by
  induction n with
  | zero => rw [ite_eq_right (by omega)]; rfl
  | succ n ih =>
    rw [forUpLoop, h n (by omega) _ _ he, ih fun k hk => h k (by omega)]
    by_cases h1 : e = a + n
    · subst h1
      rw [ite_eq_left rfl, ite_eq_left (by omega), Nat.add_sub_cancel_left]
    · rw [ite_eq_right h1]
      by_cases h2 : a ≤ e ∧ e < a + n
      · rw [ite_eq_left h2, ite_eq_left (by omega)]
      · rw [ite_eq_right h2, ite_eq_right (by omega)]

/-- Once settled, signals satisfy the equations of their drivers, if no driver reads an element
at or below the one it writes. -/
theorem settled {α β : Type} (get : α → Nat → β) (drive : α → α) (n : Nat) (init : α)
    (h : ∀ m, m < n → ∀ x y, (∀ j, m < j → j < n → get x j = get y j) →
      get (drive x) m = get (drive y) m) (m : Nat) (hm : m < n) :
    get (Op.settle n init drive) m = get (drive (Op.settle n init drive)) m := by
  have steps : ∀ i m, m < n → n ≤ m + i →
      get (iterate drive i init) m = get (iterate drive (i + 1) init) m := by
    intro i
    induction i with
    | zero => intro m h1 h2; omega
    | succ i ih =>
      intro m h1 h2
      exact h m h1 _ _ fun j j1 j2 => ih j j2 (by omega)
  exact steps n m hm (by omega)

/-! ### Widths -/

/-- The legal values of `Width`. -/
theorem legal_iff (w : BitVec 32) :
    Gen.spec.prop.legal_width ⟨w⟩ = 1#1 ↔ 2 ≤ w.toNat ∧ w.toNat ≤ 2 ^ 30 := by
  have h : Op.pow2 32 true (Op.const 32 30) = 1073741824#32 := by decide
  rw [Gen.spec.prop.legal_width, h]
  by_cases a : 2 ≤ w.toNat <;> by_cases b : w.toNat ≤ 1073741824 <;>
    simp [BitVec.ule, a, b]

/-- The facts about a legal `Width` that the proof uses, with `L` for `NumLevels`. -/
structure Sizes (w : BitVec 32) (L : Nat) : Prop where
  levels : (Op.clog2 w).toNat = L
  pos : 0 < L
  width : 2 ≤ w.toNat
  fits : w.toNat ≤ 2 ^ L
  small : 2 ^ L ≤ 2 ^ 30

theorem sizes {w : BitVec 32} (h : 2 ≤ w.toNat ∧ w.toNat ≤ 2 ^ 30) :
    Sizes w (Op.clog2 w).toNat := by
  obtain ⟨c1, -, c3, c4⟩ := clog2_spec (w := w) (by omega)
  refine ⟨rfl, c1, h.1, c3, Nat.pow_le_pow_right (by omega) ?_⟩
  have := (Nat.pow_lt_pow_iff_right (a := 2) (by omega)).mp (Nat.lt_of_lt_of_le c4 h.2)
  omega

theorem Sizes.lt {w : BitVec 32} {L : Nat} (z : Sizes w L) : L < 2 ^ 31 := by
  have := Nat.lt_two_pow_self (n := L); have := z.small; omega

/-! ### The RTL -/

section Rtl
open Gen.dut
variable {p : Params} {L : Nat} (z : Sizes p.Width L)
include z

theorem in_width : W_in_i p = p.Width.toNat := by
  have := z.width; have := z.fits; have := z.small
  unfold W_in_i msb_in_i; exact rangeWidth_sub_one (by omega) (by omega)

theorem cnt_width : W_cnt_o p = L := by
  have h := z.levels; have := z.pos; have := z.lt
  unfold W_cnt_o msb_cnt_o NumLevels
  rw [← h]; exact rangeWidth_sub_one (by omega) (by omega)

theorem leaves : NumLeaves p = BitVec.ofNat 32 (2 ^ L) := by
  unfold NumLeaves NumLevels
  apply BitVec.eq_of_toNat_eq
  simp [Op.pow2, indexPos, BitVec.toNat_twoPow, z.levels]

theorem msb_found_eq : msb_found p = BitVec.ofNat 32 (2 * 2 ^ L - 2) := by
  have := z.small; have := Nat.two_pow_pos L
  unfold msb_found; rw [leaves z]
  apply BitVec.eq_of_toNat_eq
  simp [BitVec.toNat_sub, BitVec.toNat_mul]; omega

theorem found_width : W_found p = 2 * 2 ^ L - 1 := by
  have := z.small; have := Nat.two_pow_pos L
  unfold W_found; rw [msb_found_eq z]
  simp only [Op.rangeWidth, toInt_ofNat_32 _ (show 2 * 2 ^ L - 2 < 2 ^ 31 by omega)]
  simp; omega

theorem count_k_eq : count_k p = 2 ^ L := by
  have := z.small
  unfold count_k Op.forUpCount; rw [leaves z]; simp; omega

theorem count_n_eq : count_n p = 2 ^ L - 1 := by
  have := z.small; have := Nat.two_pow_pos L
  unfold count_n Op.forUpCount; rw [leaves z]
  simp only [Op.sub, Op.const, Bool.false_eq_true, ite_false]
  rw [ofNat_sub_one_32 _ (by omega)]; simp; omega

/-- The index of a leaf. -/
theorem leaf_eq (k : Nat) :
    Op.add (Op.sub (NumLeaves p) (Op.const 32 1)) (BitVec.ofNat 32 k) =
      BitVec.ofNat 32 (2 ^ L - 1 + k) := by
  rw [leaves z]; simp only [Op.add, Op.sub, Op.const]
  rw [ofNat_sub_one_32 _ (Nat.two_pow_pos L), ← BitVec.ofNat_add]

omit z in
/-- The index of a child. -/
theorem child_eq (n c : Nat) :
    Op.add (Op.mul (Op.const 32 2) (BitVec.ofNat 32 n)) (Op.const 32 c) =
      BitVec.ofNat 32 (2 * n + c) := by
  simp only [Op.add, Op.mul, Op.const]; rw [← BitVec.ofNat_mul, ← BitVec.ofNat_add]

omit z in
/-- The condition of the generate block `g_input`. -/
theorem g_input_eq (k : Nat) (hk : k < 2 ^ 32) :
    g_input p (BitVec.ofNat 32 k) = BitVec.ofBool (decide (k < p.Width.toNat)) := by
  simp only [g_input, Op.ult, BitVec.ult, BitVec.toNat_ofNat, Nat.mod_eq_of_lt hk]

/-- The drivers of `found`, as in `run`. -/
def foundDrive (p : Params) (a : BitVec (W_in_i p)) (x : BitVec (W_found p)) :
    BitVec (W_found p) :=
  Op.forUp (count_n p)
    (Op.forUp (count_k p) x fun k s =>
      Op.mux (g_input p k)
        (Op.bitWrite false s (Op.add (Op.sub (NumLeaves p) (Op.const 32 1)) k)
          (Op.bitRead true a k))
        (Op.bitWrite false s (Op.add (Op.sub (NumLeaves p) (Op.const 32 1)) k) (Op.const 1 0)))
    fun n s => Op.bitWrite true s n
      (Op.or (Op.bitRead true x (Op.add (Op.mul (Op.const 32 2) n) (Op.const 32 1)))
        (Op.bitRead true x (Op.add (Op.mul (Op.const 32 2) n) (Op.const 32 2))))

/-- The drivers of `index`, as in `run`. -/
def indexDrive (p : Params) (found : BitVec (W_found p)) (x : BitVec (W_index p)) :
    BitVec (W_index p) :=
  Op.forUp (count_n p)
    (Op.forUp (count_k p) x fun k s =>
      Op.elemWrite false s (Op.add (Op.sub (NumLeaves p) (Op.const 32 1)) k)
        (Op.sresize (W_cnt_o p) (Op.sresize ((NumLevels p).toNat) k)))
    fun n s => Op.elemWrite true s n
      (Op.mux (Op.bitRead true found (Op.add (Op.mul (Op.const 32 2) n) (Op.const 32 1)))
        (Op.elemRead (W_cnt_o p) true x (Op.add (Op.mul (Op.const 32 2) n) (Op.const 32 1)))
        (Op.elemRead (W_cnt_o p) true x (Op.add (Op.mul (Op.const 32 2) n) (Op.const 32 2))))

omit z in
theorem run_eq (a : BitVec (W_in_i p)) (c : Choices p) :
    let found := Op.settle (W_found p) c.found (foundDrive p a)
    let index := Op.settle (W_found p) c.index (indexDrive p found)
    (run p ⟨a⟩ c).out =
      ⟨Op.elemRead (W_cnt_o p) true index (Op.const 32 0), Op.not (Op.slice 0 1 found)⟩ := rfl

/-- What the drivers of `found` give for node `m`. A leaf beyond the input is 0, as is a bit of
`a` beyond its width. -/
theorem foundDrive_eq (a : BitVec (W_in_i p)) (x : BitVec (W_found p)) (m : Nat)
    (hm : m < W_found p) :
    (foundDrive p a x).getLsbD m =
      if m < 2 ^ L - 1 then x.getLsbD (2 * m + 1) || x.getLsbD (2 * m + 2)
      else a.getLsbD (m - (2 ^ L - 1)) := by
  have hs := z.small; have hp := Nat.two_pow_pos L; have hf := found_width z
  unfold foundDrive Op.forUp
  rw [forUpLoop_writes BitVec.getLsbD _ 0 (W_found p)
      (fun n => x.getLsbD (2 * n + 1) || x.getLsbD (2 * n + 2)) _ ?nodes _ m hm,
    forUpLoop_writes BitVec.getLsbD _ (2 ^ L - 1) (W_found p) a.getLsbD _ ?leaves _ m hm,
    count_n_eq z, count_k_eq z]
  case nodes =>
    intro n hn s e he
    rw [count_n_eq z] at hn
    dsimp only
    rw [child_eq, child_eq, bitWrite_ofNat_32 _ _ (by omega), bitRead_ofNat_32 _ _ (by omega),
      bitRead_ofNat_32 _ _ (by omega), getLsbD_setBit _ _ _ _ he, Nat.zero_add]
    simp
  case leaves =>
    intro k hk s e he
    rw [count_k_eq z] at hk
    dsimp only
    rw [leaf_eq z, bitWrite_unsigned, bitWrite_unsigned, bitRead_ofNat_32 _ _ (by omega),
      BitVec.toNat_ofNat, Nat.mod_eq_of_lt (show 2 ^ L - 1 + k < 2 ^ 32 by omega)]
    rw [g_input_eq k (by omega)]
    by_cases h : k < p.Width.toNat
    · simp [h, getLsbD_setBit _ _ _ _ he]
    · rw [BitVec.getLsbD_of_ge a k (by rw [in_width z]; omega)]
      simp [h, getLsbD_setBit _ _ _ _ he]
  by_cases h : m < 2 ^ L - 1
  · rw [ite_eq_left (by omega), ite_eq_left h]; rfl
  · rw [ite_eq_right (by omega), ite_eq_left (by omega), ite_eq_right h]

/-- What the drivers of `index` give for node `m`. -/
theorem indexDrive_eq (found : BitVec (W_found p)) (x : BitVec (W_index p)) (m : Nat)
    (hm : m < W_found p) :
    elemAt (W_cnt_o p) (indexDrive p found x) m =
      if m < 2 ^ L - 1 then
        if found.getLsbD (2 * m + 1) then elemAt (W_cnt_o p) x (2 * m + 1)
        else elemAt (W_cnt_o p) x (2 * m + 2)
      else BitVec.ofNat _ (m - (2 ^ L - 1)) := by
  have hs := z.small; have hp := Nat.two_pow_pos L; have hf := found_width z
  have hc := cnt_width z
  have hL : L ≤ 32 := by
    have := (Nat.pow_le_pow_iff_right (a := 2) (by omega)).mp hs; omega
  have write : ∀ (s : BitVec (W_index p)) (i e : Nat) (v : BitVec (W_cnt_o p)), e < W_found p →
      elemAt (W_cnt_o p) (setElem s i v) e = if e = i then v else elemAt (W_cnt_o p) s e := by
    intro s i e v he
    split
    · next h =>
      subst h; apply elemAt_setElem_self
      unfold W_index; rw [← Nat.succ_mul]; exact Nat.mul_le_mul_right _ he
    · next h => exact elemAt_setElem_ne _ _ _ _ h
  unfold indexDrive Op.forUp
  rw [forUpLoop_writes (elemAt (W_cnt_o p)) _ 0 (W_found p)
      (fun n => if found.getLsbD (2 * n + 1) then elemAt (W_cnt_o p) x (2 * n + 1)
        else elemAt (W_cnt_o p) x (2 * n + 2)) _ ?nodes _ m hm,
    forUpLoop_writes (elemAt (W_cnt_o p)) _ (2 ^ L - 1) (W_found p) (BitVec.ofNat _) _ ?leaves
      _ m hm,
    count_n_eq z, count_k_eq z]
  case nodes =>
    intro n hn s e he
    rw [count_n_eq z] at hn
    dsimp only
    rw [child_eq, child_eq, elemWrite_ofNat_32 _ _ (by omega), bitRead_ofNat_32 _ _ (by omega),
      elemRead_ofNat_32 _ _ _ (by omega), elemRead_ofNat_32 _ _ _ (by omega), write _ _ _ _ he,
      Nat.zero_add]
    simp
  case leaves =>
    intro k hk s e he
    rw [count_k_eq z] at hk
    dsimp only
    have hl : (NumLevels p).toNat = L := z.levels
    have v : Op.sresize (W_cnt_o p) (Op.sresize (NumLevels p).toNat (BitVec.ofNat 32 k)) =
        BitVec.ofNat (W_cnt_o p) k := by
      rw [hc, hl]
      simp only [Op.sresize]
      rw [BitVec.signExtend_eq_setWidth_of_le _ hL,
        BitVec.signExtend_eq_setWidth_of_le _ (Nat.le_refl _)]
      apply BitVec.eq_of_toNat_eq
      simp only [BitVec.toNat_setWidth, BitVec.toNat_ofNat, Nat.mod_mod]
      rw [Nat.mod_eq_of_lt (show k < 2 ^ 32 by omega)]
    have e' : Op.elemWrite false s (BitVec.ofNat 32 (2 ^ L - 1 + k)) (BitVec.ofNat (W_cnt_o p) k) =
        setElem s (BitVec.ofNat 32 (2 ^ L - 1 + k)).toNat (BitVec.ofNat (W_cnt_o p) k) := rfl
    rw [leaf_eq z, v, e', BitVec.toNat_ofNat,
      Nat.mod_eq_of_lt (show 2 ^ L - 1 + k < 2 ^ 32 by omega), write _ _ _ _ he]
  by_cases h : m < 2 ^ L - 1
  · rw [ite_eq_left (by omega), ite_eq_left h]; rfl
  · rw [ite_eq_right (by omega), ite_eq_left (by omega), ite_eq_right h]

/-- The RTL computes the first one of its input. -/
theorem rtl_correct (a : BitVec (W_in_i p)) (c : Choices p) :
    First a.getLsbD 0 (2 ^ L) (!(run p ⟨a⟩ c).out.empty_o.getLsbD 0)
      (run p ⟨a⟩ c).out.cnt_o.toNat := by
  have hs := z.small; have hp := Nat.two_pow_pos L; have hf := found_width z
  have e := run_eq a c
  dsimp only at e
  rw [e]
  -- The signals satisfy the equations of their drivers.
  have found := settled BitVec.getLsbD (foundDrive p a) (W_found p) c.found (by
    intro m hm x y h
    rw [foundDrive_eq z _ _ m hm, foundDrive_eq z _ _ m hm]
    split
    · rw [h (2 * m + 1) (by omega) (by omega), h (2 * m + 2) (by omega) (by omega)]
    · rfl)
  generalize Op.settle (W_found p) c.found (foundDrive p a) = f at found ⊢
  have index := settled (elemAt (W_cnt_o p)) (indexDrive p f) (W_found p) c.index (by
    intro m hm x y h
    rw [indexDrive_eq z _ _ m hm, indexDrive_eq z _ _ m hm]
    split
    · rw [h (2 * m + 1) (by omega) (by omega), h (2 * m + 2) (by omega) (by omega)]
    · rfl)
  generalize Op.settle (W_found p) c.index (indexDrive p f) = x at index ⊢
  -- So they are the tree.
  have main := tree (t := a.getLsbD) (found := f.getLsbD)
    (index := fun n => (elemAt (W_cnt_o p) x n).toNat) (L := L)
    (fun k hk => by
      rw [found _ (by omega), foundDrive_eq z _ _ _ (by omega), ite_eq_right (by omega),
        Nat.add_sub_cancel_left])
    (fun k hk => by
      rw [index _ (by omega), indexDrive_eq z _ _ _ (by omega), ite_eq_right (by omega),
        Nat.add_sub_cancel_left, BitVec.toNat_ofNat, cnt_width z, Nat.mod_eq_of_lt hk])
    (fun n hn => by
      rw [found n (by omega), foundDrive_eq z _ _ n (by omega), ite_eq_left hn])
    (fun n hn => by
      rw [index n (by omega), indexDrive_eq z _ _ n (by omega), ite_eq_left hn]
      exact apply_ite BitVec.toNat _ _ _)
  have h1 : (!(Op.not (Op.slice 0 1 f)).getLsbD 0) = f.getLsbD 0 := by simp
  have h2 : Op.elemRead (W_cnt_o p) true x (Op.const 32 0) = elemAt (W_cnt_o p) x 0 :=
    elemRead_ofNat_32 _ x 0 (by omega)
  dsimp only
  rw [h1, h2]
  exact main

/-- Every index is in range, every node has one driver, and the nodes form no loop. -/
theorem rtl_wf : wf p := by
  have hs := z.small; have hp := Nat.two_pow_pos L; have hf := found_width z
  have hw := z.width; have hfit := z.fits
  have leaf_pos : ∀ k, k < 2 ^ L →
      position false (BitVec.ofNat 32 (2 ^ L - 1 + k)) = 2 ^ L - 1 + k :=
    fun k hk => by
      show (BitVec.ofNat 32 _).toNat = _
      rw [BitVec.toNat_ofNat]; exact Nat.mod_eq_of_lt (by omega)
  have leaf_in : ∀ k, k < 2 ^ L →
      inRange (W_found p) 32 false (BitVec.ofNat 32 (2 ^ L - 1 + k)) := fun k hk => by
    rw [inRange_unsigned, BitVec.toNat_ofNat, Nat.mod_eq_of_lt (by omega)]; omega
  unfold wf
  simp only [leaf_eq z, child_eq, count_k_eq z, count_n_eq z]
  refine ⟨rangeDesc_sub_one (by omega) (by omega), fun k hk hg => ?_, ?_,
    fun k hk _ => leaf_in k hk, fun k hk _ => leaf_in k hk,
    fun n hn => inRange_ofNat_32 (by omega) (by omega),
    fun n hn => inRange_ofNat_32 (by omega) (by omega),
    fun n hn => inRange_ofNat_32 (by omega) (by omega), ?_, ?_, ?_, ?_, leaf_in, ?_,
    inRange_ofNat_32 (k := 0) (by omega) (by omega)⟩
  · have : k < p.Width.toNat := by
      rwa [g_input_eq k (by omega), ofBool_decide_eq_one] at hg
    exact inRange_ofNat_32 (by rw [in_width z]; exact this) (by rw [in_width z]; omega)
  · rw [msb_found_eq z]
    simp only [rangeDesc, toInt_ofNat_32 _ (show 2 * 2 ^ L - 2 < 2 ^ 31 by omega)]; simp
  · refine ⟨fun e => if e < 2 ^ L - 1 then [2, e] else
      if e - (2 ^ L - 1) < p.Width.toNat then [0, e - (2 ^ L - 1)] else [1, e - (2 ^ L - 1)],
      fun k hk hg => ?_, fun k hk hg => ?_, fun n hn => ?_⟩
    · have : k < p.Width.toNat := by rwa [g_input_eq k (by omega), ofBool_decide_eq_one] at hg
      dsimp only
      rw [leaf_pos k hk, ite_eq_right (by omega), Nat.add_sub_cancel_left, ite_eq_left this]
    · have : ¬ k < p.Width.toNat := fun h => by
        rw [g_input_eq k (by omega), decide_eq_true h] at hg; cases hg
      dsimp only
      rw [leaf_pos k hk, ite_eq_right (by omega), Nat.add_sub_cancel_left, ite_eq_right this]
    · dsimp only
      rw [position_ofNat_32 n (by omega), ite_eq_left hn]
  · refine ⟨fun e => 2 * 2 ^ L - e, fun n hn => ?_, fun n hn => ?_⟩ <;> dsimp only <;>
      rw [position_ofNat_32 _ (by omega), position_ofNat_32 _ (by omega)] <;> omega
  · rw [msb_found_eq z]
    simp only [partSelectOk, rangeDesc, toInt_ofNat_32 _ (show 2 * 2 ^ L - 2 < 2 ^ 31 by omega)]
    simp
  · show 0 < (Op.clog2 p.Width).toNat
    rw [z.levels]; exact z.pos
  · refine ⟨fun e => if e < 2 ^ L - 1 then [1, e] else [0, e - (2 ^ L - 1)],
      fun k hk => ?_, fun n hn => ?_⟩
    · dsimp only
      rw [leaf_pos k hk, ite_eq_right (by omega), Nat.add_sub_cancel_left]
    · dsimp only
      rw [position_ofNat_32 n (by omega), ite_eq_left hn]

end Rtl

/-! ### The spec -/

section Spec
open Gen.spec
variable {q : Params} {L : Nat} (z : Sizes q.Width L)
include z

theorem spec_widths : W_in_i q = q.Width.toNat ∧ W_cnt_o q = L :=
  ⟨in_width (p := ⟨q.Width⟩) z ▸ by unfold W_in_i Gen.dut.W_in_i; rfl,
    cnt_width (p := ⟨q.Width⟩) z ▸ by unfold W_cnt_o Gen.dut.W_cnt_o; rfl⟩

/-- An iteration of the loop, as in `run`, on `empty_o` and `cnt_o`. -/
def specStep (q : Params) (a : BitVec (W_in_i q)) (i : BitVec 32)
    (s : BitVec 1 × BitVec (W_cnt_o q)) : BitVec 1 × BitVec (W_cnt_o q) :=
  let cond := Op.and s.1 (Op.bitRead false a i)
  (Op.mux cond (Op.const 1 0) s.1,
    Op.mux cond (Op.resize (W_cnt_o q) (Op.resize (NumLevels q).toNat i)) s.2)

omit z in
theorem spec_run_eq (a : BitVec (W_in_i q)) :
    let s := Op.forUp (count_i q) (Op.const 1 1, Op.const (W_cnt_o q) 0)
      (specStep q a)
    (run q ⟨a⟩ ⟨⟩).out =
      ⟨s.2, Op.resize (W_cnt_o q) (Op.replicate (NumLevels q).toNat (Op.not s.1)), s.1⟩ := rfl

/-- The spec computes the first one of its input: after `i` iterations, that of its first `i`
bits. -/
theorem spec_correct (a : BitVec (W_in_i q)) :
    First a.getLsbD 0 (2 ^ L) (!(run q ⟨a⟩ ⟨⟩).out.empty_o.getLsbD 0)
      (run q ⟨a⟩ ⟨⟩).out.cnt_o.toNat := by
  obtain ⟨hi, hc⟩ := spec_widths z
  have hs := z.small; have hf := z.fits; have hp := Nat.two_pow_pos L
  have loop := forUpLoop_inv (fun k s => specStep q a (BitVec.ofNat 32 k) s)
    (fun i s => First a.getLsbD 0 i (!s.1.getLsbD 0) s.2.toNat) q.Width.toNat
    (Op.const 1 1, Op.const (W_cnt_o q) 0)
    (by simp [First])
    (fun i hlt ⟨empty, cnt⟩ h => by
      have next := h.merge (First.single a.getLsbD i) (by omega) (by omega)
      have hv : (Op.resize (W_cnt_o q) (Op.resize (NumLevels q).toNat (BitVec.ofNat 32 i))).toNat =
          i := by
        rw [hc, show (NumLevels q).toNat = L from z.levels]
        simp only [Op.resize, BitVec.toNat_setWidth, BitVec.toNat_ofNat, Nat.mod_mod]
        rw [Nat.mod_eq_of_lt (show i < 2 ^ 32 by omega), Nat.mod_eq_of_lt (by omega)]
      dsimp only at h next ⊢
      rw [specStep, bitRead_unsigned, BitVec.toNat_ofNat,
        Nat.mod_eq_of_lt (show i < 2 ^ 32 by omega)]
      generalize Op.resize (W_cnt_o q) _ = new at hv ⊢
      rcases bv1_cases empty with rfl | rfl <;> cases hb : a.getLsbD i <;> rw [hb] at next
      · simpa using next
      · simpa using next
      · simpa [First] using next
      · simpa [hv] using next)
  have e := spec_run_eq a
  dsimp only [Op.forUp] at e
  rw [e, show count_i q = q.Width.toNat from rfl]
  -- There is no one beyond the input.
  generalize forUpLoop _ _ _ = s at loop ⊢
  exact loop.extend hf fun j h => BitVec.getLsbD_of_ge a j (by omega)

omit z in
/-- If there is no one, the spec leaves `cnt_o` free. -/
theorem spec_care (a : BitVec (W_in_i q)) (h : (run q ⟨a⟩ ⟨⟩).out.empty_o = 1#1) :
    (run q ⟨a⟩ ⟨⟩).out.cnt_o_care = 0 := by
  have e := spec_run_eq a
  dsimp only at e
  rw [e] at h ⊢
  dsimp only at h ⊢
  rw [h]
  apply BitVec.eq_of_getLsbD_eq
  intro i hi
  simp [BitVec.getLsbD_replicate]

theorem spec_wf : wf q := by
  obtain ⟨hi, hc⟩ := spec_widths z
  have := z.width; have := z.fits; have := z.small
  refine ⟨rangeDesc_sub_one (by omega) (by omega), fun i h => ?_, ?_⟩
  · have h : i < q.Width.toNat := h
    rw [inRange_unsigned, hi, BitVec.toNat_ofNat]; omega
  · show 0 < (Op.clog2 q.Width).toNat
    rw [z.levels]; exact z.pos

end Spec

/-! ### The statements -/

theorem domain : Propositions.domain := fun _ hl =>
  ⟨spec_wf (sizes ((legal_iff _).mp hl)), ⟨0⟩, ⟨⟩, rfl⟩

theorem legal_nonempty : Propositions.legal_nonempty :=
  have h : Gen.pf_domain.prop.i_spec.legal_width ⟨2#32⟩ = 1#1 := (legal_iff _).mpr (by decide)
  ⟨⟨2#32⟩, h, domain _ h⟩

theorem domain_determinism : Propositions.domain_determinism := fun p hl =>
  have w := spec_wf (q := ⟨p.Width⟩) (sizes ((legal_iff _).mp hl))
  ⟨⟨w, w⟩, hl⟩

theorem determinism : Propositions.determinism := fun p ⟨hl, _⟩ =>
  have w := spec_wf (q := ⟨p.Width⟩) (sizes ((legal_iff _).mp hl))
  ⟨⟨w, w⟩, fun _ _ => (ofBool_beq_eq_one _ _).mpr rfl⟩

theorem conformance : Propositions.conformance := by
  intro p hl
  have z := sizes ((legal_iff _).mp hl)
  refine ⟨⟨rtl_wf (p := ⟨p.Width⟩) z, spec_wf (q := ⟨p.Width⟩) z⟩, fun i c => ?_⟩
  -- Both are the first one of the same input, so they are equal, if there is a one.
  have rtl := rtl_correct (p := ⟨p.Width⟩) z (Op.resize _ i.in_in_i)
    ⟨c.i_dut__found, c.i_dut__index⟩
  have spec := spec_correct (q := ⟨p.Width⟩) z (Op.resize _ i.in_in_i)
  have input : (Op.resize (Gen.dut.W_in_i ⟨p.Width⟩) i.in_in_i).getLsbD =
      (Op.resize (Gen.spec.W_in_i ⟨p.Width⟩) i.in_in_i).getLsbD := by
    rw [in_width (p := ⟨p.Width⟩) z, (spec_widths (q := ⟨p.Width⟩) z).1]
  rw [input] at rtl
  obtain ⟨he, hx⟩ := rtl.unique spec
  constructor
  · refine (ofBool_beq_eq_one _ _).mpr ?_
    rcases bv1_cases (Gen.spec.run ⟨p.Width⟩ ⟨Op.resize _ i.in_in_i⟩ ⟨⟩).out.empty_o with h | h
    · have hx := hx (by rw [he, h]; rfl)
      refine congrArg (Op.and · _) (BitVec.eq_of_toNat_eq ?_)
      simp only [Op.resize, BitVec.toNat_setWidth]
      exact congrArg (· % _) hx
    · have care := spec_care (q := ⟨p.Width⟩) _ h
      simp only [Gen.pf_conformance.i_spec.params, care]
      simp
  · refine (ofBool_beq_eq_one _ _).mpr (BitVec.eq_of_getLsbD_eq fun j hj => ?_)
    obtain rfl : j = 0 := by omega
    exact Bool.not_inj he

end Proofs
