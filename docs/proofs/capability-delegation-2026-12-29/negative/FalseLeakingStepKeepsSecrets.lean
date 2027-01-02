/-
A false control.  It adds the one step CD1 excludes, handing a secret over, and then claims the
safety theorem anyway.  The kernel must reject this file.
-/
inductive Step (K H : Type) where
  | handOver (k : K) (h : H)

structure State (K H : Type) where
  holds : K → H → Prop

def step {K H : Type} (s : State K H) : Step K H → State K H
  | .handOver k h => { holds := fun k' h' => s.holds k' h' ∨ (k' = k ∧ h' = h) }

theorem no_secret_transfer {K H : Type} (s : State K H) (a : Step K H) :
    (step s a).holds = s.holds := by
  cases a <;> rfl
