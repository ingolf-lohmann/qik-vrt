/-
QIK-VRT, Planck causal information: when the two null spaces are equal, and what that forces.
Continuation of issue 1082 after PCI_T14. Input is the checked result PCI_T14 of
PlanckCausalInformationMeasure.lean, which is untouched; the core module PlanckCausalInformation.lean is untouched.
Checked against Mathlib (tag v4.19.0) with Lean 4.19.0.

Result. For antisymmetric `Ω` the null spaces of `G = ΦᵀΦ` and `Ω` are equal exactly if `Ω = Φᵀ K Φ` with an
antisymmetric `K` that is non-degenerate on the image of `Φ` (PCI_T15). The non-degeneracy does not depend on the
chosen `K` (PCI_T15a). Without a symmetry assumption on `Ω` the equivalence is false (PCI_T15b). Equal null
spaces force an even rank of `Φ` (PCI_T16); that needs the antisymmetry (PCI_T16b).
-/
import PlanckCausalInformationMeasure

namespace QIKVRT.PlanckCausalInformation.MeasureMatrix

open Matrix

set_option linter.unusedSectionVars false

variable {m n : Type*} [Fintype m] [Fintype n] [DecidableEq m] [DecidableEq n]

/-- `K` is non-degenerate on the image of `Φ`: a vector of the image that is `K`-orthogonal to the whole image
is zero. -/
def NondegenerateOnImage (Φ : Matrix m n ℝ) (K : Matrix m m ℝ) : Prop :=
  ∀ v : n → ℝ, (∀ u : n → ℝ, (Φ *ᵥ u) ⬝ᵥ (K *ᵥ (Φ *ᵥ v)) = 0) → Φ *ᵥ v = 0

/-- The form of `Ω = Φᵀ K Φ` is the form of `K` on the image of `Φ`. -/
theorem dotProduct_factorized (Φ : Matrix m n ℝ) (K : Matrix m m ℝ) (u v : n → ℝ) :
    u ⬝ᵥ ((Φᵀ * K * Φ) *ᵥ v) = (Φ *ᵥ u) ⬝ᵥ (K *ᵥ (Φ *ᵥ v)) := by
  rw [← Matrix.mulVec_mulVec, ← Matrix.mulVec_mulVec, Matrix.dotProduct_mulVec, Matrix.vecMul_transpose]

/-- PCI_T15a. For every factorization `Ω = Φᵀ K Φ`: the null spaces of `Φ` and `Ω` are equal exactly if `K` is
non-degenerate on the image of `Φ`. No symmetry is assumed, and the answer is the same for every such `K`. -/
theorem PCI_T15a_kernel_equality_iff_nondegenerate (Φ : Matrix m n ℝ) (Ω : Matrix n n ℝ) (K : Matrix m m ℝ)
    (hK : Ω = Φᵀ * K * Φ) :
    (∀ v : n → ℝ, Φ *ᵥ v = 0 ↔ Ω *ᵥ v = 0) ↔ NondegenerateOnImage Φ K := by
  constructor
  · intro hker v hv
    refine (hker v).mpr (dotProduct_self_eq_zero.mp ?_)
    rw [hK, dotProduct_factorized]
    exact hv _
  · intro hnd v
    constructor
    · intro hΦv
      rw [hK, ← Matrix.mulVec_mulVec, hΦv, Matrix.mulVec_zero]
    · intro hΩv
      refine hnd v fun u => ?_
      rw [← dotProduct_factorized, ← hK, hΩv, dotProduct_zero]

/-- PCI_T15. Equality of the null spaces: for `G = ΦᵀΦ` and antisymmetric `Ω`, `ker G = ker Ω` holds exactly if
`Ω = Φᵀ K Φ` for an antisymmetric `K` that is non-degenerate on the image of `Φ`. -/
theorem PCI_T15_nullspace_equality (Φ : Matrix m n ℝ) (Ω : Matrix n n ℝ) (hΩ : Ωᵀ = -Ω) :
    (∀ v : n → ℝ, (Φᵀ * Φ) *ᵥ v = 0 ↔ Ω *ᵥ v = 0) ↔
      ∃ K : Matrix m m ℝ, Kᵀ = -K ∧ Ω = Φᵀ * K * Φ ∧ NondegenerateOnImage Φ K := by
  constructor
  · intro hker
    obtain ⟨K, hKanti, hK⟩ := (PCI_T14_nullspace_factorization Φ Ω hΩ).mp fun v hv => (hker v).mp hv
    refine ⟨K, hKanti, hK, (PCI_T15a_kernel_equality_iff_nondegenerate Φ Ω K hK).mp fun v => ?_⟩
    rw [← PCI_T14a_ker_gram]
    exact hker v
  · rintro ⟨K, -, hK, hnd⟩ v
    rw [PCI_T14a_ker_gram]
    exact (PCI_T15a_kernel_equality_iff_nondegenerate Φ Ω K hK).mpr hnd v

