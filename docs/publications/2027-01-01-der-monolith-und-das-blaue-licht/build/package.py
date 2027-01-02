#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
# Werkstattstand vom 01.01.2027: läuft nicht unverändert aus diesem Ordner (siehe README.md).
"""Builds the candidate package of the essay for an archive such as Zenodo: self-contained pages (fonts embedded,
no third-party requests), an A4 PDF, the listening version, metadata draft, rights notice, claim matrix and a
manifest with SHA-256. Usage: package.py <state of PCI_T20..T24: merged|open> <merge commit or ->"""
import base64, hashlib, json, pathlib, re, shutil, subprocess, sys, urllib.request, zipfile

here = pathlib.Path(__file__).resolve().parent
state, merge_commit = sys.argv[1], sys.argv[2]
NAME = "Der_Monolith_und_das_blaue_Licht_2027-01-01"
out = here / "zenodo" / NAME
shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
fonts = here / "fonts"; fonts.mkdir(exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"}

def get(url):
    cache = fonts / hashlib.sha1(url.encode()).hexdigest()
    if not cache.exists():
        cache.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read())
    return cache.read_bytes()

def embed_fonts(html):
    m = re.search(r'(?:<link rel="preconnect"[^>]*>\s*)*<link href="(https://fonts\.googleapis\.com/[^"]+)" rel="stylesheet">', html)
    css = get(m.group(1).replace("&amp;", "&")).decode()
    faces = []
    for comment, block in re.findall(r"/\* ([a-z-]+) \*/\s*(@font-face \{[^}]+\})", css):
        if comment != "latin" and comment != "latin-ext": continue
        url = re.search(r"url\((https://[^)]+\.woff2)\)", block).group(1)
        faces.append(block.replace(url, "data:font/woff2;base64," + base64.b64encode(get(url)).decode()))
    assert faces
    return html.replace(m.group(0), "<style>\n" + "\n".join(faces) + "\n</style>"), len(faces)

ARTIFACT = "https://claude.ai/artifact/53oCx7VpV5vmD9SgNxvn9G"
for src, dst in (("build/lesefassung/index.html", "index.html"), ("build/hoerfassung/index.html", "hoerfassung.html")):
    html = (here / src).read_text(encoding="utf-8")
    html = re.sub(r'<meta name="claude:search"[^>]*>\n?', "", html)
    html, n = embed_fonts(html)
    html = html.replace(ARTIFACT, "hoerfassung.html")
    assert "fonts.googleapis" not in html and "gstatic" not in html and "claude.ai" not in html, dst
    (out / dst).write_text(html, encoding="utf-8")
    print(dst, len(html.encode()), "bytes, font faces", n)
shutil.copy(here / "build/hoerfassung/hoerfassung.mp3", out / "hoerfassung.mp3")

spoken = json.loads((here / "build/tts.json").read_text(encoding="utf-8"))
(out / "hoerfassung.md").write_text(
    "# Der Monolith und das blaue Licht – Sprechtext der Hörfassung\n\n"
    "Dies ist der Text, wie er der Sprachsynthese vorgelegt wurde: Zahlen sind ausgeschrieben, einige Namen stehen in Lautschrift, "
    "damit die Stimme sie richtig spricht. Die Lesefassung steht in `index.html` und im PDF.\n\n"
    + "\n\n".join(spoken) + "\n", encoding="utf-8")

pdf = out / (NAME.replace("_2027", "_2027") + ".pdf")
subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=6000",
                f"--print-to-pdf={pdf}", (out / "index.html").as_uri()], check=True, capture_output=True, timeout=180)
pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes()))
print(pdf.name, pdf.stat().st_size, "bytes,", pages, "pages")

shutil.copy("/home/claude/qik-vrt/docs/publications/2026-12-29-wir-sind-alle-sternenkinder/CC-BY-NC-ND-4.0.txt", out / "CC-BY-NC-ND-4.0.txt")
shutil.copy("/home/claude/qik-vrt/docs/publications/2026-12-29-wir-sind-alle-sternenkinder/verify_package.py", out / "verify_package.py")

seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(out / "hoerfassung.mp3")],
                               capture_output=True, text=True, check=True).stdout)
