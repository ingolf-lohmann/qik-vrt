/- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
   Copyright 2026 Ingolf Lohmann. Control idea (keep the pot from boiling over):
   Ingolf Lohmann. Formalization contribution: Claude (Anthropic).
   Scope: abstract model of a quota with admission control, Lean 4 core only.
   See docs/QIKVRT_QUOTA_GOVERNOR_V1.md. -/

namespace QIKVRT.QuotaGovernor

/-- One request for admission: its real cost, at most `c`. -/
structure Req (c : Nat) where
  cost : Nat
  le   : cost ≤ c

/-- Remaining quota after a request. It runs only if `reserve + m * c` is left;
    `m` covers work that read the same value at the same moment. -/
def step {c : Nat} (reserve m : Nat) (r : Nat) (q : Req c) : Nat :=
  if reserve + m * c ≤ r then r - q.cost else r

def run {c : Nat} (reserve m : Nat) (r : Nat) (qs : List (Req c)) : Nat :=
  qs.foldl (step reserve m) r

/-- The governed class never touches the reserve, however many requests arrive. -/
theorem never_boils_over {c : Nat} (reserve m : Nat) (hm : 1 ≤ m) (qs : List (Req c)) :
    ∀ r, reserve ≤ r → reserve ≤ run reserve m r qs := by
  induction qs with
  | nil => intro r h; exact h
  | cons q qs ih =>
    intro r h
    refine ih _ ?_
    unfold step
    split
    · have h1 : 1 * c ≤ m * c := Nat.mul_le_mul_right c hm
      have := q.le
      omega
    · exact h

/-- `k ≤ m` simultaneous admissions on one reading still leave the reserve. -/
theorem simultaneous_safe {c : Nat} (reserve m r : Nat) (qs : List (Req c))
    (hk : qs.length ≤ m) (ha : reserve + m * c ≤ r) :
    reserve + (qs.map Req.cost).sum ≤ r := by
  have h : ∀ l : List (Req c), (l.map Req.cost).sum ≤ l.length * c := by
    intro l
    induction l with
    | nil => simp
    | cons q l ih =>
      have := q.le
      simp only [List.map_cons, List.sum_cons, List.length_cons, Nat.succ_mul]
      omega
  have h1 := h qs
  have h2 : qs.length * c ≤ m * c := Nat.mul_le_mul_right c hk
  omega

/-- After every release the full quota admits again: throttled, not lost. -/
theorem admitted_after_release {c : Nat} (limit reserve m : Nat)
    (hl : reserve + m * c ≤ limit) (q : Req c) :
    step reserve m limit q = limit - q.cost := by
  simp [step, hl]

/-- Total work in scaled units: every start causes at most `g / d` follow-ups. -/
def total (g d : Nat) : Nat → Nat → Nat
  | 0, x => x
  | n + 1, x => x + total g d n (x * g / d)

/-- Gain at most one half: a disturbance of size `x` never causes more than `2x`. -/
theorem half_gain_bounded (n : Nat) : ∀ x, total 1 2 n x ≤ 2 * x := by
  induction n with
  | zero => intro x; simp only [total]; omega
  | succ n ih =>
    intro x
    have := ih (x * 1 / 2)
    simp only [total]
    omega

/-- Gain two: the same disturbance outgrows every bound. -/
theorem double_gain_unbounded (n : Nat) : ∀ x, 2 ^ n * x ≤ total 2 1 n x := by
  induction n with
  | zero => intro x; simp [total]
  | succ n ih =>
    intro x
    have := ih (x * 2 / 1)
    simp only [total, Nat.div_one] at *
    rw [Nat.pow_succ, Nat.mul_assoc, Nat.mul_comm 2 x]
    omega

end QIKVRT.QuotaGovernor

#print axioms QIKVRT.QuotaGovernor.never_boils_over
#print axioms QIKVRT.QuotaGovernor.simultaneous_safe
#print axioms QIKVRT.QuotaGovernor.admitted_after_release
#print axioms QIKVRT.QuotaGovernor.half_gain_bounded
#print axioms QIKVRT.QuotaGovernor.double_gain_unbounded
