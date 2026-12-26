# Routine-Beobachtungen des Watchdogs hinter den Kontingentregler (24.12.2026)

## Befund

Gemessen an den Protokollen des Kontingentreglers (#847) am 24.12.2026 zwischen 14:31 und 16:53 UTC:

- Das Stundenkontingent von 5.000 Aufrufen war nie erschöpft. Um 16:53 UTC waren noch 2.669 frei.
- Gleichzeitig lehnte GitHub einzelne Aufrufe im Sekundentakt mit 403 ab („rate limit exceeded
  for installation“, `remaining=0`), im Wechsel mit erfolgreichen Aufrufen. Die Ablehnungen nannten
  durchgehend einen eigenen Rücksetzzeitpunkt (14:58:20, danach 17:59:04 UTC). Es gibt also ein
  zweites, bindendes Limit pro Installation.
- 7 von 9 Fehlschlägen zwischen 16:22 und 16:52 UTC scheiterten an diesem Limit, darunter
  Materialisierung, Review-Executor und der Fenced-Writer. Merges kamen deshalb nicht durch.
- Ungeregelt verbrauchten es vor allem die Routine-Beobachtungen: der Watchdog mit 37 echten Läufen
  in 30 Minuten, dazu Code-Owner-Review und Review-Executor als Prüf-Gates.

## Änderung

Nichts wird abgeschaltet. Der Watchdog beobachtet bei `workflow_run` und `push` erst nach Zulassung
durch den vorhandenen Regler, mit einer Reserve von 60 %. Er weicht also als Erster aus, wenn das
Kontingent knapp ist. Ausdrückliche Starts, PR-Ereignisse und Issues werden immer beobachtet.
CI, Prüf-Gates und Merges bleiben ungeregelt und haben damit Vorrang.

Der Feedback-Empfänger des Workflow-Executors bleibt bewusst ungeregelt. Der Mesh-Vertrag verbietet,
dass er hinter einem anderen Job wartet (`test_receiver_cannot_wait_behind_caller_or_poll_for_workflow_return`).

Der Pin des schreibgeschützten Watchdogs wandert mit (`tools/ai_handoff.py`,
`state/work_units/REFLEXIVE_REPOSITORY_WATCHDOG_V1.json`). Seine Rechte bleiben unverändert und
reine Leserechte.

## Grenze

Der Regler misst den Topf, der auf seinen Messaufruf antwortet. Das zweite Limit sieht er nur
indirekt über abgelehnte Aufrufe, die immer drosseln. Ob das zweite Limit nach dieser Änderung frei
bleibt, zeigt erst die Messung nach dem Merge: Fehlschläge mit „rate limit exceeded for
installation“ je Stunde (Soll 0) und die Zahl der echten Watchdog-Läufe.
