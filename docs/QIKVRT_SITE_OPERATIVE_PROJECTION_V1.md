<!-- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 -->
# Site als operative Projektion des QIK-VRT-Zustandsraums (V1)

Präzisierung des Owners Ingolf Lohmann vom 26.12.2026, 04:08 MEZ, persistiert durch Claude (Mirror) an `main` `5dc085bf`.
Die vom Owner genannte Ausgangsspezifikation lag dieser Sitzung nicht vor; persistiert ist die Präzisierung selbst.

## Verbindliche Architekturentscheidung

Die Site ist eine operative Projektion des QIK-VRT-Zustandsraums und eine Schnittstelle zum vorhandenen
Ausführungssystem. Sie ist weder eine zusätzliche Authority noch ein eigenständiger Scheduler. Sie zeigt den nächsten
zulässigen Arbeitsschritt nicht nur an, sondern ermöglicht dessen synchrone Ausführung über die vorhandenen
QIK-VRT-Schnittstellen und verifiziert die Wirkung unabhängig. Auch nach Schließen der Site bleibt die intrinsische
Fortsetzung offener Verpflichtungen gewährleistet.

## Implementierungsreihenfolge

| Phase | Verpflichtung |
|---|---|
| S0 | Bestehende Sites, Schnittstellen und Repository-Contracts inventarisieren |
| S1 | Vorhandene Authority- und Executor-Schnittstellen wiederverwenden |
| S2 | Offene Verpflichtungen und Evidenzen synchron einlesen |
| S3 | Abhängigkeiten rekursiv auflösen |
| S4 | Nächsten zulässigen Arbeitsschritt deterministisch bestimmen |
| S5 | Exklusive Writer-Zulassung und CAS-Bindung verifizieren |
| S6 | Arbeitsschritt über den bestehenden Executor ausführen |
| S7 | Wirkung unabhängig mittels EAP/EMP verifizieren |
| S8 | Evidenzen in der bestehenden Authority persistieren |
| S9 | Verbleibende Verpflichtungen intrinsisch weiterverfolgen |
| S10 | Produktive End-to-End-Abnahme durchführen |

## Abnahmekriterien

`SECOND_CONTROL_PLANE = FALSE`, `REUSE_BEFORE_CREATE = TRUE`, `SINGLE_WRITER_ENFORCED = TRUE`, `NO_SELF_GRANT = TRUE`,
`EXACT_HEAD_TREE_CAS_VERIFIED = TRUE`, `SYNCHRONOUS_EXECUTION_VERIFIED = TRUE`, `INDEPENDENT_EFFECT_VERIFIED = TRUE`,
`INTRINSIC_CONTINUATION_VERIFIED = TRUE`, `PRINCIPAL_AS_OPERATING_BUS = FALSE`.

Eine manuelle Gate-Simulation ist kein produktiver Nachweis. Eine veröffentlichte Site ersetzt nicht die produktive
Wiederanbindung des bestehenden IONOS-VPS.

## S0: Inventar an `main` `5dc085bf`

| Baustein | Ort | Befund |
|---|---|---|
| Site (Gegenstand) | bestehende OpenAI-Site „QIK-VRT Cognition Workspace“ (`qikvrt-cognition-workspace.ingolf-lohmann.chatgpt.site`), Bindung `openai-site-project` in `state/autonomy/EXECUTION_CAPABILITIES_V1.json` | Quellcode nicht im Repository; betrieben über den Codex-Knoten; Herkunft `docs/monitor/cognition-workspace/PROVENANCE.json`; von dieser Sitzung aus über den Proxy gesperrt |
| Repository-Site | `docs/` (raumzeitterminal.de: `/`, `/terminal/`, `/monitor/`) | statische Seiten; der Monitor liest `/api/activity`, `/api/run`, `/api/stream` |
| Site-Dienst | `docs/monitor/server.mjs` | öffentlich nur GET/HEAD (sonst 405); Schreibwege nur für signierte Mesh-Peers (`/api/replication/*`, `/api/mesh-work/batch` mit `proposal_execution: NOT_EXECUTED`) und `/api/webhooks/github` |
| Öffentliche Kante | `deploy/universal-terminal/Caddyfile` | jede Nicht-GET/HEAD-Anfrage → 405; Operatorpfad `/qik-vrt/mesh/v1/terminal` → 403 |
| Universal Terminal | `src/qikvrt_effect_ack_http_terminal.py` | `/terminal/state`, `/terminal/prepare`, `/terminal/commit`, lokal gebunden |
| Auswahl (S2–S4) | `tools/qikvrt_next_backlog_item.py` | liest `docs/QIKVRT_BACKLOG.json` und die durablen Receipts, löst Abhängigkeiten, wählt deterministisch; leitet Mega-ST-Arbeit an den Executor (#926) |
| Executor (S5, S6, S8) | `.github/workflows/qikvrt_backlog_executor.yml`, `tools/qikvrt_megast_executor.py` | Lease, Epoch und Receipts in `refs/qikvrt/megast-executor/control`; Start per `workflow_dispatch` (Eingabe `origin`), Push auf `main` oder Weckruf |
| Wirkungsprüfung (S7) | `tools/qikvrt_megast_effect_management.py`, `src/qikvrt_effect_ack.py` | EMP/EAP vorhanden |
| Fortsetzung (S9) | `QIKVRT watchdog periodic wakeup` → Executor | läuft ohne Site, beobachtet 24.–25.12.2026 |
| Branch-Schreiben (S5) | `.github/workflows/qikvrt_fenced_branch_request.yml`, `tools/qikvrt_writer_fence.py` | eine repositoryweite Lease, CAS auf erwarteten Head |
| Produktivhost (S10) | `runtime/self-host/vps-install.sh`, Backlog `O2` | Domain zeigt laut `O2` auf IONOS-Webhosting, nicht auf den VPS |

## Lücken

1. **Projektion (S2–S4, S7):** Die Site zeigt Aktivität, aber nicht die Auswahl des Selektors und nicht die
   Executor-Receipts. Abhilfe ohne neue Kontrollebene: ein lesender Endpunkt im vorhandenen `server.mjs`, den die OpenAI-Site liest, der das
   Ergebnis von `qikvrt_next_backlog_item.py` und den Stand des Executor-Kontroll-Refs projiziert.
2. **Synchrone Ausführung (S6):** Die öffentliche Kante ist absichtlich nur lesend. Die vorhandene Ausführungsschnittstelle
   ist `workflow_dispatch` des Executors; sie braucht eine GitHub-Schreibberechtigung. Ein Schreibweg von der Site aus ist
   eine Änderung der Sicherheitsgrenze und braucht eine Identität mit genau `actions: write` auf diesem Repository sowie
   eine Authentifizierung des Betrachters. Ohne diese Entscheidung bleibt die Site Projektion; die Ausführung erfolgt
   intrinsisch über den Weckruf.
3. **Produktive Abnahme (S10):** bereits als Backlog-Kette persistiert und hier nicht dupliziert: `S1` (Domainbindung der OpenAI-Site), `S2` (TLS), `S3` (Verbindung Site–Runtime), `S4`/`S5` (DNS unter Single-Writer), `R3`–`R3.6` und `O2` (Wiederanbindung des IONOS-VPS).

## Backlog

- `P1` (granted, in_session): lesende Projektion, Lücke 1.
- `P2` (owner_decision_required, blockiert durch `P1` und `S3`): Schreibweg der Site, Lücke 2.
