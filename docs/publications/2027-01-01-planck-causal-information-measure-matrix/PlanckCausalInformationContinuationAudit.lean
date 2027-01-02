import PlanckCausalInformationContinuation

namespace QIKVRT.PlanckCausalInformation.Continuation
section
variable {V I : Type} [AddCommGroup V] [Module ℝ V] (W : I → V →ₗ[ℝ] ℝ)
example (v u : V) : cls W v = cls W u ↔ ∀ i, W i (v-u) = 0 :=
  PCI_T17a_difference W v u
example : Function.Injective (contribution W) := PCI_T17b_injective W
example (v : V) : cls W v ≠ cls W 0 ↔ ∃ i, W i v ≠ 0 := PCI_T17_nonzero W v
end

variable {O P : Type} (t : Trace O P)
example (h : Safe t 0) (s : ∀ n, StepSafe t n) :
    ∀ n o, t.pending n o → ∃ p, t.bound n o p := PCI_T18_safe t h s
example (h : Safe t 0) (s : ∀ n, StepSafe t n) (n : ℕ) (o : O)
    (a : t.pending n o) (b : ¬ t.done (n+1) o) :
    t.pending (n+1) o ∧ ∃ q, t.bound (n+1) o q := PCI_T18a_no_loss t h s n o a b
example
    (keep : ∀ n o, Ready t n o → ¬ t.advanced n o → Ready t (n+1) o)
    (fair : ∀ n o, (∀ m, n ≤ m → Ready t m o) → ∃ m, n ≤ m ∧ t.advanced m o) :
    ∀ n o, t.pending n o ∧ t.enabled n o → ∃ m, n ≤ m ∧ t.advanced m o :=
  PCI_T19_live t keep fair
example : (∀ n, Safe stalled n) ∧ (∀ n, StepSafe stalled n) ∧ ¬ Live stalled :=
  PCI_T19a_stall

open Lean in
run_cmd do
  let allowed := [``propext, ``Classical.choice, ``Quot.sound]
  for n in [``PCI_T17a_difference, ``PCI_T17b_injective, ``PCI_T17_nonzero,
            ``PCI_T18_safe, ``PCI_T18a_no_loss, ``PCI_T19_live, ``PCI_T19a_stall] do
    unless (← getConstInfo n).isTheorem do throwError "expected theorem {n}"
    let axs ← collectAxioms n
    for ax in axs do
      unless allowed.contains ax && n != ``PCI_T19a_stall do
        throwError "unexpected axiom {ax} in {n}"
end QIKVRT.PlanckCausalInformation.Continuation
