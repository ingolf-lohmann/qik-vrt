import QIKVRTEffectAck.SeedArchitecture

/-!
# Substrate-independent causal transition invariant
Candidate extension of the existing SeedArchitecture / FIT-002 model.
L is a shared causal label (e.g. transaction identity × input).
The interpretation, freshness and provenance of labels and the independent
observation channel are explicit refinement obligations, not inferred facts.
-/
namespace QIKVRT.Metatransistor.V1

open QIKVRT.V2.ConnectabilitySimulation

structure Contract (S L : Type) where
  admitted : S → L → Prop
  executed : S → L → S → Prop
  effect : S → L → S → Prop
  viable : S → Prop

def Qualified {S L : Type} (c : Contract S L)
    (s : S) (l : L) (t : S) : Prop :=
  c.admitted s l ∧ c.executed s l t ∧ c.effect s l t

structure CausalInvariant {S L : Type} (c : Contract S L) : Prop where
  execution_admitted : ∀ s l t, c.executed s l t → c.admitted s l
  effect_executed : ∀ s l t, c.effect s l t → c.executed s l t
  preserves : ∀ s l t, c.viable s → Qualified c s l t → c.viable t

theorem qualified_requires_all {S L : Type} (c : Contract S L)
    (s : S) (l : L) (t : S) :
    Qualified c s l t ↔
      c.admitted s l ∧ c.executed s l t ∧ c.effect s l t := Iff.rfl

theorem no_effect_no_completion {S L : Type} (c : Contract S L)
    {s : S} {l : L} {t : S} (h : ¬ c.effect s l t) :
    ¬ Qualified c s l t :=
  fun q => h q.2.2

theorem effect_implies_qualified {S L : Type} (c : Contract S L)
    (inv : CausalInvariant c) {s : S} {l : L} {t : S}
    (h : c.effect s l t) : Qualified c s l t := by
  have hx := inv.effect_executed s l t h
  exact ⟨inv.execution_admitted s l t hx, hx, h⟩

def asSystem {S L : Type} (c : Contract S L) :
    TypedTransitionSystem S L where
  step := Qualified c
  viable := c.viable

theorem qualified_valid_step {S L : Type} (c : Contract S L)
    (inv : CausalInvariant c) {s : S} {l : L} {t : S}
    (hs : c.viable s) (h : Qualified c s l t) :
    ValidStep (asSystem c) s l t :=
  ⟨hs, h, inv.preserves s l t hs h⟩

/-- Reuse the existing metatransistor continuation gate. -/
def guardedAdmission {S L : Type}
    (controls : S → L → QIKVRT.SeedArchitecture.V1.Controls)
    (s : S) (l : L) : Prop :=
  QIKVRT.SeedArchitecture.V1.continueAllowed (controls s l) = true

theorem guardedAdmission_iff {S L : Type}
    (controls : S → L → QIKVRT.SeedArchitecture.V1.Controls)
    (s : S) (l : L) :
    guardedAdmission controls s l ↔
      (controls s l).bindingValid = true ∧
      (controls s l).authorityValid = true ∧
      (controls s l).distinctionValid = true ∧
      (controls s l).driftDetected = false :=
  QIKVRT.SeedArchitecture.V1.continue_requires_all_guards (controls s l)

/-- A concrete substrate must preserve each stage and lift qualified steps.
    The model does not assume that a real substrate satisfies this contract. -/
structure Refines {S P L : Type}
    (spec : Contract S L) (impl : Contract P L)
    (decode : P → S) : Prop where
  viability_exact : ∀ p, impl.viable p ↔ spec.viable (decode p)
  admission_sound : ∀ p l, impl.admitted p l → spec.admitted (decode p) l
  execution_sound : ∀ p l q, impl.executed p l q →
    spec.executed (decode p) l (decode q)
  effect_sound : ∀ p l q, impl.effect p l q →
    spec.effect (decode p) l (decode q)
  lift_step : ∀ p l s, impl.viable p → Qualified spec (decode p) l s →
    ∃ q, Qualified impl p l q ∧ decode q = s

/-- Soundness of the whole A-X-E transition follows from stage soundness. -/
theorem qualified_sound {S P L : Type}
    {spec : Contract S L} {impl : Contract P L} {decode : P → S}
    (r : Refines spec impl decode) {p q : P} {l : L}
    (h : Qualified impl p l q) : Qualified spec (decode p) l (decode q) :=
  ⟨r.admission_sound p l h.1,
   r.execution_sound p l q h.2.1,
   r.effect_sound p l q h.2.2⟩

/-- State-invariant preservation is transported through the decoding map. -/
theorem refined_preserves {S P L : Type}
    {spec : Contract S L} {impl : Contract P L} {decode : P → S}
    (r : Refines spec impl decode) (inv : CausalInvariant spec)
    {p q : P} {l : L} (hp : impl.viable p)
    (h : Qualified impl p l q) : impl.viable q :=
  (r.viability_exact q).mpr
    (inv.preserves (decode p) l (decode q)
      ((r.viability_exact p).mp hp) (qualified_sound r h))

/-- Exact observable qualified-transition semantics at a viable state. -/
theorem observable_step_iff {S P L : Type}
    {spec : Contract S L} {impl : Contract P L} {decode : P → S}
    (r : Refines spec impl decode) (p : P) (l : L) (s : S)
    (hp : impl.viable p) :
    Qualified spec (decode p) l s ↔
      ∃ q, Qualified impl p l q ∧ decode q = s := by
  constructor
  · exact r.lift_step p l s hp
  · rintro ⟨q, hq, heq⟩
    rw [← heq]
    exact qualified_sound r hq

