<!--
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright (c) 2026 Ingolf Lohmann.
-->
# QKC1 in Hardware, V1: ein vollständiger Durchstich

Auftrag von Ingolf Lohmann, 25.12.2026: den Codec aus `docs/QIKVRT_CODEC_V1.md` in Hardware gießen, in Verilog und VHDL, mit FPGA-Layout, bewiesen durch den Lean-Kern. Die Docker-Images sollen sich daran angleichen.

## Eine Spezifikation, sechs Ausprägungen, ein Ergebnis

`tools/qikvrt_codec.py` ist die ausführbare Spezifikation. Jede andere Ausprägung muss Byte für Byte dasselbe erzeugen.

| Ausprägung | Datei | Prüfung | Ergebnis am 25.12.2026 |
|---|---|---|---|
| Python (Spezifikation) | `tools/qikvrt_codec.py` | `tests/test_qikvrt_codec.py` | Referenz |
| ANSI C (C90), x86-64 | `src/qkc.c` | `tests/test_qikvrt_codec_c.py`, Kreuztest auf Zufallsströmen | bitgleich |
| ANSI C, Motorola 68000 (32 Bit, big-endian) | dieselbe Quelle | `Mc68000` unter `qemu-m68k` | bitgleich, decodiert wechselseitig |
| Verilog-2005 | `rtl/qkc/qkc_datapath.v`, `qkc_encoder.v` | `VerilogEncoder`, Icarus Verilog 12 | bitgleich (Ordnung 1 bis 6, Text, Zufall, Ereignisprotokoll bis 6 KB) |
| VHDL-2008 | `rtl/qkc/vhdl/*.vhd` | `VhdlEncoder`, GHDL | bitgleich (Ordnung 2, 4, 6) |
| Lean 4 | `formalization/qkc/QKCCoder.lean` | `LeanCoderProofs`, Lean 4.19.0 | 7 Sätze bewiesen |

`make qkc-test` prüft Python und C, `make qkc-hw-test` prüft Verilog, VHDL, Lean und den 68000. Ein Test wird übersprungen, wenn sein Werkzeug fehlt.

## Was bewiesen ist und was getestet

Bewiesen in Lean 4, nur mit dem Lean-Kern und seinen drei Standard-Axiomen (`propext`, `Quot.sound`, `Classical.choice`), ohne `sorry`:

1. `mul16_exact`: Die Multiplikation, so wie C-Kern und Schaltung sie rechnen, ergibt genau ⌊r·p/65536⌋.
2. `mul16_partials_32bit`: Kein Teilprodukt wird breiter als 32 Bit.
3. `split_inside`: Für jede Wahrscheinlichkeit zwischen 1 und 65.535 liegt der Teilungspunkt im Intervall, und beide Hälften bleiben nicht leer. Kein Symbol kann verloren gehen.
4. `step_nested`: Das Folgeintervall ist ein nicht leerer Teil des alten.
5. `decode_recovers`: Der Decoder gewinnt jedes Bit mit seinem einzigen Vergleich eindeutig zurück.
6. `shift_keeps_order`: Das Ausgeben des gemeinsamen obersten Bytes erhält ein geordnetes 32-Bit-Intervall.
7. `clamp16_admissible`: Das Modell liefert dem Codierer immer eine zulässige Wahrscheinlichkeit.

Die Sätze 1 bis 7 decken den Codierer ab, also den Teil, an dem die Verlustfreiheit hängt. Das Modell (Context-Tree Weighting) entscheidet nur, wie gut komprimiert wird, nicht ob verlustfrei. Dass die Schaltungen dieselben Formeln rechnen, ist durch bitgleiche Simulation **getestet**, nicht formal bewiesen. Eine formale Äquivalenz zwischen RTL und Lean ist ein eigener Schritt.

## Maschinencode je Zielarchitektur

Der C-Kern wird für jede Zielmaschine in deren Maschinencode übersetzt (`make qkc-targets`, `tests/test_qikvrt_codec_targets.py`). Jede Fassung erzeugt dieselben Bytes wie die Spezifikation und decodiert deren Ausgabe verlustfrei. Geprüft wurde das am 25.12.2026 unter `qemu-user`, x86-64 nativ. Beleg: `evidence/qkc/target_machine_code_20261225.json`.

