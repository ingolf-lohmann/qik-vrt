/-
QIK-VRT, Planck causal information: the two statements of issue 1082 that need measure theory and matrices.
Checked against Mathlib (tag v4.19.0) with Lean 4.19.0. The core module PlanckCausalInformation.lean is untouched.
-/
import Mathlib

namespace QIKVRT.PlanckCausalInformation.MeasureMatrix

open MeasureTheory Set Matrix
open scoped ENNReal symmDiff

section Measure

variable {α : Type*} [MeasurableSpace α] (μ : Measure α)

/-- PCI_T13a. The product of two indicator functions integrates to the measure of the intersection. -/
theorem PCI_T13a_integral_indicator_mul {A B : Set α} (hA : MeasurableSet A) (hB : MeasurableSet B) :
    ∫ x, A.indicator (1 : α → ℝ) x * B.indicator (1 : α → ℝ) x ∂μ = μ.real (A ∩ B) := by
  have h : (fun x => A.indicator (1 : α → ℝ) x * B.indicator (1 : α → ℝ) x) = (A ∩ B).indicator (1 : α → ℝ) := by
    funext x
    by_cases ha : x ∈ A <;> by_cases hb : x ∈ B <;> simp [Set.indicator, ha, hb]
  rw [h, integral_indicator_one (hA.inter hB)]

/-- PCI_T13b. The squared difference of two indicator functions integrates to the measure of the symmetric difference. -/
theorem PCI_T13b_integral_indicator_sub_sq {A B : Set α} (hA : MeasurableSet A) (hB : MeasurableSet B) :
    ∫ x, (A.indicator (1 : α → ℝ) x - B.indicator (1 : α → ℝ) x) ^ 2 ∂μ = μ.real (A ∆ B) := by
  have h : (fun x => (A.indicator (1 : α → ℝ) x - B.indicator (1 : α → ℝ) x) ^ 2) = (A ∆ B).indicator (1 : α → ℝ) := by
    funext x
    by_cases ha : x ∈ A <;> by_cases hb : x ∈ B <;> simp [Set.indicator, Set.mem_symmDiff, ha, hb]
  rw [h, integral_indicator_one (hA.symmDiff hB)]

/-- PCI_T13c. In L²(μ): the inner product of the indicators of two sets of finite measure is the measure of their intersection. -/
theorem PCI_T13c_inner_indicator_L2 {A B : Set α} (hA : MeasurableSet A) (hB : MeasurableSet B) (hμA : μ A ≠ ∞) (hμB : μ B ≠ ∞) :
    (inner (indicatorConstLp 2 hA hμA (1 : ℝ)) (indicatorConstLp 2 hB hμB (1 : ℝ)) : ℝ) = μ.real (A ∩ B) := by
  rw [L2.inner_indicatorConstLp_one hA hμA]
  have h : ∫ x in A, (indicatorConstLp 2 hB hμB (1 : ℝ)) x ∂μ = ∫ x in A, B.indicator (fun _ => (1 : ℝ)) x ∂μ :=
    integral_congr_ae (ae_restrict_of_ae indicatorConstLp_coeFn)
  rw [h, setIntegral_indicator hB, setIntegral_const, smul_eq_mul, mul_one]

/-- PCI_T13d. In L²(μ): the squared distance of the indicators is the measure of the symmetric difference. -/
theorem PCI_T13d_norm_sub_sq_indicator_L2 {A B : Set α} (hA : MeasurableSet A) (hB : MeasurableSet B) (hμA : μ A ≠ ∞) (hμB : μ B ≠ ∞) :
    ‖indicatorConstLp 2 hA hμA (1 : ℝ) - indicatorConstLp 2 hB hμB (1 : ℝ)‖ ^ 2 = μ.real (A ∆ B) := by
  rw [norm_sub_sq_real, ← real_inner_self_eq_norm_sq, ← real_inner_self_eq_norm_sq, PCI_T13c_inner_indicator_L2 μ hA hA hμA hμA,
    PCI_T13c_inner_indicator_L2 μ hA hB hμA hμB, PCI_T13c_inner_indicator_L2 μ hB hB hμB hμB, Set.inter_self, Set.inter_self,
    measureReal_symmDiff_eq hA hB, ← measureReal_inter_add_diff (s := A) hB, ← measureReal_inter_add_diff (s := B) hA, Set.inter_comm B A]
  ring

end Measure

section Matrix

/-- Over a field every linear map has a generalized inverse: some `g` with `f ∘ g ∘ f = f`. -/
theorem exists_generalized_inverse {K V W : Type*} [Field K] [AddCommGroup V] [Module K V] [AddCommGroup W] [Module K W]
    (f : V →ₗ[K] W) : ∃ g : W →ₗ[K] V, f ∘ₗ g ∘ₗ f = f := by
  obtain ⟨g₁, hg₁⟩ := LinearMap.exists_leftInverse_of_injective ((LinearMap.ker f).liftQ f le_rfl)
    (Submodule.ker_liftQ_eq_bot _ _ _ le_rfl)
  obtain ⟨σ, hσ⟩ := LinearMap.exists_rightInverse_of_surjective (LinearMap.ker f).mkQ (Submodule.range_mkQ _)
  refine ⟨σ ∘ₗ g₁, LinearMap.ext fun v => ?_⟩
  have h1 : g₁ (f v) = (LinearMap.ker f).mkQ v := by
    have := LinearMap.congr_fun hg₁ ((LinearMap.ker f).mkQ v)
    simpa using this
  have h2 : (LinearMap.ker f).mkQ (σ ((LinearMap.ker f).mkQ v)) = (LinearMap.ker f).mkQ v := by
    have := LinearMap.congr_fun hσ ((LinearMap.ker f).mkQ v)
    simpa using this
  have h3 : ∀ w, f w = (LinearMap.ker f).liftQ f le_rfl ((LinearMap.ker f).mkQ w) := fun w => by simp
  simp only [LinearMap.comp_apply]
  rw [h1, h3 (σ _), h2, ← h3]

