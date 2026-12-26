<!--
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright (c) 2026 Ingolf Lohmann.
-->

# Operative Site, V1

**Vorgabe des Owners, 26.12.2026, 03:38:** Die Site zeigt den nächsten zulässigen Schritt nicht
nur an. Sie ermöglicht dessen synchrone Ausführung über die vorhandenen QIK-VRT-Schnittstellen
und lässt die Wirkung unabhängig prüfen.

**Architektur:** Die Site ist eine Projektion des QIK-VRT-Zustands und ein Zugang zum vorhandenen
Ausführungssystem. Sie ist keine Authority und kein Scheduler. Offene Verpflichtungen laufen auch
bei geschlossener Site weiter.

## Phasen und vorhandene Träger

| Phase | Verpflichtung | Vorhandener Träger | Stand |
|---|---|---|---|
| S0 | Bestand inventarisieren | diese Tabelle; Oberflächen `docs/monitor`, `docs/fragen`, `docs/terminal`; außerhalb: OpenAI-Site „QIK-VRT Cognition Workspace“, Bindung `openai-site-project` | Repository erfasst; die OpenAI-Site wird über den Codex-Knoten betrieben (Quelltext nicht im Repository), ihre Domain- und Runtime-Anbindung ist Backlog `S1`–`S5`; die öffentliche Kante (`deploy/universal-terminal/Caddyfile`) ist nur lesend (405/403) |
| S1 | Schnittstellen wiederverwenden | `.github/workflows/qikvrt_backlog_executor.yml` | festgelegt |
| S2 | Verpflichtungen und Evidenz lesen | `tools/qikvrt_megast_executor.py project` | umgesetzt |
| S3 | Abhängigkeiten rekursiv auflösen | `classify_idle`, `binding_state` | umgesetzt |
| S4 | Nächsten Schritt bestimmen | `ready_items`, Feld `next_step` | umgesetzt |
| S5 | Ein Writer, CAS | Job `claim`, Ref `refs/qikvrt/megast-executor/control` | vorhanden |
| S6 | Schritt ausführen | Job `execute` im veröffentlichten Image | vorhanden |
| S7 | Wirkung unabhängig prüfen | Job `verify`, EAP; Job `manage`, EMP | vorhanden |
| S8 | Evidenz persistieren | Job `release`, Steuer-Ref | vorhanden |
| S9 | Intrinsisch fortsetzen | Nachfolger-Dispatch, Sentinel, GitHub-Uhr; Merge-Ausführer startet den Executor nach jedem eigenen Merge (#955) | für einen Schritt belegt: Uhr-Lauf 51880027358 startete Executor-Lauf 51880046237 (Aufnahme, Ausführung, Prüfung, Persistenz von O7); Ergebnis `ATTEMPTED` |
| S10 | Produktive End-to-End-Abnahme | über die Site ausgelöster Schritt mit Rücklesung | offen |

„Vorhanden“ bezeichnet den Quellstand. Ein Nachweis gilt nur für den jeweils genannten Lauf.

## Regeln für jede Oberfläche

1. Sie zeigt ausschließlich die Ausgabe von `project` und berechnet keine eigene Auswahl.
2. Sie löst nur `workflow_dispatch` des genannten Workflows aus, ohne einen Schritt vorzugeben.
   Über Zulassung und Auswahl entscheidet allein der Job `claim`.
3. Auslösen verlangt eine vorhandene, dafür berechtigte GitHub-Identität auf der Serverseite.
   Zugangsdaten stehen nie im Browser oder im Quelltext.
4. Ergebnis ist erst das Receipt im Steuer-Ref, nicht die Annahme des Aufrufs.
5. Zustände älter als die letzte Rücklesung heißen „unbekannt“, nie „aktuell“.

## Seite für Menschen

`python3 -B tools/qikvrt_megast_executor.py project --html ablauf.html` schreibt die Ausgabe von `project` in die Vorlage
`docs/monitor/operative-view.html`. Das Ergebnis ist eine einzelne Datei ohne Netzzugriff. Sie zeigt in normalem Deutsch,
was ausführbar ist, was frühestens wann erneut versucht wird und was wofür fehlt.

- Die Seite wählt nichts aus und startet nichts. Reihenfolge und Zeitpunkte (`ready`, `waiting`) rechnet der Executor.
- Sie ist eine Momentaufnahme, nennt ihren Lesezeitpunkt und bezeichnet alles danach als unbekannt (Regel 5).
- Nicht umgesetzt: laufende Aktualisierung auf einem Host und der Verlauf über die Zeit.

## Auslöseweg (P2), Quellstand

`docs/monitor/server.mjs`, Route `POST /api/mesh-work/executor-dispatch` (Tests: `docs/monitor/executor-dispatch.test.mjs`):

- Zugang nur für einen zugelassenen Mesh-Peer: eigener Schlüssel (Datei nur für den Eigentümer), HMAC über Methode, Pfad und
  Inhalt. Authentifizierung allein genügt nicht: der Peer braucht die ausdrückliche Berechtigung `grants: ["executor:dispatch"]`
  und die Repository-Bindung `ingolf-lohmann/qik-vrt`.
- Der Inhalt besteht genau aus `issued_at` und `nonce`; Schritt, Workflow, Ref und Eingaben sind nicht wählbar. Wiederholte
  oder mehr als fünf Minuten alte Anfragen werden abgewiesen.
- Workflow `qikvrt_backlog_executor.yml`, Ref `main` und Repository sind serverseitig fest. `actions: write` gilt bei GitHub für
  alle Workflows; die Beschränkung auf diesen einen setzt der Server durch.
- Läuft bereits ein Executor-Lauf oder wartet einer, wird nicht erneut ausgelöst (`EXECUTOR_RUN_ALREADY_PENDING`). Die
  Bindung an eine Verpflichtung leistet der Job `claim` über Lease und Receipts.
- Das Token liegt in einer Datei nur für den Eigentümer (`QIKVRT_EXECUTOR_DISPATCH_TOKEN_FILE`) und erscheint in keiner Antwort.
  Ohne sie antwortet die Route `EXECUTOR_DISPATCH_NOT_CONFIGURED`.
- Die Antwort ist kein Ergebnis (`effect_ack_done: false`); das Ergebnis ist das Receipt im Steuer-Ref (Regel 4).

Nicht Teil des Quellstands und nicht durch die bestehende Delegation gedeckt (`deployment_to_an_external_runtime`): die
Bereitstellung auf dem Host, die Hinterlegung des Tokens und die Freigabe dieser einen Route an der öffentlichen Kante
(`deploy/universal-terminal/Caddyfile` weist Schreibzugriffe bisher mit 405 ab).



| Kriterium | Wodurch es entschieden wird |
|---|---|
| `SECOND_CONTROL_PLANE = FALSE` | nur ein Steuer-Ref; `authority`, `scheduler`, `grants_execution` sind `false` |
| `REUSE_BEFORE_CREATE = TRUE` | kein neuer Executor, kein neuer Workflow |
| `SINGLE_WRITER_ENFORCED = TRUE` | zweiter Claim erhält `ACTIVE_LEASE` |
| `NO_SELF_GRANT = TRUE` | die Oberfläche übergibt keinen Schritt und keine Freigabe |
| `EXACT_HEAD_TREE_CAS_VERIFIED = TRUE` | Vorgänger-gebundenes `updateRefs` und Rücklesung |
| `SYNCHRONOUS_EXECUTION_VERIFIED = TRUE` | ein über die Site ausgelöster Lauf mit Receipt |
| `INDEPENDENT_EFFECT_VERIFIED = TRUE` | Receipt `DONE` aus Job `verify` desselben Laufs |
| `INTRINSIC_CONTINUATION_VERIFIED = TRUE` | Folgelauf ohne Site und ohne Principal |
| `PRINCIPAL_AS_OPERATING_BUS = FALSE` | kein Schritt verlangt eine Weitergabe durch den Owner |

Eine Gate-Simulation ist kein produktiver Nachweis. Eine veröffentlichte Site ersetzt nicht die
Wiederanbindung des bestehenden IONOS-VPS. `PRODUCTIVE_VERIFIED = FALSE`, `DONE = FALSE`.
