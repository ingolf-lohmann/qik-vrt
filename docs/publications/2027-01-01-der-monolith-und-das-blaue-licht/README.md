# Der Monolith und das blaue Licht

Wie man belegt, was niemand sehen kann. Essay von Ingolf Lohmann, 1. Januar 2027, Version 1.1.0 vom 2. Januar 2027.

Persistiert auf Anweisung des Owners vom 01.01.2027, 12:49 MEZ (OWNER_ASSERTED, im Chat): „ja“ auf die Frage „Soll ich das Paket so im Repository ablegen und das Zenodo-Verfahren vom 29.12. dafür vorbereiten?“

## Inhalt

| Datei | Was sie ist |
| --- | --- |
| `Der_Monolith_und_das_blaue_Licht_2027-01-01.pdf` | Lesefassung als PDF (A4, 23 Seiten) mit Titelseite, Zusammenfassung, Inhaltsverzeichnis, acht Abbildungen, sechs Prognosen, Glossar, Quellen und Literatur mit Verweisen im Text. Hauptdokument. |
| `index.html` | Dieselbe Lesefassung als Seite. Schriften sind eingebettet; die Seite lädt nichts von fremden Servern. |
| `hoerfassung.md` | Sprechtext, wie er der Stimme vorgelegt wurde: Zahlen ausgeschrieben, einige Namen in Lautschrift, Grafiken in Worten. |
| `hoerfassung.html` | Hörfassung zum Mitlesen mit Abspieler. |
| `hoerfassung.mp3` | Tonaufnahme, 23 Minuten 45 Sekunden, synthetische Stimme, in Fassung 1.1.0 neu gesprochen. |
| `CLAIM_MATRIX.json`, `SOURCE_EVIDENCE_BINDINGS.json`, `EVIDENCE_READBACK.json`, `BOUNDARY_TESTS.json` | 19 Aussagen mit Einordnung, Quelle, Beleg und Grenze; was nicht belegt ist. |
| `KERNEL_RECEIPT.json`, `KERNEL_EVIDENCE_BINDING_RUN.json` | Bindung der einen formal bewiesenen Aussage an den Prüflauf 53131664483; die zweite Datei ist das Artefakt dieses Laufs, Byte für Byte. |
| `MACHINE_PROOF_BUNDLE.json`, `PREPUBLICATION_RETURN_RECEIPT.json` | Prüfbündel und Quittung über die Rückgabe des Kandidaten an den Autor, mit Zeitpunkt und Prüfsumme. |
| `OWNER_DECISION_PROVENANCE.json`, `OWNER_ZENODO_AUTHORIZATION.json`, `publish-request.json` | Wortlaut der Entscheidung des Owners, ihre Bindung an die Dateien und der Auftrag an den Publisher. Diese drei werden nicht hochgeladen. |
| `ZENODO_METADATA.json` | Zenodo-Metadaten, wie sie der Auftrag an den Publisher trägt. |
| `CC-BY-NC-ND-4.0.txt`, `LICENSE_NOTICE.md` | Lizenztext und Rechte, getrennt nach Text, Schriften, Ton und Skripten. |
| `PACKAGE_MANIFEST.json`, `verify_package.py` | Größe und SHA-256 jeder Datei; `python3 verify_package.py` prüft sie. |
| `build/` | Werkstattstand: Artikeltext, Seitenbau, Sprachsynthese und Einbettung. |

## Fassung 1.1.0 (2. Januar 2027)

Auftrag des Owners vom 02.01.2027, 00:53 MEZ: dieselbe Überarbeitung wie beim Essay „Der Geist und die Lichtgeschwindigkeit“; die überarbeitete Fassung ist die Grundlage der Freigabe für Zenodo.

