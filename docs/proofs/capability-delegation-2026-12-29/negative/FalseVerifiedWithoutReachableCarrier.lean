/-
A false control.  It claims a verified outcome from admission, authorization and binding alone,
for the run in which the carrier is never reachable.  The kernel must reject this file.
-/
import CapabilityDelegation
open CapabilityDelegation

example {K H C Q : Type} (F : Frame K H C Q) (s : State K H Q) (k : K) (h : H) (c : C) (q : Q)
    (hAdm : F.admitted k q c) (hAuth : F.authorized h c) (hBound : F.bound q h c) :
    (run F s [.order k q h c, .execute q h c, .report q h, .verify q]).verified q := by
  simp [run, step, hAdm, hAuth, hBound]
