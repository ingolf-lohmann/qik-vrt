#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Last step of revision 1.2.0 (finalize-1.1.0.py did the same for 1.1.0): README, notice, metadata and manifest say
what the package now holds. Run after revision.py and hoerfassung.py. Refuses to write a manifest for a package whose
two checks are not bound to its bytes."""
import hashlib, json, pathlib, re, subprocess, sys

PACKAGE = pathlib.Path(__file__).resolve().parent.parent
VERSION, BEFORE = "1.2.0", {"differing_words": 68, "words": 4570}
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
layout = json.loads((PACKAGE / "LAYOUT_QC.json").read_text(encoding="utf-8"))
audio = json.loads((PACKAGE / "AUDIO_QC.json").read_text(encoding="utf-8"))
pdf = PACKAGE / "Wir_sind_alle_Sternenkinder_2026-12-29.pdf"
assert layout["revision"] == audio["revision"] == VERSION
assert layout["subject"] == {"index_html_sha256": sha(PACKAGE / "index.html"), "pdf_sha256": sha(pdf)}, "LAYOUT_QC is not of these bytes"
assert all(layout["verdict"].values()), layout["verdict"]
assert audio["subject"]["mp3_sha256"] == sha(PACKAGE / "hoerfassung.mp3") and audio["subject"]["spoken_text_sha256"] == sha(PACKAGE / "hoerfassung.md"), "AUDIO_QC is not of these bytes"
seconds, pages = round(audio["subject"]["seconds"]), layout["pdf"]["pages"]

readme = (PACKAGE / "README.md").read_text(encoding="utf-8")
readme = re.sub(r"Fassung 1\.\d+\.\d+ vom 2\. Januar 2027\. Persistiert", f"Fassung {VERSION} vom 2. Januar 2027. Persistiert", readme, count=1)
readme = re.sub(r"Dieselbe Lesefassung als PDF \(A4, \d+ Seiten\)", f"Dieselbe Lesefassung als PDF (A4, {pages} Seiten)", readme, count=1)
readme = re.sub(r"Tonaufnahme, rund \d+ Minuten, synthetische Stimme(?:, in Fassung 1\.\d+\.\d+ neu gesprochen)?\.",
                f"Tonaufnahme, rund {round(seconds / 60)} Minuten, synthetische Stimme, in Fassung {VERSION} neu gesprochen.", readme, count=1)
readme = re.sub(r"- Die Tonaufnahme der Fassung 1\.\d+\.\d+ wurde Satz", f"- Die Tonaufnahme der Fassung {VERSION} wurde Satz", readme, count=1)
section = f"""
## Fassung 1.2.0 (2. Januar 2027)

Auftrag des Owners vom 02.01.2027, 12:07 MEZ: dieselbe Überarbeitung wie beim Essay „Der Geist und die Lichtgeschwindigkeit“, in der gleichen Qualität und aus den gleichen Gründen. Die Gründe stehen in `REVISION_LOG.json`.