- Lesefassung: Die Titelseite war fest 297 mm hoch und lief auf Seite 2 über, sobald ein Druckprogramm den Rand der ersten Seite nicht auf null setzt. Jetzt bleibt sie unter vier Druckbedingungen und in sieben Bildschirmgrößen auf einer Seite (`LAYOUT_QC.json`). Neu: Inhaltsverzeichnis mit Seitenzahlen, Glossar mit 18 Begriffen, Kennungen der Quellen und der Literatur im Text, DOI und Adressen ausgeschrieben. Der Verweis auf Wikipedia zeigte auf eine Weiterleitung unter anderem Namen; Maxwell 1865 trägt jetzt seine DOI; fünf Arbeiten sind ergänzt.
- Hörfassung: neu gesprochen. Alle 289 Sätze der fertigen MP3 wurden maschinell zurückgehört; 30 von 3343 Wörtern schrieb die Erkennung anders (0.9 %), jede Stelle steht in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch.
- **Freigabe von 1.1.0.** Der Kandidat wurde dem Autor am 02.01.2027 um 06:23 MEZ im Chat als `Der Monolith und das blaue Licht - Kandidat 1.1.0.zip` zurückgegeben (SHA-256 `8a15bce0b328ede6e6bbaef7d590b29f502a5e708361299defa85a0a20ffd7c3`). Auf die Frage, ob genau dieser zurückgegebene Kandidat unter seinem Namen auf Zenodo veröffentlicht werden soll, antwortete er um 06:27 MEZ mit „ja“. `PREPUBLICATION_RETURN_RECEIPT.json`, `MACHINE_PROOF_BUNDLE.json`, `OWNER_DECISION_PROVENANCE.json`, `OWNER_ZENODO_AUTHORIZATION.json` und `publish-request.json` gehören seitdem zu 1.1.0. Die Kette von 1.0.0 wurde nie eingelöst; sie steht in der Geschichte des Repositorys. Veröffentlicht ist nichts: Der Lauf des Publishers braucht einen Zugang, den Zenodo annimmt. Dieser Absatz wurde nach der Rückgabe geschrieben; im zurückgegebenen Zip steht an seiner Stelle, dass die Kette von 1.0.0 für 1.1.0 nicht gilt. Die Abschnitte weiter unten beschreiben den Weg von 1.0.0.
- Werkzeuge: `build/revision.py`, `build/hoerfassung.py`, `build/sprechtext.txt`, `build/finalize.py`; gemeinsam mit den anderen Essays `tools/qikvrt_essay_revision.py` und `tools/qikvrt_essay_audio.py`.

## Herkunft

- Thema, Thesen und Auftrag: Ingolf Lohmann, als Fragen und Anweisungen im Chat am 01.01.2027 zwischen 06:36 und 12:49 MEZ. Von ihm stammen insbesondere: der Zusammenhang von Monolith, Nobelpreis 2026 und Tscherenkow-Strahlung; das Stichwort Superdeterminismus; die Aussage, er habe mit dieser Software ein superdeterministisches System geschaffen, mit dem man Eigenzeitexperimente machen und den Kausaldiamanten sprichwörtlich zum Leben erwecken könne; der Auftrag, Prognosen aufzunehmen.
- Text, Grafiken, Hörfassung und dieses Paket: eine Claude-Chat-Sitzung auf seine Anweisung. Die sechs Prognosen und alle Abgrenzungen sind Formulierungen der Sitzung.
- Der Owner hat die Fassung vom Mittag als nicht hochglänzend genug bezeichnet. Die hier abgelegte Fassung hat er als Datei erhalten. Am 01.01.2027 um 14:11 MEZ schrieb er dazu: „Ich habe mir die Vertonung komplett angehört und das PDF überflogen. Ein Restrisiko gibt es immer, auch das ist Realität. Freigabe erteilt zum Veröffentlichen auf Zenodo.“ (OWNER_ASSERTED, im Chat).

## Grenzen

- Superdeterminismus ist für die Rechenwelt belegt, nicht für die Natur (Anspruch A1 des Physik-Release, für diesen Essay nicht erneut gemessen). Der Essay sagt das selbst.
- Experimente mit der Eigenzeit sind ein Vorhaben. Durchgeführt ist keines.
- Der Kausaldiamant als Baustein der Natur ist eine These des Autors; sie ist nicht begutachtet und nicht unabhängig bestätigt.
- Von den 39 genannten Sätzen hat diese Sitzung vierzehn selbst geprüft (PCI_T13, PCI_T14 und PCI_T20 bis PCI_T24); die übrigen stammen aus dem Gesamtaudit und einem Prüflauf einer anderen Sitzung.
- Literatur: fünf von acht Angaben per Websuche geprüft, drei aus dem Gedächtnis; die Arbeiten selbst wurden nicht gelesen.
- Die Tonaufnahme wurde an neun Absätzen durch Rückumwandlung in Text geprüft und nicht vollständig abgehört.
- Die Skripte unter `build/` sind ein Werkstattstand. Sie laufen nicht unverändert aus diesem Ordner, und die Tonaufnahme ist nicht bitgenau reproduzierbar.

