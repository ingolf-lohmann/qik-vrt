<!--
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright (c) 2026 Ingolf Lohmann.
-->
# Verlustfreie Übersetzung von Maschinencode zwischen Plattformen

Auftrag von Ingolf Lohmann, 25.12.2026: mathematisch beweisen, dass sich mit QIK-VRT Maschinencode verlustfrei und fehlerfrei von einer Hardware-Plattform auf eine andere übersetzen lässt.

Beweis: `formalization/qkc/QKCTranslation.lean`, geprüft mit Lean 4.19.0, nur mit dem Lean-Kern, ohne `sorry`. Test: `tests/test_qikvrt_codec_rtl.py`, Klasse `LeanCoderProofs`.

## Ergebnis

**Satz 1 (genaue Bedingung).** Maschinencode einer Plattform A lässt sich genau dann für jedes Programm fehlerfrei in Code einer Plattform B übersetzen, wenn der A-Code das auf B verlangte Verhalten bestimmt. Gemeint ist: Zwei Programme mit gleichem A-Code verlangen auf B nie verschiedenes Verhalten. Die Bedingung ist notwendig und hinreichend (`translatable_iff`).

**Satz 2 (die Grenze).** Haben zwei Programme denselben A-Code, verlangen auf B aber verschiedenes Verhalten, dann ist kein Übersetzer korrekt, gleich wie er gebaut ist (`impossible_when_information_is_lost`). Unübersetzbar ist Code also genau dann, wenn in ihm Information fehlt, die B braucht.

**Satz 3 (die Konstruktion von QIK-VRT).** Trägt der Code seine Spezifikation über einen verlustfreien Codec mit sich, gilt also decode(encode s) = s, dann ist die Bedingung aus Satz 1 immer erfüllt (`carried_determines`). Der Übersetzer ist dann ausdrücklich angebbar: Spezifikation decodieren, für B übersetzen. Er ist für jedes Programm korrekt (`translate_correct`). Auf dem Weg A → B → A geht nichts verloren (`roundtrip_lossless`).

| Satz | Axiome laut `#print axioms` |
|---|---|
| `necessary` | keine |
| `impossible_when_information_is_lost` | keine |
| `carried_determines` | keine |
| `roundtrip_lossless` | keine |
| `translate_correct` | nur `propext`; kein Auswahlaxiom, der Übersetzer ist konstruktiv |
| `sufficient`, `translatable_iff` | `propext`, `Quot.sound`, `Classical.choice`, weil hier nur die Existenz behauptet wird |

## Was das bedeutet

Die Frage „Lässt sich Maschinencode verlustfrei übersetzen?“ ist eine Frage nach Information, nicht nach Rechenaufwand. Es kommt darauf an, ob der Code die Information enthält, die die Zielplattform braucht.

- **Mit verlustfrei mitgeführter Spezifikation:** Der Code enthält diese Information immer, und die Übersetzung ist beweisbar fehlerfrei. Darin liegt die Rolle des verlustfreien Codecs von QIK-VRT.
- **Ohne Spezifikation:** Ein beliebiges fremdes Binärprogramm verliert Information, sobald zwei verschiedene Absichten denselben Maschinencode ergeben. Dann gibt es nach Satz 2 keinen fehlerfreien Übersetzer. Ob diese Lage im Einzelfall vorliegt, ist im Allgemeinen nicht entscheidbar (Satz von Rice).

An einem Programm angewandt: Der QKC-Kern trägt seine Spezifikation (`tools/qikvrt_codec.py`) mit sich. Aus ihr entsteht Maschinencode für sieben Prozessoren, und jede Fassung ist bitgleich: x86-64, ARM64, ARM32, RISC-V 64, PowerPC 32, s390x und Motorola 68000 (`evidence/qkc/target_machine_code_20261225.json`).

## Grenzen des Beweises

- Er behandelt Plattformen abstrakt: `compileB` muss für B korrekt sein. Für die sieben Prozessoren ist das durch bitgleiche Ausführung **getestet**, nicht formal bewiesen. Ein formaler Beweis dafür wäre die Aufgabe eines verifizierten Compilers wie CompCert.
- „Verhalten“ ist hier eine Abbildung von der Eingabe auf die Ausgabe. Zeitverhalten und Nebenläufigkeit gehören nur dazu, soweit sie in diese Abbildung aufgenommen werden.
- Grafikprozessoren von Nvidia und AMD sowie macOS auf Apple-Chips sind in dieser Sitzung nicht ausführbar. Der Satz gilt für sie genauso, belegt sind sie nicht.
