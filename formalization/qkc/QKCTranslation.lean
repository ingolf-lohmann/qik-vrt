/-
SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
Commercial use is not licensed without a separate written agreement from the rights holder.

When can machine code of platform A be translated to platform B without loss
and without error? Lean 4 core only.

Setting, kept abstract so that it holds for every pair of platforms:
  Spec            what a program is meant to do (its specification)
  CodeA, CodeB    machine code of platform A and of platform B
  compileA        how a specification becomes A code
  compileB, semB  how it becomes B code, and what B code does on B
  want s          the behaviour s must show on B
  compileB_ok     B can realise every specification: semB (compileB s) = want s

Result 1 (exact condition): a translator T : CodeA -> CodeB that is correct
for every program exists if and only if the A code determines the wanted
behaviour, i.e. two specifications with the same A code never need different
behaviour on B. Nothing else is needed, and nothing less suffices.

Result 2 (the QIK-VRT construction): if A code carries its specification
through a lossless codec (decode (encode s) = some s), the condition holds,
and the translator is explicit and computable: T = compileB after decode.
It is correct for every program, and the round trip A -> B -> A loses nothing.
-/

namespace QKC.Translation

variable {Spec CodeA CodeB Beh : Type}

/-- T translates correctly: for every program, the B code it produces shows
the wanted behaviour. -/
def Correct (compileA : Spec → CodeA) (semB : CodeB → Beh) (want : Spec → Beh)
    (T : CodeA → CodeB) : Prop :=
  ∀ s, semB (T (compileA s)) = want s

/-- The A code determines the wanted behaviour (no information that B needs
is lost in A code). -/
def Determines (compileA : Spec → CodeA) (want : Spec → Beh) : Prop :=
  ∀ s₁ s₂, compileA s₁ = compileA s₂ → want s₁ = want s₂

/-- Necessity: if a correct translator exists, the A code determines the
behaviour. Otherwise two programs with identical A code would need different
B behaviour, and one function of the A code cannot give both. -/
theorem necessary (compileA : Spec → CodeA) (semB : CodeB → Beh) (want : Spec → Beh)
    (T : CodeA → CodeB) (h : Correct compileA semB want T) : Determines compileA want := by
  intro s₁ s₂ heq
  rw [← h s₁, ← h s₂, heq]

/-- Sufficiency: if the A code determines the behaviour and B can realise
every specification, a correct translator exists. -/
theorem sufficient [Inhabited CodeB] (compileA : Spec → CodeA) (compileB : Spec → CodeB)
    (semB : CodeB → Beh) (want : Spec → Beh) (compileB_ok : ∀ s, semB (compileB s) = want s)
    (hdet : Determines compileA want) : ∃ T, Correct compileA semB want T := by
  classical
  refine ⟨fun a => if h : ∃ s, compileA s = a then compileB (Classical.choose h) else default, ?_⟩
  intro s
  have hs : ∃ s', compileA s' = compileA s := ⟨s, rfl⟩
  simp only [dif_pos hs]
  rw [compileB_ok]
  exact hdet _ _ (Classical.choose_spec hs)

/-- Result 1: exact characterisation. -/
theorem translatable_iff [Inhabited CodeB] (compileA : Spec → CodeA) (compileB : Spec → CodeB)
    (semB : CodeB → Beh) (want : Spec → Beh) (compileB_ok : ∀ s, semB (compileB s) = want s) :
    (∃ T, Correct compileA semB want T) ↔ Determines compileA want :=
  ⟨fun ⟨T, h⟩ => necessary compileA semB want T h,
   sufficient compileA compileB semB want compileB_ok⟩

/-- The limit, stated exactly: if two specifications share their A code but
need different behaviour on B, no translator whatsoever is correct. -/
theorem impossible_when_information_is_lost (compileA : Spec → CodeA) (semB : CodeB → Beh)
    (want : Spec → Beh) (s₁ s₂ : Spec) (same : compileA s₁ = compileA s₂)
    (differ : want s₁ ≠ want s₂) : ∀ T, ¬ Correct compileA semB want T :=
  fun T h => differ (necessary compileA semB want T h s₁ s₂ same)

/-! ## Result 2: spec-carrying code through a lossless codec -/

/-- A lossless codec for specifications. -/
structure Codec (Spec Bytes : Type) where
  encode : Spec → Bytes
  decode : Bytes → Option Spec
  lossless : ∀ s, decode (encode s) = some s

/-- A code as QIK-VRT ships it: the machine code together with its
losslessly encoded specification. -/
def carry {Bytes : Type} (c : Codec Spec Bytes) (compileA : Spec → CodeA) (s : Spec) :
    CodeA × Bytes :=
  (compileA s, c.encode s)

/-- The explicit translator: decode the carried specification and compile it
for B. Computable whenever decode and compileB are. -/
def translate {Bytes : Type} [Inhabited CodeB] (c : Codec Spec Bytes) (compileB : Spec → CodeB)
    (a : CodeA × Bytes) : CodeB :=
  match c.decode a.2 with
  | some s => compileB s
  | none => default

/-- Carrying the specification losslessly makes the A code determine every
behaviour: the condition of Result 1 always holds. -/
theorem carried_determines {Bytes : Type} (c : Codec Spec Bytes) (compileA : Spec → CodeA)
    (want : Spec → Beh) : Determines (carry c compileA) want := by
  intro s₁ s₂ heq
  have h2 : c.encode s₁ = c.encode s₂ := congrArg Prod.snd heq
  have : some s₁ = some s₂ := by rw [← c.lossless s₁, ← c.lossless s₂, h2]
  cases this
  rfl

/-- Result 2: the explicit translator is correct for every program. -/
theorem translate_correct {Bytes : Type} [Inhabited CodeB] (c : Codec Spec Bytes)
    (compileA : Spec → CodeA) (compileB : Spec → CodeB) (semB : CodeB → Beh) (want : Spec → Beh)
    (compileB_ok : ∀ s, semB (compileB s) = want s) :
    Correct (carry c compileA) semB want (translate c compileB) := by
  intro s
  simp [translate, carry, c.lossless, compileB_ok]

/-- Nothing is lost on the way A -> B -> A: the specification that arrives back
on A is the one that left, so the round trip is the identity. -/
theorem roundtrip_lossless {Bytes : Type} (c : Codec Spec Bytes) (compileA : Spec → CodeA)
    (compileB : Spec → CodeB) (s : Spec) :
    (carry c compileB s).2 = (carry c compileA s).2 ∧
      c.decode (carry c compileB s).2 = some s := by
  exact ⟨rfl, c.lossless s⟩

end QKC.Translation
