# QIK-VRT Konvention: Funktionierende Links in PDF-Dokumenten

Status: aktive Konvention · Owner: Ingolf Lohmann · etabliert 2026-12-22

## Grundsatz

In veröffentlichten QIK-VRT-PDF-Dokumenten müssen Literaturhinweise und andere
URLs **tatsächlich anklickbar** sein: Ein Klick auf die Referenz landet im
Browser auf der genannten Adresse — so, wie Verlinkung in HTML ursprünglich
gedacht war. Eine sichtbar abgedruckte, aber nicht klickbare URL erfüllt die
Konvention nicht.

Das Prinzip ist nicht auf URLs beschränkt: Was sich sinnvoll als Verweisziel
anbietet (DOIs, Repository-Pfade, interne Querverweise), wird als echter Link
ausgeführt, wo ein Ziel eindeutig benennbar ist.

## Umsetzung in LaTeX

1. `hyperref` laden und Links **sichtbar** einfärben, nicht verstecken:

   ```latex
   \usepackage{hyperref}
   \hypersetup{colorlinks=true,
     urlcolor=[rgb]{0.03,0.27,0.60},
     linkcolor=[rgb]{0.03,0.27,0.60},
     citecolor=[rgb]{0.03,0.27,0.60}}
   \urlstyle{same}
   ```

2. Jede externe Quelle als `\href{<ziel-url>}{<sichtbarer text>}`. Für DOIs ist
   die vollständige auflösende Adresse zu verwenden
   (`https://doi.org/10.5281/zenodo.XXXX`), damit das Klickziel erkennbar ist.
   Ein `\newcommand{\doi}[1]{\href{https://doi.org/#1}{...}}` ist zulässig; der
   Makroparameter `#1` ist keine abgedruckte URL.

3. In URL-Argumenten LaTeX-Sonderzeichen wie `\&`, `\#`, `\_`, `\%` nur
   typografisch escapen; die Adresse selbst bleibt unverändert.

4. PDF-Metadaten (`pdftitle`, `pdfauthor`, …) über `\hypersetup` setzen.

## Prüfung und Durchsetzung

- Werkzeug (read-only, nur Standardbibliothek): `tools/qikvrt_pdf_link_check.py`.
  Es liest zu jedem `.tex` unter `docs/publications/` die per `\href`/`\url`
  referenzierten `http(s)`-URLs und prüft, ob sie im **Sibling-PDF** als echte
  `/Link → /URI`-Annotationen vorhanden sind. Es dekomprimiert dazu die
  PDF-Objekt-Streams (zlib) und behandelt PDF-String-Escapes (`\(`, `\)`) sowie
  LaTeX-Escapes korrekt.

  ```
  python3 -B tools/qikvrt_pdf_link_check.py
  ```

- Regressionstest: `tests/test_pdf_link_check.py` (Teil von `make test`).
  Er sichert die Konvention repository-weit: Jedes veröffentlichte PDF mit
  referenzierten URLs muss diese klickbar enthalten.

## Geltungsbereich und Grenzen

- Gebunden ist das **ausgelieferte PDF-Artefakt** (ein `.tex` mit Sibling-PDF).
  Mehrteilige Quell-/Arbeitsdateien ohne eigenes kompiliertes PDF (z. B.
  `\input`-Teildateien) fallen nicht unter die PDF-Prüfung.
- Keine rückwirkende Umschreibung eingefrorener historischer Releases: Die
  Konvention gilt ab Einführung für neue und neu kompilierte Dokumente. Beim
  Einführungsstand erfüllen die bestehenden verlinkten PDFs unter
  `docs/publications/` die Prüfung bereits; sollte ein historisches Dokument
  sie nicht erfüllen, wird es nicht umgeschrieben, sondern dokumentiert.
- Die Prüfung belegt die **Existenz und Korrektheit der Linkziele im PDF**,
  nicht die Erreichbarkeit der Zielseite im Netz.
