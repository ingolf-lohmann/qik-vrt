/- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
   Copyright 2026 Ingolf Lohmann. Formalization contribution: Claude (Anthropic).
   Scope: abstract models only, see docs/QIKVRT_ROUNDTRIP_PROTOCOL_V1.md. -/
/-
  Übergabe zwischen zwei Modellen als Zustandsautomat, mit
  nichtdeterministischer Autonomie. Nur Lean 4 (ohne Mathlib), eigenständig.

  Stufe 0: Claude bearbeitet den Auftrag
  Stufe 1: ChatGPT übernimmt das Ergebnis
  Stufe 2: Prüfinstanz nimmt ab
  Position 3: abgenommen

  Bewiesen wird das Protokollmodell, nicht seine reale Umsetzung.
  Annahmen: Der Speicher verliert nichts, `commit` ist atomar (Wirkung und
  Fortschritt werden gemeinsam gespeichert), die Prüfinstanz ist unabhängig.
-/

namespace QIKVRT.Uebergabe

/-! ## 1. Nichtdeterministische Autonomie -/

inductive Kind where
  | activation | coordination | repair | authorization
  deriving DecidableEq

structure Outcome (O : Type) where
  fulfilled : O → Bool
  verified  : O → Bool
  safe      : Bool

def Success {O : Type} (r : Outcome O) (obs : List O) : Prop :=
  obs ≠ [] ∧ r.safe = true ∧
    ∀ o ∈ obs, r.fulfilled o = true ∧ r.verified o = true

/-- `run p r`: Bei zugelassenen Eingriffen `p` ist Ergebnis `r` möglich. -/
structure NSystem (O I : Type) where
  kind : I → Kind
  run  : (I → Bool) → Outcome O → Prop

def authOnly {O I : Type} (S : NSystem O I) : I → Bool :=
  fun i => decide (S.kind i = .authorization)

/-- Autonom: Es gibt ein mögliches Ergebnis, und jedes mögliche ist ein Erfolg. -/
def Autonomous {O I : Type} (S : NSystem O I) (obs : List O) : Prop :=
  (∃ r, S.run (authOnly S) r) ∧ ∀ r, S.run (authOnly S) r → Success r obs

/-- Ein einziger möglicher Fehlschlag widerlegt Autonomie. -/
theorem one_failure_refutes {O I : Type} (S : NSystem O I) {obs : List O}
    {r : Outcome O} (hr : S.run (authOnly S) r) (hf : ¬ Success r obs) :
    ¬ Autonomous S obs :=
  fun h => hf (h.2 r hr)

/-- Ein einzelner Erfolg genügt dagegen nicht. -/
theorem one_success_insufficient :
    ∃ (S : NSystem Unit Empty) (r : Outcome Unit),
      S.run (authOnly S) r ∧ Success r [()] ∧ ¬ Autonomous S [()] := by
  refine ⟨⟨fun i => (nomatch i), fun _ _ => True⟩,
    ⟨fun _ => true, fun _ => true, true⟩, trivial, ?_, ?_⟩
  · exact ⟨by simp, rfl, fun _ _ => ⟨rfl, rfl⟩⟩
  · intro h
    have := (h.2 ⟨fun _ => false, fun _ => true, true⟩ trivial).2.2 () (by simp)
    simp at this

/-! ## 2. Das Übergabeprotokoll -/

/-- `early`: Auftrag wird schon beim Abholen gelöscht.
    `guarded`: Speichern nur, wenn der Auftrag noch auf dieser Stufe steht. -/
structure Config where
  early   : Bool
  guarded : Bool

def safeConfig : Config := ⟨false, true⟩

structure State where
  /-- Position im dauerhaften Speicher; `none` heißt: nicht mehr vorhanden. -/
  pos     : Option Nat
  /-- Sitzungen, die den Auftrag je Stufe flüchtig halten (auch mehrere). -/
  hold    : Nat → Nat
  /-- Wie oft die Wirkung je Stufe eingetreten ist. -/
  effects : Nat → Nat

def bump (f : Nat → Nat) (k : Nat) : Nat → Nat :=
  fun j => if j = k then f j + 1 else f j

