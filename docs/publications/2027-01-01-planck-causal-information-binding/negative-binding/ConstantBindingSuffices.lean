import PlanckCausalInformationBinding

open QIKVRT.PlanckCausalInformation QIKVRT.V2.DecisionSufficiency

/-- Must be rejected: a binding that binds nothing, over a record that says nothing, does not capture
an effect with two values. -/
example : ObservationSufficient (boundRecord (fun _ : Bool => ()) (fun _ : Bool => ())) (id : Bool → Bool) := by
  unfold ObservationSufficient boundRecord
  decide
