import Mathlib.Probability.Distributions.Poisson
import QIKVRTSpacetimeBridgeMathlib.RealVolumeLaw

/-!
# Poisson probability-model: full support

`PoissonModel` discharged the normalization core (total probability one). This
file discharges a further, independent distributional property of the same open
obligation `poissonProbabilityEvidence`: for a positive rate the Poisson model
has **full support** on ℕ — every count `n` is assigned strictly positive
probability, both at the pmf level and as the mass of the singleton `{n}` under
`poissonMeasure`. No count is impossible.

## Evidence boundary

This establishes full support relative to Mathlib's definitions and axioms. It
does **not**, by itself, establish a moment identity (e.g. mean = rate) or a
spatial Poisson point process; those remain part of the still-open
`poissonProbabilityEvidence`. The label below is scoped to exactly what is
proved here.
-/

open MeasureTheory ProbabilityTheory
open scoped NNReal ENNReal

namespace QIKVRT.SpacetimeBridge.MathlibV1

/-- Full support of the Poisson probability model is kernel-checked by
`poissonPMF_pos` and `poissonMeasure_singleton_pos`. Scoped strictly to full
support; moment identities and the spatial point process remain open. -/
def poissonFullSupportEvidence : EvidenceStatus := .kernelChecked

/-- For a positive rate `r`, the Poisson pmf assigns strictly positive
probability to every count `n`. -/
theorem poissonPMF_pos {r : ℝ≥0} (hr : 0 < r) (n : ℕ) : 0 < poissonPMF r n := by
  have h : (poissonPMF r) n = ENNReal.ofReal (poissonPMFReal r n) := rfl
  rw [h]
  exact ENNReal.ofReal_pos.mpr (poissonPMFReal_pos hr)

/-- For a positive rate `r`, the Poisson measure assigns strictly positive mass
to every singleton `{n}`: the model has full support on ℕ. -/
theorem poissonMeasure_singleton_pos {r : ℝ≥0} (hr : 0 < r) (n : ℕ) :
    0 < poissonMeasure r {n} := by
  rw [poissonMeasure, PMF.toMeasure_apply_singleton _ _ (measurableSet_singleton n)]
  exact poissonPMF_pos hr n

end QIKVRT.SpacetimeBridge.MathlibV1
