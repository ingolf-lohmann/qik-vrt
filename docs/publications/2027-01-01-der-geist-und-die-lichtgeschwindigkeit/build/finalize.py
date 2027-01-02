#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Last step of a revision (1.2.0 now; written for 1.1.0): README, metadata and manifest say what the package now holds. Run after revise.py
and hoerfassung.py. Refuses to write a manifest for a package whose two checks are not bound to its bytes."""
import hashlib, json, pathlib, re, subprocess, sys

PACKAGE = pathlib.Path(__file__).resolve().parent.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
layout = json.loads((PACKAGE / "LAYOUT_QC.json").read_text(encoding="utf-8"))
audio = json.loads((PACKAGE / "AUDIO_QC.json").read_text(encoding="utf-8"))
pdf = PACKAGE / "Der_Geist_und_die_Lichtgeschwindigkeit_2027-01-01.pdf"
assert layout["subject"] == {"index_html_sha256": sha(PACKAGE / "index.html"), "pdf_sha256": sha(pdf)}, "LAYOUT_QC is not of these bytes"
assert all(layout["verdict"].values()), layout["verdict"]
assert audio["subject"]["mp3_sha256"] == sha(PACKAGE / "hoerfassung.mp3") and audio["subject"]["spoken_text_sha256"] == sha(PACKAGE / "hoerfassung.md"), "AUDIO_QC is not of these bytes"
seconds = round(audio["subject"]["seconds"])
pages = layout["pdf"]["pages"]

readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
readme = re.sub(r"Version 1\.\d+\.\d+ vom \d+\. Januar 2027[^.]*\.", "Version 1.2.0 vom 2. Januar 2027; der Essay ist vom 1. Januar 2027.", readme, count=1)
readme = re.sub(r"Lesefassung als PDF, A4, \d+ Seiten[^|]*\|", f"Lesefassung als PDF, A4, {pages} Seiten, mit Inhaltsverzeichnis, Glossar und Literaturverweisen |", readme, count=1)
readme = re.sub(r"Tonaufnahme, synthetische Stimme, [^|]*\|", f"Tonaufnahme, synthetische Stimme, {seconds // 60} Minuten {seconds % 60} Sekunden |", readme, count=1)
rows = ("| `LAYOUT_QC.json` | Prüfung der Lesefassung: Titelseite auf einer Seite unter vier Druckbedingungen und in sieben Bildschirmgrößen, Seitenzahlen des Inhaltsverzeichnisses |\n"
        "| `AUDIO_QC.json` | Prüfung der Tonspur: jeder Satz der fertigen MP3 maschinell zurückgehört, mit jeder Abweichung |\n")
if "LAYOUT_QC.json" not in readme:
    readme = readme.replace("| `PACKAGE_MANIFEST.json`, `verify_package.py` |", rows + "| `PACKAGE_MANIFEST.json`, `verify_package.py` |", 1)
old_mitwirkung = re.search(r"Die Aussprache der Tonspur wurde [^\n]*", readme)
new_mitwirkung = (f"Fassung 1.1.0 (Owner, 01.01.2027, 22:31 bis 22:45 MEZ: Titelseite lief über zwei Seiten, kein Inhaltsverzeichnis, Literaturverweise, Tonspur stellenweise unverständlich): "
                  f"Die Tonspur ist neu gesprochen. Alle {audio['coverage']['sentences']} Sätze der fertigen MP3 wurden maschinell zurückgehört; "
                  f"{audio['result']['differing_words']} von {audio['coverage']['words']} Wörtern schrieb die Erkennung anders ({audio['result']['differing_words_percent']} %), "
                  f"jede Stelle steht in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch. Die Werkzeuge der Revision liegen in `build/`; die Quellen der Fassung 1.0.0 lagen dem Paket nicht bei.")
assert old_mitwirkung or "Fassung 1.1.0 (Owner" in readme
if old_mitwirkung:
    readme = readme.replace(old_mitwirkung.group(0), new_mitwirkung, 1)
note_120 = (f"Fassung 1.2.0 (Owner, 02.01.2027, 12:07 MEZ; Gründe in `REVISION_LOG.json`): Die Tonspur ist erneut gesprochen, schwierige Sätze bis zu {1 + audio['voice']['retakes_allowed']}-mal, "
            f"und mit den unveränderten Dateien der Erkennung zurückgehört: {audio['result']['differing_words']} von {audio['coverage']['words']} Wörtern schrieb sie anders "
            f"({audio['result']['differing_words_percent']} %; in 1.1.0 waren es 24). Das Glossar nennt die sieben Sätze, auf die sich der Text beruft; die Hörfassung 1.1.0 nannte dort fünf. Gehört hat eine Maschine, kein Mensch.")
readme = re.sub(r"\nFassung 1\.2\.0 \(Owner[^\n]*\n", "\n", readme)
readme = readme.replace("\n## Vor einer Veröffentlichung", "\n" + note_120 + "\n\n## Vor einer Veröffentlichung", 1)
if "REVISION_LOG.json" not in readme:
    readme = readme.replace("| `PACKAGE_MANIFEST.json`, `verify_package.py` |", "| `REVISION_LOG.json` | Jede Fassung mit ihrem Auftrag und ihren Gründen; Vorschläge an den Autor mit Gründen |\n| `PACKAGE_MANIFEST.json`, `verify_package.py` |", 1)
(PACKAGE / "README.md").write_text(readme, encoding="utf-8")

meta = json.loads((PACKAGE / "ZENODO_METADATA.json").read_text(encoding="utf-8"))
meta["version"] = "1.2.0"
(PACKAGE / "ZENODO_METADATA.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

manifest = json.loads((PACKAGE / "PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
names = sorted({e["name"] for e in manifest["files"]} | {"LAYOUT_QC.json", "AUDIO_QC.json", "REVISION_LOG.json"})
manifest["revision"] = "1.2.0"
manifest["note"] = "build/ wird nicht hochgeladen. LAYOUT_QC.json und AUDIO_QC.json sind an die Bytes von index.html, PDF, hoerfassung.mp3 und hoerfassung.md gebunden."
manifest["files"] = [{"name": n, "bytes": (PACKAGE / n).stat().st_size, "sha256": sha(PACKAGE / n)} for n in names]
(PACKAGE / "PACKAGE_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
check = subprocess.run([sys.executable, "-B", str(PACKAGE / "verify_package.py")], capture_output=True, text=True)
print(check.stdout.strip(), "| pages", pages, "| seconds", seconds)
sys.exit(check.returncode)
