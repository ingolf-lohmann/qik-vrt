/- A false control: likeness alone, without any catalyst, is claimed to be enough.  The kernel must reject it. -/
import CatalystClaim
open CatalystClaim

example {E T : Type} (m : Model E T) (alike : Alike m) : AllAlways m :=
  fun e t => ⟨(alike e e t t).1.mp, (alike e e t t).2.1.mp, (alike e e t t).2.2.mp⟩