def drop (f : Nat → Nat) (k : Nat) : Nat → Nat :=
  fun j => if j = k then f j - 1 else f j

def init : State := ⟨some 0, fun _ => 0, fun _ => 0⟩

inductive Step (c : Config) : State → State → Prop where
  | pick (s : State) (k : Nat) (hp : s.pos = some k) (hk : k < 3) :
      Step c s ⟨if c.early then none else s.pos, bump s.hold k, s.effects⟩
  | crash (s : State) (k : Nat) (hh : 0 < s.hold k) :
      Step c s ⟨s.pos, drop s.hold k, s.effects⟩
  | commit (s : State) (k : Nat) (hh : 0 < s.hold k)
      (hg : c.guarded = true → s.pos = some k) :
      Step c s ⟨some (k + 1), drop s.hold k, bump s.effects k⟩
  | discard (s : State) (k : Nat) (hh : 0 < s.hold k)
      (hg : c.guarded = true) (hp : s.pos ≠ some k) :
      Step c s ⟨s.pos, drop s.hold k, s.effects⟩

inductive Steps (c : Config) : State → State → Prop where
  | refl (s : State) : Steps c s s
  | tail {s t u : State} : Steps c s t → Step c t u → Steps c s u

def Reachable (c : Config) (s : State) : Prop := Steps c init s

/-! ## 3. Sicherheit: kein Verlust, keine doppelte Wirkung -/

def Inv (s : State) : Prop :=
  (∀ k, 0 < s.hold k → k < 3) ∧
  ∃ p, p ≤ 3 ∧ s.pos = some p ∧ ∀ k, s.effects k = if k < p then 1 else 0

theorem drop_pos {f : Nat → Nat} {k j : Nat} (h : 0 < drop f k j) : 0 < f j := by
  unfold drop at h
  split at h <;> omega

theorem inv_step {s t : State} (hi : Inv s) (h : Step safeConfig s t) : Inv t := by
  obtain ⟨hh, p, hp3, hpos, heff⟩ := hi
  cases h with
  | pick k hp hk =>
    refine ⟨?_, p, hp3, by simpa [safeConfig] using hpos, heff⟩
    intro j hj
    by_cases e : j = k
    · omega
    · exact hh j (by simpa [bump, e] using hj)
  | crash k h0 => exact ⟨fun j hj => hh j (drop_pos hj), p, hp3, hpos, heff⟩
  | discard k h0 hg hne => exact ⟨fun j hj => hh j (drop_pos hj), p, hp3, hpos, heff⟩
  | commit k h0 hg =>
    have hk := hh k h0
    have e : p = k := by
      have := hg rfl
      rw [hpos] at this
      exact Option.some.inj this
    subst e
    refine ⟨fun j hj => hh j (drop_pos hj), p + 1, by omega, rfl, ?_⟩
    intro j
    simp only [bump, heff j]
    by_cases e : j = p
    · subst e; simp
    · by_cases l : j < p
      · simp [e, l, Nat.lt_succ_of_lt l]
      · have : ¬ j < p + 1 := by omega
        simp [e, l, this]

theorem inv_init : Inv init :=
  ⟨fun k h => by simp [init] at h, 0, by omega, rfl, fun k => by simp [init]⟩

theorem inv_reachable {s : State} (h : Reachable safeConfig s) : Inv s := by
  unfold Reachable at h
  generalize hs : init = a at h
  induction h with
  | refl => subst hs; exact inv_init
  | tail _ hst ih => exact inv_step ih hst

/-- Kein Auftrag geht verloren, bei beliebig vielen Abstürzen und Doppelstarts. -/
theorem never_lost {s : State} (h : Reachable safeConfig s) : s.pos ≠ none := by
  obtain ⟨_, p, _, hp, _⟩ := inv_reachable h
  simp [hp]

/-- Keine Wirkung tritt mehrfach ein. -/
theorem effect_at_most_once {s : State} (h : Reachable safeConfig s) (k : Nat) :
    s.effects k ≤ 1 := by
  obtain ⟨_, p, _, _, he⟩ := inv_reachable h
  rw [he k]
  split <;> omega