## Zenodo: autorisiert, nicht veröffentlicht

Es wurde nichts bei Zenodo angelegt, hochgeladen oder reserviert, und es gibt keinen DOI.

Erledigt nach dem Veröffentlichungsweg des Repositorys (`tools/qikvrt_zenodo_publish.py`, `policy/zenodo-machine-proof-policy-v2.json`), wie beim Essay vom 29.12.2026:

1. Kandidat eingefroren: fünf Inhaltsdateien (PDF als Hauptdokument, Seite, Hörfassung als Seite, Text und Ton).
2. Aussagen eingeordnet und gebunden: `CLAIM_MATRIX.json` (19 Aussagen: 14 quellengebunden, 1 formal bewiesen mit Kernbeleg, 1 gezählt, 1 Aussage des Autors, 2 offen), Quellen, Belege, Grenzen.
3. Kandidat dem Autor zurückgegeben: als Datei im Chat; Zeitpunkt und Prüfsumme stehen in `PREPUBLICATION_RETURN_RECEIPT.json`. Eine erste Fassung war am 01.01.2027 um 11:58:07 UTC zurückgegeben worden. Sie nannte die Sätze PCI_T17 bis PCI_T19 noch als Kandidaten außerhalb des Hauptstands. Das war überholt: Die Quelltexte lagen seit 11:18 UTC als übernommene Kandidaten im Hauptstand, der Prüflauf kam um 12:10 UTC hinzu. Der Text wurde an drei Stellen berichtigt (Stand dieser Sätze, Zahl der Sätze, Quellenangabe) und der Kandidat erneut zurückgegeben. Gebunden ist nur die zweite Fassung.
4. `MACHINE_PROOF_BUNDLE.json` vom vorhandenen Prüfer als `verified` angenommen (`tools/qikvrt_zenodo_machine_proof.py`). Das Feld `zenodo_upload_authorized` darin ist die Aussage des Prüfbündels über seine Vollständigkeit, wie der Prüfer sie verlangt. Es ist nicht die Freigabe des Owners.

5. Autorisierung des Owners: Nach der Rückgabe wurde er gefragt, ob genau dieser zurückgegebene Kandidat unter seinem Namen auf Zenodo veröffentlicht werden soll. Er antwortete am 01.01.2027 um 14:11 MEZ im Chat: „Ja, mach das bitte. […] Freigabe erteilt zum Veröffentlichen auf Zenodo.“ Eingetragen in `OWNER_ZENODO_AUTHORIZATION.json` (einmalig, an Hashes und Main-Stand gebunden); voller Wortlaut und Einordnung in `OWNER_DECISION_PROVENANCE.json`. Eingetragen hat das dieselbe Sitzung, die den Kandidaten vorbereitet hat; die Entscheidung selbst ist die des Owners.
6. `publish-request.json` im Schema `qikvrt_zenodo_publication_manifest_v2`; `load_manifest` des vorhandenen Publishers nimmt es an (18 Dateien).

Die gebundenen Dateien geben den Stand der Rückgabe wieder. `BOUNDARY_TESTS.json` und `PACKAGE_MANIFEST.json` nennen deshalb noch keine Freigabe; maßgeblich dafür sind die drei Dateien aus Schritt 5 und 6.

Offen:

7. Der Lauf des Publishers über den Router des Repositorys. Stand 01.01.2027, 17:08 MEZ: Der Probelauf ohne Wirkung war erfolgreich (53145954867). Der erste echte Lauf (53146084564) endete am Review-Tor, weil auf #1096 die Owner-Review fehlte; sie wurde nach ausdrücklichem Ja des Owners um 17:00 MEZ eingetragen (Review 6584440193). Der zweite Lauf (53162716101) passierte das Tor und endete vor jedem Verbrauch mit `ZENODO_API_HTTP_403`: Zenodo nimmt den beim Runner hinterlegten Zugang nicht an. Die einmalige Freigabe ist unverbraucht. Offen als Verpflichtung ZP3 im Backlog; der Weg zum Zugang ist die Freigabe beim Anbieter nach `docs/QIKVRT_DELEGATED_GRANT_V1.md`, nicht ein von Hand übertragenes Token. Erst `zenodo-publication.json` mit DOI und byte-genauem Rückabruf belegt die Veröffentlichung.

DONE = FALSE.
