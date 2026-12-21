<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# Gesamtinventur QIK-VRT, 21. Dezember 2026

Auftrag: Ingolf Lohmann. Ausführung: Claude (Anthropic). Maschinenlesbar: `INVENTORY.json`.

## Ergebnis

- Der Git-Bestand von `Goldkelch/qik-vrt` aus dem Rettungsarchiv vom 5. Oktober 2026 liegt in der Authority. Von 526 verschiedenen Ref-Zuständen sind 525 hashgleich vorhanden. Der fehlende (`8362f711`) entstand erst bei der Rettung.
- Alle katalogisierten Goldkelch-Dateien sind vorhanden. Der letzte `main`-Stand von Goldkelch (`0a44160d`) ist Vorfahr des heutigen `main`.
- Nicht nachgewiesen gerettet: Issues, Pull-Request-Diskussionen, Release-Anhänge und Actions-Läufe von Goldkelch sowie Änderungen nach dem Archivstand.
- Das Goldkelch-Konto, das Repository und die Pages-Seite antworteten von dieser Sitzung und einem öffentlichen Browser aus mit 404.

## Bestand der Authority

| Bestand | Anzahl |
| --- | --- |
| Refs | 3.781 |
| Branches | 948, davon 589 nicht in `main` aufgenommen |
| Commits | 7.018 |
| Pull Requests / Issues | 731 / 45 |
| Offene Pull Requests | 213 |
| Pfade mit Inhalten außerhalb der `main`-Historie | 5.481, davon 4.984 ohne Gegenstück in `main` |

## Warten auf Zenodo

Alle drei bisherigen Zenodo-Läufe dieser Authority endeten, weil `ZENODO_ACCESS_TOKEN` leer war. Die Vorprüfungen waren erfolgreich.

### Mit exakter Einzelfreigabe

| Arbeit | Pfad | Lauf |
| --- | --- | --- |
| Kausale Distanz im doppelkanonischen Speicher | `release/causal-distance-lean-2026-10-24` | 40105860529, gescheitert |
| Emergent Spacetime (EN/DE) | `release/raumzeit-original-2026-10-29` | 40879536452, gescheitert |
| Quellen, reelle Energieschicht und FLRW-Modell | `source_archive` | 41637836620, gescheitert |
| Von der Planck-Skala zur kausalen Informationsverarbeitung | `release/planck-causal-information-2026-12-21` (PR #779) | noch nicht gestartet |

### Vorbereitet, Freigabe alt, fehlend oder an Goldkelch gebunden

| Arbeit | Fundort | Offen |
| --- | --- | --- |
| Kausalität ist Relation, nicht Sequenz (H3) | `release/vrtcore-relational-h3-publication-2026-08-02` | Freigabe an frühere Authority gebunden |
| Virtual Sphere H6 | `release/vrtcore-virtual-sphere-h6-publication-2026-08-02` | Freigabe an frühere Authority gebunden |
| TEMDD als ausführbare Sprache | PR #400 | nicht in `main`; Freigabe neu prüfen |
| Der Brief an das Jahr 2610 | PR #518, #520 | nicht in `main`; Bundle ist Entwurf |
| Bootstrap und Laufzeitvarianten | PR #464 | nicht in `main`; Bundle ist Entwurf |
| Quantum Causal Emergence (QCE) | `docs/publications/2026-08-05-qik-vrt-quantum-causal-emergence` | Freigabe |
| QCE und Superdeterminismus | `release/qce-superdeterminism-boundary-2026-08-06` | Bundle, Freigabe |
| Delayed Choice | `release/delayed-choice-decision-sufficiency-hardware-witness-2026-08-06` | Bundle, Freigabe |
| Das Repository, das sich selbst heilt | `release/self-healing-repository-collective-intelligence-zenodo-v1` | Freigabe |
| Aphorismen-Audiokorpus | `docs/publications/2026-08-04-aphorism-corpus-scientific-assessment` | Freigabe |
| Kollektives funktionales Bewusstsein | `docs/publications/2026-10-03-qik-vrt-collective-functional-consciousness` | Bundle v3 nicht aktiviert |
| Sinn und Zweck | Issue #460 | Uploadpaket nicht im Repository gefunden |

Der Abgleich beruht auf den 32 Zenodo-Einträgen unter „Lohmann, Ingolf“ vom selben Tag. Texte ohne Zenodo-Vorbereitung stehen in `INVENTORY.json`.

## Nur in Branches vorhanden

39 Publikations- oder Release-Verzeichnisse waren vor dieser Inventur nicht in `main`. Dazu gehören IED, „Mit mir und Bot im Boot“, der Zollstock-Text zur Planck-Einheit, Leibniz, Nash, Originalskizzen, Labyrinth, Signaturen, „Ein Ring“, „Funktion ohne Betrieb“ und QIKMESH. Sie gehen verloren, wenn ihr Branch gelöscht wird und keine Sicherung besteht.

## Ausfallsicherheit

Eine Vollsicherung aller Refs wurde erstellt und testweise zurückgespielt; alle Refs waren identisch. Bis sie außerhalb von GitHub abgelegt ist, hängt der Bestand weiter an einem Anbieter.
