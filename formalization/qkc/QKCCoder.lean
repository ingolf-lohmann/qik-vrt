/-
SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
Commercial use is not licensed without a separate written agreement from the rights holder.

QKC1 binary arithmetic coder: the step that every implementation shares
(tools/qikvrt_codec.py, src/qkc.c, rtl/qkc/qkc_encoder.v, rtl/qkc/vhdl/qkc_encoder.vhd).
Lean 4 core only, no Mathlib, no axioms beyond the kernel's.

  x1, x2   the current interval [x1, x2] of 32-bit codes
  p        probability of a 1 bit, 1 .. 65535 of 65536 (the model's output)
  xmid     x1 + mul16 (x2 - x1) p
  bit 1 -> [x1, xmid],  bit 0 -> [xmid + 1, x2]
-/

namespace QKC

/-- The coder's product, written as the C core and the RTL compute it:
no partial product wider than 32 bits. -/
def mul16 (r p : Nat) : Nat := (r / 65536) * p + (r % 65536) * p / 65536

/-- Theorem 1: `mul16` is exactly floor (r * p / 65536). -/
theorem mul16_exact (r p : Nat) : mul16 r p = r * p / 65536 := by
  unfold mul16
  have h : r * p = (r % 65536) * p + 65536 * ((r / 65536) * p) := by
    have := Nat.mod_add_div r 65536
    calc r * p = ((r % 65536) + 65536 * (r / 65536)) * p := by rw [this]
      _ = (r % 65536) * p + 65536 * ((r / 65536) * p) := by
        rw [Nat.add_mul, Nat.mul_assoc]
  rw [h, Nat.add_mul_div_left _ _ (by decide : 0 < 65536)]
  omega

/-- Its partial products stay below 2^32 for 32-bit ranges and 16-bit p. -/
theorem mul16_partials_32bit (r p : Nat) (hr : r < 2 ^ 32) (hp : p < 65536) :
    (r / 65536) * p < 2 ^ 32 ∧ (r % 65536) * p < 2 ^ 32 := by
  have h1 : r / 65536 < 65536 := by
    apply Nat.div_lt_of_lt_mul; simpa using hr
  have h2 : r % 65536 < 65536 := Nat.mod_lt _ (by decide)
  constructor
  · calc (r / 65536) * p ≤ 65535 * 65535 := Nat.mul_le_mul (by omega) (by omega)
      _ < 2 ^ 32 := by decide
  · calc (r % 65536) * p ≤ 65535 * 65535 := Nat.mul_le_mul (by omega) (by omega)
      _ < 2 ^ 32 := by decide

def xmid (x1 x2 p : Nat) : Nat := x1 + mul16 (x2 - x1) p

/-- Theorem 2: for every admissible probability the split point lies inside
the interval and leaves both halves non-empty: no symbol can be lost. -/
theorem split_inside (x1 x2 p : Nat) (h : x1 < x2) (hp : p < 65536) :
    x1 ≤ xmid x1 x2 p ∧ xmid x1 x2 p < x2 := by
  unfold xmid
  rw [mul16_exact]
  constructor
  · omega
  · have hlt : (x2 - x1) * p / 65536 < x2 - x1 := by
      apply Nat.div_lt_of_lt_mul
      have hm : (x2 - x1) * p < (x2 - x1) * 65536 :=
        Nat.mul_lt_mul_of_pos_left hp (by omega)
      omega
    omega

/-- The interval after coding one bit. -/
def step (x1 x2 p : Nat) (bit : Bool) : Nat × Nat :=
  if bit then (x1, xmid x1 x2 p) else (xmid x1 x2 p + 1, x2)

/-- The successor interval is a non-empty part of the old one. -/
theorem step_nested (x1 x2 p : Nat) (b : Bool) (h : x1 < x2) (hp : p < 65536) :
    x1 ≤ (step x1 x2 p b).1 ∧ (step x1 x2 p b).1 ≤ (step x1 x2 p b).2 ∧
      (step x1 x2 p b).2 ≤ x2 := by
  have := split_inside x1 x2 p h hp
  cases b <;> simp [step] <;> omega

/-- Theorem 3: the decoder recovers the bit. Any code value x that lies in
the successor interval chosen for `bit` gives back exactly that bit by the
decoder's single comparison x ≤ xmid. -/
theorem decode_recovers (x1 x2 p x : Nat) (bit : Bool)
    (hx : (step x1 x2 p bit).1 ≤ x ∧ x ≤ (step x1 x2 p bit).2) :
    decide (x ≤ xmid x1 x2 p) = bit := by
  cases bit <;> simp [step] at hx <;> simp <;> omega

/-- Theorem 4: emitting the common top byte keeps the interval ordered and
32-bit. If x1 and x2 agree in bits 31..24, the shifted pair
(x1 * 256 mod 2^32, x2 * 256 mod 2^32 + 255) is again an ordered interval. -/
theorem shift_keeps_order (x1 x2 : Nat) (h : x1 ≤ x2)
    (htop : x1 / 16777216 = x2 / 16777216) :
    x1 * 256 % 2 ^ 32 < x2 * 256 % 2 ^ 32 + 255 + 1 ∧ x2 * 256 % 2 ^ 32 + 255 < 2 ^ 32 := by
  have e1 := Nat.mod_add_div x1 16777216
  have e2 := Nat.mod_add_div x2 16777216
  have l1 : x1 % 16777216 < 16777216 := Nat.mod_lt _ (by decide)
  have l2 : x2 % 16777216 < 16777216 := Nat.mod_lt _ (by decide)
  have m1 : x1 * 256 % 2 ^ 32 = (x1 % 16777216) * 256 := by
    rw [show 2 ^ 32 = 16777216 * 256 by decide]
    conv => lhs; rw [← e1]
    have hs : (x1 % 16777216 + 16777216 * (x1 / 16777216)) * 256
        = x1 % 16777216 * 256 + (x1 / 16777216) * (16777216 * 256) := by
      rw [Nat.add_mul, Nat.mul_comm 16777216 (x1 / 16777216), Nat.mul_assoc]
    rw [hs, Nat.add_mul_mod_self_right, Nat.mod_eq_of_lt (by omega)]
  have m2 : x2 * 256 % 2 ^ 32 = (x2 % 16777216) * 256 := by
    rw [show 2 ^ 32 = 16777216 * 256 by decide]
    conv => lhs; rw [← e2]
    have hs : (x2 % 16777216 + 16777216 * (x2 / 16777216)) * 256
        = x2 % 16777216 * 256 + (x2 / 16777216) * (16777216 * 256) := by
      rw [Nat.add_mul, Nat.mul_comm 16777216 (x2 / 16777216), Nat.mul_assoc]
    rw [hs, Nat.add_mul_mod_self_right, Nat.mod_eq_of_lt (by omega)]
  rw [m1, m2]
  omega

/-- The probability the model hands to the coder is always admissible. -/
def clamp16 (p : Nat) : Nat := if p < 1 then 1 else if p > 65535 then 65535 else p

theorem clamp16_admissible (p : Nat) : 1 ≤ clamp16 p ∧ clamp16 p < 65536 := by
  unfold clamp16; split <;> (try split) <;> omega

end QKC
