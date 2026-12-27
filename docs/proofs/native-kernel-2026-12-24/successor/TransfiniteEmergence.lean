import Mathlib.SetTheory.ZFC.Rank
import Mathlib.SetTheory.Ordinal.Arithmetic
import Mathlib.SetTheory.Cardinal.Order
import Mathlib.Tactic

/-!
# Transfinite recursive emergence

Standalone extension targeting the Mathlib revision already pinned by the
QIK-VRT real-energy consumer (c44e0c8ee63ca166450922a373c7409c5d26b00b).
Uses well-founded recursion on ordinals, not a new axiom or a finite simulation.
`finiteStage` repeats the definition of RecursiveEmergence.V without importing
its unverified, newer-API-dependent source.
-/

universe u

namespace TransfiniteEmergence

noncomputable section
open Order

/-- One uniform recursion covers zero, successors, and limit stages. -/
def stage (a : Ordinal.{u}) : ZFSet.{u} :=
  Ordinal.lt_wf.fix
    (fun a rec => ⋃₀ ZFSet.range
      (fun b : Set.Iio a => (rec b.val b.property).powerset)) a

theorem stage_eq (a : Ordinal.{u}) :
    stage a = ⋃₀ ZFSet.range
      (fun b : Set.Iio a => (stage b.val).powerset) := by
  unfold stage
  rw [WellFounded.fix_eq]

/-- Each member is a subset of some strictly earlier stage. -/
theorem mem_stage {a : Ordinal.{u}} {x : ZFSet.{u}} :
    x ∈ stage a ↔ ∃ b < a, x ⊆ stage b := by
  rw [stage_eq, ZFSet.mem_sUnion]
  constructor
  · rintro ⟨y, hy, hx⟩
    obtain ⟨b, rfl⟩ := ZFSet.mem_range.mp hy
    exact ⟨b.val, b.property, ZFSet.mem_powerset.mp hx⟩
  · rintro ⟨b, hb, hx⟩
    exact ⟨(stage b).powerset,
      ZFSet.mem_range.mpr ⟨⟨b, hb⟩, rfl⟩,
      ZFSet.mem_powerset.mpr hx⟩

@[simp] theorem stage_zero : stage (0 : Ordinal.{u}) = ∅ := by
  apply ZFSet.ext
  intro x
  constructor
  · intro hx
    obtain ⟨b, hb, _⟩ := mem_stage.mp hx
    exact (not_lt_of_ge (Ordinal.zero_le b) hb).elim
  · intro hx
    exact (ZFSet.not_mem_empty x hx).elim

theorem stage_mono {a b : Ordinal.{u}} (h : a ≤ b) :
    stage a ⊆ stage b := by
  intro x hx
  obtain ⟨c, hc, hs⟩ := mem_stage.mp hx
  exact mem_stage.mpr ⟨c, lt_of_lt_of_le hc h, hs⟩

theorem stage_mem_of_lt {a b : Ordinal.{u}} (h : a < b) :
    stage a ∈ stage b :=
  mem_stage.mpr ⟨a, h, fun _ hx => hx⟩

theorem stage_proper {a b : Ordinal.{u}} (h : a < b) :
    stage a ⊆ stage b ∧ ¬ stage b ⊆ stage a := by
  refine ⟨stage_mono h.le, ?_⟩
  intro hs
  exact ZFSet.mem_irrefl _ (hs (stage_mem_of_lt h))

theorem stage_succ (a : Ordinal.{u}) :
    stage (succ a) = (stage a).powerset := by
  apply ZFSet.ext
  intro x
  rw [mem_stage, ZFSet.mem_powerset]
  constructor
  · rintro ⟨b, hb, hx⟩
    exact fun _ hy => stage_mono (lt_succ_iff.mp hb) (hx hy)
  · intro hx
    exact ⟨a, lt_succ a, hx⟩

theorem stage_add_one (a : Ordinal.{u}) :
    stage (a + 1) = (stage a).powerset := by
  rw [Ordinal.add_one_eq_succ, stage_succ]

