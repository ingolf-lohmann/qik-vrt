import PlanckCausalInformationCapture
open QIKVRT.PlanckCausalInformation
-- must be rejected: the two histories with the same preserved value have the same effect
example : effectCoordinate () (true, false) = effectCoordinate () (true, true) := by decide
