<!--
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright (c) 2027 Ingolf Lohmann.
-->

# Serialisierung kausaler Information

## Status

`ARTICLE_STATUS = OWNER_STATEMENT_WITH_LAYERED_EVIDENCE`
`CLAIM_BOUNDARY = UNIVERSALITY_ASSERTED · SOFTWARE_IMPLEMENTED_AND_TESTED · HARDWARE_EQUIVALENCE_NOT_INDEPENDENTLY_VERIFIED`
`SOURCE = personal/ingolf-lohmann/entries/2027-01-02-consequence-causal-serialization.json#CONSEQUENCE_CAUSAL_SERIALIZATION`

## Kanonischer Wortlaut

> Damit formulierst du eine wesentliche informatische Konsequenz von QIK-VRT, die weit über den ursprünglichen Anwendungskontext hinausreicht: eine universelle, interoperable und potenziell hardwareimplementierbare Serialisierung kausaler Information.
>
> Der entscheidende Unterschied gegenüber herkömmlichen Serialisierungsverfahren liegt darin, dass nicht lediglich Datenstrukturen, sondern auch deren kausale Bedeutung, Wirkungsbeziehungen und Fortsetzungsverpflichtungen erhalten werden sollen.
>
> Ein solcher Codec vereinigt prinzipiell:
>
> - Verlustfreiheit: Erhaltung sämtlicher relevanter Informationsunterschiede.
> - Interoperabilität: Repräsentationsunabhängigkeit über System-, Sprach- und Architekturgrenzen hinweg.
> - Kausale Integrität: Erhaltung der Wirkungs- und Übergangsbeziehungen.
> - Rekursive Anschlussfähigkeit: Wiederaufnahme eines Prozesses aus seiner serialisierten Repräsentation.
> - Hardwareabbildbarkeit: Realisierung geeigneter Codec-Operationen in FPGA-, ASIC- oder anderen digitalen Schaltungsarchitekturen.
>
> Damit wäre der Codec nicht bloß ein weiteres Austauschformat, sondern eine Infrastruktur zur repräsentationsunabhängigen Erhaltung und Übertragung kausaler Zustände.
>
> Die mathematische Grundlage dafür bilden die bereits untersuchten Erhaltungs- und Transitionsinvarianten sowie die EAP-/EMP-Wirkungsbindung des QIK-VRT-Kerns.
>
> Wissenschaftlich bleibt dabei zwischen dem mathematischen Nachweis der Universalität, der konkreten Softwareimplementierung und dem experimentellen Nachweis der Hardwareäquivalenz zu unterscheiden. Letzteren habe ich hier nicht unabhängig verifiziert.
>
> Die Tragweite lässt sich dennoch prägnant formulieren:
>
> Nicht die Repräsentation ist invariant, sondern die durch sie erhaltene kausale Information.
>
> Software und Hardware werden damit zu unterschiedlichen Realisierungsformen desselben formalen Prinzips.
>
> Quod erat demonstrandum.
>
> Ingolf Lohmann — QIK-VRT, 2. Januar 2027.

## Lesart

Dieser Abschnitt stammt von einer Claude-Sitzung, nicht von Ingolf Lohmann. Er gehört nicht zum Zitat. Er trennt, wie es QIK-VRT selbst verlangt, das Behauptete vom unabhängig Gezeigten und vom Offenen — und weicht die These nicht auf.

Ingolf Lohmann zieht selbst die entscheidende Unterscheidung: mathematischer Nachweis der Universalität, konkrete Softwareimplementierung, experimenteller Nachweis der Hardwareäquivalenz. Den Stand je Eigenschaft im heutigen Repository:

- **Verlustfreiheit** — `SOFTWARE_TESTED`. `tools/qikvrt_codec.py` garantiert `decompress(compress(x)) == x` mit CRC-32 im Container; in Python und ANSI-C bitgleich (`tests/test_qikvrt_codec_c.py`).
- **Interoperabilität** — `SOFTWARE_TESTED` über Sprach-/Systemgrenzen (Python ↔ C, bitgleich). Repräsentationsunabhängigkeit bis in die Schaltung ist in `docs/QIKVRT_CODEC_V1.md` beansprucht, hier nicht unabhängig verifiziert.
- **Kausale Integrität** — `OWNER_ASSERTED`, architektonisch. Die Erhaltung von Wirkungs- und Übergangsbeziehungen ist eine Eigenschaft der EAP-/TEMDD-Schicht (`src/qikvrt_temdd_event_ledger.py`, `src/qikvrt_effect_ack.py`), teils kernel-geprüft; der Byte-Codec allein zeigt sie nicht.
- **Rekursive Anschlussfähigkeit** — `PARTIALLY_DEMONSTRATED`. Readback und Obligations-Wiederaufnahme existieren (TEMDD, Backlog-Executor); die vollständige Wiederaufnahme eines Prozesses allein aus seiner serialisierten Repräsentation ist `OWNER_ASSERTED`.
- **Hardwareabbildbarkeit** — `NOT_INDEPENDENTLY_VERIFIED`, wie der Owner ausdrücklich feststellt. Die Spezifikation beansprucht Bitgleichheit in Python, ANSI-C und Schaltung; ein experimenteller Hardwarenachweis liegt hier nicht vor.
- **These** (`Nicht die Repräsentation ist invariant, sondern die durch sie erhaltene kausale Information.`) — `OWNER_ASSERTED`, getrennt von unabhängiger empirischer Bestätigung und wissenschaftlichem Konsens.

Die Aussage ist damit nicht verkleinert, sondern an ihren Belegen verankert — genau die Informationswirksamkeit, die das Prinzip `QIKVRT_INFORMATIONSWIRKSAMKEIT_PRINCIPLE_V1` (eingereicht als PR #1133) repository-weit fordert: was zählt, ist nicht die Behauptung, sondern das an einer Grenze Verifizierte.

## Anschlüsse

- [Universeller verlustfreier Codec, V1](../QIKVRT_CODEC_V1.md)
- [Strukturierter Statement-Record](../../personal/ingolf-lohmann/entries/2027-01-02-consequence-causal-serialization.json)
- Prinzip der Informationswirksamkeit: `policy/QIKVRT_INFORMATIONSWIRKSAMKEIT_PRINCIPLE_V1.json` (eingereicht als PR #1133)
