import PlanckCausalInformationCapture
open QIKVRT.PlanckCausalInformation QIKVRT.EffectAck.V1
-- must be rejected: the model of PCI_T12 leaves a continuation open that would carry the difference
example : selectState releasedSnapshot = State.continue := by decide
