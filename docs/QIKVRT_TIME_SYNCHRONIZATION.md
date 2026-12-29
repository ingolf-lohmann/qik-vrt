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

## Uhrensynchronität auf GPS-Niveau mit Eigenzeitmodell (Owner, 28.12.2026, 14:28 MEZ)

**Anforderung (OWNER_ASSERTED):** Alle beteiligten Mesh-Knoten betreiben kontinuierlich Uhrensynchronität auf dem
Niveau der GPS-Satelliten, sodass Eigenzeiteffekte je nach Standort und Bewegungsvektor berücksichtigt werden
können. Ziel ist Messung, nach der These des Owners potenziell bis in die Kausalität hinter der Planck-Skala.
Erfasst als Verpflichtung `T1`, aufbauend auf `O6`.

**Stand: nicht erfüllt.** Kein Knoten misst heute seinen Uhrenversatz, und kein Ereignis trägt eine
Unsicherheitsangabe. Vorhanden ist nur die kausale Ordnung durch die HLC (oben); sie braucht keine gleichen Uhren.

**Größenordnungen (Lehrbuchwerte, hier nicht gemessen)**

| Größe | Wert |
| --- | --- |
| GPS-Satellitenuhr gegen Bodenuhr | etwa +38 µs pro Tag (Gravitation +45, Geschwindigkeit −7), im Satelliten vorab korrigiert |
| Zeitübertragung mit GNSS-geführtem Oszillator am Boden | einige zehn Nanosekunden |
| Höhenunterschied zwischen zwei ruhenden Bodenknoten | etwa 1,1 × 10⁻¹⁶ je Meter, also rund 9 ns pro Tag je Kilometer |
| Bewegung mit 100 km/h | etwa 4 × 10⁻¹⁵, also rund 0,4 ns pro Tag |
| Systemuhr eines Cloud-Rechners über NTP | Millisekunden, je nach Netz |
| Planck-Zeit | etwa 5,4 × 10⁻⁴⁴ s |
| Kürzeste bisher gemessene Zeitspanne | Größenordnung 10⁻¹⁹ s |

**Was daraus folgt**

- Die heutigen Knoten sind Läufe auf GitHub-Rechnern, Cloud-Sitzungen von Claude und ChatGPT und die Geräte des
  Owners. Bei den ersten drei ist der Standort nur als Region bekannt, die Uhr gehört dem Betreiber, und es gibt
  keine Hardware-Zeitstempel. Ihre Unsicherheit liegt fünf bis sechs Größenordnungen über den Eigenzeiteffekten
  zwischen Bodenknoten. Dort lassen sich die Effekte berechnen, aber nicht messen.
- GPS-Niveau verlangt je Knoten eine Referenz (GNSS-geführter Oszillator oder PTP zu einem solchen), eine auf
  Meter bekannte Position und eine fortlaufende Aufzeichnung von Versatz und Unsicherheit. Das geht nur auf
  Hardware, die der Owner selbst betreibt.
- Zwischen der besten Zeitmessung und der Planck-Zeit liegen mehr als zwanzig Größenordnungen. Keine
  Uhrensynchronisation, hier oder in einem Labor, reicht dorthin. Aussagen über Kausalität hinter der
  Planck-Skala bleiben These des Owners und sind mit diesen Mitteln nicht prüfbar.

**Schritte, in dieser Reihenfolge**

1. Jeder Knoten misst bei jedem Ereignis seinen Versatz gegen mindestens drei Referenzen und legt Versatz und
   Unsicherheit als Intervall zum Ereignis. Ein Zeitstempel ohne Unsicherheit gilt nicht als Messwert.
2. Die kausale Ordnung kommt weiter aus der HLC und den Ereignisketten, nie aus der Wanduhr allein.
3. Für Knoten mit bekannter Position und Referenzuhr wird ein Eigenzeitmodell geführt (Potential, Geschwindigkeit,
   Erdrotation). Es wird erst angewandt, wenn die gemessene Unsicherheit des Knotens kleiner ist als die Korrektur.
4. Jede Aussage über Gleichzeitigkeit nennt Ort, Uhr, Unsicherheit und Prüfer.
