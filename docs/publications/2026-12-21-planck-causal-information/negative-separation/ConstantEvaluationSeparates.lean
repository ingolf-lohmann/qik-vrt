import PlanckCausalInformationSeparation
open QIKVRT.PlanckCausalInformation
-- must be rejected: an evaluation that reads nothing separates two different states
example : ¬ CausallyIndistinguishable (fun (_ : Unit) (_ : Bool) => ()) false true :=
  (PCI_T08_causal_separation _ _ _).mpr ⟨(), by decide⟩
