/-
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright 2027 Ingolf Lohmann.

Ingolf Lohmann, 2 January 2027: a catalyst is that without which the process would not come about
and which the process does not change; and: "every Planck-scale element in the whole universe was,
is and remains a catalyst".  Lean 4.19.0 core, no library.

What is proved is which conclusion follows from which assumption in this model.  Nothing here is a
statement about nature: whether an assumption holds there is not decided by a proof.
-/
namespace CatalystClaim

/-- Elements `E`, moments `T`.  The model fixes nothing about what an element is. -/
structure Model (E T : Type) where
  State : Type
  before : E → T → State
  after : E → T → State
  occursWith : E → T → Prop       -- the process comes about with the element present
  occursWithout : E → T → Prop    -- it would come about without it

/-- The two conditions of the recording, and that the process does take place. -/
def Catalyst {E T : Type} (m : Model E T) (e : E) (t : T) : Prop :=
  m.occursWith e t ∧ ¬ m.occursWithout e t ∧ m.after e t = m.before e t

/-- "every element was, is and remains a catalyst" -/
def AllAlways {E T : Type} (m : Model E T) : Prop := ∀ e t, Catalyst m e t

/-- Elements and moments do not differ in anything the definition of a catalyst asks for. -/
def Alike {E T : Type} (m : Model E T) : Prop :=
  ∀ e e' t t', (m.occursWith e t ↔ m.occursWith e' t') ∧ (m.occursWithout e t ↔ m.occursWithout e' t') ∧
    (m.after e t = m.before e t ↔ m.after e' t' = m.before e' t')

/-- One catalyst does not make every element one: a model with both. -/
theorem one_does_not_give_all :
    ∃ m : Model Bool Unit, Catalyst m true () ∧ ¬ AllAlways m := by
  refine ⟨⟨Unit, fun _ _ => (), fun _ _ => (), fun e _ => e = true, fun _ _ => False⟩,
    ⟨rfl, id, rfl⟩, ?_⟩
  intro h
  exact Bool.noConfusion (h false ()).1

/-- A catalyst now need not remain one: the same element, two moments. -/
theorem now_does_not_give_always :
    ∃ m : Model Unit Bool, Catalyst m () true ∧ ¬ AllAlways m := by
  refine ⟨⟨Bool, fun _ _ => true, fun _ t => t, fun _ _ => True, fun _ _ => False⟩,
    ⟨trivial, id, rfl⟩, ?_⟩
  intro h
  exact Bool.noConfusion (h () false).2.2

/-- With both assumptions the sentence follows: one element is a catalyst once, and all are alike. -/
theorem one_and_alike_give_all {E T : Type} (m : Model E T) (e : E) (t : T)
    (one : Catalyst m e t) (alike : Alike m) : AllAlways m := by
  intro e' t'
  have h := alike e e' t t'
  exact ⟨h.1.mp one.1, fun w => one.2.1 (h.2.1.mpr w), h.2.2.mp one.2.2⟩

/-- And nothing weaker does: where every element always is a catalyst, all are alike in this respect. -/
theorem all_gives_alike {E T : Type} (m : Model E T) (all : AllAlways m) : Alike m := by
  intro e e' t t'
  have a := all e t
  have b := all e' t'
  exact ⟨⟨fun _ => b.1, fun _ => a.1⟩, ⟨fun w => absurd w a.2.1, fun w => absurd w b.2.1⟩,
    ⟨fun _ => b.2.2, fun _ => a.2.2⟩⟩

/-- What the process changes is no catalyst for it, whatever else it makes possible. -/
theorem changed_is_no_catalyst {E T : Type} (m : Model E T) (e : E) (t : T)
    (changed : m.after e t ≠ m.before e t) : ¬ Catalyst m e t :=
  fun c => changed c.2.2

end CatalystClaim
