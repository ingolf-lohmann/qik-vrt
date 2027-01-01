/-
QIK-VRT, Planck causal information: the proof obligation of issue 1082, item 5, for the kernel's own model.

PCI_T12 showed that the record of the EFFECT_ACK model (consumer checks, snapshot, state, release claim) does
not capture what an effect does: the model records THAT an evidence binding was valid, not WHAT it binds.
This module settles the obligation in both directions. Without a further condition the claim is false
(PCI_T12, repeated inside PCI_T23). With the bound evidence as part of the record it holds exactly if the
binding is exact on the fibres of the kernel record (PCI_T20), an injective digest of the effect always
suffices (PCI_T20a), and for released effects nothing but the binding and the snapshot can separate two
effects at all (PCI_T21, PCI_T22). Core Lean 4.19.0, no library.
-/
import PlanckCausalInformationCapture

namespace QIKVRT.PlanckCausalInformation

open QIKVRT.V2.DecisionSufficiency QIKVRT.EffectAck.V1

universe u v w x

/-- A record together with what the evidence binding binds. -/
def boundRecord {Effect : Type u} {ρ : Type v} {Evidence : Type w}
    (base : Effect → ρ) (evidence : Effect → Evidence) (e : Effect) : ρ × Evidence :=
  (base e, evidence e)

/-- The binding is exact on the fibres of the base record: two effects with the same base record and
the same bound evidence do the same. -/
def ExactOnFibres {Effect : Type u} {ρ : Type v} {Evidence : Type w} {β : Type x}
    (base : Effect → ρ) (evidence : Effect → Evidence) (effectValue : Effect → β) : Prop :=
  ∀ e₁ e₂, base e₁ = base e₂ → evidence e₁ = evidence e₂ → effectValue e₁ = effectValue e₂

/-- PCI_T20. The record with its bound evidence captures the effect exactly if the binding is exact
on the fibres of the base record. -/
theorem PCI_T20_bound_record_sufficient_iff_exact_on_fibres
    {Effect : Type u} {ρ : Type v} {Evidence : Type w} {β : Type x}
    (base : Effect → ρ) (evidence : Effect → Evidence) (effectValue : Effect → β) :
    ObservationSufficient (boundRecord base evidence) effectValue ↔
      ExactOnFibres base evidence effectValue := by
  constructor
  · intro sufficient e₁ e₂ sameBase sameEvidence
    apply sufficient
    show (base e₁, evidence e₁) = (base e₂, evidence e₂)
    rw [sameBase, sameEvidence]
  · intro exact e₁ e₂ sameRecord
    have parts : (base e₁, evidence e₁) = (base e₂, evidence e₂) := sameRecord
    exact exact e₁ e₂ (Prod.mk.inj parts).1 (Prod.mk.inj parts).2

/-- PCI_T20a. An injective digest of what the effect does, bound into the record, always suffices,
whatever the base record is. -/
theorem PCI_T20a_injective_digest_suffices
    {Effect : Type u} {ρ : Type v} {Digest : Type w} {β : Type x}
    (base : Effect → ρ) (effectValue : Effect → β) (digest : β → Digest)
    (injective : ∀ a b, digest a = digest b → a = b) :
    ObservationSufficient (boundRecord base (fun e => digest (effectValue e))) effectValue :=
  (PCI_T20_bound_record_sufficient_iff_exact_on_fibres base _ effectValue).mpr
    (fun _ _ _ sameDigest => injective _ _ sameDigest)

/-- PCI_T21. What an ordinary release leaves of the kernel record: all eight consumer checks are
true, the state is DONE and the claim is true. In particular `evidenceBindingValid` is true for every
released effect; the flag says that a binding was checked, not what it binds. -/
theorem PCI_T21_released_record_is_fixed_up_to_the_snapshot
    (checks : ConsumerChecks) (snapshot : Snapshot) (recordState : State) (claim : Bool)
    (released : authorizeOrdinaryRelease checks snapshot recordState claim = true) :
    checks = fullyValidConsumerChecks ∧ recordState = State.done ∧ claim = true := by
  cases checks
  simp [authorizeOrdinaryRelease, allConsumerChecks] at released
  obtain ⟨⟨⟨⟨⟨⟨⟨⟨⟨⟨h1, h2⟩, h3⟩, h4⟩, h5⟩, h6⟩, h7⟩, h8⟩, _⟩, isDone⟩, isClaimed⟩ := released
  refine ⟨?_, isDone, isClaimed⟩
  simp [fullyValidConsumerChecks, h1, h2, h3, h4, h5, h6, h7, h8]

