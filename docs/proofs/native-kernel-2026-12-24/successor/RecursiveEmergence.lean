import Mathlib
import TransfiniteEmergence

/-!
# Recursive powerset emergence
A finite-stage hierarchy of actual ZFC sets, with a computable cardinal
recurrence. No new axioms or admitted proofs are declared in this file.
-/

namespace RecursiveEmergence

noncomputable def V : ℕ → ZFSet.{0}
  | 0 => ∅
  | n + 1 => (V n).powerset

@[simp] theorem V_zero : V 0 = ∅ := rfl

theorem V_succ (n : ℕ) : V (n + 1) = (V n).powerset := rfl

-- The first successor is exactly the singleton of the empty set.
theorem V_one : V 1 = ({(∅ : ZFSet.{0})} : ZFSet.{0}) := by
  apply ZFSet.ext
  intro x
  change x ∈ (∅ : ZFSet.{0}).powerset ↔ x ∈ ({(∅ : ZFSet.{0})} : ZFSet.{0})
  rw [ZFSet.mem_powerset, ZFSet.mem_singleton]
  constructor
  · intro h
    apply (ZFSet.eq_empty x).2
    intro y hy
    exact ZFSet.not_mem_empty y (ZFSet.subset_def.mp h hy)
  · rintro rfl
    exact ZFSet.empty_subset _

theorem empty_ne_singleton :
    (∅ : ZFSet.{0}) ≠ ({(∅ : ZFSet.{0})} : ZFSet.{0}) := by
  intro h
  have hm : (∅ : ZFSet.{0}) ∈ ({(∅ : ZFSet.{0})} : ZFSet.{0}) :=
    ZFSet.mem_singleton.mpr rfl
  rw [← h] at hm
  exact ZFSet.not_mem_empty _ hm

-- Every old element is preserved in the next stage.
theorem V_subset_succ (n : ℕ) : V n ⊆ V (n + 1) := by
  induction n with
  | zero => exact ZFSet.empty_subset _
  | succ n ih =>
    rw [V_succ n, V_succ (n + 1)]
    apply ZFSet.subset_def.mpr
    intro x hx
    apply ZFSet.mem_powerset.mpr
    apply ZFSet.subset_def.mpr
    intro y hy
    exact ZFSet.subset_def.mp ih
      (ZFSet.subset_def.mp (ZFSet.mem_powerset.mp hx) hy)

-- The old stage itself becomes an element of the new stage.
theorem V_mem_succ (n : ℕ) : V n ∈ V (n + 1) := by
  rw [V_succ]
  apply ZFSet.mem_powerset.mpr
  exact ZFSet.subset_def.mpr (fun _ h => h)

theorem V_not_mem_self (n : ℕ) : V n ∉ V n :=
  ZFSet.mem_irrefl _

theorem V_proper_growth (n : ℕ) :
    V n ⊆ V (n + 1) ∧ ¬ V (n + 1) ⊆ V n := by
  refine ⟨V_subset_succ n, ?_⟩
  intro h
  exact V_not_mem_self n (ZFSet.subset_def.mp h (V_mem_succ n))

theorem V_succ_nonempty (n : ℕ) : V (n + 1) ≠ ∅ := by
  intro h
  have hm := V_mem_succ n
  rw [h] at hm
  exact ZFSet.not_mem_empty _ hm

-- Cardinal arithmetic is the actual cardinality of the sets.
-- Mathlib v4.19.0 has no `ZFSet.card`; `size` is the cardinality of the set of members.
noncomputable abbrev card (x : ZFSet.{0}) : Cardinal.{1} := TransfiniteEmergence.size x

theorem card_empty : card ∅ = 0 := by
  simp [card, TransfiniteEmergence.size, ZFSet.toSet_empty]

theorem card_singleton (x : ZFSet.{0}) : card {x} = 1 := by
  simp [card, TransfiniteEmergence.size, ZFSet.toSet_singleton]

theorem card_powerset (x : ZFSet.{0}) : card x.powerset = 2 ^ card x :=
  TransfiniteEmergence.size_powerset x

theorem card_zero : (card (V 0)) = 0 := by
  rw [V_zero, card_empty]

theorem card_one : (card (V 1)) = 1 := by
  rw [V_one, card_singleton]

theorem card_succ (n : ℕ) :
    (card (V (n + 1))) = 2 ^ (card (V n)) := by
  rw [V_succ, card_powerset]

theorem card_growth (n : ℕ) : (card (V n)) < (card (V (n + 1))) := by
  rw [card_succ]
  exact Cardinal.cantor _

-- The computable finite cardinal recurrence, without enumerating sets.
def growth : ℕ → ℕ
  | 0 => 0
  | n + 1 => 2 ^ growth n

theorem card_eq_growth (n : ℕ) : (card (V n)) = (growth n : Cardinal.{1}) := by
  induction n with
  | zero => simpa [growth] using card_zero
  | succ n ih =>
    rw [card_succ, ih]
    simp [growth, Cardinal.power_natCast]

theorem growth_strict (n : ℕ) : growth n < growth (n + 1) := by
  change growth n < 2 ^ growth n
  exact Nat.lt_two_pow_self

theorem growth_unbounded (n : ℕ) : n ≤ growth n := by
  induction n with
  | zero => exact Nat.zero_le _
  | succ n ih =>
    exact Nat.succ_le_of_lt (lt_of_le_of_lt ih (growth_strict n))

-- The combined emergence contract.
theorem emergence (n : ℕ) :
    V n ⊆ V (n + 1) ∧
    ¬ V (n + 1) ⊆ V n ∧
    V n ∈ V (n + 1) ∧
    V n ∉ V n ∧
    (card (V (n + 1))) = 2 ^ (card (V n)) ∧
    (card (V n)) < (card (V (n + 1))) :=
  ⟨(V_proper_growth n).1, (V_proper_growth n).2,
    V_mem_succ n, V_not_mem_self n, card_succ n, card_growth n⟩

-- Finite regression statements (evaluated by the Lean kernel if compiled).
example : growth 0 = 0 := by decide
example : growth 1 = 1 := by decide
example : growth 2 = 2 := by decide
example : growth 3 = 4 := by decide
example : growth 4 = 16 := by decide
example : growth 5 = 65536 := by decide

#eval (List.range 6).map growth
#print axioms emergence
#print axioms card_eq_growth

end RecursiveEmergence
