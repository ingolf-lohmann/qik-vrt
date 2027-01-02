# QIK-VRT Delivery Review — 2027-01-02 — Ereignisse zwischen Knoten

Format: qikvrt_delivery_review_v1 (`policy/DELIVERY_REVIEW_FORMAT_V1.json`, im Pull Request #1124; bis zu dessen Merge prüft kein Werkzeug auf main dieses Review).
Anlass: Owner 02.01.2027, 16:49 MEZ (Wortlaut: `communication/claude/2027-01-02T1649-owner-eventing.md`).
Akzeptanzmaßstab (Definition of Done): **integriert auf main und zurückgelesen**. Prüfer ≠ Autor; keine Selbstfreigabe, kein Self-Merge.
Erstellt von einer Claude-Sitzung.

Basis: 2afe64bd12f64aca0fa77dc5487f5ee433359b6e

## Sprint-Ziel
Herausfinden, warum eine Sitzung nicht findet, was ein anderer Knoten Minuten zuvor geschrieben haben soll, und den Grund so beseitigen, dass die Antwort aus dem Repository kommt.

## DONE — integriert auf main (zurückgelesen)
Nichts aus diesem Durchgang.

## DOING — in Integration

| Increment | Prüfung in der Sitzung | Zustand |
|-----------|------------------------|---------|
| Ursache benannt: Suche nach Worten statt Abfrage der Refs; Bericht ohne Ort; keine Quittung an den Schreiber | am eigenen Verlauf nachvollzogen | Quellenakte |
| `policy/NODE_EVENT_SIGNAL_V1.json`: das Ereignis ist das Ref; wer signalisiert wem was und warum | Test OK | nicht in main |
| `tools/qikvrt_node_events.py`: eine Abfrage über alle Ref-Namensräume, Antwort mit Ort oder EFFECT_NACK | 4 Tests OK, darunter: Schreiben von vor Minuten wird mit Knoten, Commit und Pfaden gefunden | nicht in main |
| Messung für den Bericht von Codex (15:52 UTC): 5608 Refs, 23 bewegte Spitzen in 120 Minuten, keine von Codex | `evidence/node-events/2027-01-02-codex-lean-counts.json` | NO_REPOSITORY_EVENT |

## HOLD

| Gegenstand | Blocker | Träger |
|------------|---------|--------|
| Lean-Beleg von Codex nachvollziehen | kein Ref der Authority trägt ihn; jüngster Codex-Zweig vom 30.12.2026 | Codex: Ref und Bericht mit Ort |
| Durchsetzung bei den anderen Knoten | die Regel bindet eine Sitzung erst, wenn sie auf main liegt und gelesen wird; Codex und ChatGPT lesen sie dort, ausgeführt ist das nicht | Merge; Einstieg `AI` |

## Offen im Backlog
Quittung über die EFFECT_ACK-Engine (`src/qikvrt_effect_ack.py`) statt als eigener Datensatz; Verweis im Einstieg `AI`/`AI_CONTEXT.json`; Zugang einer Claude-Sitzung zum Arbeitsraum.

## Risiken
- Schreibt ein Knoten unter fremdem Namensraum und fremdem Autor, ordnet die Abfrage ihn als UNKNOWN oder falsch zu; gefunden wird das Ereignis trotzdem, weil jedes bewegte Ref gelistet wird.
- Git-Objekte ohne Ref und alles außerhalb der Authority bleiben unsichtbar. Das ist gewollt: Sie sind kein Ereignis.
- Die Sitzung hat in früheren Antworten an diesem Tag Uhrzeiten in Überschriften geschätzt statt gemessen (16:55 und 17:10 statt vor 16:50 MEZ).

## Artefakte des Durchgangs (ohne erzeugte Integritätsdateien)

| Datei | Art | Bytes | SHA-256 |
|-------|-----|-------|---------|
| `communication/claude/2027-01-02T1649-owner-eventing.md` | neu | 3640 | `4f7aefbced3b44039976c12100152342c848baf5a5a0b74e6dfe0ce350f6ed04` |
| `evidence/node-events/2027-01-02-codex-lean-counts.json` | neu | 1455 | `96d2117c8326aa6bbce3ae7bc20b02dfcf5d3dedaf7795d8f7b25c4cfb76c33f` |
| `policy/NODE_EVENT_SIGNAL_V1.json` | neu | 3191 | `fb82aa803becc5ac93a16d8ac7cbb5e604af92c8d35a4336949896c06bdcf978` |
| `tests/test_qikvrt_node_events.py` | neu | 4525 | `22f70a16491e050ac3c05ea2f77d609efeb2aaf6f3e75be7398e0c0b0bcff599` |
| `tools/qikvrt_node_events.py` | neu | 8591 | `2ba7b466fafdf445759551d69b3639a33a96a9f2eb18d5a1e8c3040a689d9dfe` |

Dieses Review selbst ist ebenfalls Artefakt des Durchgangs.
