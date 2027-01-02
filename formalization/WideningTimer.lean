/- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
   Copyright 2026 Ingolf Lohmann. Idea of the self-rearming, widening timer:
   Ingolf Lohmann. Formalization contribution: Claude (Anthropic).
   Scope: abstract model of a timer. Time is a natural number (e.g. seconds)
   since the wait began. Lean 4 core only. -/

namespace QIKVRT.WideningTimer

/-- Probe times for arbitrary gaps; the first probe is immediate. -/
def at_ (gap : Nat → Nat) : Nat → Nat
  | 0 => 0
  | n + 1 => at_ gap n + gap n

/-- Doubling gaps `b, 2b, 4b, ...`. -/
def doubling (b : Nat) : Nat → Nat := fun n => b * 2 ^ n

/-- An event that stays visible once it has happened (durable state). -/
def Persistent (P : Nat → Prop) : Prop := ∀ s t, s ≤ t → P s → P t

/-! ## 1. Nothing durable is lost -/

theorem at_ge {gap : Nat → Nat} (hg : ∀ n, 1 ≤ gap n) (n : Nat) : n ≤ at_ gap n := by
  induction n with
  | zero => exact Nat.zero_le _
  | succ n ih => have := hg n; simp only [at_]; omega

/-- However fast the gaps grow, every durable event is seen by some probe. -/
theorem never_lost {gap : Nat → Nat} (hg : ∀ n, 1 ≤ gap n) {P : Nat → Prop}
    (hp : Persistent P) {e : Nat} (he : P e) : ∃ n, P (at_ gap n) :=
  ⟨e, hp _ _ (at_ge hg e) he⟩

/-- The first probe at or after `e` comes at most one gap after its predecessor. -/
theorem first_probe {gap : Nat → Nat} (hg : ∀ n, 1 ≤ gap n) (e : Nat) (he : 0 < e) :
    ∃ n, at_ gap n < e ∧ e ≤ at_ gap (n + 1) := by
  have key : ∀ k, e ≤ at_ gap k → ∃ n, at_ gap n < e ∧ e ≤ at_ gap (n + 1) := by
    intro k
    induction k with
    | zero => intro h; simp only [at_] at h; omega
    | succ k ih =>
      intro h
      by_cases h' : e ≤ at_ gap k
      · exact ih h'
      · exact ⟨k, by omega, h⟩
  exact key e (at_ge hg e)

/-! ## 2. Delay is proportional to the time already waited -/

theorem doubling_closed (b n : Nat) : at_ (doubling b) n + b = b * 2 ^ n := by
  induction n with
  | zero => simp [at_]
  | succ n ih =>
    simp only [at_, doubling, Nat.pow_succ, ← Nat.mul_assoc] at *
    omega

/-- Near events are found quickly, far ones proportionally later:
    detected no later than `2e + b`. -/
theorem detection_bound (b : Nat) (hb : 1 ≤ b) (e : Nat) :
    ∃ n, e ≤ at_ (doubling b) n ∧ at_ (doubling b) n ≤ 2 * e + b := by
  by_cases he : 0 < e
  · obtain ⟨n, h1, h2⟩ := first_probe (gap := doubling b)
      (fun n => Nat.mul_pos hb (Nat.pow_pos (by omega))) e he
    refine ⟨n + 1, h2, ?_⟩
    have := doubling_closed b n
    simp only [at_, doubling]
    omega
  · exact ⟨0, by omega, by simp [at_]⟩

/-- With a ceiling `m` on the gaps the delay is at most `m`, at linear cost. -/
theorem capped_bound {gap : Nat → Nat} (hg : ∀ n, 1 ≤ gap n) {m : Nat}
    (hm : ∀ n, gap n ≤ m) (e : Nat) (he : 0 < e) :
    ∃ n, e ≤ at_ gap n ∧ at_ gap n ≤ e + m := by
  obtain ⟨n, h1, h2⟩ := first_probe hg e he
  have := hm n
  exact ⟨n + 1, h2, by simp only [at_]; omega⟩

/-! ## 3. Cost grows only logarithmically with the horizon -/

