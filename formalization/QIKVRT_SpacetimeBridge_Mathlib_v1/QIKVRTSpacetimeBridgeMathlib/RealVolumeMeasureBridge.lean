import Mathlib.MeasureTheory.Measure.Lebesgue.EqHaar
import QIKVRTSpacetimeBridgeMathlib.RealVolumeLaw

/-!
# Measure-theoretic volume-scaling bridge

`RealVolumeLaw` establishes, over ℝ, that the scalar multiplier `Ω ^ d` is
injective in the positive scale `Ω`. That is an order-theoretic statement about
a real number; it does not, by itself, say that `Ω ^ d` is an actual volume
scaling.

This file discharges the measure-theoretic half of that bridge: in `ℝ^d`
(here `Fin d → ℝ` carrying the Lebesgue `volume`), scaling a set by a
nonnegative real factor `Ω` multiplies its volume by exactly
`realVolumeDensity Ω d = Ω ^ d`. This is the determinant / Jacobian volume
factor, and it is obtained from the homogeneity of an additive Haar measure
(`MeasureTheory.Measure.addHaar_smul_of_nonneg`), not assumed.

## Evidence boundary

This establishes the Haar/Lebesgue *scaling* identity relative to Mathlib's
definitions and axioms. It does **not** formalize a smooth Riemannian metric,
the general change-of-variables determinant identity for nonlinear maps, or
Radon–Nikodym uniqueness; those remain `openFormalObligation`
(`smoothMeasureBridgeEvidence`). The label below is scoped to exactly what is
proved here.
-/

open MeasureTheory
open scoped Pointwise ENNReal

namespace QIKVRT.SpacetimeBridge.MathlibV1

/-- The measure-theoretic volume-*scaling* bridge is kernel-checked by
`volume_smul_realVolumeDensity`. Scoped strictly to the Haar scaling identity;
the smooth-metric and Radon–Nikodym parts remain open. -/
def measureVolumeScalingBridgeEvidence : EvidenceStatus := .kernelChecked

/-- **Measure-theoretic volume-scaling bridge.** In `ℝ^d` (`Fin d → ℝ` with the
Lebesgue `volume`), scaling a set `s` by a nonnegative real factor `Ω`
multiplies its volume by the scalar density multiplier
`realVolumeDensity Ω d = Ω ^ d` from `RealVolumeLaw`. The factor is the
determinant / Jacobian volume factor, here derived from additive-Haar
homogeneity. -/
theorem volume_smul_realVolumeDensity
    (d : ℕ) (omega : ℝ) (homega : 0 ≤ omega) (s : Set (Fin d → ℝ)) :
    volume (omega • s)
      = ENNReal.ofReal (realVolumeDensity omega (d : ℝ)) * volume s := by
  have hfr : Module.finrank ℝ (Fin d → ℝ) = d := by simp
  rw [Measure.addHaar_smul_of_nonneg volume homega s, hfr]
  simp only [realVolumeDensity, Real.rpow_natCast]

end QIKVRT.SpacetimeBridge.MathlibV1
