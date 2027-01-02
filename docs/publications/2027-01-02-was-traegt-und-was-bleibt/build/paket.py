#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Last step: claim matrix, metadata, notices, revision log, README and manifest of this package. Run after seite.py and
hoerfassung.py. Refuses to write a manifest for a package whose two checks are not bound to its bytes."""
import hashlib, json, pathlib, re, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import seite

P = seite.PACKAGE
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda n: json.loads((P / n).read_text(encoding="utf-8"))
save = lambda n, d: (P / n).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
layout, audio, pdf = load("LAYOUT_QC.json"), load("AUDIO_QC.json"), seite.CONFIG["PDF"]
assert layout["subject"] == {"index_html_sha256": sha(P / "index.html"), "pdf_sha256": sha(pdf)} and all(layout["verdict"].values()), "LAYOUT_QC is not of these bytes"
assert audio["subject"]["mp3_sha256"] == sha(P / "hoerfassung.mp3") and audio["subject"]["spoken_text_sha256"] == sha(P / "hoerfassung.md"), "AUDIO_QC is not of these bytes"
seconds, pages = round(audio["subject"]["seconds"]), layout["pdf"]["pages"]
LICENSE = {"classification": "machine_readable_publication_metadata", "copyright": "Copyright 2027 Ingolf Lohmann", "license": "CC-BY-NC-ND-4.0",
           "license_text_ref": "LICENSES/CC-BY-NC-ND-4.0.txt", "rights_holder": "Ingolf Lohmann"}

S, T, A, I, F, M = "SOURCE_BOUND", "TEXTBOOK", "AUTHOR_THESIS", "INTERPRETATIVE", "FORECAST", "FORMAL_CONDITIONAL"
CLAIMS = [
 (A, "Die einen können was retten, und die anderen müssen gerettet werden.", "Wortlaut von Ingolf Lohmann; keine empirische Einteilung von Menschen.", ["Q1"]),
 (I, "Der Satz lässt sich als Sortierung von Augenblicken statt von Menschen lesen.", "Lesart des Sprachmodells.", []),
 (S, "Wüstenameisen befreien Nestgenossinnen gezielt, fremde Ameisen nicht.", "Laborversuch mit Cataglyphis cursor.", ["L3"]),
 (S, "Ratten öffnen eine Röhre, um einen eingesperrten Käfiggenossen zu befreien.", "Ob sie sich einfühlen, ist nicht entschieden.", ["L2"]),
 (S, "In neun von zehn gefilmten öffentlichen Konflikten griff mindestens ein Umstehender ein.", "219 Aufnahmen aus drei Ländern; gilt für Streit auf offener Straße.", ["L1"]),
 (S, "Nach Herzdruckmassage vor Eintreffen des Rettungsdienstes lebten nach 30 Tagen 10,5 statt 4,0 Prozent.", "Beobachtungsdaten aus Schweden 1990 bis 2011; keine Zufallszuteilung.", ["L8"]),
 (S, "Seerecht verpflichtet dazu, Menschen in Lebensgefahr auf See beizustehen.", "Pflicht der Staaten gegenüber ihren Kapitänen, begrenzt durch ernste Gefahr für Schiff und Leute. Keine Rechtsberatung.", ["Q8", "Q9"]),
 (A, "Zu den Medien gehören auch Luft, Wasser und Lebewesen, insbesondere Menschen.", "Begriffliche These von Ingolf Lohmann.", ["Q1"]),
 (S, "Aristoteles behandelt Luft und Wasser als Medien der Wahrnehmung.", "Gelesen in englischer Übersetzung, in Auszügen.", ["Q2"]),
 (S, "Schall läuft bei 20 Grad in Luft mit 343 und in Süßwasser mit rund 1480 Metern in der Sekunde.", "Lehrbuchtabelle.", ["Q3"]),
 (T, "Unterhalb der Kapazität eines gestörten Kanals lassen sich Fehler beliebig selten machen.", "Kanalcodierungssatz; nach allgemein bekannter Darstellung.", ["L9"]),
 (S, "Auf Twitter verbreiteten sich falsche Nachrichten weiter und schneller als wahre, und zwar durch Menschen.", "Daten von 2006 bis 2017, eine Plattform.", ["L4"]),
 (S, "Mäßig schwache Kontakte führten in einem Berufsnetzwerk am häufigsten zu einer neuen Stelle.", "Zufallsversuche auf einer Plattform; gilt nicht für jedes Netzwerk.", ["L10", "L11"]),
 (S, "Ein Katalysator beschleunigt eine Reaktion, ohne deren Gibbs-Energie zu ändern, und ist Ausgangsstoff und Produkt.", "Definition der IUPAC.", ["Q5", "Q4"]),
 (S, "Ein Enzym beschleunigt eine Reaktion mit 78 Millionen Jahren Halbwertszeit um den Faktor 10 hoch 17.", "Gemessen bei erhöhter Temperatur und auf Raumtemperatur umgerechnet.", ["L5"]),
 (S, "Zwei RNA-Enzyme vervielfältigten einander ohne Eiweiße.", "Laborsystem; kein Lebewesen und kein Beleg für den tatsächlichen Ursprung des Lebens.", ["L12"]),
 (S, "Ohne Seesterne verdrängten Muscheln andere Arten vom Fels; mit den Bewohnern der Muschelbänke nimmt die Vielfalt insgesamt zu.", "Zwei Zählweisen, beide genannt.", ["L13", "L14"]),
 (S, "Städte mit früher Druckerpresse wuchsen von 1500 bis 1600 um 60 Prozent schneller als ähnliche ohne.", "Ökonometrische Schätzung für Europa.", ["L15"]),
 (A, "Der Monolith aus „2001“ ist im ingenieursmäßigen Sinn ein Katalysator für Bewusstseinssprünge.", "Deutung eines fiktionalen Gegenstands durch Ingolf Lohmann.", ["Q1", "Q6"]),
 (S, "Die Planck-Länge beträgt 1,616255 mal 10 hoch minus 35 Meter.", "Rechengröße; kein Nachweis einer kleinsten Länge.", ["Q7", "L17"]),
 (S, "Fast alle Ansätze zur Quantengravitation legen eine begrenzte Auflösbarkeit nahe.", "Übersichtsarbeit; kein bestätigter Ansatz.", ["L6"]),
 (S, "Für die lineare Form einer energieabhängigen Lichtgeschwindigkeit liegt die Schwelle über dem Zehnfachen der Planck-Energie.", "95 Prozent Vertrauensniveau; betrifft bestimmte Modelle, nicht die Körnigkeit des Raums.", ["L7"]),
 (A, "Jedes Planck-Skala-Element im gesamten Universum war, ist und bleibt ein Katalysator.", "These von Ingolf Lohmann, die er als bewiesen versteht. Unbedingt nicht bewiesen, empirisch offen.", ["Q1"]),
 (M, "Ist mindestens ein Element einmal ein Katalysator und sind alle Elemente darin immer gleich, dann war, ist und bleibt jedes eines.", "In Lean 4.19.0 geprüft, ohne Axiome. Ob die Annahmen in der Natur gelten, ist nicht Teil des Beweises.", ["Q1"]),
 (S, "Mensch und KI gemeinsam waren im Durchschnitt besser als Menschen allein, aber schlechter als der jeweils Bessere.", "Metaanalyse von 106 Versuchen von 2020 bis Mitte 2023.", ["L16"]),
 (I, "Was trägt, was löst aus, was bleibt: drei Fragen, die viele Wissensgebiete anschlussfähig machen.", "Ordnungsvorschlag nach einem Auftrag von Ingolf Lohmann; keine Erklärung und keine Theorie.", []),
 (F, "Auch in weiteren Ländern greift bei öffentlichen Konflikten meistens jemand ein.", "Prüfstein im Text.", []),
 (F, "Nachrichten mit sichtbarer Herkunft kommen nach vielen Stationen treuer an.", "Prüfstein im Text.", []),
 (F, "Der Planck-Satz bleibt unentscheidbar, bis ein Element und seine Wirkung messbar benannt sind.", "Prüfstein im Text.", []),
]
known = {k for k, *_ in seite.SOURCES + seite.LITERATURE}
assert all(set(c[3]) <= known for c in CLAIMS)
save("CLAIM_MATRIX.json", {"_license": LICENSE, "schema": "qikvrt_claim_matrix_v2", "publication_id": "qikvrt-was-traegt-und-was-bleibt-20270102-v1", "claim_count": len(CLAIMS), "classes": sorted({c[0] for c in CLAIMS}),
  "claims": [{"claim_id": f"WT-{i:02d}", "statement": s, "classification": c, "boundary": b, "sources": q} for i, (c, s, b, q) in enumerate(CLAIMS, 1)],
  "not_established": ["Keine Begutachtung, keine unabhängige Bestätigung, kein wissenschaftlicher Konsens über die Thesen des Autors.", "Keine Aussage über die Natur aus dem formalen Teil.", "Von den zitierten Arbeiten wurden Zusammenfassungen und Auszüge gelesen, nicht die vollständigen Texte."]})
save("ZENODO_METADATA.json", {"title": "Was trägt und was bleibt – Retter, Medien und Katalysatoren: vom Seil im Wasser bis zur kleinsten Skala der Physik", "upload_type": "publication", "publication_type": "other",
  "publication_date": "2027-01-02", "version": seite.VERSION, "language": "deu", "access_right": "open", "license": "cc-by-nc-nd-4.0", "prereserve_doi": True, "creators": [{"name": "Lohmann, Ingolf"}],
  "description": seite.ABSTRACT + f" Der Datensatz enthält die Lesefassung als PDF mit {pages} Seiten und als eigenständige HTML-Seite, mit Titelbild, Abbildungen, Inhaltsverzeichnis, Glossar und verlinkten Quellen, eine Hörfassung als Text und als Tonaufnahme von rund {round(seconds/60)} Minuten mit synthetischer Stimme sowie eine maschinenlesbare Einordnung jeder Aussage.",
  "keywords": [k.strip() for k in seite.KEYWORDS.split(",")] + ["Wissenschaftskommunikation", "Essay", "Hörfassung"],
  "notes": "Autor und Rechteinhaber: Ingolf Lohmann. Die vier Aussagen und der Auftrag stammen vom Autor; den Text hat das KI-System Claude (Anthropic) ausformuliert, Bilder und Schaubilder hat Claude gezeichnet; im Dokument offengelegt. Die Tonaufnahme ist synthetisch (piper-tts, Stimmmodell de_DE-thorsten-high; Werk Dritter, nicht Teil des Datensatzes). Von den zitierten Arbeiten wurden Zusammenfassungen und Auszüge gelesen. PEER_REVIEW=false; INDEPENDENT_CONFIRMATION=false; SCIENTIFIC_CONSENSUS=false; STATEMENT_ABOUT_NATURE_FROM_FORMAL_PART=false.",
  "related_identifiers": [{"identifier": d, "relation": "references", "scheme": "doi"} for _, _, d in seite.LITERATURE] + [{"identifier": "https://github.com/ingolf-lohmann/qik-vrt/pull/1117", "relation": "isSupplementedBy", "scheme": "url"}]})
(P / "LICENSE_NOTICE.md").write_text(f"""# Rechte an diesem Paket

