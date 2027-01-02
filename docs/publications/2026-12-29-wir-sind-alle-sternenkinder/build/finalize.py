#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Last step of revision 1.1.0: README, metadata and manifest say what the package now holds. Run after revision.py
and hoerfassung.py. Refuses to write a manifest for a package whose two checks are not bound to its bytes."""
import hashlib, json, pathlib, re, subprocess, sys

PACKAGE = pathlib.Path(__file__).resolve().parent.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
layout = json.loads((PACKAGE / "LAYOUT_QC.json").read_text(encoding="utf-8"))
audio = json.loads((PACKAGE / "AUDIO_QC.json").read_text(encoding="utf-8"))
pdf = PACKAGE / "Wir_sind_alle_Sternenkinder_2026-12-29.pdf"
assert layout["subject"] == {"index_html_sha256": sha(PACKAGE / "index.html"), "pdf_sha256": sha(pdf)}, "LAYOUT_QC is not of these bytes"
assert all(layout["verdict"].values()), layout["verdict"]
assert audio["subject"]["mp3_sha256"] == sha(PACKAGE / "hoerfassung.mp3") and audio["subject"]["spoken_text_sha256"] == sha(PACKAGE / "hoerfassung.md"), "AUDIO_QC is not of these bytes"
seconds, pages = round(audio["subject"]["seconds"]), layout["pdf"]["pages"]

readme = (PACKAGE / "README.md").read_text(encoding="utf-8")


def once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1 or new in text, old[:60]
    return text.replace(old, new) if old in text else text


readme = once(readme, "Essay von Ingolf Lohmann, 29. Dezember 2026. Persistiert", "Essay von Ingolf Lohmann, 29. Dezember 2026, Fassung 1.1.0 vom 2. Januar 2027. Persistiert")
readme = once(readme, "sieben Grafiken, Einordnung, Quellen, Glossar. Schriften", "Inhaltsverzeichnis, sieben Grafiken, Einordnung, Quellen mit Verweisen im Text, Glossar. Schriften")
readme = re.sub(r"Dieselbe Lesefassung als PDF \(A4, \d+ Seiten\)", f"Dieselbe Lesefassung als PDF (A4, {pages} Seiten)", readme, count=1)
readme = re.sub(r"Tonaufnahme, rund \d+ Minuten, synthetische Stimme(?:, in Fassung 1\.1\.0 neu gesprochen)?\.",
                f"Tonaufnahme, rund {round(seconds / 60)} Minuten, synthetische Stimme, in Fassung 1.1.0 neu gesprochen.", readme, count=1)
readme = once(readme, "- Die Tonaufnahme wurde an drei Stellen durch Rückumwandlung in Text geprüft und nicht vollständig abgehört.",
              "- Die Tonaufnahme der Fassung 1.1.0 wurde Satz für Satz maschinell zurückgehört (`AUDIO_QC.json`). Ein Mensch hat sie nicht abgehört.")
section = f"""
## Fassung 1.1.0 (2. Januar 2027)

Auftrag des Owners vom 02.01.2027, 00:53 MEZ: dieselbe Überarbeitung wie beim Essay „Der Geist und die Lichtgeschwindigkeit“; die überarbeitete Fassung ist die Grundlage der Freigabe für Zenodo.

