/-
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright 2026 Ingolf Lohmann.
Formal core for "Von der Planck-Skala zur kausalen Informationsverarbeitung".

Planck units (l_P = t_P = E_P = k_B = 1). The carrier `R` is any type with a
commutative, associative multiplication; the reals are one instance. The
element `p` stands for pi, `two` for 2. No division is used: every quotient is
expressed by its defining product equation. All physics enters as hypotheses.
-/
namespace QIKVRT.PlanckCausalInformation

section Diamond
variable {R : Type u} [Mul R] [Std.Associative (α := R) (· * ·)]
  [Std.Commutative (α := R) (· * ·)]

/-- Premises: collapse limit 2E = r, inverse diamond temperature b = p r,
capacity S = p r^2, erasable entropy L = E b. Then 2L = S. -/
theorem PCI_T01_half_erasure (two p r E b S L : R)
    (collapse : two * E = r) (temperature : b = p * r)
    (capacity : S = p * (r * r)) (landauer : L = E * b) :
    two * L = S := by
  subst temperature capacity landauer
  have h : two * (E * (p * r)) = (two * E) * (p * r) := by ac_rfl
  rw [h, collapse]
  ac_rfl

/-- The Bekenstein expression 2 p E r equals the area capacity at collapse. -/
theorem PCI_T02_bekenstein_saturation (two p r E B S : R)
    (collapse : two * E = r) (bekenstein : B = two * (p * (E * r)))
    (capacity : S = p * (r * r)) : B = S := by
  subst bekenstein capacity
  have h : two * (p * (E * r)) = p * ((two * E) * r) := by ac_rfl
  rw [h, collapse]

/-- Collapse energy per proper lifetime 2r: (4P) r = r for every radius. -/
theorem PCI_T03_size_independent_power (two r E P : R)
    (collapse : two * E = r) (power : P * (two * r) = E) :
    ((two * two) * P) * r = r := by
  have h : ((two * two) * P) * r = two * (P * (two * r)) := by ac_rfl
  rw [h, power, collapse]
end Diamond

/-- If one tick advances the phase by at most h > 0, a total phase 2h needs at
least two ticks. (h is the quarter-turn bound of arcsin on [0,1].) -/
theorem PCI_T04_two_ticks (n h : Nat) (hpos : 0 < h)
    (reach : 2 * h ≤ n * h) : 2 ≤ n :=
  Nat.le_of_mul_le_mul_right reach hpos

/-- A difference: two states that are not identical. -/
def Distinction (α : Type u) : Prop := ∃ a b : α, a ≠ b

/-- An observable carries information only if it takes two values. -/
def Informative {α : Type u} {β : Type v} (f : α → β) : Prop :=
  ∃ a b : α, f a ≠ f b

/-- No information without difference in the carrier. -/
theorem PCI_T05_information_needs_distinction {α : Type u} {β : Type v}
    (f : α → β) (h : Informative f) : Distinction α := by
  obtain ⟨a, b, hab⟩ := h
  exact ⟨a, b, fun e => hab (congrArg f e)⟩

/-- Conversely every difference is readable by some observable. -/
theorem PCI_T06_distinction_is_readable {α : Type u}
    (h : Distinction α) : Informative (id : α → α) := h

/-- An erasure (constant map) leaves no information in the target state. -/
theorem PCI_T07_erasure_removes_information {α : Type u} {β : Type v}
    (c : β) : ¬ Informative (fun _ : α => c) := by
  rintro ⟨_, _, h⟩
  exact h rfl

end QIKVRT.PlanckCausalInformation