/-- If probe `n` lies within horizon `T`, then `2^n ≤ T + 1`. -/
theorem probes_logarithmic (b : Nat) (hb : 1 ≤ b) {n T : Nat}
    (h : at_ (doubling b) n ≤ T) : 2 ^ n ≤ T + 1 := by
  have h1 := doubling_closed b n
  have hp : 1 ≤ 2 ^ n := Nat.pow_pos (by omega)
  obtain ⟨c, rfl⟩ : ∃ c, b = c + 1 := ⟨b - 1, by omega⟩
  obtain ⟨p, hp'⟩ : ∃ p, 2 ^ n = p + 1 := ⟨2 ^ n - 1, by omega⟩
  rw [hp'] at h1 ⊢
  have h2 : (c + 1) * (p + 1) = c * p + p + (c + 1) := by
    rw [Nat.mul_add, Nat.add_mul]; omega
  omega

/-! ## 4. Durability is necessary -/

/-- A signal that is visible only for a moment can be missed by every probe. -/
theorem transient_can_be_lost :
    ∃ P : Nat → Prop, (∃ e, P e) ∧ ∀ n, ¬ P (at_ (doubling 1) n) := by
  refine ⟨fun t => t = 2, ⟨2, rfl⟩, ?_⟩
  intro n h
  have := doubling_closed 1 n
  match n with
  | 0 => simp [at_] at h
  | 1 => simp [at_, doubling] at h
  | n + 2 =>
    have hp : 1 ≤ 2 ^ n := Nat.pow_pos (by omega)
    simp only [Nat.pow_succ] at this
    omega

/-! ## 5. Rearm first, then work -/

/-- `crash n = true`: the program dies during the work of firing `n`. -/
def armed (rearmFirst : Bool) (crash : Nat → Bool) : Nat → Bool
  | 0 => true
  | n + 1 => armed rearmFirst crash n && (rearmFirst || !crash n)

/-- Rearming before the work keeps the timer alive through every crash. -/
theorem rearm_first_survives (crash : Nat → Bool) (n : Nat) :
    armed true crash n = true := by
  induction n with
  | zero => rfl
  | succ n ih => simp [armed, ih]

/-- Rearming after the work: a single crash silences the timer for ever. -/
theorem rearm_last_dies (crash : Nat → Bool) {k : Nat} (hk : crash k = true) (d : Nat) :
    armed false crash (k + 1 + d) = false := by
  induction d with
  | zero => simp [armed, hk]
  | succ d ih => rw [← Nat.add_assoc]; simp only [armed, ih, Bool.false_and]

/-- Main theorem: if the work is not doomed to crash for ever, every durable
    event is processed by a firing that is armed and does not crash. -/
theorem processed_despite_crashes {gap : Nat → Nat} (hg : ∀ n, 1 ≤ gap n)
    (crash : Nat → Bool) (hc : ∀ n, ∃ m, n ≤ m ∧ crash m = false)
    {P : Nat → Prop} (hp : Persistent P) {e : Nat} (he : P e) :
    ∃ n, armed true crash n = true ∧ crash n = false ∧ P (at_ gap n) := by
  obtain ⟨m, hm, hok⟩ := hc e
  exact ⟨m, rearm_first_survives crash m, hok,
    hp _ _ (Nat.le_trans hm (at_ge hg m)) he⟩

/-! ## 6. Mutual waiting stops being stable -/

/-- Two parties act once the other has acted, or when their own timer fires. -/
def acts (timer other : Bool) : Bool := timer || other

/-- Without a timer "both wait" is a fixed point; one timer removes it. -/
theorem deadlock_iff_no_timer (ta tb : Bool) :
    (acts ta false = false ∧ acts tb false = false) ↔ ta = false ∧ tb = false := by
  cases ta <;> cases tb <;> simp [acts]

end QIKVRT.WideningTimer

#print axioms QIKVRT.WideningTimer.never_lost
#print axioms QIKVRT.WideningTimer.detection_bound
#print axioms QIKVRT.WideningTimer.capped_bound
#print axioms QIKVRT.WideningTimer.probes_logarithmic
#print axioms QIKVRT.WideningTimer.transient_can_be_lost
#print axioms QIKVRT.WideningTimer.rearm_first_survives
#print axioms QIKVRT.WideningTimer.rearm_last_dies
#print axioms QIKVRT.WideningTimer.processed_despite_crashes
#print axioms QIKVRT.WideningTimer.deadlock_iff_no_timer
