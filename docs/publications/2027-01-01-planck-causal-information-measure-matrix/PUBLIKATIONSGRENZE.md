# Publikationsgrenze der Beweiskette `PCI_T01` bis `PCI_T24`

Geschrieben am 1. Januar 2027 am Stand von main `11ec28a7938295024f88daa59e21db77dc0fefde`. Thesen und Auftrag: Ingolf Lohmann (#1082). Dieses Blatt sagt, was eine Veröffentlichung aus der Kette behaupten darf und was nicht. Es trennt drei Ebenen. Nichts wandert ohne eigenen Nachweis von einer Ebene in die nächste.

## 1. Mathematisch bewiesen

Geprüft hat der Lean-Kernel (Lean 4.19.0). Jeder Satz gilt unter seinen Voraussetzungen und sagt nichts darüber, ob ein konkretes System sie erfüllt.

| Sätze | Inhalt | Wesentliche Voraussetzung | Ort |
| --- | --- | --- | --- |
| `PCI_T01` bis `PCI_T04` | halbe Löschgrenze, Bekenstein-Sättigung, größenunabhängige Leistung, zwei Takte | die jeweils angenommenen Gleichungen; reine Rechnung | Kernpaket vom 21.12.2026 |
| `PCI_T05` bis `PCI_T07` | Information setzt Unterschied voraus, Unterschied ist lesbar, Löschen entfernt Information | keine weitere | Kernpaket |
| `PCI_T08`, `PCI_T09` | Trennung durch eine Familie von Auswertungen; Kern der gemeinsamen Auswertung | die Familie ist gegeben | Kernpaket, Nachfolgemodule |
| `PCI_T10` | Erfassungsvollständigkeit ⟺ Kerninklusion | keine weitere | Kernpaket, Nachfolgemodul |
| `PCI_T20` bis `PCI_T24` | Mit der gebundenen Evidenz als Teil des Datensatzes erfasst er die Wirkung genau dann, wenn die Bindung auf den Fasern des Grunddatensatzes exakt ist; ein injektiver Digest der Wirkung genügt immer | die Evidenz ist Bestandteil des Datensatzes | `docs/publications/2027-01-01-planck-causal-information-binding/` |
| `PCI_T13`, `PCI_T14` | Indikatoren in L²; ker G ⊆ ker Ω ⟺ Ω = ΦᵀKΦ | Ω antisymmetrisch | dieses Verzeichnis |
| `PCI_T15`, `PCI_T16` | ker G = ker Ω ⟺ K auf im Φ nicht ausgeartet; dann Rang von Φ gerade | Ω antisymmetrisch | dieses Verzeichnis |
| `PCI_T17` | Quotient nach gleicher Auswertung, induzierte Abbildung injektiv | lineare Auswertungen | dieses Verzeichnis |
| `PCI_T18` | Erhaltungsinvariante offener Verpflichtungen | jeder Schritt erfüllt die drei Übergangsregeln | dieses Verzeichnis |
| `PCI_T19` | Fortschritt | Beständigkeit und schwache Fairness | dieses Verzeichnis |

Bewiesene Gegenmodelle, die Grenzen markieren: `PCI_T11` (Erhaltung einer Größe erfasst eine andere nicht), `PCI_T12` (vollständige Mediation erzwingt keine Erfassungsvollständigkeit), `PCI_T14b`, `PCI_T15b`, `PCI_T16b` (die Symmetrieannahmen an Ω sind nötig), `PCI_T19a` (Erhaltungsregeln allein geben keinen Fortschritt).

Axiome: Im Kernpaket ohne Bibliothek kommen 6 von 12 Sätzen ohne Axiome aus, die übrigen nutzen höchstens `propext`, `Classical.choice`, `Quot.sound`. Von den sieben Sätzen zu `PCI_T20` bis `PCI_T24` kommen vier ohne Axiome aus, drei nutzen `propext`. Die Sätze gegen Mathlib nutzen genau diese drei; `PCI_T19a` keines.

## 2. Technisch belegt

Beobachtungen am laufenden Repository. Sie sind endlich und keine Sätze.

- Der Executor lässt seit #1077 und #1079 jeden Zustand nur als Nachfolger des gespeicherten Vorgängers zu. Beobachtet: Die seither geschriebenen Zustände wurden zugelassen, das EMP-Ledger führt keine Verletzung.
- Die Versuche des Eintrags `C1` sind in den Belegen paarweise unterscheidbar und gehören zu tatsächlichen Läufen (#1082, Beleg 8275102589).
- Übernommene Kandidaten liest der Kern auf main nach (`CAND:`-Verpflichtungen).

Keine dieser Beobachtungen zeigt, dass das System die Voraussetzungen von `PCI_T10`, `PCI_T18`, `PCI_T19` oder `PCI_T20` erfüllt: Erfassungsvollständigkeit, die Übergangsregeln in jedem Schritt, Fairness, eine auf den Fasern exakte Bindung der Quittungen. Das Letzte ist eine Eigenschaft der Implementierung und je Wirkungsart zu zeigen.

## 3. Physikalische Deutung

Nicht bewiesen und hier nicht behauptet.

- Im Kernpaket als `OPEN` geführt: PCI-03, PCI-04, PCI-07, PCI-10, PCI-14 (Kausaldiamant mit Planck-Radius als kleinster Träger, die daraus folgenden Zahlen, die Löschgrenze in der Natur, das Planck-Tick-Gesetz, die Entstehung der Raumzeit).
- Als `INTERPRETATIVE` geführt: PCI-15, PCI-16.
- Als `SOURCE_BOUND` geführt: PCI-11 bis PCI-13. Sie hängen an den dort genannten externen Quellen und sind hier nicht neu geprüft.
- Ob das Ω eines physikalischen Modells antisymmetrisch ist und ob ein Modell `ker G = ker Ω` erfüllt, ist offen. Der gerade Rang aus `PCI_T16` ist deshalb ein Kriterium nur unter dieser Annahme.

## 4. Was ausdrücklich nicht folgt

- Aus vollständiger Mediation folgt keine Erfassungsvollständigkeit (`PCI_T12`). Sie folgt erst mit einer exakten Bindung der Evidenz (`PCI_T20`), und dass das laufende System so bindet, ist nicht bewiesen. `ker F_kausal = ker Ω` ist nicht bewiesen; die Matrixfassung (`PCI_T14` bis `PCI_T16`) und die Sätze über Datensätze sind nicht formal verbunden.
- Aus der Erhaltung einer Größe folgt nicht die Erfassung einer anderen (`PCI_T11`).
- Aus den Erhaltungsregeln folgt kein Fortschritt (`PCI_T19a`).
- `PCI_T17` bis `PCI_T19` sind eine Rekonstruktion von Punkt 7 aus #1082 mit neuen Beweisen. Dass sie die ursprünglichen Gespräche trifft, ist nicht geprüft.

## 5. Nachprüfen

Kernpaket: `verify_package.py`, `verify_separation.py`, `verify_capture.py` in `docs/publications/2026-12-21-planck-causal-information/`, Prüflauf `qikvrt_planck_causal_information_lean.yml`. Bindung: `verify_binding.py` in `docs/publications/2027-01-01-planck-causal-information-binding/`. Dieses Verzeichnis: `README.md` und `POINT7.md`, Prüflauf `qikvrt_planck_causal_information_mathlib.yml`. Behauptungen und Nichtbehauptungen im Einzelnen stehen in den sechs Dateien `CLAIM_MATRIX*.json`.
