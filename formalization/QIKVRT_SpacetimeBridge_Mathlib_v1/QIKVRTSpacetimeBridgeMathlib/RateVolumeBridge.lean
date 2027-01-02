import QIKVRTSpacetimeBridgeMathlib.RealVolumeMeasureBridge
import QIKVRTSpacetimeBridgeMathlib.PoissonModel

/-!
# Rate–volume bridge for the spatial Poisson count model

This file connects the two previously kernel-checked halves:

* `RealVolumeMeasureBridge` — scaling a region in `ℝ^d` by a nonnegative real
  factor `Ω` multiplies its Lebesgue volume by exactly `realVolumeDensity Ω d = Ω ^ d`
  (`volume_smul_realVolumeDensity`);
* `PoissonModel` — the Poisson count model is normalized (total probability one,
  `poissonMeasure_univ_eq_one`).

A spatial Poisson process with constant intensity `ρ` over a measurable region
has rate parameter `ρ · volume(region)`. This file proves that this region rate
carries the geometric `Ω^d` volume-scaling *derived* in `RealVolumeMeasureBridge`,
not assumed: scaling the region by `Ω` scales its Poisson rate by exactly
`realVolumeDensity Ω d`.

## Evidence boundary

This establishes the rate-vs-volume *proportionality and its scaling law*
relative to Mathlib's definitions and axioms, and re-exposes the normalization
of the resulting count model. It does **not** construct a spatial Poisson point
process as a random measure, nor prove a moment identity (e.g. mean = rate);
those remain part of the still-open `poissonProbabilityEvidence`. The label
below is scoped to exactly what is proved here.
-/

open MeasureTheory
open scoped Pointwise ENNReal

namespace QIKVRT.SpacetimeBridge.MathlibV1

/-- The rate–volume proportionality and its `Ω^d` scaling law are kernel-checked
by `regionPoissonRate_smul`, together with the reused normalization
`regionPoisson_normalized`. Scoped strictly to the rate-vs-volume bridge;
the random-measure point process and moment identities remain open. -/
def spatialPoissonRateVolumeScalingEvidence : EvidenceStatus := .kernelChecked

/-- The rate parameter of a spatial Poisson count model over a region `s` in
`ℝ^d` with constant real intensity `ρ` (as an extended nonnegative real):
intensity times the Lebesgue volume of the region. -/
noncomputable def regionPoissonRate (rho : ℝ≥0∞) (d : ℕ) (s : Set (Fin d → ℝ)) : ℝ≥0∞ :=
  rho * volume s

/-- **Rate–volume scaling law.** Scaling a region by a nonnegative real factor
`Ω` scales its Poisson rate parameter by exactly `realVolumeDensity Ω d = Ω ^ d`.
The factor is inherited from the Haar/Lebesgue volume-scaling proved in
`RealVolumeMeasureBridge`, not postulated. -/
theorem regionPoissonRate_smul
    (d : ℕ) (omega : ℝ) (homega : 0 ≤ omega)
    (rho : ℝ≥0∞) (s : Set (Fin d → ℝ)) :
    regionPoissonRate rho d (omega • s)
      = ENNReal.ofReal (realVolumeDensity omega (d : ℝ)) * regionPoissonRate rho d s := by
  unfold regionPoissonRate
  rw [volume_smul_realVolumeDensity d omega homega s]
  ring

/-- The spatial Poisson count model parametrized by a region rate is normalized:
for any real rate the Poisson measure assigns total mass one. Reuses
`poissonMeasure_univ_eq_one` from `PoissonModel`; combined with
`regionPoissonRate_smul`, the normalized model's rate carries the exact `Ω^d`
volume-scaling from `RealVolumeMeasureBridge`. -/
theorem regionPoisson_normalized (r : NNReal) :
    ProbabilityTheory.poissonMeasure r Set.univ = 1 :=
  poissonMeasure_univ_eq_one r

end QIKVRT.SpacetimeBridge.MathlibV1