| Zielmaschine | Wortbreite, Byte-Reihenfolge | Maschinencode des Kerns |
|---|---|---|
| x86-64 (Intel, AMD) | 64 Bit, little-endian | 5.124 B |
| ARM64 (AArch64) | 64 Bit, little-endian | 4.852 B |
| ARM32 (ARMv7, hard float) | 32 Bit, little-endian | 3.208 B |
| RISC-V 64 | 64 Bit, little-endian | 4.168 B |
| PowerPC 32 | 32 Bit, big-endian | 6.044 B |
| IBM s390x | 64 Bit, big-endian | 5.456 B |
| Motorola 68000 | 32 Bit, big-endian | 4.106 B |

## FPGA: Synthese und Layout

Ziel: Lattice ECP5-85F, Gehäuse CABGA381, offene Werkzeugkette (Yosys, nextpnr-ecp5). Hülle: `rtl/qkc/qkc_datapath_fpga.v` mit seriellem Ein- und Ausgang. Pinbelegung: `rtl/qkc/qkc_datapath_fpga.lpf`.

| Größe | Wert (Ordnung 4) |
|---|---|
| Logikzellen (TRELLIS_COMB) | 51.801 von 83.640 (61 %) |
| LUT4 nach Synthese | 34.117 |
| Hardware-Multiplizierer | 4 von 156 |
| Flipflops | 946 |
| Verdrahtete Verbindungen | 159.393 |
| Taktfrequenz nach Verdrahtung | 2,94 MHz (Ziel 25 MHz verfehlt) |

Das Layout ist vollständig platziert und verdrahtet; der Beleg steht in `evidence/qkc/fpga_ecp5_layout_20261225.json`, mit der Prüfsumme der Konfiguration. Die Parallelstufe passt in einen ECP5-85F und ist funktional richtig. Sie ist aber zu langsam, weil fünf Teiler mit 34 Bit und die Mischkette über fünf Knoten in einem einzigen Takt liegen. Die nächste Stufe der Architektur:

- Die Teiler der KT-Schätzer entfallen. Die Wahrscheinlichkeit wird als Zustand gehalten oder aus einer Reziproktabelle gelesen, wie bei Hardware-Codierern üblich.
- Die Mischkette wird in Pipeline-Stufen geteilt.
- Der Kontextspeicher wird je Ordnung eine eigene Speicherbank, damit alle Knoten in einem Takt gelesen werden. Heute sucht der Encoder sie nacheinander.

## Docker

`runtime/qkc/Dockerfile` ist ein eigenes, neues Image. Die historischen Deployment-Originale bleiben unangetastet: `deploy/universal-terminal/Dockerfile` ist ein wiederhergestelltes Original mit festgeschriebener Prüfsumme (`evidence/self_host/SOURCE_RECOVERY_*`).

- **Bau-Stufe:** Sie übersetzt den C-Kern nativ zu `qkc` und `libqkc.so` und für den Motorola 68000 statisch. Jedes Programm entsteht unter `-std=c90 -pedantic-errors -Werror`, und der Bau prüft eine verlustfreie Rundreise.
- **Laufzeit-Image:** Es enthält `tools/qikvrt_codec.py`, das den C-Kern automatisch verwendet. Beim Bau prüft es zusätzlich, dass der 68000-Build unter `qemu-m68k` dieselben Bytes erzeugt wie der native.

In dieser Sitzung lief kein Docker-Dienst. Die Befehle sind mit denselben Compilern einzeln geprüft, das Image selbst ist noch nicht gebaut.

## Rechte

Copyright 2026 Ingolf Lohmann. Code, RTL und Beweise stehen unter PolyForm-Noncommercial-1.0.0, dieses Dokument unter CC-BY-NC-ND-4.0. Kommerzielle Nutzung ist ohne gesonderte schriftliche Vereinbarung nicht lizenziert. Der Rechteinhaber beabsichtigt eine Patentanmeldung (OWNER_ASSERTED, 25.12.2026). Context-Tree Weighting, Krichevsky-Trofimov-Schätzer und arithmetische Codierung sind veröffentlichter Stand der Technik.
