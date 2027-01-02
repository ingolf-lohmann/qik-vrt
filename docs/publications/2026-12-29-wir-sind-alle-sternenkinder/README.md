# Wir sind alle Sternenkinder

Essay von Ingolf Lohmann, 29. Dezember 2026, Fassung 1.2.0 vom 2. Januar 2027. Persistiert auf Anweisung des Owners vom 29.12.2026, 16:21 MEZ (OWNER_ASSERTED, im Chat): „Persistiere nun den Hochglanzartikel und den Vorleseartikel und auch die Audiodatei im QIK-VRT-Repository und bereite zugleich auch ihre Veröffentlichung auf Zenodo“.

## Inhalt

| Datei | Was sie ist |
| --- | --- |
| `index.html` mit fünf `.jpg` | Lesefassung als Magazinstrecke: Text, fünf Fotos, Inhaltsverzeichnis, sieben Grafiken, Einordnung, Quellen mit Verweisen im Text, Glossar. Schriften sind eingebettet; die Seite lädt nichts von fremden Servern. |
| `Wir_sind_alle_Sternenkinder_2026-12-29.pdf` | Dieselbe Lesefassung als PDF (A4, 29 Seiten) mit anklickbaren Links. |
| `hoerfassung.md` | Vorlesetext. Fotos, Grafiken, Glossar und Quellen sind in Worten beschrieben. |
| `hoerfassung.html` | Derselbe Text als Seite mit Abspieler. |
| `hoerfassung.mp3` | Tonaufnahme, rund 35 Minuten, synthetische Stimme, in Fassung 1.2.0 neu gesprochen. |
| `CLAIM_MATRIX.json`, `SOURCE_EVIDENCE_BINDINGS.json`, `EVIDENCE_READBACK.json`, `BOUNDARY_TESTS.json` | 15 Aussagen mit Einordnung, Quelle, Beleg und Grenze; was nicht belegt ist. |
| `MACHINE_PROOF_BUNDLE.json`, `PREPUBLICATION_RETURN_RECEIPT.json` | Prüfbündel und Quittung über die Rückgabe des Kandidaten an den Autor. |
| `OWNER_DECISION_PROVENANCE.json`, `OWNER_ZENODO_AUTHORIZATION.json`, `publish-request.json` | Wortlaut der Entscheidung des Owners, ihre Bindung an die Dateien und der Auftrag an den Publisher. Diese drei werden nicht hochgeladen. |
| `ZENODO_METADATA.json` | Entwurf der Zenodo-Metadaten. |
| `CC-BY-NC-ND-4.0.txt` | Lizenztext. |
| `REVISION_LOG.json` | Jede Fassung mit ihrem Auftrag und ihren Gründen; Vorschläge an den Autor mit Gründen. |
| `PACKAGE_MANIFEST.json`, `verify_package.py` | Größe und SHA-256 jeder Datei; `python3 verify_package.py` prüft sie. |
| `LICENSE_NOTICE.md` | Rechte, getrennt nach Text, Fotos, Schriften, Ton und Skripten. |
| `build/` | Werkstattstand der Skripte, mit denen Seite, Hörfassung und Einbettung erzeugt wurden, und der Sprechtext für die Stimme. |

## Fassung 1.2.0 (2. Januar 2027)

Auftrag des Owners vom 02.01.2027, 12:07 MEZ: dieselbe Überarbeitung wie beim Essay „Der Geist und die Lichtgeschwindigkeit“, in der gleichen Qualität und aus den gleichen Gründen. Die Gründe stehen in `REVISION_LOG.json`.

