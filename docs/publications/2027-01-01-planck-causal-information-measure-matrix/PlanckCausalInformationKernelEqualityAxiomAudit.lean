import PlanckCausalInformationKernelEquality
open QIKVRT.PlanckCausalInformation.MeasureMatrix Matrix
/- The condition can hold: on two coordinates the standard antisymmetric form is non-degenerate on the whole space. -/
example : NondegenerateOnImage (1 : Matrix (Fin 2) (Fin 2) ℝ) !![0, 1; -1, 0] := by
  intro v hv
  have h0 := hv ![1, 0]
  have h1 := hv ![0, 1]
  simp [Matrix.mulVec, dotProduct, Fin.sum_univ_two] at h0 h1
  rw [Matrix.one_mulVec]
  funext i
  fin_cases i <;> simp [h0, h1]
/- The condition can fail: the zero form is degenerate on a non-zero image. -/
example : ¬ NondegenerateOnImage (1 : Matrix (Fin 1) (Fin 1) ℝ) 0 := by
  intro h
  have h1 := h ![1] (fun u => by simp)
  rw [Matrix.one_mulVec] at h1
  simpa using congrFun h1 0
#print axioms PCI_T15a_kernel_equality_iff_nondegenerate
#print axioms PCI_T15_nullspace_equality
#print axioms PCI_T15b_symmetry_needed
#print axioms PCI_T16a_even_rank_of_nondegenerate
#print axioms PCI_T16_even_rank_of_nullspace_equality
#print axioms PCI_T16b_antisymmetry_needed
