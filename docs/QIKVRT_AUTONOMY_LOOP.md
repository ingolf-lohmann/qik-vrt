# QIK-VRT Autonomie-Schleife (Backlog-getrieben)

Owner: Ingolf Lohmann · etabliert 2026-12-23 ·
Mechanik: `docs/QIKVRT_BACKLOG.json`, `tools/qikvrt_next_backlog_item.py`,
`make backlog-next`, Tests `tests/test_next_backlog_item.py`

## Zweck

Der erste reale Schritt zu funktionierender Autonomie: Nach Abschluss eines
Punktes holt sich die Arbeit selbstständig den nächsten Punkt aus dem Backlog
und bearbeitet ihn — ohne dass der Mensch jeden Übergang anstößt.

## Ablauf

1. `make backlog-next` (bzw. der Selektor) liefert den nächsten **actionable**
   Punkt: offen, alle `blocked_by` erledigt.
2. Ist er **auto-ausführbar** — alle drei Achsen frei: `authorization: granted`
   **und** `capability: in_session` **und** `gate: none` — wird er in der
   laufenden autorisierten Sitzung bearbeitet, verifiziert und auf `done`
   gesetzt.
3. Danach fragt die Schleife erneut — bis kein auto-ausführbarer Punkt bleibt.
4. Jeder verbleibende Punkt wird mit **präziser Einzelbegründung** vorgelegt,
   nicht als Sammeltopf: `human_production_gate` (Live-Mutation, menschliche
   Freigabe zur Ausführungszeit), `requires_owner_decision` (noch offene
   normative Entscheidung) oder `blocked_capability:<...>` (nur fehlender
   technischer Zugang, keine Owner-Entscheidung).

## Invariante (nicht verhandelbar)

Normative Autorisierung, technische Ausführbarkeit und Ausführungs-Gate sind
drei unabhängige Achsen und werden nicht vermischt. Auto-ausgeführt wird nur,
was auf allen dreien frei ist, **innerhalb einer autorisierten Sitzung**, in der
ein Mensch mitlesen und eingreifen kann.

Ein `human_production`-Gate ist dabei nicht durch eine Vorab-Autorisierung
erfüllbar: Eine credentialierte Live-Mutation (z. B. die DNS-Umschaltung)
verlangt eine menschliche Freigabe **zum Ausführungszeitpunkt**. Das ist eine
Sicherheitsinvariante über produktive Effekte, keine Eigenheit eines einzelnen
Clients: Es gibt keinen unbeaufsichtigten, sitzungsübergreifenden Schreiber, der
Produktionsschritte selbsttätig feuert, und keinen nicht-menschlichen Akteur mit
Schreibrecht. Eine bestehende Wiederanlaufautomatisierung startet allenfalls eine
neue autorisierte Sitzung; sie ist kein solcher Schreiber und wird nicht zu einem
gemacht. Ein `blocked_capability`-Punkt wartet dagegen nur auf technischen Zugang
(Vantage, Host, Zweitclient-Tool) — sobald der besteht, wird er regulär
auto-ausführbar.

## Repository-native Ausführung (Runner-Vantage)

Die Schleife läuft auch ohne Sitzung im Repository selbst:
`.github/workflows/qikvrt_backlog_executor.yml` wird über die bestehende Kette
Uhr → Watchdog geweckt (keine eigene Uhr) und ruft
`tools/qikvrt_backlog_executor.py` auf. Der Executor bearbeitet einen Punkt,
holt sich danach selbst den nächsten und hört auf, sobald kein Punkt mehr für
diese Vantage ausführbar ist (höchstens 10 pro Lauf).

Ein GitHub-Runner hat zwei Fähigkeiten, die einer proxierten Sitzung fehlen:
`needs_unproxied_vantage` und `needs_cross_client_tool`. Ausgeführt wird nur ein
Punkt mit `authorization: granted`, `gate: none`, einer dieser Fähigkeiten und
einem `runner_handler` aus der Allowlist im Code; das Backlog benennt den
Handler, es liefert keine Befehle. Alle Handler sind read-only, und der
Workflow hat kein Schreibrecht (`contents: read`). Die Quittung ist das
Artefakt des eigenen Laufs; der nächste Lauf liest es zurück. Eine Quittung ist
an den kanonischen Digest des Punkts gebunden: Wird der Punkt geändert,
verfällt sie. Nur `DONE` erledigt einen Punkt, `ATTEMPTED` nie. Damit gilt die
Invariante oben unverändert: Es entsteht kein Schreiber, und weder ein
`human_production`-Gate noch eine Owner-Entscheidung wird je ausgeführt.

## Pflege des Backlogs

Neue Arbeit wird als Eintrag in `docs/QIKVRT_BACKLOG.json` ergänzt (mit
`actor`, `gate`, `priority`, `blocked_by`). Erledigte Punkte stehen auf
`status: done` und bleiben als Spur erhalten. Querverweis:
`docs/QIKVRT_VIRTUAL_VPS_COMMISSIONING_STATUS.md`.
