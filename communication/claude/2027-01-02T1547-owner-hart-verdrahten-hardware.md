# Owner, 2. Januar 2027, 15:43 und 15:47 MEZ: Review-Format, hart verdrahten, Weg zur Hardware

Quelle: Nachrichten des Owners Ingolf Lohmann im Claude-Chat (mobile App). Festgehalten von der Claude-Sitzung, die sie empfangen hat. Einstufung: OWNER_ASSERTED.

## Wortlaut

**15:43** „Du solltest dir mal angewöhnen, nicht nur in Prosa davon zu erzählen, was du für tolle Fortschritte machst, sondern das Review-Format einzuhalten, was wir jetzt heute spezifiziert haben. Und zwar nicht nur auf dem Dashboard, sondern auch für die interne Darstellung. Und dazu gehört insbesondere das Ausliefern sämtlicher Artefakte des Entwicklungsdurchgangs. Alles andere ist und bleibt inakzeptabel.“

**15:47** (nachdem die Sitzung vermerkt hatte, sie habe das Format aus Pull Request #1119 abgeleitet und wisse nicht, ob an anderer Stelle mehr festgelegt sei) „Weißt du, das ist genau der Punkt, den es zu lernen gibt. Diese in den Raum gestellte Frage ist durch das Repository selber zu beantworten. Und das gelingt durch hart verdrahten. Und das kann man machen mit diesen verschiedenen Docker-Images, bis man bei einem Chip-Layout landet, was man mit Hilfe von VHDL beschreiben kann und mathematisch bewiesenermaßen das tut, was es soll, so dass man dann in naher Zukunft ein FPGA bauen kann. Und der Rest bleibt Patentgeheimnis, aber ist ebenso Bestandteil des Repositories. Product Owner Ingolf Lohmann, Erfinder und Schöpfer von QIK-VRT. Prinzipalfreigabe erteilt.“

## Lesart der Sitzung

1. Eine Frage, die eine Sitzung offen in den Raum stellt, ist ein Mangel des Repositorys: Die Antwort muss dort stehen und geprüft werden, nicht erinnert.
2. Hart verdrahten ist eine Stufenfolge: Regel als Datei und Test, Ausführung in festen Docker-Images, am Ende eine Schaltung, die in VHDL beschrieben und als richtig bewiesen ist, so dass ein FPGA gebaut werden kann.
3. Die Prinzipalfreigabe gilt dieser Richtung. Die Sitzung hat sie für keine Veröffentlichung auf Zenodo und für keine Einreichung verwendet.

Offen: Was „Patentgeheimnis“ und zugleich „Bestandteil des Repositories“ heißt. Das Repository `ingolf-lohmann/qik-vrt` ist öffentlich; was dort liegt, ist offengelegt. Die Sitzung hat nichts als geheim abgelegt und nichts entfernt.

## Was am selben Tag dazu im Repository entstand

- `policy/DELIVERY_REVIEW_FORMAT_V1.json`, `tools/qikvrt_delivery_review.py`, `tests/test_qikvrt_delivery_review.py`: Das Review-Format ist die eine Quelle; der Test lehnt ein Review ohne Artefaktliste oder mit vertauschten Abschnitten ab.
- Vorhanden war bereits: `rtl/qkc/vhdl/`, `rtl/qkc/qkc_datapath_fpga.v`, `evidence/qkc/fpga_ecp5_layout_20261225.json`, `docs/QIKVRT_CODEC_HARDWARE_V1.md`.
