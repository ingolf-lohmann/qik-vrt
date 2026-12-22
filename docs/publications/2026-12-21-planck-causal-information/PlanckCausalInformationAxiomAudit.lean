import PlanckCausalInformation
open QIKVRT.PlanckCausalInformation
/- PCI_T01..T03 instantiated on Int: shows the premises are satisfiable. -/
example : (2:Int) * (1 * (3 * 2)) = 3 * (2 * 2) :=
  PCI_T01_half_erasure 2 3 2 1 (3*2) (3*(2*2)) (1*(3*2)) (by decide) rfl rfl rfl
#print axioms PCI_T01_half_erasure
#print axioms PCI_T02_bekenstein_saturation
#print axioms PCI_T03_size_independent_power
#print axioms PCI_T04_two_ticks
#print axioms PCI_T05_information_needs_distinction
#print axioms PCI_T06_distinction_is_readable
#print axioms PCI_T07_erasure_removes_information
