/-
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright 2026-2027 Ingolf Lohmann. Formalization contribution: Claude (Anthropic).
Successor module to `PlanckCausalInformation.lean` (owner order, issue #1082, 1 January 2027).

The core file is bound byte for byte by the owner's upload authorization of 21 December 2026
and stays unchanged. This module reopens its namespace as a separate build target.
Lean 4.19.0 core, no library.
-/
namespace QIKVRT.PlanckCausalInformation

universe u v w

/-- Two states are causally indistinguishable for a family `W` of effect evaluations if no
member of the family tells them apart. -/
def CausallyIndistinguishable {α : Type u} {β : Type v} {ι : Sort w}
    (W : ι → α → β) (a b : α) : Prop :=
  ∀ i, W i a = W i b

/-- Separation. Two states are distinguishable for `W` exactly when one evaluation of the
family takes different values on them. From right to left the proof is constructive; from
left to right it uses classical logic (see the axiom audit).

The statement concerns the given family only. It does not say that `W` is complete with
respect to a causal relation that is defined independently of `W`. -/
theorem PCI_T08_causal_separation {α : Type u} {β : Type v} {ι : Sort w}
    (W : ι → α → β) (a b : α) :
    ¬ CausallyIndistinguishable W a b ↔ ∃ i, W i a ≠ W i b := by
  constructor
  · intro h
    exact Classical.byContradiction fun none =>
      h fun i => Classical.byContradiction fun differs => none ⟨i, differs⟩
  · intro ⟨i, differs⟩ same
    exact differs (same i)

end QIKVRT.PlanckCausalInformation
