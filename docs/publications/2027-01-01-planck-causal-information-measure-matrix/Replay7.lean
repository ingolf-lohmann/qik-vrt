import Lean
import Lean.Replay
open Lean
def main (args : List String) : IO Unit := do
  initSearchPath (← findSysroot)
  let [file] := args | throw (IO.userError "expected one olean")
  let (m, _) ← readModuleData file
  let env ← importModules m.imports {} 0
  let mut fresh : Std.HashMap Name ConstantInfo := {}
  for c in m.constants do
    if c.isUnsafe || c.isPartial then continue
    if c.isAxiom then throw (IO.userError s!"unexpected axiom: {c.name}")
    fresh := fresh.insert c.name c
  let checked ← Lean.Environment.replay fresh env
  for s in ["PCI_T17a_difference", "PCI_T17b_injective", "PCI_T17_nonzero",
            "PCI_T18_safe", "PCI_T18a_no_loss", "PCI_T19_live", "PCI_T19a_stall"] do
    let n := Name.str `QIKVRT.PlanckCausalInformation.Continuation s
    unless fresh.contains n && (checked.find? n).any (·.isTheorem) do
      throw (IO.userError s!"missing theorem: {n}")
    IO.println s!"kernel replay OK {n}"
