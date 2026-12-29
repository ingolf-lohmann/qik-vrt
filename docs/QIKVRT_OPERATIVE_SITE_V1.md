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
| S0 | Bestand inventarisieren | diese Tabelle; Oberflächen `docs/monitor`, `docs/fragen`, `docs/terminal`, `docs/live`, `docs/control`; außerhalb: OpenAI-Site „QIK-VRT Cognition Workspace“, Bindung `openai-site-project` | Repository erfasst; die OpenAI-Site wird über den Codex-Knoten betrieben (Quelltext nicht im Repository), ihre Domain- und Runtime-Anbindung ist Backlog `S1`–`S5`; die öffentliche Kante (`deploy/universal-terminal/Caddyfile`) ist nur lesend (405/403) |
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
- **Gültigkeit:** Die Angaben gelten für `control.commit` und `source_head`. Weicht der aktuelle Steuer-Ref ab, heißt der
  Zustand „unbekannt“ (Regel 5). `ready` heißt „ausführbar“, nicht „zugelassen“.
- Unveränderter Inhalt wird nicht neu geschrieben; `observed_at` nennt dann den Beginn seiner Gültigkeit.
- Die Kopie ist nur für Leser. Der Executor liest sie nie zurück; `authority`, `scheduler` und `grants_execution` sind `false`.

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

## Abnahme- und Wiederanlaufsicht: Control Center (29.12.2026)

`docs/control/index.html`, ausgeliefert unter <https://ingolf-lohmann.github.io/qik-vrt/control/>. Anlass: Der Owner hat am
29.12.2026 das Konzept „QIK-VRT – Acceptance & Recovery Control“ übergeben; die dafür vorgesehene OpenAI-Site ließ sich an dem
Tag nicht anlegen. Die Seite ist deshalb eine weitere Oberfläche der vorhandenen Site, kein neuer Host und kein zweiter Controller.

- **Was sie liest:** bei jedem Öffnen und auf Knopfdruck, ohne Uhr. Der Kern kostet 8 Lesezugriffe auf die öffentliche
  GitHub-API (main, Steuer-Ref, Projektion, Wirkungsverzeichnis, Läufe des Executors, Test von main, Fehlläufe,
  Integrationsschlange), danach vier Dateien am exakt gelesenen Commit. Der Rest kostet 6 (offene Pull Requests, #765, #758,
  Releases, Commits von main in zwei Zeitfenstern). Ohne Anmeldung erlaubt GitHub 60 Lesezugriffe je Stunde und Anschluss; den
  Rest liest die Seite deshalb nur, wenn danach noch Zugriffe frei bleiben, sonst auf Knopfdruck. Je Pull Request kommen auf
  Knopfdruck drei hinzu.
- **Was sie nie tut:** schreiben, etwas auslösen, ein Zugangsdatum halten, einen Schritt auswählen (Regeln 1 bis 3). Die
  Auswahl („ausführbar“, „nächster Schritt“, „wartet auf“) ist wörtlich die der Projektion.
- **Was sie hinzufügt:** eine Einordnung in acht Zustände und das Abschlussprädikat. Beides sind Regeln der Seite, im Skript
  `control-logic` ohne Netz und ohne DOM, geprüft durch `tests/test_control_surface.py`.

| Zustand | Wann die Seite ihn vergibt |
|---|---|
| `VERIFIED` | Quittung `DONE` des Executors oder Erfüllung im Wirkungsverzeichnis, gültig für den eben gelesenen Stand |
| `PENDING` | offen ohne äußeres Hindernis: wartet auf eine Vorgängerin, auf eine Sitzung (`capability:in_session`) oder auf eine geänderte Voraussetzung |
| `READY` | die Projektion nennt die Verpflichtung in `ready` |
| `STALE` | Projektion, Steuerstand oder `main` stimmen nicht überein (Regel 5), die Quittung gilt für eine frühere Fassung (`item_digest`), oder eine Lease ist abgelaufen |
| `BLOCKED_EXTERNAL` | der Kern nennt einen Träger außerhalb seiner selbst, oder eine Frage an einen Knoten ist ohne Antwort (`NO_BOUND_REPLY…`) |
| `BLOCKED_PRODUCTION` | Träger `capability:needs_host`, `gate:human_production` oder `gate:authenticated_origin_and_route_proof`, oder die produktive Herkunft antwortet nicht gültig |
| `REFUSED` | Verstoß im Wirkungsverzeichnis, Quittung `DONE` ohne `EFFECT_ACK_DONE`, oder der Test des exakten Commits von `main` ist rot |
| `UNKNOWN` | nicht lesbar, oder im Backlog als erledigt eingetragen, ohne dass der Kern eine eigene Quittung führt (`fulfilled.by_commit`) |

**Abschlussprädikat.** `DONE` verlangt alle sechs Bedingungen einzeln; keine gleicht eine andere aus.

| Bedingung | Regel der Seite |
|---|---|
| `ROOT_CAUSE_ELIMINATED` | Fehlläufe auf `main` in 48 Stunden sind ein Beleg dagegen. Einen positiven, maschinenlesbaren Nachweis definiert das Repository nicht; die Seite zeigt diese Bedingung deshalb nie als `VERIFIED`. |
| `INTRINSIC_CONTINUATION_VERIFIED` | Generalprobe mit diesem Urteil im Wirkungsverzeichnis, `LS3` nachgewiesen, kein menschlicher Eingriff nötig, kein unzulässiger Stillstand |
| `ALL_SAFETY_INVARIANTS_VERIFIED` | Test des exakten Commits von `main` grün; Wirkungsverzeichnis deckt den Steuerstand und meldet keinen Verstoß; höchstens ein Writer, keine abgelaufene Lease; die Projektion ist weder Autorität noch Scheduler |
| `EAP_VERIFIED` | jede Verpflichtung trägt eine Quittung `DONE` mit `EFFECT_ACK_DONE` |
| `EMP_VERIFIED` | das Wirkungsverzeichnis deckt den Steuerstand, meldet keinen Verstoß und führt keine offene Verpflichtung |
| `ALL_OBLIGATIONS_FULFILLED` | jede Verpflichtung der Projektion ist `VERIFIED` |

**Vier Dimensionen eines Pull Requests**, getrennt geführt: normative Gültigkeit (Status des Tors `QIKVRT required code-owner
review`), technische Prüfung (Lauf `test` am Head), unabhängige Code-Owner-Freigabe (natives `APPROVED` eines anderen
menschlichen Kontos am exakten Head), Selbstfreigabe (Freigabe-Eintrag eines Clients unter dem Konto, das den PR gestellt hat).

**Grenzen.** Solange das Repository für `ROOT_CAUSE_ELIMINATED` keinen Nachweis definiert, kann die Seite `DONE` nicht zeigen.
G5 und G7 der Abnahmekette von `CD1` stehen nur als Text in `docs/QIKVRT_CAPABILITY_DELEGATION_ACCEPTANCE_V1.md`; die Seite
verweist darauf und ordnet sie nicht ein. Im Zeitfenstervergleich zählt je Verpflichtung nur die letzte Quittung. Den Vergleich
mit der vorigen Rücklesung hält der Browser des Lesers, nicht das Repository. Erreicht ein Anschluss das Leselimit, zeigt die
Seite `UNKNOWN`.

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