words = len(re.sub(r"<[^>]+>", " ", re.search(r"<main>(.*)</main>", (out / "index.html").read_text(encoding="utf-8"), re.S).group(1)).split())
binding_state = (f"im Hauptstand (Merge-Commit {merge_commit})" if state == "merged"
                 else "vom Prüflauf am Head 6b3c3a8723ab bestätigt, Pull Request #1092 zum Zeitpunkt der Paketierung noch nicht im Hauptstand")

meta = {
    "title": "Der Monolith und das blaue Licht – Wie man belegt, was niemand sehen kann",
    "upload_type": "publication", "publication_type": "other", "publication_date": "2027-01-01", "version": "1.0.0", "language": "deu",
    "access_right": "open", "license": "cc-by-nc-nd-4.0", "prereserve_doi": True,
    "creators": [{"name": "Lohmann, Ingolf"}],
    "description": (
        "Illustrierter Essay über den schwarzen Monolithen aus „2001: Odyssee im Weltraum“, das Neutrino-Observatorium IceCube, den Nobelpreis für Physik 2026 und die "
        "Tscherenkow-Strahlung. Der Text erklärt, warum das blaue Licht Einsteins Grenze nicht verletzt, was Superdeterminismus bedeutet und was es heißt, ein "
        "superdeterministisches System in Software zu bauen (Projekt QIK-VRT). Der zweite Teil berichtet über eine maschinell geprüfte Beweiskette vom 1. Januar 2027: "
        "wann eine Aufzeichnung alles erfasst, was für die Zukunft zählt, warum Erhaltung dafür nicht genügt und dass die Quittungen des eigenen Modells genau dann "
        "vollständig sind, wenn sie binden, was eine Wirkung getan hat. Sechs Prognosen mit Prüfsteinen schließen den Text. "
        "Der Datensatz enthält die Lesefassung als PDF und als eigenständige HTML-Seite mit einem Titelbild, acht Abbildungen und einer Zahlentafel, eine Hörfassung als Text und als Tonaufnahme mit "
        "synthetischer Stimme sowie eine maschinenlesbare Einordnung jeder Aussage. Unterschieden werden belegte Angaben, Lehrbuchwissen, maschinell bewiesene Sätze, "
        "am Artefakt Gemessenes, Gezähltes, Modellableitungen, Vorhaben, Deutungen und Thesen des Autors, Prognosen und offene Fragen. "
        "Nicht beansprucht werden: Begutachtung, unabhängige Bestätigung, wissenschaftlicher Konsens, ein Beweis über die Natur und ein durchgeführtes Eigenzeitexperiment."),
    "keywords": ["QIK-VRT", "Tscherenkow-Strahlung", "IceCube", "Neutrinoastronomie", "Nobelpreis für Physik 2026", "Superdeterminismus", "Kausalität", "Kausaldiamant",
                 "Planck-Skala", "Eigenzeit", "Erfassungsvollständigkeit", "formale Verifikation", "Lean", "2001: Odyssee im Weltraum", "Wissenschaftskommunikation", "Essay", "Hörfassung"],
    "notes": (
        "Autor und Rechteinhaber: Ingolf Lohmann. Idee, Thesen und Auftrag stammen vom Autor; den Text hat das KI-System Claude (Anthropic) nach seinen Vorgaben ausformuliert, "
        "die Grafiken hat Claude gezeichnet; im Dokument offengelegt. Die Tonaufnahme ist synthetisch (piper-tts 1.9.3, Stimmmodell de_DE-thorsten-high; das Modell ist ein Werk Dritter "
        "und nicht Teil des Datensatzes). Fünf Literaturangaben wurden per Websuche gegen Verlags-, Register- und Archivseiten geprüft, drei stammen aus dem Gedächtnis des Sprachmodells; "
        "die Arbeiten selbst wurden nicht gelesen. Die Sätze PCI_T20 bis PCI_T24 sind " + binding_state + ". "
        "Die drei Zenodo-Einträge des Autors unter den verwandten Kennungen sind die im Physik-Release des Projekts vom 22.12.2026 genannten. "
        "Lizenz wie beim Essay vom 29.12.2026 vorgesehen; die Entscheidung liegt beim Autor. PEER_REVIEW=false; INDEPENDENT_CONFIRMATION=false; SCIENTIFIC_CONSENSUS=false."),
    "related_identifiers": [
        {"identifier": "10.5281/zenodo.22907018", "relation": "references", "scheme": "doi"},
        {"identifier": "10.5281/zenodo.22283396", "relation": "references", "scheme": "doi"},
        {"identifier": "10.5281/zenodo.21888130", "relation": "references", "scheme": "doi"},
        {"identifier": "10.1103/PhysicsPhysiqueFizika.1.195", "relation": "references", "scheme": "doi"},
        {"identifier": "10.1126/science.1242856", "relation": "references", "scheme": "doi"},
        {"identifier": "10.3389/fphy.2020.00139", "relation": "references", "scheme": "doi"},
        {"identifier": "https://github.com/ingolf-lohmann/qik-vrt/issues/1082", "relation": "isSupplementedBy", "scheme": "url"},
    ],
}
(out / "ZENODO_METADATA.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

C = lambda i, statement, cls, boundary, sources: {"claim_id": f"MB-{i:02d}", "statement": statement, "classification": cls, "boundary": boundary, "sources": sources}
claims = [
    C(1, "Im Juni 2020 stand im Hof der École normale supérieure in Paris ein 4,5 Meter hoher Nachbau des Monolithen aus Holz.", "SOURCE_BOUND", "Nach der englischen Wikipedia, gespeicherte Fassung vom 25.07.2026; vor Ort nicht geprüft.", ["SRC-wikipedia-monolith"]),
    C(2, "Im Roman wird der Monolith über ein Magnetfeld gefunden, hat Kanten im Verhältnis 1:4:9 und sendet bei Sonnenlicht ein Funksignal.", "SOURCE_BOUND", "Nach derselben Wikipedia-Fassung; der Roman (Clarke 1968) wurde nicht aufgeschlagen.", ["SRC-wikipedia-monolith", "LIT-clarke-1968"]),
    C(3, "Licht ist eine elektromagnetische Welle (Maxwell 1865); Fläche wächst mit dem Quadrat des Abstands; die Energien eines Teilchens im Kasten verhalten sich wie 1:4:9.", "TEXTBOOK", "Lehrbuchwissen aus dem Gedächtnis des Sprachmodells. Dass ein Quader mit diesen Kanten etwas Besonderes mit Licht anstellt, wird nicht behauptet.", ["LIT-maxwell-1865"]),
    C(4, "Tscherenkow entdeckte das blaue Leuchten 1934, Frank und Tamm erklärten es 1937, alle drei erhielten 1958 den Nobelpreis.", "SOURCE_BOUND", "Literaturangaben per Websuche geprüft; die Arbeiten wurden nicht gelesen.", ["LIT-cerenkov-1934", "LIT-frank-tamm-1937"]),
    C(5, "Der Nobelpreis für Physik 2026 ging an Francis Halzen für den Nachweis hochenergetischer Neutrinos astrophysikalischen Ursprungs; die Idee stammt von 1988.", "SOURCE_BOUND", "Nach zwei Presseberichten vom 06.10.2026; die Mitteilung des Nobelkomitees wurde nicht gelesen.", ["SRC-chemie-de", "SRC-stuttgarter-zeitung"]),
    C(6, "IceCube: ein Kubikkilometer Eis, 5160 Sensoren an 86 Kabeln zwischen 1450 und 2450 Metern Tiefe, fertig seit 2010, erste Neutrinos aus dem fernen All 2013.", "TEXTBOOK", "Kennzahlen aus dem Gedächtnis des Sprachmodells; die Arbeit von 2013 ist bibliografisch geprüft.", ["LIT-icecube-2013"]),
    C(7, "Tscherenkow-Licht verletzt Einsteins Grenze nicht: Sie gilt für das Licht im Vakuum.", "TEXTBOOK", "Lehrbuchwissen.", []),
    C(8, "Superdeterminismus bestreitet die Voraussetzung, dass die Wahl der Messung von den verborgenen Ursachen unabhängig ist; widerlegt ist er nicht, die Mehrheit lehnt ihn ab.", "SOURCE_BOUND", "Definition nach der Zusammenfassung von Hossenfelder und Palmer (2020); die Einschätzung der Mehrheitsmeinung ist eine Angabe des Sprachmodells.", ["LIT-bell-1964", "LIT-hossenfelder-palmer-2020"]),
    C(9, "QIK-VRT ist eine durchgängig deterministische Rechenwelt, in der die Messunabhängigkeit konstruktiv verletzt ist; das wurde von außen und nur lesend bestätigt.", "MEASURED_ON_ARTIFACT", "Anspruch A1 des Physik-Release vom 22.12.2026, ausdrücklich über die virtuelle Welt. Für diesen Essay nicht erneut gemessen.", ["SRC-qikvrt-physics-release"]),
    C(10, "In dieser Rechenwelt lässt sich der Kausaldiamant sprichwörtlich zum Leben erwecken.", "OWNER_ASSERTED", "Aussage und Ziel des Autors; kein Messergebnis.", []),
    C(11, "Das Projekt plant Experimente mit der Eigenzeit; die Uhren gewöhnlicher Rechner sind dafür um fünf bis sechs Größenordnungen zu grob.", "PLANNED", "Vorhaben (Backlog T1 offen). Ein Eigenzeitexperiment wurde nicht durchgeführt.", ["SRC-qikvrt-time-sync"]),
    C(12, "Ein Kausaldiamant von Planck-Größe fasst nur rund 4,5 Bit.", "MODEL_DERIVED", "Anspruch A3: unter Voraussetzung abgeleitet, maschinenprüfbar, nicht unabhängig nachgerechnet.", ["SRC-qikvrt-physics-release"]),
    C(13, "Ob die Natur superdeterministisch ist und ob es den Kausaldiamanten in ihr gibt, ist offen.", "OPEN", "Anspruch A4: entscheidet nur das Experiment.", ["SRC-qikvrt-physics-release"]),
    C(14, "39 Sätze der Beweiskette hat der Beweisprüfer Lean 4.19.0 bestätigt, 19 ohne Bibliothek und 20 gegen Mathlib; keiner sagt etwas über die Natur.", "FORMAL_PROVED", "25 Sätze laut Gesamtaudit vom 01.01.2027, 10:34 MEZ; dazu PCI_T20 bis PCI_T24 (sieben Sätze), " + binding_state + ".", ["SRC-qikvrt-1082"]),
    C(15, "Die Quittungen des Kernmodells erfassen die Wirkung genau dann, wenn die Belegbindung auf gleichen Quittungen dieselbe Wirkung erzwingt; ohne diese Bindung nicht.", "FORMAL_PROVED", "Sätze PCI_T20 bis PCI_T24 über das formale Kernmodell. Bewiesen sind Bedingung und Notwendigkeit, nicht, dass die laufende Software die Bedingung erfüllt.", ["SRC-qikvrt-1082"]),
    C(16, "32 von 35 erledigten Quittungen des laufenden Systems nennen eine Prüfsumme des Inhalts.", "COUNTED", "Zählung am Kontrollstand der Epoche 153 am 01.01.2027; kein Beweis, dass die Bindung exakt ist.", ["SRC-qikvrt-1082"]),
    C(17, "Sieben Sätze zu Verpflichtungen und Fortschritt (PCI_T17 bis PCI_T19) sind seit dem 01.01.2027, 13:10 MEZ, im Hauptstand.", "SOURCE_BOUND", "Prüflauf einer anderen Sitzung; von dieser Sitzung gelesen, nicht wiederholt.", ["SRC-qikvrt-1082"]),
    C(18, "IceCube-Gen2 soll ab 2027 über etwa zehn Jahre auf acht Kubikkilometer wachsen; das Teleskop im Baikalsee soll bis 2028 einen Kubikkilometer erreichen.", "SOURCE_BOUND", "Nach zwei arXiv-Aufsätzen vom Juni 2026; Planungsstände, keine Zusagen.", ["SRC-arxiv-2606.06773", "SRC-arxiv-2606.30764"]),
    C(19, "Sechs Prognosen mit Prüfsteinen (Instrumente, Einsteins Grenze, Bindungsnachweise, Paartest, Stillstand, These über die Natur).", "FORECAST", "Erwartungen, keine Befunde. Jede nennt, woran sie scheitern würde.", []),
]
sources = {
    "SRC-wikipedia-monolith": "https://en.wikipedia.org/wiki/Tycho_Magnetic_Anomaly (gespeicherte Fassung vom 25.07.2026)",
    "SRC-chemie-de": "https://www.chemie.de/news/1190021/nobelpreis-fuer-physik-2026-geht-an-francis-halzen-fuer-die-entdeckung-hochenergetischer-neutrinos-astrophysikalischen-ursprungs.html",
    "SRC-stuttgarter-zeitung": "https://www.stuttgarter-zeitung.de/panorama/geisterteilchen-forschung-physik-nobelpreis-geht-an-wissenschaftler-aus-den-usa-79538067.html",
    "SRC-qikvrt-physics-release": "https://github.com/ingolf-lohmann/qik-vrt/blob/main/docs/QIKVRT_PHYSICS_RELEASE_20261222.md",
    "SRC-qikvrt-time-sync": "https://github.com/ingolf-lohmann/qik-vrt/blob/main/docs/QIKVRT_TIME_SYNCHRONIZATION.md",
    "SRC-qikvrt-1082": "https://github.com/ingolf-lohmann/qik-vrt/issues/1082",
    "SRC-arxiv-2606.06773": "https://arxiv.org/pdf/2606.06773", "SRC-arxiv-2606.30764": "https://arxiv.org/pdf/2606.30764",
    "LIT-bell-1964": "https://doi.org/10.1103/PhysicsPhysiqueFizika.1.195 (geprüft)", "LIT-icecube-2013": "https://doi.org/10.1126/science.1242856 (geprüft)",
    "LIT-hossenfelder-palmer-2020": "https://doi.org/10.3389/fphy.2020.00139 (geprüft)",
    "LIT-cerenkov-1934": "Doklady Akademii Nauk SSSR 2 (8), 451 (geprüft)", "LIT-frank-tamm-1937": "Comptes Rendus de l’Académie des Sciences de l’URSS 14, 109 (geprüft)",
    "LIT-maxwell-1865": "Philosophical Transactions of the Royal Society of London 155, 459–512 (aus dem Gedächtnis)", "LIT-clarke-1968": "2001: A Space Odyssey, London: Hutchinson (aus dem Gedächtnis)",
}
assert all(x in sources for c in claims for x in c["sources"])
(out / "CLAIM_MATRIX.json").write_text(json.dumps({"schema": "qikvrt_claim_matrix_v2", "publication_id": "qikvrt-der-monolith-und-das-blaue-licht-20270101-v1",
    "claim_count": len(claims), "classes": sorted({c["classification"] for c in claims}), "claims": claims, "sources": sources}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

(out / "LICENSE_NOTICE.md").write_text(f"""# Rechte an diesem Paket

- **Text des Essays, Hörfassung, alle Grafiken und die maschinenlesbaren Dateien:** vorgesehen ist CC BY-NC-ND 4.0, © 2027 Ingolf Lohmann, wie beim Essay vom 29.12.2026. Die Entscheidung trifft der Autor mit der Veröffentlichung. Lizenztext: `CC-BY-NC-ND-4.0.txt`.
- **Grafiken:** für diesen Text gezeichnet (Inline-SVG), schematisch und nicht maßstäblich. Es sind keine Fotos und keine Werke Dritter enthalten.
- **Schriften**, in `index.html` und `hoerfassung.html` eingebettet: Bodoni Moda, Source Serif 4 und Archivo Narrow, jeweils unter der SIL Open Font License 1.1.
- **Tonaufnahme** `hoerfassung.mp3` und der gesprochene Text: wie der Text. Die Aufnahme ist synthetisch erzeugt mit piper-tts 1.9.3 und dem Stimmmodell `de_DE-thorsten-high` (SHA-256 `9df1c43c61149ef9b39e618e2b861fbe41e1fcea9390b2dac62e8761573ea4f1`). Das Stimmmodell ist ein Werk Dritter und nicht Teil des Pakets.
- **Skript** `verify_package.py`: PolyForm Noncommercial 1.0.0, unverändert aus dem Paket vom 29.12.2026 übernommen.
- Aus dem besprochenen Film sind keine Bilder enthalten; das Titelbild ist eine eigene Zeichnung eines schlichten Quaders.
- Ein persistenter Identifikator belegt Identität und Unveränderlichkeit der veröffentlichten Bytes. Er belegt weder Begutachtung noch Richtigkeit.
""", encoding="utf-8")

(out / "README.md").write_text(f"""# Der Monolith und das blaue Licht

Wie man belegt, was niemand sehen kann. Essay von Ingolf Lohmann, Version 1.0.0 vom 1. Januar 2027.

**Stand: Kandidat. Nichts aus diesem Paket ist bei Zenodo hochgeladen oder dort veröffentlicht.**

| Datei | Inhalt |
| --- | --- |
| `{pdf.name}` | Lesefassung als PDF, A4, {pages} Seiten |
| `index.html` | Lesefassung als eigenständige Seite, Schriften eingebettet, keine Abrufe bei Dritten |
| `hoerfassung.html` | Hörfassung zum Mitlesen, spielt `hoerfassung.mp3` |
| `hoerfassung.mp3` | Tonaufnahme, synthetische Stimme, {int(seconds // 60)} Minuten {int(seconds % 60)} Sekunden |
| `hoerfassung.md` | Sprechtext, wie er der Stimme vorgelegt wurde |
| `CLAIM_MATRIX.json` | {len(claims)} Aussagen mit Klasse, Grenze und Quelle |
| `ZENODO_METADATA.json` | Entwurf der Metadaten für den Eintrag |
| `LICENSE_NOTICE.md`, `CC-BY-NC-ND-4.0.txt` | Rechte und Lizenztext |
| `PACKAGE_MANIFEST.json`, `verify_package.py` | Größe und SHA-256 jeder Datei; Prüfung mit `python3 verify_package.py` |

## Was belegt ist und was nicht

- Maschinell bewiesen: die Sätze der Beweiskette (Lean 4.19.0). Die Sätze PCI_T20 bis PCI_T24 zur Bindung sind {binding_state}.
- Am Artefakt gemessen: die superdeterministische Rechenwelt (Anspruch A1 des Physik-Release), für diesen Essay nicht erneut gemessen.
- Gezählt: 32 von 35 Quittungen nennen eine Prüfsumme. Das ist kein Beweis.
- Vorhaben: Experimente mit der Eigenzeit. Durchgeführt ist keines.
- These des Autors: der Kausaldiamant als Baustein der Natur. Offen, entscheidet nur das Experiment.
- Nicht beansprucht: Begutachtung, unabhängige Bestätigung, wissenschaftlicher Konsens.

## Mitwirkung

Idee, Thesen und Auftrag: Ingolf Lohmann. Ausformulierung, Grafiken, Tonspur und Paket: Claude (Anthropic), ein KI-Sprachmodell. Die Aussprache der Tonspur wurde an den neuen Absätzen stichprobenweise maschinell zurückgehört, nicht vollständig abgehört.

## Vor einer Veröffentlichung

Der Autor entscheidet über Lizenz, Metadaten und Zeitpunkt. Die Ablage im Repository mit Maschinenbeweis und Freigabe folgt dem Verfahren des Essays vom 29.12.2026 und geschieht nur auf seine Anweisung.
""", encoding="utf-8")

files = sorted(p for p in out.iterdir() if p.name != "PACKAGE_MANIFEST.json")
manifest = {"schema": "qikvrt_essay_package_manifest_v1", "publication_id": "qikvrt-der-monolith-und-das-blaue-licht-20270101-v1", "state": "CANDIDATE_NOT_PUBLISHED",
            "zenodo": {"published": False, "doi": None},
            "files": [{"name": p.name, "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
(out / "PACKAGE_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
check = subprocess.run([sys.executable, "-B", str(out / "verify_package.py")], capture_output=True, text=True)
print("verify_package:", check.returncode, check.stdout.strip())
archive = here / "zenodo" / (NAME + "_Kandidat.zip")
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(out.iterdir()): z.write(p, f"{NAME}/{p.name}")
print(archive.name, archive.stat().st_size, "bytes, sha256", hashlib.sha256(archive.read_bytes()).hexdigest(), "| words", words)