/-- Nach der Abnahme ist jede der drei Stufen genau einmal ausgeführt. -/
theorem accepted_exactly_once {s : State} (h : Reachable safeConfig s)
    (ha : s.pos = some 3) (k : Nat) (hk : k < 3) : s.effects k = 1 := by
  obtain ⟨_, p, _, hp, he⟩ := inv_reachable h
  rw [ha] at hp
  have : 3 = p := Option.some.inj hp
  subst this
  simp [he k, hk]

/-! ## 4. Beide Schutzregeln sind nötig -/

/-- Früh gelöscht und dann abgestürzt: Der Auftrag ist weg, niemand hält ihn. -/
theorem early_delete_loses (g : Bool) :
    ∃ s, Reachable ⟨true, g⟩ s ∧ s.pos = none ∧ ∀ k, s.hold k = 0 := by
  refine ⟨_, .tail (.tail (.refl _) (.pick init 0 rfl (by omega)))
    (.crash _ 0 (by simp [bump, init])), rfl, ?_⟩
  intro k
  simp only [drop, bump, init]
  split <;> simp_all

/-- Ein verlorener Auftrag kommt ohne Eingriff von außen nie zurück. -/
theorem lost_is_final {c : Config} {s t : State} (hp : s.pos = none)
    (hh : ∀ k, s.hold k = 0) : ¬ Step c s t := by
  intro h
  cases h with
  | pick k h1 _ => simp [hp] at h1
  | crash k h1 => simp [hh k] at h1
  | commit k h1 _ => simp [hh k] at h1
  | discard k h1 _ _ => simp [hh k] at h1

/-- Ohne Prüfung beim Speichern wirken zwei parallele Sitzungen doppelt. -/
theorem unguarded_duplicates :
    ∃ s, Reachable ⟨false, false⟩ s ∧ s.effects 0 = 2 := by
  refine ⟨_, .tail (.tail (.tail (.tail (.refl _)
    (.pick init 0 rfl (by omega)))
    (.pick _ 0 rfl (by omega)))
    (.commit _ 0 (by simp [bump, init]) (by simp)))
    (.commit _ 0 (by simp [bump, drop, init]) (by simp)), ?_⟩
  simp [bump, init]

/-! ## 5. Lebendigkeit: Auslöser und Fairness -/

/-- Ein Takt: nichts, ein gelungener Lauf oder ein abgestürzter Lauf. -/
inductive Tick where
  | idle
  | ok (k : Nat)
  | crash (k : Nat)

def tick (s : State) : Tick → State
  | .ok k => if s.pos = some k ∧ k < 3 then
      ⟨some (k + 1), s.hold, bump s.effects k⟩ else s
  | _ => s

theorem drop_bump (f : Nat → Nat) (k : Nat) : drop (bump f k) k = f := by
  funext j
  simp only [drop, bump]
  split <;> simp

theorem steps_trans {c : Config} {s t u : State} (h1 : Steps c s t)
    (h2 : Steps c t u) : Steps c s u := by
  induction h2 with
  | refl => exact h1
  | tail _ h ih => exact .tail ih h

/-- Jeder Takt ist eine zulässige Schrittfolge des Protokolls. -/
theorem tick_steps (s : State) (t : Tick) : Steps safeConfig s (tick s t) := by
  cases t with
  | idle => exact .refl _
  | crash k => exact .refl _
  | ok k =>
    by_cases h : s.pos = some k ∧ k < 3
    · have h1 : Step safeConfig s ⟨s.pos, bump s.hold k, s.effects⟩ :=
        .pick s k h.1 h.2
      have h2 := Step.commit (c := safeConfig)
        ⟨s.pos, bump s.hold k, s.effects⟩ k (by simp [bump]) (fun _ => h.1)
      simp only [drop_bump] at h2
      simp only [tick, if_pos h]
      exact .tail (.tail (.refl _) h1) h2
    · simp only [tick, if_neg h]
      exact .refl _

/-- Ein abgestürzter Lauf (abholen, abstürzen) lässt den Zustand unverändert. -/
theorem crash_harmless (s : State) (k : Nat) (hp : s.pos = some k) (hk : k < 3) :
    Steps safeConfig s s := by
  have h1 : Step safeConfig s ⟨s.pos, bump s.hold k, s.effects⟩ := .pick s k hp hk
  have h2 := Step.crash (c := safeConfig)
    ⟨s.pos, bump s.hold k, s.effects⟩ k (by simp [bump])
  simp only [drop_bump] at h2
  exact .tail (.tail (.refl _) h1) h2

