/- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
   Copyright 2026 Ingolf Lohmann. Formalization contribution: Claude (Anthropic).
   Scope: abstract models only, see docs/QIKVRT_ROUNDTRIP_PROTOCOL_V1.md. -/
/-
  Verpflichtungsorientierte Autonomie: formaler Kern.
  Nur Lean 4 (ohne Mathlib).

  Bewiesen werden Folgerungen aus den Definitionen.
  Nicht bewiesen wird, dass ein reales System (z. B. QIK-VRT) diesem Modell
  entspricht oder autonom ist. Das bleibt eine empirische Frage.
-/

namespace QIKVRT.Autonomie

/-- Arten menschlicher Eingriffe. Freigaben sind normativ, nicht operativ. -/
inductive Kind where
  | activation
  | coordination
  | repair
  | authorization
  deriving DecidableEq, Repr

/-- Beobachtbares Ergebnis eines Laufs. -/
structure Outcome (O : Type) where
  fulfilled : O → Bool
  verified  : O → Bool
  safe      : Bool

/-- Ein System ordnet jeder Menge zugelassener Eingriffe ein Ergebnis zu.
    Dadurch ist "erforderlich" kontrafaktisch ausdrückbar.
    Zeitraum und Systemgrenze stecken in der Wahl von `run` und `I`. -/
structure System (O I : Type) where
  kind : I → Kind
  run  : (I → Bool) → Outcome O

variable {O I : Type}

/-- Eine Verpflichtung zählt nur, wenn sie erfüllt und verifiziert ist. -/
def Outcome.done (r : Outcome O) (o : O) : Bool :=
  r.fulfilled o && r.verified o

/-- Zähler der OCR; der Nenner ist `obs.length`. -/
def doneCount (r : Outcome O) (obs : List O) : Nat :=
  obs.countP r.done

/-- Nichtkompensierbarer Erfolg eines Laufs. -/
def Success (r : Outcome O) (obs : List O) : Prop :=
  obs ≠ [] ∧ r.safe = true ∧ ∀ o ∈ obs, r.done o = true

/-- Entzug: nur Freigaben bleiben zugelassen. -/
def authOnly (S : System O I) : I → Bool :=
  fun i => decide (S.kind i = .authorization)

/-- Nur Eingriffe der Art `k` werden entzogen. -/
def without (S : System O I) (k : Kind) : I → Bool :=
  fun i => decide (S.kind i ≠ k)

/-- Autonomie: Erfolg unter Entzug aller operativen Eingriffe. -/
def Autonomous (S : System O I) (obs : List O) : Prop :=
  Success (S.run (authOnly S)) obs

/-- Die Eingriffsart `k` ist einzeln erforderlich. -/
def Needed (S : System O I) (obs : List O) (k : Kind) : Prop :=
  ¬ Success (S.run (without S k)) obs

/-- Annahme: Zusätzlich zugelassene Eingriffe zerstören keinen Erfolg. -/
def Monotone (S : System O I) (obs : List O) : Prop :=
  ∀ p q : I → Bool, (∀ i, p i = true → q i = true) →
    Success (S.run p) obs → Success (S.run q) obs

/-! ## 1. Leere Menge und Nichtkompensierbarkeit -/

theorem empty_not_autonomous (S : System O I) : ¬ Autonomous S [] :=
  fun h => h.1 rfl

theorem unfulfilled_refutes (S : System O I) {obs : List O} {o : O}
    (ho : o ∈ obs) (hf : (S.run (authOnly S)).fulfilled o = false) :
    ¬ Autonomous S obs := by
  intro h
  have := h.2.2 o ho
  simp [Outcome.done, hf] at this

theorem unverified_refutes (S : System O I) {obs : List O} {o : O}
    (ho : o ∈ obs) (hv : (S.run (authOnly S)).verified o = false) :
    ¬ Autonomous S obs := by
  intro h
  have := h.2.2 o ho
  simp [Outcome.done, hv] at this

theorem unsafe_refutes (S : System O I) {obs : List O}
    (hs : (S.run (authOnly S)).safe = false) : ¬ Autonomous S obs := by
  intro h
  have := h.2.1
  simp [hs] at this

/-! ## 2. Zusammenhang mit OCR = 1 -/

theorem autonomous_iff_ocr (S : System O I) (obs : List O) :
    Autonomous S obs ↔
      0 < obs.length ∧ (S.run (authOnly S)).safe = true ∧
        doneCount (S.run (authOnly S)) obs = obs.length := by
  unfold Autonomous Success doneCount
  rw [List.countP_eq_length, List.length_pos_iff]

