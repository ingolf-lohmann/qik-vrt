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

## Integrationspfad

Der HLC ist als eigenständiger, getesteter Mechanismus vorhanden. Die Einbettung
in `src/qikvrt_temdd_event_ledger.py` (HLC-Stempel neben der UTC-Zeit je Event)
ist als Backlog-Punkt geführt und `in_session` — also regulär von der
Autonomieschleife bearbeitbar, ohne Host-Zugang. Die Host-Uhrendisziplin ist als
`needs_host`-Punkt geführt.
