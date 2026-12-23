<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT: Warten mit wachsendem Abstand, Version 1

**Stand:** 2026-12-23 · **Status:** Beweis und Umsetzung, kein Abnahmenachweis.
**Idee:** Ingolf Lohmann (Wecker, der sich zuerst selbst neu stellt, jedes Mal in größerem Abstand).
**Formalisierung und Code:** Claude (Anthropic).

## 1. Regel

1. Sofort nachsehen.
2. **Zuerst** den nächsten Termin dauerhaft setzen, **dann** arbeiten.
3. Den Abstand jedes Mal verdoppeln: b, 2b, 4b, …
4. Geschieht etwas Neues, wieder mit b beginnen.
5. Gibt es eine Frist, liegt der letzte Blick genau auf der Frist. Danach folgt ein benanntes HOLD.

## 2. Was bewiesen ist

`formalization/WideningTimer.lean`, Lean 4.19.0, ohne Mathlib, ohne `sorry`, ohne eigene Axiome.
Zeit zählt ab Wartebeginn, `e` ist der Zeitpunkt des Ereignisses.

| Aussage | Satz |
|---|---|
| Jedes dauerhaft sichtbare Ereignis wird gefunden, egal wie schnell die Abstände wachsen | `never_lost` |
| Es wird spätestens zum Zeitpunkt 2e + b gefunden | `detection_bound` |
| Bis zum Horizont T genügen größenordnungsmäßig log₂(T) Blicke | `probes_logarithmic` |
| Erst neu stellen, dann arbeiten: Der Wecker überlebt jeden Absturz | `rearm_first_survives` |
| Erst arbeiten, dann neu stellen: Ein Absturz genügt, und er bleibt für immer stumm | `rearm_last_dies` |
| Trotz Abstürzen wird jedes dauerhafte Ereignis verarbeitet, wenn die Arbeit immer wieder einmal gelingt | `processed_despite_crashes` |
| **Ein nur kurz sichtbares Signal kann verloren gehen** | `transient_can_be_lost` |
| Mit einer Obergrenze m für den Abstand ist die Verspätung höchstens m, der Aufwand dann linear | `capped_bound` |
| „Beide warten“ ist genau dann stabil, wenn keiner einen Wecker hat | `deadlock_iff_no_timer` |

**Voraussetzung:** Verlustfrei ist das Verfahren nur für Zustände, die sichtbar bleiben. Flüchtige Signale
müssen deshalb zuerst dauerhaft gespeichert werden. **Preis:** Die Verspätung wächst mit der Wartezeit;
was erst nach einer Woche eintritt, wird im ungünstigsten Fall eine weitere Woche später bemerkt.

## 3. Umgestellt

| Stelle | Vorher | Jetzt |
|---|---|---|
| Neuversuche der Rundlaufkette | alle 45 min, nach drei Versuchen Schluss | 45, 90, 180 min …; nach Fehlschlag 5, 10, 20 min …; nie aufgegeben |
| Periodischer Wakeup | alle 15 min ein Watchdog-Lauf | gleicher Takt, aber Start nur bei Aktivität oder Fälligkeit; in 30 ruhigen Tagen 13 statt 2880 Starts |
| Ruleset- und Seed-Registry-Brücke | alle 3 bzw. 5 s | ab 3 bzw. 5 s verdoppelnd, gleiche Frist |
| `dispatch-workflow.sh`, `qikvrt_sync_ci_admission.py` | alle 3 bzw. 10 s | verdoppelnd, gleiche Frist |
| Live-Statusanzeige | alle 5 s | verdoppelnd, nach jeder Änderung wieder 5 s |
| Zenodo-Rücklesung | alle 2 s | verdoppelnd, gleiches Zeitbudget |
| Healthcheck beim Deployment | jede Sekunde | verdoppelnd, gleiche Frist |
| Repository-Evidenz (`batch04`) | **ein** Blick nach 3 s | vier Blicke bis 45 s; spätere Läufe gingen vorher verloren |
| Lokale Checkpoint-Sperre | alle 50 ms | ab 10 ms verdoppelnd, gleiche Frist |

Der Wakeup speichert nichts: Aus letzter Aktivität A und letzter erfolgreicher Beobachtung L folgt der nächste Termin
A + 2(L − A) + b. GitHubs Cron ist der Wecker, der sich selbst neu stellt. Seinen Takt kann ein Workflow
nicht ändern, deshalb bleiben die kurzen Prüfläufe bestehen. Der Takt von 15 Minuten ist nur angefordert; beobachtet wurden
am 2026-12-22 und 23 Abstände von etwa fünf bis sieben Stunden. Die Schranke 2e + b gilt für das Modell, hinzu
kommt die Verspätung von GitHub.

## 4. Bewusst nicht umgestellt

- **Prozessüberwachung in den Containern:** Sie wartet nicht auf ein Ergebnis, sondern bemerkt Ausfälle.
  Mit wachsendem Abstand bliebe ein Ausfall nach langer Laufzeit entsprechend lange unbemerkt.
- **Startproben in den Containerskripten:** Die drei `*entrypoint.sh` sind wiederhergestellte Originale mit
  festgeschriebenen Bytes (`evidence/self_host/SOURCE_RECOVERY_20261005.json`). Eine Änderung braucht einen
  eigenen, vom Owner zugelassenen Nachfolgenachweis. Ihre Wartezeit ist auf 30 bis 60 s begrenzt.
- **Anzeige:** Uhr, Heartbeat und Live-Stream des Terminals.
- **Netzwerk-Timeouts** und lokale Startproben unter einer Sekunde.
- **Historische Release-Workflows** und Evidenzkopien; sie werden nicht umgeschrieben.

`tests/test_qikvrt_widening_waits.py` schlägt fehl, sobald eine neue Warteschleife mit fest
eingetragenem Abstand ohne Begründung dazukommt. Abstände in Variablen erkennt der Test nicht.