def runN (σ : Nat → Tick) : Nat → State
  | 0 => init
  | n + 1 => tick (runN σ n) (σ n)

theorem runN_reachable (σ : Nat → Tick) (n : Nat) :
    Reachable safeConfig (runN σ n) := by
  induction n with
  | zero => exact .refl _
  | succ n ih => exact steps_trans ih (tick_steps _ _)

/-- Jede Stufe gelingt immer wieder einmal. Abstürze dazwischen sind erlaubt. -/
def Fair (σ : Nat → Tick) : Prop :=
  ∀ k, k < 3 → ∀ n, ∃ m, n ≤ m ∧ σ m = .ok k

theorem tick_mono {s : State} {p : Nat} (h : s.pos = some p) (t : Tick) :
    ∃ q, p ≤ q ∧ (tick s t).pos = some q := by
  cases t with
  | idle => exact ⟨p, Nat.le_refl _, h⟩
  | crash k => exact ⟨p, Nat.le_refl _, h⟩
  | ok k =>
    by_cases hc : s.pos = some k ∧ k < 3
    · have : p = k := Option.some.inj (h.symm.trans hc.1)
      exact ⟨k + 1, by omega, by simp only [tick, if_pos hc]⟩
    · exact ⟨p, Nat.le_refl _, by simp only [tick, if_neg hc]; exact h⟩

theorem run_mono (σ : Nat → Tick) {n p : Nat} (h : (runN σ n).pos = some p)
    (d : Nat) : ∃ q, p ≤ q ∧ (runN σ (n + d)).pos = some q := by
  induction d with
  | zero => exact ⟨p, Nat.le_refl _, h⟩
  | succ d ih =>
    obtain ⟨q, hq, hs⟩ := ih
    obtain ⟨r, hr, ht⟩ := tick_mono hs (σ (n + d))
    exact ⟨r, Nat.le_trans hq hr, ht⟩

