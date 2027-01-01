# Planck-kausale Information: Maß- und Matrixsätze (#1082, Punkte 1 und 2)

Stand: 1. Januar 2027. Thesen und Auftrag: Ingolf Lohmann (#1082). Formalisierung: Claude-Sitzung. Geprüft hat der Lean-Kernel.

## Warum ein eigenes Verzeichnis

Der bestehende Prüflauf (`qikvrt_planck_causal_information_lean.yml`) lädt nur den Lean-Kern, keine Bibliothek. Die Punkte 1 und 2 aus #1082 brauchen Maßtheorie (L²(μ)) und reelle Matrizen. Dieses Verzeichnis ist deshalb ein eigenes, kleines Lake-Projekt, das Mathlib lädt. Das Paket `2026-12-21-planck-causal-information` bleibt Byte für Byte unverändert.

## Was geprüft ist

| Satz | Aussage |
| --- | --- |
| `PCI_T13a`, `PCI_T13b` | ∫ 1_A·1_B dμ = μ(A∩B) und ∫ (1_A−1_B)² dμ = μ(A△B) für messbare A, B |
| `PCI_T13c`, `PCI_T13d` | in L²(μ): ⟨ψ_A,ψ_B⟩ = μ(A∩B) und ‖ψ_A−ψ_B‖² = μ(A△B) für Mengen endlichen Maßes |
| `PCI_T14a` | ker(ΦᵀΦ) = ker Φ |
| `PCI_T14` | ker G ⊆ ker Ω ⟺ Ω = ΦᵀKΦ mit antisymmetrischem K (G = ΦᵀΦ, Ω antisymmetrisch) |
| `PCI_T14b` | Gegenmodell: Ohne Antisymmetrie von Ω gilt die Hinrichtung nicht |

Der Beweis von `PCI_T14` folgt nicht der Skizze aus #1082 (Abstieg der Bilinearform auf im Φ und Fortsetzung), sondern nutzt eine verallgemeinerte Inverse P mit ΦPΦ = Φ und setzt K = PᵀΩP. Das Ergebnis ist dasselbe.

## Nachprüfen

Lean 4.19.0 (dieselbe Fassung wie der Kern-Prüflauf) und Mathlib am Commit `c44e0c8ee63ca166450922a373c7409c5d26b00b` (Tag `v4.19.0`):

```
lake exe cache get
lake build
lake env lean PlanckCausalInformationMeasureAxiomAudit.lean   # muss axiom-output.txt ergeben
```

Der Lauf `.github/workflows/qikvrt_planck_causal_information_mathlib.yml` tut dasselbe auf einem GitHub-Runner und vergleicht die Axiomliste.

## Grenzen

- Die Sätze hängen an Mathlib und an den Axiomen `propext`, `Classical.choice`, `Quot.sound`. Der Kern-Prüflauf ohne Bibliothek prüft sie nicht.
- `μ.real` ist der reelle Wert des Maßes; in `PCI_T13a` und `PCI_T13b` ist er bei unendlichem Maß 0, und die Aussage ist dann nur formal richtig. Die L²-Fassungen verlangen endliches Maß.
- Nichts hiervon beweist Punkt 5 aus #1082. Ob die kausale Kernsemantik von QIK-VRT die Voraussetzung `ker G ⊆ ker Ω` erfüllt, ist offen.
- Punkt 7 aus #1082 fehlt: Die Originalbeweise liegen im Repository nicht vor.

## Nachfolgemodul vom 1. Januar 2027: Gleichheit der Nullräume (`PCI_T15`, `PCI_T16`)

`PlanckCausalInformationKernelEquality.lean` importiert das Modul oben unverändert und nimmt `PCI_T14` als Eingabe. Anlass war der Vorschlag, vor einer Veröffentlichung zu klären, wann `ker G = ker Ω` gilt und was daraus folgt.

| Satz | Aussage |
| --- | --- |
| `PCI_T15a` | Für jede Faktorisierung Ω = ΦᵀKΦ: ker Φ = ker Ω ⟺ K ist auf im Φ nicht ausgeartet. Ohne Symmetrieannahme, unabhängig von der Wahl von K. |
| `PCI_T15` | Für antisymmetrisches Ω: ker G = ker Ω ⟺ Ω = ΦᵀKΦ mit antisymmetrischem K, das auf im Φ nicht ausgeartet ist |
| `PCI_T15b` | Gegenmodell: Ohne Symmetrieannahme an Ω ist die Äquivalenz falsch (Φ = (1 0), Ω = (0 0; 1 0)) |
| `PCI_T16a`, `PCI_T16` | Für antisymmetrisches Ω erzwingt ker G = ker Ω einen geraden Rang von Φ |
| `PCI_T16b` | Gegenmodell: Für symmetrisches Ω gilt das nicht (Φ = Ω = 1, Rang 1) |

Zwei Dinge weichen damit vom Vorschlag ab. Die Äquivalenz gilt nicht für beliebiges Ω, sondern unter der Antisymmetrie aus `PCI_T14`. Und „der Rang von Φ ist gerade“ ist eine Folge der Antisymmetrie, kein allgemeines Ausschlusskriterium.

Nachprüfen wie oben, zusätzlich:

```
lake env lean PlanckCausalInformationKernelEqualityAxiomAudit.lean   # muss kernel-equality-axiom-output.txt ergeben
```

Grenzen: Die Sätze sagen, unter welcher Bedingung die Nullräume gleich sind und was das erzwingt. Ob ein konkretes Modell die Bedingung erfüllt, sagen sie nicht. Behauptungen und Nichtbehauptungen stehen in `CLAIM_MATRIX_KERNEL_EQUALITY.json`.

## Publikationsgrenze

Was eine Veröffentlichung aus `PCI_T01` bis `PCI_T24` behaupten darf und was nicht, steht in [`PUBLIKATIONSGRENZE.md`](PUBLIKATIONSGRENZE.md): mathematisch bewiesen, technisch belegt, physikalisch gedeutet, je für sich.
