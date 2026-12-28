# QIK-VRT Zeitsynchronisation und Ereignisordnung

Owner: Ingolf Lohmann · etabliert 2026-12-23 ·
Mechanismus: `tools/qikvrt_hybrid_logical_clock.py`, Tests
`tests/test_hybrid_logical_clock.py`

Nachdem die Raumdimension (das Mesh) steht, ordnet dieses Dokument die
Zeitdimension: Jeder Schritt wird mit Zeitstempeln versehen, und die Prozesse,
Instanzen und Hosts am Mesh werden mit den bestmöglichen informatischen Mitteln
so synchronisiert, dass Ereignisse wieder geordnet in eine kausale Reihe kommen.

## Zwei Schichten, bewusst getrennt

**1. Physische Uhrendisziplin (Host-/Owner-Schritt).** Die Systemuhren der
Instanzen werden mit NTP/chrony diszipliniert; wo Mikrosekunden nötig sind, mit
PTP (PTP braucht Hardware-/Netzunterstützung, NTP genügt meist). Das hält die
Wall-Clock-Zeit aller Knoten innerhalb eines beschränkten Versatzes. Diese
Konfiguration erfolgt auf den Hosts und ist damit credentialgebunden (Backlog
`needs_host`). Perfekte physische Gleichzeitigkeit ist physikalisch nicht
erreichbar — das bleibt, konsistent mit `MESH_ACTIVATION.simultaneous_receive`,
ausdrücklich **nicht** behauptet.

**2. Logische/hybride Uhr (im Repo gebaut, autonom).** Weil physische Zeit
allein keine verlässliche Kausalordnung liefert, trägt jeder Schritt zusätzlich
einen **Hybrid-Logical-Clock-Stempel** (HLC, Kulkarni et al. 2014): eine
physische Komponente `l` (ms, nah an der Wall-Clock gehalten) plus einen
logischen Zähler `c`, dazu die Knoten-ID. Daraus ergibt sich:

- **Kausaltreue:** Wenn Ereignis a vor b passiert (lokal oder per Nachricht),
  dann `hlc(a) < hlc(b)`.
- **Gesamtordnung:** `(l, c, node)` ordnet alle Ereignisse des Mesh eindeutig;
  die Knoten-ID bricht Gleichstände deterministisch.
- **Lesbarkeit:** `l` bleibt innerhalb eines beschränkten Versatzes zur echten
  Zeit, Stempel bleiben menschlich interpretierbar.
- **Driftwarnung:** Liegt die physische Komponente eines Peers unplausibel weit
  vor der eigenen (`drift_suspect`), ist Schicht 1 (NTP/chrony/PTP) fällig — die
  logische Ordnung bleibt derweil gültig.

## Stempel an jedem Schritt

Jedes native Ereignis führt künftig: die bestehende Wall-Clock-UTC (Beweis- und
Lesbarkeitszeit), den **HLC-Stempel** (`l.c.node`, kausale Gesamtordnung) und —
beim Empfang — die gemessene Empfangszeit mit Unsicherheitsangabe. Das entspricht
genau `MESH_ACTIVATION.simultaneous_receive` (logical_ping_id, gemessene
Empfangszeiten, Uhrenunsicherheit, keine absolute Gleichzeitigkeit).

## Integrationspfad — Weg B: additive, abgeleitete Projektion

Owner-Architekturentscheidung vom 2026-12-23: Die Zeitdimension erweitert den
kanonischen Informationsraum additiv, **ohne den versiegelten Ereignisspeicher
strukturell zu verändern**. Ein erster Versuch, `event_time` als Tabelle *in*
`temdd/events.sqlite3` zu führen (#837–#839), brach den versiegelten
Self-Host-Artefaktvertrag an mehreren Schichten und wurde qualifiziert
zurückgenommen (#841; das eigenständige HLC-Modul #836 bleibt erhalten).

Die umgesetzte Lösung lebt in `src/qikvrt_temdd_time_dimension.py` und
verwendet `tools/qikvrt_hybrid_logical_clock.py` (#836) unverändert weiter:

- **Abgeleitet, nicht zweitautoritativ.** Der HLC-Stempel jedes Ereignisses ist
  eine reine, deterministische Funktion der kanonischen Events — ihrer
  unveränderlichen `seq`-Ordnung und der bereits im Event-Body versiegelten
  Wall-Clock `recorded_at`. Der kanonische Store ist damit der *alleinige*
  Commit-Koordinator (REUSE_BEFORE_CREATE): Es gibt keine zweite durable
  Autorität, die atomar mitgeführt werden müsste.
- **Separater, persistenter Store außerhalb des Siegels.** Die Projektion wird
  in einem eigenen `event_time.sqlite3` **außerhalb** des versiegelten
  `state_dir` persistiert; sie ist nie Teil des versiegelten Self-Host-Artefakts
  und wird nach Export/Snapshot/Restore aus den kanonischen Events neu
  abgeleitet.
- **Reconcile-on-open.** Fehlende, veraltete (falsche Epoche) oder abgerissene
  Projektionen werden aus der kanonischen Quelle neu aufgebaut.

### Zuordnung zu den Konsistenzinvarianten

| Invariante | Erfüllung |
| --- | --- |
| I1 Schema | `events.sqlite3`-Schema unverändert; Ledger-Datei byte-identisch `f70e328a…`. |
| I2 Historie | Event-Digests und Frontiers bleiben identisch (nur Lesezugriff). |
| I3 Ereignisbindung | Jeder Stempel ist an `seq` + `source/native_id/binding` + `body_digest` gebunden. |
| I4 Atomarität | Keine zweite durable Autorität ⇒ keine speicherübergreifende Atomaritätslücke. |
| I5 Recovery | Reconcile-on-open rekonstruiert deterministisch aus den kanonischen Events. |
| I6 Monotonie | Determinismus über unveränderliche `seq`-Ordnung ⇒ identisch über Neustarts. |
| I7 Transport | Nicht im versiegelten Artefakt; nach Restore aus den Events neu ableitbar (verlustfrei). |
| I8 Provenienz | Ledger-Original unverändert ⇒ keine neue Sukzession/Re-Pin nötig. |
| I9 Versiegelung | Unabhängiger Zeit-Frontier, an dieselbe Epoche gebunden; gemeinsames Evidenzzertifikat. |

Cross-Node-Empfang: Trägt ein Producer einen Remote-Stempel versiegelt im
Event-Payload (`payload.hlc_inbound`), führt die Ableitung den Receive-Merge
(`recv`) aus — der Remote-Stempel ist damit selbst durable und ableitbar, ohne
zweiten Store. Die Host-Uhrendisziplin bleibt der `needs_host`-Punkt (O6).
