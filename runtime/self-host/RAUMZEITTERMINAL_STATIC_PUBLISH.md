<!-- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 · Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic). -->
# raumzeitterminal.de — automatisierte statische Publikation (Gerüst + Delegation)

Dieses Dokument beschreibt den **Delegationsakt**, mit dem die Veröffentlichung
von Site-Inhalten auf raumzeitterminal.de von einem manuellen Eingriff zu einem
dauerhaft autorisierten, zweckgebundenen Maschinenpfad wird — ohne dass
Credentials jemals in das Repository, in Chat, in Logs oder in Claudes Hände
gelangen.

Es ersetzt den bestehenden Deployment-Pfad nicht und legt keine zweite
Control-Plane an. Es verdrahtet die **vorhandenen** Adapter-Operationen
(`tools/qikvrt_self_host.py` → `host-static-*`) und wiederverwendet das
bestehende Host-Binding, den Static-Delivery-Adapter, die SSH-/Receipt-/
Readback-Primitive und die bestehende Environment-/Vars-Fencing-Konvention des
`deploy-existing-linux-host`-Jobs in `qikvrt_effect_ack_http_terminal.yml`.

## Trennung der drei Ebenen

| Ebene | Wer | Artefakt |
| --- | --- | --- |
| Delegierte Autorisierung `A_valid` | **Product Owner (einmalig)** | Host-Binding + geschützter SSH-Schlüssel + GitHub `vars`/Environment |
| Ausführungsidentität `I_verified` | Maschine (self-hosted Runner) | Bestehender S1-Runner, bestehendes systemd/Host-Konto |
| Ausführungsgates `G_pass`, Fencing `F_valid` | Workflow + Adapter | Exact-HEAD-Bindung, Guard-Pin, Receipts, öffentlicher Readback |

Nach dem einmaligen Delegationsakt des Owners handelt die zweckgebundene
Maschinenidentität innerhalb dieser Delegation **ohne erneute menschliche
Interaktion**. Plattformseitig erzwungene Environment-Freigaben (falls der Owner
sie für das Environment konfiguriert) bleiben verbindlich und sind seine Wahl.

## Was der Owner einmalig hinterlegt (A_valid)

### 1. Host-Binding-Datei (geschützt, auf dem Runner — nie im Repo)

Schema `qikvrt-owned-host-static-binding/v1`, Modus `0600`, exakt die Felder aus
`runtime/self-host/STATIC_DELIVERY.md`:

    { "schema":"qikvrt-owned-host-static-binding/v1", "provider":"ionos",
      "product":"vps", "contract_id":"…", "server_id":"…",
      "host":"<öffentliche VPS-IPv4>", "port":22, "user":"<SSH-User>",
      "domain":"raumzeitterminal.de", "webroot":"<bestehender Dokumentwurzel>",
      "identity_file":"<absoluter Pfad zum geschützten Schlüssel>",
      "known_hosts_file":"<absoluter Pfad>", "known_hosts_sha256":"<sha256>",
      "authorization_reference":"<bestehende Owner-Produktionsfreigabe>" }

Der private Schlüssel bleibt in seiner geschützten Datei (`identity_file`). Er
wird nie erzeugt, gedruckt, ins Git, in Receipts oder in Logs geschrieben. Der
Adapter (`static_binding`/`static_ssh`) erzwingt strikte Host-Key-Prüfung, einen
einzigen Verbindungsversuch, kein Passwort-/Agent-Fallback, keinen Proxy.

### 2. GitHub Repository-Variablen (`vars`, keine Secrets)

