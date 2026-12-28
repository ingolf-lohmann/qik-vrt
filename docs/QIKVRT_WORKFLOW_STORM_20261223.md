<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT: Workflow-Sturm am 2026-12-23, Ursache und Gegenmaßnahme

**Status:** Ursache gemessen, erste Gegenmaßnahme umgesetzt, Wirkung nach dem Merge noch zu messen.
**Ort der Messung:** Claude-Sitzung, GitHub-REST-API, Läufe mit Startzeit 10:00 bis 10:59 UTC.

## Messung

GitHub nannte 1958 Läufe; 1670 davon waren einzeln abrufbar und wurden ausgewertet.

| Größe | Anzahl |
|---|---|
| durch `workflow_run` ausgelöst | 1524 (91 %) |
| durch Pull Request, Push oder Start per API | 146 (9 %) |
| abgebrochen | 749 (45 %) |
| fehlgeschlagen | 378 (23 %) |

Häufigste Workflows: Watchdog 305 (davon 205 abgebrochen), Draft-PR-Fortsetzung 263 (180), Promotion 227 (111),
Rundlaufkette 203 (107), Backlog-Executor 194 (80).

## Ursache

1. **Auffächerung:** Ein beendeter CI-Lauf startet neun Workflows, deren Ende startet weitere. GitHub begrenzt die
   Tiefe, deshalb kreist nichts endlos.
2. **Verdrängung wirkt als Ereignis:** Jede Warteschlange hält nur einen wartenden Lauf. Kommt ein neuer, wird der
   wartende abgebrochen. GitHub meldet auch ihn als „completed“, und alle Folge-Workflows starten für einen Lauf, der
   nichts getan hat. Je mehr Last, desto mehr Verdrängung, desto mehr Last.
3. **Erschöpftes API-Kontingent:** Danach scheitern Läufe, deren Ende wieder Folge-Workflows startet.

## Gegenmaßnahme

- Draft-PR-Fortsetzung und Promotion arbeiten nicht mehr, wenn das auslösende Ereignis abgebrochen oder
  übersprungen war. Solche Läufe erhalten eine eigene Gruppe und können keinen echten Lauf verdrängen.
- Die Rundlaufkette hört nicht mehr auf den Watchdog. Sie hat Auftragskommentar, Laufende, Wecker und Wakeup.
- Der Backlog-Executor wird in PR #833 der parallelen Claude-Sitzung behandelt.

**Warum nichts verloren geht:** Ein verdrängter Lauf hat immer einen neueren Nachfolger in derselben Gruppe, der sein
eigenes Ende meldet. Bei einem Abbruch von Hand fehlt dieser; dann hilft der periodische Wakeup.

## Grenzen

- Der Watchdog-Workflow ist bytegenau festgeschrieben und blieb unverändert. Er reagiert weiter auf abgebrochene Läufe.
- Übersprungene Läufe zählen weiter als Läufe, führen aber keinen Job aus und verbrauchen kein API-Kontingent.
  Maßgeblich ist deshalb die Zahl ausgeführter Läufe, nicht die Gesamtzahl.
- Abnahme: gleiche Messung über eine Stunde nach dem Merge.
