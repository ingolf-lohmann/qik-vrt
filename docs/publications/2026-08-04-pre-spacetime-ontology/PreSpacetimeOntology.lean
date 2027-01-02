/-
  Formalisierung der Erklärungsabhängigkeits-Ordnung aus
  „Prä-raumzeitliche Ontologie" (I. Lohmann, 2026-08-04).

  Geprüft wird die INTERNE Struktur der Ordnung „Vor der Raumzeit"
  (= Erklärungsvorrang, kein zeitliches Davor). Dies beweist Modellaussagen;
  es beweist NICHT die Ontologie über die Natur.
-/
namespace QIKVRT.PreSpacetimeOntology

inductive Level where
  | difference         -- Unterschied
  | information        -- Information
  | relationQuantity   -- Relation/Quantität
  | orderInvariance    -- Ordnung/Invarianz
  | directedEffect     -- gerichtete Wirksamkeit
  | causalOrderMeasure -- Kausalordnung + Trennung + Maß
  | spacetimeModel     -- Raumzeitmodell
deriving DecidableEq, Repr

open Level

def rank : Level → Nat
  | difference => 0
  | information => 1
  | relationQuantity => 2
  | orderInvariance => 3
  | directedEffect => 4
  | causalOrderMeasure => 5
  | spacetimeModel => 6

/-- „a ist erklärungs-vorrangig vor b". -/
def prior (a b : Level) : Prop := rank a < rank b

instance : DecidableRel prior := fun a b => inferInstanceAs (Decidable (rank a < rank b))

/-- Keine Stufe erklärt sich selbst — keine zirkuläre Erklärung. -/
theorem prior_irrefl (a : Level) : ¬ prior a a := Nat.lt_irrefl (rank a)

/-- Erklärungsvorrang ist transitiv. -/
theorem prior_trans {a b c : Level} : prior a b → prior b c → prior a c :=
  fun h1 h2 => Nat.lt_trans h1 h2

/-- Der Unterschied ist das eindeutige Minimum: vorrangig vor jeder anderen Stufe. -/
theorem difference_is_minimum (x : Level) (h : x ≠ difference) : prior difference x := by
  cases x
  · exact absurd rfl h
  all_goals decide

/-- Das Raumzeitmodell ist das eindeutige Maximum: jede andere Stufe ist ihm vorrangig. -/
theorem spacetime_is_maximum (x : Level) (h : x ≠ spacetimeModel) : prior x spacetimeModel := by
  cases x
  all_goals first | exact absurd rfl h | decide

/-- Die vollständige Kette des Dokuments gilt Schritt für Schritt. -/
theorem dependency_chain :
    prior difference information ∧ prior information relationQuantity ∧
    prior relationQuantity orderInvariance ∧ prior orderInvariance directedEffect ∧
    prior directedEffect causalOrderMeasure ∧ prior causalOrderMeasure spacetimeModel := by
  decide

/-- Die Ordnung ist linear (total): je zwei Stufen sind vergleichbar. -/
theorem prior_total (a b : Level) : a = b ∨ prior a b ∨ prior b a := by
  cases a <;> cases b <;> decide

end QIKVRT.PreSpacetimeOntology
