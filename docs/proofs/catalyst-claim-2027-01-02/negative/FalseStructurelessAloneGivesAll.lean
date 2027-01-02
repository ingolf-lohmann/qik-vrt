import CatalystCancelling
namespace CatalystClaim
theorem false_structureless_alone {E T : Type} (m : Model E T) (s : Structureless m) : AllAlways m :=
  cancelled m s (fun _ _ => id) (fun _ _ => trivial)
end CatalystClaim