- Lesefassung: Inhaltsverzeichnis mit Seitenzahlen im PDF; die 13 Quellen tragen Schlüssel [Q1] bis [Q13] und sind im Text an den Stellen zitiert, die sie belegen; Adressen sind ausgeschrieben. Die Titelseite lief auf Letter- und A5-Papier auf Seite 2 über. Jetzt sind ihre Maße im Druck Anteile der eigenen Breite; sie bleibt unter vier Druckbedingungen auf einer Seite, und der Titelblock passt in sieben Bildschirmgrößen auf einen Bildschirm, auch im Querformat (`LAYOUT_QC.json`). Der Druck läuft auf weißem Papier; 1.0.0 druckte den Papierton des Bildschirms als grauen Kasten mit weißem Rand.
- Hörfassung: neu gesprochen. Alle {audio['coverage']['sentences']} Sätze der fertigen MP3 wurden maschinell zurückgehört; {audio['result']['differing_words']} von {audio['coverage']['words']} Wörtern schrieb die Erkennung anders ({audio['result']['differing_words_percent']} Prozent), jede Stelle steht mit Zeitmarke in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch.
- **Die Freigabekette von 1.0.0 gilt für 1.1.0 nicht.** `OWNER_ZENODO_AUTHORIZATION.json`, `publish-request.json`, `MACHINE_PROOF_BUNDLE.json` und `PREPUBLICATION_RETURN_RECEIPT.json` binden die Bytes von 1.0.0. Sie bleiben als Akte liegen; `publish-request.json` nennt für jede Datei die Git-Prüfsumme von 1.0.0, der Publisher vergleicht sie vor jeder Wirkung. Für 1.1.0 braucht es eine neue Rückgabe an den Autor und seine neue Freigabe.
- Werkzeuge: `build/revision.py`, `build/hoerfassung.py`, `build/sprechtext.txt`, `build/finalize.py`; gemeinsam mit den anderen Essays `tools/qikvrt_essay_revision.py` und `tools/qikvrt_essay_audio.py`. `build/sprechtext-1.0.0.txt` ist der Sprechtext der ersten Fassung.
"""
if "## Fassung 1.1.0" not in readme:
    marker = readme.index("\n## Herkunft")
    readme = readme[:marker] + section + readme[marker:]
(PACKAGE / "README.md").write_text(readme, encoding="utf-8")

# the voice file that spoke this version is the one AUDIO_QC.json names, not the one of 1.0.0
notice = (PACKAGE / "LICENSE_NOTICE.md").read_text(encoding="utf-8")
OLD_VOICE = "Stimmmodell `de_DE-thorsten-high` (SHA-256 `9df1c43c61149ef9b39e618e2b861fbe41e1fcea9390b2dac62e8761573ea4f1`)."
if OLD_VOICE in notice:
    notice = notice.replace(OLD_VOICE, "Stimmmodell `de_DE-thorsten-high`. Fassung 1.1.0 wurde mit der Datei `de_DE-thorsten-high.onnx` aus dem Paket `vits-piper-de_DE-thorsten-high` "
                            f"des sherpa-onnx-Projekts gesprochen (SHA-256 `{audio['voice']['sha256']}`, wie in `AUDIO_QC.json`); Fassung 1.0.0 mit der Datei der Prüfsumme "
                            "`9df1c43c61149ef9b39e618e2b861fbe41e1fcea9390b2dac62e8761573ea4f1`.")
    (PACKAGE / "LICENSE_NOTICE.md").write_text(notice, encoding="utf-8")
assert audio["voice"]["sha256"] in notice

meta = json.loads((PACKAGE / "ZENODO_METADATA.json").read_text(encoding="utf-8"))
meta["version"] = "1.1.0"
(PACKAGE / "ZENODO_METADATA.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

manifest = json.loads((PACKAGE / "PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
names = sorted({e["name"] for e in manifest["files"]} | {"LAYOUT_QC.json", "AUDIO_QC.json", "README.md", "build/revision.py", "build/hoerfassung.py", "build/sprechtext.txt", "build/sprechtext-1.0.0.txt",
                                                       "build/finalize.py", "build/index-1.0.0.html", "build/hoerfassung-1.0.0.html"})
manifest["revision"] = "1.1.0"
manifest["note"] = ("Fassung 1.1.0. MACHINE_PROOF_BUNDLE.json, OWNER_ZENODO_AUTHORIZATION.json, publish-request.json und PREPUBLICATION_RETURN_RECEIPT.json binden die Bytes von 1.0.0 "
                    "und gelten für diese Fassung nicht. LAYOUT_QC.json und AUDIO_QC.json sind an die Bytes von index.html, PDF, hoerfassung.mp3 und hoerfassung.md gebunden.")
manifest["files"] = [{"name": n, "bytes": (PACKAGE / n).stat().st_size, "sha256": sha(PACKAGE / n)} for n in names]
(PACKAGE / "PACKAGE_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
check = subprocess.run([sys.executable, "-B", str(PACKAGE / "verify_package.py")], capture_output=True, text=True)
print(check.stdout.strip(), "| pages", pages, "| seconds", seconds)
sys.exit(check.returncode)
