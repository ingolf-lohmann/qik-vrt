# Native Lean-Kernelprüfung zu #766, #768, #769 und #771

Ausgeführt am 24.12.2026 in einer Claude-Sitzung (Mirror-Knoten), nicht im GitHub-Runner.
Lean 4.19.0 (`6caaee842e94`), Mathlib v4.19.0 (`c44e0c8ee63ca166450922a373c7409c5d26b00b`), fertige Mathlib-Oleans aus dem offiziellen Cache.
Alle Originalquellen stimmen byteweise mit den in den Issues genannten SHA-256 überein und liegen unverändert in `original/`.

| Issue | Original | Ergebnis |
|---|---|---|
| #768 `MetatransistorInvariant` | kompiliert unverändert | 16/16 Theoreme; 14 ohne Axiom, 2 nur `propext` |
| #769 `SeedArchitecture` (Commit `29d7a712`, Tree `fb08f810`) | kompiliert unverändert | 30/30 Axiomlisten gleich der Claim-Matrix (17 ohne, 10 `propext`, 3 `propext`+`Quot.sound`); 4/4 Negativkontrollen abgewiesen |
| #771 `MetaTransistorLowerBounds` | **kompiliert nicht**: 4 Fehler (Zeilen 184, 323, 376, 540) | Nachfolger: 59/59 Theoreme, nur zugelassene Axiome |
| #766 `TransfiniteEmergence` | **kompiliert nicht**: 1 Fehler (Zeile 54) | Nachfolger: 20/20 Theoreme, nur zugelassene Axiome |
| #766 `RecursiveEmergence` | **kompiliert nicht**: nutzt neuere Mathlib-Namen (`ZFSet.card`, `notMem_empty`) | Nachfolger: 20/20 Theoreme, nur zugelassene Axiome |
| #766 `TransfiniteEmergenceMathlib` | nicht prüfbar: `Mathlib.SetTheory.ZFC.VonNeumann` fehlt in v4.19.0 | offen; braucht laut Auftrag einen neueren zugelassenen Mathlib-Stand |

Zugelassen sind nur `propext`, `Classical.choice` und `Quot.sound`. Kein `sorry`, kein neues Axiom.

## Was die Nachfolger ändern

- `MetaTransistorLowerBounds`: vier Beweisschritte. Alle Aussagen sind unverändert. Ein privates Hilfslemma mit variablen Größen verhindert, dass der Beweiser `2^544` ausrechnet.
- `TransfiniteEmergence`: `zero_le` wird zu `Ordinal.zero_le`. Aussagen unverändert.
- `RecursiveEmergence`: `ZFSet.card` gibt es in v4.19.0 nicht. An seine Stelle tritt `card x := TransfiniteEmergence.size x`, also die Mächtigkeit der Elementmenge in `Cardinal.{1}`.
  Das ist eine angepasste, inhaltlich entsprechende Formulierung und **nicht** dieselbe Aussage über `ZFSet.card`. Drei Hilfslemmata kommen hinzu.

Ein PASS der Nachfolger überträgt sich nicht auf die Originale.

## Wiederholen

`sh verify.sh <mathlib4-Checkout v4.19.0 mit Cache>` prüft Hashes, alle Module, die Axiomlisten von 16, 59 und 40 Theoremen und eine falsche Aussage, die abgewiesen werden muss.
#769 prüft weiterhin das vorhandene Tor in `.github/workflows/qikvrt_manuscript_proof.yml`.

## Grenzen

Geprüft sind mathematische Aussagen über die formalen Modelle. Nicht belegt sind das Refinement zu C90, VHDL oder Hardware, eine physikalische Aussage oder eine Wirkung im Betrieb.
Die Prüfung lief an einem Ort; eine organisatorisch unabhängige Wiederholung fehlt. `EFFECT_ACK_DONE=false`.