/-- The map `Φ = (1 0)` of the counter-model PCI_T15b. -/
def counterΦ : Matrix (Fin 1) (Fin 2) ℝ := !![1, 0]

/-- The form `Ω = (0 0; 1 0)` of the counter-model PCI_T15b; it is neither symmetric nor antisymmetric. -/
def counterΩ : Matrix (Fin 2) (Fin 2) ℝ := !![0, 0; 1, 0]

/-- PCI_T15b. A symmetry assumption on `Ω` cannot be dropped: for `Φ = (1 0)` and `Ω = (0 0; 1 0)` the null
spaces of `G = ΦᵀΦ` and `Ω` are equal, but no `K` at all gives `Ω = Φᵀ K Φ`. -/
theorem PCI_T15b_symmetry_needed :
    (∀ v : Fin 2 → ℝ, (counterΦᵀ * counterΦ) *ᵥ v = 0 ↔ counterΩ *ᵥ v = 0) ∧
    ¬ ∃ K : Matrix (Fin 1) (Fin 1) ℝ, counterΩ = counterΦᵀ * K * counterΦ := by
  constructor
  · intro v
    rw [PCI_T14a_ker_gram]
    constructor
    · intro h
      have h0 : v 0 = 0 := by simpa [counterΦ, Matrix.mulVec, dotProduct, Fin.sum_univ_two] using congrFun h 0
      funext i
      fin_cases i <;> simp [counterΩ, Matrix.mulVec, dotProduct, Fin.sum_univ_two, h0]
    · intro h
      have h0 : v 0 = 0 := by simpa [counterΩ, Matrix.mulVec, dotProduct, Fin.sum_univ_two] using congrFun h 1
      funext i
      fin_cases i
      simp [counterΦ, Matrix.mulVec, dotProduct, Fin.sum_univ_two, h0]
  · rintro ⟨K, hK⟩
    have := congrFun (congrFun hK 1) 0
    simp [counterΦ, counterΩ, Matrix.mul_apply, Fin.sum_univ_two] at this

/-- For antisymmetric `K` the form changes sign when its arguments are exchanged. -/
theorem dotProduct_mulVec_antisymm (K : Matrix m m ℝ) (hK : Kᵀ = -K) (x y : m → ℝ) :
    x ⬝ᵥ (K *ᵥ y) = -(y ⬝ᵥ (K *ᵥ x)) := by
  rw [Matrix.dotProduct_mulVec, ← Matrix.mulVec_transpose, hK, Matrix.neg_mulVec, neg_dotProduct, dotProduct_comm]

/-- The form of `K` with its left argument fixed, as a linear map in the right argument. -/
def formRight (K : Matrix m m ℝ) (x : m → ℝ) : (m → ℝ) →ₗ[ℝ] ℝ where
  toFun y := x ⬝ᵥ (K *ᵥ y)
  map_add' y z := by rw [Matrix.mulVec_add, dotProduct_add]
  map_smul' a y := by rw [Matrix.mulVec_smul, dotProduct_smul]; rfl

