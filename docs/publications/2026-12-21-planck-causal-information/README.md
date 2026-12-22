<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# Von der Planck-Skala zur kausalen Informationsverarbeitung

Forschungskandidat 1.0.0-candidate.1. Erstfassung 21. Dezember 2026, überarbeitete Fassung **22. Dezember 2026**. Autor: Ingolf Lohmann. Ausarbeitung, Rechnung und Lean-Kern: Claude (Anthropic).

## Stand der Belege

| Ebene | Status |
| --- | --- |
| Lean-Kern (7 Sätze, 2 Negativtests) | lokal vom Kernel geprüft, siehe `KERNEL_RECEIPT.json`, nur Grundaxiome |
| Zahlenwerte | durch `verify_package.py` und `planck_numbers.m` (Octave/CODATA 2022) nachgerechnet |
| Unterbestimmtheit des Rückwegs | formalisiert in `Rueckweg_Underdetermination.lean` (nur Grundaxiome) |
| Hypothese H (Planck-Kausaldiamant) | offen |
| Fusion mit der Metaphysik | These des Autors (Deutung) |
| Begutachtung, unabhängige Reproduktion | nicht erfolgt |
| Zenodo | nicht veröffentlicht; exakte Owner-Freigabe ausstehend |

## Dateien

- `QIK-VRT_Planck_Kausale_Information_DE_2026-12-22.pdf` / `.tex` — aktuelle Fassung (21 Seiten).
- `QIK-VRT_Planck_Kausale_Information_DE_2026-12-21.pdf` / `.tex` — Erstfassung, zur Nachvollziehbarkeit erhalten.
- `Der_entscheidende_Unterschied_Allgemeinverstaendlich.md` — allgemeinverständlicher Prosa-Artikel. Als Webseite: [raumzeitterminal.de/news/der-entscheidende-unterschied](../../news/der-entscheidende-unterschied/).
- `Der_entscheidende_Unterschied_READBACK_QIK-VRT.md` — QIK-VRT-Bindung des Artikels (gebunden als Aussage/Deutung des Principals, nicht als in der Natur bewiesene Tatsache).
- `PlanckCausalInformation.lean`, `PlanckCausalInformationAxiomAudit.lean`, `Rueckweg_Underdetermination.lean`, `negative/` — Lean-Kern und Negativtests.
- `verify_package.py`, `planck_numbers.m`, `build_pdf.sh`, `SHA256SUMS` — Prüfung, Rechnung, Bau, Integrität.

## Prüfen und bauen

- Beleg prüfen: `python3 -B verify_package.py --lean /pfad/zu/lean-4.19.0/bin/lean`
- Integrität: `sha256sum -c SHA256SUMS`
- PDF bauen: `./build_pdf.sh` (XeLaTeX, polyglossia/german, DejaVu-Schriften).

## Geltungsbereich

Bewiesen ist die Mathematik unter den angegebenen Voraussetzungen; die Zahlen folgen aus den Naturkonstanten. Die physikalische Existenz des Planck-Kausaldiamanten ist eine ausdrücklich gekennzeichnete, falsifizierbare Hypothese (Prüfstand u. a. IceCube-Neutrinokohärenz, bisher ohne gemessene Störung). Die metaphysische Fusion ist Deutung des Autors. Es wird keine in der Natur bewiesene Tatsache, keine experimentelle Bestätigung und keine unabhängige Reproduktion behauptet.
