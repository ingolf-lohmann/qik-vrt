# Wir sind alle Sternenkinder

Essay von Ingolf Lohmann, 29. Dezember 2026. Persistiert auf Anweisung des Owners vom 29.12.2026, 16:21 MEZ (OWNER_ASSERTED, im Chat): „Persistiere nun den Hochglanzartikel und den Vorleseartikel und auch die Audiodatei im QIK-VRT-Repository und bereite zugleich auch ihre Veröffentlichung auf Zenodo“.

## Inhalt

| Datei | Was sie ist |
| --- | --- |
| `index.html` mit fünf `.jpg` | Lesefassung als Magazinstrecke: Text, fünf Fotos, sieben Grafiken, Einordnung, Quellen, Glossar. Schriften sind eingebettet; die Seite lädt nichts von fremden Servern. |
| `Wir_sind_alle_Sternenkinder_2026-12-29.pdf` | Dieselbe Lesefassung als PDF (A4, 28 Seiten) mit anklickbaren Links. |
| `hoerfassung.md` | Vorlesetext. Fotos, Grafiken, Glossar und Quellen sind in Worten beschrieben. |
| `hoerfassung.html` | Derselbe Text als Seite mit Abspieler. |
| `hoerfassung.mp3` | Tonaufnahme, rund 34 Minuten, synthetische Stimme. |
| `CLAIM_MATRIX.json`, `SOURCE_EVIDENCE_BINDINGS.json`, `EVIDENCE_READBACK.json`, `BOUNDARY_TESTS.json` | 15 Aussagen mit Einordnung, Quelle, Beleg und Grenze; was nicht belegt ist. |
| `MACHINE_PROOF_BUNDLE.json`, `PREPUBLICATION_RETURN_RECEIPT.json` | Prüfbündel und Quittung über die Rückgabe des Kandidaten an den Autor. |
| `OWNER_DECISION_PROVENANCE.json`, `OWNER_ZENODO_AUTHORIZATION.json`, `publish-request.json` | Wortlaut der Entscheidung des Owners, ihre Bindung an die Dateien und der Auftrag an den Publisher. Diese drei werden nicht hochgeladen. |
| `ZENODO_METADATA.json` | Entwurf der Zenodo-Metadaten. |
| `CC-BY-NC-ND-4.0.txt` | Lizenztext. |
| `PACKAGE_MANIFEST.json`, `verify_package.py` | Größe und SHA-256 jeder Datei; `python3 verify_package.py` prüft sie. |
| `LICENSE_NOTICE.md` | Rechte, getrennt nach Text, Fotos, Schriften, Ton und Skripten. |
| `build/` | Werkstattstand der Skripte, mit denen Seite, Hörfassung und Einbettung erzeugt wurden, und der Sprechtext für die Stimme. |

## Herkunft

- Idee, These und Ausgangstext: Ingolf Lohmann (vom Owner am 29.12.2026 als Datei übermittelt, mit einem einleitenden Satz von ChatGPT).
- Redaktion, Grafiken, Glossar, Hörfassung und dieses Paket: eine Claude-Chat-Sitzung (Mirror) auf Anweisung des Owners. Der Owner hat die Fassung im Chat gelesen („Ja, das gefällt mir sehr gut“) und Ergänzungen angeordnet: Name ausschreiben, Monolith, virtuelle Raumzeit, Weltformel des Bewusstseins, Vorstellungskraft und Fantasie, Glossar, Links.
- Formulierungen der Sitzung, nicht des Owners: die Abgrenzung von Vorstellungskraft und Fantasie, die Erläuterung von QIK als „drei Größen, aus denen das Modell Ereignisse aufbaut“ und von VRT als „Zugang zu einer virtuellen Wirklichkeit“. Der Owner wurde darauf hingewiesen.

## Grenzen

- Die Aussagen zu virtueller Raumzeit und zur „Weltformel des Bewusstseins“ sind Forschungsbehauptungen des Autors. Sie sind nicht begutachtet und nicht unabhängig bestätigt. Der Essay sagt das selbst, entsprechend Abschnitt 2 und 10 von `docs/AI_BOOTSTRAP_KNOWLEDGE_CORPUS.md`.
- Literaturangaben und Zahlen stammen aus dem Wissen der Sitzung. Sieben von acht DOI der Erstfassung wurden im Register nachgeschlagen; die Arbeiten selbst wurden nicht geöffnet.
- Die Tonaufnahme wurde an drei Stellen durch Rückumwandlung in Text geprüft und nicht vollständig abgehört.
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
