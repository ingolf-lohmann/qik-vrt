/-
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright 2027 Ingolf Lohmann.

Ingolf Lohmann, 2 January 2027, 17:08 CET: the two assumptions may be questions that dissolve when looked at
logically, as when a fraction is cancelled.  Here is what cancels and what is left.  Lean 4.19.0 core, no library.
Nothing here is a statement about nature.
-/
import CatalystClaim
namespace CatalystClaim

/-- Whether there are any elements cancels: of no elements the sentence holds, and says nothing. -/
theorem no_elements_gives_all {E T : Type} (m : Model E T) (none : E → False) : AllAlways m :=
  fun e => (none e).elim

/-- So the sentence is exactly: all are alike, and if there are elements, one of them is a catalyst once. -/
theorem sentence_is_exactly {E T : Type} (m : Model E T) :
    AllAlways m ↔ (Alike m ∧ (∀ (_ : E) (_ : T), ∃ e t, Catalyst m e t)) := by
  constructor
  · intro all; exact ⟨all_gives_alike m all, fun e t => ⟨e, t, all e t⟩⟩
  · intro h e t
    obtain ⟨e', t', one⟩ := h.2 e t
    exact one_and_alike_give_all m e' t' one h.1 e t

/-- An element with no inner structure has one state only. -/
def Structureless {E T : Type} (m : Model E T) : Prop := ∀ s s' : m.State, s = s'

/-- "Remains unchanged" cancels: what has no inner structure has nothing that could be changed. -/
theorem structureless_is_unchanged {E T : Type} (m : Model E T) (s : Structureless m) (e : E) (t : T) :
    m.after e t = m.before e t := s _ _

/-- The process is made up of its elements: without one of them it is not that process. -/
def Constitutive {E T : Type} (m : Model E T) : Prop := ∀ e t, ¬ m.occursWithout e t

/-- At every element something happens at every moment. -/
def AlwaysSomething {E T : Type} (m : Model E T) : Prop := ∀ e t, m.occursWith e t

/-- Then both assumptions are gone: neither "one is" nor "all are alike" is needed any more. -/
theorem cancelled {E T : Type} (m : Model E T) (s : Structureless m) (c : Constitutive m) (a : AlwaysSomething m) :
    AllAlways m := fun e t => ⟨a e t, c e t, s _ _⟩

/-- For structureless elements the sentence is exactly the two that are left. -/
theorem what_is_left {E T : Type} (m : Model E T) (s : Structureless m) :
    AllAlways m ↔ (Constitutive m ∧ AlwaysSomething m) :=
  ⟨fun all => ⟨fun e t => (all e t).2.1, fun e t => (all e t).1⟩, fun h => cancelled m s h.1 h.2⟩

/-- Without "structureless" it does not go through: what has an inside can be changed. -/
theorem structure_can_spoil_it :
    ∃ m : Model Unit Unit, Constitutive m ∧ AlwaysSomething m ∧ ¬ AllAlways m :=
  ⟨⟨Bool, fun _ _ => false, fun _ _ => true, fun _ _ => True, fun _ _ => False⟩,
    fun _ _ => id, fun _ _ => trivial, fun h => Bool.noConfusion (h () ()).2.2⟩

/-- And without "made up of its elements" neither: a process that also comes about without the element. -/
theorem spare_element_is_no_catalyst :
    ∃ m : Model Unit Unit, Structureless m ∧ AlwaysSomething m ∧ ¬ AllAlways m :=
  ⟨⟨Unit, fun _ _ => (), fun _ _ => (), fun _ _ => True, fun _ _ => True⟩,
    fun _ _ => rfl, fun _ _ => trivial, fun h => (h () ()).2.1 trivial⟩

end CatalystClaim