| Variable | Bedeutung |
| --- | --- |
| `QIKVRT_STATIC_HOST_RUNNER` | JSON-Label-Array des self-hosted Runners mit Hostzugang |
| `QIKVRT_STATIC_ENVIRONMENT` | Name des GitHub-Environments (Freigaberegeln = Owner-Wahl) |
| `QIKVRT_STATIC_BINDING_PATH` | Absoluter Pfad der Host-Binding-Datei auf dem Runner |
| `QIKVRT_STATIC_BINDING_SHA256` | Unabhängiger sha256-Pin der Host-Binding-Datei |
| `QIKVRT_STATIC_GUARD_PATH` | Absoluter Pfad der installierten `tools/qikvrt_self_host.py`-Kopie (Guard-Pin) |

**Fail-closed:** Sind diese Variablen nicht gesetzt, läuft der Publish-Job nicht
(`if:`-Bedingung falsch). Ist das Binding/der Schlüssel nicht vorhanden, liefern
die `host-static-*`-Operationen `HOLD_*`-Zustände und schreiben nichts.

## Was Claude gebaut hat — und was bewusst offen bleibt

Gebaut (dieses Gerüst):
- `tools/qikvrt_static_writer_lease.py` — **host-lokale, persistente, generationsgebundene
  Single-Writer-Lease** für den Schreibpfad. Verwendet den vorhandenen Fencing-Kern wieder
  (`FenceBlocked`, Monotonie-/Lease-/Stale-Token-Modell aus `qikvrt_writer_fence`; **keine
  zweite Authority**) und persistiert host-lokal per atomarem Control-File (`os.replace`+`fsync`),
  `flock` und unveränderlichem Append-Journal. Garantiert: Persistenz über Neustarts,
  strenge Generations-Monotonie (Epochenerhöhung bei autorisierter Sukzession), Fencing
  veralteter Writer, Atomarität von Admission/Übergang/Journal, Reconciliation (ungewisser
  Effekt sperrt die Re-Ausführung bis zur unabhängigen Prüfung), Kontinuität offener
  Wirkungsverpflichtungen über Lease-Verlust/Sukzession, Nichtumgehbarkeit (`verify` ist der
  einzige Admission-Pfad), und die Invariante „höchstens ein zugelassener Writer je Zeitpunkt".
  Damit ist auch **D05 funktional geschlossen**: eine abgelaufene gehaltene Lease liefert
  `HOLD_SESSION_EXPIRED` (von der Diagnose über `--lease-store` ausgewiesen).
  **Authority-Binding (keine zweite Authority):** `acquire`/`verify` binden optional an eine
  Single-Authority-Attestierung (Schema aus `qikvrt_writer_fence`): der Holder muss der von
  der Authority zugelassene Writer sein, die Authority-Epoche darf nicht regressieren, die
  Bindung kann nicht fallengelassen werden, und eine fortgeschrittene Authority (Sukzession)
  fenced den gehaltenen Token am `verify`-Linearisierungspunkt (`AUTHORITY_SUPERSEDED`). Die
  Fence wird in `commit_effect` **im selben Lock** wie Journal+Übergang durchgesetzt, nicht
  nur in einer Vorprüfung. `recover()` ist der deterministische Crash-Recovery-Einstieg: er
  legt offene Verpflichtungen offen, die vor jeder Re-Ausführung unabhängig per Host-Readback
  zu reconcilen sind (keine Auto-Retry, keine Mutation).
  **Attestierungs-Härtung (Abschnitt-1-Tabelle):** die Attestierung trägt die Authority-
  Control-SHA (`control_sha`) → Authentizität (nennt eine bestimmte Authority-Control) und
  Freshness (eine abgelöste Control passt bei `verify` nicht mehr); `require_authority`
  erzwingt die Bindung (Nichtumgehbarkeit) und lässt bei nicht verifizierbarer Authority
  keine Mutation zu (Partitionstoleranz, fail-closed); jede Mutation trägt eine `nonce`
  (Replay-Schutz: identischer Replay idempotent, gleiche Nonce mit anderem Inhalt abgewiesen);
  ein manipuliertes `control_sha` wird am `verify`-Punkt gefenced. Negativ-Regressionen für
  manipulierte Attestierung, abgelaufene Lease, Generationswechsel, konkurrierende Writer,
  Replay und Partition.
  **Static-Review-Fixes A01–A06:** Authentizität per **Ed25519-Signatur** (verifiziert mit
  dem gepinnten Authority-Public-Key über `qikvrt_crypto_core.verify_sig`; `HashMatch ⇏
  Authentic`, A01); `require_authority` **standardmäßig True** (keine ungebundene Admission
  per Default, A02); `verify` **re-authentifiziert** die Attestierung bei jedem Aufruf
  (A03); `reconcile` setzt die volle Fence durch (Authority + Ablauf, A04); der
  Replay-Journaleintrag ist **zeitstempelfrei** (zeitversetzter identischer Replay bleibt
  idempotent, A05); `recover()` rekonstruiert offene Verpflichtungen **aus Control UND
  Journal** mit Directory-fsync (eine abgebrochene Transition bleibt erhalten, A06). A07
  (externe Mutation im geschützten Pfad) ist der Remote-Adapter, Stufe 2.
  **Static-Review-Fixes B01–B06:** der Trust-Anchor ist ein **gepinnter** Schlüssel aus der
  geschützten Store-Config (`set_trust_anchor`), kein Mutations-Parameter — ein
  Mutationsauftrag kann keinen eigenen Schlüssel mitbringen (B01); die Attestierung trägt ein
  signiertes **`not_after`** und wird nach Ablauf abgewiesen (B02, zwischengespeicherte
  Attestierung → `AUTHORITY_ATTESTATION_EXPIRED`); offene Journal-Verpflichtungen fließen in
  `acquire` ein und **jede** offene Obligation blockt neue Mutation bis zur Reconciliation
  (B03); die Obligation-Identität ist **(effect_id, Generation, Nonce)**, sodass eine frühere
  Reconciliation keine spätere, gleichnamige Verpflichtung verdeckt (B04); ein beschädigter
  Journaleintrag ist ein nichtterminaler **`INTEGRITY_HOLD`**, kein stilles Überspringen (B05);
  `reconcile` verlangt **signierte, an (effect_id, Generation, Nonce) gebundene Evidenz**
  gegen den Trust-Anchor, keinen Selbstauskunfts-String (B06). Negativregressionen B01–B09
  (substituierter Schlüssel, abgelaufene/zwischengespeicherte Attestierung, ungebundene
  Admission, Crash zwischen Journal und Control, neue Verpflichtung nach Reconciliation,
  beschädigter Eintrag, Reconcile ohne Evidenz, idempotenter Replay, Partition).
  **Static-Review-Fixes C01–C04:** Trust-Anchor-Sukzession ist **kryptografisch autorisiert** —
  ein bestehender Anchor wird nur mit einer vom *aktuellen* Anchor signierten Rotation
  überschrieben (C01); `commit_effect` ist **Intent-only** (immer `UNCERTAIN`), ein Effekt wird
  ausschließlich über `reconcile` mit signierter Evidenz bestätigt — kein positiver
  Umgehungspfad (C02); die Journal-Integrität ist **semantisch** (Schema + Pflichtfelder) und
  **manipulationsfest** über eine Append-only-Hash-Kette (editierter/entfernter/zusätzlicher
  Eintrag → `INTEGRITY_HOLD`, C03); eine bereits reconcilierte Obligation wird **nicht
  wiederbelebt** — die gesamte Transition ist idempotent, nicht nur der Journal-Byte-Write (C04).
  Zusätzlich ein **modellbasierter Zustandstest**: 400 zufällige zulässige Sequenzen aus
  Admission/Intent/Unterbrechung/Replay/Reconciliation/Sukzession erhalten die Invarianten
  (strenge Generations-Monotonie, mitgeführte Obligations = Referenzmodell, rekonstruierte
  offene Menge disjunkt zu reconcilierten und gleich dem Modell).
  Tests: `tests/test_static_writer_lease.py` (22, inkl. Modelltest).
