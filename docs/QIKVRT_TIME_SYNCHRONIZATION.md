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

- **Gesamtordnung:** `(l, c, node)` ordnet alle Ereignisse eindeutig; die
  Knoten-ID bricht Gleichstände deterministisch.
- **Kausaltreue — mit Receive-Übernahme (A4):** `a → b ⇒ hlc(a) < hlc(b)` gilt
  lokal immer und **knotenübergreifend genau dann**, wenn ein relayed Ereignis
  mit seinem eingehenden HLC-Stempel übernommen wird (`append(event,
  inbound_hlc=...)` → `_hlc_recv`). Reine lokale Append-Stempelung liefert nur
  eine Totalordnung pro Store, **keine** knotenübergreifende Kausalität — die
  Umkehrung `hlc(a) < hlc(b) ⇒ a → b` gilt ohnehin nie.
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

## Integration in den Event-Ledger (umgesetzt)

Jedes native Ereignis im TEMDD-Ledger wird jetzt mit einem HLC-Stempel versehen
(`src/qikvrt_temdd_event_ledger.py`). Entscheidend und versiegelungstreu: Der
Stempel liegt in einer **separaten Tabelle `event_time` (seq → hlc)**, die der
Frontier-Hash (`SELECT * FROM events`) nicht liest. Der kanonische
Ereigniskörper, seine Digests und die Effect-Ack-Kette bleiben **byte-identisch**
— nachgewiesen durch die unveränderte, grüne Ledger-/Effect-Ack-Testsuite.
Gelesen wird der Stempel über `Ledger.event_hlc(seq)`.

### Deterministischer Modus (Eigenzeit / Superdeterminismus, opt-in)

`Ledger(..., hlc_clock=<callable>)` ersetzt die Wall-Clock-Quelle durch eine
deterministische Zeitfolge. Zwei unabhängige Stores mit demselben Subjekt und
derselben Uhr erzeugen dieselbe Eigenzeit-Sequenz — reproduzierbare Experimente
mit voller Kontrolle. Standard ist die Wall-Clock; der deterministische Modus ist
ausschließlich explizit, verändert das native Journal nie und ist vom
Produktionsbetrieb entkoppelt.

### Versiegelung der zeitlichen Evidenz (A5)

Die separate Tabelle erhält den Events-Frontier unverändert — schafft aber eine
eigene Integritätspflicht. `Ledger.time_frontier()` bildet daher einen
**separaten, manipulationssensitiven Zeit-Evidenz-Hash**, der je Ereignis
`(seq, hlc, body_digest)` bindet: Eine nachträgliche Änderung an `event_time`
bleibt für den Events-Frontier unsichtbar, wird aber vom Zeit-Frontier erkannt.
`Ledger.evidence_certificate()` liefert beide Frontiers gemeinsam und bindet so
Ereignisidentität und Zeitinformation, jede für sich prüfbar.

**Grenze (ehrlich):** `time_frontier()` ist on-demand verifizierbar, aber ohne
**unabhängigen** Anker — wer die Zeitdaten ändert, kann den abgeleiteten Hash neu
berechnen. Vollständige kryptografische Versiegelung braucht einen unabhängigen
Anker (Signatur oder externe Notarisierung, Schlüsselobhut = Owner-/Host-Domäne);
als Backlog-Punkt **A5b** (`needs_host`) geführt.

### Transportpfad (A4)

Die Receive-Übernahme ist über das native Ingress aufrufbar: Ein Relay-Frame
`{"event": <natives Ereignis>, "inbound_hlc": "l.c.node"}` löst die
Receive-Merge aus (`decode_ingress` → `append(..., inbound_hlc=...)`), ein bloßes
natives Ereignis bleibt ein lokaler Append. Durchgängige knotenübergreifende
Kausaltreue verlangt, dass der Mesh-Transport bei jedem Relay den eingehenden
Stempel mitführt — der Kernel-Pfad unterstützt das jetzt verbindlich.

### Drei Zeitebenen, nicht vermischt

Physische Zeit (reale Uhren, NTP/chrony/PTP — Host/`needs_host`), logische Zeit
(Ordnung verteilter Ereignisse — HLC, oben) und experimentelle Eigenzeit
(kontrollierte, reproduzierbare Entwicklung — deterministischer Uhrmodus). Der
deterministische Modus ist ein **Simulationsinstrument**; er ist für sich genommen
**kein** physikalischer Eigenzeitnachweis und **kein** Nachweis eines
quantenphysikalischen Superdeterminismus.

### Offen / weiterführend

Physische Host-Uhrendisziplin (NTP/chrony/PTP, `needs_host`, von der logischen
Ordnung unabhängig); knotenübergreifende Replay-Experimente über mehrere
Mesh-Knoten inkl. Neustart, Uhrregression und Nachrichtenumordnung (A6); und die
Qualifikation der Zeitarchitektur auf dem virtuellen Server vor der Übertragung
auf den IONOS-Origin (A7, `needs_host`).