/-- At a nonzero limit, the stage is the union of all previous stages. -/
theorem stage_limit {l : Ordinal.{u}} (hl : Ordinal.IsLimit l) :
    stage l = ⋃₀ ZFSet.range (fun b : Set.Iio l => stage b.val) := by
  apply ZFSet.ext
  intro x
  rw [ZFSet.mem_sUnion]
  constructor
  · intro hx
    obtain ⟨b, hb, hs⟩ := mem_stage.mp hx
    refine ⟨stage (succ b), ZFSet.mem_range.mpr
      ⟨⟨succ b, hl.succ_lt hb⟩, rfl⟩, ?_⟩
    rw [stage_succ]
    exact ZFSet.mem_powerset.mpr hs
  · rintro ⟨y, hy, hx⟩
    obtain ⟨b, rfl⟩ := ZFSet.mem_range.mp hy
    exact stage_mono b.property.le hx

/-- The ordinal index is exactly the set-theoretic rank. -/
theorem rank_stage (a : Ordinal.{u}) : (stage a).rank = a := by
  induction a using Ordinal.lt_wf.induction with
  | h a ih =>
    apply le_antisymm
    · apply ZFSet.rank_le_iff.mpr
      intro x hx
      obtain ⟨b, hb, hs⟩ := mem_stage.mp hx
      have hr := ZFSet.rank_mono hs
      rw [ih b hb] at hr
      exact lt_of_le_of_lt hr hb
    · apply le_of_not_gt
      intro hlt
      have hr := ZFSet.rank_lt_of_mem (stage_mem_of_lt hlt)
      rw [ih _ hlt] at hr
      exact (lt_irrefl _ hr)

/-- Rank provides an exact criterion for belonging to a stage. -/
theorem mem_stage_iff_rank (a : Ordinal.{u}) (x : ZFSet.{u}) :
    x ∈ stage a ↔ x.rank < a := by
  induction a using Ordinal.lt_wf.induction generalizing x with
  | h a ih =>
    constructor
    · intro hx
      have hr := ZFSet.rank_lt_of_mem hx
      simpa only [rank_stage] using hr
    · intro hx
      refine mem_stage.mpr ⟨x.rank, hx, ?_⟩
      intro y hy
      exact (ih x.rank hx y).mpr (ZFSet.rank_lt_of_mem hy)

theorem exhaustive (x : ZFSet.{u}) : ∃ a : Ordinal.{u}, x ∈ stage a :=
  ⟨succ x.rank, (mem_stage_iff_rank _ _).mpr (lt_succ _)⟩

theorem stage_injective : Function.Injective (stage : Ordinal.{u} → ZFSet.{u}) := by
  intro a b h
  simpa only [rank_stage] using congrArg ZFSet.rank h

/-- Cardinality in the containing type universe. No resizing axiom is used. -/
def size (x : ZFSet.{u}) : Cardinal.{u+1} := Cardinal.mk x.toSet

/-- Elements of the ZFC powerset correspond bijectively to subsets of x. -/
theorem size_powerset (x : ZFSet.{u}) : size x.powerset = 2 ^ size x := by
  classical
  let f : x.powerset.toSet → Set x.toSet := fun y => {z | z.val ∈ y.val}
  have hf : Function.Bijective f := by
    constructor
    · intro y z he
      apply Subtype.ext
      apply ZFSet.ext
      intro a
      constructor
      · intro ha
        have hx : a ∈ x := (ZFSet.mem_powerset.mp y.property) ha
        have h : (⟨a, hx⟩ : x.toSet) ∈ f y := ha
        rw [he] at h
        exact h
      · intro ha
        have hx : a ∈ x := (ZFSet.mem_powerset.mp z.property) ha
        have h : (⟨a, hx⟩ : x.toSet) ∈ f z := ha
        rw [← he] at h
        exact h
    · intro s
      let y := ZFSet.sep (fun a => ∃ h : a ∈ x,
        (⟨a, h⟩ : x.toSet) ∈ s) x
      have hy : y ∈ x.powerset := ZFSet.mem_powerset.mpr
        (fun _ h => (ZFSet.mem_sep.mp h).1)
      refine ⟨⟨y, hy⟩, ?_⟩
      apply Set.ext
      intro a
      change a.val ∈ y ↔ a ∈ s
      change a.val ∈ ZFSet.sep _ x ↔ a ∈ s
      rw [ZFSet.mem_sep]
      constructor
      · rintro ⟨_, ha, hs⟩
        exact hs
      · intro hs
        exact ⟨a.property, a.property, hs⟩
  change Cardinal.mk x.powerset.toSet = 2 ^ Cardinal.mk x.toSet
  exact (Cardinal.mk_congr (Equiv.ofBijective f hf)).trans Cardinal.mk_set

