<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
<!-- Copyright 2026 Ingolf Lohmann. -->
# GitHub Actions: der Verbrauch ist selbst verursacht (26.12.2026)

Messung einer Stunde (09:09 bis 10:09 UTC), lesend über die REST-API, Rohdaten in
`evidence/actions/fanout_20261226T0909Z.json`.

| Größe | Wert |
|---|---|
| Läufe insgesamt | 2969 |
| davon übersprungen | 1855 |
| davon abgebrochen (Concurrency) | 346 |
| tatsächlich ausgeführt | 768 |
| davon `QIKVRT CI` | 29 |
| Läufe, die nicht von einem anderen Lauf ausgelöst wurden | 222 |

Auf jeden Ausgangslauf kamen also rund 13 weitere Läufe.
Das Kontingent des Workflow-Tokens (1000 Anfragen pro Stunde) war danach erschöpft: Der Auto-Merge
endete mit `403 API rate limit exceeded for installation` (Lauf 51931874505), und das Gate konnte
seinen Pflichtstatus nicht mehr setzen. Die Grenze ist eine GitHub-Grenze; der Verbrauch ist unserer.

## Wer läuft

| Workflow | Läufe | ausgeführt |
|---|---|---|
| QIKVRT reflexive repository watchdog | 664 | 86 |
| QIK-VRT autonomous draft-PR continuation | 566 | 32 |
| QIK-VRT expected-head promotion executor | 509 | 99 |
| QIKVRT automatic merge | 219 | 78 |
| Issue agent auto-finish | 218 | 71 |
| QIKVRT required code-owner review | 197 | 74 |
| QIKVRT requested review executor | 177 | 89 |
| QIK-VRT autonomous bounded self-heal | 97 | 4 |
| QIKVRT workflow executor | 54 | 53 |
| QIKVRT repository evidence materialization | 53 | 21 |

## Was die Kaskade startet

| Ausgangs-Workflow (nicht von einem Lauf ausgelöst) | Läufe |
|---|---|
| QIKVRT CI | 29 |
| QIKVRT reflexive repository watchdog | 16 |
| QIKVRT repository evidence materialization | 15 |
| QIKVRT code-owner review observer | 14 |
| QIKVRT PR18 integrity repair | 13 |
| QIKVRT Batch-003 subject 172dd public archive probe | 13 |
| QIKVRT Batch-003 remaining archive probe | 13 |
| QIKVRT DevOps ring integrity repair candidate | 13 |
| QIKVRT requested review executor | 13 |
| QIKVRT productive TEMDD S1 carrier | 13 |
| QIK-VRT global claim completion | 13 |
| QIKVRT Batch-003 remaining subject disposition | 13 |

Mechanismus: Viele Verbraucher hören auf 6 bis 12 Ausgangs-Workflows (Promotion auf 12, Wächter auf 10,
Review-Executor auf 6), darunter historische Einmal-Workflows, die weiterhin bei jedem Pull-Request-Ereignis
starten. Jeder Abschluss weckt jeden Verbraucher; deren Abschlüsse wecken weitere, die die Storm-Regel vom
23.12. dann überspringt. Die Regel verhindert Tiefe, nicht Breite.

Beispiel 10:03:29 UTC: `QIKVRT productive TEMDD S1 carrier` (pull_request) endet; in derselben Sekunde
starten neun Verbraucher und führen tatsächlich aus.

## Folgen

1. Auf GitHub: Verbraucher hören nur auf die Ausgangs-Workflows, deren Ergebnis sie brauchen; historische
   Einmal-Workflows wecken niemanden mehr.
2. Die eigentliche Lösung (Owner, 26.12.2026 11:08): Koordination, Warteschlange und Verpflichtungen laufen im
   virtuellen Mega ST über das Universale Terminal am Universalen Transputer, mit SQLite oder PostgreSQL,
   ohne GitHub-API. GitHub bleibt Ablage des Codes (git-Transport, kein REST-Kontingent).