/-- Reuse FIT-002 for impl-to-abstract trace soundness. -/
theorem native_simulation {S P L : Type}
    {spec : Contract S L} {impl : Contract P L} {decode : P → S}
    (r : Refines spec impl decode) :
    ViabilitySimulation (asSystem impl) (asSystem spec)
      (fun p s => decode p = s) := by
  constructor
  · intro p s heq hp
    change impl.viable p at hp
    change spec.viable s
    rw [← heq]
    exact (r.viability_exact p).mp hp
  · intro p q s l heq h
    refine ⟨decode q, ?_, rfl⟩
    have hs : spec.viable (decode p) :=
      (r.viability_exact p).mp h.sourceViable
    have ht : spec.viable (decode q) :=
      (r.viability_exact q).mp h.targetViable
    have hq : Qualified spec (decode p) l (decode q) :=
      qualified_sound r h.transition
    rw [← heq]
    exact ⟨hs, hq, ht⟩

/-- Reuse FIT-002 for abstract-to-impl trace completeness. -/
theorem abstract_simulation {S P L : Type}
    {spec : Contract S L} {impl : Contract P L} {decode : P → S}
    (r : Refines spec impl decode) :
    ViabilitySimulation (asSystem spec) (asSystem impl)
      (fun s p => decode p = s) := by
  constructor
  · intro s p heq hs
    change spec.viable s at hs
    change impl.viable p
    apply (r.viability_exact p).mpr
    rw [heq]
    exact hs
  · intro s t p l heq h
    have hp : impl.viable p := (r.viability_exact p).mpr (by
      rw [heq]
      exact h.sourceViable)
    have hq : Qualified spec (decode p) l t := by
      rw [heq]
      exact h.transition
    obtain ⟨q, hNative, hDecode⟩ := r.lift_step p l t hp hq
    have ht : impl.viable q := (r.viability_exact q).mpr (by
      rw [hDecode]
      exact h.targetViable)
    exact ⟨q, ⟨hp, hNative, ht⟩, hDecode⟩

/-- Any finite qualified trace has exactly the same abstract endpoints and labels. -/
theorem observable_trace_iff {S P L : Type}
    {spec : Contract S L} {impl : Contract P L} {decode : P → S}
    (r : Refines spec impl decode) (p : P) (labels : List L) (s : S) :
    ViableTrace (asSystem spec) (decode p) labels s ↔
      ∃ q, ViableTrace (asSystem impl) p labels q ∧ decode q = s := by
  constructor
  · intro h
    exact simulation_preserves_viable_trace (abstract_simulation r)
      (decode p) s p labels rfl h
  · rintro ⟨q, h, heq⟩
    obtain ⟨t, ht, hdt⟩ := simulation_preserves_viable_trace
      (native_simulation r) p q (decode p) labels rfl h
    have hts : t = s := hdt.symm.trans heq
    rw [hts] at ht
    exact ht

/-- Main substrate-independence theorem for finite viable causal traces. -/
theorem substrate_independence {S P Q L : Type}
    {spec : Contract S L} {m : Contract P L} {n : Contract Q L}
    {decodeM : P → S} {decodeN : Q → S}
    (rm : Refines spec m decodeM) (rn : Refines spec n decodeN)
    (p : P) (q : Q) (labels : List L) (s : S)
    (same : decodeM p = decodeN q) :
    (∃ p', ViableTrace (asSystem m) p labels p' ∧ decodeM p' = s) ↔
    (∃ q', ViableTrace (asSystem n) q labels q' ∧ decodeN q' = s) := by
  rw [← observable_trace_iff rm p labels s,
      ← observable_trace_iff rn q labels s, same]

/-- A concrete logical witness: execution without observation is not completion. -/
def pendingExample : Contract Unit Unit where
  admitted := fun _ _ => True
  executed := fun _ _ _ => True
  effect := fun _ _ _ => False
  viable := fun _ => True

theorem pending_example_safe : CausalInvariant pendingExample := by
  constructor
  · intro s l t h
    exact True.intro
  · intro s l t h
    exact False.elim h
  · intro s l t hs h
    exact True.intro

theorem pending_example_not_completed :
    pendingExample.executed () () () ∧ ¬ Qualified pendingExample () () () :=
  ⟨True.intro, no_effect_no_completion pendingExample (s := ()) (l := ()) (t := ()) (fun h => h)⟩

/-- Non-vacuous Boolean model witness; not a hardware observation. -/
def toggleExample : Contract Bool Unit where
  admitted := fun _ _ => True
  executed := fun s _ t => t = !s
  effect := fun s _ t => t = !s
  viable := fun _ => True

theorem toggle_example_safe : CausalInvariant toggleExample := by
  constructor
  · intro s l t h
    exact True.intro
  · intro s l t h
    exact h
  · intro s l t hs h
    exact True.intro

theorem toggle_example_completed : Qualified toggleExample false () true :=
  ⟨True.intro, rfl, rfl⟩

#print axioms qualified_valid_step
#print axioms refined_preserves
#print axioms observable_step_iff
#print axioms observable_trace_iff
#print axioms substrate_independence
#print axioms pending_example_not_completed
#print axioms toggle_example_completed

end QIKVRT.Metatransistor.V1