theorem size_mono {x y : ZFSet.{u}} (h : x ⊆ y) : size x ≤ size y := by
  exact Cardinal.mk_le_mk_of_subset (show x.toSet ⊆ y.toSet from h)

theorem size_succ (a : Ordinal.{u}) :
    size (stage (succ a)) = 2 ^ size (stage a) := by
  rw [stage_succ, size_powerset]

theorem size_strict {a b : Ordinal.{u}} (h : a < b) :
    size (stage a) < size (stage b) := by
  have hs : size (stage a) < size (stage (succ a)) := by
    rw [size_succ]
    exact Cardinal.cantor _
  exact lt_of_lt_of_le hs (size_mono (stage_mono (succ_le_iff.mpr h)))

/-- The original finite recursion, retained without a dependency on the old file. -/
def finiteStage : ℕ → ZFSet.{u}
  | 0 => ∅
  | n + 1 => (finiteStage n).powerset

theorem finite_agreement (n : ℕ) :
    stage (n : Ordinal.{u}) = finiteStage n := by
  induction n with
  | zero => simpa [finiteStage] using (stage_zero.{u})
  | succ n ih =>
    rw [Nat.cast_succ, stage_add_one, ih]
    rfl

/-- First genuinely infinite stage: the union of all finite stages. -/
theorem omega_stage : stage (Ordinal.omega0 : Ordinal.{u}) =
    ⋃₀ ZFSet.range (fun n : ℕ => finiteStage.{u} n) := by
  apply ZFSet.ext
  intro x
  rw [stage_limit Ordinal.isLimit_omega0, ZFSet.mem_sUnion, ZFSet.mem_sUnion]
  constructor
  · rintro ⟨y, hy, hx⟩
    obtain ⟨b, rfl⟩ := ZFSet.mem_range.mp hy
    obtain ⟨n, hn⟩ := Ordinal.lt_omega0.mp b.property
    have he : stage b.val = finiteStage n := by
      rw [hn, finite_agreement]
    exact ⟨finiteStage n, ZFSet.mem_range.mpr ⟨n, rfl⟩, by simpa only [he] using hx⟩
  · rintro ⟨y, hy, hx⟩
    obtain ⟨n, rfl⟩ := ZFSet.mem_range.mp hy
    refine ⟨stage (n : Ordinal.{u}), ZFSet.mem_range.mpr
      ⟨⟨(n : Ordinal.{u}), Ordinal.nat_lt_omega0 n⟩, rfl⟩, ?_⟩
    rwa [finite_agreement]

/-- The emergence contract holds for every pair of strictly ordered stages. -/
theorem emergence {a b : Ordinal.{u}} (h : a < b) :
    stage a ⊆ stage b ∧ ¬ stage b ⊆ stage a ∧
    stage a ∈ stage b ∧ stage a ∉ stage a ∧
    size (stage a) < size (stage b) :=
  ⟨(stage_proper h).1, (stage_proper h).2,
    stage_mem_of_lt h, ZFSet.mem_irrefl _, size_strict h⟩

-- Six finite regression definitions, plus genuine transfinite cases.
def growth : ℕ → ℕ
  | 0 => 0
  | n + 1 => 2 ^ growth n
example : growth 0 = 0 := by decide
example : growth 1 = 1 := by decide
example : growth 2 = 2 := by decide
example : growth 3 = 4 := by decide
example : growth 4 = 16 := by decide
example : growth 5 = 65536 := by decide
example : (stage (Ordinal.omega0 : Ordinal.{u})).rank = Ordinal.omega0 :=
  rank_stage _
example : stage (Ordinal.omega0 : Ordinal.{u}) ∈
    stage (succ Ordinal.omega0) := stage_mem_of_lt (lt_succ _)
example : size (stage (Ordinal.omega0 : Ordinal.{u})) <
    size (stage (succ Ordinal.omega0)) := size_strict (lt_succ _)
example : stage (Ordinal.omega0 : Ordinal.{u}) ∉ stage Ordinal.omega0 :=
  ZFSet.mem_irrefl _

#print axioms stage_limit
#print axioms rank_stage
#print axioms mem_stage_iff_rank
#print axioms size_powerset
#print axioms size_strict
#print axioms finite_agreement
#print axioms omega_stage
#print axioms emergence

end
end TransfiniteEmergence
