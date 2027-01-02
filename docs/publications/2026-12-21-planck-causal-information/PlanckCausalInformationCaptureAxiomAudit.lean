import PlanckCausalInformationCapture
open QIKVRT.PlanckCausalInformation QIKVRT.V2.DecisionSufficiency QIKVRT.EffectAck.V1
/- The formula of the order, `F_K(v) ≠ 0 ⇒ Q(v) ∨ B(v)`, is capture completeness for a record made
of an acknowledgement family `Q` and a continuation family `B`. -/
example {σ ρ β ιQ ιB κ : Type} (Q : ιQ → σ → ρ) (B : ιB → σ → ρ) (W : κ → σ → β) :
    CaptureComplete (fun (i : ιQ ⊕ ιB) => Sum.elim Q B i) W ↔
      ∀ a b, (∃ k, W k a ≠ W k b) → (∃ q, Q q a ≠ Q q b) ∨ (∃ c, B c a ≠ B c b) := by
  constructor
  · intro capture a b separated
    obtain ⟨i, differs⟩ := capture a b separated
    cases i with
    | inl q => exact Or.inl ⟨q, differs⟩
    | inr c => exact Or.inr ⟨c, differs⟩
  · intro closed a b separated
    cases closed a b separated with
    | inl acknowledged => exact acknowledged.elim fun q differs => ⟨Sum.inl q, differs⟩
    | inr continued => exact continued.elim fun c differs => ⟨Sum.inr c, differs⟩
/- The closure condition of the owner's note of 1 January 2027 is capture completeness: equal
preserved value implies equal acknowledged part `P` and equal continuation part `F`. -/
example {σ ρ β : Type} (E : σ → ρ) (P F : σ → β) :
    CaptureComplete (fun (_ : Unit) => E) (fun (k : Bool) => cond k P F) ↔
      ∀ s₁ s₂, E s₁ = E s₂ → P s₁ = P s₂ ∧ F s₁ = F s₂ := by
  rw [PCI_T10_capture_iff_kernel_inclusion]
  constructor
  · intro sufficient s₁ s₂ same
    have joint := sufficient s₁ s₂ (funext fun _ => same)
    exact ⟨congrFun joint true, congrFun joint false⟩
  · intro closed s₁ s₂ same
    have both := closed s₁ s₂ (congrFun same ())
    exact funext fun k => by cases k; exact both.2; exact both.1
/- Positive side, with the existing kernel theorem and no new one: if the effect is a function
of the record, the record captures it. -/
example {Effect Value : Type} (checks : Effect → ConsumerChecks) (snapshot : Effect → Snapshot)
    (recordState : Effect → State) (claim : Effect → Bool) (effectValue : Effect → Value)
    (read : ConsumerChecks × Snapshot × State × Bool → Value)
    (factors : ∀ e, read (kernelRecord checks snapshot recordState claim e) = effectValue e) :
    ObservationSufficient (kernelRecord checks snapshot recordState claim) effectValue :=
  factorization_implies_sufficiency _ _ read factors
/- The premise is consistent with the kernel: the mediated model of PCI_T12 with an effect that
does not vary is captured. Capture completeness is therefore independent of complete mediation,
neither derivable from it nor refuted by it. -/
example : ∃ (executes : Bool → Prop) (checks : Bool → ConsumerChecks)
    (snapshot : Bool → Snapshot) (recordState : Bool → State) (claim : Bool → Bool),
    CompletelyMediated executes checks snapshot recordState claim ∧ (∀ e, executes e) ∧
    ObservationSufficient (kernelRecord checks snapshot recordState claim) (fun _ => true) :=
  ⟨fun _ => True, fun _ => fullyValidConsumerChecks, fun _ => releasedSnapshot,
    fun _ => State.done, fun _ => true,
    fun _ _ => (by decide :
      authorizeOrdinaryRelease fullyValidConsumerChecks releasedSnapshot State.done true = true),
    fun _ => trivial, fun _ _ _ => rfl⟩
#print axioms PCI_T09_joint_evaluation_kernel
#print axioms PCI_T10_capture_iff_kernel_inclusion
#print axioms PCI_T11_preservation_does_not_capture
#print axioms PCI_T12_complete_mediation_does_not_capture
