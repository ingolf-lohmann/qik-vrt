import Mathlib
/-
  Zum "Rückweg" (Modell → physikalische Realität) im Planck-Modell.

  KORREKTE Lesart: Die INTERNEN Relationen des Modells sind skalenfrei — sie
  gelten für jeden Radius. Die physikalische Skala r = ℓ_P wird NICHT durch die
  Relationen festgelegt, sondern tritt durch die GEMESSENEN Konstanten ein
  (ℓ_P = √(ħG/c³)). Der Rückweg zur Realität EXISTIERT daher und läuft über die
  Messung; er ist nur keine Folgerung aus den nackten Relationen — und deshalb
  gerade NICHT abwesend. Offen ist nicht seine Existenz, sondern sein empirisches
  Urteil (Hypothese H, geprüft u.a. durch IceCube).
-/
namespace QIKVRT.Rueckweg

structure PlanckData where
  two : ℝ
  p : ℝ
  r : ℝ
  E : ℝ
  b : ℝ
  S : ℝ
  L : ℝ

/-- Tragende Relationen des Modells (Kollaps, Temperatur, Kapazität, Landauer). -/
def satisfies (d : PlanckData) : Prop :=
  d.two * d.E = d.r ∧ d.b = d.p * d.r ∧ d.S = d.p * (d.r * d.r) ∧ d.L = d.E * d.b

/-- Die Relationen sind konsistent für JEDEN Radius (sie sind skalenfrei). -/
theorem relations_consistent_for_every_radius (p r : ℝ) :
    ∃ d : PlanckData, d.r = r ∧ d.p = p ∧ satisfies d := by
  refine ⟨⟨1, p, r, r, p * r, p * (r * r), r * (p * r)⟩, rfl, rfl, ?_⟩
  unfold satisfies
  refine ⟨?_, ?_, ?_, ?_⟩ <;> simp

/-- Die nackten Relationen fixieren die Skala NICHT: zwei verschiedene Radien
    sind beide konsistent. (Die Skala kommt von außen — aus den Messungen.) -/
theorem scale_not_fixed_by_relations_alone (p r₁ r₂ : ℝ) (h : r₁ ≠ r₂) :
    ∃ d₁ d₂ : PlanckData, satisfies d₁ ∧ satisfies d₂ ∧ d₁.r ≠ d₂.r := by
  obtain ⟨d₁, h1, _, s1⟩ := relations_consistent_for_every_radius p r₁
  obtain ⟨d₂, h2, _, s2⟩ := relations_consistent_for_every_radius p r₂
  exact ⟨d₁, d₂, s1, s2, by rw [h1, h2]; exact h⟩

end QIKVRT.Rueckweg
