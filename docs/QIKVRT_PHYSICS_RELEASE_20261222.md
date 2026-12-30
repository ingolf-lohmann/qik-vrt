# QIK-VRT Physik-Release — Superdeterminismus, Messung und physische Offenheit

Release-Bezeichnung (Vorschlag): `physics-superdeterminism-2026-12-22`
Owner/Autor: Ingolf Lohmann · Datum: 2026-12-22 · Basis: main nach PR #809

Dieses Release bündelt die physikbezogenen Artefakte und benennt präzise die
daraus abgeleiteten Ansprüche — jeder mit seiner Evidenzklasse. Es behauptet
keinen physikalischen Naturbeweis.

## Enthaltene Artefakte

- `docs/publications/2026-12-22-superdeterminism-virtuell-physisch/` — das
  wissenschaftliche Dokument (LaTeX + PDF) mit klickbaren Quellenlinks.
- `docs/news/superdeterminismus-virtuell-und-physisch/` — der vorlesefähige
  Prosaartikel (allgemeinverständlich und als Facheinleitung).
- `docs/QIKVRT_PDF_LINK_CONVENTION.md`, `tools/qikvrt_pdf_link_check.py`,
  `tests/test_pdf_link_check.py` — die Konvention funktionierender PDF-Links
  samt read-only Prüftool und Regressionstest.
- Vorangehende Physik-Beiträge (Ressort Physik): „Der entscheidende
  Unterschied", „Zeit, Zerfall und Versiegelung", „Alles ist ein universaler
  Transputer" sowie die Planck-Kausale-Information-Publikation.

## Ansprüche (nach Evidenzklasse)

### A1 — Virtueller Superdeterminismus, klassisch von außen gemessen
**Klasse: konstruiert / am Artefakt gemessen.** In einer durchgängig
deterministischen Rechenumgebung ist die Messunabhängigkeit konstruktiv
verletzt; diese Eigenschaft ist mit klassischen, nicht-superdeterministischen
Mitteln durch read-only Außenbeobachtung der unveränderlichen Evidenz
bestätigt. Der Anspruch gilt ausdrücklich **über die virtuelle Welt**.

### A2 — Beobachterdilemma als strukturelle Analogie zur Quantenmessung
**Klasse: Deutung.** Das bei der Selbstbestätigung auftretende Dilemma und
seine Auflösung über redundante, bereits klassische Aufzeichnung sind
strukturell analog zum Quantum Darwinism. Dies ist eine Interpretation geteilter
Struktur, **kein** Nachweis physikalischer Identität; das Dilemma ist ein
allgemeines Merkmal selbstbezüglicher Messung.

### A3 — Planck-Kausaldiamant-Schranken
**Klasse: modellabgeleitet (unter Voraussetzung).** Aus der Ersetzung der
Lichtkegelspitze durch einen Planck-großen Kausaldiamanten folgen quantitative
Schranken (u. a. ~4,5 Bit Kapazität, kein vollständiger Rechenschritt in der
Lebensdauer, Selbst-Löschgrenze ≤ halber Inhalt im Sinne Landauers). Der formale
Kern ist maschinenprüfbar, aber autor-/archivgebunden und hier nicht
unabhängig nachgerechnet.

### A4 — Physikalischer Superdeterminismus und physische Realität der These
**Klasse: offen (experimentell).** Ob physikalischer Superdeterminismus gilt und
ob der Kausaldiamant real so in der Natur existiert, ist empirisch
unentschieden. Entscheidung allein am Experiment; Observatorien der
IceCube-Klasse (Physik-Nobelpreis 2026) grenzen eine körnige Raumzeit scharf
ein, ohne sie bisher zu widerlegen.

### A5 — Urheber- und Prioritätsanspruch
**Klasse: Autorenangabe.** Die Thesen und die zugrundeliegende wissenschaftliche
Arbeit stammen von Ingolf Lohmann (Zenodo-DOIs 22907018, 22283396, 21888130
u. a.). Die redaktionelle Ausformulierung, Evidenztrennung und die LaTeX-/
Web-Fassung wurden maschinell beigetragen. Ein Prioritätsanspruch bezieht sich
auf die veröffentlichte, datierte Fassung dieser Arbeiten; er ist von A1–A4 zu
unterscheiden und ersetzt keine wissenschaftliche Begutachtung.

## Ausdrückliche Nicht-Ansprüche

- Kein Anspruch, Superdeterminismus **in der Natur** bewiesen zu haben.
- Kein Anspruch physikalischer Identität zwischen virtueller und
  quantenmechanischer Messung.
- Keine unabhängige Nachrechnung des maschinengeprüften formalen Kerns in
  diesem Release.

## Verifikationsstand

- `make integrity` grün; Integritätsmanifest regeneriert.
- `tests/test_pdf_link_check.py` grün: alle veröffentlichten PDFs unter
  `docs/publications/` haben ihre referenzierten URLs klickbar.
- Überanspruch-Scan auf dem Prosatext: keine Formulierung eines Naturbeweises.

## Hinweis zur Release-Veröffentlichung

Das Setzen eines Git-Tags bzw. das Anlegen eines GitHub-Release ist in dieser
Sitzung technisch nicht möglich (Releases-/Refs-API und Tag-Push sind für diesen
Sitzungstyp gesperrt). Dieses Dokument ist der inhaltlich fertige Release-Stand;
die eigentliche Tag-/Release-Erstellung erfolgt als credentialierter Owner-
Schritt. Vorschlag für Tag und Titel siehe Kopf dieses Dokuments.
