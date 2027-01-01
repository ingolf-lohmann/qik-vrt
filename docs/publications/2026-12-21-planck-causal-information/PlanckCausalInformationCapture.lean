/-
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright 2026-2027 Ingolf Lohmann. Formalization contribution: Claude (Anthropic).
Second successor module to `PlanckCausalInformation.lean` (owner order, issue #1082, items 3 to 5).

Input of this step is the verified result of the first step, `PCI_T08_causal_separation`.
It is joined here with the repository's formal kernel, which is read and not changed:
`QIKVRTEffectAck.Mediation` (complete mediation of the EFFECT_ACK model) and
`QIKVRTFormalization.Decision.ObservationSufficiency` (fibre constancy).

Question of the order: does the kernel force every distinguishable effect contribution into
the acknowledgement record or into a bound continuation? Answer for the formal kernel as it is
written: no. Capture completeness is the same as kernel inclusion (`PCI_T10`); preservation of
one quantity does not give it (`PCI_T11`); complete mediation does not give it either
(`PCI_T12`). It is an additional premise, and `PCI_T10` states exactly which one.
Lean 4.19.0 core, no library.
-/
import PlanckCausalInformationSeparation
import QIKVRTEffectAck.Mediation
import QIKVRTFormalization.Decision.ObservationSufficiency

namespace QIKVRT.PlanckCausalInformation

open QIKVRT.V2.DecisionSufficiency QIKVRT.EffectAck.V1

universe u v w x y

/-- The joint evaluation of a family: `F(a) = (W i a)_i`. -/
def jointEvaluation {α : Type u} {β : Type v} {ι : Type w} (W : ι → α → β) (a : α) : ι → β :=
  fun i => W i a

/-- PCI_T09. The kernel of the joint evaluation is the intersection of the kernels of its
members: two states have the same joint value exactly if no member tells them apart. -/
theorem PCI_T09_joint_evaluation_kernel {α : Type u} {β : Type v} {ι : Type w}
    (W : ι → α → β) (a b : α) :
    jointEvaluation W a = jointEvaluation W b ↔ CausallyIndistinguishable W a b :=
  ⟨fun same i => congrFun same i, fun same => funext same⟩

/-- Capture completeness of a record family `R` for an effect family `W`: whatever an effect
evaluation separates, some component of the record separates as well. -/
def CaptureComplete {σ : Type u} {ρ : Type v} {β : Type w} {ι : Type x} {κ : Type y}
    (R : ι → σ → ρ) (W : κ → σ → β) : Prop :=
  ∀ a b, (∃ k, W k a ≠ W k b) → ∃ i, R i a ≠ R i b

/-- PCI_T10. Capture completeness is kernel inclusion: the record captures every
distinguishable effect contribution exactly if the joint effect is constant on the fibres of
the joint record (`ObservationSufficient` of the existing kernel). -/
theorem PCI_T10_capture_iff_kernel_inclusion
    {σ : Type u} {ρ : Type v} {β : Type w} {ι : Type x} {κ : Type y}
    (R : ι → σ → ρ) (W : κ → σ → β) :
    CaptureComplete R W ↔ ObservationSufficient (jointEvaluation R) (jointEvaluation W) := by
  constructor
  · intro capture a b sameRecord
    apply (PCI_T09_joint_evaluation_kernel W a b).mpr
    apply Classical.byContradiction
    intro distinguishable
    obtain ⟨i, differs⟩ := capture a b ((PCI_T08_causal_separation W a b).mp distinguishable)
    exact differs (congrFun sameRecord i)
  · intro sufficient a b separated
    apply (PCI_T08_causal_separation R a b).mp
    intro sameRecord
    exact (PCI_T08_causal_separation W a b).mpr separated
      ((PCI_T09_joint_evaluation_kernel W a b).mp
        (sufficient a b ((PCI_T09_joint_evaluation_kernel R a b).mpr sameRecord)))

/-- The preserved quantity of the four-history model: `E(x, y) = x`. -/
def preservedCoordinate (_ : Unit) (s : Bool × Bool) : Bool := s.1

/-- The effect of the four-history model: `W(x, y) = y`. -/
def effectCoordinate (_ : Unit) (s : Bool × Bool) : Bool := s.2

/-- PCI_T11. Counter-model with four histories: `(1, 0)` and `(1, 1)` agree in the preserved
quantity and differ in the effect. Preservation of `E` alone does not capture `W`. -/
theorem PCI_T11_preservation_does_not_capture :
    CausallyIndistinguishable preservedCoordinate (true, false) (true, true) ∧
    ¬ CausallyIndistinguishable effectCoordinate (true, false) (true, true) ∧
    ¬ CaptureComplete preservedCoordinate effectCoordinate := by
  refine ⟨fun _ => rfl, fun same => absurd (same ()) (by decide), ?_⟩
  intro capture
  obtain ⟨_, differs⟩ := capture (true, false) (true, true) ⟨(), by decide⟩
  exact differs rfl

/-- A snapshot on which the kernel selects DONE and leaves nothing open. -/
def releasedSnapshot : Snapshot where
  transportAck := true
  inputIdAvailable := true
  inputHashIsSha256Identifier := true
  predecessorInvalid := false
  deadlineExceeded := false
  integrityFailure := false
  originChecked := true
  contextChecked := true
  semanticsReconstructed := true
  effectAnticipated := true
  riskClassified := true
  riskKnown := true
  responsibilityAssigned := true
  responsibilityOwnerPresent := true
  connectionDecided := true
  policyAllowsRelease := true
  noOpenQuestions := true
  noNextRequiredChecks := true
  requiredEvidenceComplete := true
  connectionDecision := .release

/-- Everything the EFFECT_ACK model records about one effect: the consumer checks, the
snapshot (it carries the open questions and the next required checks), the recorded state and
the release claim. -/
def kernelRecord {Effect : Type u} (checks : Effect → ConsumerChecks)
    (snapshot : Effect → Snapshot) (recordState : Effect → State) (claim : Effect → Bool)
    (e : Effect) : ConsumerChecks × Snapshot × State × Bool :=
  (checks e, snapshot e, recordState e, claim e)

/-- PCI_T12. A model of the kernel's own definitions: every execution is authorized (complete
mediation holds), both effects are executed, each is recorded DONE with no open question and
no next required check, both have the same record, and they differ in what they do. Complete
mediation does not make the record capture the effect. -/
theorem PCI_T12_complete_mediation_does_not_capture :
    ∃ (executes : Bool → Prop) (checks : Bool → ConsumerChecks) (snapshot : Bool → Snapshot)
      (recordState : Bool → State) (claim : Bool → Bool) (effectValue : Bool → Bool),
      CompletelyMediated executes checks snapshot recordState claim ∧
      (∀ e, executes e) ∧
      (∀ e, recordState e = State.done ∧ selectState (snapshot e) = State.done ∧
        (snapshot e).noOpenQuestions = true ∧ (snapshot e).noNextRequiredChecks = true) ∧
      kernelRecord checks snapshot recordState claim false =
        kernelRecord checks snapshot recordState claim true ∧
      effectValue false ≠ effectValue true ∧
      ¬ ObservationSufficient (kernelRecord checks snapshot recordState claim) effectValue := by
  refine ⟨fun _ => True, fun _ => fullyValidConsumerChecks, fun _ => releasedSnapshot,
    fun _ => State.done, fun _ => true, id, ?_, fun _ => trivial, ?_, rfl, by decide, ?_⟩
  · intro _ _
    exact (by decide :
      authorizeOrdinaryRelease fullyValidConsumerChecks releasedSnapshot State.done true = true)
  · intro _
    exact ⟨rfl, (by decide : selectState releasedSnapshot = State.done), rfl, rfl⟩
  · intro sufficient
    exact absurd (sufficient false true rfl) (by decide)

end QIKVRT.PlanckCausalInformation
