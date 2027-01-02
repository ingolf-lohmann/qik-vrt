/- A false control: one catalyst alone is claimed to make every element one.  The kernel must reject it. -/
import CatalystClaim
open CatalystClaim

example {E T : Type} (m : Model E T) (e : E) (t : T) (one : Catalyst m e t) : AllAlways m :=
  fun _ _ => one
