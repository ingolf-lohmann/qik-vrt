import Mathlib.Probability.Distributions.Poisson
import QIKVRTSpacetimeBridgeMathlib.RealVolumeLaw

/-!
# Poisson probability-model core

`RealVolumeLaw` notes that "Poisson probability-model results are not established
by the scalar density proof" (`poissonProbabilityEvidence := openFormalObligation`).

This file discharges the **normalization core** of that obligation on a
kernel-checked basis, using Mathlib's Poisson distribution
(`ProbabilityTheory.poissonPMFReal`, `poissonMeasure`): the Poisson pmf is a
genuine probability distribution — its real-valued pmf sums to one, and the
Poisson measure on ℕ assigns total mass one.

## Evidence boundary

This establishes normalization (total probability one) of the Poisson model
relative to Mathlib's definitions and axioms. It does **not**, by itself,
establish a moment identity (e.g. mean = rate), a spatial Poisson point process,
or the rate-vs-volume proportionality that would tie the count model to
`RealVolumeMeasureBridge`; those remain open. The label below is scoped to
exactly what is proved here.
-/

open MeasureTheory ProbabilityTheory
open scoped NNReal ENNReal

namespace QIKVRT.SpacetimeBridge.MathlibV1

/-- The normalization core of the Poisson probability model is kernel-checked by
`poisson_pmfReal_tsum_eq_one` and `poissonMeasure_univ_eq_one`. Scoped strictly
to normalization; moment identities and the spatial point process remain open. -/
def poissonProbabilityModelNormalizationEvidence : EvidenceStatus := .kernelChecked

/-- The real-valued Poisson pmf with rate `r` sums to one over all counts:
it is a genuine discrete probability distribution. -/
theorem poisson_pmfReal_tsum_eq_one (r : ℝ≥0) :
    ∑' n, poissonPMFReal r n = 1 :=
  (poissonPMFRealSum r).tsum_eq

/-- The Poisson measure on ℕ with rate `r` assigns total mass one; it is a
probability measure. -/
theorem poissonMeasure_univ_eq_one (r : ℝ≥0) :
    poissonMeasure r Set.univ = 1 :=
  measure_univ

end QIKVRT.SpacetimeBridge.MathlibV1