set_option linter.unusedSectionVars false

variable {m n : Type*} [Fintype m] [Fintype n] [DecidableEq m] [DecidableEq n]

theorem eq_of_mulVec_eq {M N : Matrix m n ℝ} (h : ∀ v, M *ᵥ v = N *ᵥ v) : M = N :=
  Matrix.toLin'.injective (LinearMap.ext fun v => by simpa [Matrix.toLin'_apply] using h v)

/-- PCI_T14a. The Gram matrix `G = ΦᵀΦ` has the kernel of `Φ`. -/
theorem PCI_T14a_ker_gram (Φ : Matrix m n ℝ) (v : n → ℝ) : (Φᵀ * Φ) *ᵥ v = 0 ↔ Φ *ᵥ v = 0 := by
  constructor
  · intro h
    have h0 : (Φ *ᵥ v) ⬝ᵥ (Φ *ᵥ v) = 0 := by
      have := congrArg (fun w => v ⬝ᵥ w) h
      simpa [← Matrix.mulVec_mulVec, Matrix.dotProduct_mulVec, Matrix.vecMul_transpose] using this
    exact dotProduct_self_eq_zero.mp h0
  · intro h
    rw [← Matrix.mulVec_mulVec, h, Matrix.mulVec_zero]

/-- PCI_T14. Null-space factorization: for `G = ΦᵀΦ` and antisymmetric `Ω`,
`ker G ⊆ ker Ω` holds exactly if `Ω = Φᵀ K Φ` for some antisymmetric `K`. -/
theorem PCI_T14_nullspace_factorization (Φ : Matrix m n ℝ) (Ω : Matrix n n ℝ) (hΩ : Ωᵀ = -Ω) :
    (∀ v : n → ℝ, (Φᵀ * Φ) *ᵥ v = 0 → Ω *ᵥ v = 0) ↔ ∃ K : Matrix m m ℝ, Kᵀ = -K ∧ Ω = Φᵀ * K * Φ := by
  constructor
  · intro hker
    obtain ⟨g, hg⟩ := exists_generalized_inverse (Matrix.toLin' Φ)
    have hΦPΦ : Φ * LinearMap.toMatrix' g * Φ = Φ := by
      apply Matrix.toLin'.injective
      rw [Matrix.toLin'_mul, Matrix.toLin'_mul, Matrix.toLin'_toMatrix', LinearMap.comp_assoc]
      exact hg
    generalize LinearMap.toMatrix' g = P at hΦPΦ
    have hΩPΦ : Ω * P * Φ = Ω := eq_of_mulVec_eq fun v => by
      have hw : Φ *ᵥ ((P * Φ) *ᵥ v - v) = 0 := by
        rw [Matrix.mulVec_sub, Matrix.mulVec_mulVec, ← Matrix.mul_assoc, hΦPΦ, sub_self]
      have h0 := hker _ ((PCI_T14a_ker_gram Φ _).mpr hw)
      rw [Matrix.mulVec_sub, sub_eq_zero, Matrix.mulVec_mulVec, ← Matrix.mul_assoc] at h0
      exact h0
    have hΦPΩ : Φᵀ * Pᵀ * Ω = Ω := by
      have h0 := congrArg Matrix.transpose hΩPΦ
      rw [Matrix.transpose_mul, Matrix.transpose_mul, hΩ, Matrix.mul_neg, Matrix.mul_neg, neg_inj, ← Matrix.mul_assoc] at h0
      exact h0
    refine ⟨Pᵀ * Ω * P, ?_, ?_⟩
    · simp [Matrix.transpose_mul, hΩ, Matrix.mul_assoc]
    · calc Ω = Φᵀ * Pᵀ * Ω := hΦPΩ.symm
        _ = Φᵀ * Pᵀ * (Ω * P * Φ) := by rw [hΩPΦ]
        _ = Φᵀ * (Pᵀ * Ω * P) * Φ := by simp only [Matrix.mul_assoc]
  · rintro ⟨K, -, hK⟩ v hv
    have hΦv := (PCI_T14a_ker_gram Φ v).mp hv
    rw [hK, ← Matrix.mulVec_mulVec, hΦv, Matrix.mulVec_zero]

/-- PCI_T14b. The antisymmetry of `Ω` cannot be dropped: for `Φ = 1` and `Ω = 1` on one coordinate the kernel
inclusion holds, but no antisymmetric `K` gives `Ω = Φᵀ K Φ`. -/
theorem PCI_T14b_antisymmetry_needed :
    (∀ v : Fin 1 → ℝ, ((1 : Matrix (Fin 1) (Fin 1) ℝ)ᵀ * 1) *ᵥ v = 0 → (1 : Matrix (Fin 1) (Fin 1) ℝ) *ᵥ v = 0) ∧
    ¬ ∃ K : Matrix (Fin 1) (Fin 1) ℝ, Kᵀ = -K ∧ (1 : Matrix (Fin 1) (Fin 1) ℝ) = (1 : Matrix (Fin 1) (Fin 1) ℝ)ᵀ * K * 1 := by
  refine ⟨fun v hv => by simpa using hv, ?_⟩
  rintro ⟨K, hK, h1⟩
  have h00 : K 0 0 = 0 := by
    have := congrFun (congrFun hK 0) 0
    simp only [Matrix.transpose_apply, Matrix.neg_apply] at this
    linarith
  have := congrFun (congrFun h1 0) 0
  simp [h00] at this

end Matrix

end QIKVRT.PlanckCausalInformation.MeasureMatrix