- Hörfassung: erneut gesprochen, schwierige Sätze bis zu {1 + audio['voice']['retakes_allowed']}-mal, einige Wörter für die Stimme anders geschrieben. Alle {audio['coverage']['sentences']} Sätze der fertigen MP3 wurden maschinell zurückgehört; {audio['result']['differing_words']} von {audio['coverage']['words']} Wörtern schrieb die Erkennung anders ({audio['result']['differing_words_percent']} Prozent; in 1.1.0 waren es {BEFORE['differing_words']} von {BEFORE['words']}). Jede Stelle steht mit Zeitmarke in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch.
- Lesefassung: Der Text ist unverändert. Sie trägt die neue Fassungszeile; PDF und `LAYOUT_QC.json` sind neu erzeugt.
- **Die Freigabe von 1.1.0 gilt für 1.2.0 nicht.** `PREPUBLICATION_RETURN_RECEIPT.json`, `MACHINE_PROOF_BUNDLE.json`, `OWNER_DECISION_PROVENANCE.json`, `OWNER_ZENODO_AUTHORIZATION.json` und `publish-request.json` banden die Bytes von 1.1.0. Sie sind aus dem Paket entfernt, weil das Repository keine Freigabekette duldet, die nicht zu den Dateien passt (`tests/test_essay_release_chain.py`); sie stehen in der Geschichte des Repositorys (#1107). Die Kette von 1.1.0 wurde nie eingelöst. Für 1.2.0 braucht es Rückgabe, Freigabe des Autors und eine neue Kette.
- Werkzeuge: wie bei 1.1.0; `build/finalize-1.1.0.py` und `build/sprechtext-1.1.0.txt` sind die der vorigen Fassung.
"""
if "## Fassung 1.2.0" not in readme:
    marker = readme.index("\n## Fassung 1.1.0")
    readme = readme[:marker] + section + readme[marker:]
if "REVISION_LOG.json" not in readme.split("## Fassung 1.2.0")[0]:
    row = "| `PACKAGE_MANIFEST.json`, `verify_package.py` |"
    assert readme.count(row) == 1
    readme = readme.replace(row, "| `REVISION_LOG.json` | Jede Fassung mit ihrem Auftrag und ihren Gründen; Vorschläge an den Autor mit Gründen. |\n" + row)
(PACKAGE / "README.md").write_text(readme, encoding="utf-8")

notice = (PACKAGE / "LICENSE_NOTICE.md").read_text(encoding="utf-8")
added = f" Fassung {VERSION} wurde mit der Datei der Prüfsumme `{audio['voice']['sha256']}` gesprochen, wie in `AUDIO_QC.json`."
if added not in notice:
    anchor = "`9df1c43c61149ef9b39e618e2b861fbe41e1fcea9390b2dac62e8761573ea4f1`."
    assert notice.count(anchor) == 1
    notice = notice.replace(anchor, anchor + added)
    (PACKAGE / "LICENSE_NOTICE.md").write_text(notice, encoding="utf-8")

meta = json.loads((PACKAGE / "ZENODO_METADATA.json").read_text(encoding="utf-8"))
meta["version"] = VERSION
(PACKAGE / "ZENODO_METADATA.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

manifest = json.loads((PACKAGE / "PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
CHAIN_1_1_0 = {"PREPUBLICATION_RETURN_RECEIPT.json", "MACHINE_PROOF_BUNDLE.json", "OWNER_DECISION_PROVENANCE.json", "OWNER_ZENODO_AUTHORIZATION.json", "publish-request.json"}
for name in CHAIN_1_1_0:
    (PACKAGE / name).unlink(missing_ok=True)
names = sorted(({e["name"] for e in manifest["files"]} - {"build/finalize.py"} - CHAIN_1_1_0) | {"REVISION_LOG.json", "build/finalize.py", "build/finalize-1.1.0.py", "build/sprechtext-1.1.0.txt"})
manifest["revision"] = VERSION
manifest["state"] = "CANDIDATE_NOT_RETURNED_NOT_PUBLISHED"
manifest["note"] = ("Fassung 1.2.0. Die Freigabekette von 1.1.0 ist aus dem Paket entfernt und steht in der Geschichte des Repositorys (#1107); "
                    "für diese Fassung gibt es noch keine. LAYOUT_QC.json und AUDIO_QC.json sind an die Bytes von index.html, PDF, hoerfassung.mp3 und hoerfassung.md gebunden.")
manifest["files"] = [{"name": n, "bytes": (PACKAGE / n).stat().st_size, "sha256": sha(PACKAGE / n)} for n in names if (PACKAGE / n).exists()]
(PACKAGE / "PACKAGE_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
check = subprocess.run([sys.executable, "-B", str(PACKAGE / "verify_package.py")], capture_output=True, text=True)
print(check.stdout.strip(), "| pages", pages, "| seconds", seconds)
sys.exit(check.returncode)