theorem progress (σ : Nat → Tick) (hf : Fair σ) (k : Nat) (hk : k ≤ 3) :
    ∃ n p, k ≤ p ∧ (runN σ n).pos = some p := by
  induction k with
  | zero => exact ⟨0, 0, Nat.le_refl _, rfl⟩
  | succ k ih =>
    obtain ⟨n, p, hp, hs⟩ := ih (by omega)
    obtain ⟨m, hm, ht⟩ := hf k (by omega) n
    obtain ⟨q, hq, hq'⟩ := run_mono σ hs (m - n)
    rw [Nat.add_sub_cancel' hm] at hq'
    by_cases e : q = k
    · subst e
      refine ⟨m + 1, q + 1, Nat.le_refl _, ?_⟩
      show (tick (runN σ m) (σ m)).pos = _
      rw [ht]
      simp only [tick, if_pos (And.intro hq' (show q < 3 by omega))]
    · exact ⟨m, q, by omega, hq'⟩

/-- Unter Fairness wird der Auftrag irgendwann abgenommen. -/
theorem eventually_accepted (σ : Nat → Tick) (hf : Fair σ) :
    ∃ n, (runN σ n).pos = some 3 := by
  obtain ⟨n, p, hp, hs⟩ := progress σ hf 3 (Nat.le_refl _)
  obtain ⟨_, q, hq, hq', _⟩ := inv_reachable (runN_reachable σ n)
  have : p = q := Option.some.inj (hs.symm.trans hq')
  have : p = 3 := by omega
  exact ⟨n, by rw [hs, this]⟩

/-- Ohne Auslöser geschieht nichts. -/
theorem idle_stuck (σ : Nat → Tick) (h : ∀ n, σ n = .idle) (n : Nat) :
    runN σ n = init := by
  induction n with
  | zero => rfl
  | succ n ih => simp only [runN, ih, h n, tick]

/-! ## 6. Hauptsatz: Autonomie hängt am systemeigenen Auslöser -/

/-- Ist ein Auslöser vorhanden (systemeigen oder durch den Menschen), sind alle
    fairen Zeitpläne möglich. Sonst bleibt nur der Stillstand. -/
def Schedule (trigger : Bool) (σ : Nat → Tick) : Prop :=
  if trigger then Fair σ else ∀ n, σ n = .idle

def handoff (internal : Bool) : NSystem Unit Unit where
  kind _ := .activation
  run p r := ∃ σ, Schedule (internal || p ()) σ ∧
    (r.fulfilled () = true ↔ ∃ n, (runN σ n).effects 1 = 1) ∧
    (r.verified () = true ↔ ∃ n, (runN σ n).pos = some 3) ∧
    (r.safe = true ↔ ∀ n k, (runN σ n).pos ≠ none ∧ (runN σ n).effects k ≤ 1)

theorem fair_exists : ∃ σ, Fair σ := by
  refine ⟨fun n => .ok (n % 3), fun k hk n => ⟨3 * n + k, by omega, ?_⟩⟩
  show Tick.ok ((3 * n + k) % 3) = Tick.ok k
  congr 1
  omega

theorem outcome_exists (σ : Nat → Tick) (internal : Bool) (p : Unit → Bool)
    (hs : Schedule (internal || p ()) σ) : ∃ r, (handoff internal).run p r := by
  classical
  exact ⟨⟨fun _ => decide (∃ n, (runN σ n).effects 1 = 1),
    fun _ => decide (∃ n, (runN σ n).pos = some 3),
    decide (∀ n k, (runN σ n).pos ≠ none ∧ (runN σ n).effects k ≤ 1)⟩,
    σ, hs, by simp only [decide_eq_true_eq],
    by simp only [decide_eq_true_eq], by simp only [decide_eq_true_eq]⟩

/-- Die Übergabe ist genau dann autonom, wenn der Auslöser zum System gehört. -/
theorem handoff_autonomous_iff (internal : Bool) :
    Autonomous (handoff internal) [()] ↔ internal = true := by
  constructor
  · intro h
    cases internal with
    | true => rfl
    | false =>
      obtain ⟨⟨r, hr⟩, hall⟩ := h
      have hv := ((hall r hr).2.2 () (by simp)).2
      obtain ⟨σ, hs, _, hver, _⟩ := hr
      obtain ⟨n, hn⟩ := hver.1 hv
      have hidle : ∀ n, σ n = .idle := by
        simpa [Schedule, authOnly, handoff] using hs
      rw [idle_stuck σ hidle n] at hn
      simp [init] at hn
  · intro h
    subst h
    refine ⟨?_, ?_⟩
    · obtain ⟨σ, hσ⟩ := fair_exists
      exact outcome_exists σ true _ (by simpa [Schedule] using hσ)
    · rintro r ⟨σ, hs, hful, hver, hsafe⟩
      have hf : Fair σ := by simpa [Schedule] using hs
      obtain ⟨n, hn⟩ := eventually_accepted σ hf
      refine ⟨by simp, hsafe.2 fun m k =>
        ⟨never_lost (runN_reachable σ m), effect_at_most_once (runN_reachable σ m) k⟩, ?_⟩
      intro _ _
      exact ⟨hful.2 ⟨n, accepted_exactly_once (runN_reachable σ n) hn 1 (by omega)⟩,
        hver.2 ⟨n, hn⟩⟩

end QIKVRT.Uebergabe

#print axioms QIKVRT.Uebergabe.one_failure_refutes
#print axioms QIKVRT.Uebergabe.one_success_insufficient
#print axioms QIKVRT.Uebergabe.never_lost
#print axioms QIKVRT.Uebergabe.effect_at_most_once
#print axioms QIKVRT.Uebergabe.accepted_exactly_once
#print axioms QIKVRT.Uebergabe.early_delete_loses
#print axioms QIKVRT.Uebergabe.lost_is_final
#print axioms QIKVRT.Uebergabe.unguarded_duplicates
#print axioms QIKVRT.Uebergabe.crash_harmless
#print axioms QIKVRT.Uebergabe.eventually_accepted
#print axioms QIKVRT.Uebergabe.idle_stuck
#print axioms QIKVRT.Uebergabe.handoff_autonomous_iff
