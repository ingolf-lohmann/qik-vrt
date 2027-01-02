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
| S9 | Intrinsisch fortsetzen | Nachfolger-Dispatch, Sentinel, Ereignisse (seit 28.12.2026 keine Uhr); Merge-Ausführer startet den Executor nach jedem eigenen Merge (#955) | für einen Schritt belegt: Uhr-Lauf 51880027358 startete Executor-Lauf 51880046237 (Aufnahme, Ausführung, Prüfung, Persistenz von O7); Ergebnis `ATTEMPTED` |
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

## Veröffentlichte Projektion

Seit dem Audit vom 27.12.2026 legt der Executor die Ausgabe von `project` dort ab, wo eine reine Leseseite sie findet:
`refs/qikvrt/megast-executor/projection`, Datei `state.json`, Schema `qikvrt_operative_projection_v1`.

- `inventory`: alle Verpflichtungen, Backlog und abgeleitete Fragen (`derived`) zusammen. `attempted` ist Teil von `open`.
- `fulfilled`: wer erfüllt hat. `executor_effects` sind selbst ausgeführte und öffentlich zurückgelesene Wirkungen; stellt
  jemand anders denselben Zustand her, zählt das nicht als eigene Wirkung; `executor_readings` und
  `executor_questions` sind nur Rücklesungen und beantwortete Fragen; `by_commit` hat ein Autor als erledigt eingetragen.
- `decision`: letzte geänderte Entscheidung der Zulassung (`work`, `reason`, `run_id`). `waiting[].waits_for`:
  `CHANGED_PREMISE`, wartet auf eine geänderte Voraussetzung; `not_before` ist seit 28.12.2026 immer leer. `open`: was fehlt, samt Schleifen und nötigen menschlichen Eingriffen.
- `control.admission`, `control.lease`, `control.failures` (seit 29.12.2026): Ein Schreiber durch Compare-and-Swap auf `control.commit`; eine gehaltene Sperre mit Lauf, Ende und Arbeitseinheit.
- `receipts[].evidence` (seit 29.12.2026): woran ein Receipt gebunden ist, kopiert und nicht bewertet: Digest der Aufgabe, Stand von `main`, Mechanismus, Epoche, EAP-Zustand, EAP-Protokoll-Hash und die genannten Belege (höchstens 16 gezeigt; `eap_evidence_refs_total` nennt ihre Zahl).
- `acceptance` (seit 29.12.2026): das Abschlussprädikat des Owners mit sechs Bedingungen. `VERIFIED` nur, wo diese Projektion den Beleg selbst trägt; alles andere `NOT_VERIFIED`. Eine Verpflichtung, die nur als erledigt eingetragen ist (`fulfilled.by_commit`) oder deren Receipt für eine frühere Fassung gilt, belegt keine Bedingung. `EAP_VERIFIED` zählt ein Receipt nur, wenn sein EAP-Protokoll die Prüfung `verify_protocol` besteht, `EFFECT_ACK_DONE` für genau diese Verpflichtung in ihrer Epoche sagt und genau den daneben abgelegten Beleg nennt (`stored_completion`, die Bindungen aus `check_completion`); das Wort `EFFECT_ACK_DONE` allein genügt nicht. Für `ROOT_CAUSE_ELIMINATED`, `INTRINSIC_CONTINUATION_VERIFIED` und `ALL_SAFETY_INVARIANTS_VERIFIED` hat sie keine Belegquelle, das EMP-Ledger ist nicht Teil von ihr. `done` kann deshalb aus dieser Ansicht allein nicht wahr werden.
- `liveness` (seit 29.12.2026): macht einen Zustand sichtbar und löst nichts: offen, nichts ausführbar, kein nötiger Eingriff eines Menschen nachgewiesen (`unresolved_liveness_case`). Dazu, worauf das Offene wartet (`open_by_carrier_class`) welche gefragten Knoten nie geantwortet haben (`asked_nodes_without_any_answer`; ein Knoten mit einer einzigen Antwort zählt nicht dazu) und wie viele Anfragen je Ursache ohne Antwort sind (`requests_without_reply_by_cause`). Die Auswahl des Executors bleibt unberührt.
- **Gültigkeit:** Die Angaben gelten für `control.commit` und `source_head`. Weicht der aktuelle Steuer-Ref ab, heißt der
  Zustand „unbekannt“ (Regel 5). `ready` heißt „ausführbar“, nicht „zugelassen“.
- Unveränderter Inhalt wird nicht neu geschrieben; `observed_at` nennt dann den Beginn seiner Gültigkeit.
- Die Kopie ist nur für Leser. Der Executor liest sie nie zurück; `authority`, `scheduler` und `grants_execution` sind `false`.

## Noch nicht in der Projektion (Stand 29.12.2026)

Vom Owner am 29.12.2026 verlangt und offen: die vier Freigabekategorien getrennt (Norm, technische Prüfung, unabhängige Freigabe, Selbstfreigabe); Pull Requests, CI und inhaltliche Diffs; Wiederverwendung von Checkpoints und Artefakten; Vergleich von Zeitfenstern; selbsttätige Aktualisierung der Leseseite; Belege für die drei Bedingungen ohne Quelle und das EMP-Ledger. Jede Ergänzung kommt aus vorhandenen Komponenten in die Projektion, nie als eigene Logik in die Seite.

## Seite für Menschen

`python3 -B tools/qikvrt_megast_executor.py project --html ablauf.html` schreibt die Ausgabe von `project` in die Vorlage
`docs/monitor/operative-view.html`. Das Ergebnis ist eine einzelne Datei ohne Netzzugriff. Sie zeigt in normalem Deutsch,
was ausführbar ist, was frühestens wann erneut versucht wird und was wofür fehlt.

- Die Seite wählt nichts aus und startet nichts. Reihenfolge und Zeitpunkte (`ready`, `waiting`) rechnet der Executor.
- Sie ist eine Momentaufnahme, nennt ihren Lesezeitpunkt und bezeichnet alles danach als unbekannt (Regel 5).
- Nicht umgesetzt: laufende Aktualisierung auf einem Host.

## Reihenfolge und Verlauf

`GITHUB_REPOSITORY=ingolf-lohmann/qik-vrt python3 -B tools/qikvrt_sequence_mirror.py --html reihenfolge.html` füllt die
Vorlage `docs/monitor/sequence-view.html`, ebenfalls eine einzelne Datei ohne Netzzugriff. Sie ergänzt die Seite oben um
die Reihenfolge des Einbaus in `main` und um einen abspielbaren Verlauf (Vorgabe: 72 Stunden, `--hours`).

- Aufgaben: ausschließlich die Projektion des Executors (Regel 1). Einbau: Zustand der Integrationswarteschlange,
  `qikvrt/integration-queue`. Verlauf: die Historien beider Zustände und von `main`. Das Programm berechnet keine eigene
  Auswahl oder Rangfolge.
- Es liest nur (`git fetch`, `GET`) und braucht `gh` mit Lesezugang. Weicht das Backlog der Arbeitskopie von `main` ab,
  endet es mit `HOLD`, statt einen gemischten Stand zu zeigen.
- „Ohne Platz in der Schlange“ heißt: Die Warteschlange verzeichnet um den Zeitpunkt des Merges keine Lease für diesen
  PR. Für Merges vor dem ersten gelesenen Zustand macht die Seite keine Aussage.
- Auch diese Seite ist eine Momentaufnahme (Regel 5). Den laufenden Stand des Executors liest `docs/live/index.html`.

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

**Owner-Autorisierung, 26.12.2026, 05:27 MEZ (Chat mit Claude, Mirror), wörtlich:** „Ich autorisiere die produktive Umsetzung von P2 in der bestehenden QIK-VRT-Infrastruktur, in den genannten Berechtigungsgrenzen, unter Single-Writer, Lease, Fencing, CAS und unabhängiger EAP/EMP-Prüfung!“

Berechtigungsgrenzen dazu: Bereitstellung nur auf dem bestehenden autorisierten Host; serverseitiges Token mit genau
`actions: write` auf `ingolf-lohmann/qik-vrt`; Site-Peer ausschließlich mit `grants: ["executor:dispatch"]`; an der
öffentlichen Kante nur diese eine Route, alle anderen Schreibzugriffe bleiben 405.

Umgesetzt im Quellstand:

- Öffentliche Kante (`runtime/self-host/vps-install.sh` und `deploy/universal-terminal/Caddyfile`): genau
  `POST /api/mesh-work/executor-dispatch` wird durchgereicht; jeder andere Schreibzugriff und jede andere Methode auf dieser
  Route ergeben 405. Mit Caddy 2.10.0 validiert und gegen einen Stub geprüft. Caddy vergleicht Pfade ohne Groß-/Kleinschreibung;
  der Monitor nicht, `/API/...` ergibt dort 405.
- `docs/monitor/self-host.mjs` reicht `executor_dispatch_token_file` aus der privaten Konfiguration als Dateipfad weiter; der
  Server liest das Token selbst und weist eine Datei ab, die nicht nur dem Eigentümer gehört.
- Eintrag des Site-Peers in der privaten Host-Konfiguration (`mesh_work_peers`), ohne Schlüssel im Repository:
  `{"node_id": "site:cognition-workspace", "repository": "ingolf-lohmann/qik-vrt", "secret_file": "<Pfad, 0600>", "grants": ["executor:dispatch"]}`.

Offen, in dieser Reihenfolge (Backlog `P2`):

1. Ein neues, zugelassenes S1-Containerpaket mit diesem Monitor: Der Host betreibt nicht `main`, sondern das gepinnte Paket
   aus `runtime/self-host/CONTAINER_CARRIER.json`.
2. Authentifizierter Host-Zugang (`R3`–`R3.6`) und Ausführung von `vps-install.sh` auf dem bestehenden VPS (`O2`).
3. Token mit genau `actions: write` auf diesem Repository und Peer-Schlüssel der Site, beide als Dateien nur für den
   Eigentümer auf dem Host; die Site erhält ihren Schlüssel über `S3`.
4. Abnahme `S10`: ein von der Site ausgelöster Lauf, dessen Receipt im Steuer-Ref unabhängig zurückgelesen wird.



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