/-- PCI_T16a. If an antisymmetric `K` is non-degenerate on the image of `Φ`, the rank of `Φ` is even. -/
theorem PCI_T16a_even_rank_of_nondegenerate (Φ : Matrix m n ℝ) (K : Matrix m m ℝ) (hK : Kᵀ = -K)
    (hnd : NondegenerateOnImage Φ K) : Even Φ.rank := by
  classical
  let S : Submodule ℝ (m → ℝ) := LinearMap.range Φ.mulVecLin
  let b := Module.finBasis ℝ S
  let B : Matrix (Fin (Module.finrank ℝ S)) (Fin (Module.finrank ℝ S)) ℝ :=
    Matrix.of fun i j => (b i : m → ℝ) ⬝ᵥ (K *ᵥ (b j : m → ℝ))
  have hBanti : Bᵀ = -B := by
    ext i j
    simp only [B, Matrix.transpose_apply, Matrix.of_apply, Matrix.neg_apply]
    exact dotProduct_mulVec_antisymm K hK _ _
  have hdet : B.det ≠ 0 := by
    intro h0
    obtain ⟨c, hc, hBc⟩ := Matrix.exists_mulVec_eq_zero_iff.mpr h0
    apply hc
    let ws : S := ∑ j, c j • b j
    let ℓ : S →ₗ[ℝ] ℝ :=
      { toFun := fun s => (s : m → ℝ) ⬝ᵥ (K *ᵥ (ws : m → ℝ))
        map_add' := fun s t => by simp [add_dotProduct]
        map_smul' := fun a s => by simp [smul_dotProduct] }
    have hcoe : (ws : m → ℝ) = ∑ j, c j • (b j : m → ℝ) := by
      simp only [ws, Submodule.coe_sum, Submodule.coe_smul]
    have hℓ : ℓ = 0 := b.ext fun i => by
      have hi : ∑ j, B i j * c j = 0 := congrFun hBc i
      show formRight K (b i : m → ℝ) (ws : m → ℝ) = 0
      rw [hcoe, map_sum, ← hi]
      exact Finset.sum_congr rfl fun j _ => by
        rw [map_smul, smul_eq_mul, mul_comm]
        rfl
    obtain ⟨v, hv⟩ := ws.2
    have hΦv : Φ *ᵥ v = (ws : m → ℝ) := hv
    have hzero : Φ *ᵥ v = 0 := hnd v fun u => by
      have hu : ℓ ⟨Φ *ᵥ u, ⟨u, rfl⟩⟩ = 0 := by rw [hℓ]; rfl
      rw [hΦv]
      exact hu
    have hws : ws = 0 := Subtype.ext (by rw [← hΦv, hzero]; rfl)
    funext j
    exact Fintype.linearIndependent_iff.mp b.linearIndependent c hws j
  have hr : Φ.rank = Module.finrank ℝ S := rfl
  rw [hr, ← Nat.not_odd_iff_even]
  intro hodd
  have h1 : B.det = (-1) ^ Module.finrank ℝ S * B.det := by
    conv_lhs => rw [← Matrix.det_transpose, hBanti, Matrix.det_neg, Fintype.card_fin]
  rw [hodd.neg_one_pow] at h1
  exact hdet (by linarith)

/-- PCI_T16. Equal null spaces force an even rank: if `Ω` is antisymmetric and `ker G = ker Ω` for `G = ΦᵀΦ`,
the rank of `Φ` is even. -/
theorem PCI_T16_even_rank_of_nullspace_equality (Φ : Matrix m n ℝ) (Ω : Matrix n n ℝ) (hΩ : Ωᵀ = -Ω)
    (hker : ∀ v : n → ℝ, (Φᵀ * Φ) *ᵥ v = 0 ↔ Ω *ᵥ v = 0) : Even Φ.rank := by
  obtain ⟨K, hKanti, -, hnd⟩ := (PCI_T15_nullspace_equality Φ Ω hΩ).mp hker
  exact PCI_T16a_even_rank_of_nondegenerate Φ K hKanti hnd

/-- PCI_T16b. The antisymmetry cannot be dropped here either: for the symmetric `Ω = 1` and `Φ = 1` on one
coordinate the null spaces are equal and the rank is odd. -/
theorem PCI_T16b_antisymmetry_needed :
    (∀ v : Fin 1 → ℝ, ((1 : Matrix (Fin 1) (Fin 1) ℝ)ᵀ * 1) *ᵥ v = 0 ↔ (1 : Matrix (Fin 1) (Fin 1) ℝ) *ᵥ v = 0) ∧
    ¬ Even (1 : Matrix (Fin 1) (Fin 1) ℝ).rank := by
  refine ⟨fun v => by simp, ?_⟩
  rw [Matrix.rank_one, Fintype.card_fin]
  decide

end QIKVRT.PlanckCausalInformation.MeasureMatrix