- `tools/qikvrt_static_multifile_publish.py` — **Mehrdatei-Remote-Adapter (A07 / Stufe 2)**.
  Verallgemeinert das Einzeldatei-`STATIC_REMOTE`-Protokoll auf einen ganzen Site-Baum unter
  Wiederverwendung seiner Sicherheitsdisziplin (absoluter symlink-freier Webroot, pro-Datei-CAS
  auf den erwarteten Vorgänger, exklusiver flock, atomarer Staged-Replace + fsync) und erweitert
  sie auf beliebig tiefe Relativpfade mit pro-Komponente-Symlink-/Traversal-Abweisung. Jede
  produktive Mutation läuft durch die gefencete Lease: `verify` → `commit_effect` (Intent) →
  Host-Write → signierte Readback-Evidenz → `reconcile`; der Publish ist **eine** gefencete
  Obligation (reconcile-first-konform), die Pro-Datei-Bindung macht das Remote-CAS. **Dasselbe**
  Remote-Skript wird in den Tests lokal gegen ein Temp-Webroot ausgeführt, sodass seine
  Durchsetzungslogik (Pfadsicherheit, CAS, Atomarität, Abweisung) ohne Host qualifiziert ist;
  ein veralteter Token lässt keinen Write zu. Tests: `tests/test_static_multifile_publish.py` (12):
  verschachtelter Baum, idempotenter Republish, CAS-Update, Stale-Token-Fence, Path-Traversal,
  absoluter Pfad, Symlink-Komponente, SHA-Mismatch, CAS-Vorgänger-Mismatch, Manifest-Sicherheit.
  **A07-Review-Fixes:** Payload über **stdin** statt argv (keine ARG_MAX-Grenze; große Dateien/PDF,
  Basis für segmentierten Transport, A07.5); finaler Readback **innerhalb** des Locks (konsistenter
  Gesamtzustand, A07.3); Fencing-Token in die Install-Payload gebunden (Nachvollziehbarkeit an der
  Effektsenke, A07.2); **Wiederanlauf-Konvergenz** — ein Abbruch mitten im Publish hinterlässt dank
  atomarem Pro-Datei-Replace keine halbe Datei, und der erneute gefencete Lauf vervollständigt den
  Baum idempotent zum konsistenten Zielzustand (A07.1 via nachweislich sichere Wiederanlaufsemantik;
  Test `test_restart_converges_after_partial`). Tests: `tests/test_static_multifile_publish.py` (14).
  **Host-seitig offen (D07.7/D07.8):** der reale SSH-/Host-E2E-Nachweis und die *Erzeugung* der
  signierten Readback-Evidenz am Originalhost (A07.7) — die Bindung erzwinge ich, den Beweis liefert
  der Host. Eine *instantan* atomare Ganzbaum-Aktivierung (Release-Verzeichnis + Symlink-Flip) wäre
  ein optionales Upgrade, das die Serving-Layout-Entscheidung des Owners berührt — daher nicht
  einseitig gesetzt.