- **Text des Essays, Hörfassung, alle Bilder und Schaubilder und die maschinenlesbaren Dateien:** vorgesehen ist CC BY-NC-ND 4.0, © 2027 Ingolf Lohmann. Die Entscheidung trifft der Autor mit der Veröffentlichung. Lizenztext: `CC-BY-NC-ND-4.0.txt`.
- **Bilder:** für diesen Text mit eigenem Programmcode gemalt (`build/bilder.py`). Keine Fotos, keine Werke Dritter, keine Filmbilder.
- **Schriften**, in `index.html` und `hoerfassung.html` eingebettet: Bodoni Moda, Source Serif 4 und Archivo Narrow, jeweils unter der SIL Open Font License 1.1.
- **Tonaufnahme** `hoerfassung.mp3`: wie der Text. Synthetisch erzeugt mit piper-tts und dem Stimmmodell `{audio['voice']['model']}` (SHA-256 `{audio['voice']['sha256']}`). Das Stimmmodell ist ein Werk Dritter und nicht Teil des Pakets.
- **Skripte** (`verify_package.py`, `build/*.py`): PolyForm Noncommercial 1.0.0.
- Ein persistenter Identifikator belegt Identität und Unveränderlichkeit der veröffentlichten Bytes. Er belegt weder Begutachtung noch Richtigkeit.
""", encoding="utf-8")
save("REVISION_LOG.json", {"_license": {**LICENSE, "classification": "machine_readable_revision_log"}, "schema": "qikvrt_essay_revision_log_v1", "package": P.name,
  "rule": "Jede Fassung steht hier mit dem Auftrag, der sie ausgelöst hat, und mit ihren Gründen samt Fundstelle. Ein Vorschlag an den Owner, das Paket zu überarbeiten, wird mit seinen Gründen unter open_proposals eingetragen, bevor er dem Owner vorgelegt wird.",
  "revisions": [{"version": "1.0.0", "order": {"when": "2027-01-02T15:17:00+01:00", "by": "Ingolf Lohmann", "verbatim": "Aus dieser Thematik bitte ich auch, ein wissenschaftliches Hochglanzdokument zu machen für Geo oder Spektrum der Wissenschaft und ebenso einen Prosa-Vorleseartikel mit Tonspur in der bereits bekannten Art und Weise und Qualität, inklusive Abstract, Inhaltsverzeichnis, Glossar und verlinkten und ausführlichen Quellenverweisen."},
    "reasons": [{"reason": "Erstfassung zu den vier Aussagen vom 2. Januar 2027.", "evidence": "https://github.com/ingolf-lohmann/qik-vrt/pull/1117"},
                {"reason": "Der Owner verlangte um 15:34 MEZ, noch während der Arbeit, eine Hörfassung von 20 bis 30 Minuten und eine anschlussfähige Schnittmenge mit möglichst vielen Wissensgebieten; daher zwölf weitere Kapitel vor der ersten Ablage.", "evidence": "index.html, Kapitel Die Schnittmenge; AUDIO_QC.json, subject.seconds"}]}],
  "open_proposals": []})
r = audio["result"]
(P / "README.md").write_text(f"""# {seite.TITLE}