/-- PCI_T22. Necessity. Under complete mediation two executed effects with the same snapshot have the
same kernel record. If the record with its bound evidence captures the effect, equal evidence
therefore forces equal effect: nothing but the binding can tell such effects apart. -/
theorem PCI_T22_only_the_binding_separates_released_effects
    {Effect : Type u} {Evidence : Type w} {β : Type x}
    (executes : Effect → Prop) (checks : Effect → ConsumerChecks) (snapshot : Effect → Snapshot)
    (recordState : Effect → State) (claim : Effect → Bool)
    (evidence : Effect → Evidence) (effectValue : Effect → β)
    (mediated : CompletelyMediated executes checks snapshot recordState claim)
    (sufficient : ObservationSufficient
      (boundRecord (kernelRecord checks snapshot recordState claim) evidence) effectValue)
    (e₁ e₂ : Effect) (executed₁ : executes e₁) (executed₂ : executes e₂)
    (sameSnapshot : snapshot e₁ = snapshot e₂) (sameEvidence : evidence e₁ = evidence e₂) :
    effectValue e₁ = effectValue e₂ := by
  obtain ⟨c₁, s₁, k₁⟩ := PCI_T21_released_record_is_fixed_up_to_the_snapshot _ _ _ _ (mediated e₁ executed₁)
  obtain ⟨c₂, s₂, k₂⟩ := PCI_T21_released_record_is_fixed_up_to_the_snapshot _ _ _ _ (mediated e₂ executed₂)
  apply sufficient
  show (kernelRecord checks snapshot recordState claim e₁, evidence e₁) =
    (kernelRecord checks snapshot recordState claim e₂, evidence e₂)
  simp [kernelRecord, c₁, c₂, s₁, s₂, k₁, k₂, sameSnapshot, sameEvidence]

/-- PCI_T22a. The same as a demand on every capturing record: two released effects with the same
snapshot that differ in what they do carry different evidence. -/
theorem PCI_T22a_different_effects_need_different_evidence
    {Effect : Type u} {Evidence : Type w} {β : Type x}
    (executes : Effect → Prop) (checks : Effect → ConsumerChecks) (snapshot : Effect → Snapshot)
    (recordState : Effect → State) (claim : Effect → Bool)
    (evidence : Effect → Evidence) (effectValue : Effect → β)
    (mediated : CompletelyMediated executes checks snapshot recordState claim)
    (sufficient : ObservationSufficient
      (boundRecord (kernelRecord checks snapshot recordState claim) evidence) effectValue)
    (e₁ e₂ : Effect) (executed₁ : executes e₁) (executed₂ : executes e₂)
    (sameSnapshot : snapshot e₁ = snapshot e₂) (different : effectValue e₁ ≠ effectValue e₂) :
    evidence e₁ ≠ evidence e₂ :=
  fun sameEvidence => different
    (PCI_T22_only_the_binding_separates_released_effects executes checks snapshot recordState claim
      evidence effectValue mediated sufficient e₁ e₂ executed₁ executed₂ sameSnapshot sameEvidence)

/-- PCI_T23. The counter-model of PCI_T12, completed. In the same completely mediated model the kernel
record alone does not capture the effect, the record with the effect's own value bound as evidence
does, and the record with a binding that binds nothing does not. -/
theorem PCI_T23_the_binding_completes_the_counter_model :
    ∃ (executes : Bool → Prop) (checks : Bool → ConsumerChecks) (snapshot : Bool → Snapshot)
      (recordState : Bool → State) (claim : Bool → Bool) (effectValue : Bool → Bool),
      CompletelyMediated executes checks snapshot recordState claim ∧
      (∀ e, executes e) ∧
      ¬ ObservationSufficient (kernelRecord checks snapshot recordState claim) effectValue ∧
      ObservationSufficient
        (boundRecord (kernelRecord checks snapshot recordState claim) effectValue) effectValue ∧
      ¬ ObservationSufficient
        (boundRecord (kernelRecord checks snapshot recordState claim) (fun _ => ())) effectValue := by
  refine ⟨fun _ => True, fun _ => fullyValidConsumerChecks, fun _ => releasedSnapshot,
    fun _ => State.done, fun _ => true, id, ?_, fun _ => trivial, ?_, ?_, ?_⟩
  · intro _ _
    exact (by decide :
      authorizeOrdinaryRelease fullyValidConsumerChecks releasedSnapshot State.done true = true)
  · intro sufficient
    exact absurd (sufficient false true rfl) (by decide)
  · exact (PCI_T20_bound_record_sufficient_iff_exact_on_fibres _ _ _).mpr
      (fun _ _ _ sameEvidence => sameEvidence)
  · intro sufficient
    exact absurd (sufficient false true rfl) (by decide)

/-- PCI_T24. Every model of the kernel can be completed: binding what the effect does makes the
record capture it, under any checks, snapshots, states and claims. -/
theorem PCI_T24_every_kernel_model_can_be_completed
    {Effect : Type u} {β : Type x}
    (checks : Effect → ConsumerChecks) (snapshot : Effect → Snapshot)
    (recordState : Effect → State) (claim : Effect → Bool) (effectValue : Effect → β) :
    ObservationSufficient
      (boundRecord (kernelRecord checks snapshot recordState claim) effectValue) effectValue :=
  (PCI_T20_bound_record_sufficient_iff_exact_on_fibres _ _ _).mpr
    (fun _ _ _ sameEvidence => sameEvidence)

end QIKVRT.PlanckCausalInformation