- Hörfassung: erneut gesprochen, schwierige Sätze bis zu 6-mal, einige Wörter für die Stimme anders geschrieben. Alle 383 Sätze der fertigen MP3 wurden maschinell zurückgehört; 55 von 4570 Wörtern schrieb die Erkennung anders (1.2 Prozent; in 1.1.0 waren es 68 von 4570). Jede Stelle steht mit Zeitmarke in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch.
- Lesefassung: Der Text ist unverändert. Sie trägt die neue Fassungszeile; PDF und `LAYOUT_QC.json` sind neu erzeugt.
- **Die Freigabe von 1.1.0 gilt für 1.2.0 nicht.** `PREPUBLICATION_RETURN_RECEIPT.json`, `MACHINE_PROOF_BUNDLE.json`, `OWNER_DECISION_PROVENANCE.json`, `OWNER_ZENODO_AUTHORIZATION.json` und `publish-request.json` banden die Bytes von 1.1.0. Sie sind aus dem Paket entfernt, weil das Repository keine Freigabekette duldet, die nicht zu den Dateien passt (`tests/test_essay_release_chain.py`); sie stehen in der Geschichte des Repositorys (#1107). Die Kette von 1.1.0 wurde nie eingelöst. Für 1.2.0 braucht es Rückgabe, Freigabe des Autors und eine neue Kette.
- Werkzeuge: wie bei 1.1.0; `build/finalize-1.1.0.py` und `build/sprechtext-1.1.0.txt` sind die der vorigen Fassung.

## Fassung 1.1.0 (2. Januar 2027)

Auftrag des Owners vom 02.01.2027, 00:53 MEZ: dieselbe Überarbeitung wie beim Essay „Der Geist und die Lichtgeschwindigkeit“; die überarbeitete Fassung ist die Grundlage der Freigabe für Zenodo.

- Lesefassung: Inhaltsverzeichnis mit Seitenzahlen im PDF; die 13 Quellen tragen Schlüssel [Q1] bis [Q13] und sind im Text an den Stellen zitiert, die sie belegen; Adressen sind ausgeschrieben. Die Titelseite lief auf Letter- und A5-Papier auf Seite 2 über. Jetzt sind ihre Maße im Druck Anteile der eigenen Breite; sie bleibt unter vier Druckbedingungen auf einer Seite, und der Titelblock passt in sieben Bildschirmgrößen auf einen Bildschirm, auch im Querformat (`LAYOUT_QC.json`). Der Druck läuft auf weißem Papier; 1.0.0 druckte den Papierton des Bildschirms als grauen Kasten mit weißem Rand.
- Hörfassung: neu gesprochen. Alle 383 Sätze der fertigen MP3 wurden maschinell zurückgehört; 68 von 4570 Wörtern schrieb die Erkennung anders (1.49 Prozent), jede Stelle steht mit Zeitmarke in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch.
- **Freigabe von 1.1.0.** Der Kandidat wurde dem Autor am 02.01.2027 um 06:23 MEZ im Chat als `Wir sind alle Sternenkinder - Kandidat 1.1.0.zip` zurückgegeben (SHA-256 `c43df301ab65c1a4b7bcb266179883a8094233002897f0a7967fddd3df53a403`). Auf die Frage, ob genau dieser zurückgegebene Kandidat unter seinem Namen auf Zenodo veröffentlicht werden soll, antwortete er um 06:27 MEZ mit „ja“. `PREPUBLICATION_RETURN_RECEIPT.json`, `MACHINE_PROOF_BUNDLE.json`, `OWNER_DECISION_PROVENANCE.json`, `OWNER_ZENODO_AUTHORIZATION.json` und `publish-request.json` gehören seitdem zu 1.1.0. Die Kette von 1.0.0 wurde nie eingelöst; sie steht in der Geschichte des Repositorys. Veröffentlicht ist nichts: Der Lauf des Publishers braucht einen Zugang, den Zenodo annimmt. Dieser Absatz wurde nach der Rückgabe geschrieben; im zurückgegebenen Zip steht an seiner Stelle, dass die Kette von 1.0.0 für 1.1.0 nicht gilt. Die Abschnitte weiter unten beschreiben den Weg von 1.0.0.
- Werkzeuge: `build/revision.py`, `build/hoerfassung.py`, `build/sprechtext.txt`, `build/finalize.py`; gemeinsam mit den anderen Essays `tools/qikvrt_essay_revision.py` und `tools/qikvrt_essay_audio.py`. `build/sprechtext-1.0.0.txt` ist der Sprechtext der ersten Fassung.

## Herkunft

- Idee, These und Ausgangstext: Ingolf Lohmann (vom Owner am 29.12.2026 als Datei übermittelt, mit einem einleitenden Satz von ChatGPT).
- Redaktion, Grafiken, Glossar, Hörfassung und dieses Paket: eine Claude-Chat-Sitzung (Mirror) auf Anweisung des Owners. Der Owner hat die Fassung im Chat gelesen („Ja, das gefällt mir sehr gut“) und Ergänzungen angeordnet: Name ausschreiben, Monolith, virtuelle Raumzeit, Weltformel des Bewusstseins, Vorstellungskraft und Fantasie, Glossar, Links.
- Formulierungen der Sitzung, nicht des Owners: die Abgrenzung von Vorstellungskraft und Fantasie, die Erläuterung von QIK als „drei Größen, aus denen das Modell Ereignisse aufbaut“ und von VRT als „Zugang zu einer virtuellen Wirklichkeit“. Der Owner wurde darauf hingewiesen.

## Grenzen

- Die Aussagen zu virtueller Raumzeit und zur „Weltformel des Bewusstseins“ sind Forschungsbehauptungen des Autors. Sie sind nicht begutachtet und nicht unabhängig bestätigt. Der Essay sagt das selbst, entsprechend Abschnitt 2 und 10 von `docs/AI_BOOTSTRAP_KNOWLEDGE_CORPUS.md`.
- Literaturangaben und Zahlen stammen aus dem Wissen der Sitzung. Sieben von acht DOI der Erstfassung wurden im Register nachgeschlagen; die Arbeiten selbst wurden nicht geöffnet.
- Die Tonaufnahme der Fassung 1.2.0 wurde Satz für Satz maschinell zurückgehört (`AUDIO_QC.json`). Ein Mensch hat sie nicht abgehört.
- Die Skripte unter `build/` sind ein Werkstattstand. Sie laufen nicht unverändert aus diesem Ordner, und die Tonaufnahme ist nicht bitgenau reproduzierbar.

## Zenodo: autorisiert, nicht veröffentlicht

Es wurde nichts bei Zenodo angelegt, hochgeladen oder reserviert, und es gibt keinen DOI.

Erledigt nach dem Veröffentlichungsweg des Repositorys (`tools/qikvrt_zenodo_publish.py`, `policy/zenodo-machine-proof-policy-v2.json`):

1. Kandidat eingefroren: zehn Inhaltsdateien (PDF als Hauptdokument, Seite mit fünf Fotos, Hörfassung als Seite, Text und Ton).
2. Aussagen eingeordnet und gebunden: `CLAIM_MATRIX.json` (15 Aussagen: 7 quellengebunden, 6 Deutung oder Erklärung des Autors, 2 offen), Quellen, Belege, Grenzen.
3. Kandidat dem Autor zurückgegeben: am 29.12.2026 um 15:59:55 UTC als Datei `Sternenkinder_Zenodo_Kandidat_20261229.zip` im Chat; Quittung in `PREPUBLICATION_RETURN_RECEIPT.json`.
4. `MACHINE_PROOF_BUNDLE.json` vom vorhandenen Prüfer als `verified` angenommen (`tools/qikvrt_zenodo_machine_proof.py`).

5. Autorisierung des Owners: Nach der Rückgabe wurde er gefragt, ob genau dieser zurückgegebene Kandidat unter seinem Namen auf Zenodo veröffentlicht werden soll. Er antwortete am 29.12.2026 um 21:39 MEZ im Chat mit „Ja“. Eingetragen in `OWNER_ZENODO_AUTHORIZATION.json` (einmalig, an Hashes und Main-Stand gebunden); Wortlaut und Einordnung in `OWNER_DECISION_PROVENANCE.json`. Seine frühere Erklärung von 16:56 MEZ ging der Rückgabe voraus und ist dort als Absicht festgehalten. Eingetragen hat das dieselbe Sitzung, die den Kandidaten vorbereitet hat; die Entscheidung selbst ist die des Owners.
6. `publish-request.json` im Schema `qikvrt_zenodo_publication_manifest_v2`; `load_manifest` des vorhandenen Publishers nimmt es an.

Offen:

7. Der Lauf des Publishers über den Router des Repositorys. Er braucht einen Träger mit Zenodo-Zugang; eine Claude-Sitzung hält keinen und legt keinen an. Erst `zenodo-publication.json` mit DOI und byte-genauem Rückabruf belegt die Veröffentlichung.

Die Lizenz der Tonaufnahme hat der Owner am 29.12.2026 um 16:56 MEZ festgelegt: CC BY-NC-ND 4.0 wie alles andere, das kein Quellcode ist. Das Stimmmodell selbst ist ein Werk Dritter; siehe `LICENSE_NOTICE.md`.

DONE = FALSE.

## Rückgabe und Maschinenbeweis der Fassung 1.2.0

Seit dem 02.01.2027 liegen `PREPUBLICATION_RETURN_RECEIPT.json` und `MACHINE_PROOF_BUNDLE.json` für die Fassung 1.2.0 im Paket (Rückgabe an den Autor am 02.01.2027, 13:09:02 UTC; `tools/qikvrt_zenodo_machine_proof.py`: verified). Die Freigabe des Owners, die Autorisierung und der Veröffentlichungsauftrag fehlen noch; sie entstehen mit der einen Freigabe für die ganze Pipeline (Backlog ZP6). Veröffentlicht ist nichts.