Retter, Medien und Katalysatoren: vom Seil im Wasser bis zur kleinsten Skala der Physik. Essay von Ingolf Lohmann, Version {seite.VERSION} vom 2. Januar 2027.

**Stand: Kandidat. Nichts aus diesem Paket ist bei Zenodo hochgeladen oder dort veröffentlicht.**

| Datei | Inhalt |
| --- | --- |
| `{pdf.name}` | Lesefassung als PDF, A4, {pages} Seiten, mit Zusammenfassung, Inhaltsverzeichnis, Glossar und verlinkten Quellen |
| `index.html` | Lesefassung als eigenständige Seite, Schriften und Bilder eingebettet, keine Abrufe bei Dritten |
| `hoerfassung.html` | Hörfassung zum Mitlesen, spielt `hoerfassung.mp3` |
| `hoerfassung.mp3` | Tonaufnahme, synthetische Stimme, {seconds // 60} Minuten {seconds % 60} Sekunden |
| `hoerfassung.md` | Sprechtext, wie er der Stimme vorgelegt wurde |
| `CLAIM_MATRIX.json` | {len(CLAIMS)} Aussagen mit Klasse, Grenze und Quelle |
| `ZENODO_METADATA.json` | Entwurf der Metadaten für den Eintrag |
| `LICENSE_NOTICE.md`, `CC-BY-NC-ND-4.0.txt` | Rechte und Lizenztext |
| `LAYOUT_QC.json`, `AUDIO_QC.json` | Prüfungen der Lesefassung und der Tonspur, an die Bytes gebunden |
| `REVISION_LOG.json` | Fassung mit Auftrag und Gründen |
| `PACKAGE_MANIFEST.json`, `verify_package.py` | Größe und SHA-256 jeder Datei; Prüfung mit `python3 verify_package.py` |

## Was gesichert ist und was These

- Quellengebunden: {sum(c[0] == S for c in CLAIMS)} Aussagen aus {len(seite.LITERATURE)} veröffentlichten Arbeiten und {len(seite.SOURCES)} weiteren Quellen. Gelesen wurden Zusammenfassungen und Auszüge.
- Thesen des Autors: Retten und gerettet werden, Menschen als Medien, der Monolith als Katalysator, der Planck-Satz. Der Autor versteht den Planck-Satz als bewiesen.
- Formal geprüft: nur, aus welchen Annahmen der Planck-Satz folgt (#1117). Ob sie in der Natur gelten, ist offen.
- Nicht beansprucht: Begutachtung, unabhängige Bestätigung, wissenschaftlicher Konsens.

## Mitwirkung

Die vier Aussagen und der Auftrag: Ingolf Lohmann. Ausformulierung, Recherche, Bilder, Tonspur und Paket: Claude (Anthropic), ein KI-Sprachmodell. Alle {audio['coverage']['sentences']} Sätze der fertigen MP3 wurden maschinell zurückgehört; {r['differing_words']} von {audio['coverage']['words']} Wörtern schrieb die Erkennung anders ({r['differing_words_percent']} %), jede Stelle steht in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch.

Werkzeuge: `build/bilder.py`, `build/seite.py`, `build/hoerfassung.py`, `build/paket.py`; gemeinsam mit den anderen Essays `tools/qikvrt_essay_revision.py` und `tools/qikvrt_essay_audio.py`. `bilder.py` nimmt zwei Szenen aus den Zitatbildern vom selben Tag; die fertigen Bilder liegen in `build/bilder/`.

## Vor einer Veröffentlichung

Der Transport nach Zenodo folgt dem für die anderen Essays vorgesehenen Verfahren. Er braucht die Freigabe des Autors für genau diesen zurückgegebenen Kandidaten und einen von Zenodo angenommenen Zugang.
""", encoding="utf-8")
names = sorted([pdf.name, "index.html", "hoerfassung.html", "hoerfassung.md", "hoerfassung.mp3", "CLAIM_MATRIX.json", "ZENODO_METADATA.json", "LICENSE_NOTICE.md", "CC-BY-NC-ND-4.0.txt", "LAYOUT_QC.json", "AUDIO_QC.json", "REVISION_LOG.json", "README.md", "verify_package.py"])
save("PACKAGE_MANIFEST.json", {"_license": LICENSE, "schema": "qikvrt_essay_package_manifest_v1", "publication_id": "qikvrt-was-traegt-und-was-bleibt-20270102-v1", "state": "CANDIDATE_NOT_PUBLISHED", "zenodo": {"published": False, "doi": None}, "revision": seite.VERSION, "note": "build/ wird nicht hochgeladen. LAYOUT_QC.json und AUDIO_QC.json sind an die Bytes von index.html, PDF, hoerfassung.mp3 und hoerfassung.md gebunden.",
  "files": [{"name": n, "bytes": (P / n).stat().st_size, "sha256": sha(P / n)} for n in names]})
check = subprocess.run([sys.executable, "-B", str(P / "verify_package.py")], capture_output=True, text=True)
print(check.stdout.strip(), "| pages", pages, "| seconds", seconds, "| claims", len(CLAIMS)); sys.exit(check.returncode)