/-! ## 3. Weniger Verpflichtungen sind nie schwerer -/

theorem autonomous_subset (S : System O I) {obs obs' : List O}
    (hne : obs' ≠ []) (hsub : ∀ o ∈ obs', o ∈ obs)
    (h : Autonomous S obs) : Autonomous S obs' :=
  ⟨hne, h.2.1, fun o ho => h.2.2 o (hsub o ho)⟩

/-! ## 4. Erforderliche Eingriffe widerlegen Autonomie -/

theorem needed_refutes (S : System O I) {obs : List O} {k : Kind}
    (hm : Monotone S obs) (hk : k ≠ .authorization)
    (hn : Needed S obs k) : ¬ Autonomous S obs := by
  intro h
  apply hn
  refine hm _ _ ?_ h
  intro i hi
  have hi' : S.kind i = .authorization := by simpa [authOnly] using hi
  simp only [without, decide_eq_true_eq, hi']
  exact fun e => hk e.symm

/-- Ein erfolgreicher Lauf, in dem höchstens Freigaben vorkamen,
    belegt (unter Monotonie) Autonomie bezüglich `obs`. -/
theorem observed_sound (S : System O I) {obs : List O} (p : I → Bool)
    (hm : Monotone S obs)
    (hp : ∀ i, p i = true → S.kind i = .authorization)
    (h : Success (S.run p) obs) : Autonomous S obs :=
  hm p _ (fun i hi => by simp [authOnly, hp i hi]) h

/-! ## 5. Gegenbeispiel: HAI = 0 und HCI = 0 genügen nicht

  Aktivierung und Koordination können sich gegenseitig ersetzen. Dann ist
  keine Art einzeln erforderlich, der Mensch insgesamt aber schon. -/

/-- Gelingt genau dann, wenn irgendein operativer Eingriff zugelassen ist. -/
def redundant : System Unit Bool where
  kind i := if i then .activation else .coordination
  run p := ⟨fun _ => p true || p false, fun _ => true, true⟩

theorem redundant_monotone : Monotone redundant [()] := by
  intro p q hpq h
  refine ⟨by simp, rfl, ?_⟩
  intro o ho
  have h1 := h.2.2 o ho
  simp only [redundant, Outcome.done, Bool.and_true, Bool.or_eq_true] at h1 ⊢
  exact h1.imp (hpq true) (hpq false)

theorem individually_unneeded_not_sufficient :
    (∀ k, ¬ Needed redundant [()] k) ∧ ¬ Autonomous redundant [()] := by
  constructor
  · intro k hn
    apply hn
    refine ⟨by simp, rfl, ?_⟩
    intro o _
    cases k <;> rfl
  · exact unfulfilled_refutes redundant (o := ()) (by simp) rfl

/-! ## 6. Endlich viele bestandene Tests beweisen keine Allaussage -/

theorem tests_do_not_suffice (n : Nat) :
    ∃ f : Nat → Bool, (∀ i, i < n → f i = true) ∧ ¬ ∀ i, f i = true := by
  refine ⟨fun i => decide (i < n), fun i hi => by simp [hi], ?_⟩
  intro h
  have := h n
  simp at this

/-! ## 7. Die Definition ist erfüllbar, auch trivial -/

def trivialSystem : System Unit Empty where
  kind i := nomatch i
  run _ := ⟨fun _ => true, fun _ => true, true⟩

theorem trivial_autonomous : Autonomous trivialSystem [()] :=
  ⟨by simp, rfl, fun _ _ => rfl⟩

end QIKVRT.Autonomie

#print axioms QIKVRT.Autonomie.empty_not_autonomous
#print axioms QIKVRT.Autonomie.unfulfilled_refutes
#print axioms QIKVRT.Autonomie.unverified_refutes
#print axioms QIKVRT.Autonomie.unsafe_refutes
#print axioms QIKVRT.Autonomie.autonomous_iff_ocr
#print axioms QIKVRT.Autonomie.autonomous_subset
#print axioms QIKVRT.Autonomie.needed_refutes
#print axioms QIKVRT.Autonomie.observed_sound
#print axioms QIKVRT.Autonomie.redundant_monotone
#print axioms QIKVRT.Autonomie.individually_unneeded_not_sufficient
#print axioms QIKVRT.Autonomie.tests_do_not_suffice
#print axioms QIKVRT.Autonomie.trivial_autonomous
