/- QIK-VRT #1082, item 7. Formal reconstruction, not a transcript.
   Source and scope: https://github.com/ingolf-lohmann/qik-vrt/issues/1082#issuecomment-8277790967 -/
import Mathlib

namespace QIKVRT.PlanckCausalInformation.Continuation

section Observation
variable {V I : Type} [AddCommGroup V] [Module ℝ V] (W : I → V →ₗ[ℝ] ℝ)

/-- The equivalence induced by the supplied observations, not an external causal relation. -/
def sameEffect : Setoid V where
  r x y := ∀ i, W i x = W i y
  iseqv := ⟨fun _ _ => rfl, fun h i => (h i).symm, fun h k i => (h i).trans (k i)⟩

def cls (v : V) : Quotient (sameEffect W) := Quotient.mk (sameEffect W) v

def contribution : Quotient (sameEffect W) → (I → ℝ) :=
  Quotient.lift (fun v i => W i v) (fun _ _ h => funext h)

theorem PCI_T17a_difference (v u : V) :
    cls W v = cls W u ↔ ∀ i, W i (v - u) = 0 := by
  constructor
  · intro h i
    rw [map_sub, sub_eq_zero]
    have he : ∀ j, W j v = W j u := Quotient.exact h
    exact he i
  · intro h
    apply Quotient.sound
    change ∀ i, W i v = W i u
    intro i
    exact sub_eq_zero.mp (by rw [← map_sub]; exact h i)

theorem PCI_T17b_injective : Function.Injective (contribution W) := by
  intro a b
  refine Quotient.inductionOn₂ a b ?_
  intro v u h
  apply Quotient.sound
  change ∀ i, W i v = W i u
  exact fun i => congrFun h i

theorem PCI_T17_nonzero (v : V) :
    cls W v ≠ cls W 0 ↔ ∃ i, W i v ≠ 0 := by
  classical
  simp only [Ne, PCI_T17a_difference W, sub_zero, not_forall]

end Observation

/-- An obligation includes its causal identity. Pending ranges over the entire
    inventory at time n, including newly discovered repairs and successors. -/
structure Trace (O P : Type) where
  pending : ℕ → O → Prop
  bound : ℕ → O → P → Prop
  done : ℕ → O → Prop
  enabled : ℕ → O → Prop
  advanced : ℕ → O → Prop

variable {O P : Type} (t : Trace O P)

def Safe (n : ℕ) : Prop := ∀ o, t.pending n o → ∃ p, t.bound n o p

structure StepSafe (n : ℕ) : Prop where
  retain : ∀ o, t.pending n o → ¬ t.done (n+1) o → t.pending (n+1) o
  carry : ∀ o p, t.pending n o → t.bound n o p → t.pending (n+1) o →
    ∃ q, t.bound (n+1) o q
  discover : ∀ o, ¬ t.pending n o → t.pending (n+1) o → ∃ q, t.bound (n+1) o q

theorem PCI_T18_safe (init : Safe t 0) (step : ∀ n, StepSafe t n) :
    ∀ n, Safe t n := by
  intro n
  induction n with
  | zero => exact init
  | succ n ih =>
    intro o hn
    by_cases h : t.pending n o
    · obtain ⟨p, hp⟩ := ih o h
      exact (step n).carry o p h hp hn
    · exact (step n).discover o h hn

theorem PCI_T18a_no_loss (init : Safe t 0) (step : ∀ n, StepSafe t n)
    (n : ℕ) (o : O) (ho : t.pending n o) (hd : ¬ t.done (n+1) o) :
    t.pending (n+1) o ∧ ∃ q, t.bound (n+1) o q := by
  have h := (step n).retain o ho hd
  exact ⟨h, PCI_T18_safe t init step (n+1) o h⟩

def Ready (n : ℕ) (o : O) : Prop := t.pending n o ∧ t.enabled n o
def Live : Prop := ∀ n o, Ready t n o → ∃ m, n ≤ m ∧ t.advanced m o

/-- Persistence until progress plus weak fairness for the same action. -/
theorem PCI_T19_live
    (keep : ∀ n o, Ready t n o → ¬ t.advanced n o → Ready t (n+1) o)
    (fair : ∀ n o, (∀ m, n ≤ m → Ready t m o) → ∃ m, n ≤ m ∧ t.advanced m o) :
    Live t := by
  intro n o h
  by_contra never
  apply never
  apply fair n o
  intro m hm
  induction m, hm using Nat.le_induction with
  | base => exact h
  | succ k hk ih => exact keep k o ih (fun a => never ⟨k, hk, a⟩)

def stalled : Trace Unit Unit :=
  ⟨fun _ _ => True, fun _ _ _ => True, fun _ _ => False,
   fun _ _ => True, fun _ _ => False⟩

theorem PCI_T19a_stall :
    (∀ n, Safe stalled n) ∧ (∀ n, StepSafe stalled n) ∧ ¬ Live stalled := by
  refine ⟨fun _ _ _ => ⟨(), trivial⟩, ?_, ?_⟩
  · intro n
    exact ⟨fun _ _ _ => trivial, fun _ _ _ _ _ => ⟨(), trivial⟩,
      fun _ _ _ => ⟨(), trivial⟩⟩
  · intro h
    obtain ⟨_, _, ha⟩ := h 0 () ⟨trivial, trivial⟩
    exact ha

#print axioms PCI_T17a_difference
#print axioms PCI_T17b_injective
#print axioms PCI_T17_nonzero
#print axioms PCI_T18_safe
#print axioms PCI_T18a_no_loss
#print axioms PCI_T19_live
#print axioms PCI_T19a_stall
end QIKVRT.PlanckCausalInformation.Continuation
