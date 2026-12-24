# Ressourcenbeschränktheit neben Liveness – No-op-Unterdrückung und Credential-HOLD (23.12.2026)

Ergänzt `docs/QIKVRT_WORKFLOW_STORM_20261223.md` (PR #835) und berührt keine der dort,
in #833 oder in #841 geänderten Dateien.

## Befund (Mirror-Messung, 23.12.2026, 12:04 UTC, `main` = `62de0043`)

- 1.993 Workflow-Läufe in 60 min, 369 in 15 min, 82 in 5 min.
- Stichprobe der jüngsten 1.000 Läufe: 898 durch `workflow_run` ausgelöst, nur rund 100
  externe Wurzeln (66 `pull_request`, 18 `issue_comment`, 10 `push`, 7 `workflow_dispatch`).
- Größte Einzelposten: reflexiver Watchdog 173 (121 davon `cancelled`), Draft-PR-Fortsetzung 155,
  Durable-Obligations 127, Expected-Head-Promotion 127, Backlog-Executor 115.
- Im Workflow-Graphen auf `main` gibt es keinen reinen `workflow_run`-Zyklus. Die Verstärkung
  entsteht durch Auffächerung, nämlich CI → 9 Verbraucher und Watchdog → 3 Verbraucher. Durch
  Verdrängung abgebrochene Läufe melden sich dabei als `completed` und lösen ihrerseits Folgeläufe aus.
- Der Modellaufruf scheitert vor jedem Modellkontakt, weil `ANTHROPIC_API_KEY` und
  `CLAUDE_CODE_OAUTH_TOKEN` fehlen (Lauf 51326348342). Die bisherige Wartezeit wuchs dabei
  unbegrenzt (5 min · 2^(n−1)), sodass die Wiederaufnahme nach dem Einrichten tagelang
  verzögert worden wäre.

## Invarianten

1. **observe(s) = s ⇒ N_push = 0.** `write_checkpoint` schreibt bei byte-gleichem kanonischem
   Checkpoint weder Objekt noch Ref (`CHECKPOINT_UNCHANGED`). Die CAS-Bindung an `expected`
   wird vorher unverändert geprüft.
2. **Der gepinnte Watchdog bleibt byte-gleich.** `qikvrt_reflexive_repository_watchdog.yml`
   ist über `e67dc768…` an die Zulassung automatischer Wiederholungen gebunden
   (`tools/ai_handoff.py`, `historical_readonly_watchdog_retry`). Diese Änderung rührt ihn
   nicht an. Verdrängte Watchdog-Läufe belegen keinen Runner. Dass ihre Abschlüsse
   (`cancelled`/`skipped`) keine Folgearbeit auslösen, stellen die Guards bei den Verbrauchern
   in #835 sicher. Ein eigener Guard im Watchdog bräuchte einen neuen Pin und damit eine
   eigene Prüfung des Sicherheitsgates.
3. **Echte Abschlüsse bleiben zugelassen.** Es wird kein Branch-Filter eingeführt, denn ein
   fertiger PR-Check ist eine legitime Beobachtung.
4. **Credential-HOLD mit Wiederaufnahmepfad.** `claude.yml` prüft vor der Zulassung und vor
   dem Modellaufruf nur, ob ein Zugang vorhanden ist, nie dessen Wert (Schritt
   `Model credential present`). Der Autonomie-Zyklus erkennt genau diesen Abbruch, setzt
   `HOLD_MODEL_CREDENTIAL_ABSENT` und probt im festen Abstand von 60 min, ohne Verdopplung.
   Eine Probe dauert Sekunden und ruft kein Modell auf. Sobald der Zugang existiert, gelingt
   die nächste Probe, und die gewöhnliche Kette läuft ohne Principal weiter. Nicht lesbare
   Job-Daten werden nie als fehlender Zugang gewertet.
5. **Kein `workflow_run`-Zyklus.** Ein Graphtest über alle Workflows schlägt fehl, sobald ein
   Zyklus entsteht.

Rate-Limit-HOLD (Weckzeit zur Kontingentfreigabe), semantische Deduplikation in Fortsetzung
und Promotion sowie das Entkoppeln von Durable-Obligations vom Watchdog liefert #835. Die
Trigger des Backlog-Executors stellt #833 um.

## Abnahme nach dem Merge

Messung in Fenstern von 5, 15 und 60 min. Gemessen werden die Läufe je Workflow, der Anteil
`cancelled`/`skipped` beim Watchdog, die Checkpoint-Commits ohne Inhaltsänderung (Soll 0),
wiederholte Modellaufrufe bei fehlendem Zugang (Soll höchstens 1 Probe pro Stunde je
Verpflichtung) und die Wiederaufnahme nach dem Einrichten des Zugangs.
