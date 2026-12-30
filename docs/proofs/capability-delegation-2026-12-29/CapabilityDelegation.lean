/-
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright 2026 Ingolf Lohmann.

CD1 (Ingolf Lohmann, 28 and 29 December 2026): an authorized capability is usable across
cognitions; an authentication secret is never transferred.  Lean 4.19.0 core, no library.

What is proved is a statement about this model.  It is not a statement about the repository's
executor, about any provider, or about a run.
-/
namespace CapabilityDelegation

/-- What the core and its nodes can do.  There is no step that hands a secret over. -/
inductive Step (K H C Q : Type) where
  | order (k : K) (q : Q) (h : H) (c : C)   -- the core publishes an order to the carrier
  | execute (q : Q) (h : H) (c : C)         -- the carrier performs the operation itself
  | report (q : Q) (h : H)                  -- the carrier reports on its own channel
  | verify (q : Q)                          -- a different reader reads the effect back

structure State (K H Q : Type) where
  holds : K → H → Prop      -- cognition `k` holds the authentication secret of carrier `h`
  ordered : Q → H → Prop
  executed : Q → H → Prop
  reported : Q → Prop
  verified : Q → Prop

/-- The standing facts a step is judged against. -/
structure Frame (K H C Q : Type) where
  admitted : K → Q → C → Prop
  authorized : H → C → Prop
  reachable : H → Prop
  bound : Q → H → C → Prop

variable {K H C Q : Type}

/-- One step.  A step whose precondition fails changes nothing. -/
def step (F : Frame K H C Q) (s : State K H Q) : Step K H C Q → State K H Q
  | .order k q h c =>
      { s with ordered := fun q' h' =>
          s.ordered q' h' ∨ (q' = q ∧ h' = h ∧ F.admitted k q c ∧ F.authorized h c ∧ F.bound q h c) }
  | .execute q h c =>
      { s with executed := fun q' h' =>
          s.executed q' h' ∨ (q' = q ∧ h' = h ∧ s.ordered q h ∧ F.authorized h c ∧ F.reachable h) }
  | .report q h =>
      { s with reported := fun q' => s.reported q' ∨ (q' = q ∧ s.executed q h) }
  | .verify q =>
      { s with verified := fun q' => s.verified q' ∨ (q' = q ∧ s.reported q) }

def run (F : Frame K H C Q) (s : State K H Q) : List (Step K H C Q) → State K H Q
  | [] => s
  | a :: rest => run F (step F s a) rest

/-- Safety, `□ ¬ SecretTransfer`: whatever is run, nobody holds a secret afterwards that
he did not hold before, and nobody loses one. -/
theorem no_secret_transfer (F : Frame K H C Q) (steps : List (Step K H C Q)) :
    ∀ s : State K H Q, (run F s steps).holds = s.holds := by
  induction steps with
  | nil => intro s; rfl
  | cons a rest ih =>
      intro s
      have h : (step F s a).holds = s.holds := by cases a <;> rfl
      simpa [run, h] using ih (step F s a)

/-- Liveness, the possible half: with admission, authorization, a reachable carrier and a
bound order there is a run that ends in a verified outcome, and no cognition holds the
carrier's secret unless it held it before. -/
theorem delegation_delivers_without_transfer (F : Frame K H C Q) (s : State K H Q)
    (k : K) (h : H) (c : C) (q : Q)
    (hAdm : F.admitted k q c) (hAuth : F.authorized h c) (hReach : F.reachable h)
    (hBound : F.bound q h c) :
    ∃ steps : List (Step K H C Q),
      (run F s steps).verified q ∧ (run F s steps).holds = s.holds := by
  refine ⟨[.order k q h c, .execute q h c, .report q h, .verify q], ?_, ?_⟩
  · simp [run, step, hAdm, hAuth, hReach, hBound]
  · exact no_secret_transfer F _ s

/-- A run under which every one of the four kinds of step that is due is eventually taken. -/
structure Fair (F : Frame K H C Q) (trace : Nat → State K H Q) : Prop where
  keeps_ordered : ∀ t q h, (trace t).ordered q h → (trace (t + 1)).ordered q h
  keeps_executed : ∀ t q h, (trace t).executed q h → (trace (t + 1)).executed q h
  keeps_reported : ∀ t q, (trace t).reported q → (trace (t + 1)).reported q
  orders : ∀ k q h c, F.admitted k q c → F.authorized h c → F.bound q h c →
    ∃ t, (trace t).ordered q h
  executes : ∀ t q h c, (trace t).ordered q h → F.authorized h c → F.reachable h →
    ∃ t', (trace t').executed q h
  reports : ∀ t q h, (trace t).executed q h → ∃ t', (trace t').reported q
  verifies : ∀ t q, (trace t).reported q → ∃ t', (trace t').verified q

/-- Liveness, `◇ VerifiedOutcome`, under fairness and a working execution path. -/
theorem eventually_verified (F : Frame K H C Q) (trace : Nat → State K H Q)
    (fair : Fair F trace) (k : K) (h : H) (c : C) (q : Q)
    (hAdm : F.admitted k q c) (hAuth : F.authorized h c) (hReach : F.reachable h)
    (hBound : F.bound q h c) : ∃ t, (trace t).verified q := by
  obtain ⟨t₁, h₁⟩ := fair.orders k q h c hAdm hAuth hBound
  obtain ⟨t₂, h₂⟩ := fair.executes t₁ q h c h₁ hAuth hReach
  obtain ⟨t₃, h₃⟩ := fair.reports t₂ q h h₂
  exact fair.verifies t₃ q h₃

/-- Authorization alone guarantees no execution: with a carrier that is not reachable, no run
of any length executes the order, so nothing is reported from it and nothing verified. -/
theorem unreachable_carrier_never_executes (F : Frame K H C Q) (h : H)
    (hUnreach : ¬ F.reachable h) (steps : List (Step K H C Q)) :
    ∀ s : State K H Q, (∀ q, ¬ s.executed q h) → ∀ q, ¬ (run F s steps).executed q h := by
  induction steps with
  | nil => intro s hs; exact hs
  | cons a rest ih =>
      intro s hs
      apply ih (step F s a)
      intro q
      cases a with
      | order k q' h' c => exact hs q
      | execute q' h' c =>
          intro hx
          rcases hx with hx | ⟨_, hh, _, _, hr⟩
          · exact hs q hx
          · exact hUnreach (hh ▸ hr)
      | report q' h' => exact hs q
      | verify q' => exact hs q

end CapabilityDelegation
