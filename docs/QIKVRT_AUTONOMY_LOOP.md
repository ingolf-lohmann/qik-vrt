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
2. Ist er **assistant-eligible** (`actor: assistant`, `gate: none`), wird er in
   der laufenden autorisierten Sitzung bearbeitet, verifiziert und im Backlog
   auf `done` gesetzt.
3. Danach fragt die Schleife erneut den Selektor — bis kein
   assistant-eligible Punkt mehr actionable ist.
4. Dann meldet der Selektor `requires_owner` und legt den nächsten
   **owner-torgehaltenen** Punkt vor, statt ihn auszuführen.

## Invariante (nicht verhandelbar)

Autonom ausgeführt werden ausschließlich Punkte mit `actor: assistant` und
`gate: none`, und zwar **innerhalb einer autorisierten Sitzung**, in der ein
Mensch mitlesen und eingreifen kann. Owner-torgehaltene Punkte —
credentialierte, produktive, host- oder cross-client-gebundene Schritte, z. B.
die DNS-Umschaltung oder der Origin-TLS-Fix — werden **nie** selbsttätig
ausgeführt, sondern dem Owner vorgelegt. Es gibt keinen unbeaufsichtigten
Schreiber außerhalb der Sitzung und keinen nicht-menschlichen Akteur mit
Schreibrecht. Die bestehende stündliche Wiederanlaufautomatisierung ist kein
solcher Schreiber und wird nicht zu einem gemacht.

## Pflege des Backlogs

Neue Arbeit wird als Eintrag in `docs/QIKVRT_BACKLOG.json` ergänzt (mit
`actor`, `gate`, `priority`, `blocked_by`). Erledigte Punkte stehen auf
`status: done` und bleiben als Spur erhalten. Querverweis:
`docs/QIKVRT_VIRTUAL_VPS_COMMISSIONING_STATUS.md`.