- `tools/qikvrt_static_host_diagnose.py` — **read-only, mutationsfreie, Mesh-unabhängige
  Diagnose** vor jeder produktiven Mutation. Sie ruft die vorhandenen Primitive
  (`static_binding`, `Receipts`-Lease, `static_read`) wieder auf und klassifiziert den
  Blocker maschinell in stabile Codes: `HOLD_BINDING_REFERENCE_MISSING`,
  `HOLD_BINDING_UNRESOLVED`, `HOLD_BINDING_DIGEST_MISMATCH`, `HOLD_EXECUTOR_UNAVAILABLE`,
  `HOLD_WRITER_ADMISSION_FAILED`, `HOLD_HOST_IDENTITY_MISMATCH`, `HOLD_HOST_AUTH_REJECTED`
  (plus reserviert `HOLD_SESSION_EXPIRED`). Standardmäßig **kein** Hostkontakt; optional
  `--attempt-host-readback` führt genau **einen** read-only SSH-Readback aus, und nur dort,
  wo der vom Operator hinterlegte Schlüssel bereits auflösbar ist. Damit lässt sich
  entscheiden, ob der Blocker ein Code-/Kontextproblem (fehlender Mount, nicht auflösbare
  Referenz, fehlender nativer Executor) oder ein echter Credential-/Host-Sachverhalt ist —
  ohne Schlüsseltransport und ohne Ersatzidentität. Gehärtet nach unabhängigem Review
  (D01–D06): verdikt-gebundener Exitcode (HOLD→2), `ssh`-Präsenz nur als Vorbedingung,
  Lease über den Readback gehalten, `STATIC_SSH_OUTCOME_UNVERIFIED` als eigener
  `HOLD_HOST_CONTACT_UNVERIFIED` (nicht als Auth-Ablehnung), erzwingbarer S1-Prüfumfang
  (`--require-s1-admission`), und `error_token` aus einer **Allowlist** statt Freitext
  (keine Pfad-/Secret-Veröffentlichung). Tests: `tests/test_static_host_diagnose.py` (16).
