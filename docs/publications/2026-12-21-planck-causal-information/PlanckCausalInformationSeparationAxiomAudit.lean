import PlanckCausalInformation
import PlanckCausalInformationSeparation
open QIKVRT.PlanckCausalInformation
/- Both sides occur: reading the state separates `false` from `true`; reading nothing does not. -/
example : ¬ CausallyIndistinguishable (fun (_ : Unit) (x : Bool) => x) false true :=
  (PCI_T08_causal_separation _ _ _).mpr ⟨(), by decide⟩
example : CausallyIndistinguishable (fun (_ : Unit) (_ : Bool) => ()) false true :=
  fun _ => rfl
/- The successor joins the unchanged core: an informative observable (core definition used by
PCI_T05 to PCI_T07) separates two states. -/
example {α : Type} {β : Type} (f : α → β) (h : Informative f) :
    ∃ a b, ¬ CausallyIndistinguishable (fun (_ : Unit) => f) a b := by
  obtain ⟨a, b, differs⟩ := h
  exact ⟨a, b, (PCI_T08_causal_separation _ a b).mpr ⟨(), differs⟩⟩
#print axioms PCI_T08_causal_separation
