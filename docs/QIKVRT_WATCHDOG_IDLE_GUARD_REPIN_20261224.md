# Leerlauf-Guard für den reflexiven Watchdog und Neu-Pinning des Wiederholungspfads (24.12.2026)

Owner-Freigabe vom 24.12.2026, 08:48 MEZ: „Ja, und das gilt nicht nur für diesen Fall, sondern
auch für andere, ähnlich und gleichartige Fälle.“ (OWNER_ASSERTED, im Chat übermittelt.)

## Befund (Mirror-Messung, 24.12.2026, 07:45 UTC, `main` = `15f93658`)

- 2.096 Workflow-Läufe in 60 min, 661 in 15 min. Das API-Kontingent der GitHub-App-Installation
  war erneut erschöpft (`pre-deadlock-observation` in #863: „API rate limit exceeded for installation“).
- Die Guards aus #835 und #853 greifen bei den Verbrauchern. In 30 min endeten 164 verdrängte
  Watchdog-Läufe, 134 Draft-PR-Fortsetzungen und 124 Backlog-Läufe sofort.
- Echte Arbeit verrichtet dagegen der reflexive Watchdog: 43 vollständige Repository-Beobachtungen
  in 30 min, also praktisch ohne Pause. Jeder Abschluss eines der 10 beobachteten Workflows
  startet ihn, auch ein übersprungener oder abgebrochener. Als einziger Verbraucher hatte er
  keinen Leerlauf-Guard, weil seine Bytes gepinnt sind.

## Änderung

1. **Watchdog-Guard:** Er ist identisch mit allen anderen `workflow_run`-Verbrauchern (#853).
   `workflow_run`-Ereignisse mit dem Ergebnis `cancelled` oder `skipped` laufen in eigener
   Concurrency-Gruppe und enden sofort. Echte Abschlüsse aller Branches bleiben zugelassen.
   Die Rechte bleiben unverändert und reine Leserechte.
2. **Neu-Pinning:** `tools/ai_handoff.py` (`historical_readonly_watchdog_retry`) und
   `state/work_units/REFLEXIVE_REPOSITORY_WATCHDOG_V1.json` erhalten den neuen Watchdog-Pin
   `5e89191d…` statt `e67dc768…`.
3. **Geprüft und bewusst nicht geändert:** Die Pins auf `.github/workflows/qikvrt_ci.yml` und
   `tools/qikvrt_self_host_container.py` im Modus `native-api-recovery` weichen von den heutigen
   Dateien ab. Das ist Absicht: Sie binden die exakten Quellen vom 04.11.2026 und entsprechen
   ihren eingefrorenen Fixtures unter `tests/fixtures/…_native_api_20261104…`. Sie wären also nur
   ein gleichartiger Fall, wenn sie an die heutigen Bytes gebunden wären.
4. **Beide Bedeutungen sind jetzt als Test festgehalten.**
   `tests/test_qikvrt_readonly_retry_pins.py` verlangt, dass die Pins auf das aktuelle Rezept
   (Watchdog, `tools/qikvrt_self_host.py`) den heutigen Bytes entsprechen und die historischen
   Pins ihren Fixtures. Außerdem prüft er, dass der Watchdog nur Leserechte hat und der
   eingefrorene Carrier-Schritt authentifiziert per REST liest.

Historische Belege unter `evidence/` behalten den alten Pin. Sie beschreiben den damaligen Stand.

## Abnahme nach dem Merge

Messung in Fenstern von 5, 15 und 60 min: echte Watchdog-Läufe je Stunde, Anteil sofort beendeter
Leerlauf-Läufe und Fehler wegen erschöpften Installationskontingents (Soll 0).