- `runtime/self-host/raumzeitterminal-static-publish.workflow.yml.template` — ein
  **inertes** Workflow-Template (außerhalb von `.github/workflows/`, wird von
  GitHub nicht ausgeführt und vom Action-Pin-Test nicht erfasst). Es enthält nur
  **lesende/prüfende** Schritte: Exact-HEAD-Bindung, Guard-Pin, `host-static-readback`
  und `host-static-public-readback` (byte-genauer öffentlicher Wirkungsnachweis).
  Der Schreib-Effekt (`host-static-upload` + `host-static-reconcile`) ist als
  **deaktivierter Platzhalter** markiert (`UPLOAD_SHAPE_PENDING_DECISION`) und
  schreibt nichts, bis die Upload-Form entschieden ist.
- Persistenz/Wiederaufnahme: Receipt-Verzeichnis als Run-Artefakt (Restore beim
  Re-Run), stabile `host-operation-id` pro HEAD. Der Adapter fenced über
  immutable Receipts gegen doppelte/ungewisse Schreibvorgänge.

Bewusst offen (gemeinsame Entscheidung, bevor der Pfad schreibend wird):
- **Upload-Form.** Der vorhandene `host-static-upload` liefert **genau eine**
  Datei an den Webroot (`STATIC_MAX_BYTES`-begrenzt, Einzeldatei-Readback). Die
  vollständige Artikelseite (HTML + CSS + `article.txt` + PDF) erfordert eine
  **mehrdateiige** Erweiterung des Adapters (gleiche Primitive, pro-Datei-Receipts,
  Baum-Readback). Diese Erweiterung ist der nächste Schritt und wird separat
  entworfen und geprüft, nicht in diesem Gerüst vorweggenommen.

## Aktivierung (wenn Owner und Upload-Form entschieden sind)

1. Upload-Form festlegen; Adapter ggf. um mehrdateiigen Publish erweitern (eigener,
   geprüfter Change).
2. Template nach `.github/workflows/qikvrt_raumzeitterminal_static_publish.yml`
   verschieben; dabei `tests/test_workflow_action_runtime_pins.py` **bewusst** um
   den neuen Workflow erweitern (Zählungen `EXPECTED_SETUP_*`), wie es der Test
   ausdrücklich verlangt.
3. Die oben genannten `vars`/Environment und die Host-Binding-Datei hinterlegen
   (Owner-Delegationsakt `A_valid`).
4. Steady-State-Trigger (`push` auf `main` unter `docs/**`) aktivieren, sobald der
   schreibende Pfad geprüft ist.

Bis dahin bleibt der Pfad fail-closed: kein Schreib-Effekt, keine produktive
Veröffentlichung, keine Verwendung von Credentials durch Claude.
