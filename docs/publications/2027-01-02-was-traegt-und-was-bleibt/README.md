# Was trägt und was bleibt

Retter, Medien und Katalysatoren: vom Seil im Wasser bis zur kleinsten Skala der Physik. Essay von Ingolf Lohmann, Version 1.0.0 vom 2. Januar 2027.

**Stand: Kandidat. Nichts aus diesem Paket ist bei Zenodo hochgeladen oder dort veröffentlicht.**

| Datei | Inhalt |
| --- | --- |
| `Was_traegt_und_was_bleibt_2027-01-02.pdf` | Lesefassung als PDF, A4, 28 Seiten, mit Zusammenfassung, Inhaltsverzeichnis, Glossar und verlinkten Quellen |
| `index.html` | Lesefassung als eigenständige Seite, Schriften und Bilder eingebettet, keine Abrufe bei Dritten |
| `hoerfassung.html` | Hörfassung zum Mitlesen, spielt `hoerfassung.mp3` |
| `hoerfassung.mp3` | Tonaufnahme, synthetische Stimme, 27 Minuten 10 Sekunden |
| `hoerfassung.md` | Sprechtext, wie er der Stimme vorgelegt wurde |
| `CLAIM_MATRIX.json` | 29 Aussagen mit Klasse, Grenze und Quelle |
| `ZENODO_METADATA.json` | Entwurf der Metadaten für den Eintrag |
| `LICENSE_NOTICE.md`, `CC-BY-NC-ND-4.0.txt` | Rechte und Lizenztext |
| `LAYOUT_QC.json`, `AUDIO_QC.json` | Prüfungen der Lesefassung und der Tonspur, an die Bytes gebunden |
| `REVISION_LOG.json` | Fassung mit Auftrag und Gründen |
| `PACKAGE_MANIFEST.json`, `verify_package.py` | Größe und SHA-256 jeder Datei; Prüfung mit `python3 verify_package.py` |

## Was gesichert ist und was These

- Quellengebunden: 18 Aussagen aus 17 veröffentlichten Arbeiten und 9 weiteren Quellen. Gelesen wurden Zusammenfassungen und Auszüge.
- Thesen des Autors: Retten und gerettet werden, Menschen als Medien, der Monolith als Katalysator, der Planck-Satz. Der Autor versteht den Planck-Satz als bewiesen.
- Formal geprüft: nur, aus welchen Annahmen der Planck-Satz folgt (#1117). Ob sie in der Natur gelten, ist offen.
- Nicht beansprucht: Begutachtung, unabhängige Bestätigung, wissenschaftlicher Konsens.

## Mitwirkung

Die vier Aussagen und der Auftrag: Ingolf Lohmann. Ausformulierung, Recherche, Bilder, Tonspur und Paket: Claude (Anthropic), ein KI-Sprachmodell. Alle 404 Sätze der fertigen MP3 wurden maschinell zurückgehört; 34 von 3890 Wörtern schrieb die Erkennung anders (0.87 %), jede Stelle steht in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch.

Werkzeuge: `build/bilder.py`, `build/seite.py`, `build/hoerfassung.py`, `build/paket.py`; gemeinsam mit den anderen Essays `tools/qikvrt_essay_revision.py` und `tools/qikvrt_essay_audio.py`. `bilder.py` nimmt zwei Szenen aus den Zitatbildern vom selben Tag; die fertigen Bilder liegen in `build/bilder/`.

## Vor einer Veröffentlichung

Der Transport nach Zenodo folgt dem für die anderen Essays vorgesehenen Verfahren. Er braucht die Freigabe des Autors für genau diesen zurückgegebenen Kandidaten und einen von Zenodo angenommenen Zugang.
